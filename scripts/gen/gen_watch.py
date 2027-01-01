#!/usr/bin/env python3
"""更新关键节点监测面板 data/sitedata/watch-*.json（增量更新，有新进展才写日志）。

用法：
  python3 -m scripts.gen.gen_watch [--only watch-ai-capex] [--dry-run]
"""

from __future__ import annotations

import argparse
import os
import json
import sys
from pathlib import Path
from typing import Any

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    check_sources,
    fmt_asof_full_bj,
    iso_bj,
    normalize_url_https,
    now_bj,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


VALID_STATUS = {"pending", "watching", "pro", "con", "mixed"}
from .daily_state import WEEKLY_MANAGED_WATCHES, checked_today


def _compact_panel_summary(doc: dict[str, Any]) -> str:
    items_summary = []
    for it in doc.get("items") or []:
        items_summary.append(
            {
                "id": it.get("id"),
                "name": it.get("name"),
                "question": it.get("question"),
                "status": it.get("status"),
                "statusLabel": it.get("statusLabel"),
                "when": it.get("when"),
                "latest": it.get("latest"),
            }
        )
    return json.dumps(
        {
            "title": doc.get("title"),
            "asOf": doc.get("asOf"),
            "items": items_summary,
            "recent_log": (doc.get("log") or [])[:5],
        },
        ensure_ascii=False,
        indent=2,
    )


def _update_one_watch(path: Path, *, dry_run: bool = False) -> bool:
    doc = json.loads(path.read_text("utf-8"))
    ts = now_bj()
    asof_full = fmt_asof_full_bj(ts)
    log_at = f"{ts.month} 月 {ts.day} 日 {ts.hour:02d}:{ts.minute:02d}"
    today_iso = ts.date().isoformat()

    if (os.getenv("AI_DAILY_DEDUP") == "1" and not dry_run
            and checked_today(doc, today_iso)
            and not validate_against_schema("sitedata", doc)):
        print(f"[watch] {path.name} 今日已完成，跳过重复巡检")
        return False

    summary = _compact_panel_summary(doc)
    research_prompt = f"""当前时间为 {asof_full}。下面是《AI商业周刊》专题监测面板「{doc.get('title')}」的现有状态（上次更新：{doc.get('asOf')}）：

{summary}

请联网检索自上次更新至今（截至 {today_iso}），上述监测条目（items）是否有**确凿的新进展、新财报读数、新政策表决、新价格/融资/监管公告**。
要求：
1. 仅报告真实发生且有权威来源链接的新变化；如果没有实质新进展，请明确说明「无实质新进展」。
2. 对每个有变化的 item，注明其 `id`、最新数字/事件摘要、是否改变 `status`（pending/watching/pro/con/mixed），以及对应的权威报道标题与 https 链接。"""

    print(f"[watch] 正在巡检 {path.name}（{doc.get('title')}）...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT)

    synth_prompt = f"""请根据下方检索结果，输出对监测面板「{doc.get('title')}」的增量更新指令 JSON。

【输出 JSON 结构】
{{
  "has_updates": true/false,
  "log_entry": "如果 has_updates 为 true，写 1 段 80–220 字的更新日志；否则空字符串",
  "item_updates": [
    {{
      "id": "必须与现有 items[].id 精确匹配",
      "status": "pending | watching | pro | con | mixed",
      "statusLabel": "严格不超过 20 个中文字符的状态短语",
      "latest": {{"date": "{today_iso}", "text": "最新读数与事实摘要（60–200字）"}},
      "new_sources": [
        {{"label": "机构：标题（YYYY-MM-DD）", "url": "https://...", "level": "企业披露|第三方可核实|第三方估算|本刊推算|媒体转述"}}
      ]
    }}
  ]
}}

【硬性要求】
1. 如果没有实质新进展，务必返回 `"has_updates": false, "item_updates": []`，不要凑数。
2. `statusLabel` 必须 <= 20 个字符（网站会硬截断）。
3. `new_sources[].url` 必须以 `https://` 开头且严格来自下方来源清单。

【现有面板摘要】
{summary[:4000]}

【检索结果】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources)}"""

    patch = generate_json(synth_prompt, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.15)
    doc["asOf"] = asof_full
    doc["updatedAt"] = iso_bj(ts)

    changed = False
    if patch.get("has_updates") and patch.get("item_updates"):
        by_id = {it["id"]: it for it in (doc.get("items") or []) if "id" in it}
        applied = 0
        for upd in patch["item_updates"]:
            it = by_id.get(upd.get("id"))
            if not it:
                continue
            st = upd.get("status")
            if st in VALID_STATUS:
                it["status"] = st
            if upd.get("statusLabel"):
                it["statusLabel"] = str(upd["statusLabel"]).strip()[:20]
            if isinstance(upd.get("latest"), dict) and upd["latest"].get("text"):
                prev_latest = it.get("latest")
                if prev_latest and isinstance(it.get("history"), list):
                    it["history"].insert(0, prev_latest)
                    it["history"] = it["history"][:20]
                it["latest"] = {
                    "date": upd["latest"].get("date") or today_iso,
                    "text": str(upd["latest"]["text"]).strip(),
                }
            existing_urls = {s.get("url") for s in (it.get("sources") or []) if isinstance(s, dict)}
            for s in upd.get("new_sources") or []:
                if not isinstance(s, dict):
                    continue
                url = normalize_url_https(s.get("url", ""))
                if not url.startswith("https://") or url in existing_urls:
                    continue
                s["url"] = url
                if not check_sources([s], require_https=True):
                    it.setdefault("sources", []).insert(0, s)
                    existing_urls.add(url)
            if isinstance(it.get("sources"), list):
                it["sources"] = it["sources"][:20]
            applied += 1

        if applied > 0:
            changed = True
            log_text = (patch.get("log_entry") or "").strip()
            if log_text:
                doc.setdefault("log", []).insert(0, {"at": log_at, "text": log_text})
                doc["log"] = doc["log"][:40]

    errs = validate_against_schema("sitedata", doc)
    if errs:
        print(f"[watch] {path.name} 校验失败，放弃写入：{errs[:3]}", file=sys.stderr)
        return False

    if dry_run:
        print(f"[watch] dry-run {path.name}: changed={changed}")
    else:
        save_json(path, doc)
        print(f"[watch] {path.name}: {'已更新进展' if changed else '无新进展（已刷新巡检时间）'}")
    return changed


def main() -> None:
    ap = argparse.ArgumentParser(description="巡检并更新 AI商业周刊 监测面板")
    ap.add_argument("--only", help="仅更新指定文件前缀，如 watch-ai-capex")
    ap.add_argument("--dry-run", action="store_true", help="仅测试，不写入文件")
    args = ap.parse_args()

    sitedata_dir = DATA_DIR / "sitedata"
    targets = sorted(sitedata_dir.glob("watch-*.json"))
    if args.only:
        targets = [p for p in targets if p.stem == args.only]
    else:
        skipped = [p.stem for p in targets if p.stem in WEEKLY_MANAGED_WATCHES]
        if skipped:
            print(f"[watch] 跳过周度托管面板（需 --only 显式运行）：{', '.join(skipped)}")
        targets = [p for p in targets if p.stem not in WEEKLY_MANAGED_WATCHES]
    if not targets:
        print("[watch] 未找到匹配的监测面板", file=sys.stderr)
        sys.exit(1)

    updated = 0
    for p in targets:
        if _update_one_watch(p, dry_run=args.dry_run):
            updated += 1
    print(f"[watch] 巡检完成：{len(targets)} 个面板，其中 {updated} 个有新进展")


if __name__ == "__main__":
    main()
