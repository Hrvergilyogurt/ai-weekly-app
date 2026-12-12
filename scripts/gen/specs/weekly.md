# `weekly` 内容规范（每周纵览与泡沫监测）

## 1. 用途与更新节奏

- **用途**：每周六发刊的结构化周度总览数据，内嵌在当期周刊页面（`aiwWeekBlock`、`#lv-overview`）及历史周报视图中。包含 5 大板块：① 十段产业链「一周行业纵览」（`overview`）；② 6 条「本周要闻」（`news`）；③ 4—6 条「下周看什么」（`ahead`）；④ 资本市场快照（`markets`）；⑤ 四维 17—18 项指标「泡沫监测看板」（`bubble`）。
- **路径与命名**：`data/weekly/YYYY-MM-DD.json`（每周六日期；站点查询 `.orderBy("day","desc").limit(12)`）。
- **更新节奏与典型生成时间**：
  - **每周六 1 次**，通常在 **北京时间周六 08:23—08:40**（UTC 00:23—00:40）生成，早于完整周刊 `issues` 约 1.5 小时。

---

## 2. 字段结构（Schema）

> 站点渲染器：`aiwWeek(x)`、`aiwMk(m)`、`aiwBb(b)`（`source/site.html`）。基于 6 份既有文件（第 02—07 期）。

### 顶层字段
| 字段 | 类型 | 必填 | 约束 / 典型长度 | 说明 |
|---|---|---|---|---|
| `day` | `string` | 是 | `^\d{4}-\d{2}-\d{2}$`（周六） | 主键，必须与同周 `issues` 的 `day` 一致 |
| `no` | `integer` | 是 | 递增正整数（已有 2—7） | 期号，与同周 `issues.no` 一致 |
| `range` | `string` | 是 | `M月D日—D日` 或 `M月D日—M月D日`（9—12 字符） | 统计周期（通常为上周六至本周五），如 `11月28日—12月4日` |
| `briefDays` | `array<string>` | 是 | 6—7 个 `YYYY-MM-DD` 字符串 | 本周汇总所基于的 `briefs` 日期列表 |
| `generated` | `object` | 是 | `{ at: ISO-8601 string, by: string }` | 元数据 |
| `overview` | `array<object>` | 是 | **固定 10 条**（站点要求至少 5 条，否则整份丢弃） | 十段产业链一周纵览 |
| `news` | `array<object>` | 是 | **6 条**（站点最多取 8 条，0 条整份丢弃） | 本周 6 大要闻 |
| `ahead` | `array<object>` | 是 | 4—6 条（站点最多取 8 条） | 下周日程与看点 |
| `markets` | `object` | 是 | `{ stats: [4], lines: [3] }` | 资本市场周度快照 |
| `bubble` | `object` | 是 | `{ asOf, note, dims: [4], items: [17..18] }` | 四维泡沫监测看板 |

### `overview[]`（十段产业链纵览）
- `seg`（必填，`string`）：**严格 10 选 1**（必须精确匹配 `aiwSeg` 键名，否则整条被站点丢弃）：
  1. `能源与数据中心` → 自动链接 `industry#sec-energy`
  2. `计算芯片与制造` → `industry#sec-chips`
  3. `存储与网络` → `industry#sec-chips`
  4. `云与新云` → `industry#sec-cloud`
  5. `模型与 Token 经济` → `industry#sec-models`
  6. `应用、软件与入口` → `industry#sec-apps`
  7. `中国 AI 产业链` → `industry#sec-china`
  8. `资本市场` → `markets#m-second`
  9. `就业与应用` → `progress#pg-chain`
  10. `宏观与政策` → `board`
- `temp`（必填，`string`）：温度枚举 **`升温` \| `降温` \| `分化` \| `持平`**（站点不匹配会回退为 `持平`）。
- `headline`（必填，`string`）：36—60 字符（上限 300），一句话概括本周该环节动态。
- `reading`（必填，`string`）：14—30 字符（上限 120），关键读数 + 短日期，如 `能源部核电扩容贷款 50 亿美元（10.28）`。
- `sources`（必填，`array<object>`）：1—2 条（上限 3 条），标准来源对象 `{ label, url, level }`。

