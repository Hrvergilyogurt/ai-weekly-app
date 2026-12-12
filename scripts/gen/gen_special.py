#!/usr/bin/env python3
"""生成特别报道 data/specials/<slug>.json（支持自动选题或手动指定题目）。

用法：
  python3 -m scripts.gen.gen_special --topic "题目或方向" [--slug custom-slug] [--day YYYY-MM-DD] [--dry-run]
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
    check_sources,
    fmt_date_cn,
    iso_bj,
    load_recent_docs,
    load_spec,
    normalize_url_https,
    now_bj,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


def _safe_slug(slug: str) -> str:
    s = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    return s[:48] or f"special-{now_bj().strftime('%Y%m%d')}"


def generate_special(
    topic: str | None = None,
    *,
    slug: str | None = None,
    day_str: str | None = None,
    dry_run: bool = False,
) -> tuple[str, dict[str, Any]]:
    d = parse_day(day_str)
    day_iso = d.isoformat()
    date_cn = fmt_date_cn(d)

    existing_slugs = sorted(p.stem for p in (DATA_DIR / "specials").glob("*.json"))
    recent_briefs = load_recent_docs("briefs", 5)
    brief_hint = "\n".join(
        f"[{b['day']}] " + "；".join(it.get("title", "") for it in (b.get("items") or []))
        for b in recent_briefs
    )

    if topic:
        research_prompt = f"""当前日期 {date_cn}（{day_iso}）。请围绕专题《{topic}》做一次深度产业与财经调研，供《AI商业周刊》撰写「特别报道 · 网站先发」长文（约 3000–5000 字）。

请检索并整理：
1. 事件脉络与最新进展（精确到日期与当事方）。
2. 核心财务/产能/市场/政策数字（至少 6–10 组可核实指标，标注统计口径）。
3. 产业链上下游影响、多空分歧与关键验证节点。
4. 至少 8–15 条权威一手或主流财经媒体来源链接。"""
    else:
        research_prompt = f"""当前日期 {date_cn}（{day_iso}）。请从近 5 天 AI 商业与产业界最重大、最具结构性影响的事件中，选定 1 个最值得写成深度「特别报道」的选题（不要与已有专题重复：{', '.join(existing_slugs[-15:])}）。

近期每日简报线索：
{brief_hint}

请完成深度调研，列出事件脉络、6–10 组核心可核实数据、产业链影响、多空分歧与 8–15 条权威来源链接。"""

    print(f"[special] 正在深度调研特别报道（topic={topic or '自动选题'}）...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True)
    print(f"[special] 调研完成：获取 {len(research.sources)} 条来源链接")

    spec_text = load_spec("specials")
    course_outline = load_spec("course_outline")[:2500]
    sample_special = load_recent_docs("specials", 1)
    sample_str = json.dumps(sample_special[0], ensure_ascii=False, indent=2)[:3500] if sample_special else ""

    synth_prompt = f"""请将下方深度调研资料写成《AI商业周刊》「特别报道 · 网站先发」的完整 JSON，并在顶层附带一个 `suggested_slug`（纯英文小写短词+连字符，如 `nvidia-rubin-compliance`；保存前程序会移除该临时字段）。

【固定元信息】
- day: "{day_iso}"
- asOf: "{date_cn}"（必须包含 YYYY年M月D日，网站按此倒序排列）
- updatedAt: "{iso_bj()}"
- section: "特别报道 · 网站先发"
- column: "特别报道"
- issueLabel: "网站先发"

【正文块 body 规则（非常重要）】
- body 放 25–55 个块，长度约 3000–5000 字，估算 `minutes`（通常 10–25 分钟）。
- 仅允许使用以下 8 种块类型 `t`（禁止使用 `note` 和 `quote`，网站会降级）：
  - `stats`: `{{"t": "stats", "items": [{{"v": "数字", "l": "说明"}}]}}`（最多 8 项，适合放在开头做核心指标卡）
  - `h`: `{{"t": "h", "text": "小标题"}}`
  - `p`: `{{"t": "p", "text": "段落正文，可用 ==重点短语== 做黄色高亮"}}`
  - `list`: `{{"t": "list", "items": ["要点1", "要点2"]}}`
  - `table`: `{{"t": "table", "head": [...], "rows": [[...]], "cap": "表注"}}`
  - `ask`: `{{"t": "ask", "q": "关键问题", "a": "简明回答"}}`
  - `formula`: `{{"t": "formula", "text": "公式或算式", "note": "口径说明"}}`
  - `steps`: `{{"t": "steps", "items": ["步骤/推演1", "..."]}}`
- `module` 请对照下方课程提纲，填写最贴合的课程模块（格式如 `"课程模块二 · 2.2"`）。
- `sources` 放 6–20 条，URL 必须来自下方检索来源清单。

【课程提纲参考】
{course_outline}

【规范摘录】
{spec_text[:2500]}

【风格样例】
{sample_str}

【调研资料】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources, limit=40)}

请直接输出 JSON 对象。"""

    doc: dict[str, Any] = {}
    chosen_slug = slug or ""
    last_errs: list[str] = []

    for attempt in range(3):
        p_try = synth_prompt + (
            "\n\n【上次校验失败，请修正】\n" + "\n".join(f"- {e}" for e in last_errs) if attempt > 0 else ""
        )
        doc = generate_json(p_try, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.3)
        if not chosen_slug:
            chosen_slug = _safe_slug(str(doc.pop("suggested_slug", "") or f"special-{day_iso.replace('-', '')}"))
        else:
            doc.pop("suggested_slug", None)
            chosen_slug = _safe_slug(chosen_slug)

        doc["day"] = day_iso
        doc["asOf"] = date_cn
        doc["updatedAt"] = iso_bj()
        doc.setdefault("section", "特别报道 · 网站先发")
        doc.setdefault("column", "特别报道")
        doc.setdefault("issueLabel", "网站先发")

        # 清理不支持的 block 类型
        cleaned_body = []
        for blk in doc.get("body") or []:
            if not isinstance(blk, dict):
                continue
            if blk.get("t") in ("note", "quote"):
                blk = {"t": "p", "text": blk.get("text", "")}
            cleaned_body.append(blk)
        doc["body"] = cleaned_body

        for s in doc.get("sources") or []:
            if isinstance(s, dict) and s.get("url"):
                s["url"] = normalize_url_https(s["url"])

        last_errs = validate_against_schema("specials", doc)
        last_errs.extend(check_sources(doc.get("sources") or []))
        if not last_errs:
            break
        print(f"[special] 第 {attempt + 1} 次校验失败：{last_errs[:4]}", file=sys.stderr)

    if last_errs:
        raise RuntimeError("特别报道校验失败: " + "; ".join(last_errs[:5]))

    out_path = DATA_DIR / "specials" / f"{chosen_slug}.json"
    if dry_run:
        print(f"[special] dry-run slug={chosen_slug}, title={doc.get('title')}, blocks={len(doc.get('body', []))}")
    else:
        save_json(out_path, doc)
        print(f"[special] 已写入 {out_path}（{doc.get('title')}，{len(doc.get('body', []))} 个正文块）")
    return chosen_slug, doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 特别报道")
    ap.add_argument("--topic", help="指定专题题目或方向（不传则结合本周热点自动选题）")
    ap.add_argument("--slug", help="指定文件名 slug（英文小写+连字符）")
    ap.add_argument("--day", help="发布日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--dry-run", action="store_true", help="仅测试不落盘")
    args = ap.parse_args()
    generate_special(args.topic, slug=args.slug, day_str=args.day, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
