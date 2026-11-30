# 放到 GitHub，让朋友在线查看

> 现实说明：**GitHub Pages 只能放静态网页**，不能跑 Python。所以「在线版」是每天自动重建的**只读日报站**（主线榜 + 次日验证 + 选股池）；想用可交互的完整选股器，得把后端跑在有内存的服务器上（见最后一节）。

---

## 一、建仓库并推送（3 分钟）

1. 打开 https://github.com/new ，仓库名填 `a-share-radar`（随意），**Public**（私有仓库用 Pages 需要付费），不要勾选任何初始化文件，点 Create。
2. 在本机终端执行（把 `你的用户名` 换成 GitHub 用户名）：

```bash
cd ~/Documents/Harness

# 1) 先改成自己的署名（可选）
git config user.name "你的名字"
git config user.email "你的邮箱"
git commit --amend --reset-author --no-edit

# 2) 关联远程仓库并推送
git remote add origin https://github.com/你的用户名/a-share-radar.git
git push -u origin main
```

> 如果提示要密码，用 **Personal Access Token** 当密码（GitHub → Settings → Developer settings → Tokens），不是登录密码。

## 二、开启 Pages（30 秒）

仓库页 → **Settings → Pages** → **Build and deployment → Source** 选 **GitHub Actions**（不要选 Deploy from a branch）。

## 三、先手动跑一次

仓库页 → **Actions** → 左侧「每日构建并部署主线雷达」→ 右侧 **Run workflow** → 绿色按钮。

等 10~20 分钟（要下载 5000+ 只股票的日线），成功后：

```
https://你的用户名.github.io/a-share-radar/
```

把这个链接发给朋友就行，手机也能看。

之后**每个工作日北京时间 17:00 自动重建**（`.github/workflows/pages.yml` 里的 cron），不用管。

---

## 四、出问题怎么办

| 现象 | 处理 |
|---|---|
| Actions 跑失败 | 点进那次运行看红色步骤；多数是股票列表/行情接口临时不可用，点 **Re-run failed jobs** 重试 |
| 页面空白、提示"数据加载失败" | 打开 `https://…/data/latest.json` 看有没有内容；没有说明构建没成功 |
| 想换消息级别 | 改 `pages.yml` 里 `build_static.py --out ../docs` 为 `--msg A`（或 S） |
| 想一天跑两次 | cron 加一行，例如 `- cron: "0 1 * * 1-5"`（UTC 01:00 = 北京 09:00，盘前） |
| 国内访问慢 | GitHub Pages 在国内时快时慢，介意的话见下面「替代方案」 |

---

## 五、想要"能真正用"的完整版

静态站只能看，不能自定义筛选。完整选股器需要 Python 后端 + 约 2GB 内存，免费平台基本跑不动：

| 方案 | 成本 | 说明 |
|---|---|---|
| **国内云主机**（阿里云/腾讯云 2C2G 轻量） | 约 ¥24~60/月 | 国内访问最快；`git clone` 后 `./run.sh`，用 Nginx 反代 + 域名 |
| **Hugging Face Spaces** | 免费（16GB 内存） | 国内访问不稳定；Docker 部署，端口 7860 |
| **Render / Railway** | 免费档 512MB 不够 | 需付费档才跑得动 |

云主机上跑起来后，朋友打开 `http://你的公网IP:8790` 就能用完整选股器（建议加个 Nginx Basic Auth 防陌生人）。

---

## 六、两点提醒

1. **公开仓库 = 代码公开**。策略逻辑、参数都会被人看到；不想公开就只能放静态产物（另建一个仓库只提交 `docs/`）。
2. **合规与免责**：行情来自公开接口，仅供学习研究；页面已带"不构成投资建议"声明，分享给朋友时也请一并说明。
