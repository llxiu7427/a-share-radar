#!/usr/bin/env python3
"""生成静态站点（GitHub Pages 用）：只包含两个模型

输出：
    <out>/index.html
    <out>/data/latest.json   见龙在田（雷达/验证/首板池）+ 紫气东来（大盘闸/卡片）
"""
import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from backend import breakout, config, pools, purple, radar, watch  # noqa: E402

os.environ.setdefault("SECTORS_OFFLINE", "1")   # 构建只用仓库里的板块快照，不联网抓东财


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
    fb = pools.first_board_pool(config.DB_PATH, limit=40)
    pp = purple.scan(config.DB_PATH)
    wg = watch.scan(config.DB_PATH)
    wg2 = watch.scan(config.DB_PATH, "semi")
    bo = breakout.scan(config.DB_PATH)
    bo["watch"] = breakout.watch(config.DB_PATH)["rows"]
    # 机构/资金/业绩基因
    try:
        inst = json.loads((out / "data" / "inst.json").read_text(encoding="utf-8"))
        org, mg, fc = inst.get("org", {}), inst.get("margin", {}), inst.get("forecast", {})
        for r in bo["rows"] + bo["watch"]:
            c = r["code"]
            r["org"] = (org.get(c) or {}).get("net")
            r["orgd"] = (org.get(c) or {}).get("days")
            r["margin"] = mg.get(c)
            r["fc"] = (fc.get(c) or {}).get("type", "")
            r["fcamp"] = (fc.get(c) or {}).get("amp", "")
    except Exception:                                        # noqa: BLE001
        pass
    # 业绩预增 + 趋势 的"质优观察池"
    try:
        good = {"预增", "略增", "扭亏", "续盈"}
        bo["quality"] = [r for r in bo["watch"] if r.get("fc") in good]
    except Exception:                                        # noqa: BLE001
        bo["quality"] = []

    payload = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M"),
        "trade_date": scan["date"],
        "msg": scan["msg"],
        "scan": {"rows": scan["rows"], "themes": scan["themes"]},
        "verify": ({"prev_date": ver["prev_date"], "date": ver["date"], "rows": ver["rows"]}
                   if ver else None),
        "first_board": fb,
        "purple": pp,
        "watch": wg,
        "watch_semi": wg2,
        "breakout": bo,
    }
    with open(out / "data" / "latest.json", "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, separators=(",", ":"))

    tpl = Path(__file__).resolve().parent / "static" / "index.html"
    shutil.copyfile(tpl, out / "index.html")
    # 复制静态资源（assets 目录）
    src_assets = Path(__file__).resolve().parent / "static" / "assets"
    if src_assets.is_dir():
        shutil.copytree(src_assets, out / "assets", dirs_exist_ok=True)
    (out / ".nojekyll").write_text("", encoding="utf-8")
    size = (out / "data" / "latest.json").stat().st_size / 1024
    print(f"ok: {out}/index.html + data/latest.json ({size:.0f} KB, {time.time() - t0:.1f}s)")


if __name__ == "__main__":
    main()
