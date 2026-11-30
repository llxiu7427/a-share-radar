"""见龙在田 · 主线雷达

把「找主线五步法」里能数据化的部分落到日线上：
  第2步 首日异动  → 涨停家数 / 首板数 / 板块指数带量突破前高
  第3步 容量中军  → 百亿、五百亿市值成员及其涨幅
  第4步 老龙异动  → 60日内≥3板的"老人气龙"今日是否放量异动
  第5步 次日验证  → 空间龙竞价溢价、昨日首板活口留存率、中军负反馈

独立模块，只依赖 pandas / numpy / sqlite3，FastAPI 与命令行脚本共用。
第1步「消息级别」无法从行情推断，由调用方用 msg 参数人工标注。
"""
import os
import sqlite3
import threading

import numpy as np
import pandas as pd

from . import sectors

BIG_CAP_1 = 100.0     # 百亿：中军及格线
BIG_CAP_2 = 500.0     # 五百亿：大主线门槛
BIG_AMT = 8.0         # 离线兜底：成交额≥8亿视作"装得下资金"
MSG_SCORE = {"S": 20, "A": 16, "B": 10, "C": 4}
GRADE = [(80, "主线确认"), (65, "主线候选"), (50, "观察"), (0, "放弃")]


def vol_factor(code: str) -> float:
    """库内 688/689 的成交量单位是股，其余为手（腾讯接口差异），统一折算到"手"口径"""
    return 1.0 if code.startswith(("688", "689")) else 100.0


def limit_threshold(code: str) -> float:
    if code.startswith(("300", "301", "688", "689")):
        return 19.5
    if code.startswith(("8", "4", "92")):
        return 29.5
    return 9.5


# ---------------------------------------------------------------- 数据

