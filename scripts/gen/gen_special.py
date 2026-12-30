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
    load_editorial_plan,
    load_recent_docs,
    load_spec,
    normalize_url_https,
    now_bj,
    next_issue_no,
    issue_saturday,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search
from .meeting_materials import load_materials
from . import special_evidence


def _safe_slug(slug: str) -> str:
    s = re.sub(r"[^a-z0-9-]+", "-", slug.lower()).strip("-")
    return s[:40].rstrip("-") or f"special-{now_bj().strftime('%Y%m%d')}"


def _select_planned_special(plan: dict[str, Any] | None) -> tuple[str, dict[str, Any] | None]:
    """从周一选题会计划中解析特别报道选择，返回 (selected_key, candidate_or_none)。"""
    if not isinstance(plan, dict):
        return "", None
    sp = plan.get("special")
    if not isinstance(sp, dict):
        return "", None
    selected = str(sp.get("selected") or "primary")
    if selected == "skip":
        return "skip", None
    if selected == "primary":
        cand = sp.get("primary")
        return ("primary", cand) if isinstance(cand, dict) else ("", None)
    if selected.startswith("backup_"):
        backups = sp.get("backups")
        if isinstance(backups, list):
            try:
                idx = int(selected.split("_", 1)[1]) - 1
                if 0 <= idx < len(backups) and isinstance(backups[idx], dict):
                    return selected, backups[idx]
            except ValueError:
                pass
    return "", None


