# `charts` 内容规范（每周交互式数据表）

## 1. 用途与更新节奏

- **用途**：驱动站点三大常设看板顶部的交互式 SVG/HTML 数据图表（由 `aiwCharts({ view })` 渲染，通过 `aiwChWrap` 注入页面顶部）：
  - `view="board"`（回本看板）消费 **`hyperscalers`** + **`ai_labs`**
  - `view="progress"`（AI 进程看板）消费 **`indicators`** + **`token_share`**
  - `view="unicorns"`（独角兽名录）消费 **`unicorns`**
- **路径与命名**：`data/charts/<table_id>.json`（共 5 份固定文档；站点查询 `db.collection("charts").limit(20)`）。
- **更新节奏与典型生成时间**：
  - **每周一早间 1 次**，通常在 **北京时间周一 07:55**（UTC 周日 23:55，如 `2026-12-06T23:55:32Z`）与 `sitedata/progress.json` 同步批量生成，对应 `report: "数据周报 YYYY-MM-DD"`（周一日期）。

---

## 2. 公共外壳与 5 张表的字段结构（Schema）

每份文件共享相同的顶层外壳：
- `asOf`（必填，`string`）：`YYYY年M月D日`，如 `2026年12月7日`
- `report`（必填，`string`）：`数据周报 YYYY-MM-DD`，如 `数据周报 2026-12-07`
- `updatedAt`（必填，`string`）：ISO-8601 时间戳
- `rows`（必填，`array<object>`）：该表的数据行

> **重要 Gotcha（`evidence` 字段）**：与 `briefs`/`weekly`/`issues` 中严格 5 选 1 的 `level` 不同，`charts/*.json` 使用自由度更高的 `evidence` 字符串，通常以 5 级证据名开头并可在全角括号内附补充口径，如 `"企业披露（8-K）"`、`"企业披露（S-1/A，经 StockTitan 转引）"`、`"媒体转述（彭博）"`、`"第三方可核实（Crunchbase 汇总）"`。

### 2.1 `hyperscalers.json`（四大云厂商季度资本开支与现金流，4 行）
- 每行必填字段：
  - `company`（`"Microsoft"` | `"Alphabet"` | `"Amazon"` | `"Meta"`）
  - `company_cn`（`"微软"` | **`"Alphabet"`** | **`"亚马逊"`** | `"Meta"` — **注意 `aiwCharts` 硬编码查找 `company_cn === "Alphabet"` 和 `"亚马逊"`！不可改成“谷歌”！**）
  - `capex_q3_yi`（`number`，亿美元）
  - `guide_2026_low_yi` / `guide_2026_high_yi`（`number`，亿美元）
  - `fcf_q3_yi`（`number | null`，亿美元）
  - `fcf_ttm_yi`（`number | null`，亿美元）
  - `cloud_growth_pct`（`number | null`，百分比数值如 `48`、`103`、`39.3`）
  - `backlog_yi`（`number | null`，亿美元）
  - `stock_reaction`（`string | null`）
  - `report_date`（`YYYY-MM-DD`）、`note`（string）、`evidence`（string）、`source_url`（https URL）、`report`（`数据周报 YYYY-MM-DD`）

### 2.2 `ai_labs.json`（头部模型公司财务与融资指标，28 行）
- 每行字段：
  - `company`（可选，`string`：`"Anthropic"` | `"OpenAI"`；28 行中有 1 行省略）
  - `item`（必填，`string`）：指标名。**重要：`aiwCharts` 在 `board` 视图硬编码按精确字符串查找以下 `item`**，更新数值时务必保持这些 `item` 键名不变：
    - `"Anthropic 三季度收入"`
    - `"OpenAI 本轮已获承诺"`
    - `"OpenAI 本轮原目标"`
    - `"OpenAI 本轮下调后目标"`
    - `"OpenAI 本轮估值"`
    - `"OpenAI 此前寻求估值"`
  - `value`（必填，`number`）、`unit`（必填，`string`，如 `"亿美元"` | `"美元/股"`）
  - `period`（必填，`string`）、`evidence`（必填，`string`）、`source_url`（必填，`string`）、`report`（必填，`string`）

### 2.3 `indicators.json`（AI 进程五环时序指标，41 行）
- 每行字段：
  - `id`（必填，`string`）：唯一行 ID（如 `ramp_overall_2026-08`）
  - `ring`（必填，`string`，5 选 1 枚举）：**`"① 能力"` \| `"② 采用"` \| `"③ 任务"` \| `"④ 岗位"` \| `"⑤ 劳动力市场"`**
  - `group`（必填，`string`）：分组键，常见值：`challenger`、`cn_unemp`（**`aiwCharts` 硬编码筛选 `r.group === "cn_unemp"`**）、`us`、`capability`、`ramp`、`ramp_provider`、`jobs`、`enterprise`、`national`、`canaries`、`company`
  - `indicator`（必填，`string`）：指标名
  - `period`（必填，`string`）：期别（如 `2026-11`、`2026-01 至 11`）
  - `label`（必填，`string`）：图表短标签（如 `11 月`）
  - `value`（必填，`number`）、`unit`（必填，`string`，如 `%`、`人`、`万人`、`小时`、`美元`）
  - `region`（必填，`string`）、`evidence`（必填，`string`）、`source_url`（必填，`string`）、`report`（必填，`string`）、`note`（可选，`string`）

### 2.4 `token_share.json`（Ramp 企业 AI 支出/用量份额周度序列，10 行）
- 每行必填字段：
  - `week_ending`（`YYYY-MM-DD`）
  - `provider`（**严格 2 选 1**：`"Anthropic"` \| `"OpenAI"` — `aiwCharts` 硬编码过滤这两个值）
  - `share_pct`（`number`，0—100）
  - `source_url`（`https://ramp.com/data/ai-index`）、`report`（`数据周报 YYYY-MM-DD`）

### 2.5 `unicorns.json`（近期 AI 独角兽融资与毕业流水，47 行）
- 每行必填字段：
  - `date`（`YYYY-MM-DD`）、`name`（string）、`country`（string）、`what`（string）
  - `status`（**严格 4 选 1 枚举**，`aiwCharts` 按此分组统计）：**`"新晋"` \| `"名录动态"` \| `"即将毕业"` \| `"已毕业"`**
  - `round`（string）、`amount_yi`（`number | null`，亿美元）、`valuation_yi`（`number | null`，亿美元）、`valuation_basis`（string）、`lead`（string）
  - `evidence`（string）、`source_url`（string）、`report`（`数据周报 YYYY-MM-DD`）

---

## 3. 跨集合关联与注意事项

- **追加式更新**：`ai_labs`、`indicators`、`token_share`、`unicorns` 均为跨周累积表（每行保留各自写入时的 `report` 字段，顶层 `report` / `asOf` 更新为最新周一）；`hyperscalers` 保持 4 家公司的最新一季快照。
- **与 `sitedata` 一致性**：`charts/indicators.json` 的最新读数应与 `sitedata/progress.json` 保持口径一致；`charts/unicorns.json` 的新晋与毕业记录应与 `sitedata/unicorns.json` 的 `week` / `graduated` 一致。
