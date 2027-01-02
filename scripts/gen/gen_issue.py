#!/usr/bin/env python3
"""生成每周六完整周刊（28 篇《经济学人》体例 + 16–23 张多类型 SVG 图表 + 双层校对关 + A4 PDF）。

用法：
  python3 -m scripts.gen.gen_issue [--day YYYY-MM-DD] [--force] [--dry-run] [--skip-pdf] [--skip-proofread]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from . import reading_class, precharts_mapping
from .audit_issue import (
    BANNED_HOSTS,
    BARE_HOMEPAGE_HOSTS,
    FT_UUID_RE,
    INTERNAL_SLUG_RE,
    KNOWN_SEC_CIKS,
    NON_PRIMARY_DOMAINS,
    SEC_CIK_RE,
)
from .common import (
    BANNED_BUZZWORDS,
    BLOB_DIR,
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    GENERATOR_BY,
    ROOT,
    find_buzzwords,
    fmt_date_cn,
    format_plan_summary,
    iso_utc,
    latest_issue_meta,
    load_editorial_plan,
    load_spec,
    normalize_url_https,
    parse_day,
    save_json,
    store_blob,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, generate_text, research_with_search
from .render.issue_pdf import render_issue_pdf
from .render.svg_sanitize import sanitize_svg
from .render.svgchart import render as render_svg_chart


# 29 篇标准周刊版式（第 12 期起 21 个固定栏目，含「每周要闻」「AI算力产业链投资观察」与「国产替代观察」：76–96 页、8.5–10.0 万字、18–25 张内嵌 SVG 图表；第 11 期兼容锁定 28 篇）
# 拆分为 18 个高聚焦写作批次，支持 4 线程并发 + 逐批独立联网深搜，避免打包压缩。
ARTICLE_BATCHES: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "每周要闻（1 篇 2400–3400 字，对标《经济学人》This Week，分产品模型/产业动态/资本市场/监管政策 4 板块做 8–12 条全生态速览）",
        [("每周要闻", "每周要闻")],
    ),
    (
        "社论（4 篇短锐评论，每篇 1200–1600 字）",
        [
            ("社论", "社论 · 产业与商业"),
            ("社论", "社论 · 政策与监管"),
            ("社论", "社论 · 资本与算力"),
            ("社论", "社论 · 社会与全球"),
        ],
    ),
    (
        "辩论（1 篇 3500 字正反交锋）",
        [("辩论", "辩论")],
    ),
    (
        "热点话题（2 篇各 3000–4500 字 + 1 张图）",
        [
            ("热点话题", "热点话题 · 监管与地缘"),
            ("热点话题", "热点话题 · 资本与产业"),
        ],
    ),
    (
        "封面故事（1 篇 6500–8000 字 + 3–4 张图）",
        [("封面故事", "封面故事")],
    ),
    (
        "深度一（1 篇 4500–5800 字 + 2 张图）",
        [("深度", "深度 · 产业链与账本")],
    ),
    (
        "深度二（1 篇 4500–5800 字 + 2 张图）",
        [("深度", "深度 · 组织、监管或竞争")],
    ),
    (
        "公司观察一、二（2 篇各 2000–2600 字，各配 1 张图）",
        [
            ("公司观察", "公司观察 · 海外巨头一"),
            ("公司观察", "公司观察 · 海外巨头二"),
        ],
    ),
    (
        "公司观察三 + AI算力产业链投资观察（公司观察 2000–2600 字；投资观察 3000–4000 字六模块）",
        [
            ("公司观察", "公司观察 · 中国 AI 公司"),
            ("AI算力产业链投资观察", "产业与资本 · 投资观察"),
        ],
    ),
    (
        "国产替代观察（1 篇 2800–3800 字 + 2 张图，聚焦中国 AI 芯片/制造/存储/设备/软件生态 13 环节进展、卡点账本与下期验证）",
        [("国产替代观察", "中国 AI · 国产替代观察")],
    ),
    (
        "本周独角兽 + 创业观察（各 2500–3500 字 + 1 张图）",
        [
            ("本周独角兽", "本周独角兽"),
            ("创业观察", "创业观察"),
        ],
    ),
    (
        "人物（1 篇 3800–4800 字特写）",
        [("人物", "本周人物")],
    ),
    (
        "行业分析（1 篇 4500–5500 字 + 2 张图）",
        [("行业分析", "产业链全链体检")],
    ),
    (
        "资本市场（1 篇 3800–4800 字 + 2 张图）",
        [("资本市场", "一周读数")],
    ),
    (
        "图表精选 + AI 进程（汇总本周 4–5 张每日图表 + 1 张五环进程图）",
        [
            ("图表精选", "本周图表"),
            ("AI 进程", "五环读数"),
        ],
    ),
    (
        "企业案例（海外 + 中国，各 2300–3000 字 + 1 张账本图）",
        [
            ("企业案例", "企业案例 · 海外"),
            ("企业案例", "企业案例 · 中国"),
        ],
    ),
    (
        "用 AI 的人 + AI 实操（实操 3500+ 字含 steps/formula/table）",
        [
            ("用 AI 的人", "工作提效"),
            ("AI 实操", "实操方法论"),
        ],
    ),
    (
        "文艺与传媒 + 本周辟误",
        [
            ("文艺与传媒", "文艺与传媒"),
            ("本周辟误", "更正与核对"),
        ],
    ),
]

# 每个栏目的篇幅、块数与配图硬目标（供 Prompt 注入与校对门禁使用）
SECTION_TARGETS: dict[str, dict[str, int]] = {
    "每周要闻": {"min_chars": 2000, "target_chars": 2800, "min_blocks": 14, "max_blocks": 26, "charts": 1, "sources": 10},
    "社论": {"min_chars": 1100, "target_chars": 1400, "min_blocks": 7, "max_blocks": 12, "charts": 1, "sources": 6},
    "辩论": {"min_chars": 2800, "target_chars": 3600, "min_blocks": 16, "max_blocks": 26, "charts": 2, "sources": 10},
    "热点话题": {"min_chars": 2600, "target_chars": 3800, "min_blocks": 15, "max_blocks": 28, "charts": 2, "sources": 12},
    "封面故事": {"min_chars": 5800, "target_chars": 7200, "min_blocks": 30, "max_blocks": 45, "charts": 4, "sources": 22},
    "深度": {"min_chars": 3800, "target_chars": 5000, "min_blocks": 22, "max_blocks": 34, "charts": 3, "sources": 16},
    "公司观察": {"min_chars": 1700, "target_chars": 2300, "min_blocks": 13, "max_blocks": 22, "charts": 1, "sources": 7},
    "AI算力产业链投资观察": {"min_chars": 2800, "target_chars": 3600, "min_blocks": 16, "max_blocks": 26, "charts": 2, "sources": 10},
    "国产替代观察": {"min_chars": 2600, "target_chars": 3400, "min_blocks": 15, "max_blocks": 26, "charts": 2, "sources": 10},
    "本周独角兽": {"min_chars": 2600, "target_chars": 3400, "min_blocks": 18, "max_blocks": 28, "charts": 2, "sources": 6},
    "人物": {"min_chars": 3400, "target_chars": 4400, "min_blocks": 20, "max_blocks": 30, "charts": 2, "sources": 12},
    "行业分析": {"min_chars": 3800, "target_chars": 4800, "min_blocks": 22, "max_blocks": 34, "charts": 3, "sources": 16},
    "资本市场": {"min_chars": 3200, "target_chars": 4200, "min_blocks": 18, "max_blocks": 28, "charts": 3, "sources": 18},
    "图表精选": {"min_chars": 2400, "target_chars": 3200, "min_blocks": 16, "max_blocks": 24, "charts": 5, "sources": 12},
    "AI 进程": {"min_chars": 2000, "target_chars": 2600, "min_blocks": 14, "max_blocks": 22, "charts": 1, "sources": 10},
    "企业案例": {"min_chars": 2000, "target_chars": 2600, "min_blocks": 14, "max_blocks": 22, "charts": 2, "sources": 5},
    "创业观察": {"min_chars": 2000, "target_chars": 2600, "min_blocks": 13, "max_blocks": 20, "charts": 1, "sources": 7},
    "用 AI 的人": {"min_chars": 1700, "target_chars": 2200, "min_blocks": 12, "max_blocks": 18, "charts": 1, "sources": 6},
    "AI 实操": {"min_chars": 3000, "target_chars": 3800, "min_blocks": 16, "max_blocks": 24, "charts": 2, "sources": 6},
    "文艺与传媒": {"min_chars": 2600, "target_chars": 3400, "min_blocks": 16, "max_blocks": 24, "charts": 2, "sources": 8},
    "本周辟误": {"min_chars": 450, "target_chars": 700, "min_blocks": 4, "max_blocks": 7, "charts": 0, "sources": 3},
}

FLAGSHIP_SECTIONS = {"封面故事", "深度", "辩论", "行业分析", "资本市场"}

ALLOWED_BLOCKS = {"h", "p", "list", "table", "note", "ask", "quote", "formula", "steps"}

CHART_SPEC_GUIDE = """【内嵌数据图表与机制信息图 chart_specs 规范（由 svgchart.py 自动渲染为多主题高清 SVG）】
读者首次看到的专业概念，优先用工序图、证据对照或带单位的算例解释。每张图只讲一个关系。图片标题与说明写出结论及适用范围。所有测算在图内标明教学假设或情景估算，预测及指引在横轴标签标出，与已实现数据分开。标签力求简洁，单位、统计期、范围和可核对来源写进图注。缺失用 null，不能填零。
当本篇要求配图时，请在文章对象里返回 `chart_specs` 数组（程序会自动渲染为 SVG 写入 `assets/blob/` 并挂载到 `figures`）：
每项结构：
{
  "title": "10–24字图表标题（言简意赅，带核心数字或结论）",
  "caption": "25–120字图注（说明统计口径、时间点与来源）",
  "after": "正文某个 `h` 小标题文本，图表将插在该节之后",
  "kind": "chart 或 infographic",
  "span": "wide",
  "spec": { ... }
}
【多主题配色（`spec.theme`，请按栏目主动区分视觉风格，不要全刊清一色墨绿）】
- `"ft_warm"`（FT 暖米纸 + 深蓝/赤陶红）：推荐用于 封面成本桥、资本市场、深度金融账本、公司财报
- `"slate_eng"`（冷灰蓝 + 钢青/赤陶红）：推荐用于 工程/硬件、行业分析、AI 实操、人力/产能漏斗
- `"indigo_tech"`（深靛青科技报刊风）：推荐用于 热点话题、出口管制/政策机制、技术原理信息图
- `"house"`（经典刊社灰绿）：推荐用于 社论、企业案例、常规对比

