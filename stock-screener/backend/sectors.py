"""板块映射：把股票归到东方财富的「行业/概念」板块，用于给雷达的题材起名。

只查集群里出现的股票（每只 1 次请求），按天缓存到 data/sectors.json。
接口失败时返回空，页面自动退回用个股名当标题。
"""
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import requests

LIST_API = "https://push2.eastmoney.com/api/qt/clist/get"
STOCK_API = "https://push2.eastmoney.com/api/qt/slist/get"
UA = {"User-Agent": "Mozilla/5.0", "Referer": "https://quote.eastmoney.com/"}
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(BASE_DIR, "data", "sectors.json")
SNAPSHOT = os.path.join(BASE_DIR, "sectors_snapshot.json")
BLOCK = ("昨日", "破净", "破发", "ST", "退市", "融资", "融券", "转融", "股通", "转债",
         "大盘", "中盘", "小盘", "微盘", "次新", "新股", "举牌", "股权转让", "股权激励",
         "预盈", "预亏", "预增", "预减", "预披露", "高送转", "送转", "扭亏", "亏损",
         "基金", "减仓", "增仓", "重仓", "社保", "QFII", "券商", "保险", "信托", "银行",
         "MSCI", "富时", "标普", "宁组合", "茅指数", "百元", "低价", "壳资源", "参股",
         "机构", "AH股", "含B股", "含H股", "AB股", "GDR", "央视", "证金", "汇金",
         "回购", "增持", "定增", "解禁", "注册制", "做市", "龙虎榜", "摘帽",
         "热股", "人气", "牛股", "强势", "活跃", "妖股", "连板", "涨停",
         "最近", "多板", "新高", "超跌", "异动", "反弹", "低吸", "小作文", "题材股",
         "上证", "深证", "深成", "沪深", "中证", "标准普尔", "罗素", "创业板综", "科创板", "主板", "成份", "成分",
         "样本", "指数", "同花顺", "东财",
         "板块", "三角", "长江", "京津冀", "粤港澳", "东北", "西北", "西南", "华东",
         "华南", "华中", "华北", "一带一路")


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def _ok(name):
    return bool(name) and not any(k in name for k in BLOCK)


def _probe():
    """先探一下东财通不通；不通就整轮跳过板块名，别把构建拖死"""
    try:
        r = requests.get(STOCK_API, params=dict(spt=3, fltt=2, invt=2, fields="f12,f14",
                                                secid="0.300308", pn=1, pz=10, po=1, np=1),
                         headers=UA, timeout=4)
        return bool((r.json().get("data") or {}).get("diff"))
    except Exception:                                        # noqa: BLE001
        return False


def _industry_codes():
    """行业板块代码集合（用于区分"行业"和"概念"）"""
    out, pn = set(), 1
    while pn <= 8:
        try:
            r = requests.get(LIST_API, params=dict(pn=pn, pz=100, po=1, np=1, fltt=2,
                                                   invt=2, fid="f3", fs="m:90+t:2",
                                                   fields="f12,f14"), headers=UA, timeout=4)
            diff = (r.json().get("data") or {}).get("diff") or []
        except Exception:                                    # noqa: BLE001
            break
        if not diff:
            break
        for b in diff:
            if _ok(b.get("f14") or ""):
                out.add(b.get("f12"))
        if len(diff) < 100:
            break
        pn += 1
    return out


def _stock_boards(code, industry):
    secid = ("1." if code.startswith("6") else "0.") + code
    try:
        r = requests.get(STOCK_API, params=dict(spt=3, fltt=2, invt=2, fields="f12,f14,f3",
                                                secid=secid, pn=1, pz=50, po=1, np=1),
                         headers=UA, timeout=4)
        diff = (r.json().get("data") or {}).get("diff") or []
    except Exception:                                        # noqa: BLE001
        return []
    out = []
    for b in diff:
        name = b.get("f14") or ""
        if not _ok(name):
            continue
        out.append({"code": b.get("f12"), "name": name,
                    "cls": "industry" if b.get("f12") in industry else "concept"})
    return out


def _load():
    today = time.strftime("%Y-%m-%d")
    try:
        with open(CACHE, encoding="utf-8") as fp:
            d = json.load(fp)
        if d.get("date") == today and isinstance(d.get("stocks"), dict):
            return d
    except Exception:                                        # noqa: BLE001
        pass
    return {"date": today, "industry": None, "stocks": {}}


