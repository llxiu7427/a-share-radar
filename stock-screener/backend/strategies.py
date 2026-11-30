"""策略库：每个策略 = 元数据(供前端渲染) + run(df, params) 判定函数"""
import numpy as np
import pandas as pd

from . import indicators as ind

# ---------------------------------------------------------------- 工具


def _r(x):
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return None


def _pct(v):
    return _r(v * 100)


def _last(s: pd.Series):
    return float(s.iloc[-1])


def _prep(df: pd.DataFrame):
    close = df["close"].astype(float)
    high = df["high"].astype(float)
    low = df["low"].astype(float)
    open_ = df["open"].astype(float)
    vol = df["volume"].astype(float)
    return close, high, low, open_, vol


def _min_len(df, n):
    return len(df) >= n


def _hit(summary, **signals):
    return {"summary": summary, "signals": signals}


def _miss():
    return None


# ---------------------------------------------------------------- 技术指标

def st_ma_golden_cross(df, p):
    fast, slow = int(p["fast"]), int(p["slow"])
    if not _min_len(df, slow + 2):
        return _miss()
    close, _, _, _, _ = _prep(df)
    mf, ms = ind.ma(close, fast), ind.ma(close, slow)
    if not ind.cross_up(mf, ms).iloc[-1]:
        return _miss()
    return _hit(
        f"{fast}日均线上穿{slow}日均线",
        快线=_r(_last(mf)), 慢线=_r(_last(ms)), 收盘价=_r(_last(close)))


def st_macd_golden_cross(df, p):
    fast, slow, sig = int(p["fast"]), int(p["slow"]), int(p["signal"])
    zero_below = bool(p["zero_below"])
    if not _min_len(df, slow + sig + 5):
        return _miss()
    close, _, _, _, _ = _prep(df)
    dif, dea, hist = ind.macd(close, fast, slow, sig)
    if not ind.cross_up(dif, dea).iloc[-1]:
        return _miss()
    if zero_below and _last(dif) >= 0:
        return _miss()
    tag = "（零轴下方）" if _last(dif) < 0 else ""
    return _hit(
        f"MACD金叉{tag}",
        DIF=_r(_last(dif)), DEA=_r(_last(dea)), MACD柱=_r(_last(hist)))


def st_rsi_oversold(df, p):
    period, thr = int(p["period"]), float(p["threshold"])
    turn_up, require_yang = bool(p["turn_up"]), bool(p["require_yang"])
    if not _min_len(df, period + 5):
        return _miss()
    close, _, _, open_, _ = _prep(df)
    r = ind.rsi(close, period)
    rn, rp = _last(r), float(r.iloc[-2])
    if rn >= thr:
        return _miss()
    if turn_up and rn <= rp:
        return _miss()
    if require_yang and _last(close) <= _last(open_):
        return _miss()
    return _hit(
        f"RSI{period}={rn:.1f} 超卖{'拐头' if turn_up else ''}",
        RSI=_r(rn), 阈值=thr)


def st_boll_breakout(df, p):
    period, k = int(p["period"]), float(p["std"])
    mode = p["mode"]
    if not _min_len(df, period + 3):
        return _miss()
    close, _, _, _, _ = _prep(df)
    mid, upper, lower = ind.boll(close, period, k)
    if mode == "upper":
        if not (ind.cross_up(close, upper).iloc[-1]):
            return _miss()
        return _hit("收盘价上穿布林上轨",
                    上轨=_r(_last(upper)), 中轨=_r(_last(mid)), 收盘=_r(_last(close)))
    # lower: 跌破下轨后收回
    if not (float(close.iloc[-2]) < float(lower.iloc[-2])
            and _last(close) > _last(lower)):
        return _miss()
    return _hit("跌破布林下轨后收回",
                下轨=_r(_last(lower)), 中轨=_r(_last(mid)), 收盘=_r(_last(close)))


