"""历史回测与参数寻优

方法：
- 信号日 = 收盘后满足策略条件的那一天（只用当日及之前数据，无未来函数）
- 入场 = 次日开盘价（贴近真实执行：收盘后选股，次日开盘买）
- 持仓 H 日后以收盘价退出，统计：胜率、平均/中位收益、平均最大涨幅、平均最大回撤、盈亏比
- 三段稳定性：把全部信号按时间均分为 3 段，要求每段胜率都不崩 → 防参数过拟合
- 同时计算全市场同期基准（同日随机买入）用于对比超额
"""
import itertools
import threading
import time

import numpy as np
import pandas as pd

from . import store, strategies

# ---------------------------------------------------------------- 状态

_state = {
    "status": "idle",      # idle | running | done | error
    "phase": "",
    "done": 0,
    "total": 0,
    "current": "",
    "message": "",
    "elapsed": 0.0,
    "result": None,
    "error": None,
}
_lock = threading.Lock()
_thread = None


def get_state() -> dict:
    with _lock:
        return dict(_state)


def _set(**kw):
    with _lock:
        _state.update(**kw)


def start_backtest(payload: dict) -> dict:
    global _thread
    with _lock:
        if _state["status"] == "running":
            return dict(_state)
        _state.update(status="running", phase="准备数据", done=0, total=0,
                      current="", message="", result=None, error=None, elapsed=0.0)
    sid = payload.get("strategy")
    horizon = int(payload.get("horizon", 10))
    top_n = int(payload.get("top_n", 15))
    _thread = threading.Thread(target=_run, args=(sid, horizon, top_n), daemon=True)
    _thread.start()
    return get_state()


# ---------------------------------------------------------------- 参数网格

GRIDS = {
    "box_oscillation": {
        "n": [30, 60, 90],
        "range_pct": [10, 15, 20, 25],
        "mode": ["bottom", "breakout"],
        "margin": [2, 4],
        "require_yang": [False, True],
        "vol_ratio": [1.0, 1.5],
        "break_vol_ratio": [1.5, 2.0, 3.0],
    },
    "dragon_first_board": {
        "n": [60, 120],
        "vol_ratio": [1.2, 1.5, 2.0],
        "require_new_high": [True, False],
    },
    "theme_pullback": {
        "lookback": [30, 60],
        "min_gain": [20, 30, 40],
        "min_limit_days": [0, 2],
        "pullback": [10, 15, 20],
        "shrink": [0.6, 0.8],
        "near_ma": [20, 30],
    },
    "volume_breakout": {
        "n": [20, 40, 60, 90],
        "vol_ratio": [1.5, 2.0, 2.5, 3.0],
        "min_pct": [2, 3, 5, 7],
    },
    "shrink_pullback": {
        "lookback": [20, 30, 60],
        "min_gain": [15, 20, 30],
        "pullback": [5, 8, 12],
        "shrink": [0.5, 0.7, 0.9],
        "near_ma": [20],
    },
    "ma_golden_cross": {
        "fast": [3, 5, 10],
        "slow": [10, 20, 30, 60],
    },
    "macd_golden_cross": {
        "zero_below": [True, False],
    },
    "rsi_oversold": {
        "period": [6, 9, 14],
        "threshold": [20, 25, 30, 35],
        "turn_up": [True, False],
        "require_yang": [True, False],
    },
    "boll_breakout": {
        "period": [20, 30],
        "std": [1.5, 2.0, 2.5],
        "mode": ["upper", "lower"],
    },
    "ma_support_bounce": {
        "period": [10, 20, 30, 60],
        "tolerance": [1, 2, 3],
        "require_yang": [True, False],
    },
}


def expand_grid(sid: str) -> list:
    """笛卡尔展开网格；箱体策略按模式剔除无关组合；params 含全部默认键"""
    strat = strategies.get(sid)
    defaults = {p["key"]: p["default"] for p in strat["params"]}
    g = GRIDS[sid]
    combos = []
    for prod in itertools.product(*(g[k] for k in g)):
        p = dict(defaults)
        p.update(dict(zip(g.keys(), prod)))
        if sid == "box_oscillation":
            if p["mode"] == "breakout" and (
                    p["margin"] != 2 or p["require_yang"] is not False
                    or p["vol_ratio"] != 1.0):
                continue
            if p["mode"] == "bottom" and p["break_vol_ratio"] != 1.5:
                continue
        combos.append(p)
    return combos


# ---------------------------------------------------------------- 特征缓存

