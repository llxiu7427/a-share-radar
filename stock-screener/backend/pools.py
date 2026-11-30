"""个股池：见龙在田的首板池（直接从日线库算，不依赖策略注册表）"""
from . import radar


def first_board_pool(db_path, limit=30):
    m = radar.load_market(db_path, 200)
    i = len(m.dates) - 1
    f = m.features(i)
    liquid = set(m._liquid(i))
    rows = []
    for c in f.index:
        if c not in liquid or not f.at[c, "first_board"]:
            continue
        rows.append({
            "code": c,
            "name": m.name(c),
            "pct": round(float(f.at[c, "pct"]), 2),
            "amount": round(float(f.at[c, "amount"]), 1),
            "volr": round(float(f.at[c, "volr5"]), 2) if f.at[c, "volr5"] == f.at[c, "volr5"] else None,
            "breakout": bool(f.at[c, "breakout60"]),
            "close": round(float(f.at[c, "close"]), 2),
        })
    rows.sort(key=lambda r: -r["amount"])
    return {"date": str(m.dates[i].date()), "rows": rows[:limit], "total": len(rows)}
