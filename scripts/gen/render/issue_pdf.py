#!/usr/bin/env python3
"""Issue PDF renderer for AI商业周刊.

Generates a print-ready A4 HTML edition from an issue contentAsset JSON
(+ optional data/weekly/<day>.json, cover SVG, and embedded chart/art SVGs)
and prints it to PDF via headless Chrome:

  google-chrome --headless --no-pdf-header-footer --print-to-pdf=...

Public API:
  build_html(issue_data, *, weekly_data=None, repo_root=None) -> str
  render_issue_pdf(issue_json_path, out_pdf_path, *, weekly_json_path=None, repo_root=None) -> dict

CLI:
  python3 scripts/gen/render/issue_pdf.py <issue_content.json> <out.pdf> [--weekly <weekly.json>] [--repo <repo_root>] [--keep-html <out.html>]
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def _chrome_bin() -> str:
    c = os.environ.get("CHROME")
    if c:
        return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    if Path("/usr/bin/google-chrome").exists():
        return "/usr/bin/google-chrome"
    raise RuntimeError("找不到 Chrome/Chromium，可用环境变量 CHROME 指定")


CHROME_PDF_FLAGS = [
    "--headless",
    "--no-sandbox",
    "--disable-gpu",
    "--disable-dev-shm-usage",
    "--no-first-run",
    "--no-default-browser-check",
    "--no-pdf-header-footer",
]


def _esc(s: Any) -> str:
    return html.escape("" if s is None else str(s), quote=True)


def _inline(s: Any) -> str:
    """Escape HTML and render house inline markup (==highlight==, **bold**)."""
    out = _esc(s)
    out = re.sub(r"==([^=]+)==", r"<mark>\1</mark>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    return out


def _resolve_blob_uri(url: str | None, repo_root: Path) -> str | None:
    """Resolve '/_blob/<id>' to a file:// URI pointing to assets/blob/<id>.<ext>."""
    if not url:
        return None
    if url.startswith("/_blob/"):
        bid = url.split("/")[-1]
        for ext in ("svg", "png", "jpg", "jpeg", "webp"):
            p = repo_root / "assets" / "blob" / f"{bid}.{ext}"
            if p.exists():
                return p.resolve().as_uri()
    p = Path(url)
    if p.exists():
        return p.resolve().as_uri()
    return None


def _truncate(text: str, max_chars: int = 125) -> str:
    text = (text or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 1].rstrip("，。；、 ") + "…"


def _level_badge_class(level: str) -> str:
    if "企业披露" in level:
        return "lv-corp"
    if "第三方可核实" in level:
        return "lv-verif"
    if "本刊推算" in level:
        return "lv-calc"
    if "第三方估算" in level:
        return "lv-est"
    return "lv-media"


def _temp_badge_class(temp: str) -> str:
    if "升温" in temp:
        return "tmp-hot"
    if "降温" in temp:
        return "tmp-cool"
    return "tmp-mix"


def _status_badge_class(status: str) -> str:
    if "警示" in status or "过热" in status:
        return "st-alert"
    if "观察" in status:
        return "st-watch"
    return "st-ok"


# ---------------------------------------------------------------------------
# HTML section builders
# ---------------------------------------------------------------------------

def _build_cover(issue: dict[str, Any], repo_root: Path) -> str:
    no = int(issue.get("no", 0))
    no_str = f"{no:02d}"
    date_label = issue.get("dateLabel", issue.get("day", ""))
    as_of = issue.get("asOf", "")
    theme = issue.get("theme", "")
    articles = issue.get("articles", [])

    # Find cover story article
    cover_art_article = next((a for a in articles if a.get("section") == "封面故事"), None)
    cover_title = cover_art_article["title"] if cover_art_article else theme
    cover_deck = _truncate(cover_art_article["deck"], 115) if cover_art_article and cover_art_article.get("deck") else ""

    # Pick up to 4 highlight articles (深度, 热点话题, 公司观察)
    highlights: list[dict[str, Any]] = []
    for sec in ("深度", "热点话题", "公司观察", "行业分析"):
        for a in articles:
            if a.get("section") == sec and a not in highlights:
                highlights.append(a)
                if len(highlights) >= 4:
                    break
        if len(highlights) >= 4:
            break

    debate = next((a for a in articles if a.get("section") == "辩论"), None)
    footer_left = f"辩论 · {debate['title']}" if debate else f"AI商业周刊 · 第 {no_str} 期"

    cover_art = issue.get("coverArt") or {}
    art_uri = _resolve_blob_uri(cover_art.get("url"), repo_root)
    art_credit = cover_art.get("credit", "插图：AI商业周刊")
    art_html = ""
    if art_uri:
        art_html = f"""
        <div class="cover-art-frame">
          <img src="{_esc(art_uri)}" alt="{_esc(cover_art.get('alt', ''))}">
          <div class="cover-art-credit">{_esc(art_credit)}</div>
        </div>"""

    def _cover_kicker(a: dict[str, Any]) -> str:
        sec = str(a.get("section", "")).strip()
        col = str(a.get("column", "")).strip()
        if not col or col == sec:
            return sec
        if sec and col.startswith(sec):
            return col
        return f"{sec} · {col}" if sec else col

    hl_html = "".join(
        f"""<div class="cover-hl">
          <span class="cover-hl-dot"></span>
          <div class="cover-hl-body">
            <div class="cover-hl-kicker">{_esc(_cover_kicker(a))}</div>
            <div class="cover-hl-title">{_esc(a.get('title', ''))}</div>
          </div>
        </div>"""
        for a in highlights
    )

    as_of_str = f" · 正文数据截至 {as_of}" if as_of else ""

    return f"""
    <section class="page-cover">
      <div class="cover-top-meta">
        <div class="cover-top-left">AI BUSINESS WEEKLY · 电子周刊</div>
        <div class="cover-top-right">{_esc(date_label)}{_esc(as_of_str)}</div>
      </div>
      <div class="cover-masthead">
        <div class="cover-brand">
          <div class="cover-logo"><span class="logo-ai">AI</span>商业周刊</div>
          <div class="cover-tagline">算力 · TOKEN · 资本 · 企业</div>
        </div>
        <div class="cover-issue-box">
          <div class="cover-no">No.{no_str}</div>
          <div class="cover-date">{_esc(date_label)}</div>
        </div>
      </div>
      {art_html}
      <div class="cover-story">
        <div class="cover-kicker">封面故事 · 本期主题：{_esc(theme)}</div>
        <h1 class="cover-title">{_esc(cover_title)}</h1>
        {f'<p class="cover-deck">{_esc(cover_deck)}</p>' if cover_deck else ''}
      </div>
      <div class="cover-bottom">
        <div class="cover-hl-grid">{hl_html}</div>
        <div class="cover-foot">
          <div>{_esc(footer_left)}</div>
          <div>第 {no_str} 期</div>
        </div>
      </div>
    </section>
    """


