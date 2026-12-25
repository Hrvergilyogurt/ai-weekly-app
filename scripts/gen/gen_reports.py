#!/usr/bin/env python3
"""持续监控 CB Insights 与 PitchBook 最新 AI 产业生态与独角兽报告，并同步至资料库、网站看板、监测面板与选题池。

用法：
  python3 -m scripts.gen.gen_reports [--day YYYY-MM-DD] [--lookback-days 14]
                                     [--backfill-2026] [--no-topic-pool]
                                     [--sync-only] [--dry-run] [--issue-body-out PATH]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    ROOT,
    find_buzzwords,
    fmt_asof_full_bj,
    fmt_date_cn,
    iso_bj,
    now_bj,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search
from .render.research_library import render_research_library

REPORTS_JSON = DATA_DIR / "reports" / "cb_pitchbook.json"
REPORTS_MD = DATA_DIR / "reports" / "CB_PITCHBOOK_LIBRARY.md"
WATCH_PATH = DATA_DIR / "sitedata" / "watch-vc-reports.json"
SPECIAL_PATH = DATA_DIR / "specials" / "vc-ai-reports-tracker.json"
TOPIC_POOL_PATH = DATA_DIR / "plans" / "TOPIC_POOL.md"
LIBRARY_HTML_OUT = ROOT / "assets" / "research-library" / "index.html"
ONLINE_LIBRARY_URL = "https://hrvergilyogurt.github.io/ai-weekly-app/research-library/"

VALID_SOURCES = {"CB Insights", "PitchBook"}
VALID_REPORT_TYPES = {"季度/年度旗舰", "独角兽追踪", "细分赛道研报", "分析师札记/简报"}
VALID_CATEGORIES = {
    "AI产业生态",
    "AI独角兽",
    "投融资与退出",
    "算力与基础设施",
    "具身智能与机器人",
    "企业应用与Agent",
}
VALID_ACCESS_TIERS = {"公开摘要", "免费下载", "需机构订阅（仅录公开摘要）"}
VALID_EVIDENCE_LEVELS = {"第三方可核实", "第三方估算", "媒体转述"}
VALID_TOPIC_STATUSES = {"未入池", "已入选题池", "已成稿", "仅存档"}

TRACKING_QUERY_PREFIXES = ("utm_", "fbclid", "gclid", "mc_", "mkt_tok", "ref", "_hsenc", "_hsmi")
SHORTLINK_HOSTS = {
    "bit.ly",
    "t.co",
    "goo.gl",
    "tinyurl.com",
    "ow.ly",
    "buff.ly",
    "is.gd",
    "rb.gy",
    "lnkd.in",
    "vertexaisearch.cloud.google.com",
    "drive.google.com",
}
BARE_HOMEPAGES = {
    "https://www.cbinsights.com",
    "https://cbinsights.com",
    "https://www.cbinsights.com/research",
    "https://cbinsights.com/research",
    "https://www.cbinsights.com/research/report",
    "https://cbinsights.com/research/report",
    "https://www.cbinsights.com/research/technologies-topics",
    "https://pitchbook.com",
    "https://www.pitchbook.com",
    "https://pitchbook.com/news",
    "https://pitchbook.com/news/reports",
    "https://www.pitchbook.com/news/reports",
    "https://pitchbook.com/news/reports/technology-software/artificial-intelligence",
}

REPORT_SERIES = [
    {
        "id": "cbi-state-of-ai",
        "group": "readings",
        "name": "CB Insights：State of AI 季度与年度旗舰",
        "source": "CB Insights",
        "match_keywords": ["state of ai", "ai-trends-"],
        "question": "全球私营 AI 融资额、巨额轮集中度与新晋独角兽节奏是否在降温或分化？",
        "pro": "季度融资与新晋独角兽数量同比回升，且并购/IPO 退出通畅",
        "con": "交易笔数创新低或融资高度集中于少数头部模型厂，中小项目退出受阻",
        "when_label": "每季结束后约 2–4 周",
    },
    {
        "id": "cbi-ai-100",
        "group": "events",
        "name": "CB Insights：AI 100 年度榜单与行业就绪度",
        "source": "CB Insights",
        "match_keywords": ["ai 100", "ai-100", "artificial-intelligence-top-startups", "readiness"],
        "question": "年度高潜力 AI 创业榜单与大企业 AI 就绪度指数指向哪些真实落地赛道？",
        "pro": "垂直行业（医药、工业、金融等）出现规模化商业部署与正向回报",
        "con": "多数传统大企业仍停留在部门级试点，付费转化偏慢",
        "when_label": "年度发布 / 不定期专题",
    },
    {
        "id": "cbi-unicorns-hubs",
        "group": "readings",
        "name": "CB Insights：AI 独角兽与区域生态专题",
        "source": "CB Insights",
        "match_keywords": ["unicorn", "emerging-ai-50", "nyc"],
        "question": "全球 AI 独角兽存量、地区占比与招聘扩张如何向美国外或垂直场景迁移？",
        "pro": "亚洲与欧洲新晋独角兽占比上升，在册企业保持招聘扩张",
        "con": "资金与人才过度聚集于少数一线城市或单一头部实验室",
        "when_label": "按专题发布周期滚动",
    },
    {
        "id": "cbi-yc-early-stage",
        "group": "events",
        "name": "CB Insights：YC 批次与早期趋势扫描",
        "source": "CB Insights",
        "match_keywords": ["y-combinator", "early-stage"],
        "question": "最早期创业者（YC 等批次）正在向物理 AI、工具链还是长程智能体迁移？",
        "pro": "物理/工业与基础设施工具占比持续提升且获客户重复采购",
        "con": "同质化套壳增多，缺乏真实数据或物理验证壁垒",
        "when_label": "每季/每半年批次追踪",
    },
    {
        "id": "pb-global-unicorn",
        "group": "readings",
        "name": "PitchBook：Global Unicorn Tracker 全球独角兽",
        "source": "PitchBook",
        "match_keywords": ["global unicorn tracker", "global-unicorn-tracker"],
        "question": "1,600+ 家独角兽的总估值、久未融资占比与二级市场折价如何演变？",
        "pro": "融资向头部以外扩散，IPO 与高质量并购重启打开流动性出口",
        "con": "超四成独角兽逾两年未融资，旧估值在并购退出时面临大幅折价",
        "when_label": "每季结束后约 6 周",
    },
    {
        "id": "pb-quarterly-ai",
        "group": "readings",
        "name": "PitchBook：Quarterly AI Report 季度投融资",
        "source": "PitchBook",
        "match_keywords": ["ai report", "ai-vc-trends", "too central to fail"],
        "question": "垂直应用融资是否持续超越横向模型平台？芯片巨头参与度如何影响估值结构？",
        "pro": "垂直应用凭付费收入与工作流卡位主导新增融资与高额并购",
        "con": "循环融资与单一龙头参与占比过高，引发市场集中度与估值回撤风险",
        "when_label": "每季结束后约 5 周",
    },
    {
        "id": "pb-vertical-deep-dives",
        "group": "events",
        "name": "PitchBook：垂直赛道研报与年度 AI 展望",
        "source": "PitchBook",
        "match_keywords": ["robotics", "personal assistants", "inference chip", "outlook"],
        "question": "具身智能、推理芯片、个人助手等细分赛道谁能守住独立利润池与退出渠道？",
        "pro": "独立细分赛道出现可核实的商业化订单与多起退出案例",
        "con": "基础模型平台免费捆绑挤压独立初创，种子到 A 轮转化率低迷",
        "when_label": "全年持续发布（按月追踪）",
    },
]


def normalize_report_url(url: str) -> str:
    """规范化报告 URL：强制 https、剔除追踪参数与尾斜杠（保留真实报告路径）。"""
    raw = (url or "").strip()
    if not raw:
        return ""
    if raw.startswith("http://"):
        raw = "https://" + raw[len("http://") :]
    parsed = urlparse(raw)
    if parsed.scheme != "https" or not parsed.netloc:
        return ""
    host = parsed.netloc.lower()
    if host.startswith("m."):
        host = host[2:]
    clean_q = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not any(k.lower().startswith(p) for p in TRACKING_QUERY_PREFIXES)
    ]
    path = re.sub(r"/{2,}", "/", parsed.path).rstrip("/")
    return urlunparse(("https", host, path, "", urlencode(clean_q), ""))


def _norm_title_key(source: str, title: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (title or "").lower())
    return f"{(source or '').strip().lower()}::{cleaned}"


def is_valid_report_url(url: str, source: str = "") -> tuple[bool, str]:
    """校验 URL 是否为合法的 CB Insights / PitchBook 报告落地页（阻断短链、跳转与裸首页）。"""
    norm = normalize_report_url(url)
    if not norm:
        return False, "URL 无效或非 https"
    parsed = urlparse(norm)
    host = parsed.netloc.lower()
    if host in SHORTLINK_HOSTS or "vertexaisearch.cloud.google.com" in host:
        return False, f"禁用跳转/短链/私有域名: {host}"
    if norm in BARE_HOMEPAGES:
        return False, f"不允许裸首页/频道聚合页替代具体报告: {norm}"
    path = parsed.path or ""
    if not path or path == "/":
        return False, "缺少具体报告路径"

    if source == "CB Insights":
        if not (host == "www.cbinsights.com" or host == "cbinsights.com"):
            return False, f"CB Insights 来源域名不匹配: {host}"
        if not path.startswith("/research/"):
            return False, f"CB Insights URL 不在 /research/ 下: {path}"
        if path in ("/research", "/research/report"):
            return False, "不允许 CB Insights 列表首页"
    elif source == "PitchBook":
        if not (host == "pitchbook.com" or host == "www.pitchbook.com"):
            return False, f"PitchBook 来源域名不匹配: {host}"
        if not path.startswith("/news/reports/"):
            return False, f"PitchBook URL 不在 /news/reports/ 下: {path}"
        if path in ("/news/reports", "/news/reports/technology-software/artificial-intelligence"):
            return False, "不允许 PitchBook 列表首页"
    else:
        return False, f"未知机构: {source}"

    return True, ""


def _slugify_id(source: str, published_date: str, title: str) -> str:
    prefix = "cbi" if source == "CB Insights" else "pb"
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)[:48].rstrip("-") or "report"
    return f"{prefix}-{published_date}-{slug}"


def validate_and_filter_candidates(
    candidates: list[dict[str, Any]],
    allowed_urls: set[str],
    existing_reports: list[dict[str, Any]],
    run_day: dt.date,
) -> tuple[list[dict[str, Any]], list[str]]:
    """对候选报告执行确定性去重、真链、截稿日、枚举与禁用词门禁校验。"""
    norm_allowed = {normalize_report_url(u) for u in allowed_urls if normalize_report_url(u)}
    seen_urls = {normalize_report_url(r.get("url", "")) for r in existing_reports}
    seen_titles = {_norm_title_key(r.get("source", ""), r.get("title", "")) for r in existing_reports}
    seen_ids = {r.get("id", "") for r in existing_reports}
    run_day_iso = run_day.isoformat()

    accepted: list[dict[str, Any]] = []
    rejected: list[str] = []

    for idx, raw in enumerate(candidates):
        if not isinstance(raw, dict):
            rejected.append(f"[{idx}] 非对象记录")
            continue
        source = str(raw.get("source") or "").strip()
        if source not in VALID_SOURCES:
            rejected.append(f"[{idx}] 非法机构: {source}")
            continue

        title = str(raw.get("title") or "").strip()
        title_cn = str(raw.get("title_cn") or "").strip()
        summary = str(raw.get("summary") or "").strip()
        if len(title) < 4 or len(title_cn) < 4 or len(summary) < 40:
            rejected.append(f"[{idx}] 标题或摘要过短: {title_cn or title}")
            continue

        pub_date = str(raw.get("published_date") or "").strip()[:10]
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", pub_date):
            rejected.append(f"[{idx}] 发布日期格式非法: {pub_date}")
            continue
        if pub_date > run_day_iso:
            rejected.append(f"[{idx}] 发布日期晚于截稿日 ({pub_date} > {run_day_iso})")
            continue

        url_raw = str(raw.get("url") or "").strip()
        norm_url = normalize_report_url(url_raw)
        ok_url, url_err = is_valid_report_url(norm_url, source)
        if not ok_url:
            rejected.append(f"[{idx}] URL 校验失败: {url_err} ({url_raw})")
            continue
        if norm_allowed and norm_url not in norm_allowed:
            rejected.append(f"[{idx}] URL 未命中本次真实检索清单: {norm_url}")
            continue

        title_key = _norm_title_key(source, title)
        if norm_url in seen_urls or title_key in seen_titles:
            rejected.append(f"[{idx}] 重复报告已跳过: {source} / {title}")
            continue

        buzz = find_buzzwords(" ".join([title_cn, summary, str(raw.get("proposed_angle") or "")]))
        if buzz:
            rejected.append(f"[{idx}] 命中禁用空洞大词 {buzz}: {title_cn}")
            continue
        if "!" in summary or "！" in summary:
            summary = summary.replace("!", "。").replace("！", "。")

        rtype = str(raw.get("report_type") or "").strip()
        if rtype not in VALID_REPORT_TYPES:
            rtype = "细分赛道研报"
        cats = [str(c).strip() for c in (raw.get("categories") or []) if str(c).strip() in VALID_CATEGORIES]
        if not cats:
            cats = ["AI产业生态"]
        cats = list(dict.fromkeys(cats))[:4]

        access_tier = str(raw.get("access_tier") or "").strip()
        if access_tier not in VALID_ACCESS_TIERS:
            access_tier = "公开摘要"
        ev_level = str(raw.get("evidence_level") or "").strip()
        if ev_level not in VALID_EVIDENCE_LEVELS:
            ev_level = "第三方估算"

        try:
            score = int(raw.get("editorial_score", 3))
        except (TypeError, ValueError):
            score = 3
        score = max(1, min(5, score))

        metrics: list[dict[str, str]] = []
        for m in (raw.get("key_metrics") or [])[:20]:
            if not isinstance(m, dict):
                continue
            metric = str(m.get("metric") or "").strip()
            value = str(m.get("value") or "").strip()
            scope = str(m.get("scope") or "公开摘要披露").strip()
            period = str(m.get("period") or pub_date[:7]).strip()
            if metric and value:
                metrics.append({"metric": metric[:120], "value": value[:100], "scope": scope[:160], "period": period[:60]})

        unicorns = list(
            dict.fromkeys(str(u).strip()[:80] for u in (raw.get("unicorns_mentioned") or []) if str(u).strip())
        )[:40]
        modules = list(
            dict.fromkeys(str(m).strip()[:60] for m in (raw.get("course_modules") or []) if str(m).strip())
        )[:10]

        rid = str(raw.get("id") or "").strip().lower()
        if not re.match(r"^[a-z0-9-]{4,80}$", rid) or rid in seen_ids:
            rid = _slugify_id(source, pub_date, title)
            base_rid = rid
            n = 2
            while rid in seen_ids:
                suffix = f"-{n}"
                rid = base_rid[: 80 - len(suffix)] + suffix
                n += 1

        proposed_angle = str(raw.get("proposed_angle") or "").strip()[:400]
        status_note = str(raw.get("status_note") or "").strip()[:300]
        rec: dict[str, Any] = {
            "id": rid,
            "source": source,
            "title": title[:240],
            "title_cn": title_cn[:120],
            "published_date": pub_date,
            "discovered_date": run_day_iso,
            "report_type": rtype,
            "categories": cats,
            "url": url_raw if url_raw.startswith("https://") else norm_url,
            "access_tier": access_tier,
            "evidence_level": ev_level,
            "summary": summary[:600],
            "key_metrics": metrics,
            "unicorns_mentioned": unicorns,
            "course_modules": modules,
            "editorial_score": score,
            "topic_status": "未入池" if score >= 4 else "仅存档",
            "proposed_angle": proposed_angle,
        }
        if status_note:
            rec["status_note"] = status_note
        accepted.append(rec)
        seen_urls.add(norm_url)
        seen_titles.add(title_key)
        seen_ids.add(rid)

    return accepted, rejected


def _load_or_init_library() -> dict[str, Any]:
    if REPORTS_JSON.exists():
        return json.loads(REPORTS_JSON.read_text("utf-8"))
    ts = now_bj()
    return {
        "title": "CB Insights & PitchBook AI 研报资料库",
        "asOf": ts.date().isoformat(),
        "updatedAt": iso_bj(ts),
        "sources_monitored": ["CB Insights", "PitchBook"],
        "note": "本库由 scripts/gen/gen_reports.py 维护，每周三 08:30 与每周日 20:30（UTC+8）例行检索两家机构最新 AI 产业生态与 AI 独角兽公开报告落地页。",
        "reports": [],
        "run_log": [],
    }


def render_library_markdown(doc: dict[str, Any]) -> str:
    """确定性渲染 data/reports/CB_PITCHBOOK_LIBRARY.md 总目录。"""
    reports = sorted(doc.get("reports") or [], key=lambda r: (r.get("published_date", ""), r.get("id", "")), reverse=True)
    cbi_list = [r for r in reports if r.get("source") == "CB Insights"]
    pb_list = [r for r in reports if r.get("source") == "PitchBook"]
    pooled = [r for r in reports if r.get("topic_status") in ("已入选题池", "已成稿")]

    lines = [
        "# CB Insights & PitchBook AI 研报资料库",
        "",
        f"> **数据截点**：{doc.get('asOf', '')}｜**总收录**：{len(reports)} 份（CB Insights {len(cbi_list)} 份、PitchBook {len(pb_list)} 份）｜**已入选题池/成稿**：{len(pooled)} 份",
        f"> **在线交互检索看板**：{ONLINE_LIBRARY_URL}",
        "> **单一事实源**：`data/reports/cb_pitchbook.json`（每周三 08:30 与每周日 20:30 北京时间自动巡检；禁止绕过订阅墙，未读全文一律标注「仅录公开摘要」）。",
        "",
        "## 一、全量报告索引（按发布日期倒序）",
        "",
        "| 发布日期 | 机构 | 类型 | 中文译题 | 访问层级 | 选题状态 | 价值 | 原文 |",
        "|---|---|---|---|---|---|---:|---|",
    ]
    for r in reports:
        status = r.get("topic_status", "")
        if r.get("topic_pool_id"):
            status = f"{status} {r['topic_pool_id']}"
        title_cell = str(r.get("title_cn", "")).replace("|", "\\|")
        lines.append(
            f"| {r.get('published_date', '')} | {r.get('source', '')} | {r.get('report_type', '')} | "
            f"{title_cell} | {r.get('access_tier', '')} | {status} | {r.get('editorial_score', '')}/5 | "
            f"[链接]({r.get('url', '')}) |"
        )

    for src_name, subset in (("CB Insights", cbi_list), ("PitchBook", pb_list)):
        lines.extend(["", f"## {'二' if src_name == 'CB Insights' else '三'}、{src_name} 摘要与核心量化指标", ""])
        for r in subset:
            pool_tag = f" · `{r['topic_status']} {r.get('topic_pool_id', '')}`".strip()
            lines.append(f"### [{r.get('published_date', '')}] {r.get('title_cn', '')}")
            lines.append(f"- **英文原题**：*{r.get('title', '')}*（{r.get('report_type', '')}｜{r.get('evidence_level', '')}｜{r.get('access_tier', '')}{pool_tag}）")
            lines.append(f"- **原文链接**：{r.get('url', '')}")
            lines.append(f"- **摘要**：{r.get('summary', '')}")
            if r.get("status_note"):
                lines.append(f"- **口径提醒**：{r['status_note']}")
            if r.get("key_metrics"):
                m_str = "；".join(
                    f"**{m['value']}** {m['metric']}（{m['period']}｜{m['scope']}）"
                    for m in r["key_metrics"]
                )
                lines.append(f"- **关键数字**：{m_str}")
            if r.get("unicorns_mentioned"):
                lines.append(f"- **提及公司/独角兽**：{', '.join(r['unicorns_mentioned'])}")
            if r.get("proposed_angle"):
                lines.append(f"- **建议周刊切入点**：{r['proposed_angle']}")
            lines.append("")

    # 独角兽提及索引
    u_map: dict[str, list[str]] = {}
    for r in reports:
        for u in r.get("unicorns_mentioned") or []:
            u_map.setdefault(u, []).append(f"{r['source']}({r['published_date'][:7]})")
    if u_map:
        lines.extend(["## 四、报告提及重点公司与独角兽频次索引", ""])
        lines.append("| 公司 | 提及报告 |")
        lines.append("|---|---|")
        for u, refs in sorted(u_map.items(), key=lambda kv: (-len(kv[1]), kv[0].lower()))[:40]:
            lines.append(f"| {u} | {'、'.join(dict.fromkeys(refs))} |")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _match_series_reports(reports: list[dict[str, Any]], series: dict[str, Any]) -> list[dict[str, Any]]:
    kws = [k.lower() for k in series["match_keywords"]]
    matched = []
    for r in reports:
        if r.get("source") != series["source"]:
            continue
        hay = f"{r.get('title', '')} {r.get('url', '')} {r.get('id', '')}".lower()
        if any(k in hay for k in kws):
            matched.append(r)
    matched.sort(key=lambda r: r.get("published_date", ""), reverse=True)
    return matched


def sync_watch_panel(doc: dict[str, Any], run_ts: dt.datetime, newly_added: list[dict[str, Any]]) -> dict[str, Any]:
    """同步更新 data/sitedata/watch-vc-reports.json（满足 sitedata watch_tracker Schema 及 20 字符限制）。"""
    existing_logs: list[dict[str, str]] = []
    if WATCH_PATH.exists():
        try:
            old_watch = json.loads(WATCH_PATH.read_text("utf-8"))
            existing_logs = list(old_watch.get("log") or [])
        except Exception:
            existing_logs = []

    reports = sorted(doc.get("reports") or [], key=lambda r: r.get("published_date", ""), reverse=True)
    items: list[dict[str, Any]] = []
    for ser in REPORT_SERIES:
        matched = _match_series_reports(reports, ser)
        if not matched:
            continue
        latest_r = matched[0]
        hist_r = matched[1:8]
        status_label = f"最新：{latest_r['published_date'][:7]}"[:20]
        latest_text = f"最新一期《{latest_r['title_cn']}》（{latest_r['published_date']}，{latest_r['access_tier']}）。{latest_r['summary']}"[:780]
        history = [
            {
                "date": h["published_date"],
                "text": f"《{h['title_cn']}》：{h['summary']}"[:760],
            }
            for h in hist_r
        ]
        sources = [
            {
                "label": f"{m['source']}：{m['title_cn']}（{m['published_date']}）"[:290],
                "url": m["url"],
                "level": m["evidence_level"],
            }
            for m in matched[:6]
        ]
        items.append(
            {
                "id": ser["id"],
                "group": ser["group"],
                "name": ser["name"],
                "when": latest_r["published_date"],
                "whenLabel": ser["when_label"],
                "question": ser["question"],
                "pro": ser["pro"],
                "con": ser["con"],
                "status": "watching",
                "statusLabel": status_label,
                "latest": {"date": latest_r["published_date"], "text": latest_text},
                "history": history,
                "sources": sources,
            }
        )

    log_at = f"{run_ts.month} 月 {run_ts.day} 日 {run_ts.hour:02d}:{run_ts.minute:02d}"
    if newly_added:
        names = "、".join(f"《{r['title_cn']}》" for r in newly_added[:4])
        msg = f"新增收录 {len(newly_added)} 份机构报告：{names}。已同步至机构研报资料库并刷新选题候选。"[:780]
        existing_logs.insert(0, {"at": log_at, "text": msg})
        existing_logs = existing_logs[:40]
    elif not existing_logs:
        existing_logs.append(
            {
                "at": log_at,
                "text": f"初始化 CB Insights 与 PitchBook 研报追踪面板，回填 2026 年共 {len(reports)} 份已核实公开报告摘要与核心指标，完整检索见在线资料库。",
            }
        )

    watch_doc: dict[str, Any] = {
        "title": "关键节点监测：CB Insights 与 PitchBook AI 研报",
        "special": "vc-ai-reports-tracker",
        "asOf": fmt_asof_full_bj(run_ts),
        "updatedAt": iso_bj(run_ts),
        "intro": "持续追踪 CB Insights 与 PitchBook 公开发布的 AI 产业生态、投融资与全球独角兽报告落地页。本面板为机构研究发布节奏追踪（不构成投资建议），正方指报告显示商业落地与退出扩散，反方指集中度过高或估值折价承压。",
        "note": f"每周三 08:30 与每周日 20:30（北京时间）由 scripts/gen/gen_reports.py 例行更新，已纳入 WEEKLY_MANAGED_WATCHES。完整检索与指标筛选请访问 {ONLINE_LIBRARY_URL}",
        "groups": [
            {"id": "events", "name": "事件节点"},
            {"id": "readings", "name": "持续读数"},
        ],
        "items": items,
        "log": existing_logs,
    }
    errs = validate_against_schema("sitedata", watch_doc)
    if errs:
        raise RuntimeError(f"watch-vc-reports.json Schema 校验失败: {errs[:5]}")
    return watch_doc


def sync_special_doc(doc: dict[str, Any], run_day: dt.date, run_ts: dt.datetime) -> dict[str, Any]:
    """同步更新 data/specials/vc-ai-reports-tracker.json（无反引号、严格 Schema 与真链来源）。"""
    reports = sorted(doc.get("reports") or [], key=lambda r: r.get("published_date", ""), reverse=True)
    cbi_cnt = sum(1 for r in reports if r.get("source") == "CB Insights")
    pb_cnt = sum(1 for r in reports if r.get("source") == "PitchBook")
    pooled_cnt = sum(1 for r in reports if r.get("topic_status") in ("已入选题池", "已成稿"))

    recent_rows = [
        [
            r["published_date"],
            r["source"],
            r["report_type"],
            r["title_cn"],
            "；".join(f"{m['metric']} {m['value']}" for m in (r.get("key_metrics") or [])[:2]) or "公开摘要",
            f"{r['topic_status']} {r.get('topic_pool_id', '')}".strip(),
        ]
        for r in reports[:15]
    ]
    sources = [
        {
            "label": f"{r['source']}：{r['title_cn']}（{r['published_date']}）"[:290],
            "url": r["url"],
            "level": r["evidence_level"],
        }
        for r in reports
    ]
    # Keep within specials sources maxItems (120)
    sources = sources[:119]
    sources.append(
        {
            "label": "AI商业周刊：CB Insights 与 PitchBook 在线研报资料库",
            "url": ONLINE_LIBRARY_URL,
            "level": "本刊推算",
        }
    )

    special_doc: dict[str, Any] = {
        "title": "CB Insights 与 PitchBook AI 研报资料库与口径对照",
        "section": "特别报道 · 网站先发",
        "column": "特别报道",
        "issueLabel": "常设机构研报追踪库 · 持续更新",
        "day": "2026-12-25",
        "asOf": fmt_date_cn(run_day),
        "updatedAt": iso_bj(run_ts),
        "deck": "持续汇总 CB Insights 与 PitchBook 公开发布的 AI 产业生态、风险投资与全球独角兽报告，拆解两家机构在融资统计、独角兽存量与退出口径上的核心差异，并与周刊选题库及独角兽名录联动。",
        "minutes": 10,
        "module": "课程模块四 · 4.8、4.12",
        "tracker": "watch-vc-reports",
        "body": [
            {
                "t": "p",
                "text": f"本专题是《AI商业周刊》面向读者与编辑部的常设机构研报入口，配套交互式检索资料库已部署于 {ONLINE_LIBRARY_URL} ，支持按机构、赛道主题、报告类型与是否入选题池快速筛选。所有条目仅收录机构公开报告落地页、发布时间、摘要与已核实量化指标，不绕过机构订阅墙。",
            },
            {
                "t": "stats",
                "items": [
                    {"v": str(len(reports)), "l": "已收录 2026 年报告总数（持续增补）"},
                    {"v": str(cbi_cnt), "l": "CB Insights 报告（季报、AI 100 与垂直指数）"},
                    {"v": str(pb_cnt), "l": "PitchBook 报告（季报、独角兽追踪与赛道札记）"},
                    {"v": str(pooled_cnt), "l": "已转入周刊选题池 / 关联成稿"},
                ],
            },
            {"t": "h", "text": "一、两家机构口径差异对照（引用前必查）"},
            {
                "t": "table",
                "head": ["对比维度", "CB Insights 口径特点", "PitchBook 口径特点", "本刊引用准则"],
                "rows": [
                    ["季度 AI 融资额", "Q2 报 1,531 亿美元、Q3 报 1,033 亿美元（按交易归属与大额轮口径）", "Q2 报 1,444 亿美元、Q3 报 943 亿美元、前三季破 5,000 亿美元", "严禁跨机构拼凑环比增速，必须注明同一机构序列"],
                    ["AI 独角兽总数", "2026Q2 报全球 AI 独角兽 671 家（美国占存量 67%）", "2026Q3 报全球活跃独角兽 1,679 家（AI 约占总估值 2/3）", "不直接混用绝对家数，对比本刊名录需按口径拆解"],
                    ["数据可得性", "公开落地页给出核心比例与代表公司，PDF 需注册/订阅", "公开落地页给出执行摘要与关键图表说明，Excel 数据包限订阅客户", "未读订阅正文一律标为公开摘要，不脑补明细"],
                    ["特长观察视角", "早期批次（YC）、区域生态（NYC）、大企业 AI 就绪度评分", "独角兽流动性与二级折价、M&A 退出结构、垂直赛道盈利模式", "周一选题会与周六独角兽核查双源交叉印证"],
                ],
            },
            {"t": "h", "text": "二、已收录核心报告速查表（按发布日期倒序）"},
            {
                "t": "table",
                "head": ["发布日期", "机构", "类型", "中文译题", "核心公开指标", "选题状态"],
                "rows": recent_rows,
            },
            {"t": "h", "text": "三、监控节奏与编辑部联动机制"},
            {
                "t": "list",
                "items": [
                    "定时巡检：北京时间每周三 08:30 与每周日 20:30 自动检索两家机构最新 AI 产业生态与独角兽报告，默认回看 14 天以防搜索索引延迟。",
                    "证据门禁：仅采纳真实检索命中的官方报告落地页 HTTPS 链接，拒绝短链、跳转链接及裸首页；发布日期不得晚于巡检日。",
                    "选题联动：评分达到 4 分且尚未入池的重磅报告自动追加至周刊选题池并推送 GitHub Issue 提醒；周日巡检结果直接供给周一 09:15 选题会。",
                    "独角兽联动：报告中提及的新晋、高估或已退出独角兽自动注入每周六独角兽名录更新提示词，作为一手公告交叉核验线索。",
                ],
            },
        ],
        "sources": sources,
    }
    errs = validate_against_schema("specials", special_doc)
    if errs:
        raise RuntimeError(f"vc-ai-reports-tracker.json Schema 校验失败: {errs[:5]}")
    return special_doc


def _next_topic_pool_id(md_text: str) -> int:
    nums = [int(m.group(1)) for m in re.finditer(r"^##\s+(\d+)\.", md_text, re.M)]
    return (max(nums) + 1) if nums else 1


def _suggest_column(report: dict[str, Any]) -> str:
    cats = set(report.get("categories") or [])
    if "AI独角兽" in cats:
        return "`本周独角兽` 或 `资本市场` / `深度`"
    if "具身智能与机器人" in cats:
        return "`行业分析` 或 `公司观察`"
    if "算力与基础设施" in cats:
        return "`AI算力产业链投资观察` 或 `行业分析`"
    if "企业应用与Agent" in cats:
        return "`深度` 或 `AI 实操` / `创业观察`"
    return "`资本市场` 或 `行业分析`"


def append_to_topic_pool(doc: dict[str, Any], topic_pool_path: Path, run_day: dt.date) -> list[dict[str, Any]]:
    """将 editorial_score >= 4 且未入池的新报告幂等追加至 TOPIC_POOL.md。"""
    if not topic_pool_path.exists():
        return []
    md_text = topic_pool_path.read_text("utf-8")
    existing_urls = set(re.findall(r"https://[^\s)>\]|]+", md_text))
    norm_existing_urls = {normalize_report_url(u) for u in existing_urls}
    next_id = _next_topic_pool_id(md_text)

    added_reports: list[dict[str, Any]] = []
    blocks: list[str] = []

    candidates = sorted(
        doc.get("reports") or [],
        key=lambda r: (r.get("published_date", ""), r.get("id", "")),
    )
    for r in candidates:
        if r.get("topic_status") != "未入池":
            continue
        if int(r.get("editorial_score") or 0) < 4:
            continue
        norm_url = normalize_report_url(r.get("url", ""))
        if norm_url in norm_existing_urls or r.get("id", "") in md_text:
            # Already referenced in TOPIC_POOL.md — keep idempotent without duplicate append
            continue

        tid = f"#{next_id}"
        metrics_lines = "\n".join(
            f"  - **{m['metric']}**：{m['value']}（{m['period']}｜{m['scope']}）"
            for m in (r.get("key_metrics") or [])[:6]
        ) or "  - 公开摘要暂无结构化数值，立项时须补核原文图表。"
        mods = "；".join(r.get("course_modules") or ["课程模块四 · 4.8、4.12"])
        unicorns_line = "、".join(r.get("unicorns_mentioned") or [])
        status_note_line = f"\n- **口径提醒**：{r['status_note']}" if r.get("status_note") else ""

        block = f"""
