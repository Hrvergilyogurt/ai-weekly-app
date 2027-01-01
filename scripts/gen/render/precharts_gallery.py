#!/usr/bin/env python3
"""Render zero-CDN interactive HTML gallery for Friday precharts (data/plans/*.charts.json).

Supports two modes:
- inline_svgs=False (default, GitHub Pages mode): links to `../_blob/<id>.svg` and GitHub blob pages.
- inline_svgs=True (standalone artifact mode): embeds each SVG as a UTF-8 base64 data URI.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
PLANS_DIR = ROOT / "data" / "plans"
BLOB_DIR = ROOT / "assets" / "blob"
DEFAULT_OUT = ROOT / "assets" / "precharts" / "index.html"
REPO_SLUG = "Hrvergilyogurt/ai-weekly-app"


def _safe_script_json(obj: Any) -> str:
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"))
    return (
        raw.replace("</", "<\\/")
        .replace("<!--", "<\\!--")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _blob_id_from_url(url: str) -> str:
    s = str(url or "").strip()
    if "/_blob/" in s:
        return s.split("/_blob/", 1)[1].split("?", 1)[0].split("#", 1)[0].removesuffix(".svg")
    return ""


def _enrich_pack(pack: dict[str, Any], *, inline_svgs: bool, blob_dir: Path) -> dict[str, Any]:
    charts_out: list[dict[str, Any]] = []
    for idx, c in enumerate(pack.get("charts") or [], 1):
        if not isinstance(c, dict):
            continue
        bid = _blob_id_from_url(str(c.get("url") or ""))
        svg_path = blob_dir / f"{bid}.svg" if bid else None
        gh_url = f"https://github.com/{REPO_SLUG}/blob/main/assets/blob/{bid}.svg" if bid and not inline_svgs else ""
        if inline_svgs and svg_path and svg_path.is_file():
            b64 = base64.b64encode(svg_path.read_bytes()).decode("ascii")
            img_src = f"data:image/svg+xml;base64,{b64}"
        elif bid:
            img_src = f"../_blob/{bid}.svg"
        else:
            img_src = ""
        charts_out.append(
            {
                "idx": idx,
                "articleNo": c.get("articleNo"),
                "articleTitle": str(c.get("articleTitle") or ""),
                "evidenceStatus": str(c.get("evidenceStatus") or ""),
                "sources": [{"label": str(r.get("label") or ""), "url": str(r["url"])} for r in (c.get("sources") or []) if isinstance(r, dict) and str(r.get("url") or "").startswith("https://")],
                "section": str(c.get("section") or ""),
                "type": str(c.get("type") or ""),
                "title": str(c.get("title") or f"图 {idx}"),
                "caption": str(c.get("caption") or ""),
                "alt": str(c.get("alt") or c.get("title") or ""),
                "verify": str(c.get("verify") or ""),
                "file": str(c.get("file") or ""),
                "blobId": bid,
                "src": img_src,
                "ghUrl": gh_url,
            }
        )
    return {
        "issueDay": str(pack.get("issueDay") or ""),
        "generatedAt": str(pack.get("generatedAt") or ""),
        "total": len(charts_out),
        "weekDchartsCount": int(pack.get("weekDchartsCount") or 0),
        "charts": charts_out,
    }


HTML_TEMPLATE = """<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>周五预制图画廊｜AI商业周刊</title>
<style>
  :root {
    --bg: #f5f6f3;
    --surface: #ffffff;
    --ink: #111827;
    --muted: #52606d;
    --line: #d9dee4;
    --accent: #1b365d;
    --accent-soft: #e8eef6;
    --ok: #166534;
    --ok-soft: #e6f4ea;
    --radius: 10px;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    background: var(--bg);
    color: var(--ink);
    font: 14px/1.55 -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans SC", "Microsoft YaHei", sans-serif;
  }
  .wrap { max-width: 1320px; margin: 0 auto; padding: 24px 20px 64px; }
  header.masthead {
    border-bottom: 2px solid var(--accent);
    padding-bottom: 16px;
    margin-bottom: 18px;
    display: flex;
    flex-wrap: wrap;
    align-items: flex-end;
    justify-content: space-between;
    gap: 12px;
  }
  .kicker { font-size: 12px; letter-spacing: 0.08em; color: var(--accent); font-weight: 700; text-transform: uppercase; }
  h1 { margin: 4px 0 6px; font-size: 26px; line-height: 1.25; font-family: Georgia, "Songti SC", "Noto Serif SC", serif; }
  .subtitle { margin: 0; color: var(--muted); font-size: 13px; max-width: 720px; }
  .nav-links { display: flex; gap: 8px; flex-wrap: wrap; font-size: 12.5px; }
  .nav-links a {
    color: var(--accent);
    text-decoration: none;
    border: 1px solid var(--line);
    background: var(--surface);
    padding: 5px 11px;
    border-radius: 999px;
    font-weight: 500;
  }
  .nav-links a:hover { background: var(--accent-soft); border-color: var(--accent); }
  .controls {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 14px 16px;
    margin-bottom: 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .ctrl-row { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  .ctrl-label { font-size: 12px; color: var(--muted); font-weight: 600; margin-right: 2px; }
  .btn {
    border: 1px solid var(--line);
    background: var(--bg);
    color: var(--ink);
    padding: 4px 10px;
    border-radius: 999px;
    cursor: pointer;
    font-size: 12px;
    font-weight: 500;
  }
  .btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }
  input[type="search"], select {
    border: 1px solid var(--line);
    background: var(--surface);
    color: var(--ink);
    border-radius: 6px;
    padding: 5px 10px;
    font-size: 13px;
  }
  input[type="search"] { flex: 1; min-width: 220px; }
  .meta-bar { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px; margin-bottom: 12px; font-size: 12.5px; color: var(--muted); }
  .grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; }
  .grid.single { grid-template-columns: 1fr; }
  .card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: var(--radius);
    padding: 14px 16px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }
  .card-head { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; font-size: 12px; }
  .badge {
    display: inline-block;
    padding: 2px 7px;
    border-radius: 4px;
    font-size: 11px;
    font-weight: 600;
    background: var(--accent-soft);
    color: var(--accent);
  }
  .badge.muted { background: #eef1f4; color: var(--muted); font-weight: 500; }
  .badge.ok { background: var(--ok-soft); color: var(--ok); font-weight: 500; }
  .card h2 { margin: 0; font-size: 15.5px; line-height: 1.35; }
  .img-box {
    background: #fbfcfb;
    border: 1px solid #e6eaee;
    border-radius: 8px;
    padding: 8px;
    cursor: zoom-in;
    overflow: hidden;
  }
  .img-box img { display: block; width: 100%; height: auto; }
  .caption { margin: 0; font-size: 12.5px; color: #374151; }
  .card-foot { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between; font-size: 12px; color: var(--muted); border-top: 1px dashed var(--line); padding-top: 8px; margin-top: auto; }
  .card-foot a { color: var(--accent); text-decoration: none; font-weight: 600; }
  .card-foot a:hover { text-decoration: underline; }
  .empty { grid-column: 1 / -1; text-align: center; color: var(--muted); padding: 48px 16px; background: var(--surface); border: 1px dashed var(--line); border-radius: var(--radius); }
  .modal {
    position: fixed; inset: 0; background: rgba(17, 24, 39, 0.78);
    display: none; align-items: center; justify-content: center;
    padding: 20px; z-index: 1000;
  }
  .modal.open { display: flex; }
  .modal-inner {
    background: #fff; border-radius: 12px; max-width: 1120px; width: 100%;
    max-height: 92vh; overflow: auto; padding: 18px 20px; position: relative;
  }
  .modal-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 12px; }
  .modal-close { border: 1px solid var(--line); background: var(--bg); color: var(--ink); border-radius: 6px; padding: 4px 10px; cursor: pointer; font-size: 13px; font-weight: 600; }
  .modal-inner img { width: 100%; height: auto; display: block; border: 1px solid #e6eaee; border-radius: 8px; }
  @media (max-width: 860px) { .grid { grid-template-columns: 1fr; } }
</style>
</head>
<body>
<div class="wrap">
  <header class="masthead">
    <div>
      <div class="kicker">AI Business Weekly · Friday Precharts Gallery</div>
      <h1 id="pageTitle">周五预制图总览画廊</h1>
      <p class="subtitle">一页预览周六正刊全部 SVG 预制配图，点击任意图表可放大审校文字、数值、单位与版式；支持按期次、栏目、图型与关键词筛选。</p>
    </div>
    <nav class="nav-links" id="topNav">
      <a href="../">← 返回主站</a>
      <a href="../compute-tracker/">算力看板</a>
      <a href="../research-library/">研报资料库</a>
    </nav>
  </header>

  <section class="controls">
    <div class="ctrl-row">
      <span class="ctrl-label">期次</span>
      <select id="packSelect"></select>
      <span class="ctrl-label" style="margin-left:8px;">图型</span>
      <select id="typeSelect"></select>
      <span class="ctrl-label" style="margin-left:8px;">排版</span>
      <button type="button" class="btn active" id="btnTwoCol">双栏</button>
      <button type="button" class="btn" id="btnOneCol">单栏大图</button>
      <input type="search" id="searchBox" placeholder="搜索标题、图注、栏目或文件编号...">
    </div>
    <div class="ctrl-row">
      <span class="ctrl-label">栏目</span>
      <div id="secFilters" style="display:flex;gap:6px;flex-wrap:wrap;"></div>
    </div>
  </section>

  <div class="meta-bar">
    <span id="metaLeft"></span>
    <span id="metaRight"></span>
  </div>

  <main class="grid" id="grid"></main>
</div>

<div class="modal" id="zoomModal" role="dialog" aria-modal="true">
  <div class="modal-inner">
    <div class="modal-head">
      <div>
        <div id="mMeta" style="font-size:12px;color:var(--muted);"></div>
        <h2 id="mTitle" style="margin:4px 0 0;font-size:18px;"></h2>
      </div>
      <button type="button" class="modal-close" id="mClose">关闭 ×</button>
    </div>
    <img id="mImg" alt="">
    <p id="mCap" style="font-size:13px;color:#374151;margin:10px 0 6px;"></p>
    <div id="mLinks" style="font-size:12px;"></div>
  </div>
</div>

<script>
const GALLERY = __GALLERY_DATA__;
const state = { packIdx: 0, sec: "ALL", type: "ALL", q: "", single: false };

function esc(v) {
  return String(v == null ? "" : v)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function curPack() { return (GALLERY.packs || [])[state.packIdx] || { issueDay: "", generatedAt: "", total: 0, weekDchartsCount: 0, charts: [] }; }

function renderPackSelect() {
  const sel = document.getElementById("packSelect");
  sel.innerHTML = (GALLERY.packs || []).map((p, i) =>
    `<option value="${i}">${esc(p.issueDay)} 发刊（${esc(p.total)} 张）</option>`
  ).join("");
  sel.value = String(state.packIdx);
  if (GALLERY.standalone) {
    document.getElementById("topNav").innerHTML =
      '<a href="https://hrvergilyogurt.github.io/ai-weekly-app/" target="_blank" rel="noopener">主站 ↗</a>' +
      '<a href="https://hrvergilyogurt.github.io/ai-weekly-app/precharts/" target="_blank" rel="noopener">在线画廊 ↗</a>';
  }
}

function renderFilters() {
  const p = curPack();
  const secs = ["ALL", ...new Set((p.charts || []).map(c => c.section).filter(Boolean))];
  document.getElementById("secFilters").innerHTML = secs.map(s =>
    `<button type="button" class="btn ${state.sec === s ? "active" : ""}" data-sec="${esc(s)}">${s === "ALL" ? "全部栏目" : esc(s)}</button>`
  ).join("");
  document.querySelectorAll("[data-sec]").forEach(el => {
    el.addEventListener("click", () => { state.sec = el.dataset.sec; renderFilters(); renderGrid(); });
  });

  const types = ["ALL", ...new Set((p.charts || []).map(c => c.type).filter(Boolean))];
  const tSel = document.getElementById("typeSelect");
  tSel.innerHTML = types.map(t => `<option value="${esc(t)}">${t === "ALL" ? "全部图型" : esc(t)}</option>`).join("");
  tSel.value = types.includes(state.type) ? state.type : "ALL";
  state.type = tSel.value;
}

function renderGrid() {
  const p = curPack();
  document.getElementById("pageTitle").textContent = "周五预制图总览画廊 · " + (p.issueDay || "");
  const list = (p.charts || []).filter(c => {
    if (state.sec !== "ALL" && c.section !== state.sec) return false;
    if (state.type !== "ALL" && c.type !== state.type) return false;
    if (state.q) {
      const hay = [c.title, c.caption, c.section, c.type, c.file, c.blobId, c.articleTitle, c.articleNo, c.evidenceStatus].join(" ").toLowerCase();
      if (!hay.includes(state.q)) return false;
    }
    return true;
  });
  document.getElementById("metaLeft").textContent =
    `当前展示 ${list.length} / ${p.total} 张预制图` + (p.weekDchartsCount ? `（另含每日图表 ${p.weekDchartsCount} 张自动挂载至「图表精选」）` : "");
  document.getElementById("metaRight").textContent = "生成时间：" + (p.generatedAt || "").replace("T", " ").slice(0, 19);

  const grid = document.getElementById("grid");
  grid.classList.toggle("single", state.single);
  if (!list.length) {
    grid.innerHTML = '<div class="empty">没有匹配的图表，请调整筛选条件或关键词。</div>';
    return;
  }
  grid.innerHTML = list.map(c => `
    <article class="card">
      <div class="card-head">
        <span class="badge">#${esc(c.idx)}</span>
        <span class="badge muted">${esc(c.section)}</span>
        ${c.articleNo ? `<span class="badge muted">稿号 ${esc(String(c.articleNo).padStart(2,"0"))}</span>` : ""}
        ${c.evidenceStatus ? `<span class="badge muted">${esc(c.evidenceStatus)}</span>` : ""}
        <span class="badge muted">${esc(c.type)}</span>
        ${c.verify ? `<span class="badge ok">${esc(c.verify)}</span>` : ""}
      </div>
      <h2>${esc(c.title)}</h2>
      <div class="img-box" data-zoom="${esc(c.idx)}" title="点击放大查看">
        <img src="${esc(c.src)}" alt="${esc(c.alt)}" loading="lazy">
      </div>
      <p class="caption">${esc(c.caption)}</p>
      ${c.articleTitle ? `<p class="caption">对应稿件：${esc(c.articleTitle)}</p>` : ""}
      ${(c.sources || []).length ? `<div class="caption">${c.sources.map(r => `<a href="${esc(r.url)}" target="_blank" rel="noopener noreferrer">${esc(r.label)}</a>`).join(" · ")}</div>` : ""}
      <div class="card-foot">
        <span>${esc(c.file || c.blobId)}</span>
        <span>${c.ghUrl ? `<a href="${esc(c.ghUrl)}" target="_blank" rel="noopener noreferrer">GitHub 原图 →</a>` : ""}</span>
      </div>
    </article>
  `).join("");

  grid.querySelectorAll("[data-zoom]").forEach(el => {
    el.addEventListener("click", () => {
      const target = (p.charts || []).find(x => String(x.idx) === el.dataset.zoom);
      if (!target) return;
      document.getElementById("mMeta").textContent = `#${target.idx} · ${target.section} · ${target.type} · ${target.verify}`;
      document.getElementById("mTitle").textContent = target.title;
      const img = document.getElementById("mImg");
      img.src = target.src;
      img.alt = target.alt;
      document.getElementById("mCap").textContent = target.caption;
      document.getElementById("mLinks").innerHTML = target.ghUrl
        ? `<a href="${esc(target.ghUrl)}" target="_blank" rel="noopener noreferrer" style="color:var(--accent);font-weight:600;">在 GitHub 打开原始 SVG →</a>`
        : "";
      document.getElementById("zoomModal").classList.add("open");
    });
  });
}

function closeModal() { document.getElementById("zoomModal").classList.remove("open"); }
document.getElementById("mClose").addEventListener("click", closeModal);
document.getElementById("zoomModal").addEventListener("click", e => { if (e.target.id === "zoomModal") closeModal(); });
document.addEventListener("keydown", e => { if (e.key === "Escape") closeModal(); });

document.getElementById("packSelect").addEventListener("change", e => {
  state.packIdx = Number(e.target.value) || 0;
  state.sec = "ALL"; state.type = "ALL";
  renderFilters(); renderGrid();
});
document.getElementById("typeSelect").addEventListener("change", e => { state.type = e.target.value; renderGrid(); });
document.getElementById("searchBox").addEventListener("input", e => { state.q = e.target.value.trim().toLowerCase(); renderGrid(); });
document.getElementById("btnTwoCol").addEventListener("click", () => {
  state.single = false;
  document.getElementById("btnTwoCol").classList.add("active");
  document.getElementById("btnOneCol").classList.remove("active");
  renderGrid();
});
document.getElementById("btnOneCol").addEventListener("click", () => {
  state.single = true;
  document.getElementById("btnOneCol").classList.add("active");
  document.getElementById("btnTwoCol").classList.remove("active");
  renderGrid();
});

renderPackSelect();
renderFilters();
renderGrid();
</script>
</body>
</html>
"""


def render_precharts_gallery(
    day_str: str | None = None,
    out_path: Path | None = None,
    *,
    inline_svgs: bool = False,
    plans_dir: Path | None = None,
    blob_dir: Path | None = None,
) -> Path:
    """Render interactive HTML gallery for Friday precharts packs."""
    pdir = plans_dir or PLANS_DIR
    bdir = blob_dir or BLOB_DIR
    out = out_path or DEFAULT_OUT

    pack_files = sorted(pdir.glob("*.charts.json"), reverse=True)
    if day_str:
        target_name = f"{day_str}.charts.json"
        if inline_svgs:
            pack_files = [p for p in pack_files if p.name == target_name]
        else:
            # Put requested day first while keeping older packs selectable
            pack_files.sort(key=lambda p: (0 if p.name == target_name else 1, p.name), reverse=False)
            if pack_files and pack_files[0].name != target_name:
                raise FileNotFoundError(f"未找到指定预制图包: {pdir / target_name}")
            # Sort remaining newest-first
            rest = sorted(pack_files[1:], reverse=True)
            pack_files = [pack_files[0]] + rest

    if not pack_files:
        raise FileNotFoundError(f"在 {pdir} 下未找到任何 *.charts.json")

    packs = [
        _enrich_pack(json.loads(pf.read_text("utf-8")), inline_svgs=inline_svgs, blob_dir=bdir)
        for pf in pack_files
    ]
    payload = {"standalone": inline_svgs, "packs": packs}
    out.parent.mkdir(parents=True, exist_ok=True)
    html = HTML_TEMPLATE.replace("__GALLERY_DATA__", _safe_script_json(payload))
    out.write_text(html, encoding="utf-8")
    return out


if __name__ == "__main__":
    p = render_precharts_gallery()
    print(f"Rendered {p} ({p.stat().st_size:,} bytes)")
