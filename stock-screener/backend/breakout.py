"""鸿渐于陆 · 箱体突破（第四个策略）—— 捕捉慢牛趋势票

回测（2021-2026，主板，次日开盘买）：
  原规则（箱体+放量突破+均线多头）            20日胜率 44.8%，均值 +0.80%
  优化后（+接近52周新高 +低波动 +市场宽度>60%+20日强势）  20日胜率 50.4%，均值 +2.19%

说明：胜率仍只略高于基准（48.1%），但收益明显右偏 —— 少数大牛股拉高均值。
仓位纪律：单票 ≤3~5%，同时 3~5 只，止损 = 箱体上沿。
"""
from __future__ import annotations

import sqlite3

MAIN_PREFIX = ("600", "601", "603", "605", "000", "001", "002", "003")


def _series(conn, code, limit=300):
    sql = ("SELECT date, open, high, low, close, volume FROM daily WHERE code=? "
           "ORDER BY date DESC LIMIT ?")
    return list(conn.execute(sql, (code, limit)))[::-1]


def _market_breadth(conn):
    """全市场（主板）站上 MA20 的占比"""
    dates = [r[0] for r in conn.execute(
        "SELECT DISTINCT date FROM daily ORDER BY date DESC LIMIT 60")]
    if not dates:
        return 0.0
    latest = dates[0]
    # 取 20 个交易日之前的日期
    dates = dates[::-1]
    base_date = dates[-20] if len(dates) >= 20 else dates[0]
    rows = conn.execute(
        "SELECT d.code, d.close, b.close FROM daily d JOIN daily b "
        "ON d.code=b.code AND b.date=? WHERE d.date=?",
        (base_date, latest)).fetchall()
    if not rows:
        return 0.0
    ok = sum(1 for _, c, b in rows if b and c > b)
    return ok / len(rows) * 100


def watch(db_path, limit=40):
    """观察池（不看宽度闸门）：多头 + 站上MA60 + 相对强度高 + 温和上涨。
    用于弱势市场里找「逆势慢牛」，**只作观察、不是信号**。"""
    conn = sqlite3.connect(db_path)
    try:
        names = dict(conn.execute("SELECT code, name FROM names").fetchall())
        latest = conn.execute("SELECT MAX(date) FROM daily").fetchone()[0]
        rows = []
        for code, name in names.items():
            if not str(code).startswith(MAIN_PREFIX):
                continue
            if "ST" in name or "退" in name:
                continue
            b = _series(conn, code, 300)
            if len(b) < 120:
                continue
            cl = [x[4] for x in b]; hi = [x[2] for x in b]; lo = [x[3] for x in b]; vo = [x[5] for x in b]
            close = cl[-1]
            if close <= 0:
                continue
            pct = (close / cl[-2] - 1) * 100 if cl[-2] else 0
            if not (0 < pct <= 9):
                continue
            ma5 = sum(cl[-5:]) / 5; ma10 = sum(cl[-10:]) / 10
            ma20 = sum(cl[-20:]) / 20; ma60 = sum(cl[-60:]) / 60
            if not (ma5 > ma10 > ma20 > ma60) or close <= ma60:
                continue
            r20 = (close / cl[-21] - 1) * 100 if len(cl) > 21 else 0
            if r20 < 10:
                continue
            v20 = sum(vo[-21:-1]) / 20
            vr = vo[-1] / v20 if v20 else 0
            if vr > 3:
                continue
            hi52 = max(hi[-250:]) if len(hi) >= 250 else max(hi)
            if close < hi52 * 0.85:
                continue
            rows.append({"code": code, "name": name, "pct": round(pct, 2), "vr": round(vr, 2),
                         "r20": round(r20, 1), "hi52d": round((close / hi52 - 1) * 100, 1),
                         "dev20": round((close / ma20 - 1) * 100, 1),
                         "close": round(close, 2), "ma20": round(ma20, 2)})
        rows.sort(key=lambda r: (-r["r20"], -r["pct"]))
        return {"date": latest, "rows": rows[:limit]}
    finally:
        conn.close()


def scan(db_path, min_amp=4.0, max_amp=8.0, box_days=10, box_max=12.0,
         vr_min=1.3, vr_max=2.5, breadth_min=60.0, limit=60):
    conn = sqlite3.connect(db_path)
    try:
        names = dict(conn.execute("SELECT code, name FROM names").fetchall())
        latest = conn.execute("SELECT MAX(date) FROM daily").fetchone()[0]
        breadth = _market_breadth(conn)
        out = []
        for code, name in names.items():
            if not str(code).startswith(MAIN_PREFIX):
                continue
            if "ST" in name or "退" in name:
                continue
            b = _series(conn, code, 300)
            if len(b) < 120:
                continue
            closes = [x[4] for x in b]
            highs = [x[2] for x in b]
            lows = [x[3] for x in b]
            vols = [x[5] for x in b]
            close, high, low, vol = closes[-1], highs[-1], lows[-1], vols[-1]
            prev = closes[-2]
            if prev <= 0:
                continue
            pct = (close / prev - 1) * 100
            if not (min_amp <= pct <= max_amp):
                continue
            v20 = sum(vols[-21:-1]) / 20.0
            vr = vol / v20 if v20 else 0
            if not (vr_min <= vr <= vr_max):
                continue
            box_hi = max(highs[-box_days - 1:-1])
            box_lo = min(lows[-box_days - 1:-1])
            if box_lo <= 0:
                continue
            box_r = (box_hi / box_lo - 1) * 100
            if box_r > box_max or close <= box_hi:
                continue
            ma5 = sum(closes[-5:]) / 5
            ma10 = sum(closes[-10:]) / 10
            ma20 = sum(closes[-20:]) / 20
            ma60 = sum(closes[-60:]) / 60
            if not (ma5 > ma10 > ma20 > ma60) or close <= ma60:
                continue
            if ma20 <= sum(closes[-25:-5]) / 20:      # MA20 必须上行
                continue
            hi52 = max(highs[-250:]) if len(highs) >= 250 else max(highs)
            if close < hi52 * 0.95:                    # 接近 52 周新高
                continue
            r20 = (close / closes[-21] - 1) * 100 if len(closes) > 21 else 0
            # 20日波动率
            rets = [(closes[i] / closes[i-1] - 1) * 100 for i in range(len(closes)-20, len(closes))]
            mean = sum(rets) / len(rets)
            std = (sum((x - mean) ** 2 for x in rets) / max(1, len(rets) - 1)) ** 0.5
            if std > 2.5:
                continue
            out.append({
                "code": code, "name": name,
                "pct": round(pct, 2), "vr": round(vr, 2), "box": round(box_r, 1),
                "close": round(close, 2), "ma10": round(ma10, 2), "ma20": round(ma20, 2),
                "stop": round(max(box_hi, low), 2),
                "dev20": round((close / ma20 - 1) * 100, 1),
                "r20": round(r20, 1), "vol20": round(std, 2),
                "hi52d": round((close / hi52 - 1) * 100, 1),
            })
        out.sort(key=lambda r: (-r["r20"], -r["vr"]))
        gate = breadth >= breadth_min
        return {"date": latest, "breadth": round(breadth, 1),
                "gate": gate, "rows": out[:limit] if gate else [],
                "watch": [] if gate else out[:limit]}
    finally:
        conn.close()
