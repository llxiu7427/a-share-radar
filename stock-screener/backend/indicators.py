"""技术指标计算（pandas/numpy 向量化）"""
import numpy as np
import pandas as pd


def ma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9):
    """返回 (dif, dea, hist)"""
    dif = ema(close, fast) - ema(close, slow)
    dea = dif.ewm(span=signal, adjust=False).mean()
    hist = (dif - dea) * 2
    return dif, dea, hist


def rsi(close: pd.Series, n: int = 6) -> pd.Series:
    """Wilder 平滑 RSI"""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / n, min_periods=n, adjust=False).mean()
    rs = avg_gain / avg_loss
    r = 100 - 100 / (1 + rs)
    r = r.mask((avg_loss == 0) & (avg_gain > 0), 100.0)
    r = r.mask((avg_loss == 0) & (avg_gain == 0), 50.0)
    return r


def boll(close: pd.Series, n: int = 20, k: float = 2.0):
    """返回 (mid, upper, lower)"""
    mid = close.rolling(n).mean()
    std = close.rolling(n).std(ddof=0)
    upper = mid + k * std
    lower = mid - k * std
    return mid, upper, lower


def cross_up(a: pd.Series, b: pd.Series) -> pd.Series:
    """a 上穿 b"""
    return (a > b) & (a.shift(1) <= b.shift(1))


def limit_threshold(code: str) -> float:
    """按板块返回涨停幅度阈值（%）"""
    if code.startswith(("300", "301", "688", "689")):
        return 19.5
    if code.startswith(("8", "4", "92")):
        return 29.5
    return 9.5
