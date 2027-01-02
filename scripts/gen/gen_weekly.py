#!/usr/bin/env python3
"""生成每周六「一周行业纵览」data/weekly/YYYY-MM-DD.json。

用法：
  python3 -m scripts.gen.gen_weekly [--day YYYY-MM-DD] [--force] [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from typing import Any

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    GENERATOR_BY,
    iso_utc,
    load_editorial_plan,
    load_recent_docs,
    load_spec,
    normalize_url_https,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


SEGMENTS_10 = [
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


def _format_weekly_plan_guidance(plan: dict[str, Any] | None) -> str:
    """将周一选题会计划中的 weeklyGuidance / theme / editorialNotes 格式化为周纵览提示块。"""
    if not isinstance(plan, dict):
        return ""
    status = str(plan.get("status") or "draft")
    lines = [f"【本周周一选题会引导（status={status}）】"]
    notes = (plan.get("editorialNotes") or "").strip()
    if notes:
        lines.append(f"- 主编备注（高优先级）：{notes}")
    theme = (plan.get("theme") or "").strip()
    if theme:
        lines.append(f"- 本期总主题：{theme}")
    if plan.get("issueDay") == "2027-01-02":
        from .issue11_review import guidance
        lines.append(guidance())
    wg = plan.get("weeklyGuidance")
    if isinstance(wg, dict):
        ft = [str(x).strip() for x in (wg.get("focusThemes") or []) if str(x).strip()]
        if ft:
            lines.append("- 本周焦点主题：" + "；".join(ft))
        ws = wg.get("watchSegments") or []
        if ws:
            seg_bits = [f"{x.get('seg', '')}（{x.get('reason', '')}）" for x in ws if isinstance(x, dict)]
            if seg_bits:
                lines.append("- 重点盯防产业链环节：" + "；".join(seg_bits))
        bw = wg.get("bubbleWatch") or []
        if bw:
            bw_bits = [f"{x.get('dim', '')}：{x.get('checkpoint', '')}" for x in bw if isinstance(x, dict)]
            if bw_bits:
                lines.append("- 泡沫四维重点验证点：" + "；".join(bw_bits))
        ce = wg.get("calendarEvents") or []
        if ce:
            ce_bits = [f"{x.get('date', '')} {x.get('event', '')}（{x.get('watch', '')}）" for x in ce if isinstance(x, dict)]
            if ce_bits:
                lines.append("- 本周已预设硬日程（请回看结果并更新）：" + "；".join(ce_bits))
    return "\n".join(lines)


def _collect_week_briefs(saturday: dt.date) -> list[dict[str, Any]]:
    start = saturday - dt.timedelta(days=7)
    end = saturday - dt.timedelta(days=1)
    out = []
    for p in sorted((DATA_DIR / "briefs").glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if start <= d <= end:
            out.append(json.loads(p.read_text("utf-8")))
    return out


def _next_issue_no(prev_weekly: dict[str, Any] | None) -> int:
    if prev_weekly and isinstance(prev_weekly.get("no"), int):
        return prev_weekly["no"] + 1
    return 8


def generate_weekly(day_str: str | None = None, *, force: bool = False, dry_run: bool = False) -> dict[str, Any]:
    d = parse_day(day_str)
    day_iso = d.isoformat()
    out_path = DATA_DIR / "weekly" / f"{day_iso}.json"
    if out_path.exists() and not force and not dry_run:
        print(f"[weekly] {out_path.name} 已存在，跳过（传 --force 覆盖）")
        return json.loads(out_path.read_text("utf-8"))

    recent_weekly = load_recent_docs("weekly", 1)
    prev = recent_weekly[-1] if recent_weekly else None
    no = _next_issue_no(prev)
    start = d - dt.timedelta(days=7)
    end = d - dt.timedelta(days=1)
    range_str = f"{start.month}月{start.day}日—{end.month}月{end.day}日"

    week_briefs = _collect_week_briefs(d)
    brief_days = [b["day"] for b in week_briefs if b.get("day")]
    briefs_digest = "\n".join(
        f"[{b['day']}] " + "；".join(it.get("title", "") for it in (b.get("items") or []))
        for b in week_briefs
    ) or "（本周暂无本地简报，请直接联网汇总过去 7 天要闻）"

    plan = load_editorial_plan(d)
    plan_guidance = _format_weekly_plan_guidance(plan)
    from .gen_domestic import load_domestic_summary
    domestic_summary = load_domestic_summary(DATA_DIR, max_events=6)
    domestic_block = (
        f"\n\n{domestic_summary}\n"
        "请确保 `中国 AI 产业链` 板块与上述国产替代 13 环节口径对齐（区分出货颗数/收入/算力、推理/训练、规划/量产）。"
        if domestic_summary
        else ""
    )
    plan_block = (f"\n\n{plan_guidance}" if plan_guidance else "") + domestic_block

    research_prompt = f"""请检索 {range_str}（{start.isoformat()} 至 {end.isoformat()}，美股截至 {end.isoformat()} 收盘）全球与中国 AI 产业一周全貌，用于《AI商业周刊》第 {no:02d} 期「一周行业纵览」。

本周每日简报线索：
{briefs_digest}{plan_block}