def generate_special(
    topic: str | None = None,
    *,
    slug: str | None = None,
    day_str: str | None = None,
    force: bool = False,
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

    plan = load_editorial_plan(d)
    plan_selected_key, planned_cand = _select_planned_special(plan)
    plan_notes = (plan.get("editorialNotes") or "").strip() if isinstance(plan, dict) else ""
    issue11 = isinstance(plan, dict) and plan.get("issueDay") == "2027-01-02"
    if issue11:
        from .issue11_review import check_copy, guidance
        plan_notes += "\n" + guidance()
    plan_status = str(plan.get("status") or "draft") if isinstance(plan, dict) else ""
    plan_theme = (plan.get("theme") or "").strip() if isinstance(plan, dict) else ""

    # 优先级：CLI --topic > 选题会计划 special[selected]（若 skip 则跳过）> 自动选题
    active_planned: dict[str, Any] | None = None
    if not topic and plan is not None:
        if plan_selected_key == "skip":
            print(f"[special] 本周选题会计划 special.selected=skip（status={plan_status}），跳过特别报道生成")
            return "", {}
        if planned_cand is not None:
            cand_slug = _safe_slug(str(planned_cand.get("suggestedSlug") or ""))
            if cand_slug in existing_slugs and not force and not dry_run:
                existing_path = DATA_DIR / "specials" / f"{cand_slug}.json"
                print(f"[special] 选题会计划的特别报道 {cand_slug} 已存在，跳过（传 --force 覆盖）")
                return cand_slug, json.loads(existing_path.read_text("utf-8"))
            active_planned = planned_cand

    plan_context_lines: list[str] = []
    if plan_theme:
        plan_context_lines.append(f"- 本期周刊总主题（status={plan_status}）：{plan_theme}")
    if plan_notes:
        plan_context_lines.append(f"- 主编备注（高优先级）：{plan_notes}")
    plan_context_block = ("\n\n【本周选题会参考】\n" + "\n".join(plan_context_lines)) if plan_context_lines else ""
    from .research_support import desk_support
    plan_context_block += desk_support("special", topic or active_planned or plan_theme)

    materials = None
    if not topic:
        materials = load_materials(next_issue_no(issue_saturday(d)), load_spec("course_outline"))
        plan_context_block += materials.restriction
        if materials.errors({"columns": [active_planned]}):
            raise ValueError("已选特别报道现处于储备状态，请先修订选题会计划")

    if topic:
        research_prompt = f"""当前日期 {date_cn}（{day_iso}）。请围绕专题《{topic}》做一次深度产业与财经调研，供《AI商业周刊》撰写「特别报道 · 网站先发」长文（约 3000–5000 字）。

请检索并整理：
1. 事件脉络与最新进展（精确到日期与当事方）。
2. 核心财务/产能/市场/政策数字（至少 6–10 组可核实指标，标注统计口径）。
3. 产业链上下游影响、多空分歧与关键验证节点。
4. 至少 8–15 条权威一手或主流财经媒体来源链接。{plan_context_block}"""
    elif active_planned is not None:
        p_title = str(active_planned.get("workingTitle") or "").strip()
        p_angle = str(active_planned.get("angle") or "").strip()
        p_module = str(active_planned.get("module") or "").strip()
        p_tracker = str(active_planned.get("tracker") or "").strip()
        p_kqs = [str(x).strip() for x in (active_planned.get("keyQuestions") or []) if str(x).strip()]
        p_mcd = [str(x).strip() for x in (active_planned.get("mustCheckData") or []) if str(x).strip()]
        research_prompt = f"""当前日期 {date_cn}（{day_iso}）。请按本周一选题会确定的特别报道方案（采纳项：`{plan_selected_key}`，计划状态：`{plan_status}`）做一次深度产业与财经调研，供《AI商业周刊》撰写「特别报道 · 网站先发」长文（约 3000–5000 字）。

【选题会指定方案】
- 暂定标题：{p_title}
- 切入角度：{p_angle}
- 课程模块锚点：{p_module}
- 关联监测面板：{p_tracker or '（无）'}
- 核心待回答问题：{'；'.join(p_kqs)}
- 必查核心数据：{'；'.join(p_mcd)}{plan_context_block}

请检索并整理：
1. 事件脉络与最新进展（精确到日期与当事方）。
2. 逐项核实上方「必查核心数据」与至少 6–10 组可核实指标（标注统计口径）。
3. 产业链上下游影响、多空分歧与关键验证节点。
4. 至少 8–15 条权威一手或主流财经媒体来源链接。"""
    else:
        research_prompt = f"""当前日期 {date_cn}（{day_iso}）。请从近 5 天 AI 商业与产业界最重大、最具结构性影响的事件中，选定 1 个最值得写成深度「特别报道」的选题（不要与已有专题重复：{', '.join(existing_slugs[-15:])}）。

近期每日简报线索：
{brief_hint}

请完成深度调研，列出事件脉络、6–10 组核心可核实数据、产业链影响、多空分歧与 8–15 条权威来源链接。{plan_context_block}"""

    effective_topic_label = topic or (active_planned.get("workingTitle") if active_planned else None) or "自动选题"
    print(f"[special] 正在深度调研特别报道（topic={effective_topic_label}）...")
    research, evidence = special_evidence.retrieve(
        research_with_search, research_prompt, EDITORIAL_SYSTEM_PROMPT, (active_planned or {}).get("sources") or [])

    print(f"[special] 调研完成：获取 {len(research.sources)} 条来源链接")

    spec_text = load_spec("specials")
    course_outline = load_spec("course_outline")
    sample_special = load_recent_docs("specials", 1)
    sample_str = json.dumps(sample_special[0], ensure_ascii=False, indent=2)[:3500] if sample_special else ""

    planned_synth_block = ""
    if active_planned is not None:
        p_lines = [
            f"- 选题会暂定标题：{active_planned.get('workingTitle', '')}",
            f"- 切入角度：{active_planned.get('angle', '')}",
            f"- 建议课程模块：{active_planned.get('module', '')}",
        ]
        if active_planned.get("tracker"):
            p_lines.append(f"- 关联既有监测面板 tracker：`{active_planned['tracker']}`（请写入顶层 `tracker` 字段）")
        if active_planned.get("keyQuestions"):
            p_lines.append("- 核心必答问题：" + "；".join(str(x) for x in active_planned["keyQuestions"]))
        if active_planned.get("mustCheckData"):
            p_lines.append("- 必查数据：" + "；".join(str(x) for x in active_planned["mustCheckData"]))
        planned_sources = active_planned.get("sources") or []
        if isinstance(planned_sources, list) and planned_sources:
            p_lines.append("- 选题会线索（仅能引用下方可读清单中的最终网址）：")
            for src in planned_sources:
                if not isinstance(src, dict):
                    continue
                s_label = str(src.get("label") or "").strip()
                s_level = str(src.get("level") or "").strip()
                s_url = str(src.get("url") or "").strip()
                if s_url:
                    p_lines.append(f"  * {s_label}〔{s_level}〕| {s_url}")
        planned_synth_block = "\n\n【本周选题会特别报道要求】\n" + "\n".join(p_lines)
    if plan_context_block:
        planned_synth_block += plan_context_block

    issue11_redlines_block = ""
    if issue11:
        issue11_redlines_block = """

【第11期硬门禁措辞红线（违者将退回重写）】
- 严分 S. 6088 送签稿与现行 EAR §744.24：不得写“S. 6088/送签稿/新法规定/设定/明确 1,200 万汇总 TPP 门槛”；1,200 万汇总 TPP 门槛属现行 EAR §744.24，S. 6088 仅授权成法后 60 日内由商务部发布远程访问许可终规并另定汇总门槛。
- 法案处置未核：不得写 S. 6088 或该法案“已签署/已成法/已生效/正式生效/自动生效/无签字成法/被否决/遭口袋否决”；只可写“美国国会已于 12 月 21 日将 S. 6088 送交总统，截稿时未取得后续正式处置文件”。
- 平台交割未核：不得写 Character.AI 消费平台（2,470 万美元 / Smirks and Pangs）“已完成交割/已移交/已终止/自动终止”或“待签署书面令/销售令”；只可写“平台销售令已于 12 月 22 日签署（Disney 另案），截稿时尚未取得交割完成公告”。
- 其他禁写口径：不得写“七年期 HBM 照付不议长约/合同”；不得写“266.56 亿元为最终成交价/合同总价/签约金额”（须标为报价加权推算）。"""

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
- `sources` 放 6–20 条，必须逐字使用下方清单的最终网址，至少一手原件一条、本轮搜索一条，每条须能直接支持正文中的具体主张。{planned_synth_block}

【课程提纲参考】
{course_outline}

【规范摘录】
{spec_text[:2500]}

【风格样例】
{sample_str}{issue11_redlines_block}

【调研资料】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources, limit=len(research.sources))}
本次检索命中的最终链接（其余是重新取证的选题会线索）：{[u for u, r in evidence.items() if r["origin"] == "search"]}