class Market:
    def __init__(self, db, days=None):
        """days: 只载入最近 N 个交易日（默认全量）。雷达只需要 ~150 日，限定窗口可大幅省内存"""
        if not os.path.exists(db):
            raise FileNotFoundError(f"找不到数据库：{db}")
        conn = sqlite3.connect(db)
        sql = "SELECT code,date,open,close,volume FROM daily"
        params = ()
        if days:
            cutoff = conn.execute(
                "SELECT MIN(date) FROM (SELECT DISTINCT date FROM daily ORDER BY date DESC LIMIT ?)",
                (int(days),)).fetchone()[0]
            sql += " WHERE date >= ?"
            params = (cutoff,)
        sql += " ORDER BY code,date"
        self.df = pd.read_sql_query(sql, conn, params=params)
        self.names = dict(conn.execute("SELECT code,name FROM names").fetchall())
        conn.close()
        self.df["date"] = pd.to_datetime(self.df["date"])
        self.piv = {k: self.df.pivot_table(index="date", columns="code", values=k)
                    for k in ("open", "close", "volume")}
        del self.df
        self.dates = list(self.piv["close"].index)
        self.pct = self.piv["close"].pct_change(fill_method=None) * 100
        self.thr = pd.Series({c: limit_threshold(c) for c in self.piv["close"].columns})
        self.vf = pd.Series({c: vol_factor(c) for c in self.piv["close"].columns})
        self._fcache = {}

    def name(self, code):
        return self.names.get(code, code)

    def _liquid(self, i, min_days=60):
        c = self.piv["close"].iloc[i]
        ok = c.notna() & (self.piv["volume"].iloc[i].fillna(0) > 0)
        ok &= self.piv["close"].iloc[:i + 1].notna().sum() >= min_days
        names = self.names
        return [x for x in ok.index if ok[x]
                and "ST" not in names.get(x, "") and "退" not in names.get(x, "")
                and not str(x).startswith(("8", "4", "92"))]

    def _streak(self, code, i):
        thr = self.thr.get(code, 9.5)
        s, k = 0, i
        while k >= 0:
            v = self.pct.iat[k, self.pct.columns.get_loc(code)]
            if pd.isna(v) or v < thr - 0.4:
                break
            s += 1
            k -= 1
        return s

    # ---------------- 逐股特征（asof 索引 i 的横截面），带缓存

    def features(self, i):
        if i in self._fcache:
            return self._fcache[i]
        close, vol = self.piv["close"], self.piv["volume"]
        pct = self.pct.iloc[i]
        prev_pct = self.pct.iloc[i - 1] if i >= 1 else pct * 0
        thr = self.thr.reindex(pct.index)
        is_limit = pct >= thr - 0.4
        first_board = is_limit & (prev_pct < thr - 0.4)
        v5 = vol.iloc[max(0, i - 5):i].mean()
        volr5 = (vol.iloc[i] / v5.replace(0, np.nan)).astype(float)
        base = close.iloc[max(0, i - 60):i].max()
        breakout = close.iloc[i] > base
        lim_cnt = (self.pct.iloc[max(0, i - 60):i].ge(thr - 0.4, axis=1)).sum()
        amount = (close.iloc[i] * vol.iloc[i] * self.vf / 1e8).astype(float)   # 成交额(亿)
        f = pd.DataFrame({
            "pct": pct, "prev_pct": prev_pct, "limit_up": is_limit,
            "first_board": first_board, "volr5": volr5, "breakout60": breakout,
            "limit_cnt60": lim_cnt, "amount": amount, "close": close.iloc[i],
        })
        f["streak"] = [self._streak(c, i) for c in f.index]
        self._fcache[i] = f
        return f

    # ---------------- 主题聚类（同涨同跌 → 同题材）

    def cluster(self, i, min_pct=5.0, corr_thr=0.55, min_members=3, window=60, max_size=40):
        f = self.features(i)
        pool = [c for c in self._liquid(i) if f.at[c, "pct"] >= min_pct]
        if len(pool) < min_members:
            return []
        pool.sort(key=lambda c: -f.at[c, "pct"])
        R = self.pct.iloc[i - window:i][pool]
        R = R.loc[:, R.notna().sum() >= window * 0.6]
        if R.shape[1] < min_members:
            return []
        # 先减掉当日全市场共同涨跌（去大盘），剩下"各走各的"部分再算相关，
        # 否则普涨日会把半个市场并成一个"题材"
        R = R.sub(R.mean(axis=1), axis=0)
        C = np.nan_to_num(R.corr(min_periods=int(window * 0.5)).values, nan=0.0)
        cols = list(R.columns)
        pos = {c: k for k, c in enumerate(cols)}
        assigned, clusters = set(), []
        order = [c for c in pool if c in pos]
        for seed in order:
            if seed in assigned:
                continue
            grp = [seed]
            for other in order:
                if other == seed or other in assigned:
                    continue
                # 平均连接 + 最低连接：既要求与团内平均相关达标，也不能和其中任何一员"不相关"，
                # 避免一荣俱荣式的链式过度合并
                tr = [C[pos[other], pos[m]] for m in grp]
                if np.mean(tr) >= corr_thr and min(tr) >= corr_thr - 0.1:
                    grp.append(other)
                    if len(grp) >= max_size:   # 普涨日防止把半个市场并成一个"题材"
                        break
            assigned |= set(grp)
            if len(grp) >= min_members:
                clusters.append(grp)
        return clusters

    # ---------------- 主题指标

    def theme_stats(self, members, i, window=60):
        f = self.features(i)
        close, vol = self.piv["close"], self.piv["volume"]
        mem = [c for c in members if pd.notna(close.iat[i, close.columns.get_loc(c)])]
        if not mem:
            return None
        sub = close.iloc[i - window:i + 1][mem]
        ret = (sub / sub.shift(1) - 1).mean(axis=1) * 100
        idx = (1 + ret / 100).cumprod()
        idx_today = float(idx.iloc[-1])
        idx_base = float(idx.iloc[:-1].max()) if len(idx) > 1 else 0.0
        vf = self.vf[mem]
        vsum = close[mem].iloc[i] * vol[mem].iloc[i] * vf / 1e8
        vsum_now = float(vsum.sum())
        v10 = (close[mem].iloc[i - 20:i] * vol[mem].iloc[i - 20:i] * vf / 1e8).sum(axis=1)
        vsum20 = float(v10.mean()) if len(v10) else 0.0
        lu = [c for c in mem if f.at[c, "limit_up"]]
        fb = [c for c in mem if f.at[c, "first_board"]]
        space = max(mem, key=lambda c: (f.at[c, "streak"], f.at[c, "pct"]))
        return {
            "members": mem, "n": len(mem), "lu": lu, "fb": fb,
            "avg_pct": float(f.loc[mem, "pct"].mean()),
            "idx_pct": float(ret.iloc[-1]),
            "idx_breakout": bool(idx_today > idx_base),
            "volr": vsum_now / vsum20 if vsum20 > 0 else 0.0,
            "streak": int(max((f.at[c, "streak"] for c in mem), default=0)),
            "space": space,
            "amount": vsum_now,
        }


# ---------------------------------------------------------------- 实时市值

