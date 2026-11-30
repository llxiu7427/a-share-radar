"""数据同步：全量 / 增量，后台线程 + 进度状态"""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import config, datasource, store

state = {
    "status": "idle",          # idle | running | done | error
    "mode": "",                # full | incremental
    "phase": "",
    "done": 0,
    "total": 0,
    "current": "",
    "message": "",
    "started_at": None,
    "finished_at": None,
    "error": None,
    "latest_trade_date": None,
    "universe": 0,
}
_lock = threading.Lock()
_thread = None


def get_state() -> dict:
    with _lock:
        return dict(state)


def _set(**kw):
    with _lock:
        state.update(**kw)


def start_sync(full: bool) -> dict:
    global _thread
    with _lock:
        if state["status"] == "running":
            return dict(state)
        state.update(
            status="running",
            mode="full" if full else "incremental",
            phase="获取股票列表",
            done=0, total=0, current="", message="", error=None,
            started_at=time.time(), finished_at=None, latest_trade_date=None)
    _thread = threading.Thread(target=_run, args=(full,), daemon=True)
    _thread.start()
    return get_state()


def _run(full: bool):
    conn = store.connect()
    try:
        stocks = datasource.fetch_stock_list()
        if not config.SYNC_INCLUDE_BJ:
            stocks = [s for s in stocks if not s["code"].startswith(("8", "4", "92"))]
        _set(universe=len(stocks), message=f"股票列表 {len(stocks)} 只",
             phase="确定最新交易日")
        latest = datasource.fetch_latest_trade_date()
        store.meta_set("last_trade_date", latest)
        store.upsert_names([(s["code"], s["name"]) for s in stocks])

        limit = int(os.environ.get("SCREENER_SYNC_LIMIT", "0") or 0)
        targets = []  # (stock, count)
        for s in stocks:
            if limit and len(targets) >= limit:
                break
            last = store.get_last_date(s["code"])
            if full or last is None or last < latest:
                cnt = config.HISTORY_DAYS if (full or last is None) else config.UPDATE_DAYS
                targets.append((s, cnt))

        if not targets:
            store.meta_set("last_sync_ts", time.strftime("%Y-%m-%d %H:%M:%S"))
            store.bump_generation()
            _set(status="done", phase="", message="数据已是最新，无需更新",
                 finished_at=time.time(), latest_trade_date=latest)
            return

        _set(phase="下载日线数据", total=len(targets), done=0, message="")

        ok = fail = 0
        failed = []
        with ThreadPoolExecutor(max_workers=config.SYNC_WORKERS) as ex:
            futs = {ex.submit(datasource.fetch_kline, s["symbol"], cnt): s
                    for s, cnt in targets}
            for fut in as_completed(futs):
                s = futs[fut]
                try:
                    df = fut.result()
                    if df is not None and not df.empty:
                        store.upsert_daily(s["code"], df, conn=conn)
                        ok += 1
                    else:
                        failed.append(s)
                except Exception:
                    failed.append(s)
                with _lock:
                    state["done"] += 1
                    state["current"] = f"{s['name']}({s['code']})"

        # 第二遍补漏：对第一遍失败的股票再试一次（数据源可能已恢复）
        if failed:
            _set(phase="补漏重试", message=f"重试 {len(failed)} 只")
            for s in failed:
                try:
                    df = datasource.fetch_kline(s["symbol"], config.HISTORY_DAYS)
                    if df is not None and not df.empty:
                        store.upsert_daily(s["code"], df, conn=conn)
                        ok += 1
                    else:
                        fail += 1
                except Exception:
                    fail += 1
                with _lock:
                    state["current"] = f"{s['name']}({s['code']})"

        store.meta_set("last_sync_ts", time.strftime("%Y-%m-%d %H:%M:%S"))
        store.bump_generation()
        _set(status="done", phase="", current="",
             message=f"成功 {ok} 只 / 失败或无数据 {fail} 只",
             finished_at=time.time(), latest_trade_date=latest)
    except Exception as e:  # noqa: BLE001
        _set(status="error", error=str(e), phase="", finished_at=time.time())
    finally:
        conn.close()
