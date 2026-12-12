#!/usr/bin/env python3
"""生成每周六完整周刊：contentAsset JSON + 封面插图 SVG + A4 PDF + data/issues/YYYY-MM-DD.json。

用法：
  python3 -m scripts.gen.gen_issue [--day YYYY-MM-DD] [--force] [--dry-run] [--skip-pdf]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

from .common import (
    BLOB_DIR,
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    GENERATOR_BY,
    ROOT,
    fmt_date_cn,
    iso_utc,
    latest_issue_meta,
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


# 周刊分批写作计划：覆盖全部 18 个固定 section，避免单次输出超长
ARTICLE_BATCHES: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "核心重磅（封面故事、社论、辩论、热点话题）",
        [
            ("封面故事", "封面故事"),
            ("社论", "社论"),
            ("辩论", "辩论"),
            ("热点话题", "热点话题"),
        ],
    ),
    (
        "产业与市场深度（深度、行业分析、资本市场、公司观察）",
        [
            ("深度", "深度报道"),
            ("行业分析", "行业分析"),
            ("资本市场", "资本市场"),
            ("公司观察", "公司观察"),
        ],
    ),
    (
        "生态与人物（本周独角兽、人物、AI 进程、创业观察、企业案例）",
        [
            ("本周独角兽", "本周独角兽"),
            ("人物", "人物"),
            ("AI 进程", "AI 进程"),
            ("创业观察", "创业观察"),
            ("企业案例", "企业案例"),
        ],
    ),
    (
        "落地、文化与纠偏（用 AI 的人、AI 实操、文艺与传媒、图表精选、本周辟误）",
        [
            ("用 AI 的人", "用 AI 的人"),
            ("AI 实操", "AI 实操"),
            ("文艺与传媒", "文艺与传媒"),
            ("图表精选", "图表精选"),
            ("本周辟误", "本周辟误"),
        ],
    ),
]

ALLOWED_BLOCKS = {"h", "p", "list", "table", "note", "ask", "quote", "formula", "steps"}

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
            lines.append(f"- [{n.get('field')}] {n.get('title')}：{n.get('what', '')[:120]}")
        lines.append("【本周十环节温度】")
        for o in w.get("overview") or []:
            lines.append(f"- {o.get('seg')}（{o.get('temp')}）：{o.get('headline')}")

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
            deck = str(sp.get("deck") or "")[:220]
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
        if start <= d <= end:
            b = json.loads(p.read_text("utf-8"))
            for it in b.get("items") or []:
                lines.append(f"- [{b['day']}] {it.get('title')}：{it.get('text', '')[:100]}")

    week_dcharts: list[dict[str, Any]] = []
    for p in sorted((DATA_DIR / "dcharts").glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if start <= d <= end:
            week_dcharts.append(json.loads(p.read_text("utf-8")))
    if week_dcharts:
        lines.append("【本周每日图表（可供图表精选引用）】")
        for dc in week_dcharts:
            lines.append(f"- [{dc['day']}] {dc.get('title')} | url={dc.get('url')} | caption={dc.get('caption', '')[:90]}")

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


def _sanitize_source(s: Any) -> dict[str, str] | None:
    if not isinstance(s, dict):
        return None
    url = normalize_url_https(str(s.get("url") or "").strip())
    if not re.match(r"^https?://", url):
        return None
    label = str(s.get("label") or "").strip()[:300]
    if len(label) < 2:
        label = url[:300]
    level = str(s.get("level") or "").strip()
    if level not in VALID_SOURCE_LEVELS:
        level = "第三方可核实"
    return {"label": label, "url": url, "level": level}


def _sanitize_article(
    art: dict[str, Any],
    idx: int,
    no: int,
    fallback_sources: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    art["id"] = f"n{no:02d}-{idx:02d}"
    art.setdefault("byline", "本刊编辑部")
    if not isinstance(art.get("minutes"), int) or art["minutes"] < 1:
        art["minutes"] = 6
    art.setdefault("module", "课程模块一 · 1.1")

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
        if not isinstance(blk, dict):
            continue
        t = blk.get("t")
        if t not in ALLOWED_BLOCKS:
            if t == "stats" and isinstance(blk.get("items"), list):
                cleaned_body.append(
                    {"t": "list", "items": [f"{x.get('l', '')}：{x.get('v', '')}" for x in blk["items"] if isinstance(x, dict)]}
                )
            continue
        cleaned_body.append(blk)
    if not cleaned_body:
        cleaned_body = [{"t": "p", "text": art.get("deck") or art.get("title") or ""}]
    art["body"] = cleaned_body

    if "figures" in art:
        cleaned_figs = []
        first_h = next((b.get("text", "") for b in cleaned_body if b.get("t") == "h" and b.get("text")), "正文")
        for fidx, fg in enumerate((art.get("figures") or [])[:12], 1):
            if not isinstance(fg, dict):
                continue
            furl = str(fg.get("url") or "").strip()
            if not re.fullmatch(r"/_blob/[A-Za-z0-9_-]{4,120}", furl):
                continue
            ftitle = str(fg.get("title") or f"图 {fidx}").strip()[:120]
            if len(ftitle) < 2:
                ftitle = f"图 {fidx}"
            fcaption = str(fg.get("caption") or f"{ftitle}（本刊数据图表）").strip()[:600]
            if len(fcaption) < 10:
                fcaption = f"{ftitle}：本刊每日数据图表精选"[:600]
            falt = str(fg.get("alt") or fcaption).strip()[:600]
            if len(falt) < 10:
                falt = fcaption
            fafter = str(fg.get("after") or first_h).strip()[:200] or first_h
            fkind = fg.get("kind") if fg.get("kind") in ("chart", "infographic") else "chart"
            fspan = fg.get("span") if fg.get("span") in ("wide", "col") else "wide"
            ffile = str(fg.get("file") or f"fig-n{no:02d}-{idx:02d}-{fidx}.svg").strip()
            cleaned_figs.append({
                "file": ffile,
                "url": furl,
                "title": ftitle,
                "alt": falt,
                "caption": fcaption,
                "after": fafter,
                "kind": fkind,
                "span": fspan,
            })
        if cleaned_figs:
            art["figures"] = cleaned_figs
        else:
            art.pop("figures", None)

    srcs = []
    for s in (art.get("sources") or [])[:40]:
        cs = _sanitize_source(s)
        if cs:
            srcs.append(cs)
    if not srcs and fallback_sources:
        srcs = fallback_sources[:2]
    art["sources"] = srcs
    return art


def generate_issue(
    day_str: str | None = None,
    *,
    force: bool = False,
    dry_run: bool = False,
    skip_pdf: bool = False,
) -> dict[str, Any]:
    d = parse_day(day_str)
    day_iso = d.isoformat()
    meta_path = DATA_DIR / "issues" / f"{day_iso}.json"
    if meta_path.exists() and not force and not dry_run:
        print(f"[issue] {meta_path.name} 已存在，跳过（传 --force 覆盖）")
        return json.loads(meta_path.read_text("utf-8"))

    prev_meta = latest_issue_meta()
    no = (prev_meta["no"] + 1) if (prev_meta and isinstance(prev_meta.get("no"), int)) else 8
    friday = d - dt.timedelta(days=1)
    date_label = fmt_date_cn(d)
    asof = f"{fmt_date_cn(friday)}（美股为美东{friday.month}月{friday.day}日收盘）"

    week_ctx, week_dcharts = _collect_week_context(d)
    course_outline = load_spec("course_outline")
    issue_spec = load_spec("issue")[:3000]

    print(f"[issue] 开始策划《AI商业周刊》第 {no:02d} 期（{date_label}）...")
    plan_research = research_with_search(
        f"""今天是 {date_label}（{day_iso}）。请结合本周（截至 {friday.isoformat()}）AI 商业与产业链最重要事件，为《AI商业周刊》第 {no:02d} 期做整期选题策划与核心事实核查。

