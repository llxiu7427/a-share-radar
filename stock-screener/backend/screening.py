"""选股引擎：加载缓存 → 逐股跑策略链(AND/OR) → 过滤 → 实时行情富化"""
import time

from . import datasource, store, strategies


def run_screen(config: dict) -> dict:
    logic = config.get("logic") or []
    if not logic:
        raise ValueError("请至少选择一个策略")
    filters = config.get("filters") or {}

    min_days = int(filters.get("min_listed_days", 60) or 60)
    exclude_st = bool(filters.get("exclude_st", True))
    exclude_bj = bool(filters.get("exclude_bj", True))
    min_price = float(filters.get("min_price", 0) or 0)
    max_price = float(filters.get("max_price", 0) or 0)
    limit = min(int(filters.get("limit", 300) or 300), 2000)

    conds = []
    for c in logic:
        strat = strategies.get(c.get("strategy"))
        if strat is None:
            raise ValueError(f"未知策略: {c.get('strategy')}")
        conds.append((strat, c.get("params") or {}, c.get("op", "AND")))

    t0 = time.time()
    frames = store.load_all()
    names = store.get_names()
    results = []

    for code, df in frames.items():
        if len(df) < min_days:
            continue
        name = names.get(code, code)
        if exclude_st and ("ST" in name or "退" in name):
            continue
        if exclude_bj and code.startswith(("8", "4", "92")):
            continue
        last = df.iloc[-1]
        price = float(last["close"])
        if price <= 0 or float(last["volume"]) <= 0:
            continue
        if min_price and price < min_price:
            continue
        if max_price and price > max_price:
            continue

        combined = False
        hits, all_signals = [], {}
        for i, (strat, params, op) in enumerate(conds):
            r = strategies.run(df, strat["id"], params, code=code)
            hit = bool(r)
            if i == 0:
                combined = hit
            elif op == "AND":
                combined = combined and hit
            else:
                combined = combined or hit
            if hit:
                hits.append(strat["id"])
                all_signals[strat["id"]] = r
        if not combined:
            continue
        prev_close = float(df.iloc[-2]["close"]) if len(df) >= 2 else price
        results.append({
            "code": code,
            "name": name,
            "symbol": datasource.to_symbol(code),
            "price": round(price, 2),
            "change_pct": round((price / prev_close - 1) * 100, 2),
            "hits": hits,
            "signals": all_signals,
        })

    results.sort(key=lambda r: (-len(r["hits"]), -(r["change_pct"] or 0)))
    trimmed = results[:limit]

    quotes = {}
    if trimmed:
        try:
            quotes = datasource.fetch_quotes([r["symbol"] for r in trimmed])
        except Exception:
            quotes = {}
    for r in trimmed:
        q = quotes.get(r["symbol"]) or {}
        r.update({
            "price": round(q.get("price") or r["price"], 2),
            "change_pct": round(q.get("change_pct", r["change_pct"]), 2),
            "turnover": round(q.get("turnover", 0), 2) or None,
            "vol_ratio": round(q.get("vol_ratio", 0), 2) or None,
            "pe": round(q.get("pe", 0), 2) or None,
            "pb": round(q.get("pb", 0), 2) or None,
            "mktcap": round(q.get("mktcap", 0), 1) or None,
            "amplitude": round(q.get("amplitude", 0), 2) or None,
        })

    return {
        "results": trimmed,
        "stats": {
            "scanned": len(frames),
            "hit": len(results),
            "shown": len(trimmed),
            "elapsed": round(time.time() - t0, 2),
        },
    }


def kline_payload(code: str, days: int = 250) -> dict:
    frames = store.load_all()
    df = frames.get(code)
    if df is None or df.empty:
        raise KeyError(code)
    d = df.tail(min(int(days), len(df))).reset_index(drop=True)
    close = d["close"].astype(float)
    vol = d["volume"].astype(float)
    import numpy as np

    def ma_of(n):
        return [None if np.isnan(v) else round(float(v), 2)
                for v in close.rolling(n).mean()]

    mid, upper, lower = None, None, None
    if len(d) >= 20:
        from . import indicators as ind
        mid_, up_, lo_ = ind.boll(close, 20, 2.0)
        mid = [None if np.isnan(v) else round(float(v), 2) for v in mid_]
        upper = [None if np.isnan(v) else round(float(v), 2) for v in up_]
        lower = [None if np.isnan(v) else round(float(v), 2) for v in lo_]

    return {
        "code": code,
        "dates": [str(x) for x in d["date"]],
        # ECharts candlestick: [open, close, low, high]
        "ohlc": [[round(float(r["open"]), 2), round(float(r["close"]), 2),
                  round(float(r["low"]), 2), round(float(r["high"]), 2)]
                 for r in d.to_dict("records")],
        "volume": [float(v) for v in vol],
        "ma": {str(n): ma_of(n) for n in (5, 10, 20, 60)},
        "boll": {"upper": upper, "mid": mid, "lower": lower},
    }
