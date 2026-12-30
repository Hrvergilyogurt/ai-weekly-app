#!/usr/bin/env python3
"""维护并摘要「中国 AI 国产替代进度」单一事实源 data/sitedata/domestic.json。

用法：
  python3 -m scripts.gen.gen_domestic [--day YYYY-MM-DD] [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    check_sources,
    fmt_date_cn,
    load_recent_docs,
    normalize_url_https,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search


STAGES = ["受制", "起步", "替代中", "基本自主", "全球领先"]
SCORE_KEYS = ("share", "gap", "scale", "eco")
VALID_TRENDS = {"up", "flat", "down"}
MAX_EVENTS = 60
MAX_INDICATORS_PER_SEG = 6
MAX_CHANGELOG = 40


def load_domestic_summary(data_dir: Path | None = None, *, max_events: int = 8) -> str:
    """读取国产替代进度看板，提炼为供选题会、周纵览与正刊共用的紧凑中文上下文块。"""
    base = data_dir or DATA_DIR
    path = base / "sitedata" / "domestic.json"
    if not path.exists():
        return ""
    try:
        doc = json.loads(path.read_text("utf-8"))
    except Exception:
        return ""
    if not isinstance(doc, dict):
        return ""

    as_of = str(doc.get("asOf") or "").strip()
    lines = [f"【中国 AI 国产替代进度单一事实源（截至 {as_of or '未知'}）】"]
    summary = [str(s.get("text") or "").strip() for s in (doc.get("summary") or []) if isinstance(s, dict)]
    summary = [s for s in summary if s]
    if summary:
        lines.append("核心判断：")
        for s in summary[:5]:
            lines.append(f"- {s}")

    segments = doc.get("segments") or []
    if isinstance(segments, list) and segments:
        lines.append("13 环节状态与待验节点（四维评分 1–5，0=待评）：")
        for seg in segments:
            if not isinstance(seg, dict):
                continue
            sid = seg.get("id") or ""
            name = seg.get("name") or sid
            stage = seg.get("stage") or ""
            trend = seg.get("trend") or ""
            sc = seg.get("scores") or {}
            sc_str = "/".join(f"{k}:{sc.get(k, 0)}" for k in SCORE_KEYS)
            bottleneck = str(seg.get("bottleneck") or "").strip().replace("\n", " ")[:90]
            checks = [
                f"{nc.get('date', '')}:{nc.get('what', '')}"
                for nc in (seg.get("nextCheck") or [])[:2]
                if isinstance(nc, dict)
            ]
            chk_str = "；".join(checks)[:100]
            part = f"- [{sid}] {name}｜阶段:{stage}({trend})｜{sc_str}"
            if bottleneck:
                part += f"｜瓶颈:{bottleneck}"
            if chk_str:
                part += f"｜待验:{chk_str}"
            lines.append(part)

    events = [ev for ev in (doc.get("events") or []) if isinstance(ev, dict)]
    if events and max_events > 0:
        lines.append(f"近期关键事件（最新 {min(max_events, len(events))} 条）：")
        for ev in events[:max_events]:
            ev_date = str(ev.get("date") or "")
            ev_seg = str(ev.get("segment") or "")
            ev_text = str(ev.get("text") or "").strip().replace("\n", " ")[:180]
            src = ev.get("src") if isinstance(ev.get("src"), dict) else {}
            lvl = str(src.get("level") or "")
            suffix = f"〔{lvl}〕" if lvl else ""
            lines.append(f"- {ev_date} ({ev_seg}) {ev_text}{suffix}")

    lines.append("引用规范：相关文章须区分出货颗数/收入/算力、推理/训练、规划/量产，勿照搬内部文件名。")
    return "\n".join(lines)


def _clamp_int_step(old_val: int, new_val: Any) -> int:
    """将单次分数更新钳位在 [-1, +1] 步长内，避免单次巡检剧烈跳变。"""
    if isinstance(new_val, bool) or not isinstance(new_val, (int, float)):
        return old_val
    target = max(0, min(5, int(round(new_val))))
    if old_val == 0:
        # 从待评(0)切入实际评分时允许一次落到 1..5，否则最多变动 1 分
        return target
    if target == 0:
        return old_val
    if target > old_val + 1:
        return old_val + 1
    if target < old_val - 1:
        return old_val - 1
    return target


def _clamp_stage(old_stage: str, new_stage: Any) -> str:
    """阶段名称仅允许沿固定五档每次最多变动相邻 1 档。"""
    if not isinstance(new_stage, str) or new_stage not in STAGES:
        return old_stage
    if old_stage not in STAGES:
        return new_stage
    oi = STAGES.index(old_stage)
    ni = STAGES.index(new_stage)
    if ni > oi + 1:
        return STAGES[oi + 1]
    if ni < oi - 1:
        return STAGES[oi - 1]
    return new_stage


def _clean_source(src: Any) -> dict[str, str] | None:
    if not isinstance(src, dict):
        return None
    item = {
        "label": str(src.get("label") or "").strip(),
        "url": normalize_url_https(str(src.get("url") or "")),
        "level": str(src.get("level") or "").strip(),
    }
    if check_sources([item], require_https=True):
        return None
    return item


def _apply_patch(doc: dict[str, Any], patch: dict[str, Any], today_iso: str) -> tuple[dict[str, Any], bool]:
    """将 LLM 输出的增量补丁安全合并入 domestic.json 副本，返回 (updated_doc, changed)。"""
    updated = json.loads(json.dumps(doc, ensure_ascii=False))
    seg_map = {s["id"]: s for s in updated.get("segments") or [] if isinstance(s, dict) and s.get("id")}
    changed = False

    # 1. 新增事件（校验 segment 与 https 来源，按 (date, segment, text[:24]) 去重，倒序截断）
    existing_events = [ev for ev in (updated.get("events") or []) if isinstance(ev, dict)]
    seen_ev = {
        (str(ev.get("date") or ""), str(ev.get("segment") or ""), str(ev.get("text") or "")[:24])
        for ev in existing_events
    }
    added_events: list[dict[str, Any]] = []
    for raw_ev in patch.get("new_events") or []:
        if not isinstance(raw_ev, dict):
            continue
        seg_id = str(raw_ev.get("segment") or "").strip()
        text = str(raw_ev.get("text") or "").strip()
        ev_date = str(raw_ev.get("date") or today_iso).strip()
        if seg_id not in seg_map or len(text) < 10:
            continue
        try:
            dt.date.fromisoformat(ev_date)
        except ValueError:
            continue
        src = _clean_source(raw_ev.get("src"))
        if not src:
            continue
        key = (ev_date, seg_id, text[:24])
        if key in seen_ev:
            continue
        seen_ev.add(key)
        added_events.append({"date": ev_date, "segment": seg_id, "text": text[:600], "src": src})

    if added_events:
        all_events = added_events + existing_events
        all_events.sort(key=lambda x: str(x.get("date") or ""), reverse=True)
        updated["events"] = all_events[:MAX_EVENTS]
        changed = True

    # 2. 环节增量更新（钳位评分与阶段变化、校验指标来源、保留既有字段完整性）
    for su in patch.get("segment_updates") or []:
        if not isinstance(su, dict):
            continue
        seg_id = str(su.get("id") or "").strip()
        seg = seg_map.get(seg_id)
        if seg is None:
            continue
        seg_changed = False

        if su.get("stage"):
            ns = _clamp_stage(str(seg.get("stage") or ""), su.get("stage"))
            if ns != seg.get("stage"):
                seg["stage"] = ns
                seg_changed = True
        if su.get("trend") in VALID_TRENDS and su.get("trend") != seg.get("trend"):
            seg["trend"] = su["trend"]
            seg_changed = True

        new_scores = su.get("scores")
        if isinstance(new_scores, dict) and isinstance(seg.get("scores"), dict):
            for k in SCORE_KEYS:
                if k in new_scores:
                    old_v = int(seg["scores"].get(k, 0))
                    nv = _clamp_int_step(old_v, new_scores[k])
                    if nv != old_v:
                        seg["scores"][k] = nv
                        seg_changed = True

        for fld in ("verdict", "benchmark", "bottleneck"):
            val = su.get(fld)
            if isinstance(val, str) and len(val.strip()) >= 10 and val.strip() != seg.get(fld):
                seg[fld] = val.strip()[:600]
                seg_changed = True

        new_inds = su.get("new_indicators") or []
        if isinstance(new_inds, list) and new_inds:
            cur_inds = [x for x in (seg.get("indicators") or []) if isinstance(x, dict)]
            for raw_ind in new_inds:
                if not isinstance(raw_ind, dict):
                    continue
                i_name = str(raw_ind.get("name") or "").strip()
                i_val = str(raw_ind.get("value") or "").strip()
                i_date = str(raw_ind.get("date") or today_iso[:7]).strip()
                i_src = _clean_source(raw_ind.get("src"))
                if not i_name or not i_val or not i_src:
                    continue
                entry = {"name": i_name[:120], "value": i_val[:260], "date": i_date[:20], "src": i_src}
                replaced = False
                for idx, existing in enumerate(cur_inds):
                    if existing.get("name") == i_name:
                        cur_inds[idx] = entry
                        replaced = True
                        break
                if not replaced:
                    cur_inds.insert(0, entry)
                seg_changed = True
            seg["indicators"] = cur_inds[:MAX_INDICATORS_PER_SEG]

        new_checks = su.get("nextCheck")
        if isinstance(new_checks, list) and new_checks:
            valid_checks = [
                {"date": str(c.get("date") or "").strip()[:20], "what": str(c.get("what") or "").strip()[:200]}
                for c in new_checks
                if isinstance(c, dict) and str(c.get("date") or "").strip() and str(c.get("what") or "").strip()
            ]
            if valid_checks:
                seg["nextCheck"] = valid_checks[:3]
                seg_changed = True

        if seg_changed:
            changed = True

    # 3. 核心结论可选刷新
    sum_updates = patch.get("summary_updates")
    if isinstance(sum_updates, list) and sum_updates:
        cleaned = [{"text": str(x).strip()[:280]} for x in sum_updates if isinstance(x, str) and len(x.strip()) >= 12]
        if len(cleaned) >= 3:
            updated["summary"] = cleaned[:6]
            changed = True

    if changed:
        updated["asOf"] = today_iso
        log_text = str(patch.get("changelog_entry") or "").strip()
        if not log_text:
            log_text = f"例行增量巡检：新增事件 {len(added_events)} 条，同步更新相关环节指标与待验节点。"
        cl = [x for x in (updated.get("changelog") or []) if isinstance(x, dict)]
        cl.insert(0, {"date": today_iso, "text": log_text[:500]})
        updated["changelog"] = cl[:MAX_CHANGELOG]

    return updated, changed


def update_domestic(day_str: str | None = None, *, dry_run: bool = False) -> bool:
    """每周增量巡检并更新 data/sitedata/domestic.json。"""
    d = parse_day(day_str)
    today_iso = d.isoformat()
    path = DATA_DIR / "sitedata" / "domestic.json"
    if not path.exists():
        print(f"[domestic] 未找到 {path}，跳过")
        return False

    doc = json.loads(path.read_text("utf-8"))
    summary_text = load_domestic_summary(DATA_DIR, max_events=10)
    recent_briefs = load_recent_docs("briefs", 7)
    brief_hints = "\n".join(
        f"[{b.get('day', '')}] " + "；".join(str(it.get("title") or "") for it in (b.get("items") or []))
        for b in recent_briefs
    )

    inference_checks = "核查推理经济性时，分开找 DeepSeek 预填充和解码机型、同负载整机电量、合格输出及可比购租合同。重点查 DeepInfer 原始发布及厂商技术资料。SM100 不能单独确认具体机型，设备功率预算不能替代电表。保留观测时间和测试条件，未披露时不推断已确认。"
    research_prompt = f"""当前日期为 {fmt_date_cn(d)}（{today_iso}）。请联网检索自 {doc.get('asOf', '')} 至 {today_iso} 期间，中国 AI 产业链「国产替代进度」的**确凿新进展**（涵盖 AI 计算芯片、DRAM/HBM、NAND/SSD、晶圆代工先进制程、半导体设备、EDA/IP、材料、先进封装、光模块光芯片、服务器整机、软件栈生态、大模型、智算中心与算力服务）。