class _F:
    """单只股票的向量化特征（惰性缓存）"""

    def __init__(self, df: pd.DataFrame, code: str):
        self.df = df
        self.c = df["close"].astype(float).to_numpy()
        self.o = df["open"].astype(float).to_numpy()
        self.h = df["high"].astype(float).to_numpy()
        self.l = df["low"].astype(float).to_numpy()
        self.v = df["volume"].astype(float).to_numpy()
        self.n = len(self.c)
        self.thr = 19.5 if code.startswith(("300", "301", "688", "689")) else 9.5
        self._m = {}

    def _g(self, key, fn):
        v = self._m.get(key)
        if v is None:
            v = fn()
            self._m[key] = v
        return v

    def ma(self, w):
        return self._g(("ma", w), lambda: pd.Series(self.c).rolling(w).mean().to_numpy())

    def rmax_h(self, w):
        return self._g(("mxh", w), lambda: pd.Series(self.h).rolling(w).max().to_numpy())

    def rmax_c(self, w):
        return self._g(("mxc", w), lambda: pd.Series(self.c).rolling(w).max().to_numpy())

    def rmin_l(self, w):
        return self._g(("mnl", w), lambda: pd.Series(self.l).rolling(w).min().to_numpy())

    def rmean_v(self, w):
        return self._g(("mv", w), lambda: pd.Series(self.v).rolling(w).mean().to_numpy())

    def rstd_c(self, w):
        return self._g(("sc", w), lambda: pd.Series(self.c).rolling(w).std(ddof=0).to_numpy())

    def rsum(self, a, w):
        return pd.Series(a).rolling(w).sum().to_numpy()

    def ema_a(self, a, w):
        return pd.Series(a).ewm(span=w, adjust=False).mean().to_numpy()

    def rsi(self, w):
        def _calc():
            d = np.diff(self.c, prepend=self.c[0])
            g = np.clip(d, 0, None)
            ls = np.clip(-d, 0, None)
            ag = pd.Series(g).ewm(alpha=1.0 / w, adjust=False).mean().to_numpy()
            al = pd.Series(ls).ewm(alpha=1.0 / w, adjust=False).mean().to_numpy()
            r = np.full(self.n, 50.0)
            mask = al > 0
            r[mask] = 100 - 100 / (1 + ag[mask] / al[mask])
            r[(al == 0) & (ag > 0)] = 100.0
            return r
        return self._g(("rsi", w), _calc)

    def ret(self):
        def _calc():
            out = np.zeros(self.n)
            out[1:] = self.c[1:] / self.c[:-1] - 1.0
            return out
        return self._g(("ret",), _calc)

    @staticmethod
    def prev(a):
        out = np.empty_like(a, dtype=float)
        out[0] = np.nan
        out[1:] = a[:-1]
        return out

    @staticmethod
    def shift(a, k):
        return pd.Series(a).shift(k).to_numpy()


# ---------------------------------------------------------------- 信号函数（向量化，与实盘策略一致）

def _sig_ma_golden_cross(F, p):
    mf, ms = F.ma(int(p["fast"])), F.ma(int(p["slow"]))
    return (mf > ms) & (F.prev(mf) <= F.prev(ms))


def _sig_macd_golden_cross(F, p):
    dif = F.ema_a(F.c, int(p["fast"])) - F.ema_a(F.c, int(p["slow"]))
    dea = F.ema_a(dif, int(p["signal"]))
    s = (dif > dea) & (F.prev(dif) <= F.prev(dea))
    if p["zero_below"]:
        s = s & (dif < 0)
    return s


def _sig_rsi_oversold(F, p):
    r = F.rsi(int(p["period"]))
    s = r < float(p["threshold"])
    if p["turn_up"]:
        s = s & (r > F.prev(r))
    if p["require_yang"]:
        s = s & (F.c > F.o)
    return s


def _sig_boll_breakout(F, p):
    mid = F.ma(int(p["period"]))
    k = float(p["std"])
    up, lo = mid + k * F.rstd_c(int(p["period"])), mid - k * F.rstd_c(int(p["period"]))
    if p["mode"] == "upper":
        return (F.c > up) & (F.prev(F.c) <= F.prev(up))
    return (F.prev(F.c) < F.prev(lo)) & (F.c > lo)


def _sig_ma_support_bounce(F, p):
    w, tol = int(p["period"]), float(p["tolerance"]) / 100
    m = F.ma(w)
    s = (m > F.shift(m, 5)) & (F.l <= m * (1 + tol)) & (F.c >= m * (1 - tol))
    if p["require_yang"]:
        s = s & (F.c > F.o)
    return s


