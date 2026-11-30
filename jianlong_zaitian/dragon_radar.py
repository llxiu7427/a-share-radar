#!/usr/bin/env python3
"""见龙在田 · 主线雷达（命令行版）

核心算法在 stock-screener/backend/radar.py，与网页版共用同一份逻辑。

第1步「消息级别」无法从行情数据推断，用 --msg S/A/B/C 人工标注后计入评分。

用法：
    python3 dragon_radar.py                        # 扫描库内最新交易日
    python3 dragon_radar.py --date 2026-11-26      # 扫描指定交易日
    python3 dragon_radar.py --msg A                # 人工标注消息级别（默认B）
    python3 dragon_radar.py --verify               # 用最新日验证前一日的候选
    python3 dragon_radar.py --no-quotes            # 不联网取市值，改按成交额估中军
    python3 dragon_radar.py --corr 0.7 --top 5

输出：
    stdout 排行榜
    reports/主线雷达_<日期>.csv   每个主题一行（可导入 Excel）
    reports/主线雷达_<日期>.md    同内容日报，方便存档/复盘
"""
import argparse
import os
import sys

import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(BASE, "..", "stock-screener")))
from backend import radar  # noqa: E402

DB = os.environ.get("MARKET_DB", os.path.join(BASE, "..", "stock-screener", "data", "market.db"))
OUT = os.path.join(BASE, "reports")


def print_report(data, note=""):
    print(f"\n见龙在田 · 主线雷达    交易日 {data['date']}    消息级别 {data['msg']} {note}")
    print("=" * 120)
    print(f"{'#':>2} {'主题':<30}{'总分':>4} {'评级':<5}{'涨停':>4}{'首板':>4}{'连板':>4}"
          f"{'板涨%':>7}{'量比':>6}{'突破':>4}  {'中军':<24}{'老龙':<14}")
    print("-" * 120)
    for k, r in enumerate(data["rows"], 1):
        print(f"{k:>2} {r['theme'][:28]:<30}{r['score']:>4} {r['grade']:<5}"
              f"{r['lu']:>4}{r['fb']:>4}{r['streak']:>4}{r['idx_pct']:>7.1f}"
              f"{r['volr']:>6.2f}{'是' if r['breakout'] else '否':>4}  "
              f"{r['mid'][:22]:<24}{r['old'][:12]:<14}")
    print("=" * 120)
    if not data["rows"]:
        print("今日没有成团的主题（涨幅≥5%的个股不足，或相关性不达标）——没有主线候选。")


def write_files(data, suffix=""):
    os.makedirs(OUT, exist_ok=True)
    asof = data["date"] + suffix
    rows = []
    for r in data["rows"]:
        p = r["parts"]
        rows.append({
            "主题": r["theme"], "总分": r["score"], "评级": r["grade"],
            "成员数": r["n"], "涨停数": r["lu"], "首板数": r["fb"],
            "最高连板": r["streak"], "空间龙": r["space"],
            "板块涨幅%": r["idx_pct"], "量比": r["volr"],
            "突破前高": "是" if r["breakout"] else "否", "成交额(亿)": r["amount"],
            "中军": r["mid"], "老龙": r["old"],
            "分项": (f"消息{p['消息']}+首日{p['首日']}+中军{p['中军']}+老龙{p['老龙']}"
                     + (f"+验证{p['验证']}（满分100）" if p["验证"] is not None
                        else f"=初评{p['初评']}/85，折算{r['score']}")),
            "成员": "、".join(f"{m['name']}({m['pct']:.1f}%)" for m in r["members"][:15])
                    + (f" 等{r['n']}只" if r["n"] > 15 else ""),
        })
    csv_path = os.path.join(OUT, f"主线雷达_{asof}.csv")
    pd.DataFrame(rows).to_csv(csv_path, index=False, encoding="utf-8-sig")

    lines = [f"# 见龙在田 · 主线雷达 {asof}", ""]
    for k, (r, row) in enumerate(zip(data["rows"], rows), 1):
        lines += [f"## {k}. {r['theme']}　{r['score']}分 / {r['grade']}", "",
                  f"- 首日异动：涨停 {r['lu']} 家、首板 {r['fb']} 家、最高 {r['streak']} 连板、"
                  f"板块涨幅 {r['idx_pct']}%、量比 {r['volr']}、突破前高：{'是' if r['breakout'] else '否'}",
                  f"- 中军：{r['mid']}",
                  f"- 老龙：{r['old']}",
                  f"- 空间龙候选：{r['space']}"]
        if r.get("verify"):
            v = r["verify"]
            lines.append(f"- 次日验证：竞价 {v['premium']:+.1f}%、首板留存 {v['keep']}%、"
                         f"中军{'稳' if v['mid_ok'] else '弱'}")
        lines += [f"- 成员：{row['成员']}", f"- 分项：{row['分项']}", ""]
    md_path = os.path.join(OUT, f"主线雷达_{asof}.md")
    with open(md_path, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines))
    return csv_path, md_path


def main():
    global OUT
    ap = argparse.ArgumentParser(description="见龙在田 · 主线雷达")
    ap.add_argument("--date", help="交易日 YYYY-MM-DD，默认库内最新")
    ap.add_argument("--db", default=DB, help="market.db 路径")
    ap.add_argument("--msg", default="B", choices=["S", "A", "B", "C"], help="消息级别（人工标注）")
    ap.add_argument("--corr", type=float, default=0.55, help="同题材相关系数阈值（去大盘后）")
    ap.add_argument("--min-pct", type=float, default=5.0, help="入池最小涨幅(%%)")
    ap.add_argument("--min-members", type=int, default=3, help="成团最小成员数")
    ap.add_argument("--top", type=int, default=10, help="输出前N个主题")
    ap.add_argument("--verify", action="store_true", help="用最新日验证前一日的候选")
    ap.add_argument("--no-quotes", action="store_true", help="不联网取市值")
    ap.add_argument("--outdir", default=OUT)
    args = ap.parse_args()

    OUT = args.outdir
    kw = dict(msg=args.msg, corr=args.corr, min_pct=args.min_pct,
              min_members=args.min_members, top=args.top, quotes=not args.no_quotes)
    try:
        if args.verify:
            data = radar.verify(args.db, **kw)
            print_report(data, "（次日验证模式）")
            for r in data["rows"]:
                v = r["verify"]
                print(f"   - {r['theme']}  竞价{v['premium']:+.1f}% 留存{v['keep']}% "
                      f"中军{'稳' if v['mid_ok'] else '弱'}")
            csv_path, md_path = write_files(data, "_验证")
        else:
            data = radar.scan(args.db, asof=args.date or None, **kw)
            print_report(data)
            csv_path, md_path = write_files(data)
    except (ValueError, FileNotFoundError) as e:
        sys.exit(str(e))
    print(f"\n已写入 {csv_path}\n已写入 {md_path}")


if __name__ == "__main__":
    main()
