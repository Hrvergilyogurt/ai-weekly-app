#!/usr/bin/env python3
"""Render self-contained institutional HTML dashboard from outputs/dashboard_data.json."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_JSON = ROOT / "outputs" / "dashboard_data.json"
OUT_HTML = ROOT / "index.html"

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>AI算力产业链每周投资观察与景气拐点看板</title>
<style>
  :root {
    --bg: #f4f6f8;
    --card: #ffffff;
    --ink: #132235;
    --muted: #526275;
    --line: #dde3ea;
    --navy: #1b365d;
    --blue: #2b6cb0;
    --red: #b91c1c;
    --red-bg: #fee2e2;
    --amber: #b45309;
    --amber-bg: #fef3c7;
    --green: #166534;
    --green-bg: #dcfce7;
    --slate-bg: #eef2f6;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Microsoft YaHei", "Segoe UI", sans-serif;
    background: var(--bg); color: var(--ink); line-height: 1.5; font-size: 14px;
  }
  header {
    background: linear-gradient(135deg, #10243d 0%, #1b365d 100%);
    color: #fff; padding: 22px 24px; border-bottom: 3px solid #2b6cb0;
  }
  .wrap { max-width: 1280px; margin: 0 auto; }
  .head-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 16px; flex-wrap: wrap; }
  h1 { margin: 4px 0 6px; font-size: 22px; font-weight: 700; letter-spacing: 0.2px; }
  .kicker { font-size: 12px; color: #a8c4e0; letter-spacing: 0.8px; text-transform: uppercase; }
  .sub { font-size: 13px; color: #dce8f5; max-width: 820px; }
  .nav-links { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
  .nav-links a {
    color: #fff; text-decoration: none; font-size: 12px; padding: 6px 12px;
    border: 1px solid rgba(255,255,255,.32); border-radius: 6px; background: rgba(255,255,255,.08);
  }
  .nav-links a:hover { background: rgba(255,255,255,.18); }
  main { padding: 20px 24px 40px; }
  .grid-4 { display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 18px; }
  .grid-2 { display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 16px; margin-bottom: 18px; }
  @media (max-width: 960px) { .grid-4 { grid-template-columns: repeat(2, 1fr); } .grid-2 { grid-template-columns: 1fr; } }
  @media (max-width: 560px) { .grid-4 { grid-template-columns: 1fr; } }
  .card {
    background: var(--card); border: 1px solid var(--line); border-radius: 10px;
    padding: 16px 18px; box-shadow: 0 1px 2px rgba(16,36,61,.04); margin-bottom: 18px;
  }
  .kpi-card { margin-bottom: 0; }
  .kpi-label { font-size: 12px; color: var(--muted); display: flex; justify-content: space-between; align-items: center; }
  .kpi-val { font-size: 28px; font-weight: 700; color: var(--navy); margin: 6px 0 4px; font-variant-numeric: tabular-nums; }
  .kpi-val.sm { font-size: 15px; line-height: 1.45; margin-top: 8px; }
  .kpi-foot { font-size: 12px; color: var(--muted); }
  .badge {
    display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 600;
    white-space: nowrap;
  }
  .b-trig { background: var(--red-bg); color: var(--red); }
  .b-warn { background: var(--amber-bg); color: var(--amber); }
  .b-norm { background: var(--green-bg); color: var(--green); }
  .b-info { background: #e0ecf8; color: #1d4e89; }
  .b-slate { background: var(--slate-bg); color: #334155; }
  .sec-title {
    margin: 0 0 12px; font-size: 16px; font-weight: 700; color: var(--navy);
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px;
    border-bottom: 1px solid var(--line); padding-bottom: 8px;
  }
  .sec-title small { font-size: 12px; font-weight: 400; color: var(--muted); }
  .btn-group { display: flex; gap: 6px; flex-wrap: wrap; }
  button.tab {
    border: 1px solid var(--line); background: #fff; color: var(--ink); font-size: 12px;
    padding: 5px 11px; border-radius: 6px; cursor: pointer; font-weight: 500;
  }
  button.tab.active { background: var(--navy); color: #fff; border-color: var(--navy); }
  .sliders { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px 18px; margin-top: 10px; }
  @media (max-width: 720px) { .sliders { grid-template-columns: 1fr; } }
  .sl-box label { display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
  .sl-box input[type=range] { width: 100%; accent-color: var(--blue); }
  table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
  th {
    text-align: left; background: #f0f4f8; color: var(--navy); font-weight: 600;
    padding: 8px 9px; border-bottom: 1px solid var(--line); white-space: nowrap;
  }
  td { padding: 8px 9px; border-bottom: 1px solid #edf1f5; vertical-align: top; }
  tr:last-child td { border-bottom: none; }
  .table-wrap { overflow-x: auto; }
  .num { font-variant-numeric: tabular-nums; white-space: nowrap; }
  .dir-up { color: var(--green); font-weight: 700; }
  .dir-down { color: var(--red); font-weight: 700; }
  .dir-flat { color: var(--muted); font-weight: 700; }
  .rungs { display: flex; gap: 3px; margin-top: 3px; }
  .rung { height: 6px; flex: 1; border-radius: 3px; background: #e2e8f0; }
  .rung.on { background: var(--blue); }
  .filter-bar { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .muted { color: var(--muted); font-size: 12px; }
  footer { text-align: center; color: var(--muted); font-size: 12px; padding: 14px 24px 32px; }
  a.ext { color: var(--blue); text-decoration: none; }
  a.ext:hover { text-decoration: underline; }
  #inference-cost { scroll-margin-top: 12px; }
  .ic-head, .ic-nav { display:flex; flex-wrap:wrap; gap:8px 16px; align-items:baseline; }
  .ic-head { justify-content:space-between; }
  .ic-head h2 { margin:0; font-size:18px; color:var(--navy); }
  .ic-head span, .ic-meta { font-size:13px; color:var(--muted); }
  .ic-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin:10px 0; }
  .ic-grid a { border:1px solid var(--line); padding:12px; color:var(--navy); border-radius:6px; text-decoration:none; }
  .ic-grid a:hover,.ic-grid a:focus-visible { background:#f7fafd; border-color:var(--blue); }
  .ic-grid strong { display:flex; justify-content:space-between; flex-wrap:wrap; gap:4px; }
  .ic-grid small { color:var(--blue); font-size:12px; }
  .ic-row { display:grid; grid-template-columns:4em 1fr 3em; align-items:center; margin-top:6px; font-size:13px; }
  .ic-row b { text-align:right; font-size:16px; font-variant-numeric:tabular-nums; }
  .ic-row i { background:var(--slate-bg); height:9px; border-radius:2px; overflow:hidden; }
  .ic-row i::before { content:''; display:block; background:#13766d; width:var(--bar); height:100%; }
  .ic-row:last-child i::before { background:var(--blue); }
  .ic-nav a { font-weight:600; color:#174e73; text-underline-offset:3px; }
  @media (max-width:800px) { .ic-grid { grid-template-columns:1fr; gap:6px; } }
</style>
</head>
<body>
<header>
  <div class="wrap head-top">
    <div>
      <div class="kicker">AI Compute Supply Chain · Weekly Investment Observation</div>
      <h1>AI算力产业链每周投资观察与景气拐点看板</h1>
      <div class="sub" id="headlineText">数据加载中...</div>
    </div>
    <div class="nav-links">
      <a href="https://hrvergilyogurt.github.io/ai-weekly-app/" target="_blank" rel="noopener">《AI商业周刊》主站</a>
      <a href="https://github.com/Hrvergilyogurt/ai-weekly-app/tree/main/compute-tracker" target="_blank" rel="noopener">GitHub 数据与模型</a>
    </div>
  </div>
</header>

<main class="wrap">
  <section id="inference-cost" class="card" aria-labelledby="ic-title">
    <div class="ic-head">
      <h2 id="ic-title">推理成本监测 · 昇腾 950DT 与英伟达 SM100</h2>
      <span>2026 年 12 月 31 日基准　｜　机型与整机电量待核</span>
    </div>
    <p>按 DeepSeek 线上吞吐估算，昇腾在自购和长租两种情景下成本较高。把英伟达的价格换成按需云价、按整月计费，昇腾的成本低约 36%。这项差异来自采购条款。</p>
    <div class="ic-meta">元／百万合格输出 Token，含输入处理　·　各图同一刻度，满格 4 元　·　英伟达侧按 GB200 估价</div>
    <div class="ic-grid">
      <a href="inference-cost.html"><strong>自购 · 集群均摊 <small>复算自购 ↗</small></strong>
        <span class="ic-row">昇腾<i style="--bar:61.15%"></i><b>2.45</b></span>
        <span class="ic-row">英伟达<i style="--bar:17.66%"></i><b>0.71</b></span>
      </a>
      <a href="inference-cost.html?case=hive"><strong>租用 · HIVE 三年合同 <small>复算长租 ↗</small></strong>
        <span class="ic-row">昇腾<i style="--bar:62.02%"></i><b>2.48</b></span>
        <span class="ic-row">英伟达<i style="--bar:25.96%"></i><b>1.04</b></span>
      </a>
      <a href="inference-cost.html?case=full"><strong>租用 · CoreWeave 满月 <small>复算云价 ↗</small></strong>
        <span class="ic-row">昇腾<i style="--bar:62.02%"></i><b>2.48</b></span>
        <span class="ic-row">英伟达<i style="--bar:96.46%"></i><b>3.86</b></span>
      </a>
    </div>
    <p class="ic-meta">12 月 1 日 V4.1 Flash 线上样本中，两侧缓存命中率均为 97.2%，每卡每秒输出 7,409 和 17,840 个 Token，并发与时延不同。另看离线同并发曲线，每卡 64 路时约为 8,380 和 18,000。后者仅涵盖解码。</p>
    <p class="ic-meta">昇腾侧用 650E 报价及八卡月租作参照。SM100 仅标识架构，64 卡互联提供解码机型线索。电费按功率预算推算。下一步分别核对两阶段部署、相同服务条件下的电表读数及可比合同。</p>
    <nav class="ic-nav" aria-label="推理成本资料">
      <a href="inference-cost.html#bench">同并发对照</a>
      <a href="inference-cost.html#audit">按电表复核</a>
      <a href="inference-cost.html#sources">数据出处与报价</a>
      <a href="../#domestic">国产替代进度</a>
    </nav>
  </section>
  <section class="card" aria-label="专题研究"><a href="optical-order-cash.html" style="color:#174e73;font-weight:700">专题研究 · 光模块的订单预期与备货成本 ↗</a><p>2026-12-27 ｜ 中际旭创与新易盛的销售收现、采购付款和库存对照</p></section>
  <section class="grid-4" id="kpiRow"></section>

  <section class="grid-2">
    <div class="card" style="margin-bottom:0">
      <h2 class="sec-title">情景切换与实时压力测试 <small>纯前端推演 · 不修改基线快照</small></h2>
      <div class="btn-group" id="scenBtns">
        <button class="tab active" data-scen="base">基准情景（交付后移）</button>
        <button class="tab" data-scen="path_a">路径A强化（电力/载板卡点）</button>
        <button class="tab" data-scen="path_b">路径B强化（ROI/信用挤压）</button>
      </div>
      <div class="sliders">
        <div class="sl-box">
          <label><span>2027E 广义CapEx同比增速</span><strong id="lblCapex">+34%</strong></label>
          <input type="range" id="slCapex" min="-10" max="60" step="1" value="34">
        </div>
        <div class="sl-box">
          <label><span>电力交付延期率</span><strong id="lblDelay">15%</strong></label>
          <input type="range" id="slDelay" min="5" max="45" step="1" value="15">
        </div>
        <div class="sl-box">
          <label><span>新云信用利差冲击 (bp)</span><strong id="lblSpread">0 bp</strong></label>
          <input type="range" id="slSpread" min="-150" max="400" step="10" value="0">
        </div>
        <div class="sl-box">
          <label><span>IC载板额外缺口</span><strong id="lblSub">0%</strong></label>
          <input type="range" id="slSub" min="0" max="20" step="1" value="0">
        </div>
      </div>
      <div id="stressSummary" style="margin-top:14px;padding:10px 12px;background:#f4f7fb;border-radius:8px;border:1px solid #d9e4f0;font-size:12.5px"></div>
    </div>

    <div class="card" style="margin-bottom:0">
      <h2 class="sec-title">周度路径强度趋势 <small id="histCount"></small></h2>
      <div id="trendSvgWrap"></div>
      <div class="muted" style="margin-top:8px">口径说明：路径A基于 5 项物理瓶颈指标，路径B基于 13 项需求/信用指标；新增 2 项确认指标（L4_04/L4_05）独立列示，不稀释历史分母。</div>
    </div>
  </section>

  <section class="card" style="margin-top:18px">
    <h2 class="sec-title">CapEx 价量拆解与五环节木桶瓶颈（2024A–2028E）<small>2024=100 · BOM平减指数剔除存储与载板通胀</small></h2>
    <div class="grid-2" style="margin-bottom:0">
      <div id="capexSvgWrap"></div>
      <div class="table-wrap" id="bottleneckTableWrap"></div>
    </div>
  </section>

  <section class="card">
    <h2 class="sec-title">六维 20 项景气验证指标看板
      <div class="filter-bar" id="indFilters">
        <button class="tab active" data-f="all">全部</button>
        <button class="tab" data-f="triggered">触发</button>
        <button class="tab" data-f="warning">预警</button>
        <button class="tab" data-f="normal">正常</button>
      </div>
    </h2>
    <div class="table-wrap"><table id="indTable"></table></div>
  </section>

  <section class="card">
    <h2 class="sec-title">七大硬件子环节边际景气与传导矩阵 <small>按路径A/B传导滞后 0–6 个月排序</small></h2>
    <div class="table-wrap"><table id="subTable"></table></div>
  </section>

  <section class="card">
    <h2 class="sec-title">跨期唯一假设 ID 追踪台账（H01–H08）<small>五级证据阶梯：规划 → 送样认证 → 正式订单 → 实际出货验收 → 收入毛利现金流</small></h2>
    <div class="table-wrap"><table id="hypTable"></table></div>
  </section>

  <section class="grid-2">
    <div class="card" style="margin-bottom:0">
      <h2 class="sec-title">未来 2–4 周可证伪催化日历 <small>按时间顺序</small></h2>
      <div class="table-wrap"><table id="catTable"></table></div>
    </div>
    <div class="card" style="margin-bottom:0">
      <h2 class="sec-title">中国大陆 AI 算力链双轨快照 <small id="cnAsOf"></small></h2>
      <div id="cnWrap" style="font-size:12.5px"></div>
    </div>
  </section>
</main>

<footer>
  AI算力产业链每周投资观察 · 数据分级遵循 L1 一手披露 / L2 权威第三方 / L3 媒体转述 / L4 模型推算 · 仅作基本面研究与拐点验证，不构成具体证券买卖建议。
</footer>

<script>
const DASH = __DASHBOARD_DATA__;
const RUNGS = ["规划", "送样认证", "正式订单", "实际出货验收", "收入毛利现金流"];
const STATUS_CN = { triggered: "触发", warning: "预警", normal: "正常" };
const STATUS_CLS = { triggered: "b-trig", warning: "b-warn", normal: "b-norm" };
const DIR_HTML = {
  up: '<span class="dir-up">↑ 边际强化</span>',
  flat: '<span class="dir-flat">→ 维持平稳</span>',
  down: '<span class="dir-down">↓ 边际承压</span>'
};
const HYP_CLS = { "增强": "b-norm", "维持": "b-info", "修订": "b-warn", "削弱": "b-trig" };

function esc(s) {
  return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  }[c]));
}

function evalStatus(val, warn, trig, dir) {
  if (dir === "higher_is_worse") {
    if (val >= trig) return "triggered";
    if (val >= warn) return "warning";
    return "normal";
  }
  if (val <= trig) return "triggered";
  if (val <= warn) return "warning";
  return "normal";
}

function fmtDelta(d) {
  if (d == null || isNaN(d)) return "—";
  const sign = d > 0 ? "+" : "";
  return `${sign}${d.toFixed(1)} pp`;
}

function renderHeaderAndKPIs() {
  document.getElementById("headlineText").textContent =
    `截点：${DASH.as_of_date}（北京时间）｜${DASH.headline}`;
  const base = DASH.scenarios.base;
  const ie = base.inflection_eval;
  const wow = DASH.wow || {};
  const c = ie.counts;
  const row = [
    {
      label: "路径A强度（物理/电力瓶颈）",
      badge: `Δ ${fmtDelta(wow.delta_path_a_pp)}`,
      badgeCls: "b-warn",
      val: `${ie.path_a_summary.intensity_pct.toFixed(1)}%`,
      foot: `核心5项：${ie.path_a_summary.triggered} 触发 / ${ie.path_a_summary.warning} 预警`
    },
    {
      label: "路径B强度（ROI/信用挤压）",
      badge: `Δ ${fmtDelta(wow.delta_path_b_pp)}`,
      badgeCls: "b-info",
      val: `${ie.path_b_summary.intensity_pct.toFixed(1)}%`,
      foot: `核心13项：${ie.path_b_summary.triggered} 触发 / ${ie.path_b_summary.warning} 预警`
    },
    {
      label: "当前景气象限判别",
      badge: `${DASH.as_of_date}`,
      badgeCls: "b-slate",
      val: ie.regime_cn,
      sm: true,
      foot: `较 ${wow.prev_date || "上期"} 共 ${wow.changed_count || 0} 项更新/新增`
    },
    {
      label: "指标状态分布（共20项）",
      badge: "含2项高频确认",
      badgeCls: "b-slate",
      val: `${c.triggered} / ${c.warning} / ${c.normal}`,
      foot: "触发（红） / 预警（黄） / 正常（绿）"
    }
  ];
  document.getElementById("kpiRow").innerHTML = row.map(k => `
    <div class="card kpi-card">
      <div class="kpi-label"><span>${esc(k.label)}</span><span class="badge ${k.badgeCls}">${esc(k.badge)}</span></div>
      <div class="kpi-val ${k.sm ? 'sm' : ''}">${esc(k.val)}</div>
      <div class="kpi-foot">${esc(k.foot)}</div>
    </div>
  `).join("");
}

function renderTrendSvg() {
  const hist = DASH.history || [];
  document.getElementById("histCount").textContent = `已归档 ${hist.length} 期快照`;
  const W = 440, H = 195, padL = 42, padR = 24, padT = 22, padB = 34;
  const xStep = hist.length > 1 ? (W - padL - padR) / (hist.length - 1) : 0;
  const xAt = i => hist.length > 1 ? padL + i * xStep : (W + padL - padR) / 2;
  const yAt = v => padT + (1 - v / 100) * (H - padT - padB);
  const pathA = hist.map((d, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(d.path_a_pct).toFixed(1)}`).join(" ");
  const pathB = hist.map((d, i) => `${i === 0 ? 'M' : 'L'}${xAt(i).toFixed(1)},${yAt(d.path_b_pct).toFixed(1)}`).join(" ");
  const grid = [0, 25, 50, 75, 100].map(v => `
    <line x1="${padL}" y1="${yAt(v)}" x2="${W - padR}" y2="${yAt(v)}" stroke="#e6ecf2" stroke-dasharray="${v===50?'4,3':'none'}"/>
    <text x="${padL-6}" y="${yAt(v)+4}" text-anchor="end" font-size="10" fill="#64748b">${v}%</text>
  `).join("");
  const dots = hist.map((d, i) => `
    <circle cx="${xAt(i)}" cy="${yAt(d.path_a_pct)}" r="4.5" fill="#b45309"/>
    <text x="${xAt(i)}" y="${yAt(d.path_a_pct)-9}" text-anchor="middle" font-size="10" font-weight="600" fill="#b45309">${d.path_a_pct.toFixed(1)}%</text>
    <circle cx="${xAt(i)}" cy="${yAt(d.path_b_pct)}" r="4.5" fill="#2b6cb0"/>
    <text x="${xAt(i)}" y="${yAt(d.path_b_pct)+14}" text-anchor="middle" font-size="10" font-weight="600" fill="#2b6cb0">${d.path_b_pct.toFixed(1)}%</text>
    <text x="${xAt(i)}" y="${H-10}" text-anchor="middle" font-size="10" fill="#475569">${esc(d.date.slice(5))}</text>
  `).join("");
  document.getElementById("trendSvgWrap").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block">
      ${grid}
      ${hist.length > 1 ? `<path d="${pathA}" fill="none" stroke="#b45309" stroke-width="2.5"/><path d="${pathB}" fill="none" stroke="#2b6cb0" stroke-width="2.5"/>` : ""}
      ${dots}
      <rect x="${W-195}" y="2" width="10" height="3" fill="#b45309"/><text x="${W-180}" y="7" font-size="10" fill="#334155">路径A（瓶颈）</text>
      <rect x="${W-95}" y="2" width="10" height="3" fill="#2b6cb0"/><text x="${W-80}" y="7" font-size="10" fill="#334155">路径B（信用/ROI）</text>
    </svg>`;
}

function renderCapexAndBottleneck(scenKey) {
  const s = DASH.scenarios[scenKey] || DASH.scenarios.base;
  const rows = s.capex_trajectory;
  const maxV = Math.max(...rows.map(r => r.nominal_capex_usd_bn), 1500);
  const W = 540, H = 225, padL = 48, padR = 16, padT = 22, padB = 34;
  const slot = (W - padL - padR) / rows.length;
  const yAt = v => padT + (1 - v / maxV) * (H - padT - padB);
  const bars = rows.map((r, i) => {
    const cx = padL + i * slot + slot / 2;
    const bw = 24;
    const hN = (H - padB) - yAt(r.nominal_capex_usd_bn);
    const hR = (H - padB) - yAt(r.real_capex_2024_usd_bn);
    return `
      <rect x="${cx - bw - 2}" y="${yAt(r.nominal_capex_usd_bn)}" width="${bw}" height="${hN}" fill="#1b365d" rx="2"/>
      <rect x="${cx + 2}" y="${yAt(r.real_capex_2024_usd_bn)}" width="${bw}" height="${hR}" fill="#4a90c2" rx="2"/>
      <text x="${cx - bw/2 - 2}" y="${yAt(r.nominal_capex_usd_bn)-5}" text-anchor="middle" font-size="9.5" fill="#1b365d">${Math.round(r.nominal_capex_usd_bn)}</text>
      <text x="${cx + bw/2 + 2}" y="${yAt(r.real_capex_2024_usd_bn)-5}" text-anchor="middle" font-size="9.5" fill="#2b6cb0">${Math.round(r.real_capex_2024_usd_bn)}</text>
      <text x="${cx}" y="${H-12}" text-anchor="middle" font-size="11" fill="#334155">${r.year}</text>`;
  }).join("");
  document.getElementById("capexSvgWrap").innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block">
      <line x1="${padL}" y1="${H-padB}" x2="${W-padR}" y2="${H-padB}" stroke="#cbd5e1"/>
      ${[0, 500, 1000, 1500].filter(v=>v<=maxV).map(v=>`
        <line x1="${padL}" y1="${yAt(v)}" x2="${W-padR}" y2="${yAt(v)}" stroke="#edf1f5"/>
        <text x="${padL-6}" y="${yAt(v)+4}" text-anchor="end" font-size="9.5" fill="#64748b">$${v}B</text>`).join("")}
      ${bars}
      <rect x="${padL}" y="4" width="10" height="8" fill="#1b365d"/><text x="${padL+14}" y="12" font-size="10" fill="#334155">名义CapEx ($B)</text>
      <rect x="${padL+115}" y="4" width="10" height="8" fill="#4a90c2"/><text x="${padL+129}" y="12" font-size="10" fill="#334155">2024不变价实物 ($B)</text>
    </svg>`;

  const bn = s.series_bottleneck;
  document.getElementById("bottleneckTableWrap").innerHTML = `
    <table>
      <thead><tr><th>年份</th><th>当期最短板瓶颈</th><th>上限(M颗)</th><th>供需比</th></tr></thead>
      <tbody>${bn.map(r => `
        <tr>
          <td class="num"><strong>${r.year}</strong></td>
          <td>${esc(r.binding_bottleneck_cn)}</td>
          <td class="num">${r.effective_ceiling_m_units.toFixed(1)}</td>
          <td class="num">${r.supply_demand_ratio.toFixed(2)}x</td>
        </tr>`).join("")}
      </tbody>
    </table>
    <div class="muted" style="margin-top:8px">表外承诺冻结基线（2026Q3）：$${DASH.off_balance_sheet_commitments.computed_total_usd_bn.toFixed(2)}B。Oracle FY27 Q2 未起租承诺已转为 $263.0B（跨期隔离，不并入总表）。</div>`;
}

let activeFilter = "all";
function renderIndicators() {
  const rows = DASH.scenarios.base.inflection_eval.indicators.filter(
    r => activeFilter === "all" || r.evaluated_status === activeFilter
  );
  const wowMap = {};
  ((DASH.wow && DASH.wow.changed_indicators) || []).forEach(c => { wowMap[c.id] = c; });
  document.getElementById("indTable").innerHTML = `
    <thead><tr><th>ID</th><th>维度 / 指标</th><th>归属</th><th>证据</th><th>当前读数与口径</th><th>状态</th></tr></thead>
    <tbody>${rows.map(r => {
      const w = wowMap[r.id];
      const tag = w ? (w.change_type === "NEW" ? ' <span class="badge b-info">新增</span>' : ' <span class="badge b-slate">已更新</span>') : "";
      const link = r.source_url ? ` <a class="ext" href="${esc(r.source_url)}" target="_blank" rel="noopener">[源]</a>` : "";
      return `<tr>
        <td class="num"><strong>${esc(r.id)}</strong></td>
        <td><div class="muted">${esc(r.dimension)}</div><div><strong>${esc(r.name)}</strong>${tag}</div></td>
        <td><span class="badge b-slate">${esc(r.path_mapping)}</span></td>
        <td><span class="badge b-info">${esc(r.evidence_tier || "L2")}</span></td>
        <td>${esc(r.current_reading)}${link}<div class="muted" style="margin-top:3px">证伪：${esc(r.invalidation_rule)}</div></td>
        <td><span class="badge ${STATUS_CLS[r.evaluated_status]}">${STATUS_CN[r.evaluated_status]}</span></td>
      </tr>`;
    }).join("")}</tbody>`;
}

function renderSubsectors() {
  const subs = DASH.scenarios.base.subsector_impact;
  document.getElementById("subTable").innerHTML = `
    <thead><tr><th>硬件子环节</th><th>本周边际</th><th>滞后 A/B</th><th>CapEx弹性</th><th>代表标的</th><th>本周硬数据与证伪点</th></tr></thead>
    <tbody>${subs.map(s => `
      <tr>
        <td><strong>${esc(s.sector)}</strong><div class="muted">毛利 ${esc(s.gross_margin_2026q3)}</div></td>
        <td>${DIR_HTML[s.weekly_direction] || DIR_HTML.flat}</td>
        <td class="num">${s.lead_months_path_a}M / ${s.lead_months_path_b}M</td>
        <td class="num">${Number(s.revenue_elasticity_to_capex).toFixed(2)}x</td>
        <td>${esc(s.representatives_extended || s.representatives)}</td>
        <td>${esc(s.weekly_summary || s.path_a_impact)}<div class="muted" style="margin-top:3px">证伪：${esc(s.invalidation_point || "—")}</div></td>
      </tr>`).join("")}</tbody>`;
}

function renderHypotheses() {
  const list = DASH.hypothesis_ledger || [];
  document.getElementById("hypTable").innerHTML = `
    <thead><tr><th>ID</th><th>研究域与核心假设</th><th>五级证据阶梯</th><th>状态</th><th>最新证据 / 下期验证</th></tr></thead>
    <tbody>${list.map(h => {
      const idx = RUNGS.indexOf(h.evidence_rung);
      const bars = RUNGS.map((rg, i) => `<div class="rung ${i <= idx ? 'on' : ''}" title="${rg}"></div>`).join("");
      const src = (h.sources || []).map(s => `<a class="ext" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)}</a>`).join(" · ");
      return `<tr>
        <td class="num"><strong>${esc(h.id)}</strong></td>
        <td><div><strong>${esc(h.domain)}</strong></div><div class="muted">${esc(h.hypothesis)}</div></td>
        <td style="min-width:130px"><div>${esc(h.evidence_rung)}</div><div class="rungs">${bars}</div></td>
        <td><span class="badge ${HYP_CLS[h.status] || 'b-slate'}">${esc(h.status)}</span></td>
        <td>${esc(h.latest_evidence)}<div class="muted" style="margin-top:3px">下期（${esc(h.next_check_date)}）：${esc(h.next_check_event)} ｜ ${src}</div></td>
      </tr>`;
    }).join("")}</tbody>`;
}

function renderCatalystsAndChina() {
  const cats = DASH.catalyst_calendar || [];
  document.getElementById("catTable").innerHTML = `
    <thead><tr><th>日期</th><th>地区</th><th>事件</th><th>关联</th></tr></thead>
    <tbody>${cats.map(c => `
      <tr>
        <td class="num"><strong>${esc(c.date)}</strong></td>
        <td><span class="badge b-slate">${esc(c.region)}</span></td>
        <td>${esc(c.event)}<div class="muted">${esc(c.check_metric)}</div></td>
        <td class="num">${esc(c.linked_id)}</td>
      </tr>`).join("")}</tbody>`;

  const cn = DASH.china_supply_chain || {};
  document.getElementById("cnAsOf").textContent = `截至 ${cn.as_of || DASH.as_of_date}`;
  const am = cn.accelerator_market || {};
  const fin = cn.financing_and_utilization || {};
  const exp = cn.export_control_202612 || {};
  const ex = cn.us_capex_export_chain || {};
  document.getElementById("cnWrap").innerHTML = `
    <p style="margin-top:0"><strong>国产替代与加速卡口径：</strong>2026H1 IDC 经路透转述：英伟达 ${am["2026h1_nvidia_share_pct"]}%（67.8万颗），五家国产厂商合计约 ${am["2026h1_top5_domestic_share_pct"]}%，余 ${am["2026h1_unattributed_other_share_pct"]}% 未拆分（不可直接以 66% 认定国产合计占比）；券商估算 2026 需求超 ${am["2026_demand_m_est"]}M 颗、交付约 ${am["2026_delivered_m_est"]}M 颗。</p>
    <p><strong>制造与利用约束：</strong>中芯 Q3 利用率 <strong>${fin.smic_utilization_2026q3_pct}%</strong>；全国智算实际利用率约 ${fin.national_ai_dc_utilization_pct}%、融资租赁渗透率 ${fin.leasing_penetration_2026h1_pct}%；长鑫 HBM3E 量产前样品良率报道约 ${fin.cxmt_hbm3e_yield_est_pct}。</p>
    <p><strong>出海光互连与整机（9M26）：</strong>中际旭创营收 ${ex.innolight_2026_9m_rev_rmb_bn} 亿元 / 净利 ${ex.innolight_2026_9m_net_profit_rmb_bn} 亿元；新易盛营收 ${ex.eoptolink_2026_9m_rev_rmb_bn} 亿元 / 净利 ${ex.eoptolink_2026_9m_net_profit_rmb_bn} 亿元；工业富联营收 ${ex.fii_2026_9m_rev_rmb_bn} 亿元。</p>
    <p style="margin-bottom:0"><strong>最新管制动态：</strong>${esc(exp.bis_rule_2026_26009 || "—")}；${esc(exp.s6088_bill || "—")}。</p>`;
}

function updateStress() {
  const capex = Number(document.getElementById("slCapex").value);
  const delay = Number(document.getElementById("slDelay").value);
  const spread = Number(document.getElementById("slSpread").value);
  const sub = Number(document.getElementById("slSub").value);
  document.getElementById("lblCapex").textContent = `${capex >= 0 ? '+' : ''}${capex}%`;
  document.getElementById("lblDelay").textContent = `${delay}%`;
  document.getElementById("lblSpread").textContent = `${spread >= 0 ? '+' : ''}${spread} bp`;
  document.getElementById("lblSub").textContent = `${sub}%`;

  const inds = DASH.scenarios.base.inflection_eval.indicators;
  let paT=0, paG=0, paW=0, pbT=0, pbG=0, pbW=0;
  inds.forEach(ind => {
    let v = Number(ind.current_value);
    if (ind.id === "L3_01") v += spread;
    if (ind.id === "L3_03") v += spread * 0.25;
    if (ind.id === "L4_01") v += (delay - 15) * 0.5;
    if (ind.id === "L5_03") v += sub;
    if (ind.id === "L2_03") v += (capex - 34) * 0.8;
    const st = evalStatus(v, Number(ind.warn_threshold), Number(ind.confirm_threshold), ind.direction);
    if (ind.path_mapping === "Path_A") {
      paT++; if (st === "triggered") paG++; else if (st === "warning") paW++;
    } else if (ind.path_mapping === "Path_B") {
      pbT++; if (st === "triggered") pbG++; else if (st === "warning") pbW++;
    }
  });
  const paPct = paT ? (paG + 0.5 * paW) / paT * 100 : 0;
  const pbPct = pbT ? (pbG + 0.5 * pbW) / pbT * 100 : 0;
  const nom27 = 865 * (1 + capex / 100);
  const vsCons = (nom27 / 1400 - 1) * 100;
  let verdict = "双路径胶着（结构分化）";
  if (paPct >= 55 && pbPct >= 60) verdict = "双路径共振（高波动防御）";
  else if (paPct >= pbPct + 12) verdict = "路径A主导（物理交付后移）";
  else if (pbPct >= paPct + 10) verdict = "路径B主导（ROI/信用挤压）";
  document.getElementById("stressSummary").innerHTML =
    `推演 2027E 广义名义 CapEx <strong>$${nom27.toFixed(0)}B</strong>（较卖方一致预期 $1,400B <strong>${vsCons >= 0 ? '+' : ''}${vsCons.toFixed(1)}%</strong>）｜路径A <strong>${paPct.toFixed(1)}%</strong> vs 路径B <strong>${pbPct.toFixed(1)}%</strong> → <strong>${verdict}</strong>`;
}

document.querySelectorAll("#scenBtns button").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#scenBtns button").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const k = btn.dataset.scen;
    const p = DASH.scenarios[k].params;
    document.getElementById("slCapex").value = p.capex_2027_yoy_pct;
    document.getElementById("slDelay").value = p.power_delay_rate_pct;
    document.getElementById("slSpread").value = p.credit_spread_shock_bp;
    document.getElementById("slSub").value = p.substrate_gap_extra_pct;
    updateStress();
    renderCapexAndBottleneck(k);
  });
});
["slCapex", "slDelay", "slSpread", "slSub"].forEach(id => {
  document.getElementById(id).addEventListener("input", updateStress);
});
document.querySelectorAll("#indFilters button").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#indFilters button").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    activeFilter = btn.dataset.f;
    renderIndicators();
  });
});

renderHeaderAndKPIs();
renderTrendSvg();
renderCapexAndBottleneck("base");
renderIndicators();
renderSubsectors();
renderHypotheses();
renderCatalystsAndChina();
updateStress();
</script>
</body>
</html>
"""


def main() -> None:
    data = json.loads(DATA_JSON.read_text("utf-8"))
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    html = HTML_TEMPLATE.replace("__DASHBOARD_DATA__", payload)
    OUT_HTML.write_text(html, "utf-8")
    print(f"Rendered {OUT_HTML} ({len(html):,} bytes)")
    repo_assets = ROOT.parent / "assets"
    if repo_assets.is_dir():
        site_out = repo_assets / "compute-tracker" / "index.html"
        site_out.parent.mkdir(parents=True, exist_ok=True)
        site_out.write_text(html, "utf-8")
        print(f"Synced {site_out}")


if __name__ == "__main__":
    main()