def _sig_volume_breakout(F, p):
    prev_max = F.prev(F.rmax_c(int(p["n"])))
    prev_v5 = F.prev(F.rmean_v(5))
    return ((F.c > prev_max)
            & (F.v >= prev_v5 * float(p["vol_ratio"]))
            & (F.ret() * 100 >= float(p["min_pct"])))


def _sig_shrink_pullback(F, p):
    lb = int(p["lookback"])
    hi, lo = F.rmax_h(lb), F.rmin_l(lb)
    s = ((hi / lo - 1) * 100 >= float(p["min_gain"]))
    s &= ((hi - F.c) / hi * 100 >= float(p["pullback"]))
    s &= (F.rmean_v(3) <= F.rmean_v(20) * float(p["shrink"]))
    s &= (np.abs(F.c / F.ma(int(p["near_ma"])) - 1) * 100 <= 3)
    return s


def _sig_box_oscillation(F, p):
    n, rp = int(p["n"]), float(p["range_pct"])
    hi = F.prev(F.rmax_h(n))
    lo = F.prev(F.rmin_l(n))
    mid = (hi + lo) / 2
    box = (hi - lo) / mid * 100 <= rp
    if p["mode"] == "bottom":
        s = box & (F.c <= lo + (hi - lo) * float(p["margin"]) / 100)
        s &= (F.rmean_v(5) <= F.rmean_v(20) * float(p["vol_ratio"]))
        if p["require_yang"]:
            s = s & (F.c > F.o)
        return s
    s = box & (F.c > hi)
    s &= (F.v >= F.prev(F.rmean_v(5)) * float(p["break_vol_ratio"]))
    return s


def _sig_theme_pullback(F, p):
    lb = int(p["lookback"])
    hi, lo = F.rmax_h(lb), F.rmin_l(lb)
    gain_ok = (hi / lo - 1) * 100 >= float(p["min_gain"])
    if int(p["min_limit_days"]) > 0:
        lim = F.rsum((F.ret() * 100 >= F.thr - 0.4).astype(float), lb)
        gain_ok = gain_ok | (lim >= int(p["min_limit_days"]))
    s = gain_ok
    s &= ((hi - F.c) / hi * 100 >= float(p["pullback"]))
    s &= (F.rmean_v(3) <= F.rmean_v(20) * float(p["shrink"]))
    s &= (np.abs(F.c / F.ma(int(p["near_ma"])) - 1) * 100 <= float(p["ma_tol"]))
    return s


def _sig_dragon_first_board(F, p):
    ret = F.ret() * 100
    s = (ret >= F.thr - 0.4) & (F.prev(ret) < F.thr - 0.4)   # 今日首板
    s &= F.v >= F.prev(F.rmean_v(5)) * float(p["vol_ratio"])  # 放量
    if p["require_new_high"]:
        s &= F.c > F.prev(F.rmax_c(int(p["n"])))             # 突破N日新高
    return s


SIGNAL_FUNCS = {
    "ma_golden_cross": _sig_ma_golden_cross,
    "macd_golden_cross": _sig_macd_golden_cross,
    "rsi_oversold": _sig_rsi_oversold,
    "boll_breakout": _sig_boll_breakout,
    "ma_support_bounce": _sig_ma_support_bounce,
    "volume_breakout": _sig_volume_breakout,
    "shrink_pullback": _sig_shrink_pullback,
    "box_oscillation": _sig_box_oscillation,
    "theme_pullback": _sig_theme_pullback,
    "dragon_first_board": _sig_dragon_first_board,
}


# ---------------------------------------------------------------- 主流程

def _process_stock(df, code, sid, grid, horizon, acc, base):
    F = _F(df, code)
    n = F.n
    en = F.prev(F.o)                       # en[t] = open[t+1]（次日开盘买入）
    cH = F.shift(F.c, -horizon)            # 持仓H日收盘价
    hi = F.shift(pd.Series(F.h).rolling(horizon, min_periods=horizon)
                 .max().to_numpy(), -horizon)   # max h[t+1..t+H]
    lo = F.shift(pd.Series(F.l).rolling(horizon, min_periods=horizon)
                 .min().to_numpy(), -horizon)
    fwd_ret = cH / en - 1.0
    fwd_gain = hi / en - 1.0
    fwd_dd = lo / en - 1.0
    valid = np.isfinite(fwd_ret) & (en > 0)
    bi = np.where(valid)[0][::5]
    base["ret"].extend(fwd_ret[bi].tolist())

    darr = df["date"].to_numpy()
    for k, params in enumerate(grid):
        try:
            sig = SIGNAL_FUNCS[sid](F, params)
        except Exception:
            continue
        idx = np.where(sig & valid)[0]
        if len(idx) == 0:
            continue
        a = acc[k]
        a["ret"].extend(fwd_ret[idx].tolist())
        a["gain"].extend(fwd_gain[idx].tolist())
        a["dd"].extend(fwd_dd[idx].tolist())
        a["date"].extend(darr[idx].tolist())


