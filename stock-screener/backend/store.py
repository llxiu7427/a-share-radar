"""SQLite 本地缓存：日线 + 名称 + 元信息，带内存缓存与代际更新"""
import os
import sqlite3

import pandas as pd

from . import config

_generation = 0
_cache = None
_cache_gen = -1


def connect():
    return sqlite3.connect(config.DB_PATH, timeout=30)


def init_db():
    os.makedirs(config.DATA_DIR, exist_ok=True)
    conn = connect()
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS daily(
        code TEXT NOT NULL,
        date TEXT NOT NULL,
        open REAL, high REAL, low REAL, close REAL, volume REAL,
        PRIMARY KEY(code, date)
    );
    CREATE TABLE IF NOT EXISTS names(code TEXT PRIMARY KEY, name TEXT);
    CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
    CREATE INDEX IF NOT EXISTS idx_daily_date ON daily(date);
    """)
    conn.commit()
    conn.close()


def meta_set(key: str, value: str):
    conn = connect()
    conn.execute("INSERT OR REPLACE INTO meta(key, value) VALUES(?,?)", (key, value))
    conn.commit()
    conn.close()


def meta_get(key: str, default=None):
    conn = connect()
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    conn.close()
    return row[0] if row else default


def upsert_names(pairs):
    conn = connect()
    conn.executemany("INSERT OR REPLACE INTO names(code, name) VALUES(?,?)", pairs)
    conn.commit()
    conn.close()


def upsert_daily(code: str, df: pd.DataFrame, conn=None):
    own = conn is None
    if own:
        conn = connect()
    rows = [(code, str(r["date"]), float(r["open"]), float(r["high"]),
             float(r["low"]), float(r["close"]), float(r["volume"]))
            for r in df.to_dict("records")]
    conn.executemany(
        "INSERT OR REPLACE INTO daily(code,date,open,high,low,close,volume) VALUES(?,?,?,?,?,?,?)",
        rows)
    conn.commit()
    if own:
        conn.close()


def get_last_date(code: str) -> str:
    conn = connect()
    row = conn.execute(
        "SELECT MAX(date) FROM daily WHERE code=?", (code,)).fetchone()
    conn.close()
    return row[0] if row and row[0] else None


def get_names() -> dict:
    conn = connect()
    rows = conn.execute("SELECT code, name FROM names").fetchall()
    conn.close()
    return {c: n for c, n in rows}


def stock_count() -> int:
    conn = connect()
    row = conn.execute("SELECT COUNT(DISTINCT code) FROM daily").fetchone()
    conn.close()
    return int(row[0]) if row else 0


def db_size_mb() -> float:
    try:
        return round(os.path.getsize(config.DB_PATH) / 1024 / 1024, 1)
    except OSError:
        return 0.0


def bump_generation():
    global _generation, _cache
    _generation += 1
    _cache = None


def load_all() -> dict:
    """读取全部日线到内存：{code: DataFrame[date,open,high,low,close,volume]}，带缓存"""
    global _cache, _cache_gen
    if _cache is not None and _cache_gen == _generation:
        return _cache
    conn = connect()
    df = pd.read_sql_query(
        "SELECT code,date,open,high,low,close,volume FROM daily ORDER BY code,date",
        conn)
    conn.close()
    frames = {
        code: g.drop(columns="code").reset_index(drop=True)
        for code, g in df.groupby("code", sort=False)
    }
    _cache = frames
    _cache_gen = _generation
    return _cache
