#!/usr/bin/env python3
"""生成每日简报 data/briefs/YYYY-MM-DD.json。

用法：
  python3 -m scripts.gen.gen_brief [--day YYYY-MM-DD] [--force] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    GENERATOR_BY,
    check_sources,
    fmt_asof_bj,
    fmt_date_cn,
    iso_utc,
    load_editorial_plan,
    load_recent_docs,
    load_spec,
    normalize_url_https,
    now_bj,
    parse_day,
    save_json,
    validate_against_schema,
    weekday_cn,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


def _format_brief_plan_hint(plan: dict[str, Any] | None) -> str:
    if not isinstance(plan, dict):
        return ""
    dg = plan.get("dailyGuidance")
    priorities = [str(x).strip() for x in (dg.get("briefPriorities") or []) if str(x).strip()] if isinstance(dg, dict) else []
    if not priorities:
        return ""
    theme = (plan.get("theme") or "").strip()
    lines = ["\n本周选题会软性关注线索（次于当日重大突发要闻，仅在相关动态发生时优先跟进）："]
    if theme:
        lines.append(f"- 本周总主题：{theme}")
    for p in priorities[:5]:
        lines.append(f"- {p}")
    return "\n".join(lines) + "\n"


def _build_research_prompt(day_str: str, recent_titles: list[str], *, plan_hint: str = "") -> str:
    avoid = "\n".join(f"- {t}" for t in recent_titles[-15:]) or "（无）"
    return f"""请检索截至北京时间 {day_str} 上午、过去 24–48 小时内全球与中国 AI 商业与产业界最重要的新闻、财报、监管政策、算力基础设施（芯片、数据中心、电力、存储）、大模型发布、资本市场与独角兽融资动态。

要求：
1. 选出 4–5 条信息密度最高、有确凿数字和一手或主流财经科技媒体来源的要闻（涵盖芯片/基础设施、模型/应用、资本市场/监管、中国 AI 产业中的至少 3 个维度）。
2. 避免与近 3 天已报道过的旧闻重复（除非今天有实质新进展）：
{avoid}
3. 选出 1 个「今日数字」（有明确口径、单位与一手/权威来源）。
4. 整理 2–3 条未来 3–14 天内值得跟踪的「今日看点」（财报日、政策表决、重要发布或限售解禁等）。
5. 选出 1–2 条值得延伸阅读的「订阅精选」（WSJ/FT/The Information/晚点/财新等深度报道）。{plan_hint}

请用中文详细列出每条新闻的：事件时间、核心事实、关键数字、产业影响、以及对应原始报道标题与链接。"""


def _build_synthesis_prompt(
    day_str: str,
    date_cn: str,
    wday: str,
    asof: str,
    research_text: str,
    sources_text: str,
    sample_brief: dict[str, Any] | None,
    spec_text: str,
) -> str:
    sample_str = json.dumps(sample_brief, ensure_ascii=False, indent=2)[:4200] if sample_brief else ""
    return f"""请将下面的检索资料整理成《AI商业周刊》{date_cn}（{wday}）的每日简报 JSON。

【固定元信息（必须原样填写）】
- day: "{day_str}"
- date: "{date_cn}"
- weekday: "{wday}"
- label: ""
- asOf: "{asof}"
- generated: {{"at": "{iso_utc()}", "by": "{GENERATOR_BY}"}}

【硬性规范】
1. items 放 4 或 5 条；每条必须包含 tag、title、text（150–320字）、why（60–150字）、srcs（1–3条）、link（必须是对象 `{{"view": "...", "label": "..."}}`，可选 anchor，绝不能是纯字符串）。
2. figure 必须包含 value、unit、text、src（src 必须是对象 `{{"label": "...", "url": "https://...", "level": "..."}}`，绝不能是纯字符串）。
3. watch 放 2–3 条，每条含 when、text；picks 放 1–2 条，每条含 from、title、text、src（对象）。
4. 所有 URL 必须严格来自下方「检索来源清单」，禁止编造或修改链接；禁止在正文中写 `==高亮==`（简报不解析该标记）。
5. source.level 只能是：企业披露 / 第三方可核实 / 第三方估算 / 本刊推算 / 媒体转述。
6. source.label 统一格式：机构：标题（YYYY-MM-DD）。
7. link.view 只能用合法站点视图，例如：board, industry, markets, data, domestic, progress, unicorns, topics, cases, companies, people, watch, dccredit, newjobs。

【规范摘录】
{spec_text[:3000]}

【风格样例（近期一期）】
{sample_str}

【检索资料】
{research_text}

【检索来源清单（仅允许引用这里的真实 URL）】
{sources_text}