def st_ma_support_bounce(df, p):
    period, tol = int(p["period"]), float(p["tolerance"])
    require_yang = bool(p["require_yang"])
    if not _min_len(df, period + 8):
        return _miss()
    close, _, low, open_, _ = _prep(df)
    m = ind.ma(close, period)
    mn = _last(m)
    if float(m.iloc[-6]) >= mn:          # 均线向上
        return _miss()
    if not (_last(low) <= mn * (1 + tol / 100) and
            _last(close) >= mn * (1 - tol / 100)):
        return _miss()
    if require_yang and _last(close) <= _last(open_):
        return _miss()
    dist = _pct(_last(close) / mn - 1)
    return _hit(
        f"回踩{period}日均线企稳（偏离{dist}%）",
        均线=_r(mn), 偏离=dist, 收盘=_r(_last(close)))


# ---------------------------------------------------------------- 量价

def st_volume_breakout(df, p):
    n = int(p["n"])
    vr, min_pct = float(p["vol_ratio"]), float(p["min_pct"])
    if not _min_len(df, n + 10):
        return _miss()
    close, high, _, open_, vol = _prep(df)
    prev_max = float(close.iloc[-n - 1:-1].max())
    if _last(close) <= prev_max:
        return _miss()
    v5 = float(vol.iloc[-6:-1].mean())
    if v5 <= 0 or _last(vol) < v5 * vr:
        return _miss()
    chg = _pct(_last(close) / float(close.iloc[-2]) - 1)
    if chg is None or chg < min_pct:
        return _miss()
    return _hit(
        f"放量突破{n}日新高，涨{chg}%",
        涨幅=chg, 量比=_r(_last(vol) / v5), **{f"前{n}日最高": _r(prev_max)})


def st_shrink_pullback(df, p):
    lb, gain = int(p["lookback"]), float(p["min_gain"])
    pb, shrink = float(p["pullback"]), float(p["shrink"])
    near_ma = int(p["near_ma"])
    if not _min_len(df, max(lb, near_ma) + 10):
        return _miss()
    close, high, low, _, vol = _prep(df)
    w_high = float(high.iloc[-lb:].max())
    w_low = float(low.iloc[-lb:].min())
    if w_low <= 0 or (w_high / w_low - 1) * 100 < gain:
        return _miss()
    pull = (w_high - _last(close)) / w_high * 100
    if pull < pb:
        return _miss()
    v3 = float(vol.iloc[-3:].mean())
    v20 = float(vol.iloc[-20:].mean())
    if v20 <= 0 or v3 > v20 * shrink:
        return _miss()
    m = ind.ma(close, near_ma)
    dist = abs(_last(close) / _last(m) - 1) * 100
    if dist > 3:
        return _miss()
    return _hit(
        f"{lb}日大涨{_r((w_high/w_low-1)*100)}%后缩量回调{pull:.1f}%",
        期间最大涨幅=_r((w_high / w_low - 1) * 100), 回调幅度=_r(pull),
        量比3vs20=_r(v3 / v20), **{f"距{near_ma}日线": _r(dist)})


# ---------------------------------------------------------------- 箱体震荡

def st_box_oscillation(df, p):
    n = int(p["n"])
    range_pct, margin = float(p["range_pct"]), float(p["margin"])
    mode = p["mode"]
    require_yang = bool(p["require_yang"])
    if not _min_len(df, n + 10):
        return _miss()
    close, high, low, open_, vol = _prep(df)
    hi = float(high.iloc[-n - 1:-1].max())   # 箱体区间不含今日
    lo = float(low.iloc[-n - 1:-1].min())
    mid_ = (hi + lo) / 2
    if mid_ <= 0:
        return _miss()
    span = (hi - lo) / mid_ * 100
    if span > range_pct:
        return _miss()
    pos = (_last(close) - lo) / (hi - lo) * 100 if hi > lo else 50.0
    box = {"箱体上沿": _r(hi), "箱体下沿": _r(lo), "区间幅度": _r(span), "箱内位置": _r(pos)}

    if mode == "bottom":
        if _last(close) > lo + (hi - lo) * margin / 100:
            return _miss()
        v5 = float(vol.iloc[-5:].mean())
        v20 = float(vol.iloc[-20:].mean())
        if v20 > 0 and v5 > v20 * float(p["vol_ratio"]):
            return _miss()
        if require_yang and _last(close) <= _last(open_):
            return _miss()
        return _hit(f"{n}日箱体震荡，现价贴近箱体下沿", **box)
    # breakout: 放量突破箱体上沿
    if _last(close) <= hi:
        return _miss()
    v5 = float(vol.iloc[-6:-1].mean())
    if v5 <= 0 or _last(vol) < v5 * float(p["break_vol_ratio"]):
        return _miss()
    return _hit(f"放量突破{n}日箱体上沿", **box)


