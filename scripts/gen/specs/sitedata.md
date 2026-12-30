# `sitedata` 内容规范（常设看板与实时监测面板）

## 1. 用途与更新节奏

- **用途**：存放站点的常设动态数据页面和专题追踪面板（站点查询 `db.collection("sitedata").limit(20)`，**注意硬上限 20 份文档**，与 `scripts/build.py` 的 `COLLECTIONS["sitedata"]` 对齐）。
- **文档清单与更新节奏**（共 5 种结构，11 份文件）：

| 文档 ID（`data/sitedata/<id>.json`） | 页面 / 用途 | 更新节奏与典型生成时间 |
|---|---|---|
| `watch-ai-capex`、`watch-anthropic-ipo`、`watch-bull-case`、`watch-midterms-ai` | 4 个「关键节点监测」面板（嵌入对应 `specials` 文章） | **每交易日 2 次**：北京时间 **08:13—08:23**（美股收盘后）与 **16:13—16:23**（亚洲收盘后） |
| `watch-compute-supply`、`watch-us-china-llm` | 算力产业链投资观察 & 中美大模型评测监测面板（周度托管） | **每周 1 次**（由对应周度流程维护） |
| `watch-vc-reports` | CB Insights & PitchBook AI 研报发布节奏监测面板（`WEEKLY_MANAGED_WATCHES`） | **每周 2 次**：北京时间 **周三 08:30** 与 **周日 20:30**（`scripts/gen/gen_reports.py`） |
| `domestic` | 「国产替代进度」页（`view="domestic"`），13 个环节评分与事件 | **每周一 08:35** 自动增量巡检（`scripts/gen/gen_domestic.py` / `weekly.yml`）并同步注入选题会、周纵览与正刊 |
| `industry` | 「行业数据」页（`view="data"`）卡片文案与图表数据覆写 | **按财报/价目表动态更新**（如 12/9 更新） |
| `progress` | 「AI 进程看板」页（`view="progress"`）五环判断与 38 项指标 | **每周一早间**（北京时间约 07:56，与 `charts/*` 同步） |
| `unicorns` | 「AI 独角兽名录」页（`view="unicorns"`）元数据 + `rosterAsset` 完整名录 | **每周 1 次**（周四中午约 12:27 北京时间；另附 Excel 下载 blob） |

---

## 2. 五类文档结构（Schema）

### 2.1 `watch-*.json`（关键节点监测面板，4 份）
> 站点渲染器：`aiwTrkDoc(x)`、`aiwTrk`（`source/site.html`）。

- `title`（必填，`string`，<=120）：面板标题，如 `关键节点监测：AI 基建的五种担忧`。
- `special`（必填，`string`）：反向关联的 `specials` slug（如 `ai-capex-worries`）。
- `asOf`（必填，`string`，<=60）：格式 **`北京时间 YYYY 年 M 月 D 日 HH:MM`**（27 字符）。
- `updatedAt`（必填，`string`）：ISO-8601 时间戳（如 `2026-12-11T08:17:16+08:00`）。
- `intro`（必填，`string`，<=800）：说明正方/反方定义与面板性质。
- `note`（必填，`string`，<=800）：更新频率说明、免责或利益披露。
- `groups`（必填，`array<{ id, name }>`，固定 2 项，上限 12）：
  - `[{ "id": "events", "name": "事件节点" }, { "id": "readings", "name": "持续读数" }]`
- `items`（必填，`array<object>`，13—17 项，上限 80）：
  - `id`（`^[a-z0-9-]{1,40}$`）、`group`（`"events"` \| `"readings"`）、`name`（<=80）
  - `when`（`YYYY-MM-DD` 或 `""`）、`whenLabel`（<=40，如 `"持续"`、`"美东12月14日盘后公布"`）
  - `question`（<=240）：可检验的核心问题
  - `pro` / `con`（<=600）：什么读数支持正方 / 什么读数支持反方
  - `status`（**严格 5 选 1 枚举**，`aiwTrkS`）：`pending`（待发生）\| `watching`（跟踪中）\| `pro`（读数偏向正方）\| `con`（读数偏向反方）\| `mixed`（各有支撑）
  - `statusLabel`（string）：**Gotcha — 站点 `aiwTrkDoc` 截断上限为 20 字符！**（既有文件中部分长达 60—77 字符会被截断，新生成请控制在 20 字符以内，如 `"正方：加息25基点"`）
  - `latest`（必填，`{ date: string (<=40), text: string (<=800) }`）：最新一次读数
  - `history`（必填，`array<{ date, text }>`，0—8 项，上限 100）：历史读数（每次更新把旧 `latest` 推入 `history`）
  - `sources`（必填，`array<SourceObject>`，1—6 项，上限 20）：**注意 `aiwTrkDoc` 要求 `url` 必须以 `https://` 开头**（不接受 `http://`）
- `log`（必填，`array<{ at: string (<=40), text: string (<=800) }>`，上限 500；站点展示最新 5 条）：`at` 格式 `M 月 D 日 HH:MM`（如 `12 月 11 日 08:17`）。

### 2.2 `domestic.json`（国产替代进度，1 份）
> 站点渲染器：`aiwDomDoc(x)`、`aiwDom`。

- `title`（`"国产替代进度"`）、`asOf`（`YYYY-MM-DD`）、`intro`（string）
- `summary`（`array<{ text: string }>`，5 条核心结论）
- `method`：`{ dims: 4项 [{ key, name, desc }], scale: string, stages: ["受制","起步","替代中","基本自主","全球领先"], levels: 5级证据枚举 }`
  - 4 个固定维度 `key`：`share`（国内自给率）、`gap`（技术代差）、`scale`（规模与良率）、`eco`（生态与采用）。