请直接输出符合结构的完整 JSON 对象。"""


def _post_normalize(doc: dict[str, Any], day_str: str, date_cn: str, wday: str, asof: str) -> dict[str, Any]:
    doc["day"] = day_str
    doc["date"] = date_cn
    doc["weekday"] = wday
    doc["label"] = doc.get("label") if doc.get("label") in ("", "补发", "试刊") else ""
    doc["asOf"] = asof
    doc["generated"] = {"at": iso_utc(), "by": GENERATOR_BY}

    for item in doc.get("items") or []:
        if isinstance(item.get("link"), str):
            item["link"] = {"view": item["link"], "label": "站内追踪"}
        for s in item.get("srcs") or []:
            if isinstance(s, dict) and s.get("url"):
                s["url"] = normalize_url_https(s["url"])

    fig = doc.get("figure") or {}
    if isinstance(fig.get("src"), dict) and fig["src"].get("url"):
        fig["src"]["url"] = normalize_url_https(fig["src"]["url"])

    for p in doc.get("picks") or []:
        if isinstance(p.get("src"), dict) and p["src"].get("url"):
            p["src"]["url"] = normalize_url_https(p["src"]["url"])

    return doc


def _semantic_errors(doc: dict[str, Any]) -> list[str]:
    errs = validate_against_schema("briefs", doc)
    for i, item in enumerate(doc.get("items") or []):
        if not isinstance(item.get("link"), dict):
            errs.append(f"items[{i}].link 必须是对象（不能是字符串）")
        errs.extend([f"items[{i}].{e}" for e in check_sources(item.get("srcs") or [])])
        if "==" in (item.get("text") or "") or "==" in (item.get("why") or ""):
            errs.append(f"items[{i}] 正文不应包含 == 高亮标记")
    fig_src = (doc.get("figure") or {}).get("src")
    if not isinstance(fig_src, dict):
        errs.append("figure.src 必须是对象")
    else:
        errs.extend([f"figure.{e}" for e in check_sources([fig_src])])
    for i, p in enumerate(doc.get("picks") or []):
        if isinstance(p.get("src"), dict):
            errs.extend([f"picks[{i}].{e}" for e in check_sources([p["src"]])])
    return errs


def generate_brief(day_str: str | None = None, *, force: bool = False, dry_run: bool = False) -> dict[str, Any]:
    d = parse_day(day_str)
    day_iso = d.isoformat()
    out_path = DATA_DIR / "briefs" / f"{day_iso}.json"
    if out_path.exists() and not force and not dry_run:
        print(f"[brief] {out_path.name} 已存在，跳过（传 --force 覆盖）")
        return json.loads(out_path.read_text("utf-8"))

    recent = load_recent_docs("briefs", 3)
    recent_titles = [it.get("title", "") for b in recent for it in (b.get("items") or []) if it.get("title")]
    sample = recent[-1] if recent else None
    spec_text = load_spec("briefs")

    plan = load_editorial_plan(d)
    plan_hint = _format_brief_plan_hint(plan)

    print(f"[brief] 正在检索 {day_iso} 的 AI 商业要闻...")
    research = research_with_search(
        _build_research_prompt(day_iso, recent_titles, plan_hint=plan_hint),
        system=EDITORIAL_SYSTEM_PROMPT,
    )
    print(f"[brief] 检索完成：获取 {len(research.sources)} 条来源链接")

    date_cn = fmt_date_cn(d)
    wday = weekday_cn(d)
    asof = fmt_asof_bj(now_bj())
    sources_text = format_sources_for_prompt(research.sources)

    prompt = _build_synthesis_prompt(day_iso, date_cn, wday, asof, research.text, sources_text, sample, spec_text)
    doc: dict[str, Any] = {}
    last_errs: list[str] = []
    for attempt in range(3):
        if attempt > 0:
            prompt_try = (
                prompt
                + "\n\n【上次输出校验失败，请修正以下问题并重新输出完整 JSON】\n"
                + "\n".join(f"- {e}" for e in last_errs)
            )
        else:
            prompt_try = prompt
        doc = generate_json(prompt_try, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.2)
        doc = _post_normalize(doc, day_iso, date_cn, wday, asof)
        last_errs = _semantic_errors(doc)
        if not last_errs:
            break
        print(f"[brief] 第 {attempt + 1} 次校验发现 {len(last_errs)} 个问题：{last_errs[:3]}", file=sys.stderr)

    if last_errs:
        raise RuntimeError(f"简报校验失败（{len(last_errs)} 项）: " + "; ".join(last_errs[:5]))

    if dry_run:
        print(json.dumps(doc, ensure_ascii=False, indent=2)[:2000])
    else:
        save_json(out_path, doc)
        print(f"[brief] 已写入 {out_path}（{len(doc['items'])} 条要闻）")
    return doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 每日简报")
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="若当日已存在则覆盖")
    ap.add_argument("--dry-run", action="store_true", help="仅生成并校验，不落盘")
    args = ap.parse_args()
    generate_brief(args.day, force=args.force, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
