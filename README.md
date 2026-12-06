# AI商业周刊 App

把网站「AI商业周刊」做成可以装到手机桌面的 App（PWA），内容每天自动和网站同步。

**App 地址：https://hrvergilyogurt.github.io/ai-weekly-app/**

## 怎么装到手机上

| 手机 | 步骤 |
| --- | --- |
| iPhone / iPad | 用 **Safari** 打开上面的地址 → 点底部的「分享」按钮 → 「添加到主屏幕」 |
| 安卓 | 用 Chrome 或手机自带浏览器打开 → 点页面底部的「安装」，或在浏览器菜单里选「安装应用 / 添加到主屏幕」 |
| 微信里打开的 | 微信不能直接安装：点右上角「…」→「在浏览器打开」，再按上面的步骤 |

装好后桌面上会出现「AI商业周刊」图标，点开是全屏阅读；看过的内容没网时也能打开。

## 内容怎么同步

```
网站（claude.ai 上的 AI商业周刊）
   │  每天北京时间 7:47、9:47，定时任务读取网站页面、数据库和图片文件
   ▼
本仓库：source/ 网站页面 · data/ 数据库导出 · assets/blob/ 图片和文件
   │  scripts/sync.sh → scripts/build.py 生成 docs/
   ▼
GitHub Pages 发布 docs/ → 读者手机上的 App 打开时自动拿到最新内容
```

- 网站改版：App 用的就是网站的同一份页面，下次同步后 App 自动换成新样子。
- 网站有新简报：App 开着时会在底部提示「×月×日的每日简报已更新」。
- 省流量：数据按栏目分成多个文件，文件名随内容变化；读者每次打开只下载有变化的部分（平时一天约 100KB），没变化时几乎不耗流量。

## 和网站的区别

- **投票**：App 只显示目前的投票结果，不能投票（投票要用 claude.ai 账号）。
- **字体**：标题和数据用的字体都放在 App 里，不连 Google（大陆经常连不上）；正文用手机自带的中文字体（苹方、思源黑体）。
- **更新时间**：网站更新后，App 最晚在下一次同步（每天 7:47、9:47）后更新。

## 目录

| 路径 | 内容 |
| --- | --- |
| `docs/` | 生成的 App（GitHub Pages 发布的就是这里），不要手改。`feed.json` 是数据目录，`feed/` 是各栏目的数据文件 |
| `source/site.html` | 网站页面的原样备份 |
| `data/<集合>/` | 网站数据库导出：briefs 每日简报、weekly 周纵览、issues 周刊、specials 专题、sitedata 数据页、charts / dcharts 图表 |
| `assets/blob/` | 网站里的图片、PDF 等文件（网站里写作 `/_blob/<编号>`） |
| `assets/fonts/` | 标题字体 Noto Serif SC、数据字体 IBM Plex Mono（`scripts/fetch_fonts.py` 下载，按字切片，手机只下载用到的部分） |
| `assets/icons/`、`assets/mast-subset.*` | App 图标和报头字体 |
| `scripts/build.py` | 生成 `docs/` |
| `scripts/sync.sh` | 放入新导出 → 生成 → 有变化才提交推送 |
| `scripts/blobs.py` | 找出还没下载的网站文件、把下载好的文件放进 `assets/blob/` |
| `scripts/app/` | App 外壳：只读数据层、离线缓存、安装提示 |
| `scripts/make_icons.py` | 重新生成图标（只在换图标样式时用） |
| `scripts/fetch_fonts.py` | 重新下载字体（只在网站换字体时用） |

投票的原始导出按 claude.ai 用户编号命名，不进仓库（见 `.gitignore`）；App 里只放去掉编号和时间的票数。

## 每天怎么同步（给定时任务看的）

1. 用 Artifact 工具读网站 `https://claude.ai/artifact/74bWiKs3M1TzDCgbAVU2P4`，拿到网站页面 HTML 的本地路径。
2. 用 ArtifactData 的 `list`（`out_dir` 设为同一个导出目录，`query.limit` 1000）导出这些集合：
   `briefs weekly issues specials sitedata charts dcharts votes dvotes`。不要导出 `drafts`。
3. `python3 scripts/blobs.py missing <网站页面> <导出目录>` 列出要下载的文件编号；
   每个编号用 Artifact read（`path` 设为编号）下载，再 `python3 scripts/blobs.py add <下载的文件>...`。
   重复这一步直到没有输出。
4. `bash scripts/sync.sh <网站页面> <导出目录>`。

## 手动生成

```bash
python3 scripts/build.py                          # 用仓库里现有的数据生成 docs/
python3 -m http.server 8765 --directory docs      # 本机预览：打开 http://localhost:8765/
```

## 已知限制

- `github.io` 在中国大陆有时打不开或很慢；装到桌面后，看过的内容离线也能看。
- 微信内置浏览器不能安装 App，需要先「在浏览器打开」。
- 网站里指向 claude.ai 的链接（例如需要登录的页面），读者没有权限时打不开。
