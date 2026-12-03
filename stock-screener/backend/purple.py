"""紫气东来 · 低吸波段模型（一票一策）

数据来自本地日线库（按周重采样），大盘闸取中证1000周线（联网，失败则显示未知）。

每只票的参数来自它自己历史主升浪/顶部的统计：
    b_pos  买入位置线（52周区间分位，越低越便宜）
    b_dry  买入缩量线（4周均量 / 26周均量，越小越干）
    s_pos  卖出位置线（52周区间分位，越高越贵）
    weeks  历史上涨波段中位周数（用于持有上限）
    stop   止损比例
"""
import sqlite3

import numpy as np
import pandas as pd

CARDS = {
    "002510": dict(name="天汽模", grp="A", b_pos=0.09, b_dry=0.65, s_pos=0.90, s_vx=4.2, hold=52, stop=-0.23, weeks=35),
    "002154": dict(name="报喜鸟", grp="A", b_pos=0.06, b_dry=1.10, s_pos=0.87, s_vx=4.0, hold=25, stop=-0.20, weeks=17),
    "600814": dict(name="杭州解百", grp="A", b_pos=0.05, b_dry=0.79, s_pos=0.88, s_vx=5.4, hold=33, stop=-0.21, weeks=22),
    "000551": dict(name="创元科技", grp="A", b_pos=0.13, b_dry=0.65, s_pos=0.90, s_vx=3.4, hold=39, stop=-0.21, weeks=26),
    "000949": dict(name="新乡化纤", grp="B", b_pos=0.23, b_dry=1.01, s_pos=0.90, s_vx=2.7, hold=37, stop=-0.23, weeks=25),
    "600619": dict(name="海立股份", grp="B", b_pos=0.05, b_dry=0.70, s_pos=0.90, s_vx=3.5, hold=39, stop=-0.25, weeks=26),
    "600838": dict(name="上海九百", grp="B", b_pos=0.05, b_dry=0.83, s_pos=0.90, s_vx=4.7, hold=36, stop=-0.23, weeks=24),
    "600006": dict(name="东风股份", grp="C", b_pos=0.09, b_dry=0.83, s_pos=0.90, s_vx=4.3, hold=22, stop=-0.24, weeks=15),
    "000026": dict(name="飞亚达", grp="C", b_pos=0.24, b_dry=0.83, s_pos=0.90, s_vx=3.1, hold=27, stop=-0.23, weeks=18),
    "002181": dict(name="粤传媒", grp="C", b_pos=0.15, b_dry=0.74, s_pos=0.77, s_vx=1.8, hold=16, stop=-0.23, weeks=11),
    "000802": dict(name="北京文化", grp="观", b_pos=0.05, b_dry=0.89, s_pos=0.53, s_vx=1.9, hold=12, stop=-0.25, weeks=8),
    "002905": dict(name="金逸影视", grp="险", b_pos=0.20, b_dry=1.06, s_pos=0.59, s_vx=1.8, hold=21, stop=-0.22, weeks=14),
    "600313": dict(name="农发种业", grp="观", b_pos=0.07, b_dry=0.54, s_pos=0.89, s_vx=2.8, hold=25, stop=-0.19, weeks=17),
    "000409": dict(name="云鼎科技", grp="观", b_pos=0.28, b_dry=1.04, s_pos=0.90, s_vx=3.9, hold=28, stop=-0.22, weeks=18),
}

# 2026-12-03 扩充备选池：低位 + 缩量 + 刚站上 4 周线（参数先用默认，后续按历史回填）
_NEW = [
    ("002407", "多氟多", "A"),
    ("002669", "康达新材", "A"),
    ("002254", "泰和新材", "A"),
    ("002068", "黑猫股份", "B"),
    ("600063", "皖维高新", "B"),
    ("002057", "中钢天源", "B"),
    ("000733", "振华科技", "B"),
    ("600198", "大唐电信", "C"),
    ("603327", "福蓉科技", "C"),
    ("002106", "莱宝高科", "C"),
]
for _c, _n, _g in _NEW:
    CARDS.setdefault(_c, dict(name=_n, grp=_g, b_pos=0.15, b_dry=0.45, s_pos=0.85,
                              s_vx=3.0, hold=30, stop=-0.22, weeks=20))