# ---------------------------------------------------------------- 题材回调

def st_theme_pullback(df, p):
    lb = int(p["lookback"])
    min_gain, min_lim = float(p["min_gain"]), int(p["min_limit_days"])
    pb, shrink = float(p["pullback"]), float(p["shrink"])
    near_ma, ma_tol = int(p["near_ma"]), float(p["ma_tol"])
    if not _min_len(df, max(lb, near_ma) + 10):
        return _miss()
    close, high, low, _, vol = _prep(df)
    w = df.iloc[-lb:]
    w_high = float(high.iloc[-lb:].max())
    w_low = float(low.iloc[-lb:].min())
    max_gain = (w_high / w_low - 1) * 100 if w_low > 0 else 0.0

    thr = ind.limit_threshold(p["_code"])
    pct = close.pct_change() * 100
    limit_days = int((pct.iloc[-lb:] >= thr - 0.4).sum())

    strong = max_gain >= min_gain
    if min_lim > 0:
        strong = strong or limit_days >= min_lim
    if not strong:
        return _miss()

    pull = (w_high - _last(close)) / w_high * 100 if w_high > 0 else 0.0
    if pull < pb:
        return _miss()
    v3 = float(vol.iloc[-3:].mean())
    v20 = float(vol.iloc[-20:].mean())
    if v20 <= 0 or v3 > v20 * shrink:
        return _miss()
    m = ind.ma(close, near_ma)
    dist = abs(_last(close) / _last(m) - 1) * 100
    if dist > ma_tol:
        return _miss()
    return _hit(
        f"题材炒作后回调：{lb}日最大涨幅{max_gain:.1f}%（涨停{limit_days}天），已回调{pull:.1f}%",
        期间最大涨幅=_r(max_gain), 涨停天数=limit_days, 回调幅度=_r(pull),
        量比3vs20=_r(v3 / v20), **{f"距{near_ma}日线": _r(dist)})


# ---------------------------------------------------------------- 主线题材

def st_dragon_first_board(df, p):
    """见龙在田·首板突破：今日首板（昨日未涨停）+ 放量 + 突破N日新高"""
    n = int(p["n"])
    vr = float(p["vol_ratio"])
    need_high = bool(p["require_new_high"])
    if not _min_len(df, n + 10):
        return _miss()
    close, high, low, open_, vol = _prep(df)
    thr = ind.limit_threshold(p["_code"])
    pct = close.pct_change() * 100
    today, prev = float(pct.iloc[-1]), float(pct.iloc[-2])
    if today < thr - 0.4:
        return _miss()
    if prev >= thr - 0.4:          # 昨日已涨停 → 不是首板
        return _miss()
    v5 = float(vol.iloc[-6:-1].mean())
    if v5 <= 0 or _last(vol) < v5 * vr:
        return _miss()
    prev_high = float(close.iloc[-n - 1:-1].max())
    if need_high and _last(close) <= prev_high:
        return _miss()
    return _hit(
        f"首板放量{'突破'+str(n)+'日新高' if need_high else ''}（涨停{_r(today)}%，量比{_r(_last(vol)/v5)}）",
        涨停幅度=_r(today), 量比=_r(_last(vol) / v5),
        **{f"前{n}日最高": _r(prev_high)}, 收盘=_r(_last(close)))


# ---------------------------------------------------------------- 注册表

