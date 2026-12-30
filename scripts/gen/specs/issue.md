# `issue` 内容规范（周刊正刊：元数据 + 完整正文 Blob）

## 1. 用途与更新节奏

- **用途**：每周六发行的《AI商业周刊》完整杂志正刊（每期 25—29 篇文章，分 16—18 个栏目，配封面插图 SVG、内文图表/信息图 SVG、PDF 整刊下载）。
- **双文件存储结构**：
  1. **元数据索引**：`data/issues/YYYY-MM-DD.json`（轻量文档，`articles: []` 为空数组，通过 `contentAsset` 指向正文 JSON 的 32 位 MD5 ID；站点查询 `.orderBy("day","desc").limit(60)`）。
  2. **完整正刊 JSON**：`assets/blob/<contentAsset>.json`（约 280—440 KB；站点按 `r.contentAsset` 拉取后与元数据合并再交由 `aiwIssue(x)` 渲染）。
- **更新节奏与典型生成时间**：
  - **每周六 1 次**，通常在 **北京时间周六 09:50—10:02**（UTC 01:48—02:02）发刊；`asOf` 截止到周五美东收盘（如 `2026年12月4日（美股为美东12月4日收盘）`）。

---

## 2. 字段结构（Schema）

> 站点渲染器：`aiwIssue(x)`、`aiwArt(a,i)`、`aiwBlk(b)`、`aiwBlock`、`aiwImg`、`aiwFigs`、`aiwBodyFigs`（`source/site.html`）。基于第 02—07 期共 6 期 160 篇文章分析。

### 2.1 顶层字段（元数据与正文 Blob 共享框架）

| 字段 | 类型 | 必填（元数据 / Blob） | 约束 / 典型长度 | 说明 |
|---|---|---|---|---|
| `day` | `string` | 是 / 是 | `^\d{4}-\d{2}-\d{2}$`（周六） | 主键，与同周 `weekly.day` 一致 |
| `no` | `integer` | 是 / 是 | 1—999（已有 2—7） | 期号，显示为 `No.07` |
| `dateLabel` | `string` | 是 / 是 | `YYYY年M月D日`（10—11 字符，上限 30） | 发刊日期 |
| `asOf` | `string` | 是 / 是 | 10—27 字符（上限 40） | 正文数据截止口径，如 `2026年12月4日（美股为美东12月4日收盘）` |
| `theme` | `string` | 是 / 是 | 24—40 字符（上限 80） | 本期总主题一句话 |
| `contentAsset` | `string` | **仅元数据必填** | 32 位十六进制 MD5 | 指向 `assets/blob/<contentAsset>.json` |
| `generated` | `object` | 推荐 / 是 | `{ at: ISO-8601, by: string }` | 第 02 期元数据缺此字段，新刊均应填写 |
| `coverArt` | `object` | 可选 / 可选 | `{ file, url, alt, credit }` | 封面插图 SVG（第 03—07 期均有；`url` 须匹配 `^/_blob/[A-Za-z0-9_-]{4,120}$`，`credit` 固定 `"插图：AI商业周刊"`） |
| `pdf` | `object` | 是 / 是 | `{ id, name, url, pages, sizeBytes }` | 整刊 PDF 信息；`name` 格式 `AI商业周刊-第07期-20261205.pdf`，`pages` 实测 70—89 |
| `front` | `object` | 无 / **Blob 必填** | 卷首语（主编导读 + 关键数字） | 见 2.2 |
| `articles` | `array<object>` | `[]` / **Blob 25—29 篇** | 站点上限 **40** 篇；空则整期丢弃 | 见 2.3 |
| `next` | `object` | 无 / 可选（5/6 期有） | `{ title: string (<=120), items: string[] (5—6条, <=8条, 每条<=300) }` | 下期预告 |

### 2.2 `front`（卷首语）
- `title`（必填，`string`）：7—17 字符（上限 120），卷首语标题。
- `byline`（必填，`string`）：固定 `"主编"`（上限 60）。
- `paras`（必填，`array<string>`）：5—7 段（上限 12 段，每段 77—456 字符，上限 2000）。
- `figures`（必填，`array<object>`）：历史文件含 5—6 项，**注意站点 `aiwIssue` 只截取前 4 项（`.slice(0, 4)`）！** 每项 `{ value (<=30), unit (<=12), text (<=200), src: SourceObject }`。

