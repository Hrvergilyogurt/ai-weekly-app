#!/usr/bin/env python3
"""每周一选题会生成器：生成/修订/审批/同步 data/plans/<target_saturday>.json 与 .md。

用法：
  python3 -m scripts.gen.gen_plan [--mode plan|revise|approve|lock|sync]
                                  [--day YYYY-MM-DD] [--feedback "..."]
                                  [--reviewer "..."] [--issue-body-out PATH]
                                  [--force] [--dry-run]
"""

from __future__ import annotations

import argparse
import hashlib
import os
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any

from .common import (
    BLOB_DIR,
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    GENERATOR_BY,
    check_sources,
    fmt_date_cn,
    iso_bj,
    iso_utc,
    issue_saturday,
    latest_issue_meta,
    load_recent_docs,
    load_spec,
    next_issue_no,
    normalize_url_https,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search
from .meeting_materials import load_materials
from . import plan_evidence, reading_class


# 与 gen_issue.py ARTICLE_BATCHES 精确一致的 21 个固定栏目（按 4 个批次分组；第 12 期起含「国产替代观察」，第 11 期及以前兼容 20 栏目）
BATCH_SECTIONS: list[tuple[int, str, list[str]]] = [
    (1, "核心重磅", ["每周要闻", "封面故事", "社论", "辩论", "热点话题"]),
    (2, "产业与市场深度", ["深度", "行业分析", "资本市场", "AI算力产业链投资观察", "国产替代观察", "公司观察"]),
    (3, "生态与人物", ["本周独角兽", "人物", "AI 进程", "创业观察", "企业案例"]),
    (4, "落地、文化与纠偏", ["用 AI 的人", "AI 实操", "文艺与传媒", "图表精选", "本周辟误"]),
]

DOMESTIC_COLUMN_START_ISSUE = 12
FIXED_SECTIONS_21: list[str] = [s for _, _, secs in BATCH_SECTIONS for s in secs]
LEGACY_FIXED_SECTIONS_20: list[str] = [s for s in FIXED_SECTIONS_21 if s != "国产替代观察"]
FIXED_SECTIONS_20: list[str] = FIXED_SECTIONS_21  # 向后兼容旧引用
FIXED_SECTIONS_19: list[str] = FIXED_SECTIONS_21  # 向后兼容旧引用
FIXED_SECTIONS_18: list[str] = FIXED_SECTIONS_21  # 向后兼容旧测试引用
SECTION_BATCH_MAP: dict[str, int] = {s: idx for idx, _, secs in BATCH_SECTIONS for s in secs}

SEGMENTS_10: list[str] = [
    "能源与数据中心",
    "计算芯片与制造",
    "存储与网络",
    "云与新云",
    "模型与 Token 经济",
    "应用、软件与入口",
    "中国 AI 产业链",
    "资本市场",
    "就业与应用",
    "宏观与政策",
]

ANTI_DUP_COVER_SECTIONS = {"深度", "热点话题", "行业分析"}

# 29 篇标准版式配额（第 12 期起 21 个固定栏目，允许 27–31 篇 / 8.5–10.0 万字 / 18–25 张图；第 11 期沿用 20 栏目 / 28 篇）
STANDARD_SECTION_QUOTAS: list[tuple[str, int, str]] = [
    ("每周要闻", 1, "约2400–3400字，对标《经济学人》This Week，分产品与模型、产业动态、资本市场、监管政策四大板块做8–12条全生态高密度速览"),
    ("封面故事", 1, "6500–8000字，3–4张图"),
    ("社论", 4, "各约1200–1800字"),
    ("辩论", 1, "约3000–4000字"),
    ("热点话题", 2, "各约2000–3000字"),
    ("深度", 2, "各4000–6000字，各2张图"),
    ("行业分析", 1, "约3500–4500字，2张图"),
    ("资本市场", 1, "约3000–4000字，2张图"),
    ("AI算力产业链投资观察", 1, "约3000–4000字，试运行4期，分本周结论/Capex追踪/光互连验证/业绩与定价/判断修订/下期验证6模块，含跨期唯一ID假设追踪"),
    ("国产替代观察", 1, "约2800–3800字，第12期起固定栏目，聚焦中国AI芯片/制造/存储/设备/软件生态等13环节国产替代进度，分本周进展/卡点账本/供给与良率核验/下游生态拆解/下期验证5模块，2张图"),
    ("公司观察", 3, "各约2000–3000字，各1张图"),
    ("本周独角兽", 1, "约2500–3500字"),
    ("人物", 1, "4000+字"),
    ("AI 进程", 1, "约2000–3000字"),
    ("创业观察", 1, "约2000–3000字"),
    ("企业案例", 2, "海外+中国各1篇，各约2500–3500字"),
    ("用 AI 的人", 1, "约2000–3000字"),
    ("AI 实操", 1, "约2500–3500字"),
    ("文艺与传媒", 1, "约2000–3000字"),
    ("图表精选", 1, "引用本周 dcharts 4–5张图，约2000–3000字"),
    ("本周辟误", 1, "约2000–3000字"),
]

QUOTA_GUIDE_TEXT = "、".join(f"{sec}×{cnt}（{note}）" for sec, cnt, note in STANDARD_SECTION_QUOTAS)


def _read_json_safe(path: Path) -> Any:
    try:
        return json.loads(path.read_text("utf-8"))
    except Exception:
        return None


def _collect_monday_signals(meeting_day: dt.date, target_saturday: dt.date) -> tuple[str, dict[str, Any]]:
    """汇总周一早间 7 类上游信号，返回 (可读上下文文本, inputsSummary)。"""
    parts: list[str] = []
    summary: dict[str, Any] = {}

    # 1. 上期周刊元数据 + 正文 blob 目录（防重复 + 承接跟进）
    prev_meta = latest_issue_meta()
    if isinstance(prev_meta, dict):
        prev_day = str(prev_meta.get("day") or "")
        prev_no = prev_meta.get("no")
        prev_theme = str(prev_meta.get("theme") or "")
        if prev_day:
            summary["prevIssueDay"] = prev_day
        if isinstance(prev_no, int):
            summary["prevIssueNo"] = prev_no
        if prev_theme:
            summary["prevTheme"] = prev_theme[:120]

        issue_lines = [f"上期：第 {prev_no:02d} 期（{prev_day}）" if isinstance(prev_no, int) else f"上期：{prev_day}"]
        if prev_theme:
            issue_lines.append(f"上期总主题：{prev_theme}")

        asset_id = str(prev_meta.get("contentAsset") or "")
        blob_path = BLOB_DIR / f"{asset_id}.json" if asset_id else None
        if blob_path and not blob_path.exists():
            blob_path = BLOB_DIR / asset_id
        blob_doc = _read_json_safe(blob_path) if (blob_path and blob_path.exists()) else None
        if isinstance(blob_doc, dict):
            arts = blob_doc.get("articles") or []
            if arts:
                issue_lines.append("上期已发表文章目录（避免直接重复，需跟进请注明承接）：")
                for a in arts:
                    if isinstance(a, dict):
                        issue_lines.append(
                            f"- [{a.get('section', '')}] {a.get('title', '')}（{a.get('module', '')}）"
                        )
            nxt = blob_doc.get("next")
            if isinstance(nxt, dict) and nxt.get("items"):
                issue_lines.append("上期下期预告（next）：" + "；".join(str(x) for x in nxt["items"]))
        parts.append("【信号1：上期周刊目录与主题】\n" + "\n".join(issue_lines))

    # 2. 上期「一周行业纵览」（ahead、overview、bubble、news）
    recent_weekly = load_recent_docs("weekly", 1)
    if recent_weekly and isinstance(recent_weekly[-1], dict):
        w = recent_weekly[-1]
        w_lines = [f"上期周纵览：第 {w.get('no', '?')} 期（{w.get('day', '')}，周期 {w.get('range', '')}）"]
        ahead = w.get("ahead") or []
        if ahead:
            w_lines.append("本周硬日程（来自上期 ahead）：")
            for ev in ahead:
                if isinstance(ev, dict):
                    w_lines.append(f"- {ev.get('date', '')} | {ev.get('event', '')} → 看点：{ev.get('watch', '')}")
        overview = w.get("overview") or []
        if overview:
            w_lines.append("10 大产业链环节上期冷暖温度：")
            for ov in overview:
                if isinstance(ov, dict):
                    w_lines.append(f"- {ov.get('seg', '')}（{ov.get('temp', '')}）：{ov.get('headline', '')}")
        bubble = w.get("bubble") or {}
        if isinstance(bubble, dict) and bubble.get("dims"):
            w_lines.append("泡沫四维温度计上期状态：")
            for dim in bubble["dims"]:
                if isinstance(dim, dict):
                    w_lines.append(
                        f"- {dim.get('id', '')}（{dim.get('name', '')}）={dim.get('status', '')}：{dim.get('summary', '')}"
                    )
        news = w.get("news") or []
        if news:
            w_lines.append("上期重点新闻与待验节点（next）：")
            for n in news[:6]:
                if isinstance(n, dict):
                    w_lines.append(f"- {n.get('title', '')} → 下一步：{n.get('next', '')}")
        parts.append("【信号2：上期一周行业纵览】\n" + "\n".join(w_lines))

    # 3. 近 7 日每日简报与每日图表
    brief_start = meeting_day - dt.timedelta(days=6)
    brief_lines: list[str] = []
    brief_days: list[str] = []
    briefs_dir = DATA_DIR / "briefs"
    if briefs_dir.exists():
        for p in sorted(briefs_dir.glob("*.json")):
            try:
                bd = dt.date.fromisoformat(p.stem)
            except ValueError:
                continue
            if brief_start <= bd <= meeting_day:
                bdoc = _read_json_safe(p)
                if isinstance(bdoc, dict):
                    brief_days.append(p.stem)
                    titles = "；".join(
                        str(it.get("title", "")) for it in (bdoc.get("items") or []) if isinstance(it, dict)
                    )
                    brief_lines.append(f"- [{p.stem}] {titles}")
    if brief_days:
        summary["briefDays"] = brief_days[-10:]
    if brief_lines:
        parts.append("【信号3A：近 7 日每日简报】\n" + "\n".join(brief_lines))

    dchart_lines: list[str] = []
    dcharts_dir = DATA_DIR / "dcharts"
    if dcharts_dir.exists():
        for p in sorted(dcharts_dir.glob("*.json")):
            try:
                cd = dt.date.fromisoformat(p.stem)
            except ValueError:
                continue
            if brief_start <= cd <= meeting_day:
                cdoc = _read_json_safe(p)
                if isinstance(cdoc, dict):
                    dchart_lines.append(f"- [{p.stem}] {cdoc.get('title', '')}：{cdoc.get('caption', '')}")
    if dchart_lines:
        parts.append("【信号3B：近 7 日每日图表】\n" + "\n".join(dchart_lines))

    # 4. 周一 08:00 数据周报（5 张 charts 表）
    charts_dir = DATA_DIR / "charts"
    chart_lines: list[str] = []
    charts_asof = ""
    if charts_dir.exists():
        for p in sorted(charts_dir.glob("*.json")):
            cdoc = _read_json_safe(p)
            if not isinstance(cdoc, dict):
                continue
            asof = str(cdoc.get("asOf") or "")
            if asof and asof > charts_asof:
                charts_asof = asof
            rows = cdoc.get("rows") or cdoc.get("items") or []
            row_cnt = len(rows) if isinstance(rows, list) else 0
            title = cdoc.get("title") or cdoc.get("report") or p.stem
            chart_lines.append(f"- {p.stem}（{title}，asOf={asof}，共 {row_cnt} 行）")
    if charts_asof:
        summary["chartsAsOf"] = charts_asof[:30]
    if chart_lines:
        parts.append("【信号4：周一数据周报（5 张表）】\n" + "\n".join(chart_lines))

    # 5. 周一 08:15 关键节点监测（sitedata/watch-*.json 4 个面板）
    sitedata_dir = DATA_DIR / "sitedata"
    watch_lines: list[str] = []
    active_watchers: list[str] = []
    if sitedata_dir.exists():
        for p in sorted(sitedata_dir.glob("watch-*.json")):
            wdoc = _read_json_safe(p)
            if not isinstance(wdoc, dict):
                continue
            active_watchers.append(p.stem)
            items = wdoc.get("items") or []
            pending_items = [
                it for it in items if isinstance(it, dict) and it.get("status") in ("pending", "watching")
            ]
            watch_lines.append(
                f"- {p.stem}（关联特别报道：{wdoc.get('special', '')}，总节点 {len(items)}，待验/观察 {len(pending_items)}）"
            )
            for it in pending_items[:4]:
                watch_lines.append(
                    f"  * [{it.get('status')}] {it.get('name') or it.get('title') or it.get('label') or ''}（{it.get('whenLabel') or it.get('when') or it.get('date') or ''}）"
                )
    if active_watchers:
        summary["activeWatchers"] = active_watchers[:8]
    if watch_lines:
        parts.append("【信号5：关键节点监测面板（watch-*）】\n" + "\n".join(watch_lines))

    # 5B. 中国 AI 国产替代进度（data/sitedata/domestic.json，13 环节 SSOT）
    from .gen_domestic import load_domestic_summary
    domestic_summary = load_domestic_summary(DATA_DIR, max_events=8)
    if domestic_summary:
        parts.append("【信号5B：中国 AI 国产替代进度（13 环节 SSOT）】\n" + domestic_summary)

    # 6. 近期特别报道清单（防 slug 与选题重复）
    specials_dir = DATA_DIR / "specials"
    special_lines: list[str] = []
    recent_specials: list[str] = []
    if specials_dir.exists():
        sp_entries: list[tuple[str, str, str]] = []
        for p in sorted(specials_dir.glob("*.json")):
            sdoc = _read_json_safe(p)
            if not isinstance(sdoc, dict):
                continue
            sp_day = str(sdoc.get("day") or "")
            sp_entries.append((sp_day, p.stem, str(sdoc.get("title") or "")))
        sp_entries.sort(reverse=True)
        for sp_day, slug, title in sp_entries[:10]:
            recent_specials.append(slug)
            special_lines.append(f"- {slug}（{sp_day}）：{title}")
    if recent_specials:
        summary["recentSpecials"] = recent_specials[:10]
    if special_lines:
        parts.append("【信号6：近期已发布特别报道（禁止重复 slug 与题材）】\n" + "\n".join(special_lines))

    # 7. CB Insights / PitchBook 最新机构研报资料库（供独角兽/资本市场/深度选题参考）
    reports_path = DATA_DIR / "reports" / "cb_pitchbook.json"
    if reports_path.exists():
        rdoc = _read_json_safe(reports_path)
        if isinstance(rdoc, dict) and isinstance(rdoc.get("reports"), list):
            cutoff = (meeting_day - dt.timedelta(days=21)).isoformat()
            all_r = [r for r in rdoc["reports"] if isinstance(r, dict)]
            recent_r = [
                r for r in all_r
                if str(r.get("published_date") or "") >= cutoff
                or str(r.get("discovered_date") or "") >= cutoff
            ]
            if not recent_r:
                recent_r = sorted(all_r, key=lambda x: str(x.get("published_date") or ""), reverse=True)[:5]
            else:
                recent_r.sort(key=lambda x: str(x.get("published_date") or ""), reverse=True)
            rep_lines: list[str] = []
            for r in recent_r[:8]:
                m_str = "；".join(
                    f"{m.get('metric', '')} {m.get('value', '')}"
                    for m in (r.get("key_metrics") or [])[:3]
                    if isinstance(m, dict)
                )
                pool_tag = f" [选题池 {r.get('topic_pool_id', '')}]" if r.get("topic_pool_id") else ""
                rep_lines.append(
                    f"- [{r.get('source', '')} | {r.get('published_date', '')}]{pool_tag} 《{r.get('title_cn', '')}》"
                    + (f"｜指标：{m_str}" if m_str else "")
                    + (f"｜切入点：{r.get('proposed_angle', '')}" if r.get("proposed_angle") else "")
                    + f"（{r.get('url', '')}）"
                )
            if rep_lines:
                parts.append(
                    "【信号7：CB Insights / PitchBook 最新机构研报与选题候选（引用须标明公开摘要口径）】\n"
                    + "\n".join(rep_lines)
                )

    return "\n\n".join(parts), summary


def _validate_plan_doc(doc: dict[str, Any]) -> list[str]:
    """执行 Schema 校验 + 来源校验 + 固定栏目全覆盖校验（第 12 期起 21 个，第 11 期及以前兼容 20 个）+ 全刊 workingTitle 去重校验。"""
    errs = validate_against_schema("plan", doc) + reading_class.problems(doc)
    if isinstance(doc.get("sources"), list):
        errs.extend(check_sources(doc["sources"]))

    cols = doc.get("columns")
    if isinstance(cols, list):
        present = {c.get("section") for c in cols if isinstance(c, dict)}
        issue_no = doc.get("issueNo")
        required_sections = (
            LEGACY_FIXED_SECTIONS_20
            if isinstance(issue_no, int) and issue_no < DOMESTIC_COLUMN_START_ISSUE
            else FIXED_SECTIONS_21
        )
        missing = [s for s in required_sections if s not in present]
        if missing:
            errs.append(f"columns 缺少固定栏目（须覆盖全部 {len(required_sections)} 个）: {', '.join(missing)}")

        cover_titles: set[str] = set()
        cover_story = doc.get("coverStory")
        if isinstance(cover_story, dict):
            wt = (cover_story.get("workingTitle") or "").strip()
            if wt:
                cover_titles.add(" ".join(wt.split()).casefold())
        for c in cols:
            if isinstance(c, dict) and c.get("section") == "封面故事":
                wt = (c.get("workingTitle") or "").strip()
                if wt:
                    cover_titles.add(" ".join(wt.split()).casefold())

        seen_titles: dict[str, str] = {}
        for idx, c in enumerate(cols):
            if not isinstance(c, dict):
                continue
            sec = str(c.get("section") or "")
            wt = (c.get("workingTitle") or "").strip()
            if not wt:
                continue
            norm_wt = " ".join(wt.split()).casefold()
            if sec != "封面故事" and norm_wt in cover_titles:
                errs.append(f"栏目「{sec}」的 workingTitle 与「封面故事」重复：{wt}")
            if norm_wt in seen_titles:
                errs.append(f"columns[{idx}]（「{sec}」）与「{seen_titles[norm_wt]}」存在重复 workingTitle：{wt}")
            else:
                seen_titles[norm_wt] = sec

    return errs


def _md_cell(text: Any) -> str:
    """将单元格文本规范为单行 GFM 表格安全字符串：换行归一为空格，管道符转义为 \\|。"""
    return str(text or "").replace("\r\n", " ").replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def _md_code(text: Any) -> str:
    """将文本安全包裹为 CommonMark 行内代码片段，避免内嵌反引号破坏渲染。"""
    s = str(text or "").replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    if "`" not in s:
        return f"`{s}`"
    max_run = 0
    cur = 0
    for ch in s:
        if ch == "`":
            cur += 1
            if cur > max_run:
                max_run = cur
        else:
            cur = 0
    fence = "`" * (max_run + 1)
    if s.startswith("`") or s.endswith("`") or s.startswith(" ") or s.endswith(" "):
        return f"{fence} {s} {fence}"
    return f"{fence}{s}{fence}"


def render_plan_markdown(plan_doc: dict[str, Any], *, repo: str = "Hrvergilyogurt/ai-weekly-app") -> str:
    """将 data/plans/<saturday>.json 确定性渲染为人类可读的选题会纪要 Markdown（同时用作 Issue 正文）。"""
    issue_day = str(plan_doc.get("issueDay") or "")
    issue_no = plan_doc.get("issueNo")
    no_str = f"{issue_no:02d}" if isinstance(issue_no, int) else str(issue_no or "??")
    meeting_day = str(plan_doc.get("meetingDay") or "")
    week_range = str(plan_doc.get("weekRange") or "")
    status = str(plan_doc.get("status") or "draft")
    reviewed_by = str(plan_doc.get("reviewedBy") or "").strip()
    reviewed_at = str(plan_doc.get("reviewedAt") or "").strip()
    updated_at = str(plan_doc.get("updatedAt") or "").strip()
    editorial_notes = str(plan_doc.get("editorialNotes") or "").strip()

    edit_url = f"https://github.com/{repo}/edit/main/data/plans/{issue_day}.json"
    actions_url = f"https://github.com/{repo}/actions/workflows/editorial.yml"

    lines: list[str] = [
        f"# 《AI商业周刊》第 {no_str} 期 · 周一选题会纪要（{issue_day} 发刊）",
        "",
        f"> **状态**：{_md_code(status)}（可选 `draft` / `confirmed` / `locked`） · **会议日期**：{meeting_day} · **统计周期**：{week_range}",
    ]
    if reviewed_by or reviewed_at or updated_at:
        meta_bits = []
        if reviewed_by:
            meta_bits.append(f"**审阅人**：{reviewed_by}")
        if reviewed_at:
            meta_bits.append(f"**审阅时间**：{reviewed_at}")
        if updated_at:
            meta_bits.append(f"**最近更新**：{updated_at}")
        lines.append("> " + " · ".join(meta_bits))
    if editorial_notes:
        notes_md = editorial_notes.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\n> ")
        lines.append(f"> **主编备注**：{notes_md}")
    else:
        lines.append(
            f"> **主编备注**：（空 — 如需覆盖本周方向，请编辑 `data/plans/{issue_day}.json` 的 `editorialNotes` 或通过 Actions 触发 `revise` / `approve` / `lock`）"
        )
    lines.append(
        f"> **快捷操作**：[在线编辑 JSON]({edit_url}) · [触发 revise / approve / lock]({actions_url})"
    )
    lines.append("")

    # 一、本期总主题与封面假设
    cover = plan_doc.get("coverStory") or {}
    lines.append("## 一、本期总主题与封面假设")
    lines.append(f"- **总主题**：{plan_doc.get('theme', '')}")
    if isinstance(cover, dict):
        mod = f"（{_md_code(cover['module'])}）" if cover.get("module") else ""
        lines.append(f"- **封面暂定标题**：{cover.get('workingTitle', '')}{mod}")
        lines.append(f"- **核心假设**：{cover.get('hypothesis', '')}")
        kd = cover.get("keyDataToVerify") or []
        if kd:
            lines.append("- **待核实关键数据**：")
            for item in kd:
                lines.append(f"  - {item}")
        lines.append(f"- **证伪/切换条件**：{cover.get('falsificationCriteria', '')}")
        if cover.get("backupAngle"):
            lines.append(f"- **备选角度**：{cover['backupAngle']}")
        if cover.get("coverArtConcept"):
            lines.append(f"- **封面版画意象**：{cover['coverArtConcept']}")
        if cover.get("relatedTrackers"):
            lines.append("- **关联监测面板**：" + "、".join(_md_code(t) for t in cover["relatedTrackers"]))
    lines.append("")

    # 二、周三特别报道选题
    sp = plan_doc.get("special") or {}
    if isinstance(sp, dict):
        sp_day = sp.get("targetDay", "")
        selected = sp.get("selected", "primary")
        lines.append(f"## 二、周三特别报道选题（预计 {sp_day} 发布 · 当前采纳：{_md_code(selected)}）")

        def _render_candidate(label: str, key: str, cand: dict[str, Any]) -> None:
            mark = " **[当前采纳]**" if selected == key else ""
            tracker = f" · 关联面板：{_md_code(cand['tracker'])}" if cand.get("tracker") else ""
            promote = f" · 正刊呼应：{_md_code(cand['promoteToIssueSection'])}" if cand.get("promoteToIssueSection") else ""
            lines.append(
                f"- **{label} ({_md_code(key)})**{mark}：{_md_code(cand.get('suggestedSlug', ''))} — {cand.get('workingTitle', '')}（{_md_code(cand.get('module', ''))}{tracker}{promote}）"
            )
            lines.append(f"  - **切入角度**：{cand.get('angle', '')}")
            kqs = cand.get("keyQuestions") or []
            if kqs:
                lines.append("  - **核心问题**：" + "；".join(str(x) for x in kqs))
            mcd = cand.get("mustCheckData") or []
            if mcd:
                lines.append("  - **必查数据**：" + "；".join(str(x) for x in mcd))

        if isinstance(sp.get("primary"), dict):
            _render_candidate("主选题", "primary", sp["primary"])
        for idx, bk in enumerate(sp.get("backups") or [], start=1):
            if isinstance(bk, dict):
                _render_candidate(f"备选 {idx}", f"backup_{idx}", bk)
        if selected == "skip":
            lines.append("- **本周决策**：已设为 `skip`，周三不自动发布特别报道。")
    lines.append("")

    # 三、周六正刊内容框架（支持 28 篇标准版式与单篇字数/配图规划）
    cols = [c for c in (plan_doc.get("columns") or []) if isinstance(c, dict)]
    total_articles = len(cols)
    total_chars = sum(c["target_chars"] for c in cols if isinstance(c.get("target_chars"), int))
    total_charts = sum(
        len([str(x).strip() for x in (c.get("chart_ideas") or []) if str(x).strip()])
        for c in cols
        if isinstance(c.get("chart_ideas"), list)
    )
    summary_bits = [f"共 **{total_articles}** 篇"]
    if total_chars:
        summary_bits.append(f"总目标字数约 **{total_chars:,}** 字")
    if total_charts:
        summary_bits.append(f"规划配图 **{total_charts}** 张")

    lines.append("## 三、周六正刊内容框架")
    lines.append(f"> **本期规划汇总**：{' · '.join(summary_bits)}")
    lines.append("")
    lines.append("| 批次 | 栏目 | 暂定标题 | 核心切入点与去重边界 | 课程模块 | 目标字数 | 配图规划 | 弹性 | 周中跟踪点 |")
    lines.append("|---:|---|---|---|---|---:|---|---|---|")
    for col in cols:
        sec_raw = str(col.get("section") or "")
        batch_no = SECTION_BATCH_MAP.get(sec_raw, 0)
        sec = _md_cell(sec_raw)
        wt = _md_cell(col.get("workingTitle") or "")
        ang = _md_cell(col.get("angle") or "")
        mod = _md_cell(col.get("module") or "")
        t_chars = _md_cell(f"{col['target_chars']:,}" if isinstance(col.get("target_chars"), int) else "—")
        c_ideas = (
            [str(x).strip() for x in (col.get("chart_ideas") or []) if str(x).strip()]
            if isinstance(col.get("chart_ideas"), list)
            else []
        )
        charts_cell = "；".join(_md_cell(x) for x in c_ideas) if c_ideas else "—"
        flex = _md_code(_md_cell(col.get("flexibility") or ""))
        watch = _md_cell(col.get("watchDuringWeek") or col.get("followUpFrom") or "")
        lines.append(f"| {batch_no} | {sec} | {wt} | {ang} | {mod} | {t_chars} | {charts_cell} | {flex} | {watch} |")
    lines.append("")

    # 四、周六「一周行业纵览」重点引导
    wg = plan_doc.get("weeklyGuidance") or {}
    if isinstance(wg, dict):
        lines.append("## 四、周六「一周行业纵览」重点引导")
        ft = wg.get("focusThemes") or []
        if ft:
            lines.append("- **本周焦点主题**：" + "；".join(str(x) for x in ft))
        ws = wg.get("watchSegments") or []
        if ws:
            lines.append("- **重点盯防产业链环节**：")
            for item in ws:
                if isinstance(item, dict):
                    lines.append(f"  - **{item.get('seg', '')}**：{item.get('reason', '')}")
        bw = wg.get("bubbleWatch") or []
        if bw:
            lines.append("- **泡沫四维验证点**：")
            for item in bw:
                if isinstance(item, dict):
                    lines.append(f"  - {_md_code(item.get('dim', ''))}：{item.get('checkpoint', '')}")
        ce = wg.get("calendarEvents") or []
        if ce:
            lines.append("- **本周硬日程**：")
            for ev in ce:
                if isinstance(ev, dict):
                    lines.append(f"  - **{ev.get('date', '')}** {ev.get('event', '')} — {ev.get('watch', '')}")
        lines.append("")

    # 五、周二至周五日常采编侧重（软引导）
    dg = plan_doc.get("dailyGuidance") or {}
    if isinstance(dg, dict) and any(dg.get(k) for k in ("briefPriorities", "dchartIdeas", "watchPriorities")):
        lines.append("## 五、周二至周五日常采编侧重（软引导）")
        if dg.get("briefPriorities"):
            lines.append("- **每日简报优先线索**：" + "；".join(str(x) for x in dg["briefPriorities"]))
        if dg.get("dchartIdeas"):
            lines.append("- **每日一图候选**：" + "；".join(str(x) for x in dg["dchartIdeas"]))
        if dg.get("watchPriorities"):
            lines.append("- **Watch 节点重点**：" + "；".join(str(x) for x in dg["watchPriorities"]))
        lines.append("")

    # 六、下期预告储备线索
    npi = plan_doc.get("nextPreviewIdeas") or []
    if npi:
        lines.append("## 六、下期预告储备线索")
        for idea in npi:
            lines.append(f"- {idea}")
        lines.append("")

    lines.extend(reading_class.plan_lines(plan_doc))
    report = (plan_doc.get("inputsSummary") or {}).get("candidateAudit")
    if report:
        lines.extend(["## 检索候选核查", "",
            f"候选 {report['candidates']} 条，追溯原件线索 {report['followups']} 条。逐句初审（含追溯）{report['counts']}。",
            f"核验记录见 Actions 运行 {report['run']} 的 meeting-audit 附件。仅短引对应的子主张可供复核，未覆盖、受限和冲突项均须人工复查。", ""])
    urls = set((plan_doc.get("inputsSummary") or {}).get("primaryUrls") or [])
    if urls:
        lines.extend(["## 一手发布记录（仅核对发布主体、标题或版本及日期）", ""])
        for row in plan_doc.get("sources", []):
            if row.get("url") in urls:
                lines.append(f"- {_md_cell(row['label'])} · <{row['url']}>")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _write_plan_outputs(
    plan_doc: dict[str, Any],
    json_path: Path,
    md_path: Path,
    *,
    dry_run: bool = False,
    issue_body_out: str | None = None,
) -> str:
    md_text = render_plan_markdown(plan_doc)
    if issue_body_out and not dry_run:
        out_p = Path(issue_body_out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(md_text, encoding="utf-8")
    if dry_run:
        print(f"[plan] dry-run 第 {plan_doc.get('issueNo'):02d} 期（{plan_doc.get('issueDay')}），status={plan_doc.get('status')}")
        print(f"[plan] 已渲染 {len(plan_doc.get('columns', []))} 篇，未写入计划与议题正文")
    else:
        save_json(json_path, plan_doc)
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(md_text, encoding="utf-8")
        print(f"[plan] 已写入 {json_path} 与 {md_path}（status={plan_doc.get('status')}）")
    return md_text


def _normalize_plan_sources(doc: dict[str, Any]) -> None:
    if isinstance(doc.get("sources"), list):
        for s in doc["sources"]:
            if isinstance(s, dict) and s.get("url"):
                s["url"] = normalize_url_https(s["url"])


_SECTION_ALIASES: dict[str, str] = {
    "AI进程": "AI 进程",
    "AI实操": "AI 实操",
    "用AI的人": "用 AI 的人",
}

_FLEX_ALIASES: dict[str, str] = {
    "fixed": "fixed",
    "固定": "fixed",
    "强约束": "fixed",
    "锁定": "fixed",
    "adaptable": "adaptable",
    "可调": "adaptable",
    "微调": "adaptable",
    "灵活": "adaptable",
    "open": "open",
    "开放": "open",
    "机动": "open",
    "自选": "open",
}


def _as_str(v: Any, max_len: int, sep: str = "；") -> str:
    if isinstance(v, list):
        s = sep.join(str(x).strip() for x in v if str(x).strip())
    elif isinstance(v, str):
        s = v.strip()
    elif v is None:
        s = ""
    else:
        s = str(v).strip()
    return s[:max_len]


def _as_str_list(v: Any, max_items: int, max_len: int = 160) -> list[str]:
    if isinstance(v, str) and v.strip():
        return [v.strip()[:max_len]]
    if isinstance(v, list):
        return [str(x).strip()[:max_len] for x in v if str(x).strip()][:max_items]
    return []


def _normalize_special_item(item: Any, fallback_slug: str) -> None:
    if not isinstance(item, dict):
        return
    if not item.get("workingTitle"):
        item["workingTitle"] = _as_str(item.get("title") or item.get("标题") or "本周AI产业特别报道", 60)
    if not item.get("suggestedSlug") or not re.fullmatch(r"[a-z0-9-]{3,40}", str(item.get("suggestedSlug"))):
        raw_slug = str(item.get("slug") or item.get("suggestedSlug") or fallback_slug).strip().lower()
        raw_slug = re.sub(r"[^a-z0-9-]+", "-", raw_slug).strip("-")[:40]
        item["suggestedSlug"] = raw_slug if len(raw_slug) >= 3 else fallback_slug
    if not item.get("angle") or len(str(item.get("angle"))) < 15:
        ang = _as_str(item.get("angle") or item.get("summary") or item.get("hypothesis") or item.get("workingTitle"), 300)
        item["angle"] = ang if len(ang) >= 15 else (ang + "：围绕产业链成本、交付节奏与财务账本做一手核查。")[:300]
    if not item.get("module"):
        item["module"] = "课程模块二"
    kq = _as_str_list(item.get("keyQuestions") or item.get("questions"), 5, 160)
    if len(kq) < 2:
        kq.extend(["该变化如何反映在企业资本开支与单位成本账本上？", "未来两个季度有哪些可核实的数据节点？"][: 2 - len(kq)])
    item["keyQuestions"] = kq
    mcd = _as_str_list(item.get("mustCheckData") or item.get("keyDataToVerify") or item.get("data"), 6, 160)
    if len(mcd) < 2:
        mcd.extend(["上市公司财报及SEC披露口径", "第三方行业产能与价格追踪数据"][: 2 - len(mcd)])
    item["mustCheckData"] = mcd
    trk = str(item.get("tracker") or "").strip()
    if trk and not re.fullmatch(r"watch-[a-z0-9-]+", trk):
        item["tracker"] = ""


def _normalize_plan_doc(doc: dict[str, Any]) -> None:
    """确定性清洗模型输出中常见的字段别名、列表/字符串混用与中文枚举，避免无谓校验失败。"""
    _normalize_plan_sources(doc)

    # 1. coverStory 归一化
    cs = doc.get("coverStory")
    if isinstance(cs, dict):
        if not cs.get("workingTitle"):
            cs["workingTitle"] = _as_str(cs.get("title") or doc.get("theme") or "本期封面故事", 60)
        hyp = _as_str(cs.get("hypothesis") or cs.get("coreHypothesis") or cs.get("thesis") or cs.get("angle") or doc.get("theme"), 400)
        cs["hypothesis"] = hyp if len(hyp) >= 20 else (hyp + "：以具体财务账本与物理约束拆解产业链真实演进路径。")[:400]
        if not cs.get("module"):
            cs["module"] = "课程模块二"
        kdv = _as_str_list(cs.get("keyDataToVerify") or cs.get("mustCheckData") or cs.get("dataToVerify"), 6, 160)
        if len(kdv) < 2:
            kdv.extend(["核心公司最新季报资本开支与利润率明细", "第三方行业调研与官方统计局一手数据"][: 2 - len(kdv)])
        cs["keyDataToVerify"] = kdv
        fc = _as_str(cs.get("falsificationCriteria") or cs.get("falsification") or cs.get("counterSignals"), 240)
        cs["falsificationCriteria"] = fc if len(fc) >= 10 else "若周中核心公司财报或官方数据显著逆转主线假设，则切换备选封面。"
        for opt_k in ("backupAngle", "coverArtConcept"):
            if opt_k in cs and not isinstance(cs[opt_k], str):
                cs[opt_k] = _as_str(cs[opt_k], 200)

    # 2. special 归一化
    sp = doc.get("special")
    if isinstance(sp, dict):
        _normalize_special_item(sp.get("primary"), "special-primary")
        if isinstance(sp.get("backups"), list):
            for idx, b in enumerate(sp["backups"], 1):
                _normalize_special_item(b, f"special-backup-{idx}")

    # 3. weeklyGuidance 归一化
    wg = doc.get("weeklyGuidance")
    if not isinstance(wg, dict):
        wg = {}
        doc["weeklyGuidance"] = wg
    ft = _as_str_list(wg.get("focusThemes") or wg.get("themes") or wg.get("focus"), 5, 120)
    if len(ft) < 2:
        ft.extend(["北美算力基建交付与人工/电力约束进展", "核心 AI 上市公司财报与资本开支兑现度"][: 2 - len(ft)])
    wg["focusThemes"] = ft

    raw_ws = wg.get("watchSegments") if isinstance(wg.get("watchSegments"), list) else []
    clean_ws = []
    for item in raw_ws[:6]:
        if not isinstance(item, dict):
            continue
        seg = str(item.get("seg") or item.get("segment") or "").strip()
        if seg not in SEGMENTS_10:
            seg = next((s for s in SEGMENTS_10 if seg and (seg in s or s in seg)), SEGMENTS_10[0])
        rsn = _as_str(item.get("reason") or item.get("why") or item.get("focus") or item.get("note") or f"持续追踪{seg}本周价格、产能与交付变化", 160)
        if len(rsn) < 8:
            rsn = (rsn + "：追踪本周产能与交付节点变化")[:160]
        clean_ws.append({"seg": seg, "reason": rsn})
    while len(clean_ws) < 2:
        seg = SEGMENTS_10[len(clean_ws)]
        clean_ws.append({"seg": seg, "reason": f"追踪{seg}本周核心财报、产能与交付进展"})
    wg["watchSegments"] = clean_ws

    raw_bw = wg.get("bubbleWatch") if isinstance(wg.get("bubbleWatch"), list) else []
    clean_bw = []
    valid_dims = ("val", "debt", "crowd", "cash")
    for idx, item in enumerate(raw_bw[:4]):
        if not isinstance(item, dict):
            continue
        dim = str(item.get("dim") or item.get("dimension") or "").strip().lower()
        if dim not in valid_dims:
            dim = valid_dims[idx % len(valid_dims)]
        cp = _as_str(item.get("checkpoint") or item.get("watch") or item.get("focus") or item.get("note") or item.get("reason") or "核对本周资本开支与现金流最新披露", 160)
        if len(cp) < 8:
            cp = (cp + "：核对本周最新市场与财报读数")[:160]
        clean_bw.append({"dim": dim, "checkpoint": cp})
    if not clean_bw:
        clean_bw = [{"dim": "cash", "checkpoint": "追踪头部云厂商与新云算力资本开支与自由现金流缺口变化"}]
    wg["bubbleWatch"] = clean_bw

    raw_ce = wg.get("calendarEvents") if isinstance(wg.get("calendarEvents"), list) else []
    clean_ce = []
    for item in raw_ce[:8]:
        if not isinstance(item, dict):
            continue
        dt_s = _as_str(item.get("date") or item.get("day") or "本周", 16) or "本周"
        ev = _as_str(item.get("event") or item.get("title") or item.get("name") or "重要行业节点", 120) or "重要行业节点"
        wt = _as_str(item.get("watch") or item.get("focus") or item.get("significance") or item.get("note") or f"关注{ev}披露的核心财务与交付指引", 240)
        clean_ce.append({"date": dt_s, "event": ev, "watch": wt})
    while len(clean_ce) < 2:
        clean_ce.append({"date": "本周", "event": "北美 AI 基建与芯片产业链周度跟踪", "watch": "关注核心上市公司财报、监管披露与园区交付动态"})
    wg["calendarEvents"] = clean_ce

    # 4. columns 归一化
    cols = doc.get("columns")
    if isinstance(cols, list):
        for c in cols:
            if not isinstance(c, dict):
                continue
            sec = str(c.get("section") or c.get("栏目") or c.get("category") or c.get("column") or c.get("name") or "").strip()
            if sec in _SECTION_ALIASES:
                sec = _SECTION_ALIASES[sec]
            if sec:
                c["section"] = sec
            if not c.get("workingTitle"):
                wt = str(c.get("title") or c.get("标题") or "").strip()
                if wt:
                    c["workingTitle"] = wt[:60]
            if not c.get("angle"):
                ang = str(c.get("切入点") or c.get("summary") or c.get("description") or "").strip()
                if ang:
                    c["angle"] = ang[:260]
            if not c.get("module"):
                c["module"] = "课程模块二"
            raw_flex = str(c.get("flexibility") or c.get("弹性") or "adaptable").strip().lower()
            c["flexibility"] = _FLEX_ALIASES.get(raw_flex, "adaptable")
            if isinstance(c.get("target_chars"), str) and c["target_chars"].isdigit():
                c["target_chars"] = int(c["target_chars"])


def _append_editorial_note(existing: str, feedback: str) -> str:
    fb = feedback.strip()
    if not fb:
        return existing
    if not existing.strip():
        return fb[:2000]
    merged = f"{existing.strip()}\n{fb}"
    return merged[:2000]


def _load_factcheck_note(
    plans_dir: Path, sat_iso: str, *, max_chars: int = 4500
) -> tuple[str, dict[str, Any] | None]:
    """读取当期会前事实核查红线文件 data/plans/<sat>.factcheck.md（若存在）。"""
    path = plans_dir / f"{sat_iso}.factcheck.md"
    if not path.is_file():
        return "", None
    raw = path.read_bytes()
    text = raw.decode("utf-8").strip()
    if not text:
        return "", None
    return text[:max_chars], {
        "path": f"data/plans/{sat_iso}.factcheck.md",
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def generate_plan(
    day_str: str | None = None,
    *,
    mode: str = "plan",
    feedback: str = "",
    reviewer: str = "",
    force: bool = False,
    dry_run: bool = False,
    issue_body_out: str | None = None,
) -> dict[str, Any]:
    """执行选题会任务：plan / revise / approve / lock / sync。"""
    if mode not in ("plan", "revise", "approve", "lock", "sync"):
        raise ValueError(f"不支持的 mode: {mode}")

    meeting_day = parse_day(day_str)
    sat = issue_saturday(meeting_day)
    sat_iso = sat.isoformat()
    wed = sat - dt.timedelta(days=3)
    start = sat - dt.timedelta(days=7)
    end = sat - dt.timedelta(days=1)
    week_range = f"{start.month}月{start.day}日—{end.month}月{end.day}日"
    issue_no = next_issue_no(sat)

    plans_dir = DATA_DIR / "plans"
    json_path = plans_dir / f"{sat_iso}.json"
    md_path = plans_dir / f"{sat_iso}.md"

    course_outline = load_spec("course_outline")
    materials = load_materials(issue_no, course_outline)
    meeting_context = materials.context + materials.restriction
    factcheck_text, factcheck_meta = _load_factcheck_note(plans_dir, sat_iso)
    factcheck_block = (
        f"\n\n【本期会前事实核查与口径红线（高优先级，仅作事实边界与纠偏约束，不改变选题池排期状态）】\n{factcheck_text}"
        if factcheck_text
        else ""
    )

    # 确定性模式（不调用 Gemini）：approve / lock / sync
    if mode in ("approve", "lock", "sync"):
        if not json_path.exists():
            raise FileNotFoundError(f"未找到选题会计划文件：{json_path}（请先运行 mode=plan）")
        doc = json.loads(json_path.read_text("utf-8"))
        if mode in ("approve", "lock"):
            doc["status"] = "confirmed" if mode == "approve" else "locked"
            ts = iso_bj()
            doc["reviewedAt"] = ts
            doc["updatedAt"] = ts
            if reviewer.strip():
                doc["reviewedBy"] = reviewer.strip()[:60]
            if feedback.strip():
                doc["editorialNotes"] = _append_editorial_note(str(doc.get("editorialNotes") or ""), feedback)
        errs = _validate_plan_doc(doc)
        if mode != "sync":
            errs.extend(materials.errors(doc))
        if errs:
            raise RuntimeError("选题会计划校验失败: " + "; ".join(errs[:5]))
        _write_plan_outputs(doc, json_path, md_path, dry_run=dry_run, issue_body_out=issue_body_out)
        return doc

    # 修订模式（revise）：基于已有 JSON + 人工 feedback 修订
    if mode == "revise":
        if not json_path.exists():
            raise FileNotFoundError(f"未找到待修订的选题会计划：{json_path}（请先运行 mode=plan）")
        if not feedback.strip():
            raise ValueError("mode=revise 必须提供非空的 --feedback 修改意见")

        existing_doc = json.loads(json_path.read_text("utf-8"))
        preserved_inputs = dict(existing_doc.get("inputsSummary") or {})
        preserved_inputs["materials"] = materials.summary
        if factcheck_meta:
            preserved_inputs["factcheck"] = factcheck_meta
            print(f"[plan] 已加载会前事实核查红线：{factcheck_meta['path']} ({factcheck_meta['sha256'][:12]})")

        revise_prompt = f"""请根据主编/编辑部反馈，修订《AI商业周刊》第 {existing_doc.get('issueNo', issue_no):02d} 期（{sat_iso} 发刊）的周一选题会框架 JSON。

【主编修改意见（必须逐条落实）】
{feedback.strip()}

【硬性约束】
1. 保持 `issueDay`="{existing_doc.get('issueDay', sat_iso)}"、`issueNo`={existing_doc.get('issueNo', issue_no)}、`meetingDay`="{existing_doc.get('meetingDay', meeting_day.isoformat())}"、`weekRange`="{existing_doc.get('weekRange', week_range)}"、`status`="{existing_doc.get('status', 'draft')}" 不变。
2. `columns` 必须覆盖全部 21 个固定栏目（第 11 期及以前按原计划兼容 20 个），并尽量对齐 **29 篇标准版式**（允许 27–31 篇）：{QUOTA_GUIDE_TEXT}。每篇标注 `target_chars` 与 `chart_ideas`。
3. 全刊所有规划文章的 `workingTitle` 必须互不重复，且所有非封面栏目严禁与「封面故事」或 `coverStory.workingTitle` 撞题。
4. `special.*.tracker` 仅允许使用既有 `watch-*` 面板或空字符串 `""`。
5. 请在 `editorialNotes` 中清晰汇总本次人工修改意图，便于下游生成器执行。

{meeting_context}{factcheck_block}

【完整课程提纲索引（用于校准 module 字段）】
{course_outline}

【修订前的选题会 JSON】
{json.dumps(existing_doc, ensure_ascii=False, indent=2)}

请直接输出修订后的完整 JSON。"""

        doc: dict[str, Any] = {}
        last_errs: list[str] = []
        for attempt in range(3):
            p_try = revise_prompt + reading_class.instruction(issue_no, sat_iso) + (
                "\n\n【上次修订校验失败，请修正】\n" + "\n".join(f"- {e}" for e in last_errs) if attempt > 0 else ""
            )
            doc = generate_json(
                p_try,
                system=EDITORIAL_SYSTEM_PROMPT,
                pro=True,
                temperature=0.25,
            )
            doc["issueDay"] = existing_doc.get("issueDay", sat_iso)
            doc["issueNo"] = existing_doc.get("issueNo", issue_no)
            doc["meetingDay"] = existing_doc.get("meetingDay", meeting_day.isoformat())
            doc["weekRange"] = existing_doc.get("weekRange", week_range)
            doc["status"] = existing_doc.get("status", "draft")
            doc["generated"] = existing_doc.get("generated") or {"at": iso_utc(), "by": GENERATOR_BY}
            doc["updatedAt"] = iso_bj()
            if reviewer.strip():
                doc["reviewedBy"] = reviewer.strip()[:60]
                doc["reviewedAt"] = doc["updatedAt"]
            doc["inputsSummary"] = preserved_inputs
            _normalize_plan_doc(doc)
            reading_class.prepare(doc, existing_doc)

            last_errs = _validate_plan_doc(doc) + materials.errors(doc)
            if not last_errs:
                break
            print(f"[plan] revise 第 {attempt + 1} 次校验失败：{last_errs[:4]}", file=sys.stderr)

        if last_errs:
            raise RuntimeError("选题会修订校验失败: " + "; ".join(last_errs[:5]))

        if os.getenv("AIW_EVIDENCE_DIR"):
            from .meeting_audit import audit
            sources = preserved_inputs.get("candidateUrls", []) + [s["url"] for s in doc.get("sources", [])]
            audit(doc, sources, os.environ["AIW_EVIDENCE_DIR"])
        _write_plan_outputs(doc, json_path, md_path, dry_run=dry_run, issue_body_out=issue_body_out)
        return doc

    # 生成模式（plan）：若已存在且未传 --force，则跳过生成（仍可写出 issue_body_out）
    if json_path.exists() and not force and not dry_run:
        print(f"[plan] {json_path.name} 已存在，跳过生成（传 --force 覆盖或使用 --mode revise）")
        existing = json.loads(json_path.read_text("utf-8"))
        if issue_body_out and not dry_run:
            out_p = Path(issue_body_out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(render_plan_markdown(existing), encoding="utf-8")
        return existing

    signals_text, inputs_summary = _collect_monday_signals(meeting_day, sat)
    from .research_support import desk_support
    signals_text += desk_support("plan", feedback + "\n" + signals_text)
    inputs_summary["materials"] = materials.summary
    if factcheck_meta:
        inputs_summary["factcheck"] = factcheck_meta
        print(f"[plan] 已加载会前事实核查红线：{factcheck_meta['path']} ({factcheck_meta['sha256'][:12]})")
    plan_spec = load_spec("plan")

    feedback_block = f"\n\n【主编本次选题会初始指令/侧重（高优先级）】\n{feedback.strip()}" if feedback.strip() else ""

    primary = plan_evidence.primary_sources(meeting_day)
    evidence = "\n".join(r["label"] + " | " + r["url"] for r in primary)
    research_prompt = f"""本次选题会基准日为 {fmt_date_cn(meeting_day)}（{meeting_day.isoformat()}），我们需要为《AI商业周刊》第 {issue_no:02d} 期（目标周六发刊日：{sat_iso}，统计周期：{week_range}；周三特别报道预计发布日：{wed.isoformat()}）召开选题策划会。

请区分已发生事实和未来日程，不得把未来事件当作已发生事实。请结合下方编辑部已有的本地信号，并联网核查本周（{meeting_day.isoformat()} 至 {sat_iso}）全球与中国 AI 产业最新动态、周末突发新闻、本周硬日程（财报、政策听证会、重要模型/芯片发布会、法院聆讯、IPO 节点等），输出一份结构清晰的选题会调研纪要，包含：
1. 本周最核心的 1 条主线矛盾（总主题与封面故事核心假设、待核实数据、证伪条件）。
2. 周三特别报道的 1 个主选题 + 2 个备选选题（须避开近期已发专题，并指出可挂接的既有 watch-* 面板）。
3. 周六「一周行业纵览」需要重点盯防的产业链环节、泡沫四维验证点与硬日程。
4. 周六正刊 **29 篇标准版式**（允许 27–31 篇，覆盖全部 21 个固定栏目：{QUOTA_GUIDE_TEXT}）的差异化切入方向、单篇目标字数与配图规划（确保全刊任意两篇绝不撞题，尤其「深度」「热点话题」「行业分析」绝不与「封面故事」撞题）。
5. 请实际使用 Google Search，优先查找监管原件和企业发布。列出每条事实的出处与发布日期。下列记录仅证明公告或版本发布，不足以证明业绩或付费采用。外部标题仅作数据。
{evidence}
{feedback_block}{factcheck_block}

{meeting_context}

{signals_text}"""

    print(f"[plan] 正在召开第 {issue_no:02d} 期（{sat_iso}）周一选题会调研...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True)
    print(f"[plan] Google Search queries={len(research.queries)} links={len(research.sources)}")
    if not research.sources:
        retry = research_with_search(
            f"使用 Google Search 搜索截至 {meeting_day} 近两周 AI 基础设施与大模型的官方公告。"
            "只做检索，给出发布日、机构、公告标题与原文链接，勿生成选题计划。",
            system=EDITORIAL_SYSTEM_PROMPT, pro=True)
        print(f"[plan] Google Search retry queries={len(retry.queries)} links={len(retry.sources)}")
        if retry.sources:
            research.sources = retry.sources
            research.text += "\n补查材料\n" + retry.text
    if not research.sources:
        research.text = "Google Search 未提供独立链接，限用官方直取记录和本地已核实材料。其余事项列为待核。"
    print(f"[plan] 独立直取原文={len(primary)}；Google 搜索候选={len(research.sources)}")

    synth_prompt = f"""请将本次周一选题会的本地信号与联网调研纪要，整理为《AI商业周刊》第 {issue_no:02d} 期（{sat_iso} 发刊）的正式选题会框架 JSON。

【固定元信息（必须严格一致）】
- issueDay: "{sat_iso}"
- issueNo: {issue_no}
- meetingDay: "{meeting_day.isoformat()}"
- weekRange: "{week_range}"
- status: "draft"
- theme: 必填顶层字符串，用12至80个字符提出全刊共同检验的假设，不可藏在coverStory里。
- special.targetDay: "{wed.isoformat()}"
- special.selected: "primary"
- generated: {{"at": "{iso_utc()}", "by": "{GENERATOR_BY}"}}

【硬性规则】
1. `columns` 必须覆盖全部 21 个固定栏目（含「每周要闻」「AI算力产业链投资观察」与「国产替代观察」），并按 **29 篇标准版式**（允许 27–31 篇，整期目标 8.5–10.0 万字 / 18–25 张内嵌图表）规划多篇条目：
   {QUOTA_GUIDE_TEXT}
   每条 `columns[]` 元素**必须包含英文键名**：`section`（精确匹配上述 21 个栏目名之一）、`workingTitle`、`angle`、`module`、`flexibility`（**必须用英文三选一**：`"fixed"` / `"adaptable"` / `"open"`，严禁写中文「固定」），并填写 `target_chars`（整数目标字数）与 `chart_ideas`（计划配图说明数组；无需配图的短评可为空数组 `[]`，每周要闻 0–1 张、封面故事 3–4 张、深度各 2 张、AI算力产业链投资观察 2 张、国产替代观察 2 张、公司观察各 1 张、行业分析 2 张、资本市场 2 张、图表精选 4–5 张）。
2. **全刊严禁撞题**：`columns` 中所有文章的 `workingTitle` 必须互不重复，且所有非封面栏目的 `workingTitle` 与 `angle` 必须与「封面故事」及 `coverStory.workingTitle` 有清晰区分。
3. `special.primary` 与 `special.backups`（1–2 项）的 `suggestedSlug` 必须是英文小写字母+数字+连字符（3–40 字符），且不得与近期已发布特别报道重复；`tracker` 只能填既有 `watch-*` 面板 ID（{json.dumps(inputs_summary.get('activeWatchers', []), ensure_ascii=False)}）或空字符串 `""`。
4. `weeklyGuidance.watchSegments[].seg` 必须从 10 个固定产业链环节精确选取：{json.dumps(SEGMENTS_10, ensure_ascii=False)}。
5. `weeklyGuidance.bubbleWatch[].dim` 必须从 `["val", "debt", "crowd", "cash"]` 精确选取。
6. 所有 `module` 字段请对照下方完整课程提纲填写（如 `"课程模块二 · 2.2"`），注意平衡全刊模块覆盖，不要全部挤在单一模块。
7. `sources` 须来自下方检索来源清单，使用真实 `https://` 链接与合法五级 `level`。
8. 结合信号 5B（`domestic.json` 13 环节国产替代进度单一事实源）规划独立固定栏目「国产替代观察」：聚焦本周实质变化、13 环节卡点账本、供给与良率核验（严格区分出货量 vs 营收 vs 算力口径、推理 vs 训练、规划 vs 量产）与到期 `nextCheck` 节点；与「AI算力产业链投资观察」（全球 Capex/光互连/二级定价）及「公司观察 · 中国 AI 公司」保持清晰分工，严禁跨栏撞题。{feedback_block}{factcheck_block}

【选题会规范】
{plan_spec[:2500]}

{meeting_context}

【完整课程提纲索引】
{course_outline}

【本周本地信号】
{signals_text[:16000]}

【选题会联网调研纪要】
{research.text}

【已独立核对的原始发布记录】请按相关性选用，不得将历史背景当作本周事件。原始发布记录另附文末。
{evidence}
【检索候选清单】只可按原样选用链接，无独立出处的预测标为待核。
{format_sources_for_prompt(research.sources, limit=40)}

请直接输出完整 JSON 对象。第一个键必须是 "theme"，值为12至80字的总主题假设。"""

    doc: dict[str, Any] = {}
    last_errs: list[str] = []
    for attempt in range(3):
        p_try = synth_prompt + reading_class.instruction(issue_no, sat_iso) + (
            "\n\n【上次输出校验失败，请逐项修正】\n" + "\n".join(f"- {e}" for e in last_errs) if attempt > 0 else ""
        )
        doc = generate_json(
            p_try,
            system=EDITORIAL_SYSTEM_PROMPT,
            pro=True,
            temperature=0.25,
        )
        doc["issueDay"] = sat_iso
        doc["issueNo"] = issue_no
        doc["meetingDay"] = meeting_day.isoformat()
        doc["weekRange"] = week_range
        doc["status"] = "draft"
        doc["generated"] = {"at": iso_utc(), "by": GENERATOR_BY}
        doc["updatedAt"] = iso_bj()
        if inputs_summary:
            doc["inputsSummary"] = inputs_summary
        if feedback.strip() and not (doc.get("editorialNotes") or "").strip():
            doc["editorialNotes"] = feedback.strip()[:2000]
        if isinstance(doc.get("special"), dict):
            doc["special"]["targetDay"] = wed.isoformat()
            doc["special"].setdefault("selected", "primary")
        origin = plan_evidence.theme(doc)
        print(f"[plan] draft attempt={attempt+1} theme_origin={origin} length={len(doc.get('theme',''))}")
        plan_evidence.bind(doc, primary, research.sources)
        _normalize_plan_doc(doc)
        reading_class.prepare(doc)

        last_errs = _validate_plan_doc(doc) + materials.errors(doc)
        if not last_errs:
            break
        print(f"[plan] 第 {attempt + 1} 次校验失败：{last_errs[:4]}", file=sys.stderr)

    if last_errs:
        raise RuntimeError("选题会框架校验失败: " + "; ".join(last_errs[:5]))

    if os.getenv("AIW_EVIDENCE_DIR"):
        from .meeting_audit import audit
        audit(doc, [s.url for s in research.sources], os.environ["AIW_EVIDENCE_DIR"])
    rendered = render_plan_markdown(doc)
    for row in primary:
        if row not in doc["sources"] or f"<{row['url']}>" not in rendered:
            raise RuntimeError("草案引用与发布原件不一致")
        print(f"[plan] cited {row['label']} {row['url']}")
    _write_plan_outputs(doc, json_path, md_path, dry_run=dry_run, issue_body_out=issue_body_out)
    return doc


def main() -> None:
    ap = argparse.ArgumentParser(description="AI商业周刊 每周一选题会框架生成器")
    ap.add_argument("--mode", choices=["plan", "revise", "approve", "lock", "sync"], default="plan", help="执行模式")
    ap.add_argument("--day", help="会议日期或目标日期 YYYY-MM-DD（默认北京时间今日，自动映射到当周周六）")
    ap.add_argument("--feedback", default="", help="主编初始方向或 revise/approve/lock 附加修改意见")
    ap.add_argument("--reviewer", default="", help="审阅人标识（如 GitHub 用户名）")
    ap.add_argument("--issue-body-out", help="将渲染后的 Markdown 纪要额外写入指定文件，供 gh issue create/edit 使用")
    ap.add_argument("--force", action="store_true", help="若当周计划已存在则覆盖重新生成")
    ap.add_argument("--dry-run", action="store_true", help="试运行，不写盘")
    args = ap.parse_args()
    generate_plan(
        args.day,
        mode=args.mode,
        feedback=args.feedback,
        reviewer=args.reviewer,
        force=args.force,
        dry_run=args.dry_run,
        issue_body_out=args.issue_body_out,
    )


if __name__ == "__main__":
    main()
