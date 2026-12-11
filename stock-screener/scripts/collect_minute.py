"""采集 5 分钟 K 线（新浪），每天收盘后跑一次，按日存 gz。

用途：验证需要分时的形态（震仓、弱转强、盘中三信号）。
免费源只有约 21 个交易日，所以必须每天增量攒。
"""
import gzip, io, json, os, sys, time
import requests
import pandas as pd

SINA = ("https://quotes.sina.cn/cn/api/json_v2.php/CN_MarketDataService.getKLineData"
        "?symbol={sym}&scale=5&datalen={n}")
H = {"User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn"}
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "minute")


def sym(c):
    return ("sh" if c.startswith("6") else "bj" if c.startswith(("8", "4", "92")) else "sz") + c


def universe():
    """今日涨停池 + 关注池 + 持仓，去重"""
    codes = set()
    try:
        r = requests.get("https://push2ex.eastmoney.com/getTopicZTPool?ut=7eea3edcaed734bea9cbfc24409ed989"
                         "&dpt=wz.ztzt&Pageindex=0&pagesize=400&sort=fbt%3Aasc&date="
                         + time.strftime("%Y%m%d"),
                         headers={"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"}, timeout=15)
        for x in (r.json().get("data") or {}).get("pool") or []:
            codes.add(x["c"])
    except Exception as e:                                    # noqa: BLE001
        print("涨停池失败:", e, file=sys.stderr)
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
        from backend.watch import WATCH
        for g in WATCH:
            codes.update(g["codes"])
    except Exception:                                         # noqa: BLE001
        pass
    return sorted(codes)


def fetch(code):
    for _ in range(3):
        try:
            r = requests.get(SINA.format(sym=sym(code), n=60), headers=H, timeout=15)
            d = r.json()
            if isinstance(d, list) and d:
                return d
        except Exception:                                     # noqa: BLE001
            time.sleep(0.5)
    return []


def main():
    codes = universe()
    print(f"采集 {len(codes)} 只")
    rows = []
    for i, c in enumerate(codes):
        for x in fetch(c):
            rows.append((c, x["day"], float(x["open"]), float(x["high"]), float(x["low"]),
                         float(x["close"]), float(x["volume"])))
        if i % 50 == 0:
            print(f"  {i}/{len(codes)}", flush=True)
    if not rows:
        print("无数据"); return
    df = pd.DataFrame(rows, columns=["code", "time", "open", "high", "low", "close", "volume"])
    df = df.drop_duplicates(["code", "time"])
    day = time.strftime("%Y-%m-%d")
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f"{day}.csv.gz")
    with gzip.open(path, "wt") as f:
        df.to_csv(f, index=False)
    print(f"写入 {path}：{len(df)} 行 / {df.code.nunique()} 只")


if __name__ == "__main__":
    main()
