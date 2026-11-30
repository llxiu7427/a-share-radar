#!/usr/bin/env python3
"""抓全市场「股票→板块」映射，导出仓库快照（GitHub Actions 访问不了东财，靠这份快照起名）"""
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

from backend import config, sectors  # noqa: E402


def main():
    conn = sqlite3.connect(config.DB_PATH)
    codes = [r[0] for r in conn.execute("SELECT DISTINCT code FROM daily")]
    conn.close()
    codes = [c for c in codes if not c.startswith(("8", "4", "92"))]
    print(f"stocks: {len(codes)}")
    bm = sectors.boards_for(codes)
    got = sum(1 for v in bm.values() if v)
    print(f"mapped: {got}/{len(codes)}")
    n = sectors.export_snapshot(codes)
    print(f"snapshot written: {n} stocks")


if __name__ == "__main__":
    main()
