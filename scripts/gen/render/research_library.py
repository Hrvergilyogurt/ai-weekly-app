#!/usr/bin/env python3
"""Render zero-CDN interactive HTML research library dashboard from data/reports/cb_pitchbook.json."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SRC = ROOT / "data" / "reports" / "cb_pitchbook.json"
DEFAULT_OUT = ROOT / "assets" / "research-library" / "index.html"


def _safe_script_json(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("</", "<\\/")
        .replace("<!--", "<\\!--")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>机构研报资料库 · CB Insights &amp; PitchBook｜AI商业周刊</title>
<style>
  :root {
    --bg: #f5f6f3;
    --surface: #ffffff;
    --ink: #111827;
    --muted: #52606d;
    --line: #d9dee4;
    --accent: #1b365d;
    --accent-soft: #e8eef6;
    --cbi: #0f5257;
    --cbi-soft: #e4f1f2;
    --pb: #6b3b1e;
    --pb-soft: #f6ede6;
    --pool: #166534;
    --pool-soft: #e6f4ea;
    --radius: 10px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font: 14px/1.6 -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
  }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 24px 20px 64px; }
  header.masthead {
    border-bottom: 2px solid var(--accent);
    padding-bottom: 16px;
    margin-bottom: 20px;
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
  }
  .kicker { font-size: 12px; letter-spacing: 0.08em; color: var(--accent); font-weight: 700; text-transform: uppercase; }
  h1 { margin: 4px 0 6px; font-size: 26px; line-height: 1.25; color: var(--ink); font-family: Georgia, "Songti SC", "Noto Serif SC", serif; }
  .subtitle { margin: 0; color: var(--muted); font-size: 13px; max-width: 720px; }
  .nav-links { display: flex; gap: 10px; flex-wrap: wrap; font-size: 13px; }
  .nav-links a {
    color: var(--accent);
    text-decoration: none;
    border: 1px solid var(--line);
    background: var(--surface);
    padding: 5px 12px;
    border-radius: 999px;
    font-weight: 500;
  }
  .nav-links a:hover { background: var(--accent-soft); border-color: var(--accent); }
  .kpis {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 12px;
    margin-bottom: 18px;
  }
  .kpi {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 14px 16px;
  }
  .kpi .label { font-size: 12px; color: var(--muted); margin-bottom: 4px; }
  .kpi .val { font-size: 26px; font-weight: 700; color: var(--accent); line-height: 1.15; }
  .kpi .sub { font-size: 12px; color: var(--muted); margin-top: 4px; }
  .controls {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 14px 16px;
    margin-bottom: 18px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .ctrl-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .btn {
    border: 1px solid var(--line);
    background: var(--bg);
    color: var(--ink);
    padding: 5px 11px;
    border-radius: 999px;
    cursor: pointer;
    font-size: 12px;
    font-weight: 500;
  }
  .btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  .ctrl-label { font-size: 12px; color: var(--muted); margin-right: 4px; font-weight: 600; }
  input[type="search"], select {
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--ink);
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 13px;
  }
  input[type="search"] { flex: 1; min-width: 220px; }
  .meta-bar { display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px; font-size: 12px; color: var(--muted); }
  .grid { display: grid; grid-template-columns: 1fr; gap: 14px; }
  .card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-left: 4px solid var(--accent);
    border-radius: var(--radius);
    padding: 16px 18px;
  }
  .card.src-cbi { border-left-color: var(--cbi); }
  .card.src-pb { border-left-color: var(--pb); }
  .badges { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 8px; font-size: 12px; }
  .badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 4px;
    font-weight: 600;
    font-size: 11px;
    background: var(--accent-soft);
    color: var(--accent);
  }
  .badge.cbi { background: var(--cbi-soft); color: var(--cbi); }
  .badge.pb { background: var(--pb-soft); color: var(--pb); }
  .badge.pool { background: var(--pool-soft); color: var(--pool); }
  .badge.muted { background: #eef1f4; color: var(--muted); font-weight: 500; }
  .card h2 { margin: 2px 0 3px; font-size: 18px; line-height: 1.35; }
  .title-en { margin: 0 0 8px; font-size: 12px; color: var(--muted); font-style: italic; }
  .summary { margin: 0 0 10px; font-size: 13.5px; color: #1f2937; }
  .metrics { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 10px; }
  .metric-chip {
    background: #f8fafc;
    border: 1px solid var(--line);
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
  }
  .metric-chip strong { color: var(--accent); }
  .metric-chip span.scope { color: var(--muted); font-size: 11px; }
  .sub-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 12px;
    font-size: 12px;
    color: var(--muted);
    border-top: 1px dashed var(--line);
    padding-top: 10px;
    margin-top: 8px;
  }
  .angle {
    background: #fafbf9;
    border: 1px solid #e5e7eb;
    border-radius: 6px;
    padding: 8px 10px;
    font-size: 12.5px;
    color: #374151;
    margin-bottom: 8px;
  }
  .note-box {
    background: #fffbeb;
    border: 1px solid #fde68a;
    border-radius: 6px;
    padding: 6px 10px;
    font-size: 12px;
    color: #78350f;
    margin-bottom: 8px;
  }
  .unicorns-line { font-size: 12px; color: var(--muted); margin-bottom: 8px; }
  .unicorns-line span.u-chip {
    display: inline-block;
    background: #f1f5f9;
    color: #334155;
    padding: 1px 6px;
    border-radius: 4px;
    margin: 2px 4px 2px 0;
    font-size: 11.5px;
  }
  .card-link {
    margin-left: auto;
    color: var(--accent);
    font-weight: 600;
    text-decoration: none;
    white-space: nowrap;
  }
  .card-link:hover { text-decoration: underline; }
  .empty { text-align: center; color: var(--muted); padding: 48px 16px; background: var(--surface); border: 1px dashed var(--line); border-radius: var(--radius); }
  footer { margin-top: 32px; border-top: 1px solid var(--line); padding-top: 14px; font-size: 12px; color: var(--muted); }
  @media (max-width: 640px) {
    h1 { font-size: 21px; }
    .card { padding: 14px; }
    .card-link { margin-left: 0; }
  }
</style>
</head>
<body>
<div class="wrap">
  <header class="masthead">
    <div>
      <div class="kicker">AI Business Weekly · Research Library</div>
      <h1>机构研报资料库：CB Insights &amp; PitchBook</h1>
      <p class="subtitle">持续追踪全球 AI 产业生态与 AI 独角兽权威公开报告落地页，严格区分公开摘要与机构订阅墙内容，按周三 08:30 / 周日 20:30（北京时间）例行更新并联动选题库与独角兽名录。</p>
    </div>
    <nav class="nav-links">
      <a href="../">← 返回《AI商业周刊》主站</a>
      <a href="../compute-tracker/">算力投资观察看板</a>
      <a href="../#special/vc-ai-reports-tracker">站内口径对照专题</a>
    </nav>
  </header>

  <section class="kpis" id="kpiRow"></section>

  <section class="controls">
    <div class="ctrl-row">
      <span class="ctrl-label">机构</span>
      <div id="srcFilters" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
      <span class="ctrl-label" style="margin-left:10px;">类型</span>
      <select id="typeFilter"></select>
      <label style="font-size:12px;color:var(--muted);display:flex;align-items:center;gap:4px;margin-left:auto;cursor:pointer;">
        <input type="checkbox" id="poolOnly"> 仅看已入选题池
      </label>
    </div>
    <div class="ctrl-row">
      <span class="ctrl-label">主题</span>
      <div id="catFilters" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
    </div>
    <div class="ctrl-row">
      <input type="search" id="searchBox" placeholder="检索报告标题、中文摘要、量化指标或独角兽公司（如 Databricks、SpaceX、DeepSeek）...">
    </div>
  </section>

  <div class="meta-bar">
    <span id="resultCount"></span>
    <span id="asOfLabel"></span>
  </div>

  <main class="grid" id="cards"></main>

  <footer id="libFooter"></footer>
</div>

<script>
const LIB = __LIBRARY_DATA__;
const state = { src: "ALL", cat: "ALL", type: "ALL", poolOnly: false, q: "" };

function esc(v) {
  return String(v == null ? "" : v)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderKPIs() {
  const rs = LIB.reports || [];
  const cbi = rs.filter(r => r.source === "CB Insights").length;
  const pb = rs.filter(r => r.source === "PitchBook").length;
  const pooled = rs.filter(r => r.topic_status === "已入选题池" || r.topic_status === "已成稿").length;
  const refDate = new Date((LIB.asOf || "2026-12-25") + "T00:00:00Z");
  const recent = rs.filter(r => {
    const pd = new Date((r.published_date || "") + "T00:00:00Z");
    return !isNaN(pd) && (refDate - pd) / 86400000 <= 30;
  }).length;
  document.getElementById("kpiRow").innerHTML = [
    { label: "收录报告总数", val: rs.length, sub: "2026 年持续滚动归档" },
    { label: "CB Insights", val: cbi, sub: "季报 / AI 100 / 独角兽与垂直指数" },
    { label: "PitchBook", val: pb, sub: "AI 报告 / 全球独角兽追踪 / 赛道札记" },
    { label: "近 30 天上新 / 已入选题池", val: recent + " / " + pooled, sub: "高分报告自动同步 TOPIC_POOL.md" }
  ].map(k => `<div class="kpi"><div class="label">${esc(k.label)}</div><div class="val">${esc(k.val)}</div><div class="sub">${esc(k.sub)}</div></div>`).join("");
  document.getElementById("asOfLabel").textContent = "数据截点：" + (LIB.asOf || "") + "｜最近更新：" + (LIB.updatedAt || "").replace("T", " ").slice(0, 16) + " UTC+8";
}

function renderFilters() {
  const srcBtns = ["ALL", "CB Insights", "PitchBook"];
  document.getElementById("srcFilters").innerHTML = srcBtns.map(s =>
    `<button type="button" class="btn ${state.src === s ? "active" : ""}" data-src="${esc(s)}">${s === "ALL" ? "全部机构" : esc(s)}</button>`
  ).join("");
  document.querySelectorAll("[data-src]").forEach(el => {
    el.addEventListener("click", () => { state.src = el.dataset.src; renderFilters(); renderCards(); });
  });

  const cats = ["ALL", ...new Set((LIB.reports || []).flatMap(r => r.categories || []))];
  document.getElementById("catFilters").innerHTML = cats.map(c =>
    `<button type="button" class="btn ${state.cat === c ? "active" : ""}" data-cat="${esc(c)}">${c === "ALL" ? "全部主题" : esc(c)}</button>`
  ).join("");
  document.querySelectorAll("[data-cat]").forEach(el => {
    el.addEventListener("click", () => { state.cat = el.dataset.cat; renderFilters(); renderCards(); });
  });

  const types = ["ALL", ...new Set((LIB.reports || []).map(r => r.report_type).filter(Boolean))];
  const sel = document.getElementById("typeFilter");
  if (!sel.options.length) {
    sel.innerHTML = types.map(t => `<option value="${esc(t)}">${t === "ALL" ? "全部类型" : esc(t)}</option>`).join("");
  }
}

function matches(r) {
  if (state.src !== "ALL" && r.source !== state.src) return false;
  if (state.cat !== "ALL" && !(r.categories || []).includes(state.cat)) return false;
  if (state.type !== "ALL" && r.report_type !== state.type) return false;
  if (state.poolOnly && r.topic_status !== "已入选题池" && r.topic_status !== "已成稿") return false;
  if (state.q) {
    const hay = [
      r.title, r.title_cn, r.summary, r.proposed_angle, r.source, r.report_type, r.status_note,
      ...(r.categories || []),
      ...(r.unicorns_mentioned || []),
      ...(r.course_modules || []),
      ...(r.key_metrics || []).map(m => (m.metric || "") + " " + (m.value || "") + " " + (m.scope || ""))
    ].join(" ").toLowerCase();
    if (!hay.includes(state.q)) return false;
  }
  return true;
}

function renderCards() {
  const list = (LIB.reports || []).slice().sort((a, b) => (b.published_date || "").localeCompare(a.published_date || "")).filter(matches);
  document.getElementById("resultCount").textContent = "当前展示 " + list.length + " / " + (LIB.reports || []).length + " 份报告";
  const root = document.getElementById("cards");
  if (!list.length) {
    root.innerHTML = `<div class="empty">没有符合当前筛选条件的报告，请调整筛选项或关键词。</div>`;
    return;
  }
  root.innerHTML = list.map(r => {
    const isCbi = r.source === "CB Insights";
    const poolBadge = (r.topic_status === "已入选题池" || r.topic_status === "已成稿")
      ? `<span class="badge pool">${esc(r.topic_status)}${r.topic_pool_id ? " " + esc(r.topic_pool_id) : ""}</span>`
      : `<span class="badge muted">${esc(r.topic_status || "仅存档")}</span>`;
    const metricsHtml = (r.key_metrics || []).length
      ? `<div class="metrics">${r.key_metrics.map(m => `<div class="metric-chip"><strong>${esc(m.value)}</strong> ${esc(m.metric)} <span class="scope">（${esc(m.period)}｜${esc(m.scope)}）</span></div>`).join("")}</div>`
      : "";
    const unicornsHtml = (r.unicorns_mentioned || []).length
      ? `<div class="unicorns-line">提及重点公司 / 独角兽：${r.unicorns_mentioned.map(u => `<span class="u-chip">${esc(u)}</span>`).join("")}</div>`
      : "";
    const noteHtml = r.status_note ? `<div class="note-box">口径提醒：${esc(r.status_note)}</div>` : "";
    const angleHtml = r.proposed_angle ? `<div class="angle"><strong>周刊切入点：</strong>${esc(r.proposed_angle)}</div>` : "";
    const mods = (r.course_modules || []).join("；");
    return `<article class="card ${isCbi ? "src-cbi" : "src-pb"}">
      <div class="badges">
        <span class="badge ${isCbi ? "cbi" : "pb"}">${esc(r.source)}</span>
        <span class="badge muted">${esc(r.published_date)}</span>
        <span class="badge muted">${esc(r.report_type)}</span>
        <span class="badge muted">${esc(r.access_tier)}</span>
        <span class="badge muted">${esc(r.evidence_level)}</span>
        ${poolBadge}
        <span class="badge muted">价值 ${esc(r.editorial_score)}/5</span>
      </div>
      <h2>${esc(r.title_cn)}</h2>
      <p class="title-en">${esc(r.title)}</p>
      <p class="summary">${esc(r.summary)}</p>
      ${noteHtml}
      ${metricsHtml}
      ${unicornsHtml}
      ${angleHtml}
      <div class="sub-meta">
        <span>主题：${esc((r.categories || []).join(" / "))}</span>
        ${mods ? `<span>课程模块：${esc(mods)}</span>` : ""}
        <a class="card-link" href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">查看机构原文 →</a>
      </div>
    </article>`;
  }).join("");
}

function renderFooter() {
  const note = LIB.note || "";
  document.getElementById("libFooter").innerHTML = `${esc(note)}｜合规边界：本资料库仅收录公开落地页摘要、披露口径与原文链接，不绕过机构订阅墙；引用任何完整报告细节须以订阅原件或一手披露为准。`;
}

document.getElementById("typeFilter").addEventListener("change", e => { state.type = e.target.value; renderCards(); });
document.getElementById("poolOnly").addEventListener("change", e => { state.poolOnly = e.target.checked; renderCards(); });
document.getElementById("searchBox").addEventListener("input", e => { state.q = e.target.value.trim().toLowerCase(); renderCards(); });

renderKPIs();
renderFilters();
renderCards();
renderFooter();
</script>
</body>
</html>
"""


def render_research_library(
    src_path: Path | None = None,
    out_path: Path | None = None,
    data: dict[str, Any] | None = None,
) -> Path:
    """Render static HTML research library dashboard and return the output path."""
    if data is None:
        src = src_path or DEFAULT_SRC
        data = json.loads(src.read_text("utf-8"))
    out = out_path or DEFAULT_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    html = HTML_TEMPLATE.replace("__LIBRARY_DATA__", _safe_script_json(data))
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    p = render_research_library()
    print(f"Rendered {p} ({p.stat().st_size:,} bytes)")