def _to_week(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["date"] = pd.to_datetime(d["date"])
    w = (d.set_index("date")
          .resample("W-FRI")
          .agg({"open": "first", "high": "max", "low": "min",
                "close": "last", "volume": "sum"})
          .dropna())
    return w


def weekly_bars(conn, code, weeks=400):
    df = pd.read_sql_query(
        "SELECT date,open,high,low,close,volume FROM daily WHERE code=? ORDER BY date",
        conn, params=(code,))
    if df.empty:
        return None
    w = _to_week(df)
    return w.tail(weeks)


def gate_state(conn):
    """大盘闸：中证1000 收盘 vs 26周均线。取不到就返回 None。"""
    try:
        import requests
        r = requests.get(
            "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/"
            "CN_MarketData.getKLineData?symbol=sh000852&scale=1200&ma=no&datalen=400",
            timeout=10, headers={"User-Agent": "Mozilla/5.0",
                                 "Referer": "https://finance.sina.com.cn"})
        data = r.json()
        cl = [float(x["close"]) for x in data]
        if len(cl) < 30:
            return None
        ma26 = sum(cl[-26:]) / 26
        return {"on": cl[-1] > ma26, "index": round(cl[-1], 0),
                "ma26": round(ma26, 0), "date": data[-1]["day"]}
    except Exception:                                        # noqa: BLE001
        return None


def breadth_state(conn, threshold=55.0):
    """市场宽度：站上 20 日线的股票占比。回测显示比指数均线更适合当紫气东来的闸门。"""
    try:
        df = pd.read_sql_query(
            "SELECT code,date,close FROM daily WHERE date >= "
            "(SELECT date FROM (SELECT DISTINCT date FROM daily ORDER BY date DESC LIMIT 40) ORDER BY date ASC LIMIT 1)",
            conn)
        p = df.pivot_table(index="date", columns="code", values="close")
        if len(p) < 21:
            return None
        ma20 = p.rolling(20).mean()
        b = float((p.iloc[-1] > ma20.iloc[-1]).mean() * 100)
        return {"value": round(b, 1), "on": b >= threshold,
                "threshold": threshold, "date": str(p.index[-1])}
    except Exception:                                        # noqa: BLE001
        return None


def scan(db_path, codes=None):
    conn = sqlite3.connect(db_path)
    gate = gate_state(conn)
    breadth = breadth_state(conn)
    rows = []
    for code, c in CARDS.items():
        if codes and code not in codes:
            continue
        w = weekly_bars(conn, code)
        if w is None or len(w) < 60:
            rows.append({**c, "code": code, "error": "数据不足"})
            continue
        cls, vls = w["close"].to_numpy(), w["volume"].to_numpy()
        last = float(cls[-1])
        w52 = cls[-52:]
        lo, hi = float(w52.min()), float(w52.max())
        pos = (last - lo) / (hi - lo) if hi > lo else 1.0
        dry = (vls[-4:].mean() / vls[-26:].mean()) if vls[-26:].mean() > 0 else 9.0
        ma4 = float(cls[-4:].mean())
        base = float(np.median(vls[-52:]))
        vx = float(vls[-1] / base) if base > 0 else 0.0
        h156 = cls[-156:] if len(cls) >= 156 else cls
        p3 = float((h156 < last).mean() * 100)
        s_px = lo + c["s_pos"] * (hi - lo)

        bA, bD = pos <= c["b_pos"], dry <= c["b_dry"]
        s_hit = pos >= c["s_pos"] or last >= s_px * 0.98
        on = bool((breadth or {}).get("on")) if breadth else bool(gate and gate["on"])
        if c["grp"] in ("观", "险"):
            act, level = "只跟踪", "watch"
        elif s_hit:
            act, level = "⚠ 到 S 点：清仓", "sell"
        elif bA and bD and last > ma4:
            if on:
                act, level = "★ 买点成立：下周一买 50%", "buy"
            else:
                act, level = "信号成立但大盘闸关闭", "blocked"
        elif bA and bD:
            act, level = f"条件已够，等收盘站上 4 周线 {ma4:.2f}", "wait"
        elif bA and not bD:
            act, level = f"位置够但缩量 {dry:.2f} > {c['b_dry']:.2f}", "wait"
        else:
            act, level = f"位置偏高 {pos:.2f} > {c['b_pos']:.2f}", "wait"

        rows.append({
            "code": code, "name": c["name"], "grp": c["grp"],
            "price": round(last, 2), "p3": round(p3), "pos": round(pos, 2),
            "b_pos": c["b_pos"], "dry": round(dry, 2), "b_dry": c["b_dry"],
            "ma4": round(ma4, 2), "s_pos": c["s_pos"], "s_px": round(s_px, 2),
            "vx": round(vx, 1), "s_vx": c["s_vx"],
            "stop_px": round(last * (1 + c["stop"]), 2) if level != "sell" else None,
            "weeks": c["weeks"], "week_date": str(w.index[-1].date()),
            "action": act, "level": level,
        })
    conn.close()
    order = {"buy": 0, "blocked": 1, "wait": 2, "sell": 3, "watch": 4}
    rows.sort(key=lambda r: (order.get(r.get("level"), 9), r["grp"], r["name"]))
    return {"gate": gate, "breadth": breadth, "rows": rows,
            "buy_count": sum(1 for r in rows if r.get("level") == "buy"),
            "sell_count": sum(1 for r in rows if r.get("level") == "sell")}
