"""K线数据（抽屉用）"""
from . import store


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
        "ohlc": [[round(float(r["open"]), 2), round(float(r["close"]), 2),
                  round(float(r["low"]), 2), round(float(r["high"]), 2)]
                 for r in d.to_dict("records")],
        "volume": [float(v) for v in vol],
        "ma": {str(n): ma_of(n) for n in (5, 10, 20, 60)},
        "boll": {"upper": upper, "mid": mid, "lower": lower},
    }