def _build_toc(issue: dict[str, Any], has_weekly: bool) -> str:
    articles = issue.get("articles", [])
    groups: list[tuple[str, list[tuple[int, str, str]]]] = []
    idx = 1

    front_items: list[tuple[int, str, str]] = [(idx, "卷首 · 主编的话", "")]
    idx += 1
    if has_weekly:
        front_items.append((idx, "一周行业纵览", ""))
        idx += 1
    groups.append(("卷首与纵览", front_items))

    sec_map: dict[str, list[tuple[int, str, str]]] = {}
    sec_order: list[str] = []
    for a in articles:
        sec = a.get("section", "其他")
        if sec not in sec_map:
            sec_map[sec] = []
            sec_order.append(sec)
        sec_map[sec].append((idx, a.get("title", ""), a.get("column", "")))
        idx += 1

    for sec in sec_order:
        groups.append((sec, sec_map[sec]))

    parts: list[str] = []
    for sec_name, items in groups:
        rows = "".join(
            f"""<div class="toc-item">
              <span class="toc-num">{num:02d}</span>
              <span class="toc-title">{_esc(title)}</span>
              {f'<span class="toc-col">{_esc(col)}</span>' if col else ''}
            </div>"""
            for num, title, col in items
        )
        parts.append(f'<div class="toc-group"><div class="toc-sec">{_esc(sec_name)}</div>{rows}</div>')

    return f"""
    <section class="page-toc">
      <h1 class="toc-heading">目录</h1>
      <div class="toc-cols">{''.join(parts)}</div>
    </section>
    """


def _build_front(issue: dict[str, Any]) -> str:
    front = issue.get("front")
    if not front:
        return ""
    byline = front.get("byline", "主编")
    title = front.get("title", "")
    paras = "".join(f"<p>{_esc(p)}</p>" for p in front.get("paras", []))
    figs = front.get("figures", [])
    fig_html = ""
    if figs:
        cards = []
        for f in figs:
            src = f.get("src") or {}
            src_lbl = src.get("label", "")
            cards.append(
                f"""<div class="front-fig">
                  <div class="front-fig-val">{_esc(f.get('value', ''))}<span class="front-fig-unit">{_esc(f.get('unit', ''))}</span></div>
                  <div class="front-fig-text">{_esc(f.get('text', ''))}</div>
                  {f'<div class="front-fig-src">{_esc(src_lbl)}</div>' if src_lbl else ''}
                </div>"""
            )
        fig_html = f'<div class="front-figs">{"".join(cards)}</div>'

    return f"""
    <section class="page-front">
      <div class="sec-banner">
        <span class="sec-banner-title">卷首</span>
        <span class="sec-banner-sub">{_esc(byline)}</span>
      </div>
      <h2 class="front-title">{_esc(title)}</h2>
      <div class="front-body">{paras}</div>
      {fig_html}
    </section>
    """


def _build_weekly(weekly: dict[str, Any] | None) -> str:
    if not weekly:
        return ""
    rng = weekly.get("range", "")
    overview = weekly.get("overview", [])
    markets = weekly.get("markets") or {}
    bubble = weekly.get("bubble") or {}

    ov_rows = ""
    for row in overview:
        temp = row.get("temp", "")
        tcls = _temp_badge_class(temp)
        ov_rows += f"""<tr>
          <td class="ov-seg">{_esc(row.get('seg', ''))}</td>
          <td class="ov-temp"><span class="pill {tcls}">{_esc(temp)}</span></td>
          <td class="ov-hl">{_esc(row.get('headline', ''))}</td>
          <td class="ov-rd">{_esc(row.get('reading', ''))}</td>
        </tr>"""

    mkt_html = ""
    stats = markets.get("stats", [])
    lines = markets.get("lines", [])
    if stats or lines:
        cards = "".join(
            f"""<div class="mkt-card">
              <div class="mkt-label">{_esc(s.get('label', ''))}</div>
              <div class="mkt-val">{_esc(s.get('value', ''))}<span class="mkt-unit">{_esc(s.get('unit', ''))}</span></div>
              <div class="mkt-sub">{_esc(s.get('sub', ''))}</div>
              <div class="mkt-meta">{_esc(s.get('date', ''))}{f' <span class="lv {_level_badge_class(s.get("level",""))}">{_esc(s.get("level",""))}</span>' if s.get('level') else ''}</div>
            </div>"""
            for s in stats
        )
        line_items = "".join(
            f'<p class="mkt-line"><strong>{_esc(ln.get("lab", ""))}：</strong>{_esc(ln.get("text", ""))}</p>'
            for ln in lines
        )
        mkt_html = f"""
        <div class="wk-sub">资本市场一周</div>
        <div class="mkt-grid">{cards}</div>
        <div class="mkt-lines">{line_items}</div>
        """

    bub_html = ""
    dims = bubble.get("dims", [])
    if dims:
        as_of = bubble.get("asOf", "")
        dim_cards = "".join(
            f"""<div class="bub-card">
              <div class="bub-head">
                <span class="bub-name">{_esc(d.get('name', ''))}</span>
                <span class="st-pill {_status_badge_class(d.get('status', ''))}">{_esc(d.get('status', ''))}</span>
              </div>
              <div class="bub-key">{_esc(d.get('key', ''))}</div>
              <div class="bub-text">{_esc(d.get('text', ''))}</div>
            </div>"""
            for d in dims
        )
        bub_html = f"""
        <div class="wk-sub">泡沫监测 {f'<span class="wk-asof">截至 {_esc(as_of)}</span>' if as_of else ''}</div>
        <div class="bub-grid">{dim_cards}</div>
        """

    return f"""
    <section class="page-weekly">
      <div class="sec-banner">
        <span class="sec-banner-title">一周行业纵览</span>
        <span class="sec-banner-sub">{_esc(rng)}</span>
      </div>
      <table class="ov-table"><tbody>{ov_rows}</tbody></table>
      {mkt_html}
      {bub_html}
    </section>
    """