请直接输出 JSON 对象。"""

    doc: dict[str, Any] = {}
    chosen_slug = slug or (str(active_planned.get("suggestedSlug") or "") if active_planned else "")
    last_errs: list[str] = []

    for attempt in range(4):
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
        doc["section"] = "特别报道 · 网站先发"
        if doc.get("column") not in ("特别报道", "科技前沿"):
            doc["column"] = "特别报道"
        doc.setdefault("issueLabel", "网站先发")
        if active_planned and active_planned.get("tracker") and not doc.get("tracker"):
            doc["tracker"] = str(active_planned["tracker"])
        elif not doc.get("tracker"):
            doc.pop("tracker", None)
        mins = doc.get("minutes")
        if isinstance(mins, bool):
            doc.pop("minutes", None)
        elif isinstance(mins, (int, float)):
            doc["minutes"] = max(1, min(119, int(round(mins))))
        elif isinstance(mins, str) and re.fullmatch(r"\s*\d+(?:\.\d+)?\s*", mins):
            doc["minutes"] = max(1, min(119, int(round(float(mins.strip())))))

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

        last_errs = []
        if issue11:
            try:
                check_copy(doc)
            except ValueError as exc:
                last_errs.append(str(exc))
        last_errs.extend(validate_against_schema("specials", doc))
        last_errs.extend(check_sources(doc.get("sources") or []))
        if materials:
            last_errs.extend(materials.errors({"articles": [dict(doc, slug=chosen_slug)]}))
        if not last_errs:
            last_errs.extend(special_evidence.verify(doc, evidence))
        if not last_errs:
            break
        print(f"[special] 第 {attempt + 1} 次校验失败：{last_errs[:4]}", file=sys.stderr)

    if last_errs:
        raise RuntimeError("特别报道校验失败: " + "; ".join(last_errs[:5]))
    if issue11:
        check_copy(doc)

    out_path = DATA_DIR / "specials" / f"{chosen_slug}.json"
    if dry_run:
        print(f"[special] dry-run slug={chosen_slug}, title={doc.get('title')}, blocks={len(doc.get('body', []))}")
    else:
        save_json(out_path, doc)
        print(f"[special] 已写入 {out_path}（{doc.get('title')}，{len(doc.get('body', []))} 个正文块）")
    return chosen_slug, doc


def main() -> None:
    ap = argparse.ArgumentParser(description="生成 AI商业周刊 特别报道")
    ap.add_argument("--topic", help="指定专题题目或方向（不传则结合本周选题会或热点自动选题）")
    ap.add_argument("--slug", help="指定文件名 slug（英文小写+连字符）")
    ap.add_argument("--day", help="发布日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="若计划 slug 已存在则覆盖重新生成")
    ap.add_argument("--dry-run", action="store_true", help="仅测试不落盘")
    args = ap.parse_args()
    generate_special(args.topic, slug=args.slug, day_str=args.day, force=args.force, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
