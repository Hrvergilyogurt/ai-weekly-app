# AI商业周刊 — 内容生成规范总览

本目录为 GitHub Actions + Gemini API（含 Google Search grounding）内容生成器提供按集合拆分的编辑规范、字段约束与课程提纲索引，配套 JSON Schema 位于 `../schemas/`，校验脚本位于 `../check_schemas.py`。

## 1. 集合清单与更新节奏

| 集合 | 存储路径 | 现有文件数 | 更新节奏与典型生成时间（北京时间 UTC+8） | 详细规范 |
|---|---|---:|---|---|
| `briefs` | `data/briefs/YYYY-MM-DD.json` | 50 | 每日 1 次，07:15—07:25 | [briefs.md](briefs.md) |
| `dcharts` | `data/dcharts/YYYY-MM-DD.json` | 27 | 每日 1 次，08:44—08:55（需渲染 SVG 至 `assets/blob/`） | [dcharts.md](dcharts.md) |
| `sitedata` | `data/sitedata/<id>.json` | 8 | `watch-*` 每交易日 2 次（08:13 / 16:13）；`progress` 周一 07:56；`unicorns` 周四 12:27；`domestic`/`industry` 每周/按事件 | [sitedata.md](sitedata.md) |
| `weekly` | `data/weekly/YYYY-MM-DD.json` | 6 | 每周六 1 次，08:23—08:40 | [weekly.md](weekly.md) |
| `issue` | `data/issues/YYYY-MM-DD.json` + `assets/blob/<md5>.json` | 6 (+6 blobs) | 每周六 1 次，09:50—10:02（含封面 SVG + PDF） | [issue.md](issue.md) |
| `specials` | `data/specials/<slug>.json` | 21 | 事件驱动 / 不定期，网站先发长文 | [specials.md](specials.md) |
| `charts` | `data/charts/<table_id>.json` | 5 | 每周一 1 次，07:55（5 张固定数据表） | [charts.md](charts.md) |
| 课程提纲 | `reference/course_outline/AI赋能产业跃迁-课程提纲-20261224-当前版（第六笔修订）.docx` | 1 | 锚定 `issue` / `specials` 的 `module` 字段 | [course_outline.md](course_outline.md) |

---

## 2. 核心全局枚举

- **证据等级 `level`（5 选 1，站点 `aiwLevel` 强校验）**：
  `企业披露` | `第三方可核实` | `第三方估算` | `本刊推算` | `媒体转述`
- **温度 `temp`（`weekly.overview`、`sitedata/progress.rings`）**：
  `升温` | `降温` | `分化` | `持平`
- **泡沫状态 `bubble.*.status`**：
  `平稳` | `观察` | `警示`
- **监测面板状态 `watch-*.items[].status`（`aiwTrkS`）**：
  `pending`（待发生）| `watching`（跟踪中）| `pro`（偏向正方）| `con`（偏向反方）| `mixed`（各有支撑）
- **正文块类型 `body[].t`**：
  - `issue` 合法 9 种：`h`、`p`、`list`、`table`、`note`、`ask`、`quote`、`formula`、`steps`
  - `specials` 合法 8 种：`stats`（独有）+ `h`、`p`、`list`、`table`、`ask`、`formula`、`steps`（`note`/`quote` 会被降级为 `p`）
- **周刊文章栏目 `articles[].section`（21 种，第 12 期起；第 11 期及以前兼容 20 种）**：
  `每周要闻`、`封面故事`、`社论`、`辩论`、`热点话题`、`深度`、`行业分析`、`资本市场`、`AI算力产业链投资观察`、`国产替代观察`、`公司观察`、`本周独角兽`、`人物`、`AI 进程`、`创业观察`、`企业案例`、`用 AI 的人`、`AI 实操`、`文艺与传媒`、`图表精选`、`本周辟误`
- **`weekly.overview[].seg`（严格 10 段，精确字符串）**：
  `能源与数据中心`、`计算芯片与制造`、`存储与网络`、`云与新云`、`模型与 Token 经济`、`应用、软件与入口`、`中国 AI 产业链`、`资本市场`、`就业与应用`、`宏观与政策`
- **独角兽分层 `layer`（5 选 1）**：`模型` | `基础设施` | `芯片` | `应用` | `具身智能`
- **合法站点 `view`（`an` 数组）**：
  `home`, `live`, `issue01`, `today`, `leaders`, `debate`, `cases`, `users`, `startups`, `unicorns`, `kb`, `topics`, `course`, `practice`, `markets`, `industry`, `data`, `board`, `progress`, `domestic`, `dccredit`, `newjobs`, `watch`, `people`, `companies`, `glossary`, `errata`, `media`, `columns`, `archive`, `about`；另加上所有 `specials` 的 `<slug>` 和公司档案 ID（`w-openai`, `w-coreweave`, `w-hygon`, `w-hynix`, `w-tsmc`）。

---

## 3. 高危 Gotchas（生成器必须避坑）

1. **`briefs` 的 `items[].link` 与 `figure.src` 必须是对象**：既有历史文件里有 9 条 `link` 和 1 条 `figure.src` 误写成了纯字符串，`source/site.html` 的 `aiwBrief` / `aiwSrc` 会**静默丢弃**纯字符串。Schema 为兼容历史文件允许 `["object", "string"]`，但**新生成必须一律输出标准对象**！
2. **`issue.front.figures` 仅渲染前 4 项**：既有文件虽放了 5—6 项，但 `aiwIssue` 硬截断 `.slice(0, 4)`；同理每篇文章 `sources` 硬截断 `.slice(0, 40)`（`specials` 上限 120）。
3. **`specials` 不支持 `note` / `quote` 样式，`issue` 不支持 `stats` 块**：`aiwSp` 会把 `note`/`quote` 降级为普通 `p`（丢失 `quote.by`）；`aiwBlk` 会直接丢弃 `issue` 中的 `stats`。
4. **`watch-*.json` 的两处隐藏限制**：`statusLabel` 被 `aiwTrkDoc` 截断至 **20 字符**；`sources[].url` 仅接受 **`https://`**（不接受 `http://`）。
5. **`sitedata` 集合上限 10 份文档**：站点硬编码 `db.collection("sitedata").limit(10)`，目前已有 8 份，不可随意无限新增 `watch-*` 面板。
6. **`charts` 中的硬编码键名不可改写**：`hyperscalers` 必须保留 `company_cn: "Alphabet"` 和 `"亚马逊"`；`ai_labs` 必须保留 `"Anthropic 三季度收入"`、`"OpenAI 本轮已获承诺"` 等 6 个精确 `item` 名；`indicators` 依赖 `group === "cn_unemp"`；`token_share` 依赖 `provider` 为 `"Anthropic"` / `"OpenAI"`。
7. **行内标记 `==高亮==`**：仅在 `issue` / `specials` 的 `p` 和 `list` 块中被 `al()` 渲染为黄色高亮；`briefs` 不解析 `==`（会原样显示），`dcharts.read` 会直接剥离 `==`。
8. **`specials.asOf` 决定排序**：网站「特别报道」列表页用正则解析 `asOf` 中的 `YYYY年M月D日` 进行倒序排列，格式不对会排到底部。
9. **来源 `label` 格式**：`sY` 组件从 `label` 中抽取机构名作为短链接，务必保持 `机构：标题（YYYY-MM-DD）` 格式。
