"""采集「机构 + 资金 + 业绩」数据，用于给鸿渐于陆/慢牛票加基因维度。

来源（东财 datacenter）：
  · 龙虎榜席位明细（机构专用席位买卖）→ 近 N 日机构净买
  · 个股融资余额 → 融资余额占流通市值比
  · 业绩预告 → 预增/略增/扭亏

输出：docs/data/inst.json
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent.parent.parent
OUT = BASE / "docs" / "data" / "inst.json"
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://data.eastmoney.com/"}
API = "https://datacenter-web.eastmoney.com/api/data/v1/get"


def get(params):
    r = requests.get(API, params=params, headers=H, timeout=20)
    d = r.json()
    return (d.get("result") or {}).get("data") or []


def trading_days(n=15):
    """最近 n 个交易日（用两融日期列表拿，稳定）"""
    rows = get({"reportName": "RPTA_RZRQ_LSHJ", "columns": "DIM_DATE",
                "pageNumber": 1, "pageSize": n,
                "sortColumns": "DIM_DATE", "sortTypes": -1})
    ds = [str(x.get("DIM_DATE") or "")[:10] for x in rows if x.get("DIM_DATE")]
    return sorted(set(ds))[-n:]


def org_seats(dates):
    """机构专用席位 → 每只票净买入（元）"""
    agg = {}
    for d in dates:
        for side in ("RPT_BILLBOARD_DAILYDETAILSBUY", "RPT_BILLBOARD_DAILYDETAILSSELL"):
            rows = get({"reportName": side, "columns": "ALL",
                        "filter": f"(TRADE_DATE='{d}')(OPERATEDEPT_NAME=\"机构专用\")",
                        "pageNumber": 1, "pageSize": 500})
            for x in rows:
                c = str(x.get("SECURITY_CODE", ""))
                buy = float(x.get("BUY") or 0); sell = float(x.get("SELL") or 0)
                a = agg.setdefault(c, {"net": 0.0, "days": set()})
                a["net"] += buy - sell
                a["days"].add(d)
    return {c: {"net": round(v["net"] / 1e4, 1), "days": len(v["days"])} for c, v in agg.items()}


def margin():
    """最新一日：融资余额占流通市值比"""
    dates = trading_days(3)
    for d in reversed(dates):
        out = {}
        for page in range(1, 12):
            rows = get({"reportName": "RPTA_WEB_RZRQ_GGMX", "columns": "ALL",
                        "filter": f"(DATE='{d}')", "pageNumber": page, "pageSize": 500,
                        "sortColumns": "RZYE", "sortTypes": -1})
            if not rows:
                break
            for x in rows:
                out[str(x.get("SCODE"))] = round(float(x.get("RZYEZB") or 0), 2)
            if len(rows) < 500:
                break
        if out:
            return d, out
    return None, {}


def forecasts():
    """最新业绩预告（从历史文件里取每只票最新一条，覆盖更全）"""
    import pandas as pd
    path = Path(__file__).resolve().parent.parent / "data" / "forecast_hist.csv"
    if not path.exists():
        return {}
    fc = pd.read_csv(path, dtype={"code": str})
    fc["notice_date"] = pd.to_datetime(fc["notice_date"])
    fc = fc.sort_values("notice_date").groupby("code").tail(1)
    cutoff = pd.Timestamp.today() - pd.Timedelta(days=400)
    out = {}
    for _, x in fc.iterrows():
        if x["notice_date"] < cutoff:
            continue
        out[str(x["code"])] = {"type": x["type"] or "", "amp": x["amp"] if pd.notna(x["amp"]) else "",
                               "date": x["notice_date"].strftime("%Y-%m-%d")}
    return out


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 15
    dates = trading_days(n)
    print("交易日:", dates[0], "~", dates[-1], f"({len(dates)} 天)")
    org = org_seats(dates)
    print("机构席位: 覆盖", len(org), "只")
    md, mg = margin()
    print("融资余额:", md, "覆盖", len(mg), "只")
    fc = forecasts()
    print("业绩预告:", len(fc), "只")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"date": dates[-1], "org": org, "margin": mg,
                               "margin_date": md, "forecast": fc},
                              ensure_ascii=False, separators=(",", ":")))
    print("写入", OUT, f"{OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