### `news[]`（本周要闻，6 条）
- `date`（必填，`string`）：`M.D` 短日期（4—5 字符，上限 12），如 `10.29`、`12.4`。
- `field`（必填，`string`）：2—5 字符领域标签（上限 12），如 `信用`、`芯片`、`模型公司`、`资本市场`、`出口管制`、`存储`、`中国观察`、`能源`、`云与新云`、`服务器`、`就业`。
- `title`（必填，`string`）：20—36 字符（上限 200）。
- `what`（必填，`string`）：129—237 字符（上限 900），事实与数据。
- `why`（必填，`string`）：46—124 字符（上限 600），传导与判断。
- `next`（必填，`string`）：29—60 字符（上限 400），下一个检验时间点与指标。
- `level`（必填，`string`）：该条要闻的主证据等级（5 选 1 枚举）。
- `sources`（必填，`array<object>`）：1—2 条（上限 3 条），标准来源对象。

### `ahead[]`（下周看什么，4—6 条）
- `date`（必填，`string`）：`M.D`（4—5 字符，上限 16），如 `12.9`。
- `event`（必填，`string`）：11—45 字符（上限 120），事件与时区，如 `苹果、Palantir 发布季报（美国时间盘后）`。
- `watch`（必填，`string`）：18—53 字符（上限 300），重点观察指标。

### `markets`（资本市场快照）
- `stats`（必填，`array<object>`，**固定 4 条**，上限 4）：
  - `label`（8—25 字符，上限 40）、`value`（2—6 字符，上限 24，如 `−0.8%`、`384.87`）、`unit`（0—3 字符，上限 12，如 `%`、`亿美元`、`基点`、`美分`、`""`）、`sub`（17—38 字符，上限 140，环比/周内走势）、`date`（`YYYY.MM.DD`，10 字符，上限 16）、`level`（5 选 1 枚举）。
- `lines`（必填，`array<object>`，**固定 3 条**，上限 3）：
  - 依次对应：`lab` = `"二级市场 · 股价"`（`anchor: "m-second"`）、`"二级市场 · 信用"`（`anchor: "m-credit"`）、`"一级市场"`（`anchor: "m-primary"`）。
  - `view`：固定 `"markets"`；`n`：整数 **`4` 或 `5`**（站点 `v.n === 5 ? 5 : 4`）；`text`：48—70 字符（上限 300）。

### `bubble`（泡沫监测看板）
- `asOf`（必填，`string`）：`YYYY.MM.DD`（10 字符，同周六日期）。
- `note`（必填，`string`）：固定方法声明（76 字符）：`状态是本刊对每个指标相对历史区间和近期变化的判断：平稳＝在常态区间；观察＝偏离常态或快速变化；警示＝接近或刷新历史纪录。不合成单一指数，不构成投资建议。`
- `dims`（必填，`array<object>`，**严格 4 条**，少于或多于 4 条会导致整个 `bubble` 块被 `aiwBb` 丢弃！）：
  - 固定 4 个 `id` 与 `name`：
    1. `val` / `估值`
    2. `debt` / `债务与信用`
    3. `crowd` / `拥挤与杠杆`
    4. `cash` / `现金流与回本`
  - 每项含：`status`（枚举 **`平稳` \| `观察` \| `警示`**）、`key`（11—24 字符核心读数摘要，上限 80）、`text`（34—47 字符周度变化说明，上限 300）、`src`（1—2 条标准来源对象，上限 3）。
- `items`（必填，`array<object>`，**17—18 条**，站点要求 `8 <= length <= 24`，每条必须含至少 1 条有效 `src`）：
  - 每项：`dim`（`val`|`debt`|`crowd`|`cash`）、`name`（8—18 字符，上限 60，保持跨期指标名一致）、`reading`（3—30 字符，上限 60）、`date`（`YYYY.MM.DD` 或 `YYYY.MM`，6—10 字符，上限 20）、`ref`（9—41 字符上期值与历史纪录对比，上限 160）、`status`（`平稳`|`观察`|`警示`）、`note`（14—59 字符，上限 200）、`src`（1—2 条标准来源对象，上限 3）。

---

## 3. 编辑规范与跨集合关联

- **与 `issues` 精确对齐**：`weekly.day` 和 `weekly.no` 必须与同周 `data/issues/YYYY-MM-DD.json` 完全一致，站点通过 `st.weekly.find(w => w.day === n.day)` 将 `weekly` 嵌入周刊页面。
- **日期格式差异注意**：`weekly` 内部短日期多用点号（`bubble.asOf`、`markets.stats[].date` 用 `YYYY.MM.DD`；`news[].date`、`ahead[].date` 用 `M.D`），而 `day` 和 `briefDays[]` 必须用 ISO `YYYY-MM-DD`。
- **不合成单一泡沫指数**：`bubble` 仅按四维分项标注 `平稳`/`观察`/`警示`，不输出综合打分，不给投资建议。
