#!/usr/bin/env python3
"""
Build the 2026-12-25 weekly state JSON from the 2026-12-11 baseline snapshot,
incorporating all primary-source updates verified through 2026-12-25 (UTC+8).
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SNAP_1211 = ROOT / "data" / "snapshots" / "2026-12-11.json"
STATE_OUT = ROOT / "data" / "supply_chain_state.json"
SNAP_1225 = ROOT / "data" / "snapshots" / "2026-12-25.json"

base = json.loads(SNAP_1211.read_text("utf-8"))
state = copy.deepcopy(base)

# 1. Metadata
state["metadata"]["as_of_date"] = "2026-12-25"
state["metadata"]["version"] = "2.0-weekly"
state["metadata"]["previous_snapshot"] = "2026-12-11"
state["metadata"]["headline"] = "路径A主导强化（交付与监管约束收紧），信用分层由新云向龙头治理风险外溢但未扩散至公开高收益债大盘"
state["metadata"]["primary_sources"] = list(dict.fromkeys(
    state["metadata"].get("primary_sources", []) + [
        "Oracle FY27 Q2 Form 10-Q (SEC 0001193125-26-497485, 2026-12-15)",
        "CoreWeave DDTL 4.5 Closing Release (2026-12-14) & Form 8-K (0001769628-26-000496, 2026-12-11) / Equity Placement Form 8-K (0001769628-26-000490, 2026-12-07)",
        "Micron FY27 Q1 EX-99.1 (SEC 0000723125-26-000042, 2026-12-17)",
        "S&P Global Ratings: NVIDIA lowered to AA- Negative (2026-12-22)",
        "TSMC Nov 2026 Revenue Form 6-K (0001046179-26-000870, 2026-12-10)",
        "Hon Hai / Unimicron / Elite Material Nov 2026 Monthly Revenues (2026-12-05/06/09)",
        "BIS Final Rule FR Public Inspection 2026-26009 (2026-12-18)",
        "Texas PUCT Project No. 58000 Order (2026-12-17, eff. 2027-01-06)",
        "FERC CP26-80-000 (2026-12-17) & Transwestern Dec 18 Delay",
        "U.S. Congress S.6088 (Senate 12-20, House 12-21 331-0)",
        "FOMC Dec 9 SEP / FRED 10Y Treasury & HY OAS (2026-12-21/22)",
        "Silicon Data H100 Rental Index (2026-12-23) & BofA Dec FMS (2026-12-15)",
        "Course Outline 2026-12-24 6th Revision & China AI Chip Deep Research (2026-12-24)",
    ]
))

# Preserve frozen 2026-Q3 off-balance-sheet total ($3,199.85B) for test identity; add cross-period note
obs = state["hyperscaler_capex_usd_bn"]["off_balance_sheet_commitments_2026q3_usd_bn"]
obs["cross_period_note_20261225"] = (
    "冻结基线为 2026-09-30（甲骨文 2026-08-31）合计 $3,199.85B，不跨期混加。"
    "另据 2026-12-15 Oracle FY27 Q2 Form 10-Q（0001193125-26-497485），截至 11-30 其未起租租赁承诺转为约 $263.0B"
    "（较上季 $288.0B 减少 $25.0B，主要反映部分站点起租转入表内；文件未逐笔对账起租/变更/终止构成）；"
    "同份 10-Q 另披露 RPO $638.0B、133 亿美元可退还预付款期末负债及 157 亿美元 5 年期供应商贷款额度（未提款）。"
)

# 2. Update the 18 indicators and add L4_04, L4_05 (total 20 indicators)
ind_updates = {
    "L1_01": {
        "evidence_tier": "L1",
        "current_reading": "Anthropic 2026Q2 2.08 → Q3 1.72（招股书口径，维持预警）；12-18 收盘较发行价涨约73%但盈利效率待Q4首份季报验证",
        "current_value": 1.72,
        "status": "warning",
        "evidence": "Anthropic S-1/A / 424B4 (2026-11-20) & 课程提纲 4.2",
        "source_url": "https://www.sec.gov/edgar/search/",
        "note_20261225": "本周无新财报披露，维持上周读数；待 2027 年 2 月前后首份上市后季报。",
    },
    "L1_02": {
        "evidence_tier": "L2",
        "current_reading": "Ramp 11月确核：全美企业AI付费采用率由56.8%升至57.8%（环比+1.0pp，同比+13.5pp）；前1%企业人均月支出$9,656.30 vs 普通$16.10；四周用量+27.2%、支出+12.0%、单价-11.2%",
        "current_value": 12.0,
        "status": "normal",
        "evidence": "FRED/Ramp 11月确核数据（2026-12-09 入库）",
        "source_url": "https://fred.stlouisfed.org/",
        "note_20261225": "补入 FRED/Ramp 11 月确核渗透率 57.8%（+1.0pp），企业总支出维持正增但内部分化显著（OpenAI 12-15 报告亦显示前沿企业与典型企业人均输出 Token 差 8.1 倍）。",
    },
    "L1_03": {
        "evidence_tier": "L3",
        "current_reading": "2026年化应用收入估算约$276B vs 2028终端回报门槛$1.5-2.0T（覆盖约16%）；Silicon Data H100 12-23现货租价$3.19/GPU·h（近四周+3.6%）",
        "current_value": 0.16,
        "status": "warning",
        "evidence": "阿波罗/高盛口径对照；Silicon Data（2026-12-23）",
        "source_url": "https://www.silicondata.com/",
        "note_20261225": "短期算力现货租价稳居 $3.00 上方（$3.19/h），但长期终端独立付费收入覆盖度仍待 2027H1 检验。",
    },
    "L2_01": {
        "evidence_tier": "L1",
        "current_reading": "五大云厂前三季 CapEx $556.9B 首超 OCF $542.9B（FCF 约 -$14B）；Oracle FY27 Q2（截至11-30）单季 FCF -$24.4B、CapEx $30.825B、OCF $6.4B",
        "current_value": -38.4,
        "status": "warning",
        "evidence": "SEC 10-Q 汇总 & Oracle FY27 Q2 Form 10-Q (0001193125-26-497485)",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1341439/000119312526497485/orcl-20261130.htm",
        "note_20261225": "Oracle FY27 Q2 自由现金流恶化至 -$24.4B（叠加受美国限制规则影响账面确认 $13.3B 可退还预付款期末负债），但按跨期隔离口径仅作边际预警记录，不覆盖 Q3 冻结总表。",
    },
    "L2_02": {
        "evidence_tier": "L1",
        "current_reading": "Q3冻结基线表外承诺 $3.20T（半年+94%）；Oracle Q2 未起租承诺由 $288B 转为 $263B（起租入表为主）；标普 12-22 将英伟达由 AA 下调至 AA-（负面展望，指出 $118B 担保风险）",
        "current_value": 94.0,
        "status": "warning",
        "evidence": "10-Q 独立重建；S&P Global Ratings (2026-12-22)",
        "source_url": "https://www.spglobal.com/ratings/en/regulatory/article/-/view/type/HTML/id/3679945",
        "note_20261225": "关键变化：继 Meta 展望转负后，标普 12-22 将英伟达长期信用评级下调 1 档至 AA-（展望负面），理由含治理/内控缺陷及对生态伙伴的 $118B 担保敞口；穆迪仍维持 Aa1。",
    },
    "L2_03": {
        "evidence_tier": "L3",
        "current_reading": "大厂尚未下调2027正式指引；美银12月FMS（12-15，161位机构/4,640亿美元）仅14%支持企业扩开支（2020-04以来新低），模型基准较卖方一致预期偏离 -17%",
        "current_value": -17.0,
        "status": "warning",
        "evidence": "FactSet 一致预期；BofA Dec FMS (2026-12-15 公布)",
        "source_url": "https://www.bofa.com/",
        "note_20261225": "买方情绪显著转审慎（仅 14% 支持扩开支、43% 要求改善资产负债表），35% 视 AI 泡沫破裂为最大尾部风险；真正检验窗口在 2027 年 1 月下旬 Q4 财报指引。",
    },
    "L3_01": {
        "evidence_tier": "L2",
        "current_reading": "CoreWeave B级无担保债OAS截至12-14走阔至1,070bp（约为四大云厂AA/AAA级均值77bp的14倍，甲骨文BBB均值385bp）；12-09 8-K完成约$30亿股权/权证配售（净募资约$29.6亿，第三方摘）",
        "current_value": 1070.0,
        "status": "triggered",
        "evidence": "招银引彭博 OAS（2026-12-14）；CoreWeave 12-09 8-K (0001769628-26-000490)",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1769628/000176962826000490/crwv-20261207.htm",
        "note_20261225": "口径切换为彭博 OAS 1,070bp（较 12-02 路透统计 3 月走阔 557bp 更直观反映绝对风险溢价；母公司无担保层压力维持红色触发）。",
    },
    "L3_02": {
        "evidence_tier": "L1",
        "current_reading": "CoreWeave DDTL 4.5（8-K载$43.47亿延迟提款额度，以借款主体资产担保、以客户合同现金流为偿债基础，实际提款额未披露；新闻稿称$43亿）于12-11签约、12-14完成协议交割：隐含收益率7.4%（SOFR+300bp及OID）、2032-12-11到期，获惠誉A-/穆迪Baa1/DBRS A(low)",
        "current_value": 7.4,
        "status": "normal",
        "evidence": "CoreWeave 12-11 Form 8-K (0001769628-26-000496) & 12-14 交割公告",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1769628/000176962826000496/crwv-20261211.htm",
        "note_20261225": "与 L3_01 形成鲜明“母公司高收益 vs 项目级投资级”双层分化，优质合同背书资产融资渠道仍畅通（7.4% < 8.0% 预警线）。",
    },
    "L3_03": {
        "evidence_tier": "L2",
        "current_reading": "5年期单A级数据中心ABS利差257bp（较Q1 195bp走阔62bp）；8-10月发行量同比-20.2%（暂无11-12月新官方汇总）",
        "current_value": 257.0,
        "status": "warning",
        "evidence": "CREFC/巴克莱统计（2026-10）；本周无更新",
        "source_url": "https://www.crefc.org/",
        "note_20261225": "维持 10 月基线读数与预警状态，待 Q4 结束后更新发行量。",
    },
    "L3_04": {
        "evidence_tier": "L1",
        "current_reading": "10Y美债12-22终值5.02%（连续两日站上5.0%）；12-09 FOMC SEP 2027年末点阵图中值升至4.6%（8人在4.875%）；美国HY利差12-21收窄至3.57%（未向非AI扩散）",
        "current_value": 5.02,
        "status": "warning",
        "evidence": "FRED (DGS10 / BAMLH0A0HYM2) & 美联储 12-09 SEP 原文",
        "source_url": "https://fred.stlouisfed.org/series/DGS10",
        "note_20261225": "无风险利率稳居 5.0% 上方压制久期估值，但 HY 利差 3.57%（-8bp）说明系统性信用传染尚未发生。",
    },
    "L4_01": {
        "evidence_tier": "L1",
        "current_reading": "FERC 12-17批Project Jupiter燃气管但12-18再延至2027-05-17；Nscale Monarch（毛电力>8GW）12月初强风致钢架局部坍塌并于12-09停工；得州PUCT 12-17通过58000号12CP新规（85%最低账单锁15年，2027-01-06生效）",
        "current_value": 32.0,
        "status": "triggered",
        "evidence": "FERC CP26-80-000 / PUCT Project 58000 / FT & TheEnergyMag",
        "source_url": "https://www.ferc.gov/news-events/news/ferc-approves-pipeline-projects-boost-supply-improve-reliability-and-lower-costs",
        "note_20261225": "物理交付、工程施工与电网并网固定收费三重约束同步加剧，延期与受阻比例读数由 30% 上调至 32%。",
    },
    "L4_02": {
        "evidence_tier": "L2",
        "current_reading": "电力变压器128周、升压变压器144周、开关设备44周；GE Vernova在手订单122GW排至2032年（待2026Q4财报更新）",
        "current_value": 128.0,
        "status": "triggered",
        "evidence": "Wood Mackenzie & 课程提纲/周刊选题库",
        "source_url": "https://www.woodmac.com/",
        "note_20261225": "本周无新交期统计发布，维持 128 周红色触发读数。",
    },
    "L4_03": {
        "evidence_tier": "L2",
        "current_reading": "PCB订单+56.1% vs 出货+13.3%（差值+42.8pp，高层板交期16-20周）；戴尔AI积压1,323亿美元",
        "current_value": 42.8,
        "status": "triggered",
        "evidence": "全球电子协会（11-18）/ 戴尔 FY27 Q3 财报",
        "source_url": "https://www.ipc.org/",
        "note_20261225": "维持上周读数；高频交叉验证见新增 L4_04（台光电 11 月营收同比 +226.1%）。",
    },
    "L5_01": {
        "evidence_tier": "L1",
        "current_reading": "美光 FY27 Q1（截至12-03，12-17 公告）：营收$63.61B（同比+366%）、营业利润$53.2B（83.6%）、Non-GAAP毛利率87%、RPO $172B；Q2营收指引$68B；追加$36B回购",
        "current_value": 55.5,
        "status": "normal",
        "evidence": "Micron FY27 Q1 SEC EX-99.1 (0000723125-26-000042) & Prepared Remarks",
        "source_url": "https://www.sec.gov/Archives/edgar/data/723125/000072312526000042/a2027q1ex991-pressrelease.htm",
        "note_20261225": "基本面极强（DRAM $46.5B，Q2 指引 $68B），但财报后股价回落（高预期兑现与对 2028-2029 利润率持续性的担忧）。TrendForce 2027Q4 看空转跌情景仍需持续盯防。",
    },
    "L5_02": {
        "evidence_tier": "L1",
        "current_reading": "英伟达10月末供应承诺$390B（上季$279B）；标普12-22提示$118B担保与治理内控风险；彭博美东12-17转述拟对海外Vera Rubin 200保留所有权收$5/GPU·h（未签约、英伟达未置评）",
        "current_value": 390.0,
        "status": "warning",
        "evidence": "英伟达 Q3 10-Q / CFO 评述 & S&P 12-22",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm",
        "note_20261225": "上游采购承诺余额维持高位，需叠加 2027 年云厂真实交付节奏观察是否转为库存消化压力。",
    },
    "L5_03": {
        "evidence_tier": "L2",
        "current_reading": "台积电10月称后段略紧（缓解）；欣兴预警2027关键载板材料缺口20%；11月欣兴营收NT$19.751B（同比+71.14%，连9月新高）侧面印证高景气",
        "current_value": 20.0,
        "status": "triggered",
        "evidence": "台积电法说会 / 欣兴月营收（12-09）",
        "source_url": "https://www.taiwannews.com.tw/news/6474270",
        "note_20261225": "维持红色触发状态，载板与高端材料（T-glass/M9-M10 CCL）仍为 2027-2028 核心瓶颈。",
    },
    "L6_01": {
        "evidence_tier": "L3",
        "current_reading": "新增智算融资租赁渗透率54.3%，全国智能算力实际利用率约36.8%（媒体综合）；本周无新增官方统计口径",
        "current_value": 36.8,
        "status": "triggered",
        "evidence": "信通院转述/媒体综合（维持 2026-12-11 基线）",
        "source_url": "https://hrvergilyogurt.github.io/ai-weekly-app/",
        "note_20261225": "维持红色触发状态，提示国内重资产算力租赁回报率偏弱。",
    },
    "L6_02": {
        "evidence_tier": "L1",
        "current_reading": "中芯Q3利用率97.3%；BIS 12-18新增47实体（22条/19唯一实体加注脚注4，过渡期至2027-01-19）；美S.6088法案12-20参院、12-21众院331-0通过待总统签署；2026国产AI芯片需求400万/交付300万颗（券商估算，缺口约百万颗）",
        "current_value": 97.3,
        "status": "triggered",
        "evidence": "BIS 2026-26009 / U.S. Congress S.6088 / 课程提纲 2.3 & 2.11",
        "source_url": "https://public-inspection.federalregister.gov/2026-26009.pdf",
        "note_20261225": "出口管制法案与实体清单双收紧，2026H1 IDC 口径英伟达占 34%（67.8万颗）、五家国产厂商合计约 47%（余 19% 未拆分），长鑫 HBM3E 仍处于良率爬坡关键期。",
    },
}

for ind in state["inflection_indicators"]:
    upd = ind_updates.get(ind["id"], {})
    ind.update(upd)

# Append 2 new high-frequency indicators (L4_04, L4_05) -> total 20 indicators
state["inflection_indicators"].extend([
    {
        "id": "L4_04",
        "dimension": "L4 实物交付与订单动能",
        "name": "台股核心AI硬件龙头月度营收同比（高频出货）",
        "lead_lag": "同步/领先 (0-2M)",
        "path_mapping": "Validation",
        "evidence_tier": "L1",
        "current_reading": "2026年11月：台积电 NT$561.91B（+63.5% YoY，-4.3% MoM）、鸿海 NT$1.26T（+49.3% YoY）、欣兴 NT$19.751B（+71.1% YoY，连9月新高）、台光电 NT$26.512B（+226.1% YoY）；四家简单均值+102.5%",
        "current_value": 102.5,
        "warn_threshold": 25.0,
        "confirm_threshold": 10.0,
        "direction": "lower_is_worse",
        "status": "normal",
        "evidence": "TSMC Form 6-K (0001046179-26-000870) / Hon Hai, Unimicron, EMC 12月公告",
        "source_url": "https://www.sec.gov/Archives/edgar/data/1046179/000104617926000870/tsm-revenue20261210.htm",
        "invalidation_rule": "若连续两个月四家平均同比增速跌破+25%或台积电环比逆季节连续下滑逾8%，则发出物理出货转弱预警",
        "note_20261225": "新增高频确认指标（独立跟踪，不稀释原 5 项路径 A 瓶颈分母；每月 10-12 日专项更新）；11月数据印证晶圆/载板/CCL出货仍极强，下次检视 2027-01-08（台积电12月营收）。",
    },
    {
        "id": "L4_05",
        "dimension": "L4 实物交付与订单动能",
        "name": "800VDC机柜电源与液冷机电订单能见度",
        "lead_lag": "领先 (6-12M)",
        "path_mapping": "Validation",
        "evidence_tier": "L2",
        "current_reading": "OCP 800VDC架构推进（1MW机柜54V需18,500A→800V仅1,250A）；英飞凌AI电源营收FY26 €22亿→FY27指引约€40亿（+82%）；Dell'Oro预计原生800V托盘2028年底起量",
        "current_value": 82.0,
        "warn_threshold": 25.0,
        "confirm_threshold": 0.0,
        "direction": "lower_is_worse",
        "status": "normal",
        "evidence": "课程提纲 2.2（2026-12-24第三笔修订）/ 英飞凌财报 / Dell'Oro",
        "source_url": "https://hrvergilyogurt.github.io/ai-weekly-app/",
        "invalidation_rule": "若电源龙头下调FY27 AI电源增速至<25%或OCP 800VDC认证/样机延期超过2个季度",
        "note_20261225": "新增结构性技术升级确认指标（独立跟踪，不稀释原 5 项路径 A 瓶颈分母），捕捉 1MW 级下一代机柜供电与液冷增量弹性。",
    },
])

# 3. Enrich 7 subsectors with weekly direction, latest hard data, catalysts, invalidation points
sub_updates = {
    "光模块与光互连": {
        "weekly_direction": "flat",
        "weekly_summary": "基本面订单强、二级估值承压分化：中际旭创 9M26 营收 695.47 亿（+178.13%）/归母 222.38 亿（+211.81%），12-24 回应称 2027 年 800G/1.6T 需求显著增长、且至少一家重点客户已明确 2028 需求；新易盛 12-18 称 1.6T 大规模放量；天孚通信 CPO 配套批量交付并完成 1.5 亿回购注销。股价自高点大幅回调反映市场担忧 2027-2028 高毛利与扩产折旧。",
        "evidence_rung": "实际出货验收",
        "invalidation_point": "北美云厂 2027 采购下修或头部光模块厂毛利率连续两季回落超 3pp。",
        "representatives_extended": "中际旭创、新易盛、天孚通信、Lumentum、Coherent、Arista",
    },
    "常规DRAM与HBM存储": {
        "weekly_direction": "up",
        "weekly_summary": "业绩兑现超预期：美光 FY27 Q1 营收 $63.61B（+366% YoY）、Non-GAAP 毛利率 87%、RPO $172B、Q2 指引 $68B 并追加 $36B 回购；但财报后股价波动显示市场已计入极高景气预期，焦点转向 2028-2029 利润率回归斜率。",
        "evidence_rung": "收入毛利现金流",
        "invalidation_point": "常规 DRAM 合约价早于 2027H2 转跌，或长约预付押金比例下调。",
        "representatives_extended": "美光(MU)、SK海力士、三星电子、长鑫科技",
    },
    "AI服务器整机与ODM": {
        "weekly_direction": "flat",
        "weekly_summary": "出货维持高位但季节性微调：鸿海（2317.TW）11 月营收 NT$1.26T（+49.33% YoY，-3.41% MoM），受 AI 服务器放量对冲消费电子季节性回落；低毛利结构下持续跟踪上游存储与元器件涨价传导。",
        "evidence_rung": "收入毛利现金流",
        "invalidation_point": "AI 服务器积压订单增速骤降或单季存货周转天数拉长超 15 天。",
        "representatives_extended": "戴尔(DELL)、超微(SMCI)、鸿海(2317.TW)、工业富联(601138.SH)、纬颖(6669.TW)",
    },
    "AI加速芯片 (GPU/ASIC)": {
        "weekly_direction": "down",
        "weekly_summary": "治理/监管风险压制估值：标普 12-22 将英伟达由 AA 下调至 AA-（负面展望，指向治理缺陷及 $118B 生态担保）；BIS 12-18 新增 47 实体、S.6088 法案 12-21 众院 331-0 通过待总统签字；国内五家国产 GPU 虽高增但近一年上市后自高点平均回撤超 50%，壁仞（2027-01-02）等将迎解禁。",
        "evidence_rung": "收入毛利现金流",
        "invalidation_point": "标普进一步下调英伟达评级、S.6088 正式签署触发盟友设备限制或 Q4 云厂缩减加速卡采购。",
        "representatives_extended": "英伟达(NVDA)、博通(AVGO)、AMD、Marvell(MRVL)、华为昇腾、寒武纪、海光信息",
    },
    "IC载板与上游核心材料": {
        "weekly_direction": "up",
        "weekly_summary": "高频月营收最强环节：欣兴（3037.TW）11 月营收 NT$19.751B（+71.14% YoY，连 9 月新高），台光电（2383.TW）11 月营收 NT$26.512B（+226.1% YoY，创历史新高），印证高层板与高端 M9/M10 CCL 供需高度偏紧。",
        "evidence_rung": "收入毛利现金流",
        "invalidation_point": "月营收连续两月同比增速回落或 ABF/T-glass 合约价松动。",
        "representatives_extended": "揖斐电、欣兴(3037.TW)、台光电(2383.TW)、日东纺、味之素",
    },
    "晶圆代工与先进封装": {
        "weekly_direction": "up",
        "weekly_summary": "量能高位稳固：台积电 11 月营收 NT$561.91B（+63.5% YoY，-4.3% MoM），前 11 月累计 NT$5.05T（+45.3% YoY）；中芯国际 Q3 利用率 97.3% 但受无 EUV 工艺限制，国内先进节点产能仍卡在制造端。",
        "evidence_rung": "收入毛利现金流",
        "invalidation_point": "台积电 2027-01-14 法说会下调全年 CapEx 或 CoWoS 产能利用率回落。",
        "representatives_extended": "台积电(TSM)、日月光、安靠、中芯国际",
    },
    "电力设备与液冷机电": {
        "weekly_direction": "up",
        "weekly_summary": "长期确定性与技术升级双支撑：得州 PUCT 12-17 通过 58000 号 12CP/85% 最低账单新规倒逼自建电源（LCOE 与现场供能权重上升）；FERC 批 Project Jupiter 管道但工期延至 2027-05-17；OCP 800VDC 加速推进，英飞凌 AI 电源指引由 FY26 €22 亿跃升至 FY27 约 €40 亿。",
        "evidence_rung": "正式订单",
        "invalidation_point": "变压器交期跌破 90 周、燃气轮机在手订单增速放缓或 800VDC 样机延期。",
        "representatives_extended": "GE Vernova(GEV)、Vertiv(VRT)、英飞凌(IFX)、中国西电、英维克",
    },
}

for sub in state["subsector_transmission"]:
    sub.update(sub_updates[sub["sector"]])

# 4. Update China supply chain block with 2026-12-24 verified research figures (strictly noting IDC remainder!)
state["china_supply_chain"]["as_of"] = "2026-12-25"
state["china_supply_chain"]["accelerator_market"]["2026h1_top5_domestic_share_pct"] = 47.0
state["china_supply_chain"]["accelerator_market"]["2026h1_unattributed_other_share_pct"] = 19.0
state["china_supply_chain"]["accelerator_market"]["2026_demand_m_est"] = 4.0
state["china_supply_chain"]["accelerator_market"]["2026_delivered_m_est"] = 3.0
state["china_supply_chain"]["accelerator_market"]["scope_note"] = (
    "IDC 经路透转述：2026H1 英伟达占 34%（67.8 万颗），华为/平头哥/寒武纪/昆仑芯/海光五家合计约 47%，余约 19% 未拆分；"
    "仅凭该数不可直接以 100%-34%=66% 认定为国产厂商合计占比。源达信息证券估算 2026 需求超 400 万颗、交付约 300 万颗。"
)
state["china_supply_chain"]["export_control_202612"] = {
    "bis_rule_2026_26009": "2026-12-18 生效（12-22 待刊正式卷页），12 地新增 47 个唯一实体（22 条/19 实体加注脚注 4），合格在途过渡期至 2027-01-19",
    "s6088_bill": "2026-12-20 参议院一致通过，12-21 众议院 331-0 通过，待总统签署（含成法后 150 天盟国设备协调窗口）",
}
state["china_supply_chain"]["domestic_gpu_equity_note"] = (
    "近一年 7 家国产 GPU 密集上市后自高点平均回撤超 50%；壁仞科技 2027-01-02 将迎 33.47% 解禁，燧原科技 2027-09-13 迎 43.43% 解禁。"
)

# 5. Cross-period unique Hypothesis ID ledger (H01-H08) aligned with magazine column's 5-rung evidence ladder
state["hypothesis_ledger"] = [
    {
        "id": "H01",
        "domain": "CapEx执行与融资防重",
        "hypothesis": "北美 AI 基建名义高增但已转向外源融资与表外承诺驱动；Oracle 等高杠杆节点出现自由现金流缺口与预付款退款风险，但四大云厂核心合同储备尚未缩水。",
        "evidence_rung": "收入毛利现金流",
        "status": "增强",
        "as_of": "2026-12-25",
        "latest_evidence": "Oracle FY27 Q2 10-Q 确认单季 CapEx $30.825B、FCF -$24.4B、RPO $638B（较 Q1 净减 $26B）、$13.3B 可退还预付款期末负债及 $15.7B 供应商贷款（5 年期/20 季还本，未提款）；客户预付/自备硬件/卖方融资须严格防重算。",
        "counter_evidence": "美银 12 月 FMS 仅 14% 机构支持扩开支；若 2027-01 下旬大厂 2027 正式指引增速超 +45% 且不依赖大幅举债，则削弱压力判断。",
        "next_check_date": "2027-01-28",
        "next_check_event": "微软/Alphabet/Meta/亚马逊 2026Q4 财报及 2027 年正式 CapEx 指引",
        "sources": [{"label": "Oracle FY27 Q2 Form 10-Q", "url": "https://www.sec.gov/Archives/edgar/data/1341439/000119312526497485/orcl-20261130.htm", "level": "企业披露"}],
    },
    {
        "id": "H02",
        "domain": "新云与龙头信用分层",
        "hypothesis": "算力链信用定价呈“项目级投资级 vs 母公司高收益”双层分化，且治理与担保风险正首次触及上游核心芯片商，但暂未扩散至美国公开高收益债整体。",
        "evidence_rung": "收入毛利现金流",
        "status": "增强",
        "as_of": "2026-12-25",
        "latest_evidence": "CoreWeave DDTL 4.5（8-K 载 $43.47 亿延迟提款额度，以借款主体资产担保、以客户合同现金流为偿债基础，实际提款额未披露；新闻稿称 $43 亿）获 A-/Baa1/A(low) 于 7.4% 完成协议交割，而其 B 级无担保债 OAS 达 1,070bp（四大云厂 77bp 的 14 倍）；标普 12-22 将英伟达下调至 AA-（负面展望，指 $118B 担保风险）；美国整体 HY 利差 3.57%（12-21）。",
        "counter_evidence": "若 CoreWeave 无担保债 OAS 回落至 <400bp 且穆迪维持英伟达 Aa1，或相反 HY 整体利差突破 4.5% 触发全面信用收缩。",
        "next_check_date": "2027-01-31",
        "next_check_event": "CoreWeave 下一批 DDTL 定价与标普对英伟达负面展望跟踪",
        "sources": [
            {"label": "S&P Global Ratings：Nvidia 下调至 AA-", "url": "https://www.spglobal.com/ratings/en/regulatory/article/-/view/type/HTML/id/3679945", "level": "第三方可核实"},
            {"label": "CoreWeave DDTL 4.5 交割公告", "url": "https://investors.coreweave.com/news/news-details/2026/CoreWeave-Closes-4-3-Billion-Investment-Grade-Financing-Facility-Further-Capitalizing-on-the-Strength-of-its-Contracted-Customer-Demand/default.aspx", "level": "企业披露"},
            {"label": "CoreWeave（美国证交会 8-K）：DDTL 4.5 延迟提款定期贷款协议（2026-12-11）", "url": "https://www.sec.gov/Archives/edgar/data/1769628/000176962826000496/crwv-20261211.htm", "level": "企业披露"},
        ],
    },
    {
        "id": "H03",
        "domain": "电力/交付卡点与800VDC",
        "hypothesis": "电网审批、施工事故与强制最低电费规则正将规划容量锁在在建阶段（路径 A 主导），并倒逼自备电源与 800VDC 高压机柜供电架构升级。",
        "evidence_rung": "正式订单",
        "status": "增强",
        "as_of": "2026-12-25",
        "latest_evidence": "FERC 12-17 批 Project Jupiter 燃气管但次日再延至 2027-05-17；Nscale Monarch（毛电力>8GW）12 月初钢架坍塌并于 12-09 因融资停工；得州 PUCT 12-17 通过 58000 号 12CP/85% 最低账单新规（2027-01-06 生效）；英飞凌 FY27 AI 电源指引约 €40 亿。",
        "counter_evidence": "若 2027H1 延期园区如期通电且变压器平均交期跌破 90 周，则路径 A 物理瓶颈缓解。",
        "next_check_date": "2027-01-06",
        "next_check_event": "得州 PUCT 58000 号规则生效；2 月观察 Nscale 融资与 Anthropic $45B 合同截止",
        "sources": [{"label": "FERC CP26-80-000 批准公告", "url": "https://www.ferc.gov/news-events/news/ferc-approves-pipeline-projects-boost-supply-improve-reliability-and-lower-costs", "level": "第三方可核实"}],
    },
    {
        "id": "H04",
        "domain": "光互连800G/1.6T/CPO阶梯",
        "hypothesis": "800G/1.6T 可插拔光模块与 CPO 配套已进入批量出货与收入兑现阶段，但需严防将远期 NPO 客户询价或扩产意向跨阶外推为已确认订单与利润。",
        "evidence_rung": "实际出货验收",
        "status": "维持",
        "as_of": "2026-12-25",
        "latest_evidence": "中际旭创 9M26 营收 695.47 亿（+178.13%）/净利 222.38 亿（+211.81%），12-24 称至少一家重点客户已明确 2028 指引、两大客户上调 2027 NPO 需求（规划/询价阶段）；新易盛 12-18 称 1.6T 大规模放量；天孚通信 CPO 配套批量交付（完成 1.5 亿注销）。",
        "counter_evidence": "高毛利率（46%+）若面临大客户压价或 2027-2028 大规模扩产折旧释放导致毛利率连降超 3pp，则削弱盈利韧性。",
        "next_check_date": "2027-01-25",
        "next_check_event": "光模块龙头 2026 年报业绩预告与 2027 扩产 CapEx 计划",
        "sources": [{"label": "证券时报：新易盛/天孚通信动态", "url": "https://www.stcn.com/article/detail/4391820.html", "level": "媒体转述"}],
    },
    {
        "id": "H05",
        "domain": "DRAM/HBM锁量与周期拐点",
        "hypothesis": "存储厂商凭多年期长约与 80%+ 毛利率仍处高景气巅峰，但二级市场已开始提前定价 2028-2029 供给释放后的利润率均值回归风险。",
        "evidence_rung": "收入毛利现金流",
        "status": "修订",
        "as_of": "2026-12-25",
        "latest_evidence": "美光 FY27 Q1 营收 $63.61B、Non-GAAP 毛利率 87%、RPO $172B、Q2 指引 $68B 并增回购 $36B，但财报后股价走弱；由原“单纯景气延续”修订为“基本面巅峰 vs 远期盈利斜率博弈”。",
        "counter_evidence": "若 2027H1 常规 DRAM 合约价出现环比下跌，将直接动摇 HBM 议价筹码。",
        "next_check_date": "2027-01-22",
        "next_check_event": "SK 海力士 2026Q4 财报及 TrendForce Q1 DRAM 合约价跟踪",
        "sources": [{"label": "Micron FY27 Q1 EX-99.1", "url": "https://www.sec.gov/Archives/edgar/data/723125/000072312526000042/a2027q1ex991-pressrelease.htm", "level": "企业披露"}],
    },
    {
        "id": "H06",
        "domain": "IC载板与晶圆代工瓶颈轮动",
        "hypothesis": "随着 CoWoS 紧缺边际缓解，2027-2028 硬件供给核心瓶颈正轮动至高端 ABF 载板与 M9/M10 上游 CCL 材料，台股月营收提供最早硬验证。",
        "evidence_rung": "收入毛利现金流",
        "status": "增强",
        "as_of": "2026-12-25",
        "latest_evidence": "2026 年 11 月台股月营收：台积电 NT$561.91B（+63.5% YoY）、欣兴 NT$19.751B（+71.14% YoY，连 9 月新高）、台光电 NT$26.512B（+226.1% YoY，历史新高）。",
        "counter_evidence": "若 2026 年 12 月及 2027 年 1 月月营收增速显著失速或欣兴稼动率回落，则瓶颈缓解信号显现。",
        "next_check_date": "2027-01-08",
        "next_check_event": "台积电 12 月月营收及 2027-01-14 Q4 法说会 2027 CapEx 指引",
        "sources": [{"label": "TSMC 2026-11 月营收 Form 6-K", "url": "https://www.sec.gov/Archives/edgar/data/1046179/000104617926000870/tsm-revenue20261210.htm", "level": "企业披露"}],
    },
    {
        "id": "H07",
        "domain": "中国国产算力缺口与出口管制",
        "hypothesis": "美国实体清单与立法（S.6088）持续收紧强化国产替代刚需，但国内先进制造与 HBM3E 良率形成百万颗级交付缺口，上市国产 GPU 进入扣非盈利与解禁分化期。",
        "evidence_rung": "实际出货验收",
        "status": "增强",
        "as_of": "2026-12-25",
        "latest_evidence": "BIS 12-18 新增 47 实体（22 条/19 实体加注脚注 4）；S.6088 12-21 众院 331-0 通过待签署；中芯 Q3 利用率 97.3%，国产芯片估算需求 400 万/交付 300 万颗；7 家上市 GPU 平均回撤超 50%，壁仞 2027-01-02 迎 33.47% 解禁。",
        "counter_evidence": "若国产 HBM3E 量产良率突破 50% 或先进节点大幅扩产公告落地，则供给天花板上移。",
        "next_check_date": "2027-01-02",
        "next_check_event": "壁仞科技解禁承接、2027-01-10 中美休战到期及 2027-01-19 BIS 过渡期截止",
        "sources": [{"label": "BIS Final Rule 2026-26009", "url": "https://public-inspection.federalregister.gov/2026-26009.pdf", "level": "第三方可核实"}],
    },
    {
        "id": "H08",
        "domain": "终端付费与回报门槛覆盖",
        "hypothesis": "企业级 AI 采用率与智能体用量稳步上行，但头部企业与典型企业分化扩大，尚不足以单独验证 2028 年 1.5-2.0 万亿美元全链条回报门槛。",
        "evidence_rung": "实际出货验收",
        "status": "维持",
        "as_of": "2026-12-25",
        "latest_evidence": "Ramp/FRED 11 月渗透率升至 57.8%（前 1% 企业人均月支 $9,656 vs 普通 $16.10）；Silicon Data H100 现货租价稳居 $3.19/h；OpenAI 12-15 报告称智能体占输出 Token 76%、前沿差距 8.1 倍（注明算法已修订）。",
        "counter_evidence": "若 2027H1 独立应用付费年化收入突破 $5,000 亿或企业端连续两月出现单价跌且总支出转负。",
        "next_check_date": "2027-01-15",
        "next_check_event": "Ramp 12 月企业 AI 采用率与单位 Token 支出指数",
        "sources": [{"label": "OpenAI Enterprise Signals (2026-12-15)", "url": "https://openai.com/index/enterprise-ai-in-2027/", "level": "企业披露"}],
    },
]

# 6. 2-4 week falsifiable catalyst calendar
state["catalyst_calendar"] = [
    {"date": "2026-12-29", "region": "中国", "event": "商务部/海关总署部分腿式机器人相关物项出口管制实施生效", "check_metric": "执法细则与出口订单影响", "linked_id": "H07"},
    {"date": "2027-01-01", "region": "全球", "event": "Google Gemini 3.8 Flash 限时价（$0.75/$3.75）计划翻倍调价", "check_metric": "官方价目表执行与 API 路由份额变化", "linked_id": "H08"},
    {"date": "2027-01-02", "region": "港股", "event": "壁仞科技（6082.HK）8.675 亿股（33.47%）首发解禁窗口", "check_metric": "解禁后成交承接与国产 GPU 板块估值分化", "linked_id": "H07"},
    {"date": "2027-01-06", "region": "美国", "event": "得州 PUCT 58000 号 12CP 与 85% 最低需量电费规则生效", "check_metric": "德州大负荷园区签约及自备燃机/SOFC 方案加速", "linked_id": "H03"},
    {"date": "2027-01-08", "region": "台股", "event": "台积电 2026 年 12 月月度营收公布（随后鸿海/欣兴/台光电）", "check_metric": "L4_04 四家平均同比是否守住 +25% 警戒线", "linked_id": "H06"},
    {"date": "2027-01-10", "region": "中美", "event": "中美阶段性休战与关联方 50% 规则暂停措施到期窗口", "check_metric": "双方是否展期或恢复关税/矿产管制", "linked_id": "H07"},
    {"date": "2027-01-14", "region": "台股", "event": "台积电 2026Q4 财报及法说会（2027 CapEx 与 CoWoS 扩产）", "check_metric": "2027 CapEx 指引区间与 N2/CoWoS 产能利用率", "linked_id": "H06"},
    {"date": "2027-01-19", "region": "美国", "event": "BIS 11-19 远程访问规则意见期截止 & 12-18 47 实体规则过渡期到期", "check_metric": "正式修订方向与受限实体供应链执法动态", "linked_id": "H07"},
    {"date": "2027-01-28", "region": "美股", "event": "北美四大云厂商 2026Q4 财报季启幕（微软/Alphabet/Meta/亚马逊）", "check_metric": "2027 正式 CapEx 指引同比是否 >+45% 及 FCF 覆盖度", "linked_id": "H01"},
]

STATE_OUT.write_text(json.dumps(state, ensure_ascii=False, indent=2), "utf-8")
SNAP_1225.write_text(json.dumps(state, ensure_ascii=False, indent=2), "utf-8")
print(f"Wrote {STATE_OUT} and {SNAP_1225} ({len(state['inflection_indicators'])} indicators, {len(state['hypothesis_ledger'])} hypotheses, {len(state['catalyst_calendar'])} catalysts)")