- `segments`（13 个固定环节，`array<object>`）：
  - `id`（`ai-chips`, `dram-hbm`, `nand-ssd`, `foundry-advanced`, `equipment`, `eda-ip`, `materials`, `advanced-packaging`, `optical`, `servers`, `software-stack`, `llm`, `compute-services`）
  - `name`、`chain`（5 选 1：`算力硬件` \| `制造与设备` \| `网络与整机` \| `软件与模型` \| `算力服务`）
  - `stage`（5 选 1：`受制` \| `起步` \| `替代中` \| `基本自主` \| `全球领先`）
  - `trend`（3 选 1：`up` \| `flat` \| `down`）
  - `scores`：`{ share, gap, scale, eco }`（整数 `0..5`，其中 `0` 表示暂缺/不适用，站点将 `1..5` 渲染为实心格）
  - `verdict`、`benchmark`、`bottleneck`（<=600）
  - `players`（`string[]`，1—9 家）、`indicators`（4—5 项 `{ name, value, date, src }`）、`nextCheck`（1—2 项 `{ date, what }`）
- `events`（`array<{ date: YYYY-MM-DD, segment: segment.id, text, src }>`）
- `changelog`（`array<{ date: YYYY-MM-DD, text }>`）

### 2.3 `industry.json`（行业数据覆写，1 份）
> 站点通过 `aiwSiteDoc("industry")` 和 `aiwT("industry", cardTitle, field, def)` 按中文卡片标题动态覆写「行业数据」页内容。

- `asOf`（`YYYY年M月D日`）、`updatedAt`（ISO-8601）
- `sources`（`object` 字典）：以短 key（如 `nvidiaQ3`、`tsmcQ3`、`antS1`）映射标准 `{ label, url, level }`。
- `cards`（`object` 字典）：`_page`（`{ kicker, lede }`）+ 18 个以中文卡片标题为键的对象（`{ date, sub?, note?, sources: string[] }`，引用 `sources` 字典的 key；其中 `年化收入：Anthropic 与 OpenAI 分开看` 含 `note_Anthropic`、`note_OpenAI`）。
- `data`（`object` 字典）：20 个固定数据集键（`stats_top`, `stats_supply`, `stats_macro`, `capex`, `rpo`, `tsmc_nodes`, `gpu_rent`, `ant_rev`, `oai_rev`, `token_basket_usd`, `token_basket_cny`, `sub_implied`, `token_econ`, `cn_tokens`, `share_pairs`, `api_share`, `cloud_share`, `cn_chips`, `power`, `vc`, `bonds`），均为结构化数组（详见 `schemas/sitedata.json`）。

### 2.4 `progress.json`（AI 进程看板，1 份）
- `asOf`（`YYYY年M月D日`）、`updatedAt`（ISO-8601）、`cards`（`{ _page: { asOf } }`）
- `rings`（`object`）：固定 5 环键 `pg-l1`（能力）、`pg-l2`（采用）、`pg-l3`（任务）、`pg-l4`（岗位与招聘）、`pg-l5`（劳动力市场），每环 `{ name, temp ("升温"|"降温"|"分化"|"持平"), judge }`。
- `indicators`（`array<object>`，38 项）：每项 `{ ring ("pg-l1".."pg-l5"), name, value, date, region ("美国"|"中国"|"全球"|"韩国"), trend ("↑"|"↓"|"→"|"—"), note?, src?: string(sources字典key) | SourceObject }`（注意 38 项中有 2 项缺 `src`）。
- `sources`（`object` 字典）：短 key 映射 `{ label, url, level }`。

### 2.5 `unicorns.json` + `rosterAsset`（AI 独角兽名录，1 份 + 1 个 Blob）
> 站点渲染器：`aiwUni()`、`aiwUniBuild(doc)`。

- `sitedata/unicorns.json` 顶层字段：`asOf`（`YYYY年M月D日`）、`updatedAt`（ISO-8601）、`count`（整数，当前 377）、`note`、`rosterAsset`（32 位 MD5，指向 `assets/blob/<rosterAsset>.json`）、`download`（Excel 下载 `{ id, name, url, sizeBytes, at }`）、`fx`（汇率表 `{ date, CNY, EUR, GBP, HKD, JPY, KRW, CAD, INR, note, sources }`）、`week`（`{ range, items: [{ name, what, deal, tag ("新晋"|"估值跃升"), src }] }`）、`graduated`（已毕业列表 `[{ name, date, how, src }]`）、`changelog`（`[{ date, text }]`）。
- `assets/blob/<rosterAsset>.json` 中的 `roster[]`（上限 800 家）：
  - `name`、`name_alt?`、`region`（**`"中国"` \| `"海外"`**）、`country`、`layer`（**5 选 1：`模型` \| `基础设施` \| `芯片` \| `应用` \| `具身智能`**）、`what`、`orig: { amount, currency }`、`val`（中文估值文本）、`valUsd`（number，亿美元，用于排序与排名）、`basis`、`date`、`round`、`higher`、`status`（**`"在册"` \| `"新晋"` \| `"即将毕业"`**；站点仅对 `新晋`/`即将毕业` 渲染标签）、`note`、`added`、`profile?`（`^u-[a-z0-9-]{1,40}$`）、`src`、`src2?`。
