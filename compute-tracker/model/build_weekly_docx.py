#!/usr/bin/env python3
"""
Generate weekly Markdown report and formatted Word (.docx) report from
outputs/dashboard_data.json using pure Python stdlib OOXML, with banned-buzzword
and XML integrity checks.
"""
from __future__ import annotations

import datetime
import json
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DASH_JSON = ROOT / "outputs" / "dashboard_data.json"
REPORTS_DIR = ROOT / "reports"

BANNED_WORDS = ["颠覆", "引爆", "塌陷", "史诗级", "核弹级", "双杀", "赋能", "重塑", "终极", "划时代", "弯道超车", "全面爆发"]

CONTENT_TYPES = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
  <Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>
  <Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>
</Types>'''

ROOT_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>
  <Relationship Id="rId3" Type="http://schemas.openxmlformats.org/package/2006/relationships/extended-properties" Target="docProps/app.xml"/>
</Relationships>'''

DOC_RELS = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>'''

STYLES_XML = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
  <w:docDefaults>
    <w:rPrDefault><w:rPr>
      <w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:eastAsia="Microsoft YaHei" w:cs="Calibri"/>
      <w:sz w:val="19"/><w:szCs w:val="19"/><w:color w:val="222222"/>
    </w:rPr></w:rPrDefault>
    <w:pPrDefault><w:pPr><w:spacing w:after="90" w:line="276" w:lineRule="auto"/></w:pPr></w:pPrDefault>
  </w:docDefaults>
  <w:style w:type="paragraph" w:styleId="Title">
    <w:name w:val="Title"/><w:pPr><w:spacing w:before="0" w:after="60"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="34"/><w:color w:val="1B365D"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Subtitle">
    <w:name w:val="Subtitle"/><w:pPr><w:spacing w:before="0" w:after="160"/></w:pPr>
    <w:rPr><w:sz w:val="18"/><w:color w:val="555555"/></w:rPr>
  </w:style>
  <w:style w:type="paragraph" w:styleId="Heading1">
    <w:name w:val="heading 1"/>
    <w:pPr><w:keepNext/><w:spacing w:before="220" w:after="90"/><w:pBdr><w:bottom w:val="single" w:sz="6" w:space="4" w:color="1B365D"/></w:pBdr></w:pPr>
    <w:rPr><w:b/><w:sz w:val="25"/><w:color w:val="1B365D"/></w:rPr>
  </w:style>
</w:styles>'''