def _render_figure(fig: dict[str, Any], repo_root: Path) -> str:
    uri = _resolve_blob_uri(fig.get("url"), repo_root)
    if not uri:
        return ""
    title = fig.get("title", "")
    caption = fig.get("caption", "")
    credit = fig.get("credit", "")
    cap_line = "  ".join(x for x in (caption, credit) if x)
    return f"""
    <figure class="art-figure">
      {f'<div class="fig-title">{_esc(title)}</div>' if title else ''}
      <div class="fig-img-wrap"><img src="{_esc(uri)}" alt="{_esc(fig.get('alt', ''))}"></div>
      {f'<figcaption class="fig-cap">{_esc(cap_line)}</figcaption>' if cap_line else ''}
    </figure>"""


def _render_block(b: dict[str, Any]) -> str:
    t = b.get("t", "p")
    if t == "p":
        return f'<p class="b-p">{_inline(b.get("text", ""))}</p>'
    if t == "h":
        return f'<h3 class="b-h">{_esc(b.get("text", ""))}</h3>'
    if t == "note":
        return f'<div class="b-note">{_inline(b.get("text", ""))}</div>'
    if t == "list":
        items = "".join(f"<li>{_inline(it)}</li>" for it in b.get("items", []))
        return f'<ul class="b-list">{items}</ul>'
    if t == "quote":
        by = b.get("by", "")
        return (
            f'<blockquote class="b-quote">'
            f'<div class="b-quote-text">{_inline(b.get("text", ""))}</div>'
            f'{f"<div class=b-quote-by>—— {_esc(by)}</div>" if by else ""}'
            f'</blockquote>'
        )
    if t == "ask":
        q_txt = str(b.get("q") or "").strip()
        a_txt = str(b.get("a") or "").strip()
        raw_txt = str(b.get("text") or "").strip()
        if q_txt or a_txt:
            return (
                f'<div class="b-ask">'
                f'<div class="b-ask-kicker">{_inline(q_txt) if q_txt else "核对"}</div>'
                f'<div class="b-ask-text">{_inline(a_txt or raw_txt)}</div>'
                f'</div>'
            )
        return (
            f'<div class="b-ask">'
            f'<div class="b-ask-kicker">讨论</div>'
            f'<div class="b-ask-text">{_inline(raw_txt)}</div>'
            f'</div>'
        )
    if t == "formula":
        note = b.get("note", "")
        return (
            f'<div class="b-formula">'
            f'<div class="b-formula-expr">{_esc(b.get("text", ""))}</div>'
            f'{f"<div class=b-formula-note>{_inline(note)}</div>" if note else ""}'
            f'</div>'
        )
    if t == "table":
        head = b.get("head", [])
        rows = b.get("rows", [])
        note = b.get("note", "")
        th = "".join(f"<th>{_esc(c)}</th>" for c in head)
        trs = "".join(
            "<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>"
            for r in rows
        )
        return (
            f'<div class="b-table-wrap">'
            f'<table class="b-table">'
            f'{f"<thead><tr>{th}</tr></thead>" if th else ""}'
            f'<tbody>{trs}</tbody>'
            f'</table>'
            f'{f"<div class=b-table-note>{_inline(note)}</div>" if note else ""}'
            f'</div>'
        )
    if t == "steps":
        items = ""
        for it in b.get("items", []):
            if isinstance(it, dict):
                items += (
                    f'<div class="b-step">'
                    f'<div class="b-step-name">{_esc(it.get("name", ""))}</div>'
                    f'<div class="b-step-note">{_inline(it.get("note", ""))}</div>'
                    f'</div>'
                )
            else:
                items += f'<div class="b-step"><div class="b-step-note">{_inline(it)}</div></div>'
        return f'<div class="b-steps">{items}</div>'
    return f'<p class="b-p">{_inline(b.get("text", ""))}</p>'


