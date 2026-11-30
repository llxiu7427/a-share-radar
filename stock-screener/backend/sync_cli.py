"""命令行数据同步（GitHub Actions / 本地定时任务用）

用法：
    python3 -m backend.sync_cli                 # 全量（首次或重建）
    python3 -m backend.sync_cli --incremental   # 增量（已有库时更快）
"""
import sys
import time

from . import store, sync


def main():
    store.init_db()
    full = "--incremental" not in sys.argv
    t0 = time.time()
    sync._run(full)
    st = sync.get_state()
    msg = st.get("message") or st.get("error") or ""
    print(f"[sync] {st['status']} {st.get('done')}/{st.get('total')} {msg} "
          f"{time.time() - t0:.0f}s", flush=True)
    if st["status"] != "done":
        sys.exit(1)


if __name__ == "__main__":
    main()
