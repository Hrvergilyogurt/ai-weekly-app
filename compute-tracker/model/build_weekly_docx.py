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

    total_inds = len(ie["indicators"])
    meta = d.get("metadata", {})
    highlights = meta.get("weekly_highlights") or [
        {"title": c["name"], "text": c["summary"]} for c in (wow.get("changed_indicators") or [])[:5]
    ]
    prev_label = f"{wow['prev_date']} 快照" if wow else "基线快照"

    # ---- Build Markdown ----
    md = [
        f"# AI算力产业链每周投资观察（{as_of}）",
        "",
        f"- **数据截点**：{as_of}（北京时间）｜**对比基线**：{prev_label}",
        f"- **景气象限**：{ie['regime_cn']}",
        f"- **路径强度**：路径 A（物理/电力瓶颈，核心 {ie['path_a_summary']['total']} 项：{ie['path_a_summary']['triggered']} 触发 / {ie['path_a_summary']['warning']} 预警）**{ie['path_a_summary']['intensity_pct']:.1f}%**（Δ {wow['delta_path_a_pp']:+.1f} pp）；路径 B（ROI/信用挤压，核心 {ie['path_b_summary']['total']} 项：{ie['path_b_summary']['triggered']} 触发 / {ie['path_b_summary']['warning']} 预警）**{ie['path_b_summary']['intensity_pct']:.1f}%**（Δ {wow['delta_path_b_pp']:+.1f} pp）",
        f"- **指标分布**：共 {total_inds} 项（含 2 项独立高频确认指标，不稀释 A/B 分母），模型评估：触发 **{ie['counts']['triggered']}** / 预警 **{ie['counts']['warning']}** / 正常 **{ie['counts']['normal']}**",
        f"- **在线交互看板**：https://hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/",
        "",
        f"## 一、核心结论（本周 {len(highlights)} 项实质变化与口径核查）",
        "",
    ]
    for idx, hl in enumerate(highlights, start=1):
        md.append(f"{idx}. **{hl['title']}**：{hl['text']}")

    md += [
        "",
        f"## 二、六维 {total_inds} 项景气验证指标汇总（含独立验证 L4_04 / L4_05）",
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
        "- **证据四级分层**：L1 一手原始披露（SEC 10-Q/10-K/8-K/6-K、DART、PJM、Federal Register、官方新闻室与监管公告）；L2 权威第三方统计（TrendForce、FRED、Dell'Oro、S&P、Silicon Data）；L3 媒体转述或卖方估算；L4 模型自算与情景推演。",
        "- **口径防混**：冻结 2026Q3 五家表外承诺合计 3,199.85B 美元，不与 Oracle FY27 Q2 的 2,630 亿未起租承诺跨期混加；IDC 2026H1 中国加速卡份额（英伟达 34%、五家国产约 47%、余 19% 未拆分）不直接以 66% 认定国产合计占比；未生效法案（如 S.6088 截至 12-27 未见正式签署公告）不提前计入已发生管制；S&P 下调英伟达评级原文与 10-Q 附注 $118B 最大担保敞口分列引述。",
        "- **合规声明**：本报告聚焦产业链基本面、供需瓶颈、信用利差与景气拐点验证，不构成任何具体证券的买卖建议。",
    ]

    md_text = "\n".join(md) + "\n"
    check_banned(md_text)
    md_path = REPORTS_DIR / f"weekly_{ymd}.md"
    md_path.write_text(md_text, "utf-8")

    # ---- Build formatted Word (.docx) ----
    hl_paras = [
        p(r(f"• {hl['title']}：", bold=True) + r(hl["text"]), left_indent=240, space_after=60)
        for hl in highlights
    ]
    body = [
        p(r(f"AI算力产业链每周投资观察（{as_of}）"), style="Title"),
        p(r(f"数据截点：{as_of}（北京时间）｜对比基线：{prev_label}｜在线看板：hrvergilyogurt.github.io/ai-weekly-app/compute-tracker/"), style="Subtitle"),
        p(
            r("本期景气象限：", bold=True, color="1B365D") + r(f"{ie['regime_cn']}。") +
            r(f" 路径A（物理/电力瓶颈，{ie['path_a_summary']['total']}项核心）：{ie['path_a_summary']['intensity_pct']:.1f}%（Δ {wow['delta_path_a_pp']:+.1f} pp）；") +
            r(f"路径B（ROI/信用挤压，{ie['path_b_summary']['total']}项核心）：{ie['path_b_summary']['intensity_pct']:.1f}%（Δ {wow['delta_path_b_pp']:+.1f} pp）；") +
            r(f"全部{total_inds}项指标（含2项高频确认）：模型评估 触发 {ie['counts']['triggered']} / 预警 {ie['counts']['warning']} / 正常 {ie['counts']['normal']}。"),
            shade="F0F4F8", border_left="1B365D", left_indent=120, space_after=120
        ),
        p(r("一、核心结论与本周实质变化"), style="Heading1"),
        *hl_paras,
        p(r(f"二、六维 {total_inds} 项景气验证指标看板"), style="Heading1"),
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
