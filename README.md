# AI商业周刊（网站 + App）

把「AI商业周刊」做成既可在浏览器直接阅读、也可安装到手机桌面的全功能 PWA App。内容生产、图表绘制、周刊 PDF 排版和发布全部运行在 GitHub 上，不依赖外部闭源托管平台。

**在线地址：https://hrvergilyogurt.github.io/ai-weekly-app/**

## 怎么装到手机上

| 手机 | 步骤 |
| --- | --- |
| iPhone / iPad | 用 **Safari** 打开上面的地址 → 点底部的「分享」按钮 → 「添加到主屏幕」 |
| 安卓 | 用 Chrome 或手机自带浏览器打开 → 点页面底部的「安装」，或在浏览器菜单里选「安装应用 / 添加到主屏幕」 |
| 微信里打开的 | 微信不能直接安装：点右上角「…」→「在浏览器打开」，再按上面的步骤 |

装好后桌面上会出现「AI商业周刊」图标，点开是全屏阅读；看过的内容离线也能打开。

## 自动采编与发布流程

```
GitHub Actions 定时任务（每天 / 每周）
   │  scripts/gen/ 调用 Gemini API（自带 Google Search Grounding）联网检索并生成 JSON
   │  scripts/gen/render/ 渲染 SVG 图表、封面版画与 A4 周刊 PDF
   │  scripts/gen/check_schemas.py 执行 Schema 与来源链接校验
   ▼
本仓库：data/ 各栏目 JSON · assets/blob/ 图表 SVG / 封面 / PDF
   │  scripts/build.py 生成 docs/（静态网站 + PWA 外壳）
   ▼
GitHub Pages 自动发布 docs/ → 读者打开网站 / App 自动获取最新内容
```

## 更新节奏（北京时间）

| 栏目 | 集合 | 频率 | 时间 | 对应 Workflow |
| --- | --- | --- | --- | --- |
| 每日简报 | `briefs` | 每天 | 07:25 | `.github/workflows/daily.yml` |
| 关键节点监测 | `sitedata/watch-*` | 每天 | 08:15 | `.github/workflows/daily.yml` |
| 今日图表（含 SVG） | `dcharts` | 每天 | 08:45 | `.github/workflows/daily.yml` |
| 一周行业纵览 | `weekly` | 每周六 | 08:25 | `.github/workflows/weekly.yml` |
| 完整周刊 + 封面 + PDF | `issues` | 每周六 | 09:45 | `.github/workflows/weekly.yml` |
| 数据周报图表 | `charts` | 每周一 | 08:00 | `.github/workflows/weekly.yml` |
| 特别报道（网站先发） | `specials` | 每周三 + 手动指定 | 10:00 / 按需 | `.github/workflows/special.yml` |

所有任务也均支持在 GitHub 仓库的 **Actions** 页面手动点 **Run workflow** 立即触发（可指定日期、强制重跑，或为特别报道指定自定义题目）。

## 密钥与模型配置

在仓库 **Settings → Secrets and variables → Actions** 中配置：
- **Secret `GEMINI_API_KEY`（必填）**：Google AI Studio API Key（支持 `AQ.` 与 `AIza` 格式，需开通付费以启用 Google Search Grounding）。
- **Variable `GEMINI_MODEL`（可选）**：默认 `gemini-3.8-flash`。
- **Variable `GEMINI_PRO_MODEL`（可选）**：长文/周刊模型，默认与 `GEMINI_MODEL` 相同。
- **Variable `GEMINI_BASE_URL`（可选）**：默认 `https://generativelanguage.googleapis.com/v1beta`。

## 目录结构

| 路径 | 内容 |
| --- | --- |
| `docs/` | 构建产物（GitHub Pages 发布目录），不要手改 |
| `source/site.html` | 网站前端源码（由 `scripts/build.py` 打包为 `docs/index.html`） |
| `data/<集合>/` | 全部栏目的结构化数据：`briefs`、`dcharts`、`weekly`、`issues`、`specials`、`sitedata`、`charts` |
| `assets/blob/` | 图表 SVG、封面插图、周刊完整内容 JSON 与 PDF（按内容 MD5 命名） |
| `assets/fonts/` | 离线字体（Noto Serif SC 切片、IBM Plex Mono、报头字体），不依赖 Google Fonts |
| `scripts/gen/` | Gemini 自动采编引擎、各栏目生成器、规范文档 (`specs/`)、Schema (`schemas/`) 与图表/PDF 渲染器 (`render/`) |
| `scripts/build.py` | 将 `source/` + `data/` + `assets/` 打包为 `docs/` |
| `.github/workflows/` | 每日、每周与特别报道自动化发布任务 |

## 本地运行与预览

```bash
pip install jsonschema

# 本地测试生成（不落盘）
GEMINI_API_KEY="你的Key" python3 -m scripts.gen.run brief --dry-run

# 生成并自动校验 + 重新打包 docs/
GEMINI_API_KEY="你的Key" python3 -m scripts.gen.run brief

# 仅校验数据并重新打包 docs/
python3 -m scripts.gen.run build-check

# 本地预览网站
python3 -m http.server 8765 --directory docs
```
