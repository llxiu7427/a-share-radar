"""FastAPI 后端服务"""
from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import backtest, config, radar, screening, store, strategies, sync

app = FastAPI(title="A股策略选股器", version="1.0.0")

store.init_db()

app.mount("/static", StaticFiles(directory=str(config.FRONTEND_DIR)), name="static")


@app.get("/")
def index():
    return FileResponse(str(config.FRONTEND_DIR / "index.html"))


@app.get("/api/strategies")
def api_strategies():
    return {"strategies": strategies.meta_list()}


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
    full = bool(payload.get("full", False))
    return sync.start_sync(full)


@app.post("/api/backtest")
def api_backtest(payload: dict = Body(...)):
    if not strategies.get(payload.get("strategy")):
        raise HTTPException(status_code=400, detail="未知策略")
    return backtest.start_backtest(payload)


@app.get("/api/backtest/status")
def api_backtest_status():
    return backtest.get_state()


@app.post("/api/screen")
def api_screen(payload: dict = Body(...)):
    try:
        return screening.run_screen(payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/radar")
def api_radar(date: str = "", msg: str = "B", corr: float = 0.65, top: int = 10,
              min_pct: float = 5.0, min_members: int = 3, quotes: bool = True):
    try:
        return radar.scan(config.DB_PATH, asof=date or None, msg=msg, corr=corr,
                          min_pct=min_pct, min_members=min_members, top=top, quotes=quotes)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/api/radar/verify")
def api_radar_verify(msg: str = "B", corr: float = 0.65, top: int = 10,
                     min_pct: float = 5.0, min_members: int = 3, quotes: bool = True):
    try:
        return radar.verify(config.DB_PATH, msg=msg, corr=corr, min_pct=min_pct,
                            min_members=min_members, top=top, quotes=quotes)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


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
