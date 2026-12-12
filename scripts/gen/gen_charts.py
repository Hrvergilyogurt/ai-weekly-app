#!/usr/bin/env python3
"""每周一更新数据周报图表 data/charts/*.json（保留站点硬编码键名）与 data/sitedata/progress.json。

用法：
  python3 -m scripts.gen.gen_charts [--only ai_labs] [--day YYYY-MM-DD] [--dry-run]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    fmt_date_cn,
    iso_utc,
    load_spec,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


HARDCODED_HINTS = {
    "hyperscalers": "必须保留 company_cn 为 'Alphabet' 和 '亚马逊' 的行，不要改名。",
    "ai_labs": "必须保留 item 为 'Anthropic 三季度收入'、'OpenAI 本轮已获承诺'、'OpenAI 本轮原目标'、'OpenAI 本轮下调后目标'、'OpenAI 本轮估值'、'OpenAI 此前寻求估值' 的精确键名。",
    "indicators": "必须保留 group === 'cn_unemp' 的行及其字段结构。",
    "token_share": "必须保留 provider 为 'Anthropic' 和 'OpenAI' 的行。",
    "unicorns": "仅在有新融资/新晋独角兽时追加或更新行，保留既有历史行，不要删减历史记录。",
}


def _update_chart_table(path: Path, day_iso: str, date_cn: str, *, dry_run: bool = False) -> bool:
    name = path.stem
    current = json.loads(path.read_text("utf-8"))
    hint = HARDCODED_HINTS.get(name, "")

    research_prompt = f"""当前日期为 {date_cn}（{day_iso}）。请核查《AI商业周刊》数据周报表 `{name}`（上次更新：{current.get('asOf')}）中是否有新的权威公开数据、财报、融资或市场份额读数需要更新。

现有数据摘要（共 {len(current.get('rows') or [])} 行）：
{json.dumps(current, ensure_ascii=False, indent=2)[:5500]}

请列出截至 {day_iso} 确凿可核实的新变化（附来源链接与日期）；如果某行无新变化则保留原值。"""

    print(f"[charts] 正在核查更新 data/charts/{name}.json ...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT)

    synth_prompt = f"""请基于现有 JSON 和最新检索结果，输出更新后的 `data/charts/{name}.json` 完整 JSON。

【硬性要求】
1. 严格保持现有 JSON 的顶层字段与 `rows` 每行的键名结构完全一致。
2. 更新 `asOf` 为 `"{date_cn}"`，`report` 为 `"数据周报 {day_iso}"`，`updatedAt` 为 `"{iso_utc()}"`。
3. {hint}
4. 没有新数据的行原样保留；有新数据的行更新数值、`date`、`source_url`（必须来自下方真实链接或原链接）、`evidence`。

【现有完整 JSON】
{json.dumps(current, ensure_ascii=False, indent=2)[:12000]}

【最新检索结果】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources)}

请直接输出完整 JSON。"""

    spec_hint = load_spec("charts")[:1500]
    if spec_hint:
        synth_prompt = synth_prompt + "\n\n【图表规范补充】\n" + spec_hint

    updated: dict[str, Any] = {}
    last_errs: list[str] = []
    for attempt in range(2):
        p_try = synth_prompt + (
            "\n\n【上次校验失败，请修正】\n" + "\n".join(f"- {e}" for e in last_errs) if attempt > 0 else ""
        )
        updated = generate_json(p_try, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.15)
        updated["asOf"] = date_cn
        updated["report"] = f"数据周报 {day_iso}"
        updated["updatedAt"] = iso_utc()
        last_errs = validate_against_schema("charts", updated)
        if not last_errs:
            break
        print(f"[charts] {name} 第 {attempt + 1} 次校验失败：{last_errs[:3]}", file=sys.stderr)

    if last_errs:
        print(f"[charts] {name} 校验未通过，保留原文件：{last_errs[:3]}", file=sys.stderr)
        return False

    if dry_run:
        print(f"[charts] dry-run {name}: {len(updated.get('rows') or [])} rows")
    else:
        save_json(path, updated)
        print(f"[charts] 已更新 {path}（{len(updated.get('rows') or [])} 行）")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description="更新 AI商业周刊 数据周报图表")
    ap.add_argument("--only", help="仅更新指定表名，如 ai_labs")
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--dry-run", action="store_true", help="仅测试不落盘")
    args = ap.parse_args()

    d = parse_day(args.day)
    day_iso = d.isoformat()
    date_cn = fmt_date_cn(d)

    targets = sorted((DATA_DIR / "charts").glob("*.json"))
    if args.only:
        targets = [p for p in targets if p.stem == args.only]
    if not targets:
        print("[charts] 未找到匹配的数据表", file=sys.stderr)
        sys.exit(1)

    ok = 0
    for p in targets:
        if _update_chart_table(p, day_iso, date_cn, dry_run=args.dry_run):
            ok += 1
    print(f"[charts] 完成：{ok}/{len(targets)} 张数据表更新成功")


if __name__ == "__main__":
    main()
