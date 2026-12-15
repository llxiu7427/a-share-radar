"""批量抓取业绩预告历史（2021 至今），用于回测基本面因子。

输出：data/forecast_hist.csv (notice_date, code, name, report_date, type, amp, is_latest)
"""
import csv, time
from pathlib import Path
import requests

H = {"User-Agent": "Mozilla/5.0", "Referer": "https://data.eastmoney.com/"}
API = "https://datacenter-web.eastmoney.com/api/data/v1/get"
OUT = Path(__file__).resolve().parent.parent / "data" / "forecast_hist.csv"


def main():
    f = open(OUT, "w", newline="", encoding="utf-8")
    w = csv.writer(f)
    w.writerow(["notice_date", "code", "name", "report_date", "type", "amp", "is_latest"])
    page = 1
    total = 0
    while page <= 250:
        p = {"reportName": "RPT_PUBLIC_OP_NEWPREDICT", "columns": "ALL",
             "pageNumber": page, "pageSize": 500, "sortColumns": "NOTICE_DATE", "sortTypes": -1,
             "filter": "(NOTICE_DATE>='2021-01-01')"}
        try:
            r = requests.get(API, params=p, headers=H, timeout=25).json()
        except Exception as e:                                # noqa: BLE001
            print("重试", page, e); time.sleep(2); continue
        rows = (r.get("result") or {}).get("data") or []
        if not rows:
            break
        for x in rows:
            w.writerow([str(x.get("NOTICE_DATE") or "")[:10], str(x.get("SECURITY_CODE") or ""),
                        x.get("SECURITY_NAME_ABBR") or "", str(x.get("REPORT_DATE") or "")[:10],
                        x.get("PREDICT_TYPE") or "", x.get("ADD_AMP_UPPER") or "",
                        x.get("IS_LATEST") or ""])
        total += len(rows)
        if page % 20 == 0:
            print(f"  page {page} rows {total}", flush=True)
        if len(rows) < 500:
            break
        page += 1
        time.sleep(0.12)
    f.close()
    print("完成", total, "条 ->", OUT, OUT.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
