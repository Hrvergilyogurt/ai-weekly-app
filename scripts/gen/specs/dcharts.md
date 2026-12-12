# `dcharts` 内容规范（每日图表）

## 1. 用途与更新节奏

- **用途**：站点「今日图表」（`today` 页 `#t-chart` 与首页 `aiwHomeChart` 预览卡片）的每日单图数据与三段式解读。每天选取当日最值得用一张图看清的 AI 商业/产业/宏观数据，生成声明式图表规格 `spec`（供渲染器生成 SVG 并写入 `assets/blob/`），附 3 段解读与来源。
- **路径与命名**：`data/dcharts/YYYY-MM-DD.json`（站点查询 `.orderBy("day","desc").limit(60)`）。
- **更新节奏与典型生成时间**：
  - **每日 1 次**，通常在 **北京时间 08:44—08:55**（UTC 00:44—00:55）生成，晚于 `briefs` 约 1.5 小时；对应 `asOf` 如 `北京时间 12 月 11 日 08:55`。

---

## 2. 字段结构（Schema）

> 站点渲染器：`aiwDChart(x)`、`aiwTChart`、`aiwHomeChart`（`source/site.html`）。基于 27 份既有文件分析。

| 字段 | 类型 | 必填 | 约束 / 枚举 / 典型长度 | 站点渲染规则与说明 |
|---|---|---|---|---|
| `day` | `string` | 是 | `^\d{4}-\d{2}-\d{2}$` | 主键，与 `briefs` 按日匹配 |
| `date` | `string` | 是 | `YYYY年M月D日`（10—11 字符） | 元数据 |
| `weekday` | `string` | 是 | 枚举：`周一` \| `周二` \| `周三` \| `周四` \| `周五` \| `周六` \| `周日` | 元数据 |
| `asOf` | `string` | 是 | `北京时间 M 月 D 日 HH:MM`（19—20 字符） | 数据截止时间 |
| `generated` | `object` | 是 | `{ at: ISO-8601 string, by: string }` | 元数据 |
| `tag` | `string` | 是 | 2—5 字符，站点上限 20 字符 | 领域短标签，常见：`中国观察`、`资本市场`、`数据中心`、`芯片`、`就业`、`监管`、`供应链`、`服务器`、`企业软件`、`AI应用`、`信用市场`、`模型公司`、`新云` |
| `title` | `string` | 是 | 17—22 字符，站点上限 120 字符 | 结论型短标题，直接点明数字与趋势，如 `中芯国际产能利用率升到97.3%，接近满载` |
| `file` | `string` | 是 | `dYYYYMMDD-<slug>.svg`（22—39 字符） | 生成的 SVG 逻辑文件名，与 `spec.file` 一致 |
| `url` | `string` | 是 | `^/_blob/[A-Za-z0-9_-]{4,120}$`（39 字符） | SVG 对应的内容寻址 blob 路径（`/_blob/<32位md5>`），由构建/渲染流程写入；**不合格整条丢弃** |
| `alt` | `string` | 是 | 79—253 字符，站点上限 600 字符 | 无障碍描述，以图型开头（`横条图：`、`柱状图：`、`折线图：`）并逐项念出关键数值，与 `spec.alt` 一致 |
| `caption` | `string` | 是 | 89—499 字符，站点渲染截断 **400** 字符 | 图注：以 `来源：` 开头，列出源机构、报告/日期与 `〔证据等级〕`，可附口径说明 |
| `read` | `array<string>` | 是 | **固定 3 段**（站点最多取 4 段，每段上限 900 字符；实测 32—190 字符/段） | 三段式解读：① 读数与变化（发生什么）；② 结构含义与口径边界（为什么重要/有何局限）；③ 下一个检验点（明确时间 + 触发条件） |
| `checks` | `array<string>` | 是 | **固定 4 项**短数字/关键词（3—6 字符/项） | 供 SVG/文本自检的 4 个核心核对值（如 `["97.3%", "93.7%", "85.5%", "11.8"]`），站点不渲染 |
| `srcs` | `array<object>` | 是 | 1—4 条（站点最多取 **4** 条） | 标准来源对象 `{ label, url, level }` |
| `link` | `object` | 是 | `{ view, label, anchor? }` | 站内跳转按钮，规则同 `briefs` |
| `spec` | `object` | 是 | 声明式图表规格（站点不直接渲染 `spec`，供 SVG 生成脚本消费） | 见下表 |