本周线索：
{week_ctx[:16000]}

请补充检索本周最重要的：1) 封面故事核心事实与数字；2) 行业辩论正反双方真实论据；3) 独角兽融资、人物动态、企业落地案例、本周辟误辟谣线索。请附带权威来源链接。""",
        system=EDITORIAL_SYSTEM_PROMPT,
        pro=True,
    )
    sources_text = format_sources_for_prompt(plan_research.sources, limit=60)

    # 第一步：生成整期主题 + 卷首 front（4 个核心数字，严格截断）
    front_prompt = f"""请为《AI商业周刊》第 {no:02d} 期（{date_label}）生成整期 `theme` 与 `front`（卷首语）。

输出 JSON 结构：
{{
  "theme": "30–55字本期核心主题句（与封面故事呼应）",
  "front": {{
    "title": "卷首语标题（12–28字）",
    "byline": "发刊辞 / 卷首语作者（如：编者）",
    "paras": ["5–7段卷首语正文，每段120–240字，克制有洞察"],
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
要求：`front.figures` 严格放 4 条，所有 URL 来自下方来源清单。

【本周线索】
{week_ctx[:16000]}

【补充调研】
{plan_research.text[:5000]}

【检索来源清单】
{sources_text}"""

    plan_obj = generate_json(front_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.3)
    fallback_sources: list[dict[str, str]] = []
    for s in plan_research.sources:
        cs = _sanitize_source({"label": s.get("title") or s.get("url"), "url": s.get("url"), "level": "第三方可核实"})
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
                cleaned_front_figs.append(fg)
        front["figures"] = cleaned_front_figs

    # 第二步：分 4 批生成全期 18 个核心栏目的文章
    articles: list[dict[str, Any]] = []
    art_idx = 1
    for batch_name, sec_pairs in ARTICLE_BATCHES:
        print(f"[issue] 正在撰写批次：{batch_name}...")
        dchart_note = ""
        if any(s == "图表精选" for s, _ in sec_pairs) and week_dcharts:
            dchart_note = "\n本周已生成的每日图表（请在「图表精选」文章的 `figures` 中直接引用其中 1–2 张的 `url`）：\n" + json.dumps(
                [{"day": c.get("day"), "title": c.get("title"), "url": c.get("url"), "caption": c.get("caption")} for c in week_dcharts],
                ensure_ascii=False,
            )

        batch_prompt = f"""请为《AI商业周刊》第 {no:02d} 期（主题：{theme}，数据截至：{asof}）撰写以下栏目的文章，返回 JSON 对象 `{{"articles": [...]}}`。

本批需撰写的栏目列表（顺序与 `section` 字符串必须精确一致）：
{json.dumps([{"section": s, "column": c} for s, c in sec_pairs], ensure_ascii=False)}

【每篇文章字段要求】
- `section`: 精确匹配上表
- `column`: 栏目名
- `title`: 标题（10–36字）
- `deck`: 导语/摘要（60–160字）
- `byline`: 署名（如 `"本刊产业组"`、`"本刊资本市场组"`）
- `minutes`: 预计阅读分钟数（整数 4–15）
- `module`: 对照课程提纲填写（如 `"课程模块三 · 3.1"`）
- `body`: 8–16 个正文块，仅允许 `t` 为 `h`/`p`/`list`/`table`/`note`/`ask`/`quote`/`formula`/`steps`（禁止 `stats`）；`p` 和 `list` 中可用 `==关键判断==` 标黄；若为「辩论」栏目，请清晰呈现正方与反方各自的核心论据与证据，**不要出现任何投票、投票截止日期或登录提示**。
- `sources`: 2–8 条真实来源（label 格式 `机构：标题（YYYY-MM-DD）`，url 必须为 `https://` 开头的外部网页链接并来自下方来源清单，严禁填写 `/_blob/...`，level 五选一）。
- `related`: 可为空数组 `[]`；若正文引用或呼应了本周特别报道，可加入 `{{"label": "报道标题", "view": "<slug>"}}`（最多 4 条，每条须含 `label` 与 `view`）。
{dchart_note}

【周刊规范摘录】
{issue_spec[:1800]}

【课程提纲】
{course_outline}

【本周线索与调研】
{week_ctx[:16000]}
{plan_research.text[:4500]}

【检索来源清单】
{sources_text}

请直接输出 `{{"articles": [...]}}` JSON。"""

        batch_res = generate_json(batch_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.3)
        for art in batch_res.get("articles") or []:
            if isinstance(art, dict):
                articles.append(_sanitize_article(art, art_idx, no, fallback_sources=fallback_sources))
                art_idx += 1

    cover_title = next((a.get("title", theme) for a in articles if a.get("section") == "封面故事"), theme)
    print(f"[issue] 正在创作封面版画插图（{cover_title}）...")
    if dry_run:
        cover_art = {
            "url": "/_blob/00000000000000000000000000000000",
            "file": f"cover-n{no:02d}.svg",
            "alt": cover_title,
            "credit": "插图：AI商业周刊",
        }
    else:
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

    # 第三步：生成 A4 PDF 并存入 assets/blob/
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

    errs = validate_against_schema("issue", content_doc)
    if errs:
        print(f"[issue] 警告：contentAsset 校验提示 {len(errs)} 项（前 5 项）：{errs[:5]}", file=sys.stderr)

    if dry_run:
        print(f"[issue] dry-run 第 {no:02d} 期：{theme}，共 {len(articles)} 篇文章")
        return content_doc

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
    print(f"[issue] 已写入 {meta_path}（contentAsset={content_id}，共 {len(articles)} 篇文章）")
    return meta_doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 完整周刊与 PDF")
    ap.add_argument("--day", help="周六日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="覆盖已存在期次")
    ap.add_argument("--dry-run", action="store_true", help="仅测试不落盘")
    ap.add_argument("--skip-pdf", action="store_true", help="跳过 PDF 打印")
    args = ap.parse_args()
    generate_issue(args.day, force=args.force, dry_run=args.dry_run, skip_pdf=args.skip_pdf)


if __name__ == "__main__":
    main()
