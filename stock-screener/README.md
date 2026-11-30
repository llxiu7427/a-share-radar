# stock-screener（两个模型的后端 + 网页）

这个服务只做两件事：**见龙在田（主线）** 和 **紫气东来（低吸波段）**。

## 页面

- **🐉 见龙在田**：主线雷达（题材聚类 + 五步评分）、次日验证、今日首板池
- **🟣 紫气东来**：大盘闸（中证1000 / 26周线）、14 只一票一策卡片

点任意一行可以看 K 线。

## 启动

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
# http://127.0.0.1:8790
```

首次使用点右上角「全量更新」下载约 5100 只股票的日线（5~10 分钟），之后每天点「增量更新」。

## 后端模块

| 文件 | 作用 |
|---|---|
| `backend/radar.py` | 见龙在田：相关性聚类成题材、五步评分、次日验证 |
| `backend/purple.py` | 紫气东来：日线转周线、一票一策计算、大盘闸 |
| `backend/pools.py` | 首板池（今日首板按成交额排序） |
| `backend/sectors.py` | 股票→东财板块映射（本地抓、`sectors_snapshot.json` 快照给 Actions 用） |
| `backend/screening.py` | K 线数据（抽屉） |
| `backend/sync.py` / `datasource.py` | 腾讯/新浪行情同步 |
| `backend/main.py` | FastAPI 路由 |

## API

```
GET  /api/radar?msg=B&corr=0.65&top=8      主线扫描
GET  /api/radar/verify                     次日验证
GET  /api/pool/first_board                 首板池
GET  /api/purple                           紫气东来
GET  /api/kline/{code}                     K线
POST /api/sync {full:false}                 数据同步
```

## 静态站

`scripts/build_static.py` 生成 `../docs/`（GitHub Pages 用），由 `.github/workflows/pages.yml` 每个工作日 17:00 自动构建部署。
