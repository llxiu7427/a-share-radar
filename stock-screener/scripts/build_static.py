#!/usr/bin/env python3
"""生成静态站点（GitHub Pages 用）

输出：
    <out>/index.html         静态页面（模板拷贝）
    <out>/data/latest.json   当日主线雷达 + 次日验证 + 选股池

用法：
    python3 scripts/build_static.py --out ../docs
"""
import argparse
import json
import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from backend import config, radar, screening, store  # noqa: E402

POOLS = [
    {
        "id": "dragon_first_board",
        "name": "见龙在田 · 首板突破",
        "desc": "今日首板 + 放量（量能≥1.5倍）",
        "params": {"n": 60, "vol_ratio": 1.5, "require_new_high": False},
        "limit": 30,
    },
    {
        "id": "volume_breakout",
        "name": "放量突破",
        "desc": "放量突破60日新高、当日涨幅≥7%（含连板）",
        "params": {"n": 60, "vol_ratio": 2.0, "min_pct": 7},
        "limit": 30,
    },
    {
        "id": "theme_pullback",
        "name": "题材炒作回调",
        "desc": "近期大涨后缩量回调至均线附近（二次机会）",
        "params": {"lookback": 60, "min_gain": 30, "min_limit_days": 0,
                   "pullback": 12, "shrink": 0.7, "near_ma": 30, "ma_tol": 3},
        "limit": 30,
    },
]


def build_pool(p):
    try:
        res = screening.run_screen({
            "logic": [{"strategy": p["id"], "params": p["params"], "op": "AND"}],
            "filters": {"exclude_st": True, "exclude_bj": True, "min_listed_days": 60,
                        "limit": p["limit"]},
        })
    except Exception as e:                                  # noqa: BLE001
        return {"name": p["name"], "desc": p["desc"], "stocks": [], "error": str(e)}
    frames = store.load_all()
    stocks = []
    for r in res["results"]:
        sig = (r.get("signals") or {}).get(p["id"]) or {}
        # 用库内当日收盘算涨跌幅（run_screen 的涨跌幅是实时行情，与历史交易日不符）
        df = frames.get(r["code"])
        chg = r.get("change_pct")
        if df is not None and len(df) >= 2:
            c, pc = float(df["close"].iloc[-1]), float(df["close"].iloc[-2])
            if pc > 0:
                chg = (c / pc - 1) * 100
        stocks.append({
            "code": r["code"], "name": r["name"], "price": r["price"],
            "chg": round(chg, 2) if chg is not None else None, "mktcap": r.get("mktcap"),
            "turnover": r.get("turnover"), "vol_ratio": r.get("vol_ratio"),
            "summary": sig.get("summary", ""),
        })
    return {"name": p["name"], "desc": p["desc"], "stocks": stocks}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BASE.parent / "docs"))
    ap.add_argument("--msg", default="B", choices=["S", "A", "B", "C"])
    args = ap.parse_args()
    out = Path(args.out)
    (out / "data").mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    scan = radar.scan(config.DB_PATH, msg=args.msg)
    try:
        ver = radar.verify(config.DB_PATH, msg=args.msg)
    except Exception:                                        # noqa: BLE001
        ver = None
    pools = [build_pool(p) for p in POOLS]

    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "trade_date": scan["date"],
        "msg": scan["msg"],
        "scan": {"rows": scan["rows"], "themes": scan["themes"]},
        "verify": ({"prev_date": ver["prev_date"], "date": ver["date"], "rows": ver["rows"]}
                   if ver else None),
        "pools": pools,
    }
    with open(out / "data" / "latest.json", "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, separators=(",", ":"))

    tpl = Path(__file__).resolve().parent / "static" / "index.html"
    shutil.copyfile(tpl, out / "index.html")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    print(f"ok: {out}/index.html + data/latest.json  "
          f"({(out / 'data' / 'latest.json').stat().st_size / 1024:.0f} KB, {time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
