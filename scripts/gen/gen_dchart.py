#!/usr/bin/env python3
"""生成每日图表 data/dcharts/YYYY-MM-DD.json 并渲染 SVG 至 assets/blob/<md5>.svg。

用法：
  python3 -m scripts.gen.gen_dchart [--day YYYY-MM-DD] [--force] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    GENERATOR_BY,
    check_sources,
    fmt_asof_bj,
    fmt_date_cn,
    iso_bj,
    load_editorial_plan,
    load_recent_docs,
    load_spec,
    normalize_url_https,
    now_bj,
    parse_day,
    save_json,
    store_blob,
    validate_against_schema,
    weekday_cn,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


def _render_chart_svg(spec: dict[str, Any]) -> str:
    from .render.svgchart import render

    return render(spec)


def _format_dchart_plan_hint(plan: dict[str, Any] | None) -> str:
    if not isinstance(plan, dict):
        return ""
    dg = plan.get("dailyGuidance")
    ideas = [str(x).strip() for x in (dg.get("dchartIdeas") or []) if str(x).strip()] if isinstance(dg, dict) else []
    if not ideas:
        return ""
    return (
        "\n本周选题会「每日一图」候选方向（次于今日简报重大突发数据，如尚未成图可优先考虑）：\n"
        + "\n".join(f"- {x}" for x in ideas[:5])
        + "\n"
    )


def _build_research_prompt(
    day_str: str,
    today_brief: dict[str, Any] | None,
    recent_titles: list[str],
    *,
    plan_hint: str = "",
) -> str:
    brief_hint = ""
    if today_brief:
        titles = [it.get("title", "") for it in (today_brief.get("items") or [])]
        brief_hint = "今日简报主题参考：\n" + "\n".join(f"- {t}" for t in titles)
    avoid = "\n".join(f"- {t}" for t in recent_titles[-10:]) or "（无）"
    return f"""请为《AI商业周刊》{day_str} 的「今日图表」栏目寻找一组最值得做成数据图表的 AI 商业/宏观/资本市场/算力产业链数据。

{brief_hint}

近 10 期图表题目（请勿重复）：
{avoid}{plan_hint}

要求：
1. 数据必须来自一手财报、政府/央行/监管机构公告、行业研究机构或主流财经媒体，且包含完整的具体数值序列（至少 4–10 个数据点，适合画成横条图 hbar、柱状图 column 或折线图 line）。
2. 明确标出数据单位、统计口径、时间区间、以及 1–3 条权威来源链接。
3. 提炼 3 段解读（每段 60–150 字）：读数含义、背后的产业驱动力、以及接下来要盯的变量。"""


def _build_synthesis_prompt(
    day_str: str,
    date_cn: str,
    wday: str,
    asof: str,
    compact_day: str,
    research_text: str,
    sources_text: str,
    sample_dchart: dict[str, Any] | None,
    spec_text: str,
) -> str:
    sample_str = json.dumps(sample_dchart, ensure_ascii=False, indent=2)[:3500] if sample_dchart else ""
    return f"""请根据下方检索资料，生成《AI商业周刊》{date_cn}（{wday}）「今日图表」的完整 JSON。

【固定元信息】
- day: "{day_str}"
- date: "{date_cn}"
- weekday: "{wday}"
- asOf: "{asof}"
- generated: {{"at": "{iso_bj()}", "by": "{GENERATOR_BY}"}}
- file 与 spec.file 必须相同，格式为 `d{compact_day}-<英文短词slug>.svg`（全小写字母、数字与连字符，如 `d{compact_day}-ai-capex.svg`）。
- url 先填占位 `"/_blob/00000000000000000000000000000000"`（程序渲染 SVG 后会自动替换为真实 MD5 blob 地址）。

【spec 规则】
- 同一图只比较单位和时间口径一致的量。spec.unit 写清单位与统计对象，预测、公司指引、教学假设要在标签中明示。分类名较长用横条图。图注给来源与报告期，alt 说明结论和例外。
- spec.type 必须是 `hbar`、`column` 或 `line` 之一，spec.width 固定为 `"wide"`。
- 若 type == "hbar"：提供 `rows`（每项含 `label`、`value`，可选 `note`）；
- 若 type == "column"：提供 `x`（字符串数组）与 `series`（每项含 `name`、`values` 数字数组，长度与 `x` 一致）；或 `rows`；
- 若 type == "line"：提供 `x`（字符串数组）与 `series`（每项含 `name`、`values` 数字/null 数组，长度与 `x` 一致），并给出合理的 `ymin`、`ymax`、`decimals`。
- `spec.note` 简洁说明统计口径与时间点；`spec.alt` 与顶层 `alt`、`caption` 清晰概括图表核心数字。
- `read` 为 3–4 段中文解读（不要使用 `==高亮==`）。
- `checks` 为 3–5 个简短核查标签（如 `"口径已核对"`, `"一手公告"`）。
- `srcs` 为 1–3 条来源，URL 必须来自下方来源清单。
- `link` 为对象 `{{"view": "...", "label": "...", "anchor": "..."}}`（anchor 可选）。

【规范摘录】
{spec_text[:2800]}

【样例】
{sample_str}

【检索资料】
{research_text}

【检索来源清单】
{sources_text}