def _save(d):
    try:
        os.makedirs(os.path.dirname(CACHE), exist_ok=True)
        with open(CACHE, "w", encoding="utf-8") as fp:
            json.dump(d, fp, ensure_ascii=False)
    except Exception:                                        # noqa: BLE001
        pass


def _snapshot():
    """读仓库快照，返回 {code: [{code,name,cls}...]}"""
    try:
        with open(SNAPSHOT, encoding="utf-8") as fp:
            snap = json.load(fp)
    except Exception:                                        # noqa: BLE001
        return {}
    boards = snap.get("boards") or {}
    out = {}
    for code, blist in (snap.get("stocks") or {}).items():
        out[code] = [{"code": b, "name": boards[b][0], "cls": boards[b][1]}
                     for b in blist if b in boards]
    return out


def export_snapshot(codes=None):
    """把已抓到的映射导出成仓库快照（给 Actions 用，那边访问不了东财）"""
    d = _load()
    stocks = d.get("stocks") or {}
    if codes:
        stocks = {c: stocks[c] for c in codes if c in stocks}
    boards, rows = {}, {}
    for code, blist in stocks.items():
        ids = []
        for b in blist:
            boards.setdefault(b["code"], [b["name"], b["cls"]])
            ids.append(b["code"])
        rows[code] = ids
    try:
        with open(SNAPSHOT, "w", encoding="utf-8") as fp:
            json.dump({"date": time.strftime("%Y-%m-%d"), "boards": boards, "stocks": rows},
                      fp, ensure_ascii=False, separators=(",", ":"))
        return len(rows)
    except Exception:                                        # noqa: BLE001
        return 0


def boards_for(codes):
    """{股票代码: [板块...]}；缺失的当场查并写缓存"""
    if os.environ.get("SECTORS_OFFLINE") == "1":      # 构建环境只读仓库快照
        snap = _snapshot()
        return {c: snap.get(c, []) for c in codes}
    d = _load()
    if d.get("disabled"):
        snap = _snapshot()
        return {c: snap.get(c, []) for c in codes}
    industry = d.get("industry")
    if industry is None:
        if not _probe():
            d["disabled"] = True
            _save(d)
            snap = _snapshot()
            return {c: snap.get(c, []) for c in codes}
        industry = list(_industry_codes())
        d["industry"] = industry
        _save(d)
    ind = set(industry)
    todo = [c for c in codes if c not in d["stocks"]]
    if todo and not _probe():
        snap = _snapshot()
        return {c: d["stocks"].get(c) or snap.get(c, []) for c in codes}
    if todo:
        with ThreadPoolExecutor(max_workers=8) as ex:
            res = list(ex.map(lambda c: (c, _stock_boards(c, ind)), todo))
        for c, b in res:
            d["stocks"][c] = b
        _save(d)
    return {c: d["stocks"].get(c, []) for c in codes}


def candidates(members, bmap, min_cover=2):
    """按贴合度排序的板块候选（用于同一页避免重名）"""
    cnt, meta = {}, {}
    for c in members:
        for b in bmap.get(c, []):
            cnt[b["code"]] = cnt.get(b["code"], 0) + 1
            meta[b["code"]] = b
    out = []
    for code, n in cnt.items():
        if n < min_cover:
            continue
        info = meta[code]
        if not _ok(info.get("name") or ""):   # 快照里可能存了旧的白名单板块
            continue
        score = n * (1.0 if info["cls"] == "concept" else 0.85)
        out.append((score, info["name"]))
    out.sort(key=lambda x: -x[0])
    return [name for _, name in out]


def label(members, bmap, min_cover=2):
    """给一组股票找最贴切的板块：出现最多，概念优先于行业"""
    cnt, meta = {}, {}
    for c in members:
        for b in bmap.get(c, []):
            cnt[b["code"]] = cnt.get(b["code"], 0) + 1
            meta[b["code"]] = b
    if not cnt:
        return None
    best, best_score = None, 0.0
    for code, n in cnt.items():
        if n < min_cover:
            continue
        info = meta[code]
        score = n * (1.0 if info["cls"] == "concept" else 0.85)
        if score > best_score:
            best, best_score = info, score
    if not best:
        return None
    return {"name": best["name"], "count": cnt[best["code"]],
            "cls": best["cls"], "code": best["code"]}