def _build_article(article: dict[str, Any], no_str: str, show_sec_banner: bool, repo_root: Path) -> str:
    sec = article.get("section", "")
    col = article.get("column", "")
    title = article.get("title", "")
    deck = article.get("deck", "")
    byline = article.get("byline", "")
    minutes = article.get("minutes")
    module = article.get("module", "")

    meta_parts = [x for x in (byline, f"阅读约 {minutes} 分钟" if minutes else "", module) if x]
    kicker = col if (col and sec and col.startswith(sec)) else (f"{sec} · {col}" if col and col != sec else sec)

    banner_html = ""
    if show_sec_banner:
        banner_html = f"""
        <div class="sec-banner sec-banner-article">
          <span class="sec-banner-title">{_esc(sec)}</span>
          <span class="sec-banner-sub">No.{no_str}</span>
        </div>"""

    art_html = ""
    if article.get("art"):
        art = article["art"]
        uri = _resolve_blob_uri(art.get("url"), repo_root)
        if uri:
            cap = "  ".join(x for x in (art.get("caption", ""), art.get("credit", "")) if x)
            art_html = f"""
            <figure class="lead-art">
              <div class="lead-art-wrap"><img src="{_esc(uri)}" alt="{_esc(art.get('alt', ''))}"></div>
              {f'<figcaption class="fig-cap">{_esc(cap)}</figcaption>' if cap else ''}
            </figure>"""

    # Place figures after matching block text (via fig["after"]), else at end
    figs = list(article.get("figures") or [])
    placed_figs: set[int] = set()
    body_chunks: list[str] = []
    for b in article.get("body", []):
        body_chunks.append(_render_block(b))
        btext = str(b.get("text", ""))
        for fi, fig in enumerate(figs):
            if fi in placed_figs:
                continue
            after = fig.get("after")
            if after and after in btext:
                body_chunks.append(_render_figure(fig, repo_root))
                placed_figs.add(fi)

    for fi, fig in enumerate(figs):
        if fi not in placed_figs:
            body_chunks.append(_render_figure(fig, repo_root))

    sources = article.get("sources") or []
    src_html = ""
    if sources:
        items = []
        for idx, s in enumerate(sources, 1):
            lvl = s.get("level", "")
            badge = f' <span class="lv {_level_badge_class(lvl)}">{_esc(lvl)}</span>' if lvl else ""
            url = str(s.get("url", "")).strip()
            lbl_esc = _esc(s.get("label", ""))
            if url and url.startswith("https://"):
                lbl_html = f'<a href="{_esc(url)}" style="color:inherit;text-decoration:none;">{lbl_esc}</a>'
                url_html = f'<div class="src-url"><a href="{_esc(url)}" style="color:inherit;text-decoration:none;">{_esc(url)}</a></div>'
            else:
                lbl_html = lbl_esc
                url_html = f'<div class="src-url">{_esc(url)}</div>' if url else ""
            items.append(
                f"""<div class="src-item">
                  <div class="src-lbl">{idx}. {lbl_html}{badge}</div>
                  {url_html}
                </div>"""
            )
        src_html = f"""
        <div class="art-sources">
          <div class="src-heading">来源</div>
          <div class="src-grid">{''.join(items)}</div>
        </div>"""

    return f"""
    <article class="article">
      {banner_html}
      <header class="art-header">
        <div class="art-kicker">{_esc(kicker)}</div>
        <h2 class="art-title">{_esc(title)}</h2>
        {f'<div class="art-deck">{_esc(deck)}</div>' if deck else ''}
        {f'<div class="art-meta">{_esc(" · ".join(meta_parts))}</div>' if meta_parts else ''}
      </header>
      {art_html}
      <div class="art-body">{''.join(body_chunks)}</div>
      {src_html}
    </article>
    """


def _build_colophon() -> str:
    return """
    <section class="page-colophon">
      <div class="sec-banner">
        <span class="sec-banner-title">关于本刊</span>
        <span class="sec-banner-sub"></span>
      </div>
      <div class="colophon-body">
        <p>AI商业周刊每周六上午出刊，网站每天早上更新每日简报。本刊关注 AI 产业链、Token 经济、资本回报和企业落地。</p>
        <p>证据等级：<strong>企业披露</strong>（公司公告、财报、官方声明）· <strong>第三方可核实</strong>（统计、交易所等可独立核对的数据）· <strong>第三方估算</strong>（分析师或机构估算）· <strong>本刊推算</strong>（本刊根据公开数据计算）· <strong>媒体转述</strong>（媒体报道、匿名信源）。</p>
        <p>本刊做产业与商业分析，不预测股价，不提供投资建议。涉及中美政策只写事实和对企业的影响。网页版与本 PDF 内容一致，更正见下一期「本周辟误」。</p>
      </div>
    </section>
    """


def _build_font_css(repo_root: Path) -> str:
    """Build @font-face declarations for bundled masthead & IBM Plex Mono fonts."""
    rules: list[str] = []
    mast = repo_root / "assets" / "mast-subset.woff2"
    if mast.exists():
        rules.append(
            f"@font-face {{ font-family: 'MastSerif'; src: url('{mast.resolve().as_uri()}') format('woff2'); font-weight: 700; font-style: normal; }}"
        )
    # Check for IBM Plex Mono in assets/fonts if present
    fonts_dir = repo_root / "assets" / "fonts"
    if fonts_dir.exists():
        fonts_css = fonts_dir / "fonts.css"
        if fonts_css.exists():
            raw = fonts_css.read_text("utf-8")
            # Rewrite relative url(fonts/...) to absolute file:// URIs
            base_uri = fonts_dir.resolve().as_uri()
            rewritten = re.sub(
                r"url\((['\"]?)fonts/([^)'\"]+)\1\)",
                lambda m: f"url('{base_uri}/{m.group(2)}')",
                raw,
            )
            rules.append(rewritten)
    return "\n".join(rules)