【`spec` 支持 16 种高信息密度图型（含 4 套克制版 Visual Capitalist × FT 风格 Infographic，请积极混排，避免连续多篇重复同一图型）】
1. `waterfall`（瀑布拆解桥，适合成本增量/利润桥/现金流增减）：`{"type":"waterfall","theme":"ft_warm","width":"wide","unit":"百万美元/MW","prefix":"$","suffix":"M","decimals":2,"note":"口径与来源","alt":"图意","steps":[{"label":"风冷基准","value":10.3,"kind":"total"},{"label":"额外工时","value":0.48},{"label":"工资溢价","value":0.78,"highlight":true},{"label":"液冷总计","value":15.0,"kind":"total"}],"group_highlight":{"start_idx":1,"end_idx":2,"label":"人工增量说明"}}`
2. `funnel`（漏斗衰减图，适合供需池/审批转化率/良率筛选）：`{"type":"funnel","theme":"slate_eng","width":"wide","unit":"万人","suffix":" 万","decimals":1,"note":"口径与来源","alt":"图意","stages":[{"label":"全国在岗","value":75.7,"pct":"100%","desc":"口径说明"},{"label":"可部署池","value":23.5,"pct":"31%","desc":"扣除筛查"},{"label":"峰值需求","value":16.0,"pct":"占61%","desc":"局部短缺","compare":true}]}`
3. `scatter`（散点/四象限气泡图，适合估值vs增速、缺口vs溢价）：`{"type":"scatter","theme":"ft_warm","width":"wide","unit":"单位","x_label":"横轴名称","y_label":"纵轴名称","x_ref":50,"y_ref":20,"quadrants":["高增低投","高增高投","低增低投","低增高投"],"note":"口径与来源","alt":"图意","points":[{"label":"公司A","x":65,"y":32,"r":14,"highlight":true}]}`
4. `donut`（环形占比图+右侧明细，适合营收/预算/份额结构）：`{"type":"donut","theme":"slate_eng","width":"wide","unit":"亿美元","suffix":"亿","center_value":"223亿","center_label":"AI半导体","note":"口径与来源","alt":"图意","slices":[{"label":"定制芯片","value":140,"note":"口径备注"},{"label":"AI网络","value":83,"note":"交换机/光互连"}]}`
5. `infographic`（双栏机制流程+方案对比信息图，适合技术原理/SPV交易结构/政策对比）：`{"type":"infographic","theme":"indigo_tech","width":"wide","unit":"机制与对比","left_title":"物理延迟探测流程","left_steps":[{"title":"1. 发起探测","detail":"中央服务器下发挑战信号"},{"title":"2. 光速校验","detail":"1ms内回应则距离≤93英里","highlight":true}],"right_cards":[{"title":"方案一：光速物理验证","bullets":["抗伪造力强","年运维300万-7200万美元"],"footer":"来源：CSET"},{"title":"方案二：软件定位","bullets":["易被伪造数字位置"],"footer":"来源：WSJ"}],"note":"口径与来源","alt":"图意"}`
6. `relay`（产业链卡点接力信息图，默认 `ft_warm`，适合年度盘点/多环节传导）：`{"type":"relay","theme":"ft_warm","title":"标题","subtitle":"副题","left_label":"上游","right_label":"下游","stages":[{"num":"01","name":"存储芯片","tag":"利润率新高","metric":"636.1亿美元","detail":"美光Q1营收，2027 HBM售罄"},{"num":"02","name":"燃机电网","tag":"排至2032","metric":"122 GW","detail":"GE Vernova Q3实绩"}],"callout":"关键读数结论","note":"口径与来源","alt":"图意"}`
7. `prop_blocks`（面积比例块信息图，默认 `ft_warm`，适合资产/承诺/或有担保对比，虚线框 `dashed:true` 显性区分或有负债）：`{"type":"prop_blocks","theme":"ft_warm","title":"标题","subtitle":"副题","primary":{"label":"上游采购承诺","value":"$3,900亿","sub":"较Q2增39.8%","bullets":["多年期HBM采购为主"],"footer":"不可与表内资产直接相加"},"secondary":[{"label":"下游或有担保","value":"$1,180亿","sub":"截至Q3实际赔付$0","dashed":true},{"label":"表内应收账款","value":"$810亿","sub":"DSO 51→64天"},{"label":"现金及证券","value":"$535亿","sub":"Q3 FCF 438亿","outlined":true}],"note":"口径与来源","alt":"图意"}`
8. `split_mirror`（量价镜像对比+底部归因条信息图，默认 `ft_warm`，适合流量份额vs收入份额、降价归因）：`{"type":"split_mirror","theme":"ft_warm","title":"标题","subtitle":"副题","section1_title":"① 流量份额 vs 支出份额","rows":[{"label":"Token流量","left_pct":78,"left_label":"开放权重 78%","right_label":"闭源 22%"},{"label":"平台支出","left_pct":28,"left_label":"开放权重 ~28%","right_label":"闭源 ~72%"}],"attribution":{"title":"② 单价下跌84%归因","period":"2026年1月→11/23","items":[{"label":"提示词缓存33pp","value":33},{"label":"转向开源28pp","value":28},{"label":"标价下调3pp","value":3,"highlight":true}],"callout":"新模型标价下调仅贡献3个百分点"},"note":"口径与来源","alt":"图意"}`
9. `funnel_split`（左总量比例拆解+右三级折损漏斗信息图，默认 `ft_warm`，适合规划→在建→通电转化）：`{"type":"funnel_split","theme":"ft_warm","title":"标题","subtitle":"副题","left_title":"全区34GW结构","left_parts":[{"label":"已交付","value":4,"display":"4 GW","pct":"12%"},{"label":"施工中","value":4,"display":"4 GW","pct":"12%"},{"label":"有排期","value":7,"display":"7 GW","pct":"21%"},{"label":"前期余额","value":19,"display":"19 GW","pct":"56%"}],"right_title":"乌兰察布三级转化","right_stages":[{"label":"地方意向","display":"25.0 GW","pct":"100%","drop_note":"仅8%建成"},{"label":"已建成","display":"2.0 GW","pct":"8.0%","drop_note":"65%有芯片运行"},{"label":"有芯片运行","display":"1.3 GW","pct":"5.2%"}],"note":"口径与来源","alt":"图意"}`
10. `hbar`（横向条形图，适合排名/对比）：`{"type":"hbar","theme":"house","width":"wide","unit":"单位","note":"口径与来源","alt":"图意","decimals":1,"data":[{"label":"项目","value":12.3,"note":"可选备注"}]}`
11. `column`（纵向柱状图，适合季度/年度趋势或分组对比）：`{"type":"column","theme":"ft_warm","width":"wide","unit":"单位","note":"口径与来源","alt":"图意","decimals":1,"x":["2024","2025","2026E"],"series":[{"name":"系列1","values":[10,20,30]}],"highlight":["2026E"]}`
12. `line`（折线图，适合时间序列走势）：`{"type":"line","theme":"slate_eng","width":"wide","unit":"单位","note":"口径与来源","alt":"图意","decimals":1,"x":["Q1","Q2","Q3","Q4"],"ymin":0,"ymax":100,"series":[{"name":"系列1","values":[20,35,50,68]}]}`
13. `dumbbell`（哑铃图，适合前后/预期与实际对比）：`{"type":"dumbbell","theme":"ft_warm","width":"wide","unit":"单位","note":"口径与来源","alt":"图意","decimals":1,"startName":"期初","endName":"期末","data":[{"label":"项目","start":10,"end":25}]}`
14. `stacked_hbar`（堆叠横条图，适合多主体结构占比对比）：`{"type":"stacked_hbar","theme":"slate_eng","width":"wide","unit":"%","note":"口径与来源","alt":"图意","series":[{"name":"部分A"},{"name":"部分B"},{"name":"部分C"}],"data":[{"label":"公司","values":[40,35,25]}]}`
15. `stacked_column`（堆叠柱状图，适合结构随时间演变）：`{"type":"stacked_column","theme":"ft_warm","width":"wide","unit":"亿美元","note":"口径与来源","alt":"图意","x":["2024","2025","2026E"],"series":[{"name":"算力","values":[100,180,260]},{"name":"电力","values":[20,40,70]}]}`
16. `bignum`（大数字指标卡，适合 3–4 组关键读数并列）：`{"type":"bignum","theme":"indigo_tech","width":"wide","unit":"","note":"口径与来源","alt":"图意","items":[{"value":"16万","label":"2028年11月电工峰值需求","sub":"SemiAnalysis估算"}]}`
所有图表的数值必须来自真实检索数据或本周档案，严禁编造数字。"""

FALLBACK_COVER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" width="1200" height="800">
  <defs>
    <pattern id="hatch" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
      <line x1="0" y1="0" x2="0" y2="10" stroke="#121b22" stroke-width="1.2" opacity="0.22"/>
    </pattern>
  </defs>
  <rect width="1200" height="800" fill="#f6f8f6"/>
  <rect x="72" y="72" width="1056" height="656" fill="url(#hatch)" stroke="#121b22" stroke-width="2"/>
  <circle cx="600" cy="400" r="190" fill="#121b22"/>
  <circle cx="600" cy="400" r="110" fill="#f6f8f6"/>
  <rect x="560" y="160" width="80" height="480" fill="#b0381f"/>
  <line x1="180" y1="620" x2="1020" y2="620" stroke="#121b22" stroke-width="3"/>
</svg>"""