### `spec` 图表规格字段（按 `spec.type` 区分）

公共必填字段（全部 3 种图型）：
- `type`：`string`，枚举 **`"hbar"`**（横向条形图）\| **`"column"`**（纵向柱状图/分组柱状图）\| **`"line"`**（折线图）
- `file`：`string`，同顶层 `file`（`dYYYYMMDD-<slug>.svg`）
- `width`：`string`，固定 **`"wide"`**
- `unit`：`string`，3—45 字符，坐标轴单位与口径短注（如 `中芯国际季度产能利用率（%），条长按 100% 满负荷计`）
- `note`：`string`，53—212 字符，图表底部口径与推算说明
- `alt`：`string`，79—253 字符，同顶层 `alt`
- 可选公共字段：`decimals`（`integer` 0/1/2，数值标签小数位）、`tickDecimals`（`integer` 0，坐标轴刻度小数位）、`plotHeight`（`integer`，如 `360`）。

按 `type` 的专用字段：
1. **`type: "hbar"`**（13/27 份）：
   - `data`（必填，`array<object>`，4—8 项）：每项 `{ label: string, value: number, text?: string, color?: "light"|"muted"|"ink" }`
   - `highlight`（必填，`array<string>`，1—2 项）：需高亮的 `data[].label` 精确字符串
   - `min` / `max`（可选，`number`）：坐标轴上下限（如 `0`、`100` 或 `-6`、`0`）
2. **`type: "column"`**（11/27 份）：
   - `x`（必填，`array<string>`，3—9 项）：X 轴类目/时间标签
   - `series`（必填，`array<object>`，1—2 组）：每组 `{ name: string, values: array<number|null>, color?: "alert"|"muted"|"accent"|"ink"|"light", labels?: array<string|null> }`
   - `highlight`（可选，`array<string>`，1—2 项）：需高亮的 `x` 标签
3. **`type: "line"`**（3/27 份）：
   - `x`（必填，`array<string>`，3—9 项）：X 轴时间点
   - `series`（必填，`array<object>`，1—2 组）：同 `column`
   - `ymin` / `ymax`（必填，`number`）：Y 轴下限与上限
   - `notes`（必填，`array<object>`，1—2 项）：数据点标注 `{ s: integer (series索引), x: integer (x索引), text: string (6—15字符) }`

---

## 3. 编辑规范与引用约定

- **标题**：17—22 字，带核心数字与直接结论，不夸张。
- **三段解读（`read`）**：
  - 严格 3 段，不用 `==高亮==`（前端会剥离 `==`）。
  - 第 3 段必须以「下一个检验点是……」或具体日期收束，写明可证伪的条件（如“若低于 X%，说明……”）。
  - **利益披露惯例**：若图表涉及 Anthropic 或 Claude（如估值、IPO、发债对比），在 `read[2]` 末尾加一句：`本刊写作工具 Claude 由 Anthropic 开发。`（注意若改为 Gemini 生成，需相应评估是否保留/更新披露语句）。
- **图注（`caption`）**：尽量控制在 **400 字符以内**（超出会被 `aiwDChart` 截断），格式：`来源：机构：标题（YYYY-MM-DD）〔证据等级〕；……`。
- **证据等级 `level`**：严格 5 选 1（`企业披露`、`第三方可核实`、`第三方估算`、`本刊推算`、`媒体转述`）。

---

## 4. 跨集合关联与合法链接目标

- **与 `briefs` 联动**：`today` 页用 `aiwPickChart` 按 `day` 精确匹配当日图表；若当日无图且在看最新一日，回退显示最新一条 `dcharts`。
- **与首页联动**：首页顶部卡片 `aiwHomeChart` 展示最新一条 `dcharts`（截断 `read[0]` 前 110 字符），点击跳转到 `today#t-chart`。
- **合法 `link` 目标**：同 `briefs.md` 第 4 节（高频：`industry` + `sec-chips`/`sec-china`/`sec-apps`/`sec-energy`/`sec-cloud`；`markets` + `m-primary`/`m-second`/`m-credit`；`newjobs`；`domestic`；`progress` + `pg-chain`；`board`）。