{inference_checks}

【现有看板基线】
{summary_text}

【近 7 日每日简报线索】
{brief_hints}

要求：
1. 仅报告真实发生且有权威来源 https 链接的新进展（财报/业绩预告、量产/交付公告、权威基准评测、出口管制/立法动作）；严禁把传闻、规划或未验证宣传写成既成事实。
2. 若这段时间确无实质新变化，请明确说明「无实质新进展」。"""

    print(f"[domestic] 正在巡检中国 AI 国产替代 13 个环节（基线 asOf={doc.get('asOf')}）...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT)

    valid_ids = [s["id"] for s in doc.get("segments") or [] if isinstance(s, dict) and s.get("id")]
    synth_prompt = f"""请根据下方检索结果，输出对《AI商业周刊》「国产替代进度」看板的保守增量更新 JSON。

【输出 JSON 结构】
{{
  "has_updates": true/false,
  "changelog_entry": "简述本轮新增事件与更新环节（无更新则为空字符串）",
  "summary_updates": [],
  "new_events": [
    {{
      "date": "YYYY-MM-DD",
      "segment": "必须精确属于 {json.dumps(valid_ids, ensure_ascii=False)}",
      "text": "克制客观的事实摘要（40–220 字，标明口径与限制）",
      "src": {{"label": "机构：标题（YYYY-MM-DD）", "url": "https://...", "level": "企业披露|第三方可核实|第三方估算|本刊推算|媒体转述"}}
    }}
  ],
  "segment_updates": [
    {{
      "id": "必须精确属于上述 13 个 id",
      "stage": "可选，受制|起步|替代中|基本自主|全球领先（无充分证据勿改）",
      "trend": "可选，up|flat|down",
      "scores": {{"share": 0, "gap": 0, "scale": 0, "eco": 0}},
      "verdict": "可选，<=600 字，仅在有实质变化时填写",
      "bottleneck": "可选，<=600 字",
      "new_indicators": [
        {{"name": "指标名", "value": "读数与口径", "date": "YYYY-MM", "src": {{"label": "...", "url": "https://...", "level": "..."}}}}
      ],
      "nextCheck": [{{"date": "YYYY-MM", "what": "待验证节点"}}]
    }}
  ]
}}