STRATEGIES = [
    {
        "id": "ma_golden_cross", "name": "均线金叉", "category": "技术指标",
        "description": "短期均线上穿长期均线，趋势转强信号",
        "params": [
            {"key": "fast", "label": "快线周期", "type": "int", "default": 5, "min": 2, "max": 60},
            {"key": "slow", "label": "慢线周期", "type": "int", "default": 10, "min": 5, "max": 120},
        ],
        "run": st_ma_golden_cross,
    },
    {
        "id": "macd_golden_cross", "name": "MACD金叉", "category": "技术指标",
        "description": "DIF 上穿 DEA，可选仅限零轴下方金叉（更稳）",
        "params": [
            {"key": "fast", "label": "快线", "type": "int", "default": 12, "min": 3, "max": 60},
            {"key": "slow", "label": "慢线", "type": "int", "default": 26, "min": 5, "max": 120},
            {"key": "signal", "label": "信号线", "type": "int", "default": 9, "min": 2, "max": 60},
            {"key": "zero_below", "label": "仅零轴下方金叉", "type": "bool", "default": True},
        ],
        "run": st_macd_golden_cross,
    },
    {
        "id": "rsi_oversold", "name": "RSI超卖反弹", "category": "技术指标",
        "description": "RSI 进入超卖区并拐头，博取反弹",
        "params": [
            {"key": "period", "label": "周期", "type": "int", "default": 6, "min": 2, "max": 30},
            {"key": "threshold", "label": "超卖阈值", "type": "float", "default": 30, "min": 5, "max": 50, "step": 1},
            {"key": "turn_up", "label": "要求RSI拐头向上", "type": "bool", "default": True},
            {"key": "require_yang", "label": "要求当日收阳", "type": "bool", "default": True},
        ],
        "run": st_rsi_oversold,
    },
    {
        "id": "boll_breakout", "name": "布林带突破", "category": "技术指标",
        "description": "收盘上穿布林上轨（强势）或跌破下轨后收回（超跌反弹）",
        "params": [
            {"key": "period", "label": "周期", "type": "int", "default": 20, "min": 5, "max": 120},
            {"key": "std", "label": "标准差倍数", "type": "float", "default": 2.0, "min": 1.0, "max": 3.5, "step": 0.1},
            {"key": "mode", "label": "模式", "type": "select", "default": "upper",
             "options": [{"value": "upper", "label": "上穿上轨"}, {"value": "lower", "label": "下轨收回"}]},
        ],
        "run": st_boll_breakout,
    },
    {
        "id": "ma_support_bounce", "name": "均线支撑反弹", "category": "技术指标",
        "description": "上升均线附近缩量回踩企稳",
        "params": [
            {"key": "period", "label": "均线周期", "type": "int", "default": 20, "min": 5, "max": 120},
            {"key": "tolerance", "label": "容差(%)", "type": "float", "default": 2.0, "min": 0.5, "max": 5, "step": 0.5},
            {"key": "require_yang", "label": "要求当日收阳", "type": "bool", "default": True},
        ],
        "run": st_ma_support_bounce,
    },
    {
        "id": "volume_breakout", "name": "放量突破", "category": "量价策略",
        "description": "放量创N日新高，量价齐升（改 min_pct 可当涨停初动用）",
        "params": [
            {"key": "n", "label": "新高窗口(日)", "type": "int", "default": 60, "min": 10, "max": 250},
            {"key": "vol_ratio", "label": "量能倍数", "type": "float", "default": 2.0, "min": 1.0, "max": 10, "step": 0.1},
            {"key": "min_pct", "label": "最小涨幅(%)", "type": "float", "default": 3.0, "min": 0, "max": 20, "step": 0.5},
        ],
        "run": st_volume_breakout,
    },
    {
        "id": "shrink_pullback", "name": "缩量回调", "category": "量价策略",
        "description": "前期大涨后缩量回调至均线附近（右侧低吸）",
        "params": [
            {"key": "lookback", "label": "观察窗口(日)", "type": "int", "default": 30, "min": 15, "max": 120},
            {"key": "min_gain", "label": "期间最小涨幅(%)", "type": "float", "default": 20, "min": 5, "max": 200, "step": 5},
            {"key": "pullback", "label": "最小回调幅度(%)", "type": "float", "default": 8, "min": 3, "max": 50, "step": 1},
            {"key": "shrink", "label": "缩量系数", "type": "float", "default": 0.7, "min": 0.2, "max": 1.0, "step": 0.05},
            {"key": "near_ma", "label": "回踩均线", "type": "int", "default": 20, "min": 5, "max": 60},
        ],
        "run": st_shrink_pullback,
    },
    {
        "id": "box_oscillation", "name": "箱体震荡", "category": "箱体震荡",
        "description": "N日窄幅箱体：底部介入（下沿附近缩量）或放量突破上沿",
        "params": [
            {"key": "n", "label": "箱体窗口(日)", "type": "int", "default": 60, "min": 20, "max": 180},
            {"key": "range_pct", "label": "最大区间幅度(%)", "type": "float", "default": 20, "min": 5, "max": 40, "step": 1},
            {"key": "mode", "label": "模式", "type": "select", "default": "bottom",
             "options": [{"value": "bottom", "label": "下沿附近介入"}, {"value": "breakout", "label": "放量突破上沿"}]},
            {"key": "margin", "label": "距下沿容差(%)", "type": "float", "default": 3, "min": 0.5, "max": 10, "step": 0.5},
            {"key": "require_yang", "label": "要求当日收阳", "type": "bool", "default": False},
            {"key": "vol_ratio", "label": "量能上限系数(底部模式)", "type": "float", "default": 1.2, "min": 0.5, "max": 3, "step": 0.1},
            {"key": "break_vol_ratio", "label": "突破量能倍数", "type": "float", "default": 1.5, "min": 1.0, "max": 8, "step": 0.1},
        ],
        "run": st_box_oscillation,
    },
    {
        "id": "theme_pullback", "name": "题材炒作回调", "category": "题材回调",
        "description": "近期被炒作大涨（含涨停）的题材股，回调至均线附近缩量企稳——回归均值后的二次机会",
        "params": [
            {"key": "lookback", "label": "观察窗口(日)", "type": "int", "default": 60, "min": 20, "max": 180},
            {"key": "min_gain", "label": "期间最大涨幅(%)", "type": "float", "default": 30, "min": 10, "max": 300, "step": 5},
            {"key": "min_limit_days", "label": "涨停天数下限(0=不看)", "type": "int", "default": 0, "min": 0, "max": 10},
            {"key": "pullback", "label": "最小回调幅度(%)", "type": "float", "default": 12, "min": 5, "max": 60, "step": 1},
            {"key": "shrink", "label": "缩量系数", "type": "float", "default": 0.7, "min": 0.2, "max": 1.0, "step": 0.05},
            {"key": "near_ma", "label": "回踩均线", "type": "int", "default": 30, "min": 5, "max": 60},
            {"key": "ma_tol", "label": "均线偏离容差(%)", "type": "float", "default": 3, "min": 1, "max": 8, "step": 0.5},
        ],
        "run": st_theme_pullback,
    },
    {
        "id": "dragon_first_board", "name": "见龙在田·首板突破", "category": "主线题材",
        "description": "首板（今日涨停、昨日未涨停）+ 放量，可选要求突破N日新高。先用「主线雷达」确认题材层级，再从这里挑票",
        "params": [
            {"key": "n", "label": "新高窗口(日)", "type": "int", "default": 60, "min": 20, "max": 250},
            {"key": "vol_ratio", "label": "量能倍数", "type": "float", "default": 1.5, "min": 1.0, "max": 5.0, "step": 0.1},
            {"key": "require_new_high", "label": "要求突破新高(更严)", "type": "bool", "default": False},
        ],
        "run": st_dragon_first_board,
    },
]

_BY_ID = {s["id"]: s for s in STRATEGIES}


def get(sid):
    return _BY_ID.get(sid)


def meta_list():
    return [{k: v for k, v in s.items() if k != "run"} for s in STRATEGIES]


def run(df: pd.DataFrame, sid: str, params: dict, code: str = ""):
    """执行单个策略，返回 None 或 {summary, signals}"""
    strat = _BY_ID.get(sid)
    if strat is None:
        return None
    p = {k: params.get(k, v["default"]) for k, v in [
        (x["key"], x) for x in strat["params"]]}
    p["_code"] = code
    try:
        return strat["run"](df, p)
    except Exception:
        return None