def build_html(
    issue_data: dict[str, Any],
    *,
    weekly_data: dict[str, Any] | None = None,
    repo_root: Path | str | None = None,
) -> str:
    """Generate the complete print-ready HTML document for an issue."""
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[3]
    no = int(issue_data.get("no", 0))
    no_str = f"{no:02d}"
    date_label = issue_data.get("dateLabel", issue_data.get("day", ""))

    font_css = _build_font_css(root)

    # Render articles with section banners on first article of each section
    art_htmls: list[str] = []
    prev_sec = None
    for a in issue_data.get("articles", []):
        sec = a.get("section", "")
        show_banner = sec != prev_sec
        prev_sec = sec
        art_htmls.append(_build_article(a, no_str, show_banner, root))

    css = f"""
    {font_css}

    @page {{
      size: A4 portrait;
      margin: 18mm 15mm 18mm 15mm;
      @top-left {{
        content: "AI商业周刊 · No.{no_str}";
        font-family: 'Noto Sans CJK SC', 'Noto Sans SC', sans-serif;
        font-size: 7.5pt;
        color: #64717a;
        vertical-align: bottom;
        padding-bottom: 4mm;
      }}
      @top-right {{
        content: "{_esc(date_label)}";
        font-family: 'Noto Sans CJK SC', 'Noto Sans SC', sans-serif;
        font-size: 7.5pt;
        color: #64717a;
        vertical-align: bottom;
        padding-bottom: 4mm;
      }}
      @bottom-right {{
        content: counter(page) " / " counter(pages);
        font-family: 'IBM Plex Mono', 'Noto Sans CJK SC', monospace;
        font-size: 7.5pt;
        color: #64717a;
        vertical-align: top;
        padding-top: 3mm;
      }}
    }}

    @page cover {{
      margin: 0;
      @top-left {{ content: none; }}
      @top-right {{ content: none; }}
      @bottom-right {{ content: none; }}
    }}

    * {{ box-sizing: border-box; }}
    mark {{
      background: #ffe875;
      color: inherit;
      padding: 0 0.6mm;
      border-radius: 0.4mm;
    }}
    html, body {{
      margin: 0;
      padding: 0;
      background: #ffffff;
      color: #182229;
      font-family: 'Noto Sans CJK SC', 'Noto Sans SC', 'PingFang SC', sans-serif;
      font-size: 9pt;
      line-height: 1.65;
      -webkit-print-color-adjust: exact;
      print-color-adjust: exact;
    }}

    /* --- COVER PAGE --- */
    .page-cover {{
      page: cover;
      width: 210mm;
      height: 297mm;
      background: #141d1a;
      color: #f4f7f5;
      padding: 13mm 16mm 12mm 16mm;
      display: flex;
      flex-direction: column;
      page-break-after: always;
      overflow: hidden;
    }}
    .cover-top-meta {{
      display: flex;
      justify-content: space-between;
      gap: 10mm;
      font-size: 7.5pt;
      color: #8f9e98;
      letter-spacing: 0.04em;
      padding-bottom: 3.5mm;
      border-bottom: 0.5pt solid #2a3732;
    }}
    .cover-top-right {{ text-align: right; }}
    .cover-masthead {{
      display: flex;
      justify-content: space-between;
      align-items: flex-end;
      margin-top: 5mm;
      margin-bottom: 5mm;
    }}
    .cover-logo {{
      font-family: 'MastSerif', 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 34pt;
      font-weight: 900;
      line-height: 1.05;
      letter-spacing: 0.02em;
      color: #f4f7f5;
    }}
    .logo-ai {{
      color: #34c08a;
      font-family: 'Noto Sans CJK SC', 'Noto Sans SC', sans-serif;
      font-weight: 800;
      margin-right: 1mm;
    }}
    .cover-tagline {{
      margin-top: 2mm;
      font-size: 8pt;
      color: #8f9e98;
      letter-spacing: 0.22em;
    }}
    .cover-issue-box {{ text-align: right; }}
    .cover-no {{
      font-family: 'IBM Plex Mono', 'Noto Sans CJK SC', monospace;
      font-size: 22pt;
      font-weight: 700;
      color: #f4f7f5;
      line-height: 1.1;
    }}
    .cover-date {{
      font-size: 8.5pt;
      color: #8f9e98;
      margin-top: 1.5mm;
    }}
    .cover-art-frame {{
      background: #ffffff;
      padding: 4mm 4mm 2.5mm 4mm;
      margin: 2mm 0 5mm 0;
    }}
    .cover-art-frame img {{
      display: block;
      width: 100%;
      height: 106mm;
      object-fit: contain;
    }}
    .cover-art-credit {{
      text-align: right;
      font-size: 6.5pt;
      color: #64717a;
      margin-top: 1mm;
    }}
    .cover-story {{
      margin-top: 1mm;
      flex: 1;
    }}
    .cover-kicker {{
      font-size: 8pt;
      color: #c9a24b;
      margin-bottom: 2.5mm;
      line-height: 1.4;
    }}
    .cover-title {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 22pt;
      font-weight: 900;
      line-height: 1.28;
      margin: 0 0 3.5mm 0;
      color: #ffffff;
    }}
    .cover-deck {{
      font-size: 9.2pt;
      line-height: 1.6;
      color: #c5d1cc;
      margin: 0;
    }}
    .cover-bottom {{
      margin-top: auto;
      padding-top: 4mm;
      border-top: 1pt solid #dce4e0;
    }}
    .cover-hl-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 3.5mm 8mm;
      margin-bottom: 4.5mm;
    }}
    .cover-hl {{
      display: flex;
      align-items: flex-start;
      gap: 2.5mm;
    }}
    .cover-hl-dot {{
      width: 2.4mm;
      height: 2.4mm;
      background: #34c08a;
      margin-top: 1.8mm;
      flex-shrink: 0;
    }}
    .cover-hl-kicker {{
      font-size: 7pt;
      color: #8f9e98;
      margin-bottom: 0.5mm;
    }}
    .cover-hl-title {{
      font-size: 9.5pt;
      font-weight: 700;
      color: #f4f7f5;
      line-height: 1.35;
    }}
    .cover-foot {{
      display: flex;
      justify-content: space-between;
      font-size: 7.5pt;
      color: #8f9e98;
      padding-top: 3mm;
      border-top: 0.5pt solid #2a3732;
    }}

    /* --- TOC --- */
    .page-toc {{
      page-break-after: always;
    }}
    .toc-heading {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 18pt;
      font-weight: 900;
      margin: 0 0 3mm 0;
      padding-bottom: 2.5mm;
      border-bottom: 1.5pt solid #121b22;
    }}
    .toc-cols {{
      column-count: 2;
      column-gap: 10mm;
      margin-top: 4mm;
    }}
    .toc-group {{
      break-inside: avoid;
      margin-bottom: 4.5mm;
    }}
    .toc-sec {{
      font-size: 9pt;
      font-weight: 700;
      color: #121b22;
      margin-bottom: 1.5mm;
    }}
    .toc-item {{
      display: flex;
      align-items: baseline;
      gap: 2.5mm;
      padding: 1.1mm 0;
      border-bottom: 0.4pt dotted #d2d9d3;
      font-size: 8.2pt;
      line-height: 1.45;
    }}
    .toc-num {{
      font-family: 'IBM Plex Mono', monospace;
      font-size: 7.5pt;
      color: #64717a;
      flex-shrink: 0;
      width: 5mm;
    }}
    .toc-title {{
      flex: 1;
      color: #182229;
    }}
    .toc-col {{
      font-size: 7pt;
      color: #7c8a92;
      flex-shrink: 0;
      text-align: right;
    }}

    /* --- SECTION BANNER --- */
    .sec-banner {{
      background: #141d1a;
      color: #ffffff;
      padding: 3.2mm 4.5mm;
      display: flex;
      justify-content: space-between;
      align-items: baseline;
      margin-bottom: 5mm;
      break-after: avoid;
    }}
    .sec-banner-title {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 13pt;
      font-weight: 700;
      letter-spacing: 0.04em;
    }}
    .sec-banner-sub {{
      font-size: 8pt;
      color: #9aa8a2;
    }}

    /* --- FRONT / EDITOR LETTER --- */
    .page-front {{
      page-break-after: always;
    }}
    .front-title {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 16pt;
      font-weight: 900;
      margin: 0 0 4.5mm 0;
      color: #121b22;
    }}
    .front-body p {{
      margin: 0 0 3mm 0;
      font-size: 9pt;
      line-height: 1.72;
      text-align: justify;
    }}
    .front-figs {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 4mm 8mm;
      margin-top: 6mm;
    }}
    .front-fig {{
      border-top: 1.5pt solid #121b22;
      padding-top: 2.5mm;
      break-inside: avoid;
    }}
    .front-fig-val {{
      font-family: 'IBM Plex Mono', 'Noto Serif CJK SC', serif;
      font-size: 16pt;
      font-weight: 800;
      color: #121b22;
      line-height: 1.2;
    }}
    .front-fig-unit {{
      font-size: 8.5pt;
      font-weight: 400;
      color: #36434c;
      margin-left: 1mm;
    }}
    .front-fig-text {{
      font-size: 8pt;
      color: #36434c;
      margin-top: 1mm;
      line-height: 1.5;
    }}
    .front-fig-src {{
      font-size: 6.8pt;
      color: #7c8a92;
      margin-top: 1mm;
    }}

    /* --- WEEKLY OVERVIEW --- */
    .page-weekly {{
      page-break-after: always;
    }}
    .ov-table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 7.8pt;
      line-height: 1.48;
      margin-bottom: 5mm;
    }}
    .ov-table td {{
      padding: 2mm 1.5mm;
      border-bottom: 0.5pt solid #e2e7e3;
      vertical-align: top;
    }}
    .ov-seg {{ width: 20%; font-weight: 700; color: #121b22; }}
    .ov-temp {{ width: 9%; }}
    .ov-hl {{ width: 47%; color: #182229; }}
    .ov-rd {{ width: 24%; color: #4c5a63; font-size: 7.4pt; }}

    .pill {{
      display: inline-block;
      padding: 0.4mm 1.6mm;
      border-radius: 1mm;
      font-size: 7pt;
      font-weight: 700;
    }}
    .tmp-mix {{ background: #f8eed4; color: #8c6514; }}
    .tmp-cool {{ background: #e1ebf2; color: #2b5c7e; }}
    .tmp-hot {{ background: #f7dfd9; color: #b0381f; }}

    .wk-sub {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 11.5pt;
      font-weight: 700;
      margin: 5mm 0 2.5mm 0;
      color: #121b22;
      break-after: avoid;
    }}
    .wk-asof {{
      font-family: 'Noto Sans CJK SC', sans-serif;
      font-size: 7.5pt;
      font-weight: 400;
      color: #7c8a92;
      margin-left: 2mm;
    }}
    .mkt-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 3.5mm;
      margin-bottom: 3mm;
    }}
    .mkt-card {{
      border-top: 1.2pt solid #121b22;
      padding-top: 2mm;
      break-inside: avoid;
    }}
    .mkt-label {{ font-size: 7.2pt; color: #36434c; margin-bottom: 1mm; }}
    .mkt-val {{
      font-family: 'IBM Plex Mono', 'Noto Serif CJK SC', serif;
      font-size: 13pt;
      font-weight: 800;
      color: #121b22;
      line-height: 1.2;
    }}
    .mkt-unit {{ font-size: 7.5pt; font-weight: 400; margin-left: 0.5mm; }}
    .mkt-sub {{ font-size: 7pt; color: #4c5a63; margin-top: 1mm; line-height: 1.4; }}
    .mkt-meta {{ font-size: 6.5pt; color: #7c8a92; margin-top: 1mm; }}
    .mkt-line {{ font-size: 8pt; margin: 1.2mm 0; line-height: 1.5; }}

    .bub-grid {{
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 3.5mm 7mm;
    }}
    .bub-card {{
      border-top: 0.6pt solid #d2d9d3;
      padding-top: 2mm;
      break-inside: avoid;
    }}
    .bub-head {{ display: flex; align-items: center; gap: 2mm; margin-bottom: 1mm; }}
    .bub-name {{ font-size: 9pt; font-weight: 700; color: #121b22; }}
    .st-pill {{
      font-size: 6.8pt;
      padding: 0.2mm 1.5mm;
      border-radius: 0.8mm;
      border: 0.6pt solid;
    }}
    .st-watch {{ color: #8c6514; border-color: #c9a24b; }}
    .st-alert {{ color: #b0381f; border-color: #b0381f; }}
    .st-ok {{ color: #0d6a54; border-color: #0d6a54; }}
    .bub-key {{ font-size: 8pt; font-weight: 700; color: #121b22; margin-bottom: 0.8mm; }}
    .bub-text {{ font-size: 7.5pt; color: #4c5a63; line-height: 1.45; }}

    /* --- ARTICLES --- */
    .article {{
      margin-bottom: 6mm;
      padding-bottom: 3mm;
    }}
    .article + .article {{
      break-before: page;
      page-break-before: always;
    }}
    .sec-banner-article {{
      margin-top: 0;
    }}
    .art-header {{
      margin-bottom: 4.5mm;
      padding-bottom: 3.2mm;
      border-bottom: 0.6pt solid #d2d9d3;
      break-inside: avoid;
      break-after: avoid;
      page-break-after: avoid;
    }}
    .art-kicker {{
      font-size: 7.8pt;
      font-weight: 700;
      color: #b0381f;
      letter-spacing: 0.03em;
      margin-bottom: 1.4mm;
    }}
    .art-title {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 16pt;
      font-weight: 900;
      line-height: 1.32;
      margin: 0 0 2.6mm 0;
      color: #121b22;
    }}
    .art-deck {{
      font-size: 8.8pt;
      line-height: 1.6;
      color: #2c3840;
      border-left: 2.2pt solid #b0381f;
      padding: 0.6mm 0 0.6mm 3.5mm;
      margin-bottom: 2.6mm;
    }}
    .art-meta {{
      font-size: 7.2pt;
      color: #7c8a92;
    }}
    .lead-art {{
      margin: 3mm 0 4.5mm 0;
      break-inside: avoid;
    }}
    .lead-art-wrap {{
      border: 0.6pt solid #d2d9d3;
      background: #f6f8f6;
      padding: 2mm;
    }}
    .lead-art-wrap img {{
      display: block;
      width: 100%;
      max-height: 92mm;
      object-fit: contain;
    }}

    /* 2-column body */
    .art-body {{
      column-count: 2;
      column-gap: 7.5mm;
      column-fill: balance;
    }}
    .b-p {{
      margin: 0 0 2.6mm 0;
      font-size: 8.6pt;
      line-height: 1.68;
      text-align: justify;
      orphans: 3;
      widows: 3;
    }}
    .b-h {{
      font-size: 9.6pt;
      font-weight: 700;
      color: #121b22;
      border-left: 2pt solid #0d6a54;
      padding-left: 2.2mm;
      margin: 4.2mm 0 1.8mm 0;
      break-inside: avoid;
      break-after: avoid;
      page-break-after: avoid;
    }}
    .b-note {{
      column-span: all;
      background: #f6f8f6;
      border: 0.6pt solid #d2d9d3;
      padding: 2.4mm 3.5mm;
      font-size: 7.6pt;
      color: #4c5a63;
      line-height: 1.55;
      margin: 0 0 3.5mm 0;
      break-inside: avoid;
    }}
    .b-list {{
      margin: 0 0 2.8mm 0;
      padding-left: 4.5mm;
      font-size: 8.5pt;
      line-height: 1.64;
      orphans: 3;
      widows: 3;
    }}
    .b-list li {{ margin-bottom: 1.5mm; text-align: justify; break-inside: avoid; }}
    .b-quote {{
      margin: 3mm 0;
      padding: 1mm 0 1mm 3.5mm;
      border-left: 2pt solid #0d6a54;
      break-inside: avoid;
    }}
    .b-quote-text {{
      font-family: 'Noto Serif CJK SC', 'Noto Serif SC', serif;
      font-size: 10pt;
      font-weight: 700;
      color: #121b22;
      line-height: 1.45;
    }}
    .b-quote-by {{
      font-size: 7.2pt;
      color: #64717a;
      margin-top: 1.2mm;
    }}
    .b-ask {{
      column-span: all;
      margin: 3.5mm 0;
      padding-top: 2.5mm;
      border-top: 0.8pt solid #d2d9d3;
      break-inside: avoid;
    }}
    .b-ask-kicker {{
      font-size: 7.5pt;
      font-weight: 700;
      color: #0d6a54;
      margin-bottom: 1mm;
    }}
    .b-ask-text {{
      font-size: 9.5pt;
      font-weight: 700;
      color: #121b22;
      line-height: 1.5;
    }}
    .b-formula {{
      column-span: all;
      background: #f6f8f6;
      border-left: 2pt solid #0d6a54;
      padding: 2.5mm 3.5mm;
      margin: 3mm 0;
      break-inside: avoid;
    }}
    .b-formula-expr {{
      font-family: 'IBM Plex Mono', 'Noto Serif CJK SC', serif;
      font-size: 9.2pt;
      font-weight: 700;
      color: #121b22;
    }}
    .b-formula-note {{
      font-size: 7.5pt;
      color: #4c5a63;
      margin-top: 1mm;
      line-height: 1.5;
    }}
    .b-table-wrap {{
      column-span: all;
      margin: 3.5mm 0;
      break-inside: avoid;
    }}
    .b-table {{
      width: 100%;
      border-collapse: collapse;
      table-layout: auto;
      font-size: 7.5pt;
      line-height: 1.48;
    }}
    .b-table th {{
      text-align: left;
      font-weight: 700;
      font-size: 7.2pt;
      color: #121b22;
      background: #f4f6f4;
      padding: 1.6mm 1.8mm;
      border-bottom: 1.2pt solid #121b22;
      white-space: nowrap;
      line-height: 1.35;
    }}
    .b-table td {{
      padding: 1.6mm 1.8mm;
      border-bottom: 0.5pt solid #dce2dd;
      vertical-align: top;
      text-wrap: pretty;
    }}
    .b-table-note {{
      font-size: 7pt;
      color: #64717a;
      margin-top: 1.5mm;
      line-height: 1.45;
    }}
    .b-steps {{
      column-span: all;
      margin: 3mm 0;
    }}
    .b-step {{
      border-left: 2pt solid #0d6a54;
      background: #f6f8f6;
      padding: 2mm 3mm;
      margin-bottom: 2mm;
      break-inside: avoid;
    }}
    .b-step-name {{ font-size: 8.6pt; font-weight: 700; color: #121b22; margin-bottom: 0.8mm; }}
    .b-step-note {{ font-size: 7.8pt; color: #36434c; line-height: 1.55; }}

    /* Embedded figures */
    .art-figure {{
      column-span: all;
      page-break-inside: avoid;
      margin: 4.5mm 0;
      padding: 2.5mm 3mm;
      background: #fbfcfb;
      border: 0.6pt solid #dde3de;
      border-radius: 0.8mm;
      break-inside: avoid;
    }}
    .fig-title {{
      font-size: 10.5pt;
      line-height: 1.35;
      overflow-wrap: anywhere;
      font-weight: 700;
      color: #121b22;
      margin-bottom: 1.5mm;
    }}
    .fig-img-wrap img {{
      display: block;
      width: 100%;
      max-height: 133mm;
      object-fit: contain;
    }}
    .fig-cap {{
      font-size: 8.5pt;
      overflow-wrap: anywhere;
      color: #384b51;
      margin-top: 1.4mm;
      line-height: 1.45;
    }}

    /* Sources */
    .art-sources {{
      margin-top: 5mm;
      padding-top: 2.8mm;
      border-top: 0.8pt solid #121b22;
    }}
    .src-heading {{
      font-size: 7.8pt;
      font-weight: 700;
      color: #121b22;
      margin-bottom: 2mm;
      break-after: avoid;
      page-break-after: avoid;
    }}
    .src-grid {{
      column-count: 2;
      column-gap: 6mm;
      font-size: 6.8pt;
      line-height: 1.45;
      color: #36434c;
      orphans: 3;
      widows: 3;
    }}
    .src-item {{
      margin-bottom: 1.6mm;
      break-inside: avoid;
    }}
    .src-url {{
      font-family: 'IBM Plex Mono', monospace;
      font-size: 6pt;
      color: #7c8a92;
      word-break: break-all;
      margin-top: 0.3mm;
    }}
    .lv {{
      display: inline-block;
      font-size: 6pt;
      padding: 0 1.2mm;
      border: 0.5pt solid;
      border-radius: 0.6mm;
      margin-left: 1mm;
      vertical-align: baseline;
    }}
    .lv-corp {{ color: #0d6a54; border-color: #0d6a54; }}
    .lv-verif {{ color: #4c5a63; border-color: #9aa6ad; }}
    .lv-est {{ color: #64717a; border-color: #b4bec4; }}
    .lv-calc {{ color: #8c6514; border-color: #c9a24b; }}
    .lv-media {{ color: #7c8a92; border-color: #c5ced3; }}

    /* Colophon */
    .page-colophon {{
      page-break-before: always;
    }}
    .colophon-body p {{
      font-size: 8.6pt;
      line-height: 1.75;
      color: #36434c;
      margin: 0 0 3mm 0;
    }}
    """

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <title>AI商业周刊 · No.{no_str}</title>
  <style>{css}</style>
