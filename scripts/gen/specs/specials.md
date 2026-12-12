# `specials` 内容规范（特别报道 / 网站先发长文）

## 1. 用途与更新节奏

- **用途**：针对重大突发事件或深度议题的长篇专题报道（如 Anthropic IPO、美国中期选举后 AI 政策、英伟达财报/治理风波、A 股 AI 行情、AI 基建担忧辩论等），先在网站首页「特别报道」区发布（`section: "特别报道 · 网站先发"`），后续视情况编入周六正刊。部分特别报道会挂接实时追踪面板（`tracker` 字段指向 `sitedata/watch-*.json`）。
- **路径与命名**：`data/specials/<slug>.json`，其中 `<slug>` 必须匹配 `^[a-z0-9-]{1,40}$`（如 `ai-capex-worries.json`、`anthropic-ipo.json`；站点查询 `.limit(30)`）。
- **更新节奏与典型生成时间**：
  - **事件驱动 / 不定期**（目前 21 篇，平均每周 2—4 篇，常在重大财报、监管政策或市场剧烈波动后 24 小时内发布或更新）。

---

## 2. 字段结构（Schema）

> 站点渲染器：`aiwSp(id, x)`、`aiwTrkBody`（`source/site.html`）。基于全部 21 份既有文件分析。

| 字段 | 类型 | 必填 | 约束 / 枚举 / 典型长度 | 站点渲染规则与说明 |
|---|---|---|---|---|
| `title` | `string` | 是 | 14—38 字符（上限 200） | 主标题；空则整篇丢弃 |
| `section` | `string` | 是 | 固定 **`"特别报道 · 网站先发"`** | `aiwSp` 渲染时硬编码覆盖为此值 |
| `column` | `string` | 是 | 枚举：**`"特别报道"`**（20/21）\| **`"科技前沿"`**（1/21） | 上限 30 字符，空则回退 `"特别报道"` |
| `issueLabel` | `string` | 是 | 11—45 字符（上限 60） | 发布状态标签，如 `"网站先发"`、`"网站先发 · 已编入第 03 期深度"`、`"网站先发 · 已更新至 12 月 10 日"` |
| `day` | `string` | 是 | `^\d{4}-\d{2}-\d{2}$` | 发布/更新日期 |
| `asOf` | `string` | 是 | `YYYY年M月D日`（10—11 字符，上限 20） | 站点列表页按此字段中的年月日倒序排列！**务必严格使用 `YYYY年M月D日` 格式** |
| `updatedAt` | `string` | 是 | ISO-8601 时间戳（`+08:00` 或 `Z`） | 元数据 |
| `deck` | `string` | 是 | 90—766 字符（上限 800） | 导语与核心结论，长文可写 2—4 句 |
| `minutes` | `integer` | 是 | 2—38（站点要求 `1..119`） | 预计阅读分钟数（常见 12—32 分钟） |
| `module` | `string` | 是 | 11—49 字符（上限 80） | 对应课程提纲章节，见 [course_outline.md](course_outline.md) |
| `projectDoc` | `string` | 可选 | 21—40 字符（20/21 有） | 原内部文档归档路径（如 `专题/A股波动与中国AI产业-20261104.md`），站点不渲染 |
| `tracker` | `string` | 可选 | `^[a-z0-9-]{3,60}$`（5/21 有） | 关联的 `sitedata` 监测面板文档 ID，现有值：`watch-ai-capex`、`watch-anthropic-ipo`、`watch-bull-case`、`watch-midterms-ai` |
| `art` | `object` | 可选 | `{ url, alt, caption?, credit }` | 可选题图（`aiwImg` 支持，目前 21 篇均未配） |
| `figures` | `array<object>` | 可选 | 最多 12 张（目前 1/21 篇含 3 张） | 同 `issue.md`：`{ url, title, alt, caption, after, kind: "chart"\|"infographic" }` |
| `body` | `array<object>` | 是 | 8—126 块（站点上限 **300** 块） | 正文块数组，见下方差异说明 |
| `sources` | `array<object>` | 是 | 5—120 条（站点上限 **120** 条） | 标准来源对象 `{ label, url, level }` |

### `body[]` 块类型（与 `issue` 的关键差异）
`aiwSp` 先处理 `stats`，其余交给 `aiwBlk`：
- **支持**：`h`、`p`、`list`、`table`、`ask`、`formula`、`steps`（规则完全同 `issue.md` 2.5），**外加 `specials` 独有的 `stats` 块**：
  - `t: "stats"`：`items: array<{ v: string (<=40), l: string (<=300) }>`（2—8 项，站点最多取 **8** 项）。用于文首或章节前的关键数字卡片（`v` 为数值如 `"−49%"`，`l` 为口径与说明）。
- **重要差异（Gotcha）**：`aiwSp` 会将 `t: "note"` 和 `t: "quote"` **降级转换为普通段落 `{ t: "p", text: r.text }`**（`quote.by` 会丢失！）。因此 `specials` 正文中不要依赖 `note` 或 `quote` 块样式，直接用 `p`、`list`、`table`、`stats`、`ask`、`formula`。
- **与 `tracker` 的插入位置**：若文章设置了 `tracker`，站点 `aiwTrkAt` 会在 `body` 前 6 个块中寻找第一个 `t === "stats"` 块（遇 `t === "h"` 即停），把监测面板插在该 `stats` 块正下方；若找不到则插在正文最顶部。

---

## 3. 编辑规范与跨集合关联

- **长文结构**：通常以 1 个 `stats` 关键数字卡 + 1 段数据口径声明 `p` 开头，随后以清晰的 `h` 编号小节展开，穿插对比 `table` 和 `list`，末尾可附 `ask` 思考题与完整 `sources` 列表（长专题通常 20—80 条来源，上限 120 条）。
- **作为站内路由目标**：每篇 `specials` 的文档 ID（文件名去 `.json`）自动注册进站点 `s8` Map，因此 `briefs`、`dcharts`、`issues` 的 `link` / `related` 均可直接以 `view: "<slug>"` 跳转到该特别报道！
- **与 `sitedata/watch-*.json` 双向绑定**：
  - `specials/<slug>.json` 的 `tracker` 字段指向 `watch-<name>`；
  - `sitedata/watch-<name>.json` 的 `special` 字段反向指向 `<slug>`。
