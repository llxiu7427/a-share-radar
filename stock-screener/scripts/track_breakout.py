"""鸿渐于陆 · 实盘记录：每天把 breakout 的信号/观察池追加到 CSV，并回填后续涨跌。

用法：
    python scripts/track_breakout.py            # 追加今天 + 回填历史
    python scripts/track_breakout.py --eval     # 只回填、打印统计

文件：鸿渐于陆-实盘记录.csv
字段：日期, 类型(信号/观察), 代码, 名称, 当日收盘, 当日涨幅, 20日涨, 距52周高, 止损位, T+5, T+10, T+20, T+60
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent
OUT = BASE / "鸿渐于陆-实盘记录.csv"
FIELDS = ["日期", "类型", "代码", "名称", "当日收盘", "当日涨幅", "20日涨", "距52周高", "止损位",
          "T+5", "T+10", "T+20", "T+60"]


def load_lines():
    if OUT.exists():
        with open(OUT, encoding="utf-8") as f:
            return list(csv.DictReader(f))
    return []


def append_today():
    # 优先线上数据（本地库可能滞后）
    data = None
    try:
        import requests
        data = requests.get("https://tianlong.purpleai.top/data/latest.json?t=%d" % int(__import__("time").time()),
                            timeout=20).json()
    except Exception:                                         # noqa: BLE001
        data = None
    if not data:
        data = json.loads((BASE / "docs" / "data" / "latest.json").read_text(encoding="utf-8"))
    bo = data.get("breakout") or {}
    day = bo.get("date") or data.get("trade_date")
    rows = load_lines()
    have = {(r["日期"], r["代码"], r["类型"]) for r in rows}
    added = 0
    for kind, key in (("信号", "rows"), ("观察", "watch")):
        for r in (bo.get(key) or []):
            k = (day, r["code"], kind)
            if k in have:
                continue
            rows.append({"日期": day, "类型": kind, "代码": r["code"], "名称": r["name"],
                         "当日收盘": r.get("close", ""), "当日涨幅": r.get("pct", ""),
                         "20日涨": r.get("r20", ""), "距52周高": r.get("hi52d", ""),
                         "止损位": r.get("stop", ""), "T+5": "", "T+10": "", "T+20": "", "T+60": ""})
            added += 1
    return rows, day, added


def fill_forward(rows):
    # 用腾讯前复权日线回填
    import requests
    codes = sorted({r["代码"] for r in rows})
    hist = {}
    for c in codes:
        sym = ("sh" if c.startswith("6") else "sz") + c
        try:
            j = requests.get(
                f"https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,400,qfq",
                timeout=15).json()
            d = j["data"][sym]
            arr = d.get("qfqday") or d.get("day") or []
            hist[c] = {x[0]: float(x[2]) for x in arr}
        except Exception:                                     # noqa: BLE001
            hist[c] = {}
    dates = sorted({d for h in hist.values() for d in h})
    for r in rows:
        h = hist.get(r["代码"], {})
        if not h:
            continue
        d0 = r["日期"]
        if d0 not in dates:
            continue
        i = dates.index(d0)
        for n in (5, 10, 20, 60):
            if i + n < len(dates):
                px = h.get(dates[i + n])
                base = h.get(d0)
                if px and base:
                    r[f"T+{n}"] = round((px / base - 1) * 100, 2)
    return rows


def stats(rows):
    for kind in ("信号", "观察"):
        sub = [r for r in rows if r["类型"] == kind]
        if not sub:
            print(f"{kind}: 0 条")
            continue
        print(f"\n{kind} 共 {len(sub)} 条")
        for n in (5, 10, 20, 60):
            vals = [r[f"T+{n}"] for r in sub if r[f"T+{n}"] != ""]
            if vals:
                v = [float(x) for x in vals]
                print(f"  T+{n}: {len(v)} 条已出结果 平均 {sum(v)/len(v):+.2f}%  胜率 {sum(1 for x in v if x>0)/len(v)*100:.1f}%")


def save(rows):
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main():
    rows = load_lines()
    if "--eval" not in sys.argv:
        rows, day, added = append_today()
        print(f"追加 {day} 记录 {added} 条，共 {len(rows)} 条")
    rows = fill_forward(rows)
    save(rows)
    stats(rows)


if __name__ == "__main__":
    main()