</head>
<body>
  {_build_cover(issue_data, root)}
  {_build_toc(issue_data, has_weekly=weekly_data is not None)}
  {_build_front(issue_data)}
  {_build_weekly(weekly_data)}
  {''.join(art_htmls)}
  {_build_colophon()}
</body>
</html>
"""


def count_pdf_pages(pdf_path: Path) -> int:
    """Return page count of a PDF using pdfinfo, with binary fallback."""
    if shutil.which("pdfinfo"):
        res = subprocess.run(
            ["pdfinfo", str(pdf_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        m = re.search(r"^Pages:\s+(\d+)", res.stdout, re.MULTILINE)
        if m:
            return int(m.group(1))
    raw = pdf_path.read_bytes()
    return len(re.findall(rb"/Type\s*/Page\b", raw))


def render_issue_pdf(
    issue_json_path: Path | str,
    out_pdf_path: Path | str,
    *,
    weekly_json_path: Path | str | None = None,
    repo_root: Path | str | None = None,
    keep_html: Path | str | None = None,
    timeout: int = 180,
) -> dict[str, Any]:
    """Render an issue contentAsset JSON to PDF via headless Chrome.

    Returns dict with keys: path, pages, sizeBytes.
    """
    issue_path = Path(issue_json_path).resolve()
    out_pdf = Path(out_pdf_path).resolve()
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    root = Path(repo_root).resolve() if repo_root else Path(__file__).resolve().parents[3]

    issue_data = json.loads(issue_path.read_text("utf-8"))

    # Auto-discover data/weekly/<day>.json if not explicitly passed
    weekly_data = None
    if weekly_json_path:
        wp = Path(weekly_json_path).resolve()
        if wp.exists():
            weekly_data = json.loads(wp.read_text("utf-8"))
    else:
        day = issue_data.get("day")
        if day:
            auto_wp = root / "data" / "weekly" / f"{day}.json"
            if auto_wp.exists():
                weekly_data = json.loads(auto_wp.read_text("utf-8"))

    html_text = build_html(issue_data, weekly_data=weekly_data, repo_root=root)

    if keep_html:
        html_path = Path(keep_html).resolve()
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html_text, "utf-8")
        cleanup_html = False
    else:
        tf = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
        tf.write(html_text)
        tf.close()
        html_path = Path(tf.name)
        cleanup_html = True

    try:
        with tempfile.TemporaryDirectory(prefix="chrome-pdf-") as prof:
            cmd = [
                _chrome_bin(),
                *CHROME_PDF_FLAGS,
                f"--user-data-dir={prof}",
                f"--print-to-pdf={out_pdf}",
                html_path.as_uri(),
            ]
            subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout, check=True)
    finally:
        if cleanup_html and html_path.exists():
            html_path.unlink()

    pages = count_pdf_pages(out_pdf)
    size_bytes = out_pdf.stat().st_size
    return {"path": str(out_pdf), "pages": pages, "sizeBytes": size_bytes}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render AI商业周刊 issue JSON to PDF via headless Chrome")
    parser.add_argument("issue_json", help="Path to issue contentAsset JSON")
    parser.add_argument("out_pdf", help="Output PDF path")
    parser.add_argument("--weekly", help="Optional path to data/weekly/<day>.json (auto-detected if omitted)")
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[3]), help="Repo root")
    parser.add_argument("--keep-html", help="Optional path to save intermediate HTML")
    args = parser.parse_args(argv)

    res = render_issue_pdf(
        args.issue_json,
        args.out_pdf,
        weekly_json_path=args.weekly,
        repo_root=args.repo,
        keep_html=args.keep_html,
    )
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
