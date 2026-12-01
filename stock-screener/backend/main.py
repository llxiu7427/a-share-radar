"""FastAPI 后端服务：只服务两个模型 —— 见龙在田（主线）与 紫气东来（低吸）"""
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config, pools, purple, radar, screening, store, sync, watch

app = FastAPI(title="见龙在田 · 紫气东来", version="2.0.0")

store.init_db()

app.mount("/static", StaticFiles(directory=str(config.FRONTEND_DIR)), name="static")


@app.get("/")
def index():
    return FileResponse(str(config.FRONTEND_DIR / "index.html"))


@app.get("/api/meta")
def api_meta():
    return {
        "stock_count": store.stock_count(),
        "last_trade_date": store.meta_get("last_trade_date"),
        "last_sync_ts": store.meta_get("last_sync_ts"),
        "db_size_mb": store.db_size_mb(),
        "sync": sync.get_state(),
    }


@app.get("/api/sync/status")
def api_sync_status():
    return sync.get_state()


@app.post("/api/sync")
def api_sync(payload: dict = Body(default={})):
    return sync.start_sync(bool(payload.get("full", False)))


# ---------------------------------------------------------------- 见龙在田

@app.get("/api/radar")
def api_radar(date: str = "", msg: str = "B", corr: float = 0.55, top: int = 10,
              min_pct: float = 5.0, min_members: int = 3, quotes: bool = True):
    try:
        return radar.scan(config.DB_PATH, asof=date or None, msg=msg, corr=corr,
                          min_pct=min_pct, min_members=min_members, top=top, quotes=quotes)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/radar/verify")
def api_radar_verify(msg: str = "B", corr: float = 0.55, top: int = 10,
                     min_pct: float = 5.0, min_members: int = 3, quotes: bool = True):
    try:
        return radar.verify(config.DB_PATH, msg=msg, corr=corr, min_pct=min_pct,
                            min_members=min_members, top=top, quotes=quotes)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/pool/first_board")
def api_first_board(limit: int = 30):
    try:
        return pools.first_board_pool(config.DB_PATH, limit=limit)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# ---------------------------------------------------------------- 紫气东来

@app.get("/api/watch")
def api_watch(key: str = "pcb_small"):
    try:
        return watch.scan(config.DB_PATH, key)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/purple")
def api_purple():
    try:
        return purple.scan(config.DB_PATH)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# ---------------------------------------------------------------- 通用

@app.get("/api/kline/{code}")
def api_kline(code: str, days: int = 250):
    code = code.strip().lower().replace("sh", "").replace("sz", "").replace("bj", "")
    if not code.isdigit() or len(code) != 6:
        raise HTTPException(status_code=400, detail="股票代码格式错误")
    try:
        return screening.kline_payload(code, days=days)
    except KeyError as e:
        raise HTTPException(status_code=404, detail="本地缓存中无该股票数据") from e


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=config.HOST, port=config.PORT)