---

## {next_id}. 《{r['title_cn']}》（{r['source']} 研报追踪入池）

- **当前状态**：`candidate_from_report`（{run_day.isoformat()} 自动监控入池 · 报告发布日 `{r['published_date']}` · 资料库 ID `{r['id']}`）
- **入池原因**：{r['source']} {r['report_type']}（价值评分 {r['editorial_score']}/5，{r['access_tier']}），{r['summary']}
- **建议落地栏目**：{_suggest_column(r)}
- **关联课程模块**：{mods}
- **核心数据锚点（`{r['evidence_level']}`，引用须核对统计口径与时间窗）**：
{metrics_lines}{status_note_line}
- **建议切入角度与可证伪检验**：{r.get('proposed_angle') or '结合本刊既有跟踪面板与 SEC/财报一手原件做交叉核验，落到可追踪的时间节点。'}{f'（重点追踪公司：{unicorns_line}）' if unicorns_line else ''}
- **核心已核信源**：
  - [{r['source']}：{r['title']}（{r['published_date']}）]({r['url']})（`{r['access_tier']}`）
"""
        blocks.append(block)
        r["topic_status"] = "已入选题池"
        r["topic_pool_id"] = tid
        norm_existing_urls.add(norm_url)
        added_reports.append(r)
        next_id += 1

    if blocks:
        topic_pool_path.write_text(md_text.rstrip() + "\n" + "".join(blocks), encoding="utf-8")
    return added_reports


def research_new_reports(
    existing_reports: list[dict[str, Any]],
    run_day: dt.date,
    *,
    lookback_days: int = 14,
    backfill_2026: bool = False,
) -> tuple[list[dict[str, Any]], set[str]]:
    """通过 4 组 Gemini Search Grounding 定向检索 CB Insights 与 PitchBook 最新 AI/独角兽报告。"""
    start_day = dt.date(2026, 1, 1) if backfill_2026 else (run_day - dt.timedelta(days=max(1, lookback_days)))
    queries = [
        (
            "CB Insights AI 产业生态与季报",
            f"请检索 site:cbinsights.com/research/report 及 site:cbinsights.com/research 在 {start_day.isoformat()} 至 {run_day.isoformat()} 期间发布的关于 AI 产业生态、State of AI、AI 100、State of Venture、Physical AI、AI Readiness 或行业趋势的报告落地页。"
            "仅列出真实存在的报告英文原题、确切发布日期（YYYY-MM-DD）、公开摘要中的核心量化数字与真实 https://www.cbinsights.com/research/... 链接。",
        ),
        (
            "CB Insights AI 独角兽与早期生态",
            f"请检索 site:cbinsights.com/research 在 {start_day.isoformat()} 至 {run_day.isoformat()} 期间发布的关于 AI unicorns、unicorn tracker、Emerging AI、Y Combinator 批次或新晋独角兽榜单的报告与简报。"
            "列出英文原题、发布日期（YYYY-MM-DD）、提及的具体独角兽公司、关键数字与真实 https://www.cbinsights.com/research/... 链接。",
        ),
        (
            "PitchBook AI 产业生态与细分赛道",
            f"请检索 site:pitchbook.com/news/reports 在 {start_day.isoformat()} 至 {run_day.isoformat()} 期间发布的关于 Artificial Intelligence、AI Report、Robotics & Physical AI、Datacenters、Inference Chips、AI Personal Assistants 或 AI Outlook 的研报。"
            "列出英文原题、发布日期（YYYY-MM-DD）、公开摘要核心量化数字与真实 https://pitchbook.com/news/reports/... 链接。",
        ),
        (
            "PitchBook 全球独角兽追踪与 VC 退出",
            f"请检索 site:pitchbook.com/news/reports 在 {start_day.isoformat()} 至 {run_day.isoformat()} 期间发布的关于 Global Unicorn Tracker、AI VC Trends、unicorn valuation、secondary pricing 或 AI exits 的研报。"
            "列出英文原题、发布日期（YYYY-MM-DD）、提及的具体独角兽公司、关键数字与真实 https://pitchbook.com/news/reports/... 链接。",
        ),
    ]

    all_texts: list[str] = []
    allowed_urls: set[str] = set()
    for label, q in queries:
        print(f"[reports] 检索：{label}（{start_day} ~ {run_day}）...")
        res = research_with_search(q, system=EDITORIAL_SYSTEM_PROMPT)
        all_texts.append(f"### {label}\n{res.text}\n\n来源：\n{format_sources_for_prompt(res.sources)}")
        for s in res.sources:
            nu = normalize_report_url(s.url)
            if nu:
                allowed_urls.add(nu)

    existing_urls = [r.get("url", "") for r in existing_reports]
    synth_prompt = f"""请将下方检索到的 {start_day.isoformat()} 至 {run_day.isoformat()} 期间 CB Insights 与 PitchBook AI 报告整理为严格 JSON 数组（无新报告时返回 {{"candidates": []}}）。