请直接输出 JSON 对象。"""


def _post_normalize(doc: dict[str, Any], day_str: str, date_cn: str, wday: str, asof: str, compact_day: str) -> dict[str, Any]:
    doc["day"] = day_str
    doc["date"] = date_cn
    doc["weekday"] = wday
    doc["asOf"] = asof
    doc["generated"] = {"at": iso_bj(), "by": GENERATOR_BY}

    spec = doc.get("spec") or {}
    raw_file = (doc.get("file") or spec.get("file") or f"d{compact_day}-chart.svg").strip()
    if not re.match(rf"^d{compact_day}-[a-z0-9-]+\.svg$", raw_file):
        slug = re.sub(r"[^a-z0-9-]+", "-", raw_file.lower().replace(".svg", "")).strip("-")
        slug = re.sub(r"^d\d{8}-", "", slug) or "chart"
        raw_file = f"d{compact_day}-{slug[:32]}.svg"
    doc["file"] = raw_file
    spec["file"] = raw_file
    spec["width"] = "wide"
    if not spec.get("theme"):
        tag = str(doc.get("tag") or "").strip()
        if any(k in tag for k in ("资本", "信用", "金融", "新云", "财报", "宏观", "市场")):
            spec["theme"] = "ft_warm"
        elif any(k in tag for k in ("数据中心", "芯片", "算力", "服务器", "供应", "硬件", "电力", "能源")):
            spec["theme"] = "slate_eng"
        elif any(k in tag for k in ("软件", "应用", "模型", "智能体", "监管", "政策")):
            spec["theme"] = "indigo_tech"
        else:
            spec["theme"] = "house"
    if not spec.get("alt") and doc.get("alt"):
        spec["alt"] = doc["alt"]
    if not doc.get("alt") and spec.get("alt"):
        doc["alt"] = spec["alt"]
    doc["spec"] = spec

    # 剥离 read 中的 == 标记
    doc["read"] = [re.sub(r"==([^=]+)==", r"\1", r) for r in (doc.get("read") or [])]

    for s in doc.get("srcs") or []:
        if isinstance(s, dict) and s.get("url"):
            s["url"] = normalize_url_https(s["url"])

    if isinstance(doc.get("link"), str):
        doc["link"] = {"view": doc["link"], "label": "站内追踪"}

    return doc


def generate_dchart(day_str: str | None = None, *, force: bool = False, dry_run: bool = False) -> dict[str, Any]:
    d = parse_day(day_str)
    day_iso = d.isoformat()
    compact = day_iso.replace("-", "")
    out_path = DATA_DIR / "dcharts" / f"{day_iso}.json"
    if out_path.exists() and not force and not dry_run:
        print(f"[dchart] {out_path.name} 已存在，跳过（传 --force 覆盖）")
        return json.loads(out_path.read_text("utf-8"))

    brief_path = DATA_DIR / "briefs" / f"{day_iso}.json"
    today_brief = json.loads(brief_path.read_text("utf-8")) if brief_path.exists() else None
    recent = load_recent_docs("dcharts", 10)
    recent_titles = [c.get("title", "") for c in recent]
    sample = recent[-1] if recent else None
    spec_text = load_spec("dcharts")

    plan = load_editorial_plan(d)
    plan_hint = _format_dchart_plan_hint(plan)

    print(f"[dchart] 正在检索 {day_iso} 的今日图表数据...")
    research = research_with_search(
        _build_research_prompt(day_iso, today_brief, recent_titles, plan_hint=plan_hint),
        system=EDITORIAL_SYSTEM_PROMPT,
    )
    print(f"[dchart] 检索完成：获取 {len(research.sources)} 条来源链接")

    date_cn = fmt_date_cn(d)
    wday = weekday_cn(d)
    asof = fmt_asof_bj(now_bj())
    sources_text = format_sources_for_prompt(research.sources)

    prompt = _build_synthesis_prompt(day_iso, date_cn, wday, asof, compact, research.text, sources_text, sample, spec_text)
    doc: dict[str, Any] = {}
    svg_text = ""
    last_errs: list[str] = []

    for attempt in range(3):
        prompt_try = (
            prompt
            + ("\n\n【上次输出校验/渲染失败，请修正】\n" + "\n".join(f"- {e}" for e in last_errs) if attempt > 0 else "")
        )
        doc = generate_json(prompt_try, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.2)
        doc = _post_normalize(doc, day_iso, date_cn, wday, asof, compact)

        errs: list[str] = []
        try:
            svg_text = _render_chart_svg(doc["spec"])
            if "<svg" not in svg_text:
                errs.append("渲染器未输出合法 SVG")
        except Exception as e:
            errs.append(f"SVG 渲染失败: {e}")

        if not errs:
            # 临时填合法 blob 占位用于 Schema 校验
            if not dry_run:
                _, blob_url = store_blob(svg_text.encode("utf-8"), "svg")
                doc["url"] = blob_url
            else:
                doc["url"] = "/_blob/00000000000000000000000000000000"

        errs.extend(validate_against_schema("dcharts", doc))
        errs.extend(check_sources(doc.get("srcs") or []))

        if not errs:
            last_errs = []
            break
        last_errs = errs
        print(f"[dchart] 第 {attempt + 1} 次校验失败：{errs[:3]}", file=sys.stderr)

    if last_errs:
        raise RuntimeError(f"今日图表校验失败: " + "; ".join(last_errs[:5]))

    if dry_run:
        print(json.dumps(doc, ensure_ascii=False, indent=2)[:2000])
        print(f"[dchart] dry-run SVG 长度: {len(svg_text)} 字符")
    else:
        save_json(out_path, doc)
        print(f"[dchart] 已写入 {out_path} 与 {doc['url']}（{doc['title']}）")
    return doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 每日图表")
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="若当日已存在则覆盖")
    ap.add_argument("--dry-run", action="store_true", help="仅生成并校验，不落盘")
    args = ap.parse_args()
    generate_dchart(args.day, force=args.force, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
