"""箱体突破（第四个策略）—— 捕捉「地铁设计」这类趋势票

回测（2021-2026，主板，次日开盘买，20 日）：
    箱体10日 + 放量突破 + 涨幅4~8%(非涨停) + 量比1.3~2.5
    → 样本 16,229，5日胜率 46.7%、均值 +0.59%，20日均值 +1.16%

特点：胜率低于基准（47.9%），但**收益分布右偏**（少数大牛股拉高均值）——
就是「地铁设计」这种：不涨停、温和放量、均线多头、一路慢牛。

用法：python -c "from backend import breakout; print(breakout.scan('data/market.db'))"
"""
from __future__ import annotations

import sqlite3

MAIN_PREFIX = ("600", "601", "603", "605", "000", "001", "002", "003")


def _bars(conn, code, limit=60):
    sql = ("SELECT date, open, high, low, close, volume FROM daily WHERE code=? "
           "ORDER BY date DESC LIMIT ?")
    return list(conn.execute(sql, (code, limit)))[::-1]


def scan(db_path, min_amp=4.0, max_amp=8.0, box_days=10, box_max=12.0,
         vr_min=1.3, vr_max=2.5, limit=60):
    """返回今天满足「箱体突破」的股票列表。"""
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        names = dict(conn.execute("SELECT code, name FROM names").fetchall())
        codes = [c for c in names if str(c).startswith(MAIN_PREFIX)]
        latest = conn.execute("SELECT MAX(date) FROM daily").fetchone()[0]
        out = []
        for code in codes:
            b = _bars(conn, code, 80)
            if len(b) < 40:
                continue
            closes = [x["close"] for x in b]
            highs = [x["high"] for x in b]
            lows = [x["low"] for x in b]
            vols = [x["volume"] for x in b]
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
            # 箱体：前 N 日（不含今天）
            box_hi = max(highs[-box_days - 1:-1])
            box_lo = min(lows[-box_days - 1:-1])
            if box_lo <= 0:
                continue
            box_r = (box_hi / box_lo - 1) * 100
            if box_r > box_max:
                continue
            if close <= box_hi:          # 必须突破
                continue
            ma5 = sum(closes[-5:]) / 5
            ma10 = sum(closes[-10:]) / 10
            ma20 = sum(closes[-20:]) / 20
            ma60 = sum(closes[-60:]) / 60
            if not (ma5 > ma10 > ma20 > ma60):
                continue
            if ma20 <= sum(closes[-25:-5]) / 20:      # MA20 必须上行
                continue
            if close <= ma60:
                continue
            out.append({
                "code": code,
                "name": names.get(code, code),
                "pct": round(pct, 2),
                "vr": round(vr, 2),
                "box": round(box_r, 1),
                "close": round(close, 2),
                "ma5": round(ma5, 2),
                "ma10": round(ma10, 2),
                "ma20": round(ma20, 2),
                "stop": round(max(box_hi, low), 2),
                "dev20": round((close / ma20 - 1) * 100, 1),
            })
        out.sort(key=lambda r: (-r["pct"], -r["vr"]))
        return {"date": latest, "rows": out[:limit]}
    finally:
        conn.close()
