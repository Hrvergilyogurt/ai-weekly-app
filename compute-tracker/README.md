# AI算力产业链每周投资观察（AI Compute Tracker）

面向《AI商业周刊》固定栏目「AI算力产业链投资观察」与长期研究跟踪的零依赖定量引擎、数据快照库与交互式看板。

- **在线交互看板（GitHub Pages）**：https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/
- **联动站点（《AI商业周刊》）**：https://hrvergilyogurt.github.io/ai-weekly-app/
- **代码与数据目录**：https://github.com/Hrvergilyogurt/ai-weekly-app/tree/main/compute-tracker
- **当前最新快照**：`2026-12-25`（历史基准 `2026-12-11` → `2026-12-25` 双周回补）

## 架构与目录

- `data/snapshots/YYYY-MM-DD.json`：每周不可变全量快照（20 项景气指标、7 大硬件子环节、8 条跨期假设 `H01–H08`、催化日历）
- `data/supply_chain_state.json`：当前最新滚动状态（单一事实源 SSOT）
- `model/ai_compute_model.py`：v2 零依赖 Python 3.12 定量模型（BOM 价量平减、五环节串联木桶、GW 电力交付漏斗、路径 A/B 双路径判定、7 大子环节弹性与情景压力测试）
- `model/ai_compute_model_v1.py`：2026-12-11 原始基准模型（只读归档）
- `model/render_dashboard.py`：生成自包含静态交互看板 `index.html`（含 4 张内联 SVG 图表与筛选检索）
- `model/build_weekly_docx.py`：生成每周 Markdown 与原生 OOXML 格式 `.docx` 观察周报
- `model/test_model.py`：`unittest` 回归与边界测试（8 项核心断言）
- `outputs/`：8 份标准化 CSV 输出 + `model_results.json` + `dashboard_data.json`
- `reports/`：每周 `.md` 与 `.docx` 周报归档

## 核心口径红线

1. **证据分层**：严格区分 `企业披露（L1）`、`第三方可核实（L2）`、`第三方估算（L3）` 与 `媒体转述（L4）`。
2. **五级证据阶梯**：`规划 → 送样认证 → 正式订单 → 实际出货验收 → 收入毛利现金流`，严禁跨阶外推。
3. **口径隔离**：
   - 表外承诺冻结基准（2026Q3 五家 `$3,199.85B`）不与单家最新财季（如 Oracle FY27 Q2 `$263.0B`）混加；
   - IDC 中国 2026H1 份额中英伟达 `34%`、前五国产合计约 `47%`、其余未归属约 `19%`，严禁将 `100% − 34% = 66%` 等同于国产合计；
   - 新增验证指标 `L4_04`（台股四龙头月营收）与 `L4_05`（光互连/800VDC 验证）设为独立 `Validation` 层，不稀释路径 A（5 项核心瓶颈）与路径 B（13 项核心回报/信用）分母。
4. **合规声明**：本项目仅用于基本面、瓶颈、信用利差与可证伪条件跟踪，不提供个股目标价或买卖建议。

## 本地运行与验证

```bash
python3 model/ai_compute_model.py
python3 -m unittest model/test_model.py -v
python3 model/render_dashboard.py
python3 model/build_weekly_docx.py
```

## 周期运行节奏

- **每周日 20:00（UTC+8）**：更新周度快照、重跑模型、刷新 GitHub Pages、同步 Google Sheets 4 张滚动表、归档周报至 Google Drive，并同步更新《AI商业周刊》网站监测面板 `watch-compute-supply.json`。
- **每月 10–12 日窗**：补录台股月营收硬读数（台积电、鸿海、欣兴、台光电）。
