# AI商业周刊 · 确定性渲染工具 (`scripts/gen/render/`)

本目录包含供 GitHub Actions + Gemini 内容生产流水线调用的确定性渲染与校验工具，全部仅依赖 Python 3 标准库 + 系统无头 Chrome（无第三方 Python 包依赖）。

## 文件一览

| 文件 | 作用 |
| :--- | :--- |
| `svgchart.py` | 将图表 `spec` JSON 渲染为本刊统一风格的 SVG（支持 `hbar`、`column`、`line`、`dumbbell`、`stacked_hbar`、`stacked_column`、`bignum`），并提供内容寻址写入函数 `store_blob()` |
| `issue_pdf.py` | 将当期 `contentAsset` JSON（及可选 `data/weekly/<day>.json`、封面与图表 SVG）排版为 A4 印刷级 HTML，并通过无头 Chrome 导出整期 PDF |
| `svg_sanitize.py` | 校验并清洗 LLM 生成的封面/插图 SVG（XML 完整性、`viewBox`、禁脚本/外链/事件处理器、体积与节点数上限） |
| `COVER_STYLE.md` | 本刊 3 色版画风格封面 SVG 设计规范（供 Prompt 注入给 Gemini） |
| `raster.py` | 用无头 Chrome 将 SVG 栅格化为 PNG，或生成「原图 \| 新渲染」并排对照图 |
| `tests/test_render.py` | 覆盖全部 27 个现存 dcharts、5 张封面 SVG、异常输入清洗与第 07 期 HTML 排版的单元测试 |

---

## 快速用法

### 1. SVG 图表渲染与 Blob 写入

```python
from scripts.gen.render.svgchart import render, store_blob

svg_text = render(spec)
blob_id, blob_url = store_blob(svg_text.encode("utf-8"), "svg", repo_root=".")
# -> ('<md5>', '/_blob/<md5>'), 文件写入 assets/blob/<md5>.svg
```

CLI：
```bash
# 渲染单张图表
python3 scripts/gen/render/svgchart.py render data/dcharts/2026-12-11.json /tmp/out.svg

# 重渲染全库 dcharts 并生成并排 PNG 对照图
python3 scripts/gen/render/svgchart.py check-all --out /tmp/svgcheck --compare 6
```

### 2. 整期 PDF 生成

```python
from scripts.gen.render.issue_pdf import render_issue_pdf

meta = render_issue_pdf(
    "assets/blob/d71a79388c1ae29ae4573c901a1821e1.json",
    "/tmp/pdfcheck/issue-07.pdf",
    repo_root=".",
)
# -> {'path': '...', 'pages': 71, 'sizeBytes': 4663172}
```

CLI：
```bash
python3 scripts/gen/render/issue_pdf.py \
  assets/blob/d71a79388c1ae29ae4573c901a1821e1.json \
  /tmp/pdfcheck/issue-07.pdf
```
> 若未显式传入 `--weekly`，会自动根据 `issue["day"]` 查找 `data/weekly/<day>.json` 并渲染「一周行业纵览」页。

### 3. LLM 封面 SVG 校验与清洗

```python
from scripts.gen.render.svg_sanitize import sanitize_svg

clean_svg, warnings = sanitize_svg(
    llm_output,
    expected_viewbox=(1200, 800),
    allow_text=False,
    strict=True,
)
```

CLI：
```bash
python3 scripts/gen/render/svg_sanitize.py raw.svg clean.svg --require-viewbox 1200x800 --no-text --strict
```

### 4. 运行单元测试

```bash
python3 -m unittest discover -s scripts/gen/render/tests -v
```

---

## CI 环境依赖（GitHub Actions Ubuntu Runner）

- **Python 依赖**：**无**（仅使用 Python 3.10+ 标准库）。
- **系统 apt 依赖**：
  - `google-chrome-stable`（GitHub `ubuntu-latest` 预装；或可用 `chromium` 并设置 `CHROME=chromium`）
  - `fonts-noto-cjk`（提供 `Noto Sans CJK SC` 与 `Noto Serif CJK SC` 正文/标题字体；刊头 `assets/mast-subset.woff2` 与 `assets/fonts/` 已内置于仓库）
  - `poppler-utils`（可选，提供 `pdfinfo`/`pdftoppm` 用于精确页数统计与视觉回归抽检；缺失时 `issue_pdf.py` 会自动回退到正则页数统计）

```bash
sudo apt-get update && sudo apt-get install -y fonts-noto-cjk poppler-utils
```