def _parse_special_dates(doc: Any) -> list[dt.date]:
    if not isinstance(doc, dict):
        return []
    dates: list[dt.date] = []
    for key in ("day", "date"):
        val = doc.get(key)
        if isinstance(val, str):
            try:
                dates.append(dt.date.fromisoformat(val[:10]))
            except ValueError:
                pass
    as_of = doc.get("asOf")
    if isinstance(as_of, str):
        m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日", as_of)
        if m:
            try:
                dates.append(dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
            except ValueError:
                pass
        else:
            m_iso = re.search(r"(\d{4}-\d{2}-\d{2})", as_of)
            if m_iso:
                try:
                    dates.append(dt.date.fromisoformat(m_iso.group(1)))
                except ValueError:
                    pass
    if not dates:
        upd = doc.get("updatedAt")
        if isinstance(upd, str) and len(upd) >= 10:
            try:
                dates.append(dt.date.fromisoformat(upd[:10]))
            except ValueError:
                pass
    return dates


def _collect_week_context(saturday: dt.date) -> tuple[str, list[dict[str, Any]]]:
    start = saturday - dt.timedelta(days=7)
    end = saturday - dt.timedelta(days=1)
    lines: list[str] = []

    weekly_path = DATA_DIR / "weekly" / f"{saturday.isoformat()}.json"
    if weekly_path.exists():
        w = json.loads(weekly_path.read_text("utf-8"))
        lines.append("【本周行业纵览要闻】")
        for n in w.get("news") or []:
            lines.append(f"- [{n.get('field')}] {n.get('title')}：{n.get('what', '')[:160]}")
        lines.append("【本周十环节温度】")
        for o in w.get("overview") or []:
            lines.append(f"- {o.get('seg')}（{o.get('temp')}）：{o.get('headline')} | 读数：{o.get('reading', '')}")

    specials_dir = DATA_DIR / "specials"
    week_specials: list[tuple[dt.date, str, dict[str, Any]]] = []
    if specials_dir.exists():
        for p in sorted(specials_dir.glob("*.json")):
            try:
                sp = json.loads(p.read_text("utf-8"))
            except Exception:
                continue
            if not isinstance(sp, dict):
                continue
            sp_dates = _parse_special_dates(sp)
            matching = [d for d in sp_dates if start < d <= saturday]
            if matching:
                week_specials.append((max(matching), p.stem, sp))
    if week_specials:
        week_specials.sort(key=lambda x: (x[0], x[1]), reverse=True)
        lines.append("【本周特别报道（深度/行业分析/封面故事可引用并以 view: \"<slug>\" 交叉链接）】")
        for sp_date, slug, sp in week_specials:
            title = str(sp.get("title") or "")
            module = str(sp.get("module") or "")
            deck = str(sp.get("deck") or "")[:240]
            lines.append(f'- [{sp_date.isoformat()}] slug="{slug}" (view: "{slug}") | {title} | {module}')
            if deck:
                lines.append(f"  摘要：{deck}")
            raw_body = sp.get("body")
            body = raw_body if isinstance(raw_body, list) else []
            stats_items: list[str] = []
            headings: list[str] = []
            for blk in body:
                if not isinstance(blk, dict):
                    continue
                if blk.get("t") == "stats" and not stats_items:
                    raw_items = blk.get("items")
                    if isinstance(raw_items, list):
                        for it in raw_items[:8]:
                            if isinstance(it, dict):
                                v = str(it.get("v") or "").strip()
                                l = str(it.get("l") or "").strip()[:45]
                                if v or l:
                                    stats_items.append(f"{v}（{l}）" if l else v)
                elif blk.get("t") == "h" and blk.get("text"):
                    headings.append(str(blk["text"]).strip())
            if stats_items:
                lines.append("  核心指标：" + "；".join(stats_items))
            if headings:
                lines.append("  章节小标题：" + " / ".join(headings[:10]))

    lines.append("【本周每日简报】")
    for p in sorted((DATA_DIR / "briefs").glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if start <= d <= saturday:
            b = json.loads(p.read_text("utf-8"))
            for it in b.get("items") or []:
                lines.append(f"- [{b['day']}] {it.get('title')}：{it.get('text', '')[:120]}")

    week_dcharts: list[dict[str, Any]] = []
    for p in sorted((DATA_DIR / "dcharts").glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if start <= d <= saturday:
            week_dcharts.append(json.loads(p.read_text("utf-8")))
    if week_dcharts:
        lines.append("【本周每日图表（可供图表精选直接引用）】")
        for dc in week_dcharts:
            lines.append(f"- [{dc['day']}] {dc.get('title')} | url={dc.get('url')} | caption={dc.get('caption', '')[:110]}")

    return "\n".join(lines), week_dcharts


def _generate_cover_svg(theme: str, cover_title: str) -> tuple[str, str, str]:
    style_guide = (Path(__file__).resolve().parent / "render" / "COVER_STYLE.md").read_text("utf-8")
    prompt = f"""请为《AI商业周刊》本期封面故事创作一张极简木刻/版画风编辑插图 SVG。

本期主题：{theme}
封面故事标题：{cover_title}

【风格规范（必须严格遵守）】
{style_guide[:3500]}

【硬性要求】
- 必须是合法 XML，根节点 `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" width="1200" height="800">`
- 严禁包含任何 `<text>`、`<script>`、`<image>`、`<foreignObject>` 或外部链接
- 仅使用三种主色：背景 `#f6f8f6`、墨黑 `#121b22`、单一焦点朱红 `#b0381f`
- 请直接输出 `<svg ...>...</svg>` 源码，不要包含 markdown 代码块或其他解释。"""

    svg_raw = generate_text(prompt, pro=True, temperature=0.5)
    m = re.search(r"<svg[\s\S]*</svg>", svg_raw)
    candidate = m.group(0) if m else FALLBACK_COVER_SVG
    try:
        clean_svg, _ = sanitize_svg(candidate, strict=False, expected_viewbox=(1200, 800), allow_text=False)
    except Exception as e:
        print(f"[issue] 封面 SVG 校验未通过（{e}），使用兜底版画封面", file=sys.stderr)
        clean_svg = FALLBACK_COVER_SVG

    blob_id, blob_url = store_blob(clean_svg.encode("utf-8"), "svg")
    return blob_id, blob_url, f"本期封面主题插图：{cover_title}（极简三色木刻版画风格，呈现主题核心隐喻）"


VALID_SOURCE_LEVELS = {"企业披露", "第三方可核实", "第三方估算", "本刊推算", "媒体转述"}


def _is_valid_external_url(url: str) -> bool:
    if not re.match(r"^https?://", url):
        return False
    try:
        host = (urlparse(url).hostname or "").strip()
    except ValueError:
        return False
    return bool(host and "." in host)


_OFFICIAL_INSTITUTION_DOMAINS = (
    "federalreserve.gov",
    "bls.gov",
    "customs.gov.cn",
    "bis.gov",
    "agc.org",
    "kbra.com",
)


def _sanitize_source(s: Any) -> dict[str, str] | None:
    if not isinstance(s, dict):
        return None
    url = normalize_url_https(str(s.get("url") or "").strip())
    if not _is_valid_external_url(url) or not url.startswith("https://"):
        return None
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path or "/"
    if any(host == bh or host.endswith("." + bh) for bh in BANNED_HOSTS):
        return None
    if (host == "ft.com" or host.endswith(".ft.com")) and path.startswith("/content/"):
        if not FT_UUID_RE.match(path):
            return None
    if path in ("", "/") and any(host == bh or host.endswith("." + bh) for bh in BARE_HOMEPAGE_HOSTS):
        return None
    label = str(s.get("label") or "").strip()[:300]
    if len(label) < 2:
        label = url[:300]
    if "sec.gov" in host:
        m_cik = SEC_CIK_RE.search(path)
        if m_cik:
            actual_cik = m_cik.group(1)
            lbl_low = label.lower()
            for kw, expected_cik in KNOWN_SEC_CIKS.items():
                if kw in lbl_low and actual_cik != expected_cik:
                    return None
    if "fomcminutes" in url.lower() and ("声明" in label or "决议" in label):
        return None
    level = str(s.get("level") or "").strip()
    if level not in VALID_SOURCE_LEVELS:
        level = "第三方可核实"
    if level == "企业披露" and any(host == nd or host.endswith("." + nd) for nd in NON_PRIMARY_DOMAINS):
        if any(host == od or host.endswith("." + od) for od in _OFFICIAL_INSTITUTION_DOMAINS):
            level = "第三方可核实"
        else:
            level = "媒体转述"
    return {"label": label, "url": url, "level": level}


def _render_article_charts(
    art: dict[str, Any],
    idx: int,
    no: int,
    *,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """将模型产出的 chart_specs 渲染为原刊三色 SVG 写入 assets/blob/，返回标准 figures 列表。"""
    specs = art.pop("chart_specs", None)
    if not isinstance(specs, list) or not specs:
        return []
    rendered: list[dict[str, Any]] = []
    body_headings = [b.get("text", "") for b in (art.get("body") or []) if isinstance(b, dict) and b.get("t") == "h" and b.get("text")]
    default_after = body_headings[0] if body_headings else "正文"

    for fidx, item in enumerate(specs[:6], 1):
        if not isinstance(item, dict):
            continue
        spec = item.get("spec")
        if not isinstance(spec, dict) or not spec.get("type"):
            continue
        spec.setdefault("width", "wide")
        spec.setdefault("file", f"fig-n{no:02d}-{idx:02d}-{fidx}.svg")
        spec.setdefault("alt", str(item.get("caption") or item.get("title") or f"图 {fidx}"))
        try:
            svg_text = render_svg_chart(spec)
            m_vb = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', svg_text)
            vb_h = float(m_vb.group(2)) if m_vb else 0.0
            if "<svg" not in svg_text or vb_h < 200:
                print(f"[issue] 第 {idx} 篇图表 #{fidx} 为空框（h={vb_h}），已跳过", file=sys.stderr)
                continue
            if dry_run:
                blob_url = f"/_blob/dryrun{no:02d}{idx:02d}{fidx:02d}00000000000000000000"
            else:
                _, blob_url = store_blob(svg_text.encode("utf-8"), "svg")
            after_val = str(item.get("after") or "").strip()
            if after_val not in body_headings and body_headings:
                # 均匀插在正文各小标题之间
                after_val = body_headings[min(fidx - 1, len(body_headings) - 1)]
            rendered.append(
                {
                    "file": spec["file"],
                    "url": blob_url,
                    "title": str(item.get("title") or f"图 {fidx}").strip()[:120],
                    "alt": str(spec.get("alt") or item.get("caption") or item.get("title") or f"图 {fidx}").strip()[:600],
                    "caption": str(item.get("caption") or spec.get("note") or item.get("title") or f"图 {fidx}").strip()[:600],
                    "after": after_val or default_after,
                    "kind": item.get("kind") if item.get("kind") in ("chart", "infographic") else "chart",
                    "span": item.get("span") if item.get("span") in ("wide", "col") else "wide",
                }
            )
        except Exception as e:
            print(f"[issue] 第 {idx} 篇图表 #{fidx} 渲染跳过（{e}）", file=sys.stderr)
    return rendered


def _attach_week_dcharts(art: dict[str, Any], week_dcharts: list[dict[str, Any]], no: int, idx: int) -> None:
    """确保「图表精选」自动挂载本周已生成的每日图表（最多 5 张）。"""
    if art.get("section") != "图表精选" or not week_dcharts:
        return
    existing = art.get("figures") or []
    existing_urls = {f.get("url") for f in existing if isinstance(f, dict)}
    body_headings = [b.get("text", "") for b in (art.get("body") or []) if isinstance(b, dict) and b.get("t") == "h" and b.get("text")]
    for fidx, dc in enumerate(week_dcharts[-5:], 1):
        url = str(dc.get("url") or "").strip()
        if not re.fullmatch(r"/_blob/[A-Za-z0-9_-]{4,120}", url) or url in existing_urls:
            continue
        after_val = body_headings[min(fidx - 1, len(body_headings) - 1)] if body_headings else "正文"
        existing.append(
            {
                "file": str(dc.get("file") or f"fig-n{no:02d}-{idx:02d}-dc{fidx}.svg"),
                "url": url,
                "title": str(dc.get("title") or f"本周图表 {fidx}")[:120],
                "alt": str(dc.get("alt") or dc.get("caption") or dc.get("title") or "")[:600],
                "caption": str(dc.get("caption") or dc.get("title") or "")[:600],
                "after": after_val,
                "kind": "chart",
                "span": "wide",
            }
        )
        existing_urls.add(url)
    if existing:
        art["figures"] = existing[:8]


def _article_body_chars(art: dict[str, Any]) -> int:
    return sum(len(json.dumps(b, ensure_ascii=False)) for b in (art.get("body") or []))


def _normalize_list_item(item: Any) -> str | dict[str, str] | None:
    if isinstance(item, str):
        s = item.strip()[:800]
        return s or None
    if isinstance(item, dict):
        name = str(item.get("name") or "").strip()
        note = str(item.get("note") or "").strip()
        if name and note and set(item.keys()).issubset({"name", "note"}):
            return {"name": name[:80], "note": note[:600]}
        head = str(item.get("title") or item.get("label") or item.get("step") or name or "").strip()
        body = str(item.get("text") or item.get("content") or item.get("detail") or item.get("desc") or note or "").strip()
        if head and body and head != body:
            return f"{head}：{body}"[:800]
        out = (head or body)[:800]
        return out or None
    return None


def _normalize_body_block(blk: dict[str, Any]) -> tuple[dict[str, Any] | None, bool]:
    """Normalize a single article body block to satisfy issue.json and audit_issue. Returns (block_or_none, ask_modified)."""
    if not isinstance(blk, dict):
        return None, False
    ask_modified = False
    t = str(blk.get("t") or blk.get("type") or "").strip().lower()
    if t in ("heading", "h2", "h3", "title"):
        t = "h"
    elif t in ("paragraph", "text"):
        t = "p"
    elif t in ("ul", "ol", "bullets"):
        t = "list"
    if t not in ALLOWED_BLOCKS:
        if t == "stats" and isinstance(blk.get("items"), list):
            stats_items = [
                f"{x.get('l', '')}：{x.get('v', '')}".strip()[:800]
                for x in blk["items"]
                if isinstance(x, dict) and (x.get("l") or x.get("v"))
            ][:30]
            if stats_items:
                return {"t": "list", "items": stats_items}, False
        return None, False

    nb = {k: v for k, v in blk.items() if k != "type"}
    nb["t"] = t
    if t in ("h", "p", "note", "quote", "formula") and "text" not in nb and isinstance(nb.get("content"), str):
        nb["text"] = nb.pop("content")

    if t == "ask":
        q = str(nb.pop("q", None) or nb.pop("question", None) or "").strip()
        a = str(nb.pop("a", None) or nb.pop("answer", None) or nb.pop("text", None) or "").strip()
        if q and a:
            ask_modified = set(blk.keys()) != {"t", "q", "a"} or blk.get("q") != q or blk.get("a") != a
            return {"t": "ask", "q": q[:1500], "a": a[:1500]}, ask_modified
        fallback_txt = "\n".join(x for x in (q, a) if x).strip()
        if not fallback_txt:
            return None, True
        return {"t": "p", "text": fallback_txt[:3000]}, True

    if t in ("list", "steps"):
        raw_items = nb.get("items")
        norm_items: list[str | dict[str, str]] = []
        if isinstance(raw_items, list):
            for x in raw_items:
                nx = _normalize_list_item(x)
                if nx is not None:
                    norm_items.append(nx)
                if len(norm_items) >= 30:
                    break
        if not norm_items:
            return None, False
        nb["items"] = norm_items

    if t == "table":
        if isinstance(nb.get("head"), list):
            nb["head"] = [str(c).strip()[:400] for c in nb["head"][:8]]
        if isinstance(nb.get("rows"), list):
            nb["rows"] = [
                [str(c).strip()[:400] for c in row[:8]]
                for row in nb["rows"][:40]
                if isinstance(row, list)
            ]

    if isinstance(nb.get("text"), str):
        nb["text"] = nb["text"][:3000]
    if isinstance(nb.get("by"), str):
        nb["by"] = nb["by"][:120]
    if isinstance(nb.get("note"), str):
        nb["note"] = nb["note"][:400]
    if isinstance(nb.get("cap"), str):
        nb["cap"] = nb["cap"][:400]

    return nb, ask_modified


def _ensure_deck_bounds(title: str, deck: str) -> str:
    d = str(deck or "").strip()
    t = str(title or "").strip()
    if len(d) < 10:
        d = f"{t}：{d}" if d and d != t else f"{t}深度拆解与数据核验"
    if len(d) < 10:
        d = (d + "（本刊深度观察与数据核验）")[:800]
    return d[:800]


def _sanitize_article(
    art: dict[str, Any],
    idx: int,
    no: int,
    fallback_sources: list[dict[str, str]] | None = None,
    *,
    default_section: str = "",
    default_column: str = "",
    dry_run: bool = False,
) -> dict[str, Any]:
    art["id"] = f"n{no:02d}-{idx:02d}"
    # 剥离模型幻觉生成的 art（合法题图统一由 generate_issue 从 data/art/<day>.json 挂载）
    art.pop("art", None)
    sec = str(art.get("section") or "").strip()
    if sec not in SECTION_TARGETS:
        sec = default_section if default_section in SECTION_TARGETS else "深度"
    art["section"] = sec
    col = str(art.get("column") or "").strip()
    art["column"] = (col or default_column or sec)[:30]
    title = str(art.get("title") or "").strip()
    if len(title) < 2:
        title = art["column"]
    art["title"] = title[:200]
    art["deck"] = _ensure_deck_bounds(art["title"], str(art.get("deck") or ""))
    art["byline"] = (str(art.get("byline") or "").strip() or "本刊编辑部")[:60]
    art["module"] = (str(art.get("module") or "").strip() or "课程模块一 · 1.1")[:80]

    cleaned_related = []
    for rel in (art.get("related") or [])[:4]:
        if not isinstance(rel, dict):
            continue
        view = str(rel.get("view") or "").strip()[:40]
        label = str(rel.get("label") or rel.get("title") or view).strip()[:60]
        if not view or not label:
            continue
        item: dict[str, str] = {"view": view, "label": label}
        anchor = str(rel.get("anchor") or "").strip()
        if re.fullmatch(r"[a-z0-9-]{1,40}", anchor):
            item["anchor"] = anchor
        cleaned_related.append(item)
    art["related"] = cleaned_related

    cleaned_body = []
    for blk in art.get("body") or []:
        nb, _ = _normalize_body_block(blk)
        if nb is not None:
            cleaned_body.append(nb)
    if not cleaned_body:
        cleaned_body = [{"t": "p", "text": art.get("deck") or art.get("title") or ""}]
    art["body"] = cleaned_body

    # 根据实际字数校正预计阅读分钟数
    body_chars = _article_body_chars(art)
    if not isinstance(art.get("minutes"), int) or art["minutes"] < 1:
        art["minutes"] = max(2, min(25, round(body_chars / 350)))

    # 渲染 inline chart_specs 并与已有 figures 合并
    rendered_figs = _render_article_charts(art, idx, no, dry_run=dry_run)
    raw_figs = list(art.get("figures") or []) + rendered_figs

    if raw_figs:
        cleaned_figs = []
        seen_urls: set[str] = set()
        body_hs = [str(b.get("text") or "") for b in cleaned_body if b.get("t") == "h" and b.get("text")]
        for fidx, fg in enumerate(raw_figs[:12], 1):
            if not isinstance(fg, dict):
                continue
            furl = str(fg.get("url") or "").strip()
            if not re.fullmatch(r"/_blob/[A-Za-z0-9_-]{4,120}", furl) or furl in seen_urls:
                continue
            if not dry_run:
                bid = furl.split("/_blob/", 1)[1]
                if not (BLOB_DIR / f"{bid}.svg").is_file():
                    continue
            seen_urls.add(furl)
            if not body_hs:
                cleaned_body.insert(0, {"t": "h", "text": "核心拆解"})
                body_hs = ["核心拆解"]
            ftitle = str(fg.get("title") or f"图 {fidx}").strip()[:120]
            if len(ftitle) < 2:
                ftitle = f"图 {fidx}"
            fcaption = str(fg.get("caption") or f"{ftitle}（本刊数据图表）").strip()[:600]
            if len(fcaption) < 10:
                fcaption = f"{ftitle}：本刊数据图表精选"[:600]
            falt = str(fg.get("alt") or fcaption).strip()[:600]
            if len(falt) < 10:
                falt = fcaption
            raw_after = str(fg.get("after") or "").strip()[:200]
            if raw_after and raw_after in body_hs:
                fafter = raw_after
            else:
                fafter = body_hs[min(len(cleaned_figs), len(body_hs) - 1)]
            fkind = fg.get("kind") if fg.get("kind") in ("chart", "infographic") else "chart"
            fspan = fg.get("span") if fg.get("span") in ("wide", "col") else "wide"
            ffile = str(fg.get("file") or f"fig-n{no:02d}-{idx:02d}-{fidx}.svg").strip()
            cleaned_figs.append(
                {
                    "file": ffile,
                    "url": furl,
                    "title": ftitle,
                    "alt": falt,
                    "caption": fcaption,
                    "after": fafter,
                    "kind": fkind,
                    "span": fspan,
                }
            )
        if cleaned_figs:
            art["body"] = cleaned_body
            art["figures"] = cleaned_figs
        else:
            art.pop("figures", None)
    else:
        art.pop("figures", None)

    srcs = []
    seen_src_urls: set[str] = set()
    for s in (art.get("sources") or [])[:40]:
        cs = _sanitize_source(s)
        if cs and cs["url"] not in seen_src_urls:
            seen_src_urls.add(cs["url"])
            srcs.append(cs)
    if not srcs and fallback_sources:
        srcs = fallback_sources[:3]
    art["sources"] = srcs
    return art


_INTERNAL_TAG_RE = re.compile(r"[（(]\s*view\s*:\s*['\"][^'\"]+['\"]\s*[）)]|\bview\s*:\s*['\"][^'\"]+['\"]")


_BUZZWORD_REPLACEMENTS: dict[str, str] = {
    "赋能": "助力",
    "重塑": "改写",
    "颠覆": "改变",
    "划时代": "关键阶段",
    "范式跃迁": "路径转向",
    "史诗级": "罕见规模",
    "全面爆发": "快速放量",
    "浪潮席卷": "加速扩散",
    "生态闭环": "产业链配套",
    "战略高地": "关键环节",
    "黄金时代": "高景气期",
    "开启新纪元": "进入新阶段",
    "深度耦合": "紧密联动",
    "持续领跑": "保持领先",
    "弯道超车": "加速追赶",
    "降维打击": "跨界冲击",
    "全面起飞": "快速增长",
    "星辰大海": "长期空间",
    "重磅来袭": "集中落地",
    "震撼发布": "正式发布",
    "里程碑式": "关键节点",
    "核弹级": "重大影响",
}


def _strip_internal_tags(s: str) -> str:
    if not isinstance(s, str):
        return s
    cleaned = s
    if "view:" in cleaned:
        cleaned = _INTERNAL_TAG_RE.sub("", cleaned)
    if INTERNAL_SLUG_RE.search(cleaned):
        cleaned = INTERNAL_SLUG_RE.sub("", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip() if cleaned != s else s


def _scrub_buzzwords_str(s: str) -> tuple[str, int]:
    if not isinstance(s, str) or not s:
        return s, 0
    hits = 0
    out = s
    for word, repl in _BUZZWORD_REPLACEMENTS.items():
        if word in out:
            hits += out.count(word)
            out = out.replace(word, repl)
    return out, hits


def _scrub_buzzwords_block(blk: dict[str, Any]) -> int:
    hits = 0
    for k in ("text", "q", "a", "note", "cap", "by"):
        if isinstance(blk.get(k), str):
            blk[k], h = _scrub_buzzwords_str(blk[k])
            hits += h
    if isinstance(blk.get("items"), list):
        new_items = []
        for x in blk["items"]:
            if isinstance(x, str):
                nx, h = _scrub_buzzwords_str(x)
                hits += h
                new_items.append(nx)
            else:
                new_items.append(x)
        blk["items"] = new_items
    if isinstance(blk.get("rows"), list):
        new_rows = []
        for row in blk["rows"]:
            if isinstance(row, list):
                new_row = []
                for c in row:
                    if isinstance(c, str):
                        nc, h = _scrub_buzzwords_str(c)
                        hits += h
                        new_row.append(nc)
                    else:
                        new_row.append(c)
                new_rows.append(new_row)
            else:
                new_rows.append(row)
        blk["rows"] = new_rows
    if isinstance(blk.get("head"), list):
        new_head = []
        for c in blk["head"]:
            if isinstance(c, str):
                nc, h = _scrub_buzzwords_str(c)
                hits += h
                new_head.append(nc)
            else:
                new_head.append(c)
        blk["head"] = new_head
    return hits


def _sanitize_body_strings(blk: dict[str, Any]) -> dict[str, Any]:
    for k in ("text", "q", "a", "note", "cap", "by"):
        if isinstance(blk.get(k), str):
            blk[k] = _strip_internal_tags(blk[k])
    if isinstance(blk.get("items"), list):
        blk["items"] = [_strip_internal_tags(x) if isinstance(x, str) else x for x in blk["items"]]
    if isinstance(blk.get("head"), list):
        blk["head"] = [_strip_internal_tags(c) if isinstance(c, str) else c for c in blk["head"]]
    if isinstance(blk.get("rows"), list):
        blk["rows"] = [
            [_strip_internal_tags(c) if isinstance(c, str) else c for c in row] if isinstance(row, list) else row
            for row in blk["rows"]
        ]
    return blk


def _proofread_one_article(art: dict[str, Any], buzz_hits: list[str], is_short: bool, target_chars: int) -> tuple[dict[str, Any], str]:
    """独立终校：清理大词、核对数字与口径前后一致、必要时补足细节，保持 JSON 结构完整。"""
    issues_list = []
    if buzz_hits:
        issues_list.append(f"命中禁用空洞大词：{', '.join(buzz_hits)}（请全部改为朴实、具体的事实或数字表述）")
    if is_short:
        issues_list.append(f"正文偏短（当前约 {_article_body_chars(art)} 字符，目标约 {target_chars} 字），请在不注水的前提下补充具体财报/产业链数据、机制拆解与表格/算账块")
    if not issues_list:
        issues_list.append("核心旗舰稿件例行终校：核对标题、导语、表格、图表与正文中的数字及口径是否一致，消除公关腔、病句与逻辑跳跃，明确区分事实与推论。")

    prompt = f"""你是《AI商业周刊》的终审校对总编。请对下面这篇已写好的文章 JSON 执行严格发刊前校对，并返回修订后的完整文章 JSON（保持原有 `id`、`section`、`column`、`figures`、`sources`、`related` 结构不变，仅修订 `title`、`deck`、`body`）。

【本次校对重点】
{chr(10).join('- ' + x for x in issues_list)}

【校对红线】
1. 严禁出现以下空洞大词：{', '.join(BANNED_BUZZWORDS)}。
2. 文风与标题规范：文风必须精准、严谨、克制、平实，对标《财新周刊》的中文财经调查文笔与《经济学人》的分析骨架，去翻译腔与情绪煽动；主标题须言简意赅（8–16 字为宜，不超过 20 字，把细节留给 `deck` 导语）；绝不编造新数字、未经核实的精确项数（如「4项」）或新链接。
3. **表格与算术自洽**：逐行复核 `table` 与 `formula` 中的数值、同比增速、平减折算及占比，确保行内/列间算术严丝合缝，时间口径（单季/单周/全年）绝不混用。
4. **严禁内部代码泄漏**：正文中绝不可残留 `view: "..."` 等站内跳转字段或原始 JSON 片段。
5. 保留 `body` 中合法块类型（`h`/`p`/`list`/`table`/`note`/`ask`/`quote`/`formula`/`steps`）以及 `figures` 引用的 `h` 小标题文本不要随意改名；`ask` 块必须同时包含非空 `q` 和 `a`（或改用 `h`+`p`）。

【待校对文章 JSON】
{json.dumps({k: art.get(k) for k in ("id", "section", "column", "title", "deck", "byline", "module", "body", "figures")}, ensure_ascii=False)}

请直接输出修订后的 JSON 对象（含 `title`、`deck`、`body` 与 `proofread_note` 一句话说明改了什么）。"""

    try:
        res = generate_json(prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.15)
        if isinstance(res, dict) and isinstance(res.get("body"), list) and res["body"]:
            if isinstance(res.get("title"), str) and res["title"].strip():
                art["title"] = _strip_internal_tags(res["title"].strip())
            if isinstance(res.get("deck"), str) and res["deck"].strip():
                art["deck"] = _strip_internal_tags(res["deck"].strip())
            cleaned_body = [_sanitize_body_strings(b) for b in res["body"] if isinstance(b, dict) and b.get("t") in ALLOWED_BLOCKS]
            if cleaned_body:
                art["body"] = cleaned_body
            return art, str(res.get("proofread_note") or "已完成文字与口径终校")
    except Exception as e:
        return art, f"终校调用跳过（保留初稿）：{e}"
    return art, "终校无改动"


_REDIRECT_OR_SHORTENER_HOSTS: frozenset[str] = frozenset(
    {
        "vertexaisearch.cloud.google.com",
        "bit.ly",
        "tinyurl.com",
        "t.co",
        "goo.gl",
        "ow.ly",
        "buff.ly",
        "rebrand.ly",
        "is.gd",
        "shorturl.at",
        "rb.gy",
        "lnkd.in",
        "t.ly",
    }
)

_SECONDARY_DISCLOSURE_DOMAINS: frozenset[str] = frozenset(
    {
        "sesamedisk.com",
        "aktiencheck.de",
        "zhitongcaijing.com",
        "thetechbag.com",
        "kalkine.com",
        "semimedia.cc",
        "i10x.ai",
        "theravitshow.com",
        "weissratings.com",
        "reddit.com",
        "medium.com",
        "seekingalpha.com",
        "investing.com",
        "fool.com",
        "stockanalysis.com",
        "tikr.com",
    }
)

_OWN_SITE_DOMAINS: frozenset[str] = frozenset({"hrvergilyogurt.github.io"})
_WORKPAPER_HINT_TOKENS: tuple[str, ...] = ("底稿", "模型底稿", "测算底稿", "计算依据", "工作底稿")
_FOMC_STATEMENT_TOKENS: tuple[str, ...] = ("声明", "statement", "决议", "议息决定", "rate decision", "press release")
_CN_NUMERALS: dict[str, int] = {"一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
_FIG_COUNT_RE = re.compile(r"(?<![第每这那一二两三四五六七八九十])([一二两三四五六七八九十])[张幅]图")
_RISE_MULTIPLE_RE = re.compile(r"上涨\s*\d+(?:\.\d+)?\s*倍")
_DATE_ISO_RE = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")
_DATE_CN_RE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
_TRAILING_PAREN_DATE_RE = re.compile(
    r"[（(](?:(\d{4})-(\d{1,2})-(\d{1,2})|(\d{4})年(\d{1,2})月(\d{1,2})日)[）)]\s*$"
)
_BLOB_SVG_RE = re.compile(r"^/_blob/([A-Za-z0-9_-]+(?:\.svg)?)$")
_FOMC_MINUTES_DATE_RE = re.compile(r"fomcminutes(\d{4})(\d{2})(\d{2})")


def _host_matches(host: str, domain: str) -> bool:
    h = (host or "").lower().strip(".")
    d = domain.lower().strip(".")
    return h == d or h.endswith("." + d)


def _iter_issue_sources(content_doc: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    if not isinstance(content_doc, dict):
        return []
    items: list[tuple[str, dict[str, Any]]] = []
    front = content_doc.get("front")
    if isinstance(front, dict):
        front_figs = front.get("figures")
        if isinstance(front_figs, list):
            for i, fig in enumerate(front_figs):
                if isinstance(fig, dict) and isinstance(fig.get("src"), dict):
                    items.append((f"front.figures[{i}]", fig["src"]))
    articles = content_doc.get("articles")
    if isinstance(articles, list):
        for art in articles:
            if not isinstance(art, dict):
                continue
            art_id = str(art.get("id") or "unknown")
            sources = art.get("sources")
            if isinstance(sources, list):
                for j, src in enumerate(sources):
                    if isinstance(src, dict):
                        items.append((f"`{art_id}`.sources[{j}]", src))
    return items


def _normalize_url_for_dedup(url: str) -> str:
    u = normalize_url_https(url).strip()
    try:
        parsed = urlparse(u)
    except ValueError:
        return u.lower()
    scheme = (parsed.scheme or "https").lower()
    if scheme == "http":
        scheme = "https"
    netloc = (parsed.netloc or "").lower()
    path = parsed.path or ""
    if path.endswith("/") and path != "/":
        path = path.rstrip("/")
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{scheme}://{netloc}{path}{query}"


def _parse_cutoff_day(content_doc: dict[str, Any]) -> dt.date | None:
    if not isinstance(content_doc, dict):
        return None
    raw = str(content_doc.get("day") or "").strip()
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(raw)
    except ValueError:
        return None


def check_citation_integrity(content_doc: dict[str, Any]) -> list[str]:
    """确定性引文完整性审计：检测跳转链、伪造 slug 外链、跨机构/跨等级复用、域名错配及监管文种冲突。"""
    if not isinstance(content_doc, dict):
        return []
    warnings: list[str] = []
    raw_articles = content_doc.get("articles")
    articles = raw_articles if isinstance(raw_articles, list) else []
    related_slugs: set[str] = set()
    for art in articles:
        if not isinstance(art, dict):
            continue
        raw_related = art.get("related")
        if isinstance(raw_related, list):
            for rel in raw_related:
                if isinstance(rel, dict):
                    v = str(rel.get("view") or "").strip().lower()
                    if v:
                        related_slugs.add(v)

    cutoff_day = _parse_cutoff_day(content_doc)
    url_usage: dict[str, dict[str, Any]] = {}

    for loc, src in _iter_issue_sources(content_doc):
        raw_url = str(src.get("url") or "").strip()
        label = str(src.get("label") or "").strip()
        level = str(src.get("level") or "").strip()
        if not raw_url:
            continue

        try:
            parsed = urlparse(normalize_url_https(raw_url))
            host = (parsed.hostname or "").lower()
        except ValueError:
            warnings.append(f"{loc} URL 格式无效（无法解析）：`{raw_url}`")
            continue
        path = parsed.path or ""
        path_low = path.lower()
        label_low = label.lower()

        if any(_host_matches(host, d) for d in _REDIRECT_OR_SHORTENER_HOSTS) or (
            _host_matches(host, "google.com") and path_low.rstrip("/") == "/url"
        ):
            warnings.append(f"{loc} 使用了禁止的跳转/短链地址：`{raw_url}`")

        if _host_matches(host, "drive.google.com"):
            warnings.append(f"{loc} 使用了 `drive.google.com` 私有链接，不可作为公开外部来源：`{raw_url}`")

        if level == "本刊推算" and host and not any(_host_matches(host, d) for d in _OWN_SITE_DOMAINS):
            if not any(tok in label for tok in _WORKPAPER_HINT_TOKENS):
                warnings.append(
                    f"{loc} 标记为「本刊推算」却指向第三方外部域名 `{host}` 且未注明底稿/计算依据：`{raw_url}`"
                )

        if level == "企业披露" and host:
            if any(_host_matches(host, d) for d in _SECONDARY_DISCLOSURE_DOMAINS) or (
                _host_matches(host, "fortune.com") and path_low.startswith("/company/")
            ):
                warnings.append(
                    f"{loc} 标记为「企业披露」但指向二次报道/聚合/论坛域名 `{host}`，请替换为官方一手原件或降级：`{raw_url}`"
                )

        if "fomcminutes" in path_low:
            if any(tok in label_low for tok in _FOMC_STATEMENT_TOKENS):
                warnings.append(f"{loc} 标签指向 FOMC 声明/决议，但链接为 `fomcminutes` 会议纪要：`{raw_url}`")
            elif cutoff_day is not None:
                m = _FOMC_MINUTES_DATE_RE.search(path_low)
                if m:
                    try:
                        mtg_date = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                        delta = (cutoff_day - mtg_date).days
                        if delta < 21:
                            warnings.append(
                                f"{loc} 链接 `fomcminutes`（会议日 {mtg_date.isoformat()}）距截稿日 {cutoff_day.isoformat()} 不足 21 天，疑似伪造/未发布纪要：`{raw_url}`"
                            )
                    except ValueError:
                        pass

        if _host_matches(host, "sec.gov"):
            label_has_nt_token = bool(re.search(r"(?<![a-z0-9])(?:nt[\s-]?10[\s-]?q|12b-?25)(?![a-z0-9])", label_low))
            label_has_nt_cn = any(tok in label for tok in ("延期申报", "延迟申报", "迟交通知", "迟交申报"))
            label_is_nt = label_has_nt_token or label_has_nt_cn
            label_is_10q = bool(re.search(r"(?<![a-z0-9])10[\s-]?q(?![a-z0-9])", label_low)) and not label_is_nt
            path_is_nt = bool(re.search(r"(?:nt[\s_-]?10[\s_-]?q|12b-?25)", path_low))
            path_is_10q = bool(re.search(r"10[\s_-]?q", path_low)) and not path_is_nt
            if (label_is_nt and path_is_10q) or (label_is_10q and path_is_nt):
                warnings.append(
                    f"{loc} SEC 申报文种与链接路径不匹配（label=「{label}」，url=`{raw_url}`），请核验 NT 10-Q/12b-25 与正式 10-Q"
                )

        if _host_matches(host, "economist.com") and related_slugs:
            segments = [seg for seg in path.split("/") if seg]
            if segments:
                last_seg = re.sub(r"\.(?:html?|php)$", "", segments[-1], flags=re.I).lower()
                if last_seg in related_slugs:
                    warnings.append(
                        f"{loc} 疑似由站内 `related.view` slug `{last_seg}` 伪造的 `economist.com` 链接：`{raw_url}`"
                    )

        norm = _normalize_url_for_dedup(raw_url)
        entry = url_usage.setdefault(norm, {"locs": [], "labels": set(), "levels": set()})
        entry["locs"].append(loc)
        if label:
            entry["labels"].add(label)
        if level:
            entry["levels"].add(level)

    for norm_url, info in url_usage.items():
        if len(info["labels"]) >= 2 or len(info["levels"]) >= 2:
            tiers_str = " / ".join(sorted(info["levels"])) or "无"
            locs_str = ", ".join(info["locs"][:5]) + (" 等" if len(info["locs"]) > 5 else "")
            warnings.append(
                f"重复 URL 跨不同标题/等级复用（{len(info['locs'])} 处，{len(info['labels'])} 个不同标签，等级：{tiers_str}；位置：{locs_str}）：`{norm_url}`"
            )

    return warnings


def _iter_block_texts(blk: dict[str, Any]) -> list[str]:
    texts: list[str] = []
    for k in ("text", "q", "a", "note", "cap", "by"):
        v = blk.get(k)
        if isinstance(v, str) and v:
            texts.append(v)
    items = blk.get("items")
    if isinstance(items, list):
        for it in items:
            if isinstance(it, str) and it:
                texts.append(it)
            elif isinstance(it, dict):
                for sk in ("name", "note", "text", "label"):
                    sv = it.get(sk)
                    if isinstance(sv, str) and sv:
                        texts.append(sv)
    head = blk.get("head")
    if isinstance(head, list):
        texts.extend(str(c) for c in head if isinstance(c, str) and c)
    rows = blk.get("rows")
    if isinstance(rows, list):
        for row in rows:
            if isinstance(row, list):
                texts.extend(str(c) for c in row if isinstance(c, str) and c)
    return texts


def check_figure_and_text_hygiene(
    content_doc: dict[str, Any],
    repo_root: Path | str | None = None,
) -> list[str]:
    """确定性图表与文本卫生审计：图数一致性、高危错别字/倍数表述、折线 SVG 几何元素及超期来源日期。"""
    if not isinstance(content_doc, dict):
        return []
    warnings: list[str] = []
    root_path = Path(repo_root) if repo_root is not None else None
    seen_hygiene: set[tuple[str, str, str]] = set()

    def _scan_text(loc: str, text: str) -> None:
        if not text:
            return
        if "标椎" in text:
            key = (loc, "typo", "标椎")
            if key not in seen_hygiene:
                seen_hygiene.add(key)
                warnings.append(f"{loc} 发现错别字「标椎」（应为「标准」）")
        for m in _RISE_MULTIPLE_RE.finditer(text):
            phrase = m.group(0)
            key = (loc, "multiple", phrase)
            if key not in seen_hygiene:
                seen_hygiene.add(key)
                warnings.append(f"{loc} 出现歧义倍数表述「{phrase}」，请核实应为「增至 N 倍」还是「增幅」")

    front = content_doc.get("front")
    if isinstance(front, dict):
        if isinstance(front.get("title"), str):
            _scan_text("front.title", front["title"])
        front_paras = front.get("paras")
        if isinstance(front_paras, list):
            for i, p in enumerate(front_paras):
                if isinstance(p, str):
                    _scan_text(f"front.paras[{i}]", p)

    raw_articles = content_doc.get("articles")
    articles = raw_articles if isinstance(raw_articles, list) else []
    for art in articles:
        if not isinstance(art, dict):
            continue
        art_id = str(art.get("id") or "unknown")
        title = str(art.get("title") or "")
        deck = str(art.get("deck") or "")
        raw_figures = art.get("figures")
        figures = [f for f in raw_figures if isinstance(f, dict)] if isinstance(raw_figures, list) else []

        for field_name, field_val in (("title", title), ("deck", deck)):
            _scan_text(f"`{art_id}`.{field_name}", field_val)
            for m in _FIG_COUNT_RE.finditer(field_val):
                expected = _CN_NUMERALS.get(m.group(1))
                if expected is not None and expected != len(figures):
                    warnings.append(
                        f"`{art_id}` {field_name} 提及「{m.group(0)}」（预期 {expected} 张），但实际 `figures` 为 {len(figures)} 张"
                    )

        raw_body = art.get("body")
        if isinstance(raw_body, list):
            for blk in raw_body:
                if isinstance(blk, dict):
                    for txt in _iter_block_texts(blk):
                        _scan_text(f"`{art_id}`.body", txt)

        if root_path is not None:
            for fg in figures:
                fg_title = str(fg.get("title") or "")
                fg_cap = str(fg.get("caption") or "")
                combined = f"{fg_title} {fg_cap}"
                if "折线" in combined or "趋势线" in combined:
                    fg_url = str(fg.get("url") or fg.get("src") or "").strip()
                    bm = _BLOB_SVG_RE.fullmatch(fg_url)
                    if bm:
                        blob_name = bm.group(1)
                        if not blob_name.endswith(".svg"):
                            blob_name += ".svg"
                        svg_file = root_path / "assets" / "blob" / blob_name
                        if svg_file.exists():
                            svg_text = svg_file.read_text("utf-8", errors="replace")
                            if not re.search(r"<(?:path|polyline)\b", svg_text, re.I):
                                warnings.append(
                                    f"`{art_id}` 图表「{fg_title}」（`{blob_name}`）标题/图注提及折线或趋势线，但 SVG 缺少 `<path>`/`<polyline>` 元素"
                                )

    cutoff_day = _parse_cutoff_day(content_doc)
    if cutoff_day is not None:
        for loc, src in _iter_issue_sources(content_doc):
            label = str(src.get("label") or "")
            if not label:
                continue
            tm = _TRAILING_PAREN_DATE_RE.search(label)
            if tm:
                y, mo, da = (tm.group(1), tm.group(2), tm.group(3)) if tm.group(1) else (tm.group(4), tm.group(5), tm.group(6))
                try:
                    d_val = dt.date(int(y), int(mo), int(da))
                except ValueError:
                    d_val = None
                if d_val is not None and d_val > cutoff_day:
                    warnings.append(
                        f"{loc} 来源日期 {d_val.isoformat()} 晚于当期截稿/发刊日 {cutoff_day.isoformat()}（label=「{label}」）"
                    )
            else:
                for pat in (_DATE_ISO_RE, _DATE_CN_RE):
                    for m in pat.finditer(label):
                        prefix = label[: m.start()].rstrip()
                        if prefix.endswith(("截至", "至", "到")):
                            continue
                        try:
                            d_val = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
                        except ValueError:
                            continue
                        if d_val > cutoff_day:
                            warnings.append(
                                f"{loc} 来源日期 {d_val.isoformat()} 晚于当期截稿/发刊日 {cutoff_day.isoformat()}（label=「{label}」）"
                            )

    return warnings


def proofread_issue(
    content_doc: dict[str, Any],
    *,
    run_llm_pass: bool = True,
    dry_run: bool = False,
) -> tuple[dict[str, Any], str]:
    """双层校对关：程序硬校对（大词/篇幅/图表/来源/内部标签/结构自洽）+ 独立终校员复核，输出 Markdown 校对报告。"""
    articles = content_doc.get("articles") or []
    report_lines = [
        f"# 《AI商业周刊》第 {content_doc.get('no', 0):02d} 期（{content_doc.get('day')}）发刊前校对报告",
        "",
    ]

    # 确定性清理：清除卷首语和正文中任何残留的 view: "..." 内部标签
    leak_fixes = 0
    front = content_doc.get("front") or {}
    if isinstance(front.get("paras"), list):
        new_paras = []
        for p in front["paras"]:
            if isinstance(p, str):
                cp = _strip_internal_tags(p)
                if cp != p:
                    leak_fixes += 1
                new_paras.append(cp)
            else:
                new_paras.append(p)
        front["paras"] = new_paras

    for art in articles:
        for k in ("title", "deck"):
            if isinstance(art.get(k), str):
                ck = _strip_internal_tags(art[k])
                if ck != art[k]:
                    leak_fixes += 1
                    art[k] = ck
        for blk in art.get("body") or []:
            if isinstance(blk, dict):
                before = json.dumps(blk, ensure_ascii=False)
                _sanitize_body_strings(blk)
                if json.dumps(blk, ensure_ascii=False) != before:
                    leak_fixes += 1

    # 第一层：扫描大词与篇幅
    to_proofread: list[tuple[int, list[str], bool, int]] = []
    initial_buzz_total = 0
    for i, art in enumerate(articles):
        text_blob = json.dumps(
            {"title": art.get("title"), "deck": art.get("deck"), "body": art.get("body")},
            ensure_ascii=False,
        )
        buzz = find_buzzwords(text_blob)
        initial_buzz_total += len(buzz)
        tgt = SECTION_TARGETS.get(art.get("section", ""), {"min_chars": 1200, "target_chars": 2000})
        is_short = _article_body_chars(art) < int(tgt["min_chars"] * 0.75)
        if buzz or is_short or art.get("section") in FLAGSHIP_SECTIONS:
            to_proofread.append((i, buzz, is_short, tgt["target_chars"]))

    # 第二层：并发执行独立终校
    notes: list[str] = []
    if run_llm_pass and not dry_run and to_proofread:
        print(f"[proofread] 启动独立终校：共复核 {len(to_proofread)}/{len(articles)} 篇（含旗舰稿件与初检命中稿）...")
        with ThreadPoolExecutor(max_workers=4) as pool:
            futs = [
                (i, pool.submit(_proofread_one_article, articles[i], buzz, is_short, tgt_c))
                for i, buzz, is_short, tgt_c in to_proofread
            ]
            for i, fut in futs:
                revised, note = fut.result()
                articles[i] = revised
                notes.append(f"- `{revised.get('id')}` [{revised.get('section')}] {revised.get('title')}：{note}")

    # 第二层后：确定性发刊门禁对齐（与 scripts/gen/audit_issue.py 严格一致）
    seen_titles: set[str] = set()
    auto_buzz_fixes = 0
    auto_anchor_fixes = 0
    auto_ask_fixes = 0
    auto_title_fixes = 0
    auto_missing_fig_fixes = 0
    rejected_articles = []
    for art in articles:
        # 1) 内部标签 / slug 二次剥离（覆盖 LLM 终校新产生的文本）+ 校验 art 合法性
        art_obj = art.get("art")
        if isinstance(art_obj, dict):
            aurl = str(art_obj.get("url") or "").strip()
            if not re.fullmatch(r"/_blob/[A-Za-z0-9_-]{4,120}", aurl):
                art.pop("art", None)
            elif not dry_run:
                abid = aurl.split("/_blob/", 1)[1]
                if not any((BLOB_DIR / f"{abid}.{ext}").is_file() for ext in ("svg", "jpg", "jpeg", "png", "webp")):
                    art.pop("art", None)
        for k in ("title", "deck"):
            if isinstance(art.get(k), str):
                ck = _strip_internal_tags(art[k])
                if ck != art[k]:
                    leak_fixes += 1
                    art[k] = ck
        # 2) 规范化正文块（含 list/steps/table/ask/长度上限）& 剥离内部标签 & 兜底替换残余大词
        new_body: list[dict[str, Any]] = []
        for blk in art.get("body") or []:
            if not isinstance(blk, dict):
                continue
            before_blk = json.dumps(blk, ensure_ascii=False)
            _sanitize_body_strings(blk)
            if json.dumps(blk, ensure_ascii=False) != before_blk:
                leak_fixes += 1
            nb, ask_mod = _normalize_body_block(blk)
            if ask_mod:
                auto_ask_fixes += 1
            if nb is None:
                continue
            auto_buzz_fixes += _scrub_buzzwords_block(nb)
            new_body.append(nb)
        if not new_body:
            new_body = [{"t": "p", "text": str(art.get("deck") or art.get("title") or "正文")[:3000]}]
        art["body"] = new_body
        for k in ("title", "deck"):
            if isinstance(art.get(k), str):
                art[k], h = _scrub_buzzwords_str(art[k])
                auto_buzz_fixes += h
        # 3) 字段长度收敛 + 标题去重
        if isinstance(art.get("column"), str):
            art["column"] = art["column"].strip()[:30]
        if isinstance(art.get("byline"), str):
            art["byline"] = (art["byline"].strip() or "本刊编辑部")[:60]
        if isinstance(art.get("module"), str):
            art["module"] = (art["module"].strip() or "课程模块一 · 1.1")[:80]
        title = str(art.get("title") or art.get("column") or "稿件").strip()[:200]
        if len(title) < 2:
            title = "稿件"
        if title in seen_titles:
            sec_tag = str(art.get("section") or "稿件").strip()
            candidate = f"{title}（{sec_tag}）"[:200]
            seq = 2
            while candidate in seen_titles:
                candidate = f"{title}（{sec_tag}{seq}）"[:200]
                seq += 1
            title = candidate
            auto_title_fixes += 1
        art["title"] = title
        art["deck"] = _ensure_deck_bounds(art["title"], str(art.get("deck") or ""))
        seen_titles.add(title)
        # 4) 二次清洗 sources（拦黑名单假域名/CIC错配/误标）
        if isinstance(art.get("sources"), list):
            clean_srcs: list[dict[str, str]] = []
            seen_surls: set[str] = set()
            rejected = [None] * len(art["sources"])
            for index, s in enumerate(art["sources"]):
                cs = _sanitize_source(s)
                if cs is None and isinstance(s, dict):
                    rejected[index] = s
                if cs and cs["url"] not in seen_surls:
                    clean_srcs.append(cs)
                    seen_surls.add(cs["url"])
            if any(rejected):
                rejected_articles.append({"id": art.get("id"), "sources": rejected})
            art["sources"] = clean_srcs[:80]
        # 5) 过滤磁盘缺失的 SVG 图表（非 dry_run）并精确重锚 figures[].after（确保 body 必有 h 标题）
        body_hs = [str(b.get("text") or "") for b in (art.get("body") or []) if isinstance(b, dict) and b.get("t") == "h" and b.get("text")]
        kept_figs: list[dict[str, Any]] = []
        for fg in art.get("figures") or []:
            if not isinstance(fg, dict):
                continue
            furl = str(fg.get("url") or "").strip()
            if not re.fullmatch(r"/_blob/[A-Za-z0-9_-]{4,120}", furl):
                auto_missing_fig_fixes += 1
                continue
            if not dry_run and furl.startswith("/_blob/"):
                bid = furl.split("/_blob/", 1)[1]
                if not (BLOB_DIR / f"{bid}.svg").is_file():
                    auto_missing_fig_fixes += 1
                    continue
            if not body_hs:
                art["body"].insert(0, {"t": "h", "text": "核心拆解"})
                body_hs = ["核心拆解"]
            aft = str(fg.get("after") or "").strip()
            if not aft or aft not in body_hs:
                fg["after"] = body_hs[min(len(kept_figs), len(body_hs) - 1)]
                auto_anchor_fixes += 1
            kept_figs.append(fg)
        if kept_figs:
            art["figures"] = kept_figs
        elif "figures" in art:
            art.pop("figures", None)

    # 终校后再扫一遍残余大词、结构一致性与全刊量化指标
    final_buzz_hits: list[str] = []
    struct_warnings: list[str] = []
    total_chars = 0
    total_figs = 0
    total_srcs = 0
    cover_art_title = next((str(a.get("title") or "").strip() for a in articles if a.get("section") == "封面故事"), "")
    front_text = "\n".join(str(p) for p in (front.get("paras") or []))
    if cover_art_title and "封面故事" in front_text and cover_art_title not in front_text:
        struct_warnings.append(f"卷首语提及封面故事但未精确匹配封面故事实题《{cover_art_title}》，请在发刊前核对")

    for art in articles:
        chars = _article_body_chars(art)
        total_chars += chars
        total_figs += len(art.get("figures") or [])
        total_srcs += len(art.get("sources") or [])
        rem = find_buzzwords(json.dumps({"title": art.get("title"), "deck": art.get("deck"), "body": art.get("body")}, ensure_ascii=False))
        if rem:
            final_buzz_hits.append(f"`{art.get('id')}`（{', '.join(rem)}）")
        # 校验 ask 块非空，防止 PDF 渲染出空白块
        for b in art.get("body") or []:
            if isinstance(b, dict) and b.get("t") == "ask":
                if not (str(b.get("q") or "").strip() and str(b.get("a") or "").strip()):
                    struct_warnings.append(f"`{art.get('id')}` 存在不完整 `ask` 块")
        # 校验 figures.after 锚点是否与正文小标题精确一致
        h_texts = {str(b.get("text") or "") for b in (art.get("body") or []) if isinstance(b, dict) and b.get("t") == "h"}
        for fg in art.get("figures") or []:
            aft = str(fg.get("after") or "").strip()
            if aft and aft not in h_texts:
                struct_warnings.append(f"`{art.get('id')}` 图表「{fg.get('title', '')}」锚点 `{aft}` 未命中正文小标题")

    citation_warnings = check_citation_integrity(content_doc)
    hygiene_warnings = check_figure_and_text_hygiene(content_doc, repo_root=ROOT)
    # 保留被过滤引文的原始位置和预警，避免清洗后在报告中失去线索。
    if rejected_articles:
        removed = {"day": content_doc.get("day"), "articles": rejected_articles}
        citation_warnings.extend("清洗前（已剔除）：" + w for w in check_citation_integrity(removed))
        hygiene_warnings.extend("清洗前（已剔除）：" + w for w in check_figure_and_text_hygiene(removed))
    if citation_warnings or hygiene_warnings:
        print(
            f"[proofread] 确定性审计预警：引文完整性 {len(citation_warnings)} 项，图表与文本卫生 {len(hygiene_warnings)} 项",
            file=sys.stderr,
        )

    pdf = content_doc.get("pdf") or {}
    report_lines.extend(
        [
            "## 量化指标总览",
            f"- **总篇数**：{len(articles)} 篇（目标 26–30 篇）",
            f"- **正文总字数**：约 {total_chars:,} 字符（目标 ≥ 65,000）",
            f"- **内嵌 SVG 图表**：{total_figs} 张（目标 ≥ 14 张）",
            f"- **引用来源**：{total_srcs} 条（全部经 `https://` 有效域名过滤）",
            f"- **A4 PDF**：{pdf.get('pages', '待渲染')} 页 / {round((pdf.get('sizeBytes') or 0) / 1024 / 1024, 2)} MB",
            f"- **空洞大词扫描**：初检命中 {initial_buzz_total} 处 → 兜底替换 {auto_buzz_fixes} 处 → 终校后残余 {len(final_buzz_hits)} 处"
            + (f"（{'、'.join(final_buzz_hits)}）" if final_buzz_hits else "（清零）"),
            f"- **内部标签清理**：自动清理 `view:`/内部 slug 残留 {leak_fixes} 处",
            f"- **门禁自动规整**：标题去重 {auto_title_fixes} 处、`ask` 块规整 {auto_ask_fixes} 处、缺失 SVG 剔除 {auto_missing_fig_fixes} 处、图表锚点重锚 {auto_anchor_fixes} 处",
            f"- **结构与一致性预警**：{len(struct_warnings)} 项" + ("（无异常）" if not struct_warnings else ""),
            f"- **引文与来源完整性预警**：{len(citation_warnings)} 项" + ("（无异常）" if not citation_warnings else ""),
            f"- **图表与文本卫生预警**：{len(hygiene_warnings)} 项" + ("（无异常）" if not hygiene_warnings else ""),
            "",
        ]
    )
    if struct_warnings:
        report_lines.extend(["## 结构与一致性预警", *[f"- ⚠️ {w}" for w in struct_warnings], ""])
    if citation_warnings:
        report_lines.extend(["## 引文与来源完整性预警", *[f"- ⚠️ {w}" for w in citation_warnings], ""])
    if hygiene_warnings:
        report_lines.extend(["## 图表与文本卫生预警", *[f"- ⚠️ {w}" for w in hygiene_warnings], ""])
    report_lines.append("## 栏目篇目清单")
    for art in articles:
        report_lines.append(
            f"- `{art.get('id')}` **[{art.get('section')}]** {art.get('title')} "
            f"（~{_article_body_chars(art)} 字 / {len(art.get('body') or [])} 块 / 图 {len(art.get('figures') or [])} / 源 {len(art.get('sources') or [])}）"
        )
    if notes:
        report_lines.extend(["", "## 独立终校修订记录", *notes])

    return content_doc, "\n".join(report_lines) + "\n"


def _write_one_batch(
    batch_idx: int,
    batch_name: str,
    sec_pairs: list[tuple[str, str]],
    *,
    no: int,
    theme: str,
    asof: str,
    date_label: str,
    friday_iso: str,
    week_ctx: str,
    plan_research_text: str,
    base_sources: list[Any],
    week_dcharts: list[dict[str, Any]],
    editorial_plan: dict[str, Any] | None,
    course_outline: str,
    issue_spec: str,
    do_batch_search: bool,
    reviewed_slots: list[dict[str, Any]] | None = None,
) -> tuple[int, list[dict[str, Any]]]:
    print(f"[issue] [{batch_idx + 1}/{len(ARTICLE_BATCHES)}] 正在深搜并撰写：{batch_name}...")

    batch_research_text = ""
    batch_sources = list(base_sources)
    sections_in_batch = [s for s, _ in sec_pairs]

    # 对需要深度一手素材的批次单独联网深搜
    if do_batch_search and not all(s in ("社论", "本周辟误") for s in sections_in_batch):
        try:
            focus_desc = "、".join(f"{s}（{c}）" for s, c in sec_pairs)
            br = research_with_search(
                f"""今天是 {date_label}（截至 {friday_iso}）。请为《AI商业周刊》第 {no:02d} 期（总主题：{theme}）的以下栏目做专项深度事实与数据检索：{focus_desc}。

请检索并返回：
1. 最新的财报、监管文件、产能/价格/融资/用户数据（带确切时间、数字和口径，便于制作数据图表和表格）。
2. 具体人物原话、企业落地 ROI 账本或产业链上下游制约细节。
3. 至少 8–15 条权威 https:// 来源链接。

参考本周已收集线索：
{week_ctx[:4000]}""",
                system=EDITORIAL_SYSTEM_PROMPT,
                pro=True,
            )
            batch_research_text = br.text[:6000]
            batch_sources = list(br.sources) + batch_sources
        except Exception as e:
            print(f"[issue] 批次 {batch_idx + 1} 专项检索降级为共享线索：{e}", file=sys.stderr)

    sources_text = format_sources_for_prompt(batch_sources, limit=60)

    dchart_note = ""
    if any(s == "图表精选" for s, _ in sec_pairs) and week_dcharts:
        dchart_note = "\n本周已生成的每日图表（请在「图表精选」文章的 `figures` 中直接引用其中 4–5 张的 `url`，并围绕它们写深度解读）：\n" + json.dumps(
            [{"day": c.get("day"), "title": c.get("title"), "url": c.get("url"), "caption": c.get("caption")} for c in week_dcharts],
            ensure_ascii=False,
        )
    if any(s == "每周要闻" for s, _ in sec_pairs):
        dchart_note += (
            "\n【「每周要闻」栏目专属体例（对标《经济学人》The world this week）】"
            "全景扫描本周整个 AI 产业生态，按四大板块（`h` 小标题）组织 8–12 条短小精悍、高信息密度的要闻条目（每条 120–260 字，写清日期、主体、核心数字/条款与影响，并可附 1 张关键事件/参数速览 `table`）："
            "① **产品与模型迭代**（热门新产品如 Skydive 等、主流大模型新版本/开源发布与定价变动）；"
            "② **产业与供应链动态**（算力基建、芯片出货、云合作与企业级部署）；"
            "③ **资本市场与投融资**（IPO、大额融资、并购、财报与信用市场异动）；"
            "④ **监管与政策治理**（出口管制、立法听证、反垄断、版权诉讼与公共政策）。"
            "每条严标证据等级与一手来源；已在本期封面故事、深度或公司观察单独立篇的重头事件仅作 1–2 句精炼索引，确保全刊信息无死角、不重复展开。"
        )

    if any(s == "AI算力产业链投资观察" for s, _ in sec_pairs):
        dchart_note += (
            "\n【「AI算力产业链投资观察」栏目专属体例（试运行固定栏目，3,000–4,000 字）】"
            "非行情播报或股票推荐，严守事实/预测/定价分离与五级证据阶梯（规划→送样认证→正式订单→实际出货验收→收入毛利现金流，绝不跨阶外推），按六大模块组织："
            "01 本周结论（3–5 项实质变化及研究含义）；02 Capex 追踪（实际支出/指引/投运/融资回款，不加总不可比口径）；"
            "03 光互连验证（800G/1.6T 订单、出货、良率、价格与瓶颈，CPO/NPO/LPO 仅有实质证据才展开）；"
            "04 业绩与定价（美/A/港股实质变化公司的盈利、估值、相对表现与成交集中度并列，明示有效收盘日）；"
            "05 判断修订（按维持/增强/削弱/修订标明跨周假设状态与反证）；06 下期验证（未来 1–4 周关键验证节点与带唯一 ID 的追踪表），"
            "并对照中国国产算力替代与本土供应链（芯片/代工/HBM/光互连）的实证变化。"
        )
        watch_path = DATA_DIR / "sitedata" / "watch-compute-supply.json"
        if watch_path.exists():
            try:
                wdoc = json.loads(watch_path.read_text("utf-8"))
                compact_items = [
                    {
                        "id": it.get("id"),
                        "name": it.get("name"),
                        "status": it.get("statusLabel"),
                        "when": it.get("whenLabel") or it.get("when"),
                        "date": (it.get("latest") or {}).get("date"),
                        "latest": str((it.get("latest") or {}).get("text", ""))[:180],
                    }
                    for it in (wdoc.get("items") or [])[:12]
                ]
                latest_log = ((wdoc.get("log") or [{}])[0] or {}).get("text", "")
                dchart_note += (
                    "\n【每周算力追踪单一事实源（截至 "
                    + str(wdoc.get("asOf", ""))
                    + "，请严格承接跨期假设 ID 与状态变化，勿照搬内部文件名）】\n"
                    + (f"最新周更摘要：{latest_log}\n" if latest_log else "")
                    + json.dumps(compact_items, ensure_ascii=False)
                )
            except Exception as exc:
                print(f"[issue] 警告：读取算力监测面板失败，已跳过注入（{exc}）", file=sys.stderr)

    if any(s == "国产替代观察" for s, _ in sec_pairs):
        dchart_note += (
            "\n【「国产替代观察」栏目专属体例（第 12 期起固定栏目，2,800–3,800 字，2 张图）】"
            "聚焦中国 AI 芯片/先进制造/存储与 HBM/设备材料/先进封装/互连与软件生态等 13 环节的国产替代实证进度，按五大模块（`h` 小标题）组织："
            "01 本周进展与核心变化（3–5 项实质变化及其对产业链约束的含义）；"
            "02 13 环节状态与卡点账本（含结构化 `table`，对照芯片/代工/HBM/设备/封装/软件生态当前阶段与主要瓶颈）；"
            "03 供给、良率与产能核验（严守五级证据阶梯：规划→送样认证→正式订单→实际出货验收→收入毛利现金流；严格区分出货量 vs 营收 vs 算力口径、推理 vs 训练、规划 vs 量产、海外转述 vs 企业/官方披露，绝不跨阶外推）；"
            "04 下游采用与生态迁移拆解（云厂、大模型团队与算子/框架/互联适配的真实进度、切换摩擦与替代边界）；"
            "05 下期验证节点（未来 1–4 周关键里程碑、待核实数据与反证条件）。"
            "与「AI算力产业链投资观察」（全球 Capex/光互连/二级定价）及「公司观察 · 中国 AI 公司」（单家公司商业深挖）保持清晰边界，避免跨栏撞题。"
            "请在 `related` 中务必包含 "
            '{"view": "domestic", "label": "国产替代进度"}。'
        )

    domestic_sections = {"每周要闻", "AI算力产业链投资观察", "国产替代观察", "行业分析", "公司观察", "企业案例"}
    if any(s in domestic_sections for s, _ in sec_pairs):
        from .gen_domestic import load_domestic_summary
        max_dom_events = 10 if any(s == "国产替代观察" for s, _ in sec_pairs) else 6
        dom_summary = load_domestic_summary(DATA_DIR, max_events=max_dom_events)
        if dom_summary:
            dchart_note += (
                "\n" + dom_summary + "\n"
                "若本批文章涉及中国 AI 国产替代或本土供应链，请在相关文章 `related` 中附上 "
                '{"view": "domestic", "label": "国产替代进度"}，且严禁在正文中出现内部文件名。'
            )

    batch_plan_note = ""
    if editorial_plan is not None:
        batch_summary = format_plan_summary(editorial_plan, sections=sections_in_batch)
        cover_wt = ((editorial_plan.get("coverStory") or {}).get("workingTitle") or "").strip()
        anti_dup_line = (
            f"\n【防重硬约束】本批中除「封面故事」外的所有栏目，标题与切入角度严禁与封面故事（{cover_wt or theme}）重复，必须严格按各自栏目的独立切入点撰写。"
        )
        batch_plan_note = f"\n\n{batch_summary}{anti_dup_line}"

    slot_specs = []
    need_charts = False
    for slot_pos, (s, c) in enumerate(sec_pairs):
        t = SECTION_TARGETS.get(s, {"target_chars": 2200, "min_blocks": 12, "max_blocks": 20, "charts": 0, "sources": 6})
        locked_slot = reviewed_slots[slot_pos] if reviewed_slots else None
        has_reviewed = bool(locked_slot and locked_slot["charts"])
        if t["charts"] > 0 and s != "图表精选" and not has_reviewed:
            need_charts = True
        slot_specs.append(
            {
                "section": s,
                "column": c,
                "target_chars": t["target_chars"],
                "blocks_range": f"{t['min_blocks']}–{t['max_blocks']}",
                "chart_specs_count": 0 if s == "图表精选" or has_reviewed else t["charts"],
                "min_sources": t["sources"],
            }
        )
        if locked_slot:
            slot_specs[-1].update(
                articleNo=locked_slot["articleNo"], workingTitle=locked_slot["articleTitle"],
                approvedFigures=[{"title": ch["title"], "caption": ch["caption"], "sources": ch.get("sources", [])}
                                 for ch in locked_slot["charts"]])
    if reviewed_slots:
        batch_plan_note += ("\n【锁定图表】按每个 slot 的 articleNo 与 workingTitle 写作，不得调换同栏稿件主题。"
                            "approvedFigures 由程序挂载；正文不得复述冲突的数字，也不要自行生成或描述额外图张数。"
                            "教学假设和待核数据不得写成企业事实或已发生结果。")

    chart_section = f"\n{CHART_SPEC_GUIDE}\n" if need_charts else ""

    batch_prompt = f"""请为《AI商业周刊》第 {no:02d} 期（主题：{theme}，数据截至：{asof}）撰写以下栏目的完整长文，返回 JSON 对象 `{{"articles": [...]}}`。

本批必须逐篇写足以下 {len(slot_specs)} 篇文章（数量、顺序、`section` 字符串必须精确一致，**不要缩写成提纲**）：
{json.dumps(slot_specs, ensure_ascii=False, indent=2)}

【《经济学人》体例与硬性质量要求】
1. **精准严谨朴实，绝不说大词**：禁用 {', '.join(BANNED_BUZZWORDS)}；用具体主体、具体数字、具体时间与统计口径写透商业机制与利益博弈。
2. **写足目标篇幅与结构块**：严格达到上表每篇的 `target_chars` 字数与 `blocks_range` 块数；`body` 数组每个元素**必须用 `"t"` 作为类型键名（不要用 `"type"`）**，合法格式示例：
   - `{{"t":"h","text":"小标题"}}`、`{{"t":"p","text":"正文段落，可用 ==关键判断== 标黄"}}`
   - `{{"t":"list","items":["要点1","要点2"]}}`、`{{"t":"table","head":["列1","列2"],"rows":[["a","b"]],"cap":"表注"}}`
   - `{{"t":"formula","text":"算式","note":"口径说明"}}`、`{{"t":"ask","q":"关键问题","a":"简明回答"}}`
   - `{{"t":"quote","text":"原话","by":"出处"}}`、`{{"t":"note","text":"编者注"}}`、`{{"t":"steps","items":["步骤1","步骤2"]}}`（禁止 `stats`）。
3. **辩论栏目要求**：只呈现正反双方各自最有力的论据、数据与反驳，**不要出现任何投票、投票截止日期或登录提示**。
4. **来源链接要求**：每篇至少达到 `min_sources` 条真实来源（label 格式 `机构：标题（YYYY-MM-DD）`，url 必须为 `https://` 开头且含有效域名的外部网页，严禁填写 `/_blob/...` 或纯 slug，level 五选一）。
5. **站内关联 `related`**：若正文引用或呼应了本周特别报道，可加入 `{{"label": "报道标题", "view": "<slug>"}}`（最多 4 条）。
{chart_section}{dchart_note}{batch_plan_note}

【周刊规范摘录】
{issue_spec}

【完整课程提纲（请为每篇标注最贴合的 `module`）】
{course_outline}

【本周线索与全期调研】
{week_ctx[:14000]}
{plan_research_text[:4000]}
{('【本批专项深度检索】\n' + batch_research_text) if batch_research_text else ''}

【检索来源清单】
{sources_text}

请直接输出 `{{"articles": [...]}}` JSON。"""

    batch_res = generate_json(batch_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.3, max_output_tokens=65536)
    arts = [a for a in (batch_res.get("articles") or []) if isinstance(a, dict)]
    return batch_idx, arts


def generate_issue(
    day_str: str | None = None,
    *,
    force: bool = False,
    dry_run: bool = False,
    skip_pdf: bool = False,
    skip_proofread: bool = False,
) -> dict[str, Any]:
    d = parse_day(day_str)
    day_iso = d.isoformat()
    meta_path = DATA_DIR / "issues" / f"{day_iso}.json"
    existing_no: int | None = None
    if meta_path.exists():
        existing_meta = json.loads(meta_path.read_text("utf-8"))
        if isinstance(existing_meta.get("no"), int):
            existing_no = existing_meta["no"]
        if not force and not dry_run:
            print(f"[issue] {meta_path.name} 已存在，跳过（传 --force 覆盖）")
            return existing_meta

    prev_meta = latest_issue_meta()
    if existing_no is not None:
        no = existing_no
    else:
        no = (prev_meta["no"] + 1) if (prev_meta and isinstance(prev_meta.get("no"), int)) else 8

    friday = d - dt.timedelta(days=1)
    date_label = fmt_date_cn(d)
    asof = f"{fmt_date_cn(friday)}（美股为美东{friday.month}月{friday.day}日收盘）"

    week_ctx, week_dcharts = _collect_week_context(d)
    from .meeting_materials import load_materials
    course_outline = load_spec("course_outline")
    materials = load_materials(no, course_outline)
    course_outline += materials.restriction
    issue_spec = load_spec("issue")

    editorial_plan = load_editorial_plan(d)
    plan_full_block = ""
    plan_front_block = ""
    if editorial_plan is not None:
        plan_full_summary = format_plan_summary(editorial_plan)
        plan_front_summary = format_plan_summary(editorial_plan, sections=[])
        next_ideas = [str(x).strip() for x in (editorial_plan.get("nextPreviewIdeas") or []) if str(x).strip()]
        next_ideas_line = ("\n- 下期预告储备线索：" + "；".join(next_ideas)) if next_ideas else ""
        plan_full_block = f"\n\n{plan_full_summary}{next_ideas_line}"
        plan_front_block = f"\n\n{plan_front_summary}{next_ideas_line}"
        print(f"[issue] 已加载周一选题会框架：data/plans/{editorial_plan.get('issueDay', day_iso)}.json（status={editorial_plan.get('status', 'draft')}）")

    print(f"[issue] 开始策划《AI商业周刊》第 {no:02d} 期（{date_label}，28 篇标准版式）...")
    from .research_support import desk_support
    plan_full_block += desk_support("issue", plan_full_block or week_ctx[:16000])
    plan_full_block += materials.restriction
    plan_front_block += materials.restriction
    plan_research = research_with_search(
        f"""今天是 {date_label}（{day_iso}）。请结合本周（截至 {friday.isoformat()}）AI 商业与产业链最重要事件，为《AI商业周刊》第 {no:02d} 期做整期选题策划与核心事实核查。

本周线索：
{week_ctx[:16000]}{plan_full_block}

请补充检索本周最重要的：1) 封面故事核心事实与数字；2) 行业辩论正反双方真实论据；3) 4 家重点公司观察、独角兽融资、人物动态、海外+中国企业落地案例、本周辟误线索。请附带权威来源链接。""",
        system=EDITORIAL_SYSTEM_PROMPT,
        pro=True,
    )
    sources_text = format_sources_for_prompt(plan_research.sources, limit=60)

    # 第一步：生成整期主题 + 卷首 front（4 个核心数字，严格截断）
    front_prompt = f"""请为《AI商业周刊》第 {no:02d} 期（{date_label}）生成整期 `theme` 与 `front`（卷首语）。

输出 JSON 结构：
{{
  "theme": "30–55字本期核心主题句（与封面故事呼应，朴实有力、不说大词）",
  "front": {{
    "title": "卷首语标题（12–28字）",
    "byline": "编者",
    "paras": ["6–8段卷首语正文，每段150–260字，精准严谨朴实，含具体数字与本期导读"],
    "figures": [
      {{
        "value": "数字字符串",
        "unit": "单位",
        "text": "该数字的含义与口径（25–60字）",
        "src": {{"label": "机构：标题（YYYY-MM-DD）", "url": "https://...", "level": "企业披露|第三方可核实|第三方估算|本刊推算|媒体转述"}}
      }}
    ]
  }}
}}
要求：`front.figures` 严格放 4 条，所有 URL 必须来自下方检索来源清单（必须是真实 https:// 外部链接，严禁填站内 slug）。{plan_front_block}

【本周线索】
{week_ctx[:16000]}

【补充调研】
{plan_research.text[:5000]}

【检索来源清单】
{sources_text}"""

    plan_obj = generate_json(front_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.3)
    fallback_sources: list[dict[str, str]] = []
    for s in plan_research.sources:
        s_title = s.get("title") if isinstance(s, dict) else getattr(s, "title", "")
        s_url = s.get("url") if isinstance(s, dict) else getattr(s, "url", "")
        cs = _sanitize_source({"label": s_title or s_url, "url": s_url, "level": "第三方可核实"})
        if cs:
            fallback_sources.append(cs)

    theme = str(plan_obj.get("theme") or f"AI商业周刊第{no:02d}期").strip()
    front = plan_obj.get("front") or {}
    if isinstance(front.get("figures"), list):
        cleaned_front_figs = []
        for fg in front["figures"][:4]:
            if not isinstance(fg, dict):
                continue
            cs = _sanitize_source(fg.get("src"))
            if not cs and fallback_sources:
                cs = fallback_sources[0]
            if cs:
                fg["src"] = cs
                fg["value"] = str(fg.get("value") or "").strip()[:30]
                fg["unit"] = str(fg.get("unit") or "").strip()[:12]
                fg["text"] = str(fg.get("text") or "").strip()[:200]
                cleaned_front_figs.append(fg)
        front["figures"] = cleaned_front_figs

    # 第二步：4 线程并发撰写 18 个高聚焦批次（共 29 篇；第 11 期已锁定为 28 篇时跳过「国产替代观察」）
    omit_domestic = (
        isinstance(editorial_plan, dict)
        and editorial_plan.get("issueDay") == "2027-01-02"
        and not any(
            isinstance(c, dict) and c.get("section") == "国产替代观察"
            for c in (editorial_plan.get("columns") or [])
        )
    )
    active_batches = [
        b for b in ARTICLE_BATCHES
        if not (omit_domestic and all(s == "国产替代观察" for s, _ in b[1]))
    ]
    # Manually reviewed pack binds every figure to a locked plan slot.
    precharts_path = DATA_DIR / "plans" / f"{day_iso}.charts.json"
    reviewed_mapping = None
    if precharts_path.exists():
        try:
            reviewed_pack = json.loads(precharts_path.read_text("utf-8"))
        except (OSError, ValueError) as exc:
            if day_iso == "2027-01-02":
                raise ValueError("第11期复核图包不可读取") from exc
            reviewed_pack = None
        reviewed_mapping = precharts_mapping.map_pack(reviewed_pack, editorial_plan, active_batches, BLOB_DIR)
    batch_results: dict[int, list[dict[str, Any]]] = {}
    max_workers = 1 if dry_run else 4
    do_batch_search = not dry_run
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futs = [
            pool.submit(
                _write_one_batch,
                bidx,
                bname,
                spairs,
                no=no,
                theme=theme,
                asof=asof,
                date_label=date_label,
                friday_iso=friday.isoformat(),
                week_ctx=week_ctx,
                plan_research_text=plan_research.text,
                base_sources=plan_research.sources,
                week_dcharts=week_dcharts,
                editorial_plan=editorial_plan,
                course_outline=course_outline,
                issue_spec=issue_spec,
                do_batch_search=do_batch_search,
                **({"reviewed_slots": reviewed_mapping[bidx]} if reviewed_mapping is not None else {}),
            )
            for bidx, (bname, spairs) in enumerate(active_batches)
        ]
        for fut in futs:
            bidx, arts = fut.result()
            batch_results[bidx] = arts

    # 加载周五提前画好并验收通过的图表包（data/plans/<day>.charts.json）
    precharts_by_sec: dict[str, list[dict[str, Any]]] = {}
    precharts_path = DATA_DIR / "plans" / f"{day_iso}.charts.json"
    if precharts_path.exists() and reviewed_mapping is None:
        try:
            pdoc = json.loads(precharts_path.read_text("utf-8"))
            for ch in pdoc.get("charts") or []:
                if isinstance(ch, dict) and ch.get("section") and ch.get("url"):
                    precharts_by_sec.setdefault(ch["section"], []).append(ch)
            print(f"[issue] 已加载周五预绘图表包：{precharts_path.name}（共 {pdoc.get('total', 0)} 张）")
        except Exception as e:
            print(f"[issue] 读取周五预绘图表包失败（忽略）：{e}", file=sys.stderr)

    articles: list[dict[str, Any]] = []
    reviewed_expected = {}
    art_idx = 1
    for bidx, (_, spairs) in enumerate(active_batches):
        batch_arts = batch_results.get(bidx) or []
        if reviewed_mapping is not None and len(batch_arts) != len(spairs):
            raise ValueError(f"锁定稿件批次 {bidx + 1} 篇数不符，不配发图表")
        for pos, art in enumerate(batch_arts):
            exp_sec, exp_col = spairs[min(pos, len(spairs) - 1)]
            slot = reviewed_mapping[bidx][pos] if reviewed_mapping is not None else None
            if slot:
                if art.get("section") != exp_sec:
                    raise ValueError(f"锁定稿件 {slot['articleNo']} 栏目不符，不配发图表")
                if slot["charts"]:
                    art.pop("chart_specs", None)
                    art.pop("figures", None)
            sanitized = _sanitize_article(
                art,
                art_idx,
                no,
                fallback_sources=fallback_sources,
                default_section=exp_sec,
                default_column=exp_col,
                dry_run=dry_run,
            )
            if sanitized.get("section") == "读图课":
                sanitized["section"], sanitized["column"] = exp_sec, exp_col
            # Reviewed packs are never consumed by section FIFO.
            if slot:
                precharts_mapping.attach_reviewed(sanitized, slot)
                reviewed_expected[sanitized["id"]] = [ch["url"] for ch in slot["charts"]]
                if sanitized.get("title") != slot["articleTitle"]:
                    print(f"[issue] 图文终校提示：稿号{slot['articleNo']} 工作标题有调整，请核对主题", file=sys.stderr)
            # Legacy packs only: section-based supplemental charts.
            pool_charts = precharts_by_sec.get(sanitized["section"]) or []
            if pool_charts:
                existing_figs = list(sanitized.get("figures") or [])
                existing_urls = {f.get("url") for f in existing_figs}
                body_hs = [b.get("text", "") for b in (sanitized.get("body") or []) if b.get("t") == "h" and b.get("text")]
                tgt_cnt = SECTION_TARGETS.get(sanitized["section"], {}).get("charts", 1)
                while pool_charts and len(existing_figs) < max(tgt_cnt, 1):
                    pc = pool_charts.pop(0)
                    if pc["url"] in existing_urls:
                        continue
                    after_val = body_hs[min(len(existing_figs), len(body_hs) - 1)] if body_hs else "正文"
                    existing_figs.append({
                        "file": pc.get("file", f"pre-{art_idx}.svg"),
                        "url": pc["url"],
                        "title": pc.get("title", "数据图表"),
                        "alt": pc.get("alt", pc.get("caption", "")),
                        "caption": pc.get("caption", pc.get("title", "")),
                        "after": after_val,
                        "kind": "chart",
                        "span": "wide",
                    })
                    existing_urls.add(pc["url"])
                if existing_figs:
                    sanitized["figures"] = existing_figs
            _attach_week_dcharts(sanitized, week_dcharts, no, art_idx)
            articles.append(sanitized)
            art_idx += 1

    cover_title = next((a.get("title", theme) for a in articles if a.get("section") == "封面故事"), theme)

    # 优先加载已批准的编辑插图包（data/art/<day>.json：含封面插图与旗舰长文题图）
    art_pack: dict[str, Any] = {}
    art_pack_path = DATA_DIR / "art" / f"{day_iso}.json"
    if art_pack_path.exists():
        try:
            art_pack = json.loads(art_pack_path.read_text("utf-8"))
            print(f"[issue] 已加载预制编辑插图包：{art_pack_path.name}")
        except Exception as e:
            print(f"[issue] 读取编辑插图包失败（回退默认封面）：{e}", file=sys.stderr)

    # 挂载预制文章题图（按 section 或 title_contains 匹配）
    for spec_art in art_pack.get("articleArts") or []:
        if not isinstance(spec_art, dict) or not spec_art.get("url"):
            continue
        sec_m = str(spec_art.get("section") or "").strip()
        kw_m = str(spec_art.get("title_contains") or "").strip()
        for a in articles:
            if a.get("art"):
                continue
            if sec_m and a.get("section") != sec_m:
                continue
            if kw_m and kw_m not in str(a.get("title") or ""):
                continue
            a["art"] = {
                "url": spec_art["url"],
                "file": spec_art.get("file", f"art-{a.get('id', 'x')}.jpg"),
                "alt": spec_art.get("alt", a.get("title", "")),
                "credit": spec_art.get("credit", "插图：AI商业周刊"),
            }
            break

    preset_cover = art_pack.get("coverArt") if isinstance(art_pack.get("coverArt"), dict) else None
    if preset_cover and preset_cover.get("url"):
        cover_art = {
            "url": preset_cover["url"],
            "file": preset_cover.get("file", f"cover-n{no:02d}.jpg"),
            "alt": preset_cover.get("alt") or cover_title,
            "credit": preset_cover.get("credit", "插图：AI商业周刊"),
        }
        print(f"[issue] 已采用预制封面编辑插图：{cover_art['file']} ({cover_art['url']})")
    elif dry_run:
        cover_art = {
            "url": "/_blob/00000000000000000000000000000000",
            "file": f"cover-n{no:02d}.svg",
            "alt": cover_title,
            "credit": "插图：AI商业周刊",
        }
    else:
        print(f"[issue] 正在创作封面版画插图（{cover_title}）...")
        _, cover_url, cover_alt = _generate_cover_svg(theme, cover_title)
        cover_art = {
            "url": cover_url,
            "file": f"cover-n{no:02d}.svg",
            "alt": cover_alt,
            "credit": "插图：AI商业周刊",
        }

    content_doc: dict[str, Any] = {
        "day": day_iso,
        "no": no,
        "dateLabel": date_label,
        "theme": theme,
        "asOf": asof,
        "front": front,
        "articles": articles,
        "generated": {"at": iso_utc(), "by": GENERATOR_BY},
        "coverArt": cover_art,
    }

    # 第三步：发刊前双层校对（程序硬校对 + 独立终校复核）
    content_doc, proofread_md = proofread_issue(
        content_doc,
        run_llm_pass=not skip_proofread,
        dry_run=dry_run,
    )

    # A verified lesson has its own independent review. Do not rewrite its audited text.
    published = content_doc["articles"]
    if reviewed_mapping is not None:
        precharts_mapping.verify_attachment(published, reviewed_expected)
    report = reading_class.saturday(editorial_plan, no, day_iso, precharts_path, published, materials, dry_run)
    if report:
        lesson = next((a for a in published if a["section"] == "读图课"), None)
        if lesson:
            proofread_md = proofread_md.replace(f"总篇数**：{len(published)-1} 篇", f"总篇数**：{len(published)} 篇")
            for name, amount in (("内嵌 SVG 图表", 1),("引用来源", len(lesson["sources"])),
                                 ("正文总字数", _article_body_chars(lesson))):
                pattern = rf"({re.escape(name)}\*\*：(?:约 )?)([0-9,]+)"
                proofread_md = re.sub(pattern, lambda m: m[1]+format(int(m[2].replace(",",""))+amount,","), proofread_md)
        proofread_md = "## 读图课 · 出刊复核\n\n" + report + "\n\n" + proofread_md
        print("[issue]",report)
    def _save_failed_draft(reason: str) -> None:
        if dry_run:
            return
        issues_dir = DATA_DIR / "issues"
        issues_dir.mkdir(parents=True, exist_ok=True)
        banner = f"> **[校验失败草稿 / 未发布]** 未通过发刊前硬校验：{reason}\n\n"
        proofread_fail_path = issues_dir / f"{day_iso}.proofread.md"
        proofread_fail_path.write_text(banner + proofread_md, encoding="utf-8")
        draft_path = issues_dir / f"{day_iso}.failed-draft.json"
        draft_path.write_text(json.dumps(content_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[issue] 校验失败，已保存失败草稿：{proofread_fail_path} / {draft_path}", file=sys.stderr)

    try:
        conflicts = materials.errors(content_doc)
        if conflicts:
            raise RuntimeError("正刊排期冲突 " + " / ".join(conflicts))
    except Exception as exc:
        _save_failed_draft(str(exc))
        raise

    # 第四步：生成 A4 PDF 并存入 assets/blob/
    pdf_name = f"AI商业周刊-第{no:02d}期-{day_iso.replace('-', '')}.pdf"
    if not dry_run and not skip_pdf:
        print(f"[issue] 正在排版并打印 A4 PDF：{pdf_name} ...")
        with tempfile.TemporaryDirectory(prefix="aiw-issue-pdf-") as td:
            tmp_json = Path(td) / "issue.json"
            tmp_pdf = Path(td) / pdf_name
            tmp_json.write_text(json.dumps(content_doc, ensure_ascii=False), encoding="utf-8")
            pdf_info = render_issue_pdf(tmp_json, tmp_pdf, repo_root=ROOT)
            pdf_bytes = tmp_pdf.read_bytes()
            pdf_id, pdf_url = store_blob(pdf_bytes, "pdf")
            content_doc["pdf"] = {
                "id": pdf_id,
                "url": pdf_url,
                "name": pdf_name,
                "sizeBytes": pdf_info["sizeBytes"],
                "pages": pdf_info["pages"],
            }
            print(f"[issue] PDF 生成完成：{pdf_info['pages']} 页，{pdf_info['sizeBytes'] / 1024 / 1024:.2f} MB")
            # 更新校对报告中的 PDF 统计
            proofread_md = proofread_md.replace(
                "- **A4 PDF**：待渲染 页 / 0.0 MB",
                f"- **A4 PDF**：{pdf_info['pages']} 页 / {pdf_info['sizeBytes'] / 1024 / 1024:.2f} MB（`{pdf_url}`）",
            )

    errs = validate_against_schema("issue", content_doc)
    if errs:
        print(f"[issue] 警告：contentAsset 校验提示 {len(errs)} 项（前 5 项）：{errs[:5]}", file=sys.stderr)

    if dry_run:
        print(f"[issue] dry-run 第 {no:02d} 期：{theme}，共 {len(articles)} 篇文章")
        return content_doc

    # 写入校对报告（供 GitHub PR 审读展示，不进入 docs/）
    proofread_path = DATA_DIR / "issues" / f"{day_iso}.proofread.md"
    proofread_path.write_text(proofread_md, encoding="utf-8")
    print(f"[issue] 已写入校对报告：{proofread_path}")

    content_bytes = (json.dumps(content_doc, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    content_id, _ = store_blob(content_bytes, "json")

    meta_doc: dict[str, Any] = {
        "day": day_iso,
        "no": no,
        "dateLabel": date_label,
        "theme": theme,
        "asOf": asof,
        "articles": [],
        "contentAsset": content_id,
        "coverArt": cover_art,
        "generated": content_doc["generated"],
    }
    if "pdf" in content_doc:
        meta_doc["pdf"] = content_doc["pdf"]

    meta_errs = validate_against_schema("issue_meta", meta_doc)
    if meta_errs:
        raise RuntimeError("周刊元信息校验失败: " + "; ".join(meta_errs[:5]))

    save_json(meta_path, meta_doc)
    print(f"[issue] 已写入 {meta_path}（第 {no:02d} 期，contentAsset={content_id}，共 {len(articles)} 篇文章）")
    return meta_doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 完整周刊与 PDF")
    ap.add_argument("--day", help="周六日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="覆盖已存在期次（保留原期号）")
    ap.add_argument("--dry-run", action="store_true", help="仅测试不落盘")
    ap.add_argument("--skip-pdf", action="store_true", help="跳过 PDF 打印")
    ap.add_argument("--skip-proofread", action="store_true", help="跳过独立 LLM 终校（仅跑程序硬校对）")
    args = ap.parse_args()
    generate_issue(args.day, force=args.force, dry_run=args.dry_run, skip_pdf=args.skip_pdf, skip_proofread=args.skip_proofread)


if __name__ == "__main__":
    main()