【硬性要求】
1. `url` 必须逐字来自下方检索来源清单中的具体报告落地页 URL，严禁拼接或返回首页/列表页。
2. `published_date` 必须在 {start_day.isoformat()} 至 {run_day.isoformat()} 之间；跳过已收录 URL。
3. 中文译题 `title_cn` 与摘要 `summary` 须遵循《财新周刊》克制财经文笔，禁用浮夸词（赋能、重塑、颠覆、划时代、史诗级、全面爆发等），禁止感叹号。
4. 仅录公开摘要中确凿出现的数字，不得推测或编造。
5. `source` 仅限 `"CB Insights"` 或 `"PitchBook"`；`report_type` 仅限 `"季度/年度旗舰"` / `"独角兽追踪"` / `"细分赛道研报"` / `"分析师札记/简报"`；`access_tier` 仅限 `"公开摘要"` / `"免费下载"` / `"需机构订阅（仅录公开摘要）"`；`evidence_level` 仅限 `"第三方可核实"` / `"第三方估算"` / `"媒体转述"`。
6. `editorial_score` 为 1–5 整数（季度/年度旗舰或重磅独角兽报告给 4–5 分，常规区域或垂直短评给 3 分）。

【已收录 URL（请勿重复返回）】
{json.dumps(existing_urls, ensure_ascii=False)}

