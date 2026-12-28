# AI 数据中心单位经济学测算备忘：《每兆瓦 AI 数据中心的账怎么变了：2024 vs 2026 成本、寿命与融资分层》

> **沉淀日期**：2026-12-25 · **关联选题**：`data/plans/TOPIC_POOL.md` `#27`（`candidate_for_issue_12`）
> **拟定刊期**：第 12 期（2027 年 1 月中旬，衔接 2027-01-15 FERC BAAJA 意见截止日与 1 月下旬四大云厂 Q4 财报前瞻；**明确避开已锁版的第 10 期 2026-12-26 算力基建年终考**）
> **对应研究方法基准**：`scripts/gen/specs/research_topics.json` → `delivery`（区分签约/获电/上架/验收与统一 IT 负载口径）、`chips`（固定配置与利用率对比折旧与功耗）、`credit`（按主体与项目拆分授信、提款、担保与还本付息覆盖）
> **口径与边界声明**：
> 1. 严格区分五级证据：**〔企业披露〕**（SEC 申报/公司官方规格与新闻稿）、**〔第三方可核实〕**（公法/FERC/PUCT 规则/PJM 拍卖报告/FRED 利率指数）、**〔第三方估算〕**（C&W、Wood Mackenzie、CBRE、Grid Strategies、SemiAnalysis 等机构测算）、**〔本刊推算〕**（本备忘 Layer A/B 模型、仓库 `compute-tracker` 指数及单位折算）、**〔媒体转述〕**（二次报道与未逐字核对原件之市场引述）。
> 2. **税前项目现金流边界**：下文 Layer A 与 Layer B 均为**税前项目级现金流（Pre-Tax Project Cash Flow）**，未计入联邦/州企业所得税、MACRS 加速折旧或利息税盾。鉴于盈利能力强的超大云厂商可立即兑现折旧与利息税盾、而亏损期新云（Neocloud）短期无法全额抵扣，**税后口径下 Tier-1 超大云相对 Tier-3 新云的资本成本优势将进一步拉大**。

---

## 一、外部一手基线与仓库 SSOT 台账（全口径核验）

