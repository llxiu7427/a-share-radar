"""数据源：新浪(股票列表) + 腾讯(前复权日线/实时行情) + 新浪akshare日线兜底"""
import json
import threading
import time
from datetime import datetime, timedelta

import pandas as pd
import requests

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
HEADERS = {"User-Agent": UA}
SINA_HEADERS = {**HEADERS, "Referer": "https://finance.sina.com.cn"}

_session = requests.Session()
_session.headers.update(HEADERS)


def _get(url: str, headers=None, retries: int = 3, timeout: int = 12):
    for i in range(retries):
        try:
            r = _session.get(url, headers=headers or HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r
            if r.status_code in (403, 429, 501):
                return None  # 被限流/拦截，重试无意义
        except Exception:
            pass
        time.sleep(0.4 * (i + 1))
    return None


def to_symbol(code: str) -> str:
    if code.startswith("6"):
        return "sh" + code
    if code.startswith(("8", "4", "92")):
        return "bj" + code
    return "sz" + code


# ---------------------------------------------------------------- 股票列表

def fetch_stock_list():
    """新浪沪深A股列表（含北交所），分页抓取。返回 [{code,name,symbol}]"""
    stocks = []
    page = 1
    while page <= 120:
        url = ("https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/"
               "Market_Center.getHQNodeData?page={page}&num=100&sort=symbol&asc=1&node=hs_a")
        r = _get(url.format(page=page), headers=SINA_HEADERS)
        if r is None:
            raise RuntimeError("股票列表接口不可用（新浪）")
        text = r.text.strip()
        if not text or text in ("null", "[]"):
            break
        try:
            data = json.loads(text)
        except Exception:
            break
        if not data:
            break
        for item in data:
            code = str(item.get("code", "")).strip()
            name = str(item.get("name", "")).strip()
            sym = str(item.get("symbol", "")).strip()
            if code and name and sym:
                stocks.append({"code": code, "name": name, "symbol": sym})
        if len(data) < 100:
            break
        page += 1
        time.sleep(0.15)
    return stocks


# ---------------------------------------------------------------- 日线

_TENCENT_URLS = {
    "tencent": "https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param={sym},day,,,{count},qfq",
    "tencent_proxy": "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/fqkline/get?param={sym},day,,,{count},qfq",
}
_SOURCE_PRIORITY = ["tencent", "tencent_proxy", "sina"]
_SWITCH_AFTER = 6
_source_health = {k: 0 for k in _SOURCE_PRIORITY}   # 连续失败次数
_source_lock = threading.Lock()
_ak = None


def _ordered_sources():
    return [s for s in _SOURCE_PRIORITY if _source_health[s] < _SWITCH_AFTER] + \
           [s for s in _SOURCE_PRIORITY if _source_health[s] >= _SWITCH_AFTER]


def _parse_tencent(r):
    """解析腾讯 fqkline 响应；限流/异常返回 None"""
    if r is None:
        return None
    txt = r.text
    if not txt or txt.lstrip().startswith("<"):
        return None  # WAF / HTML 页面
    try:
        j = r.json()
    except Exception:
        return None
    data = j.get("data") or {}
    if not isinstance(data, dict) or not data:
        return None
    d = data.get(next(iter(data))) or {}
    rows = d.get("qfqday") or d.get("day") or []
    if not rows:
        return None
    recs = []
    for row in rows:
        try:
            recs.append({
                "date": str(row[0]),
                "open": float(row[1]),
                "close": float(row[2]),
                "high": float(row[3]),
                "low": float(row[4]),
                "volume": float(row[5]),
            })
        except (ValueError, IndexError, TypeError):
            continue
    if not recs:
        return None
    df = pd.DataFrame(recs)
    return df.drop_duplicates(subset="date").sort_values("date").reset_index(drop=True)


def _fetch_sina(symbol: str, count: int):
    """新浪日线兜底（akshare 解密），较慢"""
    global _ak
    if _ak is None:
        try:
            import akshare as ak  # noqa: PLC0415
            _ak = ak
        except Exception:
            return None
    end = datetime.now()
    start = end - timedelta(days=int(count * 1.7) + 30)
    try:
        df = _ak.stock_zh_a_daily(
            symbol=symbol,
            start_date=start.strftime("%Y%m%d"),
            end_date=end.strftime("%Y%m%d"),
            adjust="qfq")
    except Exception:
        return None
    if df is None or df.empty:
        return None
    df = df[["date", "open", "high", "low", "close", "volume"]].copy()
    df["date"] = df["date"].astype(str)
    return df.sort_values("date").reset_index(drop=True).tail(count)


def fetch_kline(symbol: str, count: int = 400):
    """多源自动降级：腾讯主站 → 腾讯镜像 → 新浪。返回 DataFrame 或 None"""
    for name in _ordered_sources():
        df = None
        try:
            if name == "sina":
                df = _fetch_sina(symbol, count)
            else:
                url = _TENCENT_URLS[name].format(sym=symbol, count=count)
                df = _parse_tencent(_get(url))
        except Exception:
            df = None
        with _source_lock:
            if df is not None and not df.empty:
                _source_health[name] = 0
                return df
            _source_health[name] += 1
        time.sleep(0.05)
    return None


def fetch_latest_trade_date() -> str:
    """以上证指数最近交易日为基准"""
    df = fetch_kline("sh000001", count=5)
    if df is not None and not df.empty:
        return str(df.iloc[-1]["date"])
    return time.strftime("%Y-%m-%d")


# ---------------------------------------------------------------- 实时行情

def _f(x):
    try:
        return float(x)
    except (ValueError, TypeError):
        return 0.0


def fetch_quotes(symbols, chunk: int = 60):
    """腾讯实时行情批量查询。返回 {symbol: {name,price,prev_close,change_pct,turnover,
    vol_ratio,pe,pb,mktcap,float_mktcap,amplitude,avg_price}}"""
    out = {}
    for i in range(0, len(symbols), chunk):
        batch = symbols[i:i + chunk]
        url = "https://qt.gtimg.cn/q=" + ",".join(batch)
        r = _get(url)
        if r is None:
            continue
        r.encoding = "gbk"
        for line in r.text.split(";"):
            line = line.strip()
            if not line or "=" not in line:
                continue
            var, payload = line.split("=", 1)
            sym = var.replace("v_", "").strip()
            f = payload.strip().strip('"').split("~")
            if len(f) < 50:
                continue
            out[sym] = {
                "name": f[1],
                "price": _f(f[3]),
                "prev_close": _f(f[4]),
                "open": _f(f[5]),
                "volume": _f(f[6]),
                "quote_time": f[30] if len(f) > 30 else "",
                "change": _f(f[31]) if len(f) > 31 else 0.0,
                "change_pct": _f(f[32]) if len(f) > 32 else 0.0,
                "high": _f(f[33]) if len(f) > 33 else 0.0,
                "low": _f(f[34]) if len(f) > 34 else 0.0,
                "turnover": _f(f[38]) if len(f) > 38 else 0.0,      # 换手率%
                "pe": _f(f[39]) if len(f) > 39 else 0.0,            # 市盈率TTM
                "amplitude": _f(f[43]) if len(f) > 43 else 0.0,     # 振幅%
                "float_mktcap": _f(f[44]) if len(f) > 44 else 0.0,  # 流通市值(亿)
                "mktcap": _f(f[45]) if len(f) > 45 else 0.0,        # 总市值(亿)
                "pb": _f(f[46]) if len(f) > 46 else 0.0,            # 市净率
                "vol_ratio": _f(f[49]) if len(f) > 49 else 0.0,     # 量比
                "avg_price": _f(f[51]) if len(f) > 51 else 0.0,
            }
        time.sleep(0.1)
    return out