【输出 JSON 结构】
{{
  "candidates": [
    {{
      "source": "CB Insights | PitchBook",
      "title": "Exact English report title",
      "title_cn": "克制凝练的中文译题",
      "published_date": "YYYY-MM-DD",
      "report_type": "季度/年度旗舰 | 独角兽追踪 | 细分赛道研报 | 分析师札记/简报",
      "categories": ["AI产业生态", "AI独角兽", "投融资与退出", "算力与基础设施", "具身智能与机器人", "企业应用与Agent"],
      "url": "https://...",
      "access_tier": "公开摘要 | 免费下载 | 需机构订阅（仅录公开摘要）",
      "evidence_level": "第三方可核实 | 第三方估算 | 媒体转述",
      "summary": "80–300 字中文财经摘要，明确统计口径与关键发现",
      "key_metrics": [{{"metric": "指标名", "value": "数值", "scope": "口径", "period": "时间窗"}}],
      "unicorns_mentioned": ["公司名"],
      "course_modules": ["课程模块四 · 4.12"],
      "editorial_score": 4,
      "proposed_angle": "建议周刊切入角度与可证伪检验点"
    }}
  ]
}}

【检索结果】
{chr(10).join(all_texts)}"""

    parsed = generate_json(synth_prompt, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.1)
    cands = parsed.get("candidates") if isinstance(parsed, dict) else []
    if not isinstance(cands, list):
        cands = []
    return cands, allowed_urls


def render_issue_notification(
    newly_added: list[dict[str, Any]],
    topic_added: list[dict[str, Any]],
    run_day: dt.date,
) -> str:
    """生成 GitHub Issue 提醒正文（label: report-intake）。"""
    lines = [
        f"## CB Insights / PitchBook AI 研报监控上新提醒（{run_day.isoformat()}）",
        "",
        "cc @Hrvergilyogurt",
        "",
        f"- **本次新增收录**：{len(newly_added)} 份报告",
        f"- **自动入选题池（评分 ≥ 4）**：{len(topic_added)} 条",
        f"- **在线交互检索看板**：{ONLINE_LIBRARY_URL}",
        "",
        "| 日期 | 机构 | 中文译题 | 核心指标 | 选题状态 | 原文 |",
        "|---|---|---|---|---|---|",
    ]
    for r in newly_added:
        m_str = "；".join(f"{m['metric']} {m['value']}" for m in (r.get("key_metrics") or [])[:2]) or "公开摘要"
        st = f"{r['topic_status']} {r.get('topic_pool_id', '')}".strip()
        lines.append(
            f"| {r['published_date']} | {r['source']} | {r['title_cn']} | {m_str} | {st} | [原文]({r['url']}) |"
        )
    if topic_added:
        lines.extend(["", "### 已自动追加至 `data/plans/TOPIC_POOL.md`", ""])
        for r in topic_added:
            lines.append(f"- **{r.get('topic_pool_id', '')}** 《{r['title_cn']}》（{r['source']}，{r['published_date']}）")
    lines.extend(["", "> 合规提示：仅录入公开报告落地页摘要与核心口径，未绕过任何机构订阅墙。"])
    return "\n".join(lines) + "\n"


def sync_all_outputs(
    doc: dict[str, Any],
    run_day: dt.date,
    run_ts: dt.datetime,
    newly_added: list[dict[str, Any]],
    *,
    update_topic_pool: bool = True,
    dry_run: bool = False,
    issue_body_out: str | None = None,
) -> list[dict[str, Any]]:
    """校验并写出资料库 JSON、Markdown、监测面板、专题页、交互看板与选题池。"""
    doc["asOf"] = run_day.isoformat()
    doc["updatedAt"] = iso_bj(run_ts)
    doc["reports"] = sorted(
        doc.get("reports") or [],
        key=lambda r: (r.get("published_date", ""), r.get("id", "")),
        reverse=True,
    )

    topic_added: list[dict[str, Any]] = []
    if update_topic_pool and not dry_run:
        topic_added = append_to_topic_pool(doc, TOPIC_POOL_PATH, run_day)

    errs = validate_against_schema("reports", doc)
    if errs:
        raise RuntimeError(f"data/reports/cb_pitchbook.json Schema 校验失败: {errs[:5]}")

    watch_doc = sync_watch_panel(doc, run_ts, newly_added)
    special_doc = sync_special_doc(doc, run_day, run_ts)
    md_text = render_library_markdown(doc)

    if dry_run:
        print(
            f"[reports] dry-run 校验通过：共 {len(doc['reports'])} 份报告，"
            f"本次新增 {len(newly_added)} 份，拟更新 watch-vc-reports / vc-ai-reports-tracker / research-library"
        )
        return topic_added

    save_json(REPORTS_JSON, doc)
    REPORTS_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORTS_MD.write_text(md_text, encoding="utf-8")
    save_json(WATCH_PATH, watch_doc)
    save_json(SPECIAL_PATH, special_doc)
    html_path = render_research_library(out_path=LIBRARY_HTML_OUT, data=doc)

    if issue_body_out and (newly_added or topic_added):
        Path(issue_body_out).write_text(
            render_issue_notification(newly_added, topic_added, run_day),
            encoding="utf-8",
        )
        print(f"[reports] 已写出 Issue 提醒正文：{issue_body_out}")

    print(
        f"[reports] 同步完成：共 {len(doc['reports'])} 份报告（新增 {len(newly_added)} 份，新入选题池 {len(topic_added)} 条）；"
        f"已输出 {REPORTS_MD.name}、{WATCH_PATH.name}、{SPECIAL_PATH.name} 与 {html_path.relative_to(ROOT)}"
    )
    return topic_added


def generate_reports(
    day_str: str | None = None,
    *,
    lookback_days: int = 14,
    backfill_2026: bool = False,
    no_topic_pool: bool = False,
    sync_only: bool = False,
    dry_run: bool = False,
    issue_body_out: str | None = None,
) -> None:
    run_ts = now_bj()
    run_day = parse_day(day_str) if day_str else run_ts.date()
    doc = _load_or_init_library()

    newly_added: list[dict[str, Any]] = []
    if not sync_only:
        candidates, allowed_urls = research_new_reports(
            doc.get("reports") or [],
            run_day,
            lookback_days=lookback_days,
            backfill_2026=backfill_2026,
        )
        accepted, rejected = validate_and_filter_candidates(
            candidates,
            allowed_urls,
            doc.get("reports") or [],
            run_day,
        )
        if rejected:
            print(f"[reports] 门禁跳过/拦截 {len(rejected)} 条候选：")
            for msg in rejected[:15]:
                print(f"  - {msg}")
        if accepted:
            doc.setdefault("reports", []).extend(accepted)
            newly_added = accepted
        doc.setdefault("run_log", []).insert(
            0,
            {
                "at": iso_bj(run_ts),
                "text": (
                    f"例行巡检（回看 {lookback_days} 天{'，含 2026 回填' if backfill_2026 else ''}）："
                    f"新增 {len(accepted)} 份，拦截/跳过 {len(rejected)} 条。"
                )[:580],
                "added_count": len(accepted),
            },
        )
        doc["run_log"] = doc["run_log"][:100]

    sync_all_outputs(
        doc,
        run_day,
        run_ts,
        newly_added,
        update_topic_pool=not no_topic_pool,
        dry_run=dry_run,
        issue_body_out=issue_body_out,
    )


def main() -> None:
    ap = argparse.ArgumentParser(description="CB Insights & PitchBook AI 研报监控与同步")
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--lookback-days", type=int, default=14, help="增量巡检回看天数")
    ap.add_argument("--backfill-2026", action="store_true", help="回填 2026-01-01 至今的报告")
    ap.add_argument("--no-topic-pool", action="store_true", help="不自动追加 TOPIC_POOL.md")
    ap.add_argument("--sync-only", action="store_true", help="仅根据现有 JSON 重建派生文档与看板，不联网检索")
    ap.add_argument("--dry-run", action="store_true", help="试运行，不写盘")
    ap.add_argument("--issue-body-out", help="将新增报告提醒 Markdown 写出至指定路径")
    args = ap.parse_args()
    generate_reports(
        args.day,
        lookback_days=args.lookback_days,
        backfill_2026=args.backfill_2026,
        no_topic_pool=args.no_topic_pool,
        sync_only=args.sync_only,
        dry_run=args.dry_run,
        issue_body_out=args.issue_body_out,
    )


if __name__ == "__main__":
    main()
