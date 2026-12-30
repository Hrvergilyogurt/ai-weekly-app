# `plan` 内容规范（每周一选题会框架）

## 1. 用途与更新节奏

- **用途**：每周一上午汇总过去一周及周一早间全部采编信号，为本周三「特别报道」、周二至周五「每日简报 / 今日图表」、周六「一周行业纵览」与周六「完整周刊（18 栏目）」确立统一的选题框架、封面假设与栏目分工，并避免跨批次重复（例如第 08 期曾出现的「封面故事」与「深度」标题撞车）。
- **路径与命名**：
  - 单一事实来源（SSOT）：`data/plans/<target_saturday>.json`，以**目标周六正刊发刊日**命名（如周一 `2026-12-14` 生成 `data/plans/2026-12-19.json` 对应第 09 期）。
  - 人类可读纪要：`data/plans/<target_saturday>.md`，由 JSON 确定性渲染，并同步作为 GitHub Issue（标签 `editorial-meeting`）的正文。
  - **站点隔离**：`data/plans/` 不在 `scripts/build.py` 的公开 `COLLECTIONS` 白名单中，**不会**进入 `docs/` 或向读者公开，但会由 `scripts/gen/check_schemas.py` 自动执行 Schema 校验。
- **更新节奏**：
  - **每周一北京时间 09:15**（UTC `01:15`，位于周一 08:00 `charts`、08:15 `watch`、08:45 `dchart` 之后，共享 `ai-weekly-publish` 并发组）。
  - 支持通过 `.github/workflows/editorial.yml` 的 `workflow_dispatch` 手动执行 `plan` / `revise` / `approve` / `lock` / `sync`。

---

## 2. 上游输入与核对规则

周一选题会生成器（`scripts/gen/gen_plan.py`）须汇总以下 7 类本地信号，并辅以联网检索验证本周硬日程：

1. **上期周刊元数据与正文目录**（`data/issues/` + `assets/blob/<contentAsset>.json`）：读取 `no`、`theme`、全部文章标题与 `module`，避免连续两期题材或模块过度重叠，并明确哪些议题需要承接跟进。
2. **上期「一周行业纵览」**（`data/weekly/`）：重点消费 `ahead[]`（下周硬日程）、`overview[]`（10 个产业链环节冷暖温度）、`bubble.dims[]`（四维泡沫警示状态）与 `news[]` 的 `next` 验证点。
3. **近 7 日每日简报与每日图表**（`data/briefs/`、`data/dcharts/`）：捕获周末及周一早间最新突发事件与已成图数据线索。
4. **周一 08:00 数据周报**（`data/charts/*.json` 5 张表）：`ai_labs`、`hyperscalers`、`indicators`、`token_share`、`unicorns` 的 `asOf` 与关键读数。
5. **周一 08:15 关键节点监测**（`data/sitedata/watch-*.json` 4 个面板）：`watch-ai-capex`、`watch-anthropic-ipo`、`watch-bull-case`、`watch-midterms-ai` 的 `pending` / `watching` 待验节点。
6. **近期特别报道清单**（`data/specials/*.json`）：避免 `suggestedSlug` 与选题重复。
7. **课程提纲**。完整读取 `scripts/gen/specs/course_outline.md` 及其“来源”指向的 Word 正文和表格。正文案例与完整索引用于定位章节。索引落后、材料缺失或标题不符时先纠正材料。
8. **完整选题池与策划书**。按 `data/plans/TOPIC_POOL.md` 的编号、当前状态和策划书链接读取已公开的策划摘要。本期已有排期及候选按原状态处理。带 `manual_hold` 的条目只用于去重，旧日期失效，禁止转入封面、栏目、特别报道主备选和预告。只有主编明确启用并更新池内状态后才能重新考虑。获准公开的策划摘要放在 `reference/editorial_briefs/`，按第 28 条的链接格式登记。若需本地核对私有 Word，在仓库外以摘要同名存放 .docx，用环境变量 `AIW_PRIVATE_BRIEF_DIR` 指定目录。原件只在本地核对，不写入计划或模型输入。
9. **复核**。生成及修订时在 `inputsSummary.materials` 留存文件校验值和读取结果。若存在 `data/plans/<YYYY-MM-DD>.factcheck.md` 会前核查清单，`gen_plan.py` 自动注入 `plan`/`revise` 提示词并在 `inputsSummary.factcheck` 留存 `path` 与 `sha256`。用 `python -m scripts.gen.run plan --day YYYY-MM-DD --dry-run --skip-build` 试跑，无需发稿或更新 GitHub 议题。

---

## 3. 字段结构与合法枚举

> 完整 Schema 见 `scripts/gen/schemas/plan.json`（Draft 2020-12，内联结构无 `$ref`，兼容 Gemini `responseSchema`）。

