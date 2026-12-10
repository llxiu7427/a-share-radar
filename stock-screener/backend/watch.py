"""自选圈：把一批「同涨同跌」的票放在一起每天体检（谁涨停、谁掉队、龙头换没换）。

圈子的成员写在 WATCH 里；加新圈子直接往里加一项即可。
"""
import pandas as pd

from . import radar

WATCH = [
    {
        "key": "semi",
        "name": "半导体 · 主板圈",
        "note": "设备/设计/封测/功率 14 只",
        "codes": ["002371", "603501", "603986", "002049", "600460", "600703",
                  "002156", "600584", "600171", "603893", "600745", "002185",
                  "603160", "002180"],
    },
    {
        "key": "pcb_small",
        "name": "PCB 小票圈",
        "note": "骏亚/崇达/澳弘/协和 + 同圈子 14 只",
        "codes": ["000823", "603328", "603936", "301041", "301132", "301282",
                  "300852", "002913", "301176", "301251", "301366", "002134",
                  "688655", "002141", "002815", "603386", "605058", "605258"],
    },
]

MAIN_PREFIX = ("600", "601", "603", "605", "000", "001", "002", "003")


def _market(c):
    if c.startswith(MAIN_PREFIX):
        return "主板"
    if c.startswith(("300", "301")):
        return "创业板"
    if c.startswith(("688", "689")):
        return "科创板"
    return "北交所"


def scan(db_path, key="pcb_small"):
    grp = next((g for g in WATCH if g["key"] == key), WATCH[0])
    m = radar.load_market(db_path, 200)
    i = len(m.dates) - 1
    f = m.features(i)
    close = m.piv["close"]
    rows = []
    for c in grp["codes"]:
        if c not in close.columns:
            continue
        s = close[c]
        last = s.iloc[i]
        if pd.isna(last):
            continue

        def ret(n):
            k = i - n
            if k < 0 or pd.isna(s.iloc[k]) or s.iloc[k] <= 0:
                return None
            return round((last / s.iloc[k] - 1) * 100, 1)

        lo = s.iloc[max(0, i - 60):i + 1].min()
        hi = s.iloc[max(0, i - 60):i + 1].max()
        rows.append({
            "code": c,
            "name": m.name(c),
            "market": _market(c),
            "pct": round(float(f.at[c, "pct"]), 2),
            "limit": bool(f.at[c, "limit_up"]),
            "streak": int(f.at[c, "streak"]),
            "prev_limit": bool(f.at[c, "prev_pct"] >= m.thr.get(c, 9.5) - 0.4),
            "r5": ret(5),
            "r20": ret(20),
            "pos": round((last - lo) / (hi - lo) * 100) if hi > lo else None,
            "amount": round(float(f.at[c, "amount"]), 1),
        })
    rows.sort(key=lambda r: -r["pct"])
    lim = [r for r in rows if r["limit"]]
    leaders = sorted(lim, key=lambda r: (-r["streak"], -r["pct"]))
    drop = [r for r in rows if r["prev_limit"] and not r["limit"] and r["pct"] < 0]
    return {
        "key": grp["key"],
        "name": grp["name"],
        "note": grp["note"],
        "date": str(m.dates[i].date()),
        "rows": rows,
        "n": len(rows),
        "limit": len(lim),
        "prev_limit": sum(1 for r in rows if r["prev_limit"]),
        "up": sum(1 for r in rows if r["pct"] > 0),
        "avg": round(sum(r["pct"] for r in rows) / len(rows), 2) if rows else 0,
        "leader": leaders[0] if leaders else (rows[0] if rows else None),
        "drop": [r["name"] for r in drop][:5],
    }