def _aggregate(grid, acc, base, horizon, top_n):
    brets = np.array(base["ret"])
    baseline = {
        "signals": int(len(brets)),
        "win_rate": round(float((brets > 0).mean()) * 100, 2),
        "win_rate2": round(float((brets > 0.02).mean()) * 100, 2),
        "avg_ret": round(float(brets.mean()) * 100, 2),
        "median_ret": round(float(np.median(brets)) * 100, 2),
    }
    combos = []
    for params, a in zip(grid, acc):
        if not a["ret"]:
            continue
        rets = np.array(a["ret"])
        gains = np.array(a["gain"])
        dds = np.array(a["dd"])
        dates = a["date"]
        n_sig = len(rets)
        pos, neg = rets[rets > 0], rets[rets < 0]
        pf = float(pos.sum() / abs(neg.sum())) if len(neg) else None
        order = np.argsort(dates)
        segs = []
        for b in range(3):
            seg = rets[order[b * n_sig // 3:(b + 1) * n_sig // 3]]
            segs.append({"n": int(len(seg)),
                         "win": float((seg > 0).mean()) * 100 if len(seg) else 0.0})
        stable = (n_sig >= 50
                  and all(s["n"] >= 10 and s["win"] >= 45 for s in segs))
        combos.append({
            "params": params,
            "signals": n_sig,
            "win_rate": round(float((rets > 0).mean()) * 100, 2),
            "win_rate2": round(float((rets > 0.02).mean()) * 100, 2),
            "avg_ret": round(float(rets.mean()) * 100, 2),
            "median_ret": round(float(np.median(rets)) * 100, 2),
            "avg_max_gain": round(float(gains.mean()) * 100, 2),
            "avg_max_dd": round(float(dds.mean()) * 100, 2),
            "profit_factor": round(pf, 2) if pf is not None else None,
            "segs": [round(s["win"], 1) for s in segs],
            "seg_n": [s["n"] for s in segs],
            "stable": stable,
        })
    combos.sort(key=lambda x: -x["win_rate"])
    shown = combos[:top_n] if top_n else combos
    return {"baseline": baseline, "horizon": horizon, "combos": shown,
            "total_combos": len(combos)}


def _run(sid: str, horizon: int, top_n: int):
    t0 = time.time()
    try:
        strat = strategies.get(sid)
        if strat is None:
            raise ValueError("未知策略")
        if sid not in SIGNAL_FUNCS:
            raise ValueError("该策略暂不支持回测")
        grid = expand_grid(sid)
        frames = store.load_all()
        names = store.get_names()
        _set(phase="扫描历史信号", total=len(frames), done=0,
             message=f"{strat['name']} · {len(grid)} 组参数 · 持有{horizon}日 · 次日开盘买入")
        acc = [{"ret": [], "gain": [], "dd": [], "date": []} for _ in grid]
        base = {"ret": []}
        scanned = 0
        for i, (code, df) in enumerate(frames.items()):
            if len(df) < 150:
                continue
            name = names.get(code, code)
            if "ST" in name or "退" in name or code.startswith(("8", "4", "92")):
                continue
            scanned += 1
            _process_stock(df, code, sid, grid, horizon, acc, base)
            if i % 40 == 0:
                _set(done=i + 1, current=f"{name}({code})",
                     elapsed=round(time.time() - t0, 1))
        result = _aggregate(grid, acc, base, horizon, top_n)
        _set(status="done", phase="", done=len(frames), total=len(frames),
             current="", elapsed=round(time.time() - t0, 1),
             message=f"完成：扫描 {scanned} 只，用时 {round(time.time() - t0, 1)}s",
             result=result)
    except Exception as e:  # noqa: BLE001
        _set(status="error", error=str(e), elapsed=round(time.time() - t0, 1))
