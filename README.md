# Purple AI

Purple AI —— 两个 A 股模型，一套网页，一个小站。

| 模型 | 做什么 | 什么时候用 |
|---|---|---|
| 🐉 **见龙在田** | 找市场主线：首板潮 → 容量中军 → 老龙 → 次日竞价验证，确认后聚焦核心 | 盘后扫主线，次日 9:15 验证 |
| 🟣 **紫气东来** | 低吸波段：一票一策，位置 + 缩量 + 4 周线出买点，到 S 点卖出 | 每周五收盘后扫，周一动手 |

> 见龙在田来自博主「全能的野人」的直播分享，本仓库把它整理成可执行的规则；紫气东来是自用的低位波段模型。

![界面](assets/static-site.png)

> 交易与工具的既定共识见 [共识备忘.md](共识备忘.md)。

## 在线站点（GitHub Pages）

每天北京时间 17:00 自动重建：

- **见龙在田**：主线榜（评分/评级/中军/老龙）、次日验证（x/3）、今日首板池
- **紫气东来**：大盘闸（中证1000 / 26周线）、14 只一票一策卡片（位置/缩量/4周线/S点/止损/动作）

静态站只读；要交互（K线、改参数、手动同步数据）请本地运行。

## 本地运行

```bash
cd stock-screener
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh          # 打开 http://127.0.0.1:8790
```

首次使用点右上角「全量更新」下载约 5100 只股票的日线（5~10 分钟），之后每天点「增量更新」。

## 仓库结构

```
stock-screener/
  backend/
    radar.py      见龙在田：题材聚类 + 五步评分 + 次日验证
    purple.py     紫气东来：周线一票一策 + 大盘闸
    pools.py      首板池
    main.py       FastAPI 路由
  frontend/       两个标签页的网页
  scripts/
    build_static.py   生成 GitHub Pages 静态站
    static/index.html 静态站模板
jianlong_zaitian/   见龙在田：战法手册、命令行雷达、每日复盘
purple_model/       紫气东来：操作手册、周扫描脚本、历史回测明细
.github/workflows/pages.yml   每日 17:00 构建并部署
```

## 两个模型的手册

- [见龙在田 · 主线五步法](jianlong_zaitian/见龙在田-主线五步法.md) ｜ [每天怎么用（5分钟版）](jianlong_zaitian/每天怎么用.md)
- [紫气东来 · 操作手册](purple_model/操作手册.md)

## 命令行

```bash
cd jianlong_zaitian
python3 dragon_radar.py --msg A      # 盘后扫主线
python3 dragon_radar.py --verify     # 次日验证
```

## 数据与免责

行情来自腾讯财经 / 新浪财经公开接口，仅供学习研究。**不构成任何投资建议**，股市有风险，入市需谨慎。