### 2.3 `articles[]`（单篇文章）
| 字段 | 类型 | 必填 | 约束 / 典型长度 | 说明 |
|---|---|---|---|---|
| `id` | `string` | 是 | `^[a-z0-9-]{1,40}$`（实测 4—23 字符） | 期内唯一 slug（如 `l-cashflow`、`cover`、`co-amazon`），渲染时自动加 `lv-` 前缀 |
| `section` | `string` | 是 | 2—7 字符（上限 20），枚举见下方 | 栏目归类，决定目录分组与栏目页聚合（`aiwCols`） |
| `column` | `string` | 推荐 | 0—17 字符（上限 30） | 子栏目标签，如 `社论`、`资本与回报`、`五环读数`、`亚马逊`、`实操 07` |
| `title` | `string` | 是 | 7—36 字符（上限 200） | 文章标题 |
| `deck` | `string` | 是 | 63—242 字符（上限 800） | 导语/摘要，概括核心结论与关键数字 |
| `byline` | `string` | 是 | 固定 `"本刊编辑部"`（上限 60） | 署名 |
| `minutes` | `integer` | 是 | 1—15（站点要求 `1..119`） | 预计阅读分钟数 |
| `module` | `string` | 是 | 3—54 字符（上限 80） | 对应课程提纲章节，见 [course_outline.md](course_outline.md) |
| `art` | `object` | 可选 | `{ file, url, alt, caption?, credit }` | 文章题图/插图 SVG（`credit` 固定 `"插图：AI商业周刊"`） |
| `figures` | `array<object>` | 可选 | 1—5 张（站点上限 **12** 张） | 内文图表/信息图：`{ file, url, title (<=120), alt (<=600), caption (<=400), after (<=200), kind: "chart"\|"infographic", span: "wide"\|"col" }`。**`after` 为定位锚串**：`aiwBodyFigs` 在 `body` 文本中查找首个包含 `after` 子串的块，将图插在该块之后（找不到则插文末） |
| `body` | `array<object>` | 是 | 3—52 块（站点上限 **300** 块） | 结构化正文块，见 2.4 |
| `sources` | `array<object>` | 是 | 1—58 条（**站点仅渲染前 40 条** `.slice(0, 40)`） | 标准来源对象 `{ label, url, level }` |
| `related` | `array<object>` | 推荐 | 1—4 条（站点上限 **4** 条） | 站内延伸阅读 `{ view, label (<=60), anchor? }`，`view` 须通过 `aiwView` |

### 2.4 `articles[].section` 合法枚举与栏目映射（`aiwCols`）
自第 12 期起固定为 21 个 `section` 值（其中 16 个直接对应 `aiwCols` 栏目页，另 5 个为 `每周要闻`、`封面故事`、`深度`、`AI算力产业链投资观察`、`图表精选`；第 10—11 期兼容 20 个 `section`）：
- `每周要闻`（第 10 期起每期 1 篇，2,400–3,400 字：对标《经济学人》This Week，按产品与模型迭代 / 产业动态 / 资本市场 / 监管政策四大板块编排 8–12 条 AI 全生态高密度速览，已单独立篇的重头事件仅作精炼索引）
- `封面故事`（每期 1 篇；`aiwIssue` 通过 `section === "封面故事"` 识别封面文章！）
- `社论`（每期 3—4 篇，映射 `leaders`）
- `辩论`（每期 1 篇，映射 `debate`）
- `热点话题`（每期 2—3 篇，映射 `topics`）
- `深度`（每期 2—3 篇）
- `行业分析`（每期 1 篇，映射 `industry`）
- `资本市场`（每期 1—2 篇，映射 `markets`）
- `AI算力产业链投资观察`（第 10 期起试运行 4 期，每期 1 篇，3,000–4,000 字：按本周结论 / Capex 追踪 / 光互连验证 / 业绩与定价 / 判断修订 / 下期验证六模块跨周追踪）
- `国产替代观察`（第 12 期起固定栏目，每期 1 篇，2,800–3,800 字，2 张图，映射 `domestic`：聚焦中国 AI 芯片/制造/存储/设备/软件生态等 13 环节进展、卡点账本、供给与良率核验、下游采用与生态迁移及下期验证 5 模块，对接 `domestic.json` SSOT）
- `公司观察`（每期 3 篇，映射 `watch`）
- `本周独角兽`（每期 1 篇，映射 `unicorns`）
- `人物`（每期 1 篇，映射 `people`）
- `AI 进程`（每期 1 篇，映射 `progress` / `newjobs`）
- `创业观察`（每期 1 篇，映射 `startups`）
- `企业案例`（每期 1—2 篇，映射 `cases`）
- `用 AI 的人`（每期 1 篇，映射 `users`）
- `AI 实操`（每期 1 篇，映射 `practice`）
- `文艺与传媒`（第 04 期起每期 1 篇，映射 `media`）
- `图表精选`（每期 0—1 篇）
- `本周辟误`（每期 0—1 篇，映射 `errata`）

### 2.5 `body[]` 正文块类型（`aiwBlk` 严格枚举）

| `t` | 必填字段 | 可选字段 | 站点截断限制与渲染方式 |
|---|---|---|---|
| `"h"` | `text` | — | 小节标题（`<h2>`），上限 120 字符 |
| `"p"` | `text` | — | 正文段落（`<p>`），上限 3000 字符；支持 `==高亮==` 行内标记（渲染为 `<span class="mark">`） |
| `"list"` | `items: string[]` | — | 无序列表（`<ul>`），最多 30 项，每项上限 800 字符；支持 `==高亮==` |
| `"table"` | `head: string[]`, `rows: string[][]` | `note: string` | 表格：最多 **8 列 × 40 行**，单元格上限 400 字符，`note` 上限 300 字符 |
| `"note"` | `text` | — | 边注/口径提示框，上限 3000 字符 |
| `"ask"` | `text` | — | 「讨论」思考题框，上限 3000 字符 |
| `"quote"` | `text` | `by: string` | 引语（`<blockquote>`），`text` 上限 3000，`by`（出处）上限 80 字符 |
| `"formula"` | `text` | `note: string` | 公式块（`<code>`），`text` 上限 300，`note` 上限 400 字符 |
| `"steps"` | `items: { name, note }[]` | — | 步骤列表（`<ol class="steps">`），最多 20 项，`name` 上限 80，`note` 上限 600 字符 |