| 字段 | 类型 | 必填 | 约束与说明 |
|---|---|---|---|
| `issueDay` | `string` | 是 | `YYYY-MM-DD`，必须是目标周六发刊日 |
| `issueNo` | `integer` | 是 | 本期期号（`1..999`） |
| `meetingDay` | `string` | 是 | `YYYY-MM-DD`，选题会召开日期 |
| `weekRange` | `string` | 是 | 本期统计周期，如 `12月12日—12月18日` |
| `status` | `string` | 是 | 枚举：`draft`（软引导）\| `confirmed`（主方向）\| `locked`（强约束） |
| `editorialNotes` | `string` | 可选 | 主编/编辑部最高优先级覆盖指令（上限 2000 字），所有下游生成器置顶读取 |
| `reviewedBy` / `reviewedAt` / `updatedAt` | `string` | 可选 | 审阅人与时间戳 |
| `generated` | `object` | 是 | `{ at, by }` |
| `inputsSummary` | `object` | 可选 | 实际消费的上游信号快照，便于溯源 |
| `theme` | `string` | 是 | 12–80 字，本期总主题一句话假设 |
| `coverStory` | `object` | 是 | 封面故事暂定标题、核心假设、课程模块、2–6 条待核实数据、证伪/切换条件、备选角度与版画意象 |
| `special` | `object` | 是 | 周三特别报道计划：`targetDay`、`selected`（`primary`\|`backup_1`\|`backup_2`\|`skip`）、`primary`、`backups`（1–2 项） |
| `weeklyGuidance` | `object` | 是 | 给周六 `gen_weekly.py` 的焦点主题、重点盯防产业链环节（10 选 2–6）、泡沫四维验证点（`val`/`debt`/`crowd`/`cash`）与本周硬日程 |
| `columns` | `array<object>` | 是 | 18–34 项（第 12 期起标准目标 **29 篇**，允许 **27–31 篇**；第 11 期及以前锁定兼容 20 栏目 / 28 篇），**必须覆盖全部 21 个固定 `section`**（含「每周要闻」「AI算力产业链投资观察」与「国产替代观察」），允许同一 `section` 规划多篇，每项含 `section`、`workingTitle`、`angle`、`module`、`flexibility`（`fixed`\|`adaptable`\|`open`），以及可选 `target_chars`（目标字数）与 `chart_ideas`（配图规划） |
| `dailyGuidance` | `object` | 可选 | 给周二至周五 `brief`/`dchart`/`watch` 的软引导（不压制突发要闻） |
| `nextPreviewIdeas` | `array<string>` | 可选 | 提前储备供周六正刊 `next`（下期预告）参考的线索 |
| `sources` | `array<object>` | 可选 | 标准来源对象 `{ label, url, level }` |

### 标准 29 篇版式配额参考（第 12 期起 21 个固定栏目，76–96 页 / 8.5–10.0 万字 / 18–25 张图；第 11 期沿用已锁定的 20 栏目 / 28 篇）

- **核心重磅（9 篇）**：`每周要闻 ×1`（2,400–3,400 字，对标《经济学人》This Week，分产品模型 / 产业动态 / 资本市场 / 监管政策 4 板块做 8–12 条 AI 全生态速览）、`封面故事 ×1`（6500–8000 字，3–4 张图）、`社论 ×4`、`辩论 ×1`、`热点话题 ×2`
- **产业与市场深度（9 篇）**：`深度 ×2`（各 4000–6000 字，各 2 张图）、`行业分析 ×1`（2 张图）、`资本市场 ×1`（2 张图）、`AI算力产业链投资观察 ×1`（试运行 4 期，3,000–4,000 字，6 模块 + 跨期假设 ID 追踪）、`国产替代观察 ×1`（第 12 期起固定栏目，2,800–3,800 字，5 模块，2 张图，对接 `domestic.json` 13 环节 SSOT）、`公司观察 ×3`（各 1 张图）
- **生态与人物（6 篇）**：`本周独角兽 ×1`、`人物 ×1`（4000+ 字）、`AI 进程 ×1`、`创业观察 ×1`、`企业案例 ×2`（海外 + 中国）
- **落地、文化与纠偏（5 篇）**：`用 AI 的人 ×1`、`AI 实操 ×1`、`文艺与传媒 ×1`、`图表精选 ×1`（引用本周 `dcharts` 4–5 张图）、`本周辟误 ×1`

---

## 4. 人工审阅与下游消费契约

1. **三态审批语义**：
   - `draft`：周一自动生成初稿，下游视作软引导，周中遇重大突发可调整。
   - `confirmed`：经人工审阅或 `revise` 后确认，作为本周主方向优先执行。
   - `locked`：核心选题锁定，`special`、`coverStory` 及 `flexibility: "fixed"` 栏目须严格执行。
2. **下游生成器消费规则**（当 `data/plans/<saturday>.json` 不存在时均优雅回退至原有自动逻辑）：
   - `gen_special.py`：优先级 `CLI --topic` > `plan.special[selected]`（若 `selected == "skip"` 则直接跳过不生成）> 原自动选题。
   - `gen_weekly.py`：注入 `theme`、`status`、`editorialNotes`、`weeklyGuidance`，同时保持全部 10 个 `SEGMENTS_10` 完整输出。
   - `gen_issue.py`：注入 `theme`、`coverStory`、`editorialNotes`、`nextPreviewIdeas`，并按 `ARTICLE_BATCHES`（4 批次）分批注入对应 `columns` 子集（含每篇 `target_chars` 与 `chart_ideas`），**硬性要求全部规划文章 `workingTitle` 互不重复，且「深度」「热点话题」「行业分析」等栏目与「封面故事」切入点去重**。
   - `gen_brief.py` / `gen_dchart.py`：轻量注入 `dailyGuidance.briefPriorities` / `dailyGuidance.dchartIdeas` 作为参考线索，次于当日突发要闻。

---

## 5. Gotchas

- **日期键必须是目标周六**：由 `common.issue_saturday(d)` 计算，确保周一至周六所有生成器命中同一份计划文件。
- **20 栏目全覆盖与全刊防重**：`columns[]` 必须覆盖全部 20 个固定 `section`（目标 28 篇 / 允许 26–30 篇），且所有规划文章的 `workingTitle` 必须互不重复（尤其 `深度`、`热点话题`、`行业分析` 不得与 `封面故事` 撞题）。
- **Tracker 约束**：`special.*.tracker` 仅允许引用既有 `watch-*` 面板或留空（受前端 `sitedata` 10 份文档上限限制，禁止新造面板）。
