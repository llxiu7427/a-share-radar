"""全局配置"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "market.db"
FRONTEND_DIR = BASE_DIR / "frontend"

# 数据同步
HISTORY_DAYS = 800      # 全量同步每只股票拉取的日线根数（约3.2年，用于回测）
UPDATE_DAYS = 80        # 增量同步每次拉取的根数
SYNC_WORKERS = 8        # 并发下载线程数（太高易触发限流）
SYNC_INCLUDE_BJ = os.environ.get("SCREENER_INCLUDE_BJ", "0") == "1"  # 是否同步北交所

# 服务
HOST = "127.0.0.1"
PORT = 8790