def r(text: str, bold: bool = False, color: str | None = None, size: str | None = None) -> str:
    rpr = []
    if bold: rpr.append("<w:b/>")
    if color: rpr.append(f'<w:color w:val="{color}"/>')
    if size: rpr.append(f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>')
    rpr_s = f"<w:rPr>{''.join(rpr)}</w:rPr>" if rpr else ""
    return f'<w:r>{rpr_s}<w:t xml:space="preserve">{escape(text)}</w:t></w:r>'


def p(runs: str, style: str | None = None, left_indent: int = 0, shade: str | None = None, border_left: str | None = None, space_after: int | None = None) -> str:
    ppr = []
    if style: ppr.append(f'<w:pStyle w:val="{style}"/>')
    if left_indent: ppr.append(f'<w:ind w:left="{left_indent}"/>')
    if shade: ppr.append(f'<w:shd w:val="clear" w:color="auto" w:fill="{shade}"/>')
    if border_left: ppr.append(f'<w:pBdr><w:left w:val="single" w:sz="18" w:space="8" w:color="{border_left}"/></w:pBdr>')
    if space_after is not None: ppr.append(f'<w:spacing w:after="{space_after}" w:line="264" w:lineRule="auto"/>')
    ppr_s = f"<w:pPr>{''.join(ppr)}</w:pPr>" if ppr else ""
    return f"<w:p>{ppr_s}{runs}</w:p>"


def table(headers: list[str], rows: list[list[str]], widths: list[int]) -> str:
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    tbl_pr = '''<w:tblPr>
      <w:tblW w:w="9600" w:type="dxa"/>
      <w:tblBorders>
        <w:top w:val="single" w:sz="6" w:space="0" w:color="CBD5E0"/>
        <w:bottom w:val="single" w:sz="6" w:space="0" w:color="CBD5E0"/>
        <w:left w:val="none"/><w:right w:val="none"/>
        <w:insideH w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>
        <w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>
      </w:tblBorders>
      <w:tblCellMar><w:top w:w="65" w:type="dxa"/><w:bottom w:w="65" w:type="dxa"/><w:left w:w="90" w:type="dxa"/><w:right w:w="90" w:type="dxa"/></w:tblCellMar>
    </w:tblPr>'''
    def make_row(cells, is_h=False, shade="FFFFFF"):
        tr_pr = "<w:trPr><w:tblHeader/><w:cantSplit/></w:trPr>" if is_h else "<w:trPr><w:cantSplit/></w:trPr>"
        tcs = []
        for idx, v in enumerate(cells):
            fill = "1B365D" if is_h else shade
            tc_pr = f'<w:tcPr><w:tcW w:w="{widths[idx]}" w:type="dxa"/><w:shd w:val="clear" w:color="auto" w:fill="{fill}"/></w:tcPr>'
            col = "FFFFFF" if is_h else None
            if not is_h and v in ("触发", "↓ 边际承压", "削弱"): col = "B91C1C"
            elif not is_h and v in ("预警", "修订"): col = "B45309"
            elif not is_h and v in ("正常", "↑ 边际强化", "增强"): col = "166534"
            tcs.append(f"<w:tc>{tc_pr}{p(r(str(v), bold=(is_h or col is not None), color=col, size='16'), space_after=0)}</w:tc>")
        return f"<w:tr>{tr_pr}{''.join(tcs)}</w:tr>"
    trs = [make_row(headers, True)] + [make_row(row, False, "F7FAFC" if i % 2 == 1 else "FFFFFF") for i, row in enumerate(rows)]
    return f"<w:tbl>{tbl_pr}<w:tblGrid>{grid}</w:tblGrid>{''.join(trs)}</w:tbl>"


def check_banned(text: str) -> None:
    hits = [w for w in BANNED_WORDS if w in text]
    if hits:
        raise ValueError(f"Banned buzzwords detected in report: {hits}")
    if "!" in text or "！" in text:
        raise ValueError("Exclamation mark detected in report prose; keep institutional tone.")


def main() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    d = json.loads(DASH_JSON.read_text("utf-8"))
    as_of = d["as_of_date"]
    ymd = as_of.replace("-", "")
    base = d["scenarios"]["base"]
    ie = base["inflection_eval"]
    wow = d["wow"]
    st_cn = {"triggered": "触发", "warning": "预警", "normal": "正常"}
    dir_cn = {"up": "↑ 边际强化", "flat": "→ 维持平稳", "down": "↓ 边际承压"}

    # ---- Build Markdown ----
    md = [
        f"# AI算力产业链每周投资观察（{as_of}）",
        "",
        f"- **数据截点**：{as_of}（北京时间）｜**对比基线**：{wow['prev_date']} 初始静态模型",
        f"- **景气象限**：{ie['regime_cn']}",
        f"- **路径强度**：路径 A（物理/电力瓶颈，核心 5 项）**{ie['path_a_summary']['intensity_pct']:.1f}%**（Δ {wow['delta_path_a_pp']:+.1f} pp）；路径 B（ROI/信用挤压，核心 13 项）**{ie['path_b_summary']['intensity_pct']:.1f}%**（Δ {wow['delta_path_b_pp']:+.1f} pp）",
        f"- **指标分布**：共 20 项（含 2 项独立高频确认指标），触发 **{ie['counts']['triggered']}** / 预警 **{ie['counts']['warning']}** / 正常 **{ie['counts']['normal']}**",
        f"- **在线交互看板**：https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/",
        "",
        "## 一、核心结论（本周 5 项实质变化）",
        "",
        f"1. **信用分层加深并触及龙头**：CoreWeave B 级无担保债 OAS 走阔至 1,070bp（约为四大云厂均值 77bp 的 14 倍），但其以借款主体资产作担保、以客户合同现金流为偿债基础的 DDTL 4.5（8-K 载 43.47 亿美元延迟提款额度，实际提款额未披露；新闻稿称 43 亿美元）仍以 7.4% 隐含收益率获得 A-/Baa1/A(low) 投资级评级并完成协议交割；与此同时，标普 12 月 22 日将英伟达长期信用评级由 AA 下调至 AA-（负面展望），提示治理缺陷与 1,180 亿美元生态担保风险。",
        "2. **云厂现金流缺口与表外隔离**：Oracle FY27 Q2（截至 11 月 30 日）Form 10-Q 确认单季自由现金流为 -244 亿美元（CapEx 308.25 亿 vs OCF 64 亿），账面确认 133 亿美元可退还预付款期末负债及 157 亿美元 5 年期供应商贷款额度（未提款），未起租租赁承诺由 2,880 亿转为 2,630 亿（跨期隔离，不并入 Q3 冻结总表 3.20 万亿美元）。",
        "3. **物理交付与电网定价约束强化**：FERC 12 月 17 日批准 Project Jupiter 燃气管道，但 12 月 18 日实施计划将目标投产日再延至 2027 年 5 月 17 日；Nscale 西弗吉尼亚 Monarch 园区（毛电力逾 8GW）12 月初遭遇强风钢架局部坍塌并于 12 月 9 日因融资停工；得州 PUCT 12 月 17 日通过 58000 号 12CP 与 85% 最低账单新规（2027 年 1 月 6 日生效）。",
        "4. **硬件出货硬数据仍强，但股市定价远期斜率**：美光 FY27 Q1 营收 636.1 亿美元（+366% YoY）、Non-GAAP 毛利率 87%、RPO 1,720 亿美元，Q2 指引 680 亿美元；11 月台股四大核心龙头营收全线高增（台积电 +63.5%、鸿海 +49.3%、欣兴 +71.1%、台光电 +226.1%，简单均值 +102.5%）。光模块侧，中际旭创 9M26 营收 695.47 亿/净利 222.38 亿、新易盛 1.6T 放量、天孚通信 CPO 配套批量交付，但高估值与 2027-2028 扩产折旧令股价与业绩背离。",
        "5. **出口管制收紧与中国算力缺口**：BIS 12 月 18 日新增 47 个实体（22 条/19 个唯一实体加注脚注 4，合格在途过渡期至 2027-01-19）；美国 S.6088 法案于 12 月 20—21 日通过参众两院待总统签署。国内侧，中芯 Q3 利用率 97.3%，券商估算 2026 年 AI 芯片需求超 400 万颗、交付约 300 万颗，近一年 7 家上市国产 GPU 自高点平均回撤超 50%，关注壁仞 2027-01-02 解禁。",
        "",
        "## 二、六维 20 项景气验证指标汇总（含新增 L4_04 / L4_05）",
        "",
        "| ID | 维度 | 指标名称 | 归属 | 证据 | 最新读数与口径 | 状态 |",
        "|---|---|---|---|---|---|---|",
    ]
    for ind in ie["indicators"]:
        md.append(f"| {ind['id']} | {ind['dimension']} | {ind['name']} | {ind['path_mapping']} | {ind.get('evidence_tier','L2')} | {ind['current_reading'].replace('|','/')} | {st_cn[ind['evaluated_status']]} |")

    md += [
        "",
        "## 三、七大硬件子环节边际景气与传导矩阵",
        "",
        "| 子环节 | 本周边际 | 滞后(A/B) | 弹性 | 代表标的 | 本周硬数据摘要 |",
        "|---|---|---|---|---|---|",
    ]
    for s in base["subsector_impact"]:
        md.append(f"| {s['sector']} | {dir_cn[s['weekly_direction']]} | {s['lead_months_path_a']}M/{s['lead_months_path_b']}M | {s['revenue_elasticity_to_capex']}x | {s.get('representatives_extended', s['representatives'])} | {s['weekly_summary'].replace('|','/')} |")

    md += [
        "",
        "## 四、跨期唯一假设 ID 追踪台账（H01–H08，对齐杂志五级证据阶梯）",
        "",
        "| 假设ID | 模块域 | 证据阶梯 | 本期状态 | 最新进展与证伪条件 | 下期验证 |",
        "|---|---|---|---|---|---|",
    ]
    for h in d["hypothesis_ledger"]:
        md.append(f"| {h['id']} | {h['domain']} | {h['evidence_rung']} | {h['status']} | {h['latest_evidence'].replace('|','/')}（反证：{h['counter_evidence']}） | {h['next_check_date']} {h['next_check_event']} |")

    md += [
        "",
        "## 五、未来 2–4 周可证伪催化日历",
        "",
        "| 日期 | 地区 | 关键事件 | 核心检验指标 | 关联假设 |",
        "|---|---|---|---|---|",
    ]
    for c in d["catalyst_calendar"]:
        md.append(f"| {c['date']} | {c['region']} | {c['event']} | {c['check_metric']} | {c['linked_id']} |")

    md += [
        "",
        "## 六、口径隔离与研究边界附注",
        "",
        "- **证据四级分层**：L1 一手原始披露（SEC 10-Q/10-K/8-K/6-K、官方新闻室与监管公告）；L2 权威第三方统计（TrendForce、FRED、Dell'Oro、S&P、Silicon Data）；L3 媒体转述或卖方估算；L4 模型自算与情景推演。",
        "- **口径防混**：冻结 2026Q3 五家表外承诺合计 3,199.85B 美元，不与 Oracle FY27 Q2 的 2,630 亿未起租承诺跨期混加；IDC 2026H1 中国加速卡份额（英伟达 34%、五家国产约 47%、余 19% 未拆分）不直接以 66% 认定国产合计占比。",
        "- **合规声明**：本报告聚焦产业链基本面、供需瓶颈、信用利差与景气拐点验证，不构成任何具体证券的买卖建议。",
    ]

    md_text = "\n".join(md) + "\n"
    check_banned(md_text)
    md_path = REPORTS_DIR / f"weekly_{ymd}.md"
    md_path.write_text(md_text, "utf-8")

    # ---- Build formatted Word (.docx) ----
    body = [
        p(r(f"AI算力产业链每周投资观察（{as_of}）"), style="Title"),
        p(r(f"数据截点：{as_of}（北京时间）｜对比基线：{wow['prev_date']} 初始静态模型｜在线看板：hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/"), style="Subtitle"),
        p(
            r("本期景气象限：", bold=True, color="1B365D") + r(f"{ie['regime_cn']}。") +
            r(f" 路径A（物理/电力瓶颈，5项核心）：{ie['path_a_summary']['intensity_pct']:.1f}%（Δ {wow['delta_path_a_pp']:+.1f} pp）；") +
            r(f"路径B（ROI/信用挤压，13项核心）：{ie['path_b_summary']['intensity_pct']:.1f}%（Δ {wow['delta_path_b_pp']:+.1f} pp）；") +
            r(f"全部20项指标（含2项高频确认）：触发 {ie['counts']['triggered']} / 预警 {ie['counts']['warning']} / 正常 {ie['counts']['normal']}。"),
            shade="F0F4F8", border_left="1B365D", left_indent=120, space_after=120
        ),
        p(r("一、核心结论与本周实质变化"), style="Heading1"),
        p(r("• 信用分层加深并触及龙头：", bold=True) + r("CoreWeave B级无担保债OAS走阔至1,070bp（约为四大云厂均值77bp的14倍），而其以借款主体资产作担保、以客户合同现金流为偿债基础的DDTL 4.5（8-K载43.47亿美元延迟提款额度，实际提款额未披露；新闻稿称43亿美元）仍以7.4%隐含收益率获A-/Baa1/A(low)投资级评级并完成协议交割；标普12月22日将英伟达由AA下调至AA-（负面展望），指出治理缺陷及1,180亿美元生态担保风险。"), left_indent=240, space_after=60),
        p(r("• 云厂现金流缺口与表外隔离：", bold=True) + r("Oracle FY27 Q2 Form 10-Q确认单季FCF为-244亿美元（CapEx 308.25亿 vs OCF 64亿），账面确认133亿美元可退还预付款期末负债及157亿美元5年期供应商贷款额度（未提款），未起租租赁承诺由2,880亿转为2,630亿（跨期隔离，不并入Q3冻结总表3.20万亿）。"), left_indent=240, space_after=60),
        p(r("• 物理交付与电网规则收紧：", bold=True) + r("FERC 12月17日批Project Jupiter燃气管但18日再延目标投产日至2027-05-17；Nscale Monarch园区（毛电力>8GW）12月初强风致钢架局部坍塌并于12-09因融资停工；得州PUCT通过58000号12CP与85%最低需量电费规则（2027-01-06生效）。"), left_indent=240, space_after=60),
        p(r("• 出货硬数据仍强，估值开始定价远期斜率：", bold=True) + r("美光FY27 Q1营收636.1亿美元（+366% YoY）、Non-GAAP毛利率87%、RPO 1,720亿、Q2指引680亿；11月台股四大龙头营收均值同比+102.5%（台积电+63.5%、鸿海+49.3%、欣兴+71.1%、台光电+226.1%）。光模块侧，中际旭创9M26净利222.38亿、新易盛1.6T放量、天孚通信CPO配套批量交付。"), left_indent=240, space_after=60),
        p(r("• 出口管制与中国算力双轨：", bold=True) + r("BIS 12-18新增47实体（22条/19唯一实体加注脚注4，过渡期至2027-01-19）；美国S.6088法案已过参众两院待总统签署。国内中芯Q3利用率97.3%，券商估2026年需求超400万颗/交付约300万颗；近一年7家上市国产GPU平均回撤超50%，壁仞2027-01-02迎33.47%解禁。"), left_indent=240, space_after=90),
        p(r("二、六维 20 项景气验证指标看板"), style="Heading1"),
        table(
            ["ID", "指标", "归属", "证据", "最新读数与口径", "状态"],
            [[i["id"], i["name"], i["path_mapping"], i.get("evidence_tier", "L2"), i["current_reading"], st_cn[i["evaluated_status"]]] for i in ie["indicators"]],
            [680, 1750, 820, 550, 5150, 650],
        ),
        p(r("三、七大硬件子环节边际景气与传导矩阵"), style="Heading1"),
        table(
            ["子环节", "本周边际", "滞后A/B", "弹性", "代表标的", "本周硬数据摘要"],
            [[s["sector"], dir_cn[s["weekly_direction"]], f"{s['lead_months_path_a']}M/{s['lead_months_path_b']}M", f"{s['revenue_elasticity_to_capex']}x", s.get("representatives_extended", s["representatives"]), s["weekly_summary"]] for s in base["subsector_impact"]],
            [1300, 950, 750, 600, 1800, 4200],
        ),
        p(r("四、跨期唯一假设 ID 追踪台账（H01–H08）"), style="Heading1"),
        table(
            ["ID", "模块域", "证据阶梯", "状态", "最新证据与下期验证"],
            [[h["id"], h["domain"], h["evidence_rung"], h["status"], f"{h['latest_evidence']} ｜ 下期（{h['next_check_date']}）：{h['next_check_event']}"] for h in d["hypothesis_ledger"]],
            [520, 1400, 1180, 650, 5850],
        ),
        p(r("五、未来 2–4 周可证伪催化日历"), style="Heading1"),
        table(
            ["日期", "地区", "事件", "核心检验指标", "关联ID"],
            [[c["date"], c["region"], c["event"], c["check_metric"], c["linked_id"]] for c in d["catalyst_calendar"]],
            [1050, 680, 3600, 3550, 720],
        ),
        p(r("六、口径隔离与研究边界附注"), style="Heading1"),
        p(r("1. 证据四级分层：", bold=True) + r("L1 一手原始披露；L2 权威第三方统计；L3 媒体转述或卖方估算；L4 模型自算与情景推演。")),
        p(r("2. 跨期防混原则：", bold=True) + r("2026Q3 五家表外承诺合计 3,199.85B 美元为冻结基线，不与 Oracle FY27 Q2 的 2,630 亿未起租承诺直接相加；IDC 2026H1 中国加速卡份额（英伟达 34%、五家国产约 47%、余 19% 未拆分）不直接以 66% 认定国产合计占比。")),
        p(r("3. 合规声明：", bold=True) + r("本文仅用于产业链基本面、供需瓶颈、信用利差与景气拐点验证，不构成任何具体证券的买卖建议。")),
    ]

    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body>{"".join(body)}'
        '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1000" w:right="1000" w:bottom="1000" w:left="1000" w:header="600" w:footer="600" w:gutter="0"/>'
        '</w:sectPr></w:body></w:document>'
    )
    now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    core_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:dcmitype="http://purl.org/dc/dcmitype/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
        f'<dc:title>AI算力产业链每周投资观察（{as_of}）</dc:title>'
        '<dc:creator>AI算力产业链投资观察工作组</dc:creator>'
        f'<dcterms:created xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:created>'
        f'<dcterms:modified xsi:type="dcterms:W3CDTF">{now_iso}</dcterms:modified>'
        '</cp:coreProperties>'
    )
    app_xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>ai-compute-tracker</Application></Properties>'

    # Validate XML well-formedness
    for content in (CONTENT_TYPES, ROOT_RELS, DOC_RELS, STYLES_XML, doc_xml, core_xml, app_xml):
        ET.fromstring(content.encode("utf-8"))

    docx_path = REPORTS_DIR / f"AI算力产业链投资观察周报-{ymd}.docx"
    with zipfile.ZipFile(docx_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", ROOT_RELS)
        z.writestr("word/_rels/document.xml.rels", DOC_RELS)
        z.writestr("word/styles.xml", STYLES_XML)
        z.writestr("word/document.xml", doc_xml)
        z.writestr("docProps/core.xml", core_xml)
        z.writestr("docProps/app.xml", app_xml)

    with zipfile.ZipFile(docx_path, "r") as z:
        assert z.testzip() is None
    print(f"Generated {md_path} ({md_path.stat().st_size:,} B) and {docx_path} ({docx_path.stat().st_size:,} B) — 0 banned words, XML valid.")


if __name__ == "__main__":
    main()