请补充并核实：
1. 资本市场一周表现：英伟达、微软、谷歌、亚马逊、Meta、博通、台积电、甲骨文、CoreWeave、寒武纪/海光/中芯等关键标的及纳指/费城半导体指数的一周涨跌与核心催化。
2. 10 个产业链环节各自本周最重要的事件、核心读数与冷暖温度（升温/降温/分化/持平）：{', '.join(SEGMENTS_10)}。
3. 泡沫四维温度计（估值 val、债务/信用 debt、交易拥挤度 crowd、现金流/盈利 cash）最新读数与状态（平稳/观察/警示）。
4. 下周（{d.isoformat()} 起未来 7–10 天）最重要的 5–8 个行业日程（财报、政策、发布会、限售解禁等）。
请附带权威来源标题与 https 链接。"""

    print(f"[weekly] 正在检索第 {no:02d} 期（{range_str}）一周行业纵览...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True)
    print(f"[weekly] 检索完成：获取 {len(research.sources)} 条来源链接")

    spec_text = load_spec("weekly")
    prev_bubble = json.dumps(prev.get("bubble"), ensure_ascii=False, indent=2)[:5500] if prev else ""
    prev_sample = json.dumps(
        {k: prev.get(k) for k in ("markets", "news", "overview", "ahead") if prev and k in prev},
        ensure_ascii=False,
        indent=2,
    )[:4500] if prev else ""

    synth_prompt = f"""请生成《AI商业周刊》第 {no:02d} 期「一周行业纵览」完整 JSON。

【固定元信息】
- day: "{day_iso}"
- no: {no}
- range: "{range_str}"
- briefDays: {json.dumps(brief_days, ensure_ascii=False)}
- generated: {{"at": "{iso_utc()}", "by": "{GENERATOR_BY}"}}

【硬性要求】
1. `overview` 必须严格包含以下 10 个 `seg`（顺序和名称必须完全一致，不能多不能少）：
   {json.dumps(SEGMENTS_10, ensure_ascii=False)}
   每条含 `seg`, `temp`（升温/降温/分化/持平）, `headline`, `reading`, `sources`（1–3条，每条含 label/url/level）。
2. `news` 放 6 条本周重点新闻，每条含 `date`（如 `"{end.month}.{end.day:02d}"`）, `field`, `title`, `what`, `why`, `next`, `level`, `sources`。
3. `markets` 含 `stats`（4 项核心指标）和 `lines`（3 条市场叙事，每条结构与样例一致）。
4. `bubble` 沿用上期 `dims` 4 个维度 ID（`val`, `debt`, `crowd`, `cash`）和 `items`（8–24 条指标），更新 `asOf: "{d.year}.{d.month:02d}.{d.day:02d}"`、最新读数与状态（平稳/观察/警示）。
5. `ahead` 放 5–8 条下周日程，每条含 `date`, `event`, `watch`。
6. 所有 URL 必须使用真实 https:// 链接（来自下方检索来源清单或上期未变动的历史链接）。{plan_block}

【规范摘录】
{spec_text[:2800]}

【上期 bubble 结构参考（保留其四维框架并更新最新读数）】
{prev_bubble}

【上期 markets/news/overview/ahead 结构参考】
{prev_sample}

【本周检索资料】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources, limit=50)}

请直接输出完整 JSON。"""

    doc: dict[str, Any] = {}
    last_errs: list[str] = []
    for attempt in range(3):
        p_try = synth_prompt + (
            "\n\n【上次输出校验失败，请修正以下问题】\n" + "\n".join(f"- {e}" for e in last_errs) if attempt > 0 else ""
        )
        doc = generate_json(p_try, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.2)
        doc["day"] = day_iso
        doc["no"] = no
        doc["range"] = range_str
        doc["briefDays"] = brief_days
        doc["generated"] = {"at": iso_utc(), "by": GENERATOR_BY}

        # 规范化所有 URL
        for sec in ("overview", "news"):
            for it in doc.get(sec) or []:
                for s in it.get("sources") or []:
                    if isinstance(s, dict) and s.get("url"):
                        s["url"] = normalize_url_https(s["url"])

        last_errs = []
        if day_iso == "2027-01-02":
            from .issue11_review import check_copy
            try:
                check_copy(doc)
            except ValueError as e:
                last_errs.append(f"核查表门禁：{e}")
        last_errs.extend(validate_against_schema("weekly", doc))
        if not last_errs:
            break
        print(f"[weekly] 第 {attempt + 1} 次校验失败：{last_errs[:4]}", file=sys.stderr)

    if last_errs:
        raise RuntimeError("周纵览校验失败: " + "; ".join(last_errs[:5]))

    if dry_run:
        print(json.dumps(doc, ensure_ascii=False, indent=2)[:2000])
    else:
        save_json(out_path, doc)
        print(f"[weekly] 已写入 {out_path}（第 {no:02d} 期，{len(doc.get('news', []))} 条要闻，{len(doc.get('overview', []))} 个板块）")
    return doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 一周行业纵览")
    ap.add_argument("--day", help="周六日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    ap.add_argument("--dry-run", action="store_true", help="仅生成校验，不写盘")
    args = ap.parse_args()
    generate_weekly(args.day, force=args.force, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