def fetch_caps(codes, chunk=50, timeout=8):
    """腾讯行情取总市值（亿元）。失败返回空 dict。"""
    try:
        import requests
    except ImportError:
        return {}

    def sym(c):
        if c.startswith("6"):
            return "sh" + c
        if c.startswith(("8", "4", "92")):
            return "bj" + c
        return "sz" + c

    out = {}
    for k in range(0, len(codes), chunk):
        batch = codes[k:k + chunk]
        url = "https://qt.gtimg.cn/q=" + ",".join(sym(c) for c in batch)
        try:
            r = requests.get(url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
            r.encoding = "gbk"
        except Exception:
            continue
        for line in r.text.split(";"):
            if "=" not in line:
                continue
            var, payload = line.split("=", 1)
            code = var.replace("v_", "").strip()[2:]
            f = payload.strip().strip('"').split("~")
            if len(f) > 45:
                try:
                    out[code] = float(f[45])
                except ValueError:
                    pass
    return out


# ---------------------------------------------------------------- 评分

def score_theme(st, f, msg="B", caps=None, verify=None):
    s = {"消息级别": MSG_SCORE.get(str(msg).upper(), 10)}
    n_lu, n_fb = len(st["lu"]), len(st["fb"])
    a = 12 if n_lu >= 15 else 10 if n_lu >= 8 else 8 if n_lu >= 5 else 5 if n_lu >= 3 else 2 if n_lu == 2 else 0
    b = 8 if n_fb >= 10 else 7 if n_fb >= 5 else 5 if n_fb >= 3 else 3 if n_fb == 2 else 1 if n_fb == 1 else 0
    if st["idx_breakout"]:
        c = 6 if st["volr"] >= 1.5 else 4
    else:
        c = 2 if st["volr"] >= 1.5 else 0
    d = 4 if st["idx_pct"] >= 5 else 3 if st["idx_pct"] >= 3 else 1 if st["idx_pct"] >= 1 else 0
    s["首日异动"] = a + b + c + d

    caps = caps or {}
    if caps:
        big = sorted([c for c in st["members"] if caps.get(c, 0) >= BIG_CAP_1],
                     key=lambda c: -caps.get(c, 0))
        huge = [c for c in st["members"] if caps.get(c, 0) >= BIG_CAP_2]
        pcts = [f.at[c, "pct"] for c in big]
        s["中军"] = (8 if len(big) >= 2 else 6 if len(big) == 1 else 0) + (6 if huge else 0)
        s["中军"] += 6 if pcts and max(pcts) >= 3 else 3 if pcts and max(pcts) >= 0 else 0
    else:   # 离线兜底：成交额代替市值
        big = sorted([c for c in st["members"] if f.at[c, "amount"] >= BIG_AMT],
                     key=lambda c: -f.at[c, "amount"])
        pcts = [f.at[c, "pct"] for c in big]
        s["中军"] = (8 if len(big) >= 2 else 6 if len(big) == 1 else 0)
        s["中军"] += 6 if pcts and max(pcts) >= 3 else 3 if pcts and max(pcts) >= 0 else 0

    olds = [c for c in st["members"] if f.at[c, "limit_cnt60"] >= 3]
    olds.sort(key=lambda c: -f.at[c, "pct"])
    old_best = olds[0] if olds else None
    if old_best is None:
        s["老龙"] = 5
    else:
        p = f.at[old_best, "pct"]
        s["老龙"] = 15 if f.at[old_best, "limit_up"] else 12 if p >= 7 else 8 if p >= 5 else 4

    s["次日验证"] = None
    if verify:
        v1 = 6 if verify["premium"] >= 5 else 4 if verify["premium"] >= 3 else 2 if verify["premium"] >= 1 else 0
        v2 = 5 if verify["keep_rate"] >= 0.6 else 3 if verify["keep_rate"] >= 0.4 else 1
        v3 = 4 if verify["mid_ok"] else 0
        s["次日验证"] = v1 + v2 + v3

    base = s["消息级别"] + s["首日异动"] + s["中军"] + s["老龙"]
    s["初评分"] = base
    # T日满分85（无次日验证），折算成百分制便于统一评级；T+1验证后直接满分100
    s["总分"] = base + s["次日验证"] if s["次日验证"] is not None else round(base / 85 * 100)
    s["_big"], s["_old"] = big, old_best
    s["_old_pct"] = float(f.at[old_best, "pct"]) if old_best else None
    return s


def grade(total):
    for t, g in GRADE:
        if total >= t:
            return g
    return "放弃"


# ---------------------------------------------------------------- 结果行

def _f(x, d=2):
    try:
        v = float(x)
        return None if pd.isna(v) else round(v, d)
    except (TypeError, ValueError):
        return None


def member_score(mm, max_streak, max_cap):
    """个股分：强度40 + 地位20 + 容量25 + 量能15，高位连板扣分"""
    s = 0.0
    if mm["streak"] >= 2:
        s += 40
    elif mm["limit"]:
        s += 34
    else:
        s += max(0.0, min(20.0, (mm["pct"] or 0) / 10 * 20))

    if mm["streak"] >= 2 and mm["streak"] == max_streak:
        s += 20
    elif max_cap and (mm["cap"] or 0) >= max_cap * 0.8:
        s += 20
    elif (mm["pct"] or 0) >= 5:
        s += 12
    else:
        s += 5

    c = mm["cap"] or 0
    s += 25 if c >= 1000 else 22 if c >= 500 else 18 if c >= 200 else 15 if c >= 100 else 8 if c >= 50 else 0
    a = mm["amount"] or 0
    s += 15 if a >= 20 else 12 if a >= 10 else 8 if a >= 5 else 4 if a >= 2 else 0
    if mm["streak"] >= 4:
        s -= 15 * (mm["streak"] - 3)
    return max(0, min(100, round(s)))


def member_grade(sc):
    return "A" if sc >= 80 else "B" if sc >= 65 else "C" if sc >= 50 else "D"


def build_row(m, st, sc, caps, f, sector=None):
    top2 = sorted(st["members"], key=lambda c: -f.at[c, "pct"])[:2]
    fallback = "、".join(m.name(c) for c in top2) + f" 等{st['n']}只"
    label = f"{sector['name']} · {st['n']}只" if sector else fallback
    big = sc["_big"][:2]
    mid_txt = ("、".join(f"{m.name(c)}({caps[c]:.0f}亿)" for c in big) if caps
               else "、".join(f"{m.name(c)}({f.at[c, 'amount']:.0f}亿额)" for c in big))
    members = []
    for c in sorted(st["members"], key=lambda c: -f.at[c, "pct"]):
        members.append({
            "code": c,
            "name": m.name(c),
            "pct": _f(f.at[c, "pct"], 1),
            "streak": int(f.at[c, "streak"]),
            "limit": bool(f.at[c, "limit_up"]),
            "first": bool(f.at[c, "first_board"]),
            "cap": _f(caps.get(c), 0) if caps else None,
            "amount": _f(f.at[c, "amount"], 1),
        })
    max_streak = max((x["streak"] for x in members), default=0)
    max_cap = max(((x["cap"] or 0) for x in members), default=0)
    for x in members:
        x["score"] = member_score(x, max_streak, max_cap)
        x["grade"] = member_grade(x["score"])
    parts = {"消息": sc["消息级别"], "首日": sc["首日异动"], "中军": sc["中军"],
             "老龙": sc["老龙"], "验证": sc["次日验证"], "初评": sc["初评分"]}
    return {
        "theme": label,
        "score": int(sc["总分"]),
        "grade": grade(sc["总分"]),
        "n": st["n"],
        "lu": len(st["lu"]),
        "fb": len(st["fb"]),
        "streak": int(st["streak"]),
        "space": m.name(st["space"]),
        "space_code": st["space"],
        "idx_pct": _f(st["idx_pct"], 2),
        "volr": _f(st["volr"], 2),
        "breakout": bool(st["idx_breakout"]),
        "amount": _f(st["amount"], 1),
        "mid": mid_txt or "无",
        "old": (f"{m.name(sc['_old'])}({sc['_old_pct']:.1f}%)" if sc["_old"] else "无"),
        "sector": sector["name"] if sector else None,
        "fallback": fallback,
        "parts": parts,
        "members": members,
    }


# ---------------------------------------------------------------- 对外接口

_CACHE = {}
_CACHE_LOCK = threading.Lock()


def load_market(db_path, days=None):
    """按 (mtime, days) 缓存 Market，同步更新数据后自动重载（加锁避免并发重复加载）"""
    mtime = os.path.getmtime(db_path)
    key = (mtime, days)
    hit = _CACHE.get(db_path)
    if hit and hit[0] == key:
        return hit[1]
    with _CACHE_LOCK:
        hit = _CACHE.get(db_path)
        if hit and hit[0] == key:
            return hit[1]
        m = Market(db_path, days=days)
        _CACHE.clear()
        _CACHE[db_path] = (key, m)
        return m


RADAR_DAYS = 200


def scan(db_path, asof=None, msg="B", corr=0.55, min_pct=5.0,
         min_members=3, top=10, quotes=True, days=RADAR_DAYS):
    m = load_market(db_path, days)
    if asof:
        hit = [k for k, d in enumerate(m.dates) if str(d.date()) == asof]
        if not hit and days:
            m = load_market(db_path, None)      # 超出窗口 → 全量重载
            hit = [k for k, d in enumerate(m.dates) if str(d.date()) == asof]
        if not hit:
            raise ValueError(f"库里没有 {asof}（最新 {m.dates[-1].date()}）")
        i = hit[0]
    else:
        i = len(m.dates) - 1
    clusters = m.cluster(i, min_pct, corr, min_members)
    codes = sorted({c for g in clusters for c in g})
    caps = fetch_caps(codes) if quotes else {}
    try:
        bmap = sectors.boards_for(codes) if codes else {}
    except Exception:                                        # noqa: BLE001
        bmap = {}
    f = m.features(i)
    rows = []
    for members in clusters:
        st = m.theme_stats(members, i)
        if st is None:
            continue
        sec = sectors.label(members, bmap) if bmap else None
        rows.append(build_row(m, st, score_theme(st, f, msg, caps), caps, f, sec))
    rows.sort(key=lambda r: -r["score"])
    # 同一页里板块名不重复：按分数先后各取最贴切、且没被用过的板块
    if bmap:
        used = set()
        for r in rows:
            names = sectors.candidates([x["code"] for x in r["members"]], bmap)
            picked = next((n for n in names if n not in used), None)
            if picked:
                used.add(picked)
                r["theme"], r["sector"] = f"{picked} · {r['n']}只", picked
            else:
                r["theme"], r["sector"] = r["fallback"], None
    return {"date": str(m.dates[i].date()), "msg": str(msg).upper(),
            "rows": rows[:top], "themes": len(rows), "quotes": bool(caps)}


def verify(db_path, msg="B", corr=0.55, min_pct=5.0, min_members=3,
           top=10, quotes=True, days=RADAR_DAYS):
    m = load_market(db_path, days)
    i = len(m.dates) - 1
    if i < 1:
        raise ValueError("数据不足，至少需要两个交易日")
    prev = m.cluster(i - 1, min_pct, corr, min_members)
    codes = sorted({c for g in prev for c in g})
    caps = fetch_caps(codes) if quotes else {}
    try:
        bmap = sectors.boards_for(codes) if codes else {}
    except Exception:                                        # noqa: BLE001
        bmap = {}
    f_prev, f_now = m.features(i - 1), m.features(i)
    rows = []
    for members in prev:
        st = m.theme_stats(members, i - 1)
        if st is None:
            continue
        op = m.piv["open"].iat[i, m.piv["open"].columns.get_loc(st["space"])]
        pc = m.piv["close"].iat[i - 1, m.piv["close"].columns.get_loc(st["space"])]
        prem = (op / pc - 1) * 100 if pd.notna(op) and pc else 0.0
        keep = float(np.mean([1 if f_now.at[c, "pct"] > 0 else 0 for c in st["fb"]])) if st["fb"] else 0.0
        big = ([c for c in st["members"] if caps.get(c, 0) >= BIG_CAP_1] if caps
               else [c for c in st["members"] if f_prev.at[c, "amount"] >= BIG_AMT])
        mid_ok = all(f_now.at[c, "pct"] >= 0 for c in big) if big else True
        v = {"premium": float(prem), "keep_rate": keep, "mid_ok": bool(mid_ok)}
        sc = score_theme(st, f_prev, msg, caps, v)
        row = build_row(m, st, sc, caps, f_prev,
                        sectors.label(members, bmap) if bmap else None)
        # 验证模式：榜单按"昨日评分"排序（那是你昨晚看到的排名），今日竞价结果单独列为 验证 x/3
        row["score_after"] = row["score"]
        row["score"] = int(round(sc["初评分"] / 85 * 100))
        row["grade"] = grade(row["score"])
        row["pass"] = (1 if prem >= 3 else 0) + (1 if keep >= 0.4 else 0) + (1 if mid_ok else 0)
        row["verify"] = {"premium": _f(prem, 1), "keep": _f(keep * 100, 0), "mid_ok": bool(mid_ok)}
        rows.append(row)
    rows.sort(key=lambda r: (-r["score"], -r.get("pass", 0)))
    if bmap:
        used = set()
        for r in rows:
            names = sectors.candidates([x["code"] for x in r["members"]], bmap)
            picked = next((n for n in names if n not in used), None)
            if picked:
                used.add(picked)
                r["theme"], r["sector"] = f"{picked} · {r['n']}只", picked
            else:
                r["theme"], r["sector"] = r["fallback"], None
    return {"date": str(m.dates[i].date()), "prev_date": str(m.dates[i - 1].date()),
            "msg": str(msg).upper(), "rows": rows[:top], "themes": len(rows),
            "quotes": bool(caps)}