> **注意**：`stats` 块类型**仅**在 `specials` 中受支持，`issue` 文章的 `aiwBlk` 会丢弃 `t: "stats"`！

---

## 3. 编辑规范与跨集合关联

- **行内高亮**：在 `p` 和 `list` 中可用 `==关键数字或判断==` 标出要点（每篇适度使用，不要整段高亮）。
- **社论与辩论**：社论标题即立场、不署名（`byline: "本刊编辑部"`）；辩论呈正反双方最强论据并写明可证伪指标，本刊不站队。
- **跨集合关联**：
  - `day` / `no` 与 `data/weekly/YYYY-MM-DD.json` 严格一致。
  - `articles[].module` 锚定 [course_outline.md](course_outline.md)。
  - `articles[].related` 链接站内常设看板（高频：`markets#m-credit`/`m-second`/`m-primary`/`m-bubble`、`industry#sec-chips`/`sec-cloud`/`sec-china`/`sec-energy`/`sec-apps`/`sec-models`/`ind-eco`、`unicorns#u-roster`、`progress#pg-chain`/`pg-firms`/`pg-l3`、`practice#p-perm`/`p-templates`/`p-guide`、`board`、`domestic`、`newjobs`、`watch`）。
  - 网站先发的 `specials` 编入正刊时，可精简改编为 `深度` 或 `热点话题` 文章，并更新对应 `specials` 的 `issueLabel`。

---

## 4. 硬核证据、引文与防错红线（第08期专项审计固化）

1. **证据分级跟随实际材料**：`企业披露` 必须指向 SEC/交易所官方申报原件或公司官方 IR/新闻室；若仅读到媒体转述，必须降级为 `媒体转述` 并署实际载体。`本刊推算` 须链接本刊站点或显式注明底稿/计算依据，不得裸挂第三方新闻链。
2. **严禁伪造 URL 与跨机构复用**：
   - 严禁把站内 `related[].view` / `specials` slug 拼接成 `economist.com` 等外部 URL。
   - 严禁输出 `vertexaisearch.cloud.google.com`、Google/短链跳转或 `drive.google.com` 私有链接。
   - 同一规范化 URL 不得在不同机构/标题或不同证据等级下重复使用（跨处复用须逐条确认落点正文能否支持对应断言）。
3. **跨篇单一指标真相源（SSOT）与算术自洽**：同一核心指标（如名义/不变价 CapEx 基数、平减指数、并网转化率、单季 AI 收入、五厂现金流）在卷首语、封面故事、深度、公司观察、图表与表格中共用同一套未舍入输入；表内同比、差额与占比必须可复算，缺失值标明待补，不得默认为零。
4. **截稿日纪律**：正文与 `sources[].label` 中的事件/文件日期不得晚于当期 `day` / `asOf`；晚于截稿日的更新不得倒填为截稿时依据。
5. **单位换算与倍数表述**：`$B × 10 = 亿美元`（如 `$132.5B = 1,325 亿美元`）；MTBF 等工程时间单位须核对小时/分钟；倍率变化统一写「增至 N 倍（增幅 (N-1)×100%）」，避免歧义性的「上涨 N 倍」；杜绝常见错别字（如 `标椎` → `标准`）。
6. **法律、监管与交易状态精确区分**：严禁将国会提案（如 `S.5889`、`H.Res.1691`）写为已生效法律；严禁将起诉书/指控写为已定罪或增补未起诉罪名；严禁将附条件/已终止协议写为已完成交割。
7. **调查范围与财务口径边界**：引用问卷/调研须标明受访人群、样本量与期间，严禁跨群体外推或将自报当审计账目；严格区分 GAAP/Non-GAAP、单季/累计（如 9M）、营收/毛利/FCF 口径。
8. **SEC / 监管文件原件核验**：引用 SEC EDGAR 须核对 CIK、申报号（accession）、表格类型（严禁将 `NT 10-Q`/`12b-25` 与正式 `10-Q` 混淆）及报告期；引用美联储会议纪要（`fomcminutes`）须注意其滞后议息会议约 3 周发布，不得与当周会议声明混淆。
9. **图表与正文强一致**：标题/导语提及的图数（如「五张图」）必须等于实际 `figures` 数量；标题/图注承诺「折线」或「趋势线」的 SVG 图表必须包含真实 `<path>` 或 `<polyline>` 元素；外部 SVG blob 内的文字与数字须纳入发刊前复核。