【硬性要求】
1. 没有确凿新进展时务必返回 `"has_updates": false, "new_events": [], "segment_updates": []`，不要凑数。
2. 所有 `url` 必须以 `https://` 开头且严格来自下方检索来源清单，禁止使用官网裸首页或跳转链接。
3. 评分 `scores` 与 `stage` 默认保守维持不变（不需修改时不要输出 `scores` 字段）。
4. 区分出货颗数/收入/算力、推理/训练、规划/量产，不夸大、不使用禁用营销词。

{inference_checks}

【现有看板基线】
{summary_text[:3500]}

【检索结果】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources)}"""

    patch = generate_json(synth_prompt, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.15)
    if not isinstance(patch, dict) or not patch.get("has_updates"):
        print("[domestic] 无实质新进展，保持现状")
        return False

    updated, changed = _apply_patch(doc, patch, today_iso)
    if not changed:
        print("[domestic] 补丁经校验后无有效变更，保持现状")
        return False

    errs = validate_against_schema("sitedata", updated)
    if errs:
        raise RuntimeError(f"domestic.json 校验失败: {errs[:5]}")

    if dry_run:
        print(f"[domestic] dry-run 完成：asOf={updated['asOf']}, events={len(updated['events'])}")
    else:
        save_json(path, updated)
        print(f"[domestic] 已更新 {path.name}（asOf={updated['asOf']}，events={len(updated['events'])}）")
    return True


def main() -> None:
    ap = argparse.ArgumentParser(description="增量巡检并更新 data/sitedata/domestic.json")
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--dry-run", action="store_true", help="试运行，不写盘")
    args = ap.parse_args()
    update_domestic(args.day, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