| 维度 | 核验后核心数据与口径边界 | 仓库 SSOT 对齐位置 | 证据等级 | 一手信源 URL |
|---|---|---|---|---|
| **机房建造 CapEx（C&W 2026 指南）** | 美国与加拿大新建绿地**全口径**（含土地、壳体、配电、液冷、软成本与预备费，不含 IT/GPU）均价 **$17.6M/MW**（区间 `$8.9M–$23.3M/MW`）。**口径红线**：C&W 较 2024 年底的**同口径涨幅为 +21%**（隐含 2024 年底全口径基线 `~$14.55M/MW`）；将 2024 年风冷建安口径 `~$10.0M/MW` 对比 2026 年液冷全口径 `$17.6M/MW`（合计 **+76%**），同时打包了**统计口径扩围（加土地/变电/软成本）+ 风冷升级液冷 + +21% 同口径通胀**三项因素，严禁把 +76% 写成 C&W 同口径涨幅 | 新增外部基线 | 第三方估算 | [C&W 2026 Guide](https://www.cushmanwakefield.com/en/united-states/insights/data-center-development-cost-guide) · [C&W IR 2026-09-03](https://ir.cushmanwakefield.com/news/press-release-details/2026/Cushman--Wakefield-Releases-2026-Data-Center-Development-Cost-Guide-Citing-21-Rise-in-Per-MW-Construction-Costs/default.aspx) |
| **硬件 BOM 平减指数** | 以 2024=100.00 计：**2025=107.23 → 2026E=129.02 → 2027E=136.38**（2028E=127.74；权重：加速器 44%、存储 HBM/DDR/SSD 23%、网络/光模块 11%、PCB/载板 7%、机柜/液冷/供电 15%） | `compute-tracker/data/supply_chain_state.json:136-182` & `data/specials/ai-compute-inflection.json` | 本刊推算 | 仓库内置模型（`compute-tracker`） |
| **变电设备交期（WoodMac Q2 2025）** | 电力变压器平均交期 **128 周**、升压变压器（GSU）**143–144 周**、开关柜 **44 周**（注：调研截点为 **2025 年 Q2**，2025 年 8–10 月发布，引用须标明截点） | `compute-tracker/data/supply_chain_state.json:343-347` | 第三方估算 | [WoodMac 2025-10-15](https://www.woodmac.com/news/opinion/mind-the-gap-tackling-supply-chain-challenges-in-the-electric-td-sector/) · [WoodMac 2025-08-13](https://www.woodmac.com/news/opinion/transformer-troubles-manufacturing-and-policy-constraints-hit-us-transformer-supply/) |
| **规划→通电转化率** | **2024A 81.8%**（18/22 GW）→ 2025 73.8%（31/42 GW）→ **2026E 64.9%**（48/74 GW）→ **2027E 60.2%**（71/118 GW），综合 Epoch AI / CBRE / Sightline Climate 口径 | `compute-tracker/outputs/03_power_delivery_funnel_gw.csv` | 本刊推算 | 仓库内置模型（`compute-tracker`） |
| **PJM 容量电价** | **2026/27 交付年全网出清价 `$329.17/MW·日`**（触及 FERC 价格上限），较 2024/25 的 `$28.92` **增至 11.4 倍（精确 11.38 倍，涨幅 1,038%）**；2025/26 为 `$269.92`。**2026 年 12 月最新读数**：随后两轮拍卖继续触顶——**2027/28 `$333.44/MW·日`**（2025-12-17）、**2028/29 `$325.00/MW·日`**（2026-07-14） | `data/dcharts/2026-12-19.json` | 第三方可核实 | [PJM 2024/25](https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2024-2025/2024-2025-base-residual-auction-report.ashx) · [PJM 2026/27](https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2026-2027/2026-2027-bra-report.pdf) · [PJM 2027/28](https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2027-2028/2027-2028-bra-report.pdf) · [PJM 2028/29](https://www.pjm.com/-/media/DotCom/markets-ops/rpm/rpm-auction-info/2028-2029/2028-2029-bra-results-report.pdf) |
| **联邦立法 H.R. 2347（BAAJA）与 FERC** | **公法 P.L. 119-155 已于 2026-12-03 签署生效**；第 2107 条要求 FERC 允许对算力负荷同时计收存量与增量输电费（AND charging），须于 **2027-03-03**（90 天内）发布拟议规则（NOPR）；FERC 优先事项书面意见截止日为 **2027-01-15**。Grid Strategies（2026-11-02）估算得州 ERCOT 以外 **40.3 GW** 新建数据中心 10 年总输电费由 $20B 升至 $55B（**净增 +$35B**，折合 **`+$0.8685M/MW ≈ +$0.87M/MW` 十年累计运营费**，即 `$86,849/MW·年` / `$7.24/kW·月`） | `data/sitedata/watch-midterms-ai.json` | 法律/日程：`第三方可核实`；$35B：`第三方估算`；+$0.87M/MW：`本刊推算` | [GovInfo H.R. 2347](https://www.govinfo.gov/app/details/BILLS-119hr2347enr) · [FERC BAAJA Hub](https://www.ferc.gov/BAAJA) · [Grid Strategies PDF](https://gridstrategiesllc.com/wp-content/uploads/Grid-Funding-from-Data-Centers-in-BAAJA.pdf) · [Reed Smith](https://www.reedsmith.com/articles/what-baaja-s-permitting-overhaul-changes-for-energy-developers/) |
| **得州 PUCT 58000 号规则** | **2026-12-17 全票通过、2027-01-06 生效**（`16 TAC §25.252`）：ERCOT 输电分摊由 4CP 改 **12CP**，要求 ≥75 MW 新大负荷签 ≥20 年并网协议，并承担连续 **15 年（180 个月）按签约峰值 ≥85% 的最低需量电费**（另设 60 个月信用担保；电网送电设施通电即开始计费） | `compute-tracker/data/supply_chain_state.json:536` & `watch-midterms-ai.json` | 第三方可核实 | [PUCT 58000 Docket](https://interchange.puc.texas.gov/Search/Filings?ControlNumber=58000) · [PUCT Adopted Order Item 89](https://interchange.puc.texas.gov/Documents/58000_89_1711276.PDF) |
| **IT 硬件密度与机柜估算** | **H100**：官方 DGX 8 卡节点最大功耗 10.2 kW（`1.275 kW/卡`）〔企业披露〕，叠加 InfiniBand 交换/光模块/存储后全口径约 `1.5625 kW/卡` → **1 MW IT ≈ 640 卡、$28.00M/MW**（`$43.75k/卡`）〔第三方估算/本刊推算〕。<br>**GB200 NVL72**：官方规格 72 卡 + 36 Grace CPU、13.4 TB HBM3e〔企业披露〕；132 kW 标称机柜 → **7.5 柜 / 540 卡**；SemiAnalysis 估算整柜全部署 `~$3.9M/柜` → **$29.25M/MW**。<br>**GB300 NVL72**：官方规格 72 Blackwell Ultra + 20 TB HBM3e、单芯片最高 TDP 1,400W〔企业披露〕；第三方估算区间 `$4.0M–$5.68M+/柜`，模型取中位全部署 **`$5.2M/柜`**（7.5 柜 = **$39.00M/MW**；并在敏感性中测试 `140 kW/柜` 即 `7.14 柜 / 514 卡` 情景）。**口径红线：NVIDIA 从未公开 NVL72 目录价，严禁将机柜价格标为 `企业披露`** | 外部规格与估算 | 规格：`企业披露`；机柜价与每 MW 成本：`第三方估算/本刊推算` | [DGX H100 PDF](https://www.nvidia.com/content/dam/en-zz/Solutions/Data-Center/nvidia-dgx-h100-datasheet.pdf) · [GB200 NVL72](https://www.nvidia.com/en-us/data-center/gb200-nvl72/) · [GB300 NVL72](https://www.nvidia.com/en-us/data-center/gb300-nvl72/) · [Blackwell Ultra Blog](https://developer.nvidia.com/blog/inside-nvidia-blackwell-ultra-the-chip-powering-the-ai-factory-era) · [Epoch AI](https://epoch.ai/data/data-centers-documentation/methodology) · [Data Gravity PO Review](https://www.datagravity.dev/p/how-much-does-an-nvidia-nvl72-cost) · [GPU Smith](https://gpusmith.com/articles/en/gb300-nvl72-cost-per-rack-per-gpu) |
| **托管租金与 BTM 燃气电价** | CBRE 北美主市场批发托管报价 2025 年底达 `$195.94/kW·月`，2026 年跨过 **`$200+/kW·月`**（250–500 kW 区间；大型整租/超大云自建等效更低，取 `$175/kW·月`）；BTM 燃气轮机自备电方案 2026 年底报价区间 `$0.06–$0.11/kWh`，模型取 **`$0.105/kWh`** | 外部基准 | 报价区间：`第三方估算`；情景输入：`本刊推算` | [CBRE Global 2026](https://www.cbre.com/insights/reports/global-data-center-trends-2026) · [CBRE NA H2 2025](https://www.cbre.com/insights/books/north-america-data-center-trends-h2-2025) |
| **三层债务融资定价** | **Tier 1（超大云 AA）**：模型按 4–5 年期资产匹配久期取 **5.3%**（对照：5Y 美债 4.67% + 四大云厂 AA/AAA 均值 OAS 77bp ≈ 5.44%；**FRED ICE BofA 全久期 AA 指数 `BAMLC0A2CAAEY` 2026-12-23 收报 5.74%**，10Y 美债 5.02%）。<br>**Tier 2（投资级合同背书 DDTL）**：CoreWeave `DDTL 4.5`（SEC 8-K 载 **`$43.47 亿`** 延迟提款额度，以借款主体资产担保、以客户合同现金流为偿债基础，**实际提款额未披露**；新闻稿称 `$43 亿`）于 12-11 签约、12-14 完成交割：隐含收益率 **7.4%**（SOFR+300bp 及 OID）、2032-12-11 到期，获惠誉 A- / 穆迪 Baa1 / DBRS A(low)（彭博 11-30 指合同方为 Meta〔媒体转述〕）。<br>**Tier 3（无担保高收益债 ~15.5%）**：**仅指无投资级合同背书的新云母公司压力层**（CoreWeave B 级无担保债 12-14 彭博 OAS 走阔至 **1,070bp**，叠加 5Y–10Y 美债即 `15.4%–15.7%`，Invesco/二级市场读数 `~15%+`），**绝非全美高收益债指数均值**（12-21 全美 HY OAS 仅 357bp） | `compute-tracker/data/supply_chain_state.json:459-493`（`L3_01` / `L3_02`，commit `2e7f911` 口径）& `data/specials/ai-money-markets.json` | FRED：`第三方可核实`；DDTL 4.5：`企业披露`；新云无担保债收益率：`第三方可核实/媒体转述` | [FRED AA](https://fred.stlouisfed.org/series/BAMLC0A2CAAEY) · [FRED AAA](https://fred.stlouisfed.org/series/BAMLC0A1CAAAEY) · [FRED 10Y UST](https://fred.stlouisfed.org/series/DGS10) · [CoreWeave 8-K](https://www.sec.gov/Archives/edgar/data/1769628/000176962826000496/crwv-20261211.htm) · [CoreWeave PR](https://investors.coreweave.com/news/news-details/2026/CoreWeave-Closes-4-3-Billion-Investment-Grade-Financing-Facility-Further-Capitalizing-on-the-Strength-of-its-Contracted-Customer-Demand/default.aspx) · [Invesco 2026-10-20](https://www.invesco.com/hk/en/investment-ideas/gms/are-we-there-yet-bull-market-may-have-more-miles.html) |

---

## 二、Layer A：机房基础设施层（Powered-Shell / Wholesale Colo，15 年运营期，税前无杠杆）

### 2.1 参数口径与公式定义（单位：每 1 MW 关键 IT 负载，$M）

- **年毛租金（`$M/MW·年`）** = `托管单价($/kW·月) × 12 ÷ 1,000`（`$150 → $1.80M/年`；`$200 → $2.40M/年`）。
- **年净营业收入（`NOI`）** = `年毛租金 − 机房运营费用 OpEx`（租户用电按成本直通不计入房东利润；2024 风冷 `OpEx = $0.25M/年`［NOI 率 86.1%］，2026 液冷 `OpEx = $0.30M/年`［NOI 率 87.5%，计入 CDU/冷却液运维增量］）。
- **成本收益率（`YoC`）** = `首年运营 NOI ÷ 初始 CapEx`。
- **期末残值（运营第 15 年末）** = `30% × 机房基准 CapEx`（反映土地、已通电变电站与可复用土建壳体的长期剩余价值）。
- **并网延误持有成本**：主情景 `A3` 计入延误年 `-$0.20M/MW` 闲置持有支出（房产税、安保、保险与最低备用费）；同时提供**零持有成本对照（`A3-alt`）**，并提示在得州 PUCT `58000` 规则下，若电网送电设施先于机房完工通电，85% 最低输电账单将立即起算，实际持有失血将高于 `$0.20M/MW`。
- **BAAJA 输电自付处理（`+$0.87M/MW`）**：由于 Grid Strategies `$0.8685M/MW` 实为 **10 年累计增量输电运营费**（`$86,849/MW·年`），下文同时给出：① **一次性资本化上限口径**（`A4` 零持有 `7.8%` / `A4b` 含 `-$0.20M` 持有 `7.7%`，对应开发商以一次性 CIAC 或前置保证金形式承担的保守下限）；② **10 年 OpEx 现金流口径**（`A4-opex` 含持有 `7.9%` / `A4-opex0` 零持有 `8.0%`）。

### 2.2 Layer A Python 复算结果表（全部 `本刊推算`，与第四节脚本输出 100% 一致）

| 情景 | 初始 CapEx ($M/MW) | 月租金 ($/kW) | 年 NOI ($M) | 并网延误 (`t=1` 现金流) | 第 15 年运营末残值 ($M) | YoC | 税前无杠杆 IRR | 静态回本期 (年) | 口径说明 |
|---|---:|---:|---:|---|---:|---:|---:|---:|---|
| **A1. 2024 风冷基准** | 10.00 | $150 | 1.550 | 0 年 | 3.00 | **15.5%** | **13.9%** (13.89%) | **6.5** (6.45) | 2024 风冷建安基准 |
| *A1-ref. C&W 2024 同口径对照* | *14.55* | *$150* | *1.550* | *0 年* | *4.37* | *10.7%* | *8.1%* (8.09%) | *9.4* (9.39) | *按 C&W +21% 反推 2024 全口径基线* |
| **A2. 2026 液冷基准** | 17.60 | $200 | 2.100 | 0 年 | 5.28 | **11.9%** | **9.7%** (9.67%) | **8.4** (8.38) | C&W 2026 液冷全口径新建 |
| **A3. +1 年并网延误（含持有）** | 17.60 | $200 | 2.100 | 1 年 (`-$0.20M`) | 5.28 | **11.9%** | **8.3%** (8.29%) | **9.5** (9.48) | 含延误年闲置税费/备用费 |
| *A3-alt. +1 年并网延误（零持有）* | *17.60* | *$200* | *2.100* | *1 年 (`$0.00`)* | *5.28* | *11.9%* | *8.4%* (8.43%) | *9.4* (9.38) | *零闲置持有成本对照* |
| **A4. +BAAJA 资本化（零持有）** | 18.47 | $200 | 2.100 | 1 年 (`$0.00`) | 5.28 | **11.4%** | **7.8%** (7.80%) | **9.8** (9.80) | BAAJA +$0.87M 一次性资本化上限 |
| *A4b. +BAAJA 资本化（含持有）* | *18.47* | *$200* | *2.100* | *1 年 (`-$0.20M`)* | *5.28* | *11.4%* | *7.7%* (7.67%) | *9.9* (9.89) | *叠加延误年持有成本下限* |
| *A4-opex. +BAAJA 10 年 OpEx（含持有）* | *17.60* | *$200* | *2.013* (Y1–10) | *1 年 (`-$0.20M`)* | *5.28* | *11.4%* | *7.9%* (7.90%) | *9.8* (9.84) | *按 Grid Strategies 10 年电费分摊* |
| *A4-opex0. +BAAJA 10 年 OpEx（零持有）* | *17.60* | *$200* | *2.013* (Y1–10) | *1 年 (`$0.00`)* | *5.28* | *11.4%* | *8.0%* (8.03%) | *9.7* (9.74) | *10 年 OpEx 且零延误持有成本* |

> **核心结论**：即使批发托管月租从 `$150/kW` 涨至 `$200/kW`（+33.3%），一旦机房开发成本迈入 `$17.6M/MW` 全口径液冷并叠加 1 年并网延误与输电分摊，房东税前无杠杆 IRR 已被压至 **7.7%–8.4%** 区间，难以覆盖高利率无担保债务成本，倒逼开发商依赖投资级租户长约与项目级 ABS/REIT 融资。

---

## 三、Layer B：算力云运营层（租机房 + 自购 GPU，70% 摊还债，税前口径）

### 3.1 参数口径与公式定义（单位：每 1 MW 关键 IT 负载，$M）

- **年可计费 GPU 小时数（百万小时）** = `单 MW 卡数 × 8,760 × 有效利用率 ÷ 10^6`。
  - H100：`640 卡`，硬件全口径 CapEx `$28.00M/MW`；
  - GB200 NVL72：`7.5 柜 × 72 卡 = 540 卡`，CapEx `$29.25M/MW`（`$3.9M/柜`）；
  - GB300 NVL72：`7.5 柜 × 72 卡 = 540 卡`，CapEx `$39.00M/MW`（`$5.2M/柜`；单柜功耗上行至 `140 kW` 时的 `7.14 柜 / 514 卡` 见第五节敏感性矩阵 3）。
- **变动云平台与销售管理费（Variable Cloud / SG&A OpEx）** = **年毛收入的 `10.0%`**（含集群调度、账务、销售佣金与客户支持）。
- **年度固定运营成本（`Fixed OpEx`）** = `机房托管租金 + 电费 + 运维备件保险`：
  - `机房托管租金` = `月租($/kW) × 12 ÷ 1,000`（2024 `$150 → $1.80M`；2026 `$200 → $2.40M`；超大云自建等效 `$175 → $2.10M`，与 `$17.6M/MW` 按 15 年 ~8% 资本成本摊销加 `$0.30M` 运维的 `$2.16M/年` 基本一致）；
  - `电费` = `1.0 MW × PUE × 8,760 × 电价($/kWh) ÷ 1,000`：2024 风冷（PUE `1.35`, `$0.070`）`$0.828M`；2026 H100 风冷（PUE `1.35`, `$0.075`）`$0.887M`；2026 GB200/GB300 液冷电网（PUE `1.20`, `$0.075`）`$0.788M`；2026/27E GB300 BTM 燃气（PUE `1.25`, `$0.105`）`$1.150M`；
  - `运维备件与保险`：H100 `$0.30M/年`，GB200/GB300 电网 `$0.40M/年`，GB300 BTM 燃气现场运维 `$0.45M/年`。
- **年度项目 EBITDA** = `年毛收入 × (1 − 10%) − Fixed OpEx`。
- **期末硬件残值**：5–6 年寿命及老一代 H100（`B1, B2, B3`）取 **`10%`**；4 年当前代际 Blackwell / Blackwell Ultra（`B4, B5, B6`）取 **`15%`**（第五节提供 **0% 残值归零压力测试**）。
- **70% 摊还债务结构**：初始债权 `70% × CapEx`，权益 `30% × CapEx`；在资产经济寿命 `N` 年内按债务利率 `r_d` 等额本息摊还，年还本付息额 `DS = PMT(0.70 × CapEx, r_d, N)`。
- **两个打平价格的精确定义（严禁混淆）**：
  - **`债务打平价（BE_debt）`**：使**无杠杆 IRR 恰好等于债务利率 `r_d`** 的每卡小时租价，即**负杠杆临界点**（租价低于此值时，70% 负债开始侵蚀而非放大权益回报，杠杆 IRR < 无杠杆 IRR）；
  - **`12% 门槛打平价（BE_12%）`**：使**无杠杆 IRR 恰好达到 12.0%** 的每卡小时租价；
  - *（另附 `DSCR = 1.0x` 现金流违约底线 `EBITDA = DS`，因 30% 权益先吸收亏损，该现金流底线低于负杠杆临界点 `BE_debt`。）*

### 3.2 Layer B 六情景 Python 复算结果表（全部 `本刊推算`，与第四节脚本 stdout 100% 精确一致）

| 情景 | 硬件 CapEx ($M) | 卡数 | 寿命 (年) | 残值 | 利用率 | 租价 ($/卡·h) | 债务利率 | 固定 OpEx ($M) | 年 EBITDA ($M) | 年还本付息 DS ($M) | 无杠杆 IRR | 杠杆 IRR (70%债) | 债务打平 (`BE_debt`) | 12% 门槛打平 (`BE_12%`) | `DSCR=1.0x` 底线 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **B1. 2024 H100 批发长约** | 28.00 | 640 | 5 | 10% | 80% | $3.00 | 9.5% | 2.928 | 9.18 | 5.10 | **20.9%** | **42.8%** | **$2.42** | $2.54 | $1.99 |
| **B2. 2026 H100 次新压力** | 28.00 | 640 | 4 | 10% | 65% | $2.60 | 10.0% | 3.587 | 4.94 | 6.18 | **-7.6%** | **-50.7%** | **$3.60** | $3.73 | $2.98 |
| **B3. 2026 GB200 · 6年会计寿命** | 29.25 | 540 | 6 | 10% | 85% | $3.60 | 7.4% | 3.588 | 9.44 | 4.35 | **24.1%** | **55.2%** | **$2.60** | **$2.86** | $2.19 |
| **B4. 2026 GB200 · 4年经济寿命** | 29.25 | 540 | 4 | 15% | 85% | $3.60 | 7.4% | 3.588 | 9.44 | 6.10 | **15.3%** | **30.0%** | **$3.13** | **$3.40** | $2.68 |
| **B5. 2026/27E GB300 + BTM + 高息债** | 39.00 | 540 | 4 | 15% | 75% | $4.20 | 15.5% | 4.000 | 9.41 | 9.66 | **4.2%** | **-18.7%** | **$5.21** | $4.89 | $4.28 |
| **B6. 2026/27E GB300 超大云自建等效** | 39.00 | 540 | 4 | 15% | 85% | $4.20 | 5.3% | 3.288 | 11.91 | 7.75 | **13.0%** | **27.1%** | **$3.60** | $4.12 | $3.05 |

> **核心发现**：
> 1. **会计寿命 vs. 经济寿命（B3 → B4）**：同样是 2026 年 GB200、同样 `$3.60/卡·时` 与 `7.4%` DDTL 融资、同样 85% 利用率，仅将回收期从财报常见的 **6 年会计寿命**压回 **4 年现实经济寿命**，无杠杆 IRR 即从 **24.1% 降至 15.3%**，杠杆 IRR 由 **55.2% 几乎腰斩至 30.0%**，债务打平价由 **$2.60 升至 $3.13**（12% 门槛打平由 **$2.86 升至 $3.40**）。
> 2. **融资分层决定生死（B5 vs. B6）**：同样是 `$39.0M/MW` 的 GB300 NVL72、同样 `$4.20/卡·时` 等效租价，融资成本 **15.5%** 且被迫用 `$0.105/kWh` BTM 燃气发电、利用率 75% 的无担保新云（B5）无杠杆 IRR 仅 **4.2%**、杠杆 IRR 深陷 **-18.7%**（年 EBITDA `$9.41M` 已低于年还本付息 `$9.66M`，债务打平价高达 **$5.21**）；而享受 **5.3%** AA 级融资、电网液冷直供与 85% 内部利用率的超大云自建等效口径（B6）无杠杆 IRR 达 **13.0%**、杠杆 IRR **27.1%**、债务打平价仅 **$3.60**。

---

## 四、可独立复现的 Python 复算脚本（零外部依赖，Python 3 标准库）

> 将以下代码保存或通过 `python3 -c` 直接运行，即可逐项复现本文 Layer A、Layer B 与第五节全部敏感性矩阵及仓库 BOM 平减指数。

```python
import json
from pathlib import Path


def npv(rate: float, cfs: list[float]) -> float:
    return sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(cfs))


def irr(cfs: list[float], lo: float = -0.99, hi: float = 5.0, tol: float = 1e-9):
    f_lo, f_hi = npv(lo, cfs), npv(hi, cfs)
    if f_lo * f_hi > 0:
        return None
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        f_mid = npv(mid, cfs)
        if abs(f_mid) < tol or (hi - lo) < tol:
            return mid
        if f_lo * f_mid <= 0:
            hi, f_hi = mid, f_mid
        else:
            lo, f_lo = mid, f_mid
    return 0.5 * (lo + hi)


def pmt(principal: float, rate: float, n: int) -> float:
    if rate == 0:
        return principal / n
    return principal * rate / (1.0 - (1.0 + rate) ** (-n))


def run_layer_a():
    cases = [
        ("A1. 2024 风冷基准", 10.00, 150, 0.25, 0, 0.00, 0.30, 10.00, 0.0, 0),
        ("A1-ref. C&W 2024 同口径对照", 14.55, 150, 0.25, 0, 0.00, 0.30, 14.55, 0.0, 0),
        ("A2. 2026 液冷基准", 17.60, 200, 0.30, 0, 0.00, 0.30, 17.60, 0.0, 0),
        ("A3. +1年并网延误(含$0.20M持有)", 17.60, 200, 0.30, 1, -0.20, 0.30, 17.60, 0.0, 0),
        ("A3-alt. +1年并网延误(零持有)", 17.60, 200, 0.30, 1, 0.00, 0.30, 17.60, 0.0, 0),
        ("A4. +BAAJA资本化(零持有)", 18.47, 200, 0.30, 1, 0.00, 0.30, 17.60, 0.0, 0),
        ("A4b. +BAAJA资本化(含持有)", 18.47, 200, 0.30, 1, -0.20, 0.30, 17.60, 0.0, 0),
        ("A4-opex. +BAAJA 10年OpEx(含持有)", 17.60, 200, 0.30, 1, -0.20, 0.30, 17.60, 0.08685, 10),
        ("A4-opex0. +BAAJA 10年OpEx(零持有)", 17.60, 200, 0.30, 1, 0.00, 0.30, 17.60, 0.08685, 10),
    ]
    print("=== LAYER A ===")
    for name, capex, rent, opex, delay, delay_cf, res_pct, res_base, baaja_opex, baaja_yrs in cases:
        gross = rent * 12.0 / 1000.0
        noi_base = gross - opex
        cfs = [-capex] + [delay_cf] * delay
        for yr in range(1, 16):
            noi_y = noi_base - (baaja_opex if yr <= baaja_yrs else 0.0)
            if yr == 15:
                noi_y += res_pct * res_base
            cfs.append(noi_y)
        cum = -capex + delay * delay_cf
        pb = delay
        for yr in range(1, 16):
            noi_y = noi_base - (baaja_opex if yr <= baaja_yrs else 0.0)
            if cum + noi_y >= 0:
                pb = delay + (yr - 1) + (-cum) / noi_y
                break
            cum += noi_y
        noi_y1 = noi_base - (baaja_opex if baaja_yrs > 0 else 0.0)
        yoc = noi_y1 / capex
        r = irr(cfs)
        print(f"{name:34s} | YoC={yoc*100:5.1f}% | IRR={r*100:5.1f}% ({r*100:5.2f}%) | PB={pb:4.1f}y ({pb:4.2f}y)")


def solve_layer_b(capex, gpus, life, salv_pct, util, price, r_d, rent_kw_mo, pue, tariff, om, ltv=0.70, var_opex=0.10):
    hrs_m = gpus * 8760.0 * util / 1e6
    fixed = rent_kw_mo * 12.0 / 1000.0 + 1.0 * pue * 8760.0 * tariff / 1000.0 + om
    salv = capex * salv_pct
    ds = pmt(capex * ltv, r_d, life)
    eq = capex * (1.0 - ltv)
    rev = hrs_m * price
    ebitda = rev * (1.0 - var_opex) - fixed
    u_irr = irr([-capex] + [ebitda] * (life - 1) + [ebitda + salv])
    l_irr = irr([-eq] + [ebitda - ds] * (life - 1) + [ebitda - ds + salv])

    def be_unlev(target_r: float) -> float:
        ann = sum((1.0 + target_r) ** (-t) for t in range(1, life + 1))
        req_ebitda = (capex - salv / ((1.0 + target_r) ** life)) / ann
        return (req_ebitda + fixed) / (hrs_m * (1.0 - var_opex))

    return {
        "fixed": fixed,
        "ebitda": ebitda,
        "ds": ds,
        "u_irr": u_irr,
        "l_irr": l_irr,
        "be_debt": be_unlev(r_d),
        "be_12": be_unlev(0.12),
        "be_dscr1": (ds + fixed) / (hrs_m * (1.0 - var_opex)),
    }


def run_layer_b_and_sensitivities():
    cases = [
        ("B1. 2024 H100 批发长约", 28.00, 640, 5, 0.10, 0.80, 3.00, 0.095, 150, 1.35, 0.070, 0.30),
        ("B2. 2026 H100 次新压力", 28.00, 640, 4, 0.10, 0.65, 2.60, 0.100, 200, 1.35, 0.075, 0.30),
        ("B3. 2026 GB200 · 6年会计寿命", 29.25, 540, 6, 0.10, 0.85, 3.60, 0.074, 200, 1.20, 0.075, 0.40),
        ("B4. 2026 GB200 · 4年经济寿命", 29.25, 540, 4, 0.15, 0.85, 3.60, 0.074, 200, 1.20, 0.075, 0.40),
        ("B5. 2026/27E GB300+BTM+HY", 39.00, 540, 4, 0.15, 0.75, 4.20, 0.155, 200, 1.25, 0.105, 0.45),
        ("B6. 2026/27E GB300超大云等效", 39.00, 540, 4, 0.15, 0.85, 4.20, 0.053, 175, 1.20, 0.075, 0.40),
    ]
    print("\n=== LAYER B ===")
    for name, *args in cases:
        r = solve_layer_b(*args)
        l_str = f"{r['l_irr']*100:5.1f}%" if r["l_irr"] is not None else "权益归零"
        print(
            f"{name:28s} | Fix={r['fixed']:.3f} | EBITDA={r['ebitda']:5.2f} | DS={r['ds']:5.2f} "
            f"| U={r['u_irr']*100:5.1f}% | L={l_str} | BE_d=${r['be_debt']:.2f} | BE_12=${r['be_12']:.2f} | DSCR1=${r['be_dscr1']:.2f}"
        )

    print("\n=== SENSITIVITY 1: ZERO SALVAGE (0%) ===")
    for name, capex, gpus, life, _salv, *rest in cases:
        r0 = solve_layer_b(capex, gpus, life, 0.0, *rest)
        l_str = f"{r0['l_irr']*100:5.1f}%" if r0["l_irr"] is not None else "权益归零"
        print(f"{name:28s} | U={r0['u_irr']*100:5.1f}% | L={l_str:6s} | BE_d=${r0['be_debt']:.2f} | BE_12=${r0['be_12']:.2f}")

    print("\n=== SENSITIVITY 2: DEBT RATE x ECONOMIC LIFE ===")
    for rate in (0.053, 0.0574, 0.074, 0.100, 0.155):
        g2_4 = solve_layer_b(29.25, 540, 4, 0.15, 0.85, 3.60, rate, 200, 1.20, 0.075, 0.40)
        g2_6 = solve_layer_b(29.25, 540, 6, 0.10, 0.85, 3.60, rate, 200, 1.20, 0.075, 0.40)
        g3_4 = solve_layer_b(39.00, 540, 4, 0.15, 0.85, 4.20, rate, 175, 1.20, 0.075, 0.40)
        g3_6 = solve_layer_b(39.00, 540, 6, 0.10, 0.85, 4.20, rate, 175, 1.20, 0.075, 0.40)
        print(
            f"r_d={rate*100:5.2f}% | GB200(4y/6y) L={g2_4['l_irr']*100:4.1f}%/{g2_6['l_irr']*100:4.1f}% BE=${g2_4['be_debt']:.2f}/${g2_6['be_debt']:.2f} "
            f"| GB300(4y/6y) L={g3_4['l_irr']*100:4.1f}%/{g3_6['l_irr']*100:4.1f}% BE=${g3_4['be_debt']:.2f}/${g3_6['be_debt']:.2f}"
        )

    print("\n=== SENSITIVITY 3: UTILIZATION x GB300 RACK POWER ===")
    for label, capex, gpus in (
        ("132kW/柜 (7.50柜 / 540卡 / $39.00M)", 39.00, 540.0),
        ("140kW/柜 (7.14柜 / 514卡 / $37.14M)", 39.00 * (1000.0 / 140.0) / 7.5, 72.0 * (1000.0 / 140.0)),
    ):
        print(label)
        for util in (0.65, 0.75, 0.85):
            b5 = solve_layer_b(capex, gpus, 4, 0.15, util, 4.20, 0.155, 200, 1.25, 0.105, 0.45)
            b6 = solve_layer_b(capex, gpus, 4, 0.15, util, 4.20, 0.053, 175, 1.20, 0.075, 0.40)
            print(
                f"  Util={util*100:2.0f}% | B5(15.5%): U={b5['u_irr']*100:5.1f}% L={b5['l_irr']*100:5.1f}% BE=${b5['be_debt']:.2f} "
                f"| B6(5.3%): U={b6['u_irr']*100:5.1f}% L={b6['l_irr']*100:5.1f}% BE=${b6['be_debt']:.2f}"
            )


if __name__ == "__main__":
    run_layer_a()
    run_layer_b_and_sensitivities()
    ssot = Path("compute-tracker/data/supply_chain_state.json")
    if ssot.exists():
        d = json.loads(ssot.read_text("utf-8"))
        w = d["bom_deflator"]["weights"]
        c = d["bom_deflator"]["component_price_index"]
        bom = {y: round(sum(w[k] * c[k][y] for k in w), 2) for y in ("2024", "2025", "2026", "2027", "2028")}
        print("\n=== REPO BOM DEFLATOR SSOT ===")
        print(bom)
```

---

## 五、三大核心敏感性压力矩阵（全部 Python 复算验证）

### 5.1 敏感性矩阵一：期末残值归零压力（`10%/15% → 0%`）

| 情景 | 基准残值 | 基准无杠杆 IRR → 0% 残值 | 基准杠杆 IRR → 0% 残值 | 基准债务打平 → 0% 残值 | 0% 残值下 12% 门槛打平 |
|---|---:|---:|---:|---:|---:|
| **B1. 2024 H100 批发长约** | 10% | 20.9% → **19.1%** | 42.8% → **39.3%** | $2.42 → **$2.53** | $2.65 |
| **B2. 2026 H100 次新压力** | 10% | -7.6% → **-12.6%** | -50.7% → **权益归零** | $3.60 → **$3.79** | $3.90 |
| **B3. 2026 GB200 · 6年会计寿命** | 10% | 24.1% → **22.9%** | 55.2% → **53.6%** | $2.60 → **$2.71** | $2.96 |
| **B4. 2026 GB200 · 4年经济寿命** | 15% | 15.3% → **11.1%**（跌破 12% 门槛） | 30.0% → **19.2%** | $3.13 → **$3.40** | $3.65 |
| **B5. 2026/27E GB300 + BTM + HY** | 15% | 4.2% → **-1.4%** | -18.7% → **权益归零** | $5.21 → **$5.57** | $5.27 |
| **B6. 2026/27E GB300 超大云等效** | 15% | 13.0% → **8.5%** | 27.1% → **15.7%** | $3.60 → **$3.97** | $4.46 |

### 5.2 敏感性矩阵二：债务利率（含 FRED 12-23 全久期 AA `5.74%`）× 经济寿命（4 年 vs. 6 年）

| 债务利率 (`r_d`) | 信用层级锚点 | GB200 4 年杠杆 IRR / 债务打平 | GB200 6 年杠杆 IRR / 债务打平 | GB300 4 年杠杆 IRR / 债务打平 | GB300 6 年杠杆 IRR / 债务打平 |
|---:|---|---:|---:|---:|---:|
| **5.30%** | 超大云 AA（4–5 年匹配久期） | 33.6% / $3.01 | 58.5% / $2.48 | **27.1% / $3.60** | 52.4% / $2.90 |
| **5.74%** | FRED ICE BofA 全久期 AA（12-23） | 32.9% / $3.03 | 57.8% / $2.51 | **26.4% / $3.63** | 51.6% / $2.93 |
| **7.40%** | 投资级合同背书 DDTL（CoreWeave 4.5） | **30.0% / $3.13** | **55.2% / $2.60** | 23.4% / $3.76 | 49.0% / $3.05 |
| **10.00%** | 中等风险设备抵押融资 | 25.3% / $3.28 | 50.8% / $2.74 | 18.7% / $3.96 | 44.6% / $3.24 |
| **15.50%** | 无担保高收益新云母公司债 | 15.0% / $3.61 | 41.1% / $3.07 | 8.2% / $4.40 | 34.7% / $3.67 |

*(注：GB200 组固定 `$29.25M / 85% / $3.60/h / $200 电网托管`，4 年/6 年无杠杆 IRR 恒为 `15.3% / 24.1%`；GB300 组固定 `$39.00M / 85% / $4.20/h / $175 超大云电网托管`，4 年/6 年无杠杆 IRR 恒为 `13.0% / 21.9%`。由 `5.30%` 升至 FRED 全久期 `5.74%` 仅压低 B6 杠杆 IRR 0.7 个百分点，结论稳健。)*

### 5.3 敏感性矩阵三：利用率（`65% / 75% / 85%`）× GB300 机柜功率（`132 kW` vs. `140 kW`）

| GB300 机柜功率与每 MW 密度 | 有效利用率 | B5（BTM 燃气 + 15.5% 债）无杠杆 / 杠杆 IRR / 债务打平 | B6（超大云自建等效 + 5.3% AA 债）无杠杆 / 杠杆 IRR / 债务打平 |
|---|---:|---:|---:|
| **132 kW/柜（7.50 柜 / 540 卡 / $39.00M）** | **65%** | -2.5% / -40.6% / $6.01 | 0.2% / -9.4% / $4.70 |
| **132 kW/柜（7.50 柜 / 540 卡 / $39.00M）** | **75%** | **4.2% / -18.7% / $5.21** | 6.7% / 9.4% / $4.08 |
| **132 kW/柜（7.50 柜 / 540 卡 / $39.00M）** | **85%** | 10.5% / 0.8% / $4.60 | **13.0% / 27.1% / $3.60** |
| **140 kW/柜（7.14 柜 / 514 卡 / $37.14M）** | **65%** | -3.3% / -43.2% / $6.08 | -0.4% / -11.3% / $4.76 |
| **140 kW/柜（7.14 柜 / 514 卡 / $37.14M）** | **75%** | 3.4% / -21.0% / $5.27 | 6.1% / 7.7% / $4.13 |
| **140 kW/柜（7.14 柜 / 514 卡 / $37.14M）** | **85%** | 9.8% / -1.3% / $4.65 | 12.4% / 25.5% / $3.64 |

*(注：若 GB300 实际稳态机柜功耗升至 140 kW，每 MW 可装机柜由 7.50 柜降至 7.14 柜，固定机房租金与电费被更少 GPU 分摊，反而小幅压低单位资本回报：B5 无杠杆 IRR 由 4.2% 降至 3.4%，B6 由 13.0% 降至 12.4%。)*

---

## 六、2027 年 1 月撰稿前可证伪复核清单（第 12 期启动前）

1. **2027-01-06**：核验得州 PUCT `58000` 号规则（`16 TAC §25.252`）按期生效后的首批 ≥75 MW 签署/退单动态，观察是否引发 ERCOT 队列加速出清。
2. **2027-01-15**：核验 FERC `BAAJA@FERC.gov` 第 2107 条优先事项意见提交情况（重点关注 PJM、MISO、超大云行业协会与公用事业机构对“AND charging”存量/增量分摊公式的博弈），并锁定 **2027-03-03** NOPR 节点。
3. **2027 年 1 月下旬（Q4 2026 财报季）**：逐家核对微软、Alphabet、Meta、Amazon 的 **2027 年 CapEx 指引**与**服务器会计折旧年限**（是否维持 5–6 年或出现向 4–5 年回调迹象），复核仓库 `compute-tracker` `L2`/`L3` 读数。
4. **信用市场复核**：核验 FRED `BAMLC0A2CAAEY`（AA 有效收益率，12-23 为 5.74%）、CoreWeave 下一批投资级合同背书 DDTL 定价是否突破 `8.0%` 预警线，以及无担保 B 级新云债 OAS 是否继续停留在 `>1,000 bp` 区间。

## 用电税对项目现金流的敏感性　2026-12-29

美国第119届国会 [S.5962](https://www.govinfo.gov/content/pkg/BILLS-119s5962is/xhtml/BILLS-119s5962is.html) 和 [H.R.11462](https://www.govinfo.gov/content/pkg/BILLS-119hr11462ih/xhtml/BILLS-119hr11462ih.html) 的第2条是同一税种的两院提出稿。按初始税率，假定两处独立设施均符合定义、不获豁免，年用电量相同。以下数额只用于压力测试，原项目模型基准不变。

|总峰值需求|年实际用电|每千瓦时拟议税率|设施年度拟议税额|
|---|---|---|---|
|500 MW|20亿千瓦时|0.10美元|2亿美元|
|501 MW|20亿千瓦时|0.20美元|4亿美元|

先按总峰值需求选档，再用整档税率乘用电量。不能只对多出的1 MW计税。核对关联设施合并、免税资格、税率调整、电力账户、法定纳税人与租约转嫁条件。若约定租户承担80%，两个项目业主在这一假设下分别承担4,000万与8,000万美元，租户承担余款。若项目并未触发规则，基准现金流维持原值。
