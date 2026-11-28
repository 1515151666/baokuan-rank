# 爆款素材榜 · GitHub Pages 版

抓星图榜单（名次/指数/播放）+ TikHub 补互动数（点赞/评论/收藏/转发），每小时自动更新，输出静态 JSON 给 App 或网页读。

## 目录

```
.github/workflows/refresh.yml   每小时跑一次抓取并提交 docs/
scripts/build_pages.py          抓取 + 生成 JSON/HTML
docs/day.json                   日榜（含 statistics）
docs/hour.json                  小时榜
docs/history.json               首次上榜记录
docs/index.html                 简易网页
```

## 部署

1. 仓库 Settings → Secrets and variables → Actions → New repository secret
   - 名字：`TIKHUB_KEY`，值：你的 TikHub API Key（没有就不加，互动数会沿用上次缓存）
2. 仓库 Settings → Pages → Source 选 `Deploy from a branch` → 分支 `main`，目录 `/docs`
3. Actions 页面点一次 `refresh-rank` → `Run workflow` 手动触发首轮

## 访问

```
https://<用户名>.github.io/<仓库名>/day.json
https://<用户名>.github.io/<仓库名>/hour.json
https://<用户名>.github.io/<仓库名>/          # 网页
```

## 说明

- 榜单数据来自星图公开接口，不需要授权；
- 互动数来自 TikHub，`STATS_LIMIT=30` 表示每小时只刷前 30 条，其余沿用缓存（省钱）；
- 免费额度：GitHub Actions 公共仓库不限时长；Pages 每月 100GB 流量。
