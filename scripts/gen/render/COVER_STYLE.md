# AI商业周刊 · 封面与社论插图 SVG 风格指南 (`COVER_STYLE.md`)

本指南总结了《AI商业周刊》第 03–07 期封面插图（`cover-money.svg`、`cover-king.svg`、`cover-pillars.svg`、`cover-tug.svg`、`cover-ladder.svg`）以及正文社论插图的统一视觉语言，供 LLM（Gemini）生成新期封面或文章配图时作为系统提示词参考。

---

## 1. 画布与基本约束

- **尺寸与视口**：固定 `viewBox="0 0 1200 800" width="1200" height="800"`（3:2 横幅比例）。
- **无障碍属性**：根节点必须包含 `xmlns="http://www.w3.org/2000/svg" role="img" aria-label="..."`，`aria-label` 用一两句中文客观描述画面构图与隐喻。
- **文件体积**：建议 `12 KB – 60 KB`（硬上限 `200 KB`）；禁止嵌入位图（`<image>`）、`<script>`、`<foreignObject>`、外部 URL（`http://`/`https://`）或事件处理器（`on*`）。
- **无文字原则**：插图内部**不得出现任何 `<text>` 元素、字母、数字或品牌 Logo**（如公司名、型号、货币符号）。所有商业隐喻必须完全靠器物造型与构图传达。

---

## 2. 三色克制色板（Strict 3-Color Editorial Palette）

全图严格只使用以下 **3 个颜色**（不使用渐变、不使用透明度 `opacity`、不使用阴影滤镜）：

| 角色 | 色值 | 用途 |
| :--- | :--- | :--- |
| **纸面底色** | `#f6f8f6` | 全画布背景 `<rect width="1200" height="800" fill="#f6f8f6"/>`、物体留白面、高光面 |
| **墨线主色** | `#121b22` | 所有轮廓描边、人物剪影、器物阴影排线（`<pattern>`）、地面斜线 |
| **焦点朱红** | `#b0381f` | **全图唯一的视觉焦点**（仅占画面 3%–12% 面积）：如红色芯片、红色价签、红色拔河布条、被抽掉的红色梯档、红色选票 |

> **关键规则**：全图绝不出现第 4 种颜色。靠黑白墨线 + 排线密度建立明暗层次，靠唯一一处朱红 `#b0381f` 点出本期核心矛盾。

---

## 3. 版画 / 钢笔线条技法

所有 5 幅现存封面均采用**现代木刻 / 经济报刊钢笔插画（New Yorker / Economist 风格）**：

1. **排线图案（`<defs><pattern>`）**：用 45° 斜线 `<pattern>` 替代灰色填充或渐变：
   ```xml
   <defs>
     <!-- 稀疏斜线（浅灰调） -->
     <pattern id="a" patternUnits="userSpaceOnUse" width="8" height="8" patternTransform="rotate(45)">
       <line x1="4" y1="0" x2="4" y2="8" stroke="#121b22" stroke-width="0.9"/>
     </pattern>
     <!-- 致密斜线（中深灰调） -->
     <pattern id="b" patternUnits="userSpaceOnUse" width="4.6" height="4.6" patternTransform="rotate(45)">
       <line x1="2.3" y1="0" x2="2.3" y2="4.6" stroke="#121b22" stroke-width="1.0"/>
     </pattern>
   </defs>
   ```
2. **描边层级（`stroke-width`）**：
   - 主体轮廓：`1.8` – `2.4`
   - 内部结构 / 砖缝 / 细部：`0.8` – `1.4`
   - 地面水平基准线：`1.6` – `2.0`，下方配一排等距 45° 短斜线（如 `y=690..705`）表现接地感。
3. **人物处理**：若出现人物，一律画成**无面孔的纯黑剪影**（`fill="#121b22"`），仅靠姿态（后仰、伸手、背双肩包、戴学位帽）和比例传达身份，不画五官。
4. **留白与居中构图**：主体集中在 `x ∈ [160, 1040]`、`y ∈ [80, 700]` 区域内，四周保留充足 `#f6f8f6` 留白，便于在深色封面页的白色画框内居中展示。

---

## 4. 现存 5 期封面隐喻范例

| 期数 | 文件 | 核心器物与朱红焦点 |
| :--- | :--- | :--- |
| No.03 | `cover-money.svg` | 数据中心立在歪斜开裂的债券堆上；塔吊正吊起**红色芯片** |
| No.04 | `cover-king.svg` | 透视国际象棋棋盘上浅色王横倒认输；中央**红色芯片棋子**仍矗立 |
| No.05 | `cover-pillars.svg` | **红色空白大价签**横架在硬币柱、服务器机柜、沙漏三根支柱上 |
| No.06 | `cover-tug.svg` | 两名无面孔剪影攥着连续报表纸带拔河；中点系着**红布条** |
| No.07 | `cover-ladder.svg` | 木梯靠在高墙上，上段站着剪影，底段横档被抽空；**红色横档**码在梯脚，年轻剪影伸手够不到 |

---

## 5. Prompt 模板与后处理校验

向 LLM 请求生成封面 SVG 时，附带上述三色约束、`viewBox="0 0 1200 800"`、禁止 `<text>` 与外部引用要求，并要求直接输出完整 `<svg ...>...</svg>`。生成后必须经过校验与清洗：

```bash
python3 scripts/gen/render/svg_sanitize.py input.svg output.svg --require-viewbox 1200x800 --max-bytes 204800
```
