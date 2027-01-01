#!/usr/bin/env python3
"""每周五提前绘制并校验周六正刊所需的全套 SVG 数据可视化图表包。

输出：
- assets/blob/<md5>.svg（全部经高度与图元几何校验，零空图）
- data/plans/<周六日期>.charts.json（供周六 gen_issue.py 自动加载复用）
- data/plans/<周六日期>.charts.md（供周五晚人工预览核对）

用法：
  python3 -m scripts.gen.gen_precharts [--day YYYY-MM-DD] [--force] [--dry-run]
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import io
import json
import re
import sys
from pathlib import Path
from typing import Any

from . import reading_class
from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    fmt_date_cn,
    format_plan_summary,
    iso_bj,
    load_editorial_plan,
    parse_day,
    save_json,
    store_blob,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search
from .gen_issue import CHART_SPEC_GUIDE, _collect_week_context
from .render.precharts_gallery import render_precharts_gallery
from .render.svgchart import render as render_svg_chart


PLANS_DIR = DATA_DIR / "plans"
REPO_SLUG = "Hrvergilyogurt/ai-weekly-app"
GALLERY_URL = "https://hrvergilyogurt.github.io/ai-weekly-app/precharts/"
PAGES_BLOB_BASE = "https://hrvergilyogurt.github.io/ai-weekly-app/_blob"

PRECHART_SLOTS: list[tuple[str, int, str]] = [
    ("封面故事", 4, "封面主题核心价量、产能/财务或产业链卡点接力（建议混用 relay / funnel_split / column / line）"),
    ("深度", 4, "两篇深度各配 2 张（推荐混用 split_mirror / prop_blocks / waterfall / dumbbell 拆解量价与三桶钱）"),
    ("热点话题", 2, "两篇热点话题各配 1 张关键事件量化或机制图（推荐 infographic / hbar）"),
    ("辩论", 2, "正反双方核心财务或宏观指标对照（建议 dumbbell + hbar）"),
    ("行业分析", 2, "全链体检结构图或容量转化漏斗（建议 funnel_split / relay / stacked_hbar）"),
    ("资本市场", 2, "二级市场估值、信用利差或发债压力测试图（建议 prop_blocks / column / dumbbell）"),
    ("AI算力产业链投资观察", 2, "Capex 执行与光互连证据阶梯图 + 业绩定价对照图（建议 infographic / dumbbell）"),
    ("国产替代观察", 2, "13 环节国产替代进度/瓶颈对照图 + 关键产能/份额/财务验证图（建议 hbar / dumbbell / funnel_split）"),
    ("公司观察", 3, "3 家重点公司各配 1 张核心财务/业务对比图"),
    ("本周独角兽", 1, "独角兽估值/收入或赛道对比图"),
    ("人物", 2, "人物关键指标大数字卡（bignum）+ 关键财务/订单对照（hbar）"),
    ("企业案例", 2, "海外与中国企业落地 ROI 账本对比图"),
    ("AI 进程", 1, "五环读数综合指标卡或趋势图"),
    ("用 AI 的人", 1, "效率与工作流变动对比图"),
    ("AI 实操", 2, "成本桥瀑布图（waterfall）+ 规模盈亏平衡对比图（column）"),
    ("文艺与传媒", 2, "内容制作成本对比与机构调研分布图"),
]


def is_valid_chart_svg(svg_text: str) -> tuple[bool, str]:
    """严格几何非空校验：杜绝仅含页脚/图例的空框图。"""
    if not svg_text or "<svg" not in svg_text:
        return False, "not_svg"
    m = re.search(r'viewBox="0 0 (\d+(?:\.\d+)?) (\d+(?:\.\d+)?)"', svg_text)
    h = float(m.group(2)) if m else 0.0
    if h < 200:
        return False, f"height_too_small({h})"
    has_paths_or_circles = bool(re.search(r"<(?:path|polyline|polygon|circle)\b", svg_text))
    has_bignum = 'font-size="54"' in svg_text
    data_rects = [
        r
        for r in re.findall(r"<rect\b[^>]*>", svg_text)
        if 'width="1200"' not in r
        and 'height="8.0"' not in r
        and 'height="16.0"' not in r
        and 'height="16"' not in r
    ]
    if not (has_paths_or_circles or has_bignum or len(data_rects) >= 1):
        return False, f"no_data_primitives(h={h})"
    return True, f"ok(h={int(h)},rects={len(data_rects)})"


def _resolve_target_saturday(day_str: str | None) -> dt.date:
    d = parse_day(day_str)
    # 周五运行则指向次日周六；周六运行则指向当日；其他工作日指向本周六
    days_until_sat = (5 - d.weekday()) % 7
    return d + dt.timedelta(days=days_until_sat)


def _blob_id(url: str) -> str:
    s = str(url or "").strip()
    if "/_blob/" in s:
        return s.split("/_blob/", 1)[1].split("?", 1)[0].split("#", 1)[0].removesuffix(".svg")
    return ""


def render_precharts_markdown(pack: dict[str, Any]) -> str:
    """将预制图包确定性渲染为含一页画廊链接、可点击直链与折叠 SVG 预览的 Markdown 清单。"""
    if pack.get("mappingVersion") == 1 and pack.get("issueDay") == "2027-01-02":
        from .issue11_charts import render_reviewed_markdown
        return render_reviewed_markdown(pack)
    sat_iso = str(pack.get("issueDay") or "")
    charts = list(pack.get("charts") or [])
    week_dc_count = int(pack.get("weekDchartsCount") or 0)
    md_lines = [
        f"# 《AI商业周刊》{sat_iso} 周五提前制图验收清单",
        "",
        f"- **生成时间**：{pack.get('generatedAt', '')}",
        f"- **一页可视化画廊（GitHub Pages）**：{GALLERY_URL}",
        f"- **通过几何非空校验的图表**：**{len(charts)} 张**（另有本周每日图表 {week_dc_count} 张将在「图表精选」自动挂载）",
        "",
        "| # | 栏目 | 类型 | 标题 | 预览与校验 |",
        "|---:|---|---|---|---|",
    ]
    for i, c in enumerate(charts, 1):
        bid = _blob_id(str(c.get("url") or ""))
        if bid:
            gh_link = f"https://github.com/{REPO_SLUG}/blob/main/assets/blob/{bid}.svg"
            pages_link = f"{PAGES_BLOB_BASE}/{bid}.svg"
            links = f"[GitHub SVG]({gh_link}) · [Pages 直链]({pages_link}) (`{c.get('verify', '')}`)"
        else:
            links = f"`{c.get('url', '')}` (`{c.get('verify', '')}`)"
        title_cell = str(c.get("title") or "").replace("|", "\\|")
        md_lines.append(f"| {i} | {c.get('section', '')} | `{c.get('type', '')}` | {title_cell} | {links} |")

    if charts:
        md_lines.extend([
            "",
            f"<details><summary>展开全部 {len(charts)} 张图表可视化预览（GitHub 原生渲染）</summary>",
            "",
        ])
        for i, c in enumerate(charts, 1):
            bid = _blob_id(str(c.get("url") or ""))
            if not bid:
                continue
            raw_url = f"https://raw.githubusercontent.com/{REPO_SLUG}/main/assets/blob/{bid}.svg"
            title = str(c.get("title") or f"图 {i}")
            md_lines.append(f"#### #{i}｜{c.get('section', '')} · {title}")
            if c.get("caption"):
                md_lines.append(f"> {c['caption']}")
            md_lines.append("")
            md_lines.append(f"![{title}]({raw_url})")
            md_lines.append("")
        md_lines.append("</details>")

    md_lines[2:2] = reading_class.checklist(pack)
    return "\n".join(md_lines) + "\n"


def generate_precharts(
    day_str: str | None = None,
    *,
    force: bool = False,
    dry_run: bool = False,
    render_only: bool = False,
) -> dict[str, Any]:
    sat = _resolve_target_saturday(day_str)
    sat_iso = sat.isoformat()
    out_json = PLANS_DIR / f"{sat_iso}.charts.json"
    out_md = PLANS_DIR / f"{sat_iso}.charts.md"

    if render_only:
        if not out_json.exists():
            raise FileNotFoundError(f"render_only 模式下未找到 {out_json}")
        pack = json.loads(out_json.read_text("utf-8"))
        if dry_run:
            print(f"[precharts] dry-run render_only：{out_json.name}（{len(pack.get('charts') or [])} 张）")
            return pack
        out_md.write_text(render_precharts_markdown(pack), encoding="utf-8")
        gallery_path = render_precharts_gallery(sat_iso)
        print(f"[precharts] 已重绘 {out_md} 与 {gallery_path}（共 {len(pack.get('charts') or [])} 张）")
        return pack

    if sat_iso == "2027-01-02" and out_json.exists():
        reviewed = json.loads(out_json.read_text("utf-8"))
        if reviewed.get("mappingVersion") == 1:
            print("[precharts] 第11期编辑复核图包已存在；拒绝自动覆盖，修改需走编辑复核")
            return reviewed

    if out_json.exists() and not force and not dry_run:
        print(f"[precharts] {out_json.name} 已存在，跳过（传 --force 覆盖或 --render-only 重绘预览）")
        return json.loads(out_json.read_text("utf-8"))

    week_ctx, week_dcharts = _collect_week_context(sat)
    editorial_plan = load_editorial_plan(sat)
    plan_block = format_plan_summary(editorial_plan) if editorial_plan else ""

    print(f"[precharts] 正在为周六正刊（{sat_iso}）提前检索并策划全刊数据可视化图表包...")
    research = research_with_search(
        f"""今天是周六正刊（{fmt_date_cn(sat)}）发刊前夕的「周五提前制图日」。请结合本周已收集线索与周一选题框架，检索并核实本周 AI 商业与产业链最适合可视化呈现的 20–30 组核心量化数据（财报营收、资本开支、芯片/存储/电力报价、估值/CDS/债券利差、企业落地 ROI、Token 价格、就业与行业调研占比等）。

【本周已收集线索】
{week_ctx[:10000]}
{plan_block[:4000]}

请逐组列出：适用栏目、确切数字序列、单位、时间口径与权威来源。""",
        system=EDITORIAL_SYSTEM_PROMPT,
        pro=True,
    )
    sources_text = format_sources_for_prompt(research.sources, limit=50)

    # 分 2 批生成全刊图表 spec，确保数量充足且字段精确
    omit_domestic = (
        sat_iso == "2027-01-02"
        and isinstance(editorial_plan, dict)
        and not any(
            isinstance(c, dict) and c.get("section") == "国产替代观察"
            for c in (editorial_plan.get("columns") or [])
        )
    )
    active_slots = [slot for slot in PRECHART_SLOTS if not (omit_domestic and slot[0] == "国产替代观察")]
    half = len(active_slots) // 2
    slot_groups = [active_slots[:half], active_slots[half:]]
    verified_charts: list[dict[str, Any]] = []
    chart_seq = 1

    issue11_guard = ""
    issue11_check_fn = None
    issue11_checks = None
    if sat_iso == "2027-01-02":
        from .issue11_review import check_copy as _i11_check_copy, read_checks as _i11_read_checks, review as _i11_review
        issue11_checks = _i11_read_checks()
        with contextlib.redirect_stdout(io.StringIO()):
            guard_text = _i11_review(issue11_checks)
        issue11_check_fn = _i11_check_copy
        issue11_guard = (
            "\n【第11期核查红线（严禁触碰，适用于图题、图注、alt 与图表内文字）】\n"
            + guard_text
            + "\n- 严禁在图题/图注/alt/标签中写「S. 6088 已签署/已生效/自动生效/成法/被否决」，只能写「已于12月21日送交总统」或「10日宪政审查窗口/处置待核」。"
            + "\n- 严禁写「S. 6088 规定 1,200 万 TPP」（须明确归属现行 EAR 规则）。"
            + "\n- 严禁写「Character.AI 消费平台已完成交割/自动终止/待签书面销售令」，只能写「法院已批准出售，尚未取得交割完成公告」。"
            + "\n- 严禁写「七年 HBM 照付不议长约」或「266.56 亿元为最终成交/合同总价」。\n"
        )

    for gidx, group in enumerate(slot_groups, 1):
        slot_desc = json.dumps(
            [{"section": s, "count": cnt, "hint": hint} for s, cnt, hint in group],
            ensure_ascii=False,
            indent=2,
        )
        prompt = f"""请为《AI商业周刊》{fmt_date_cn(sat)} 正刊提前设计以下栏目的数据可视化图表 JSON，返回 `{{"charts": [...]}}`。

【本批制图清单】
{slot_desc}

每项必须包含：`section`（精确匹配上表）、`title`（10–30字）、`caption`（25–120字，含口径与来源）、`kind`（`"chart"`）、`span`（`"wide"`）、`spec`（严格遵循下方 7 种规范）。
{issue11_guard}
{CHART_SPEC_GUIDE}

【本周线索与检索资料】
{week_ctx[:8000]}
{research.text[:5000]}

【检索来源清单】
{sources_text}

请直接输出 `{{"charts": [...]}}` JSON。"""

        res = generate_json(prompt, system=EDITORIAL_SYSTEM_PROMPT, pro=True, temperature=0.25, max_output_tokens=32768)
        for item in res.get("charts") or []:
            if not isinstance(item, dict) or not isinstance(item.get("spec"), dict):
                continue
            sec = str(item.get("section") or "").strip()
            if sec == "读图课":
                continue  # Reserved for the independently verified lesson only.
            spec = item["spec"]
            spec.setdefault("width", "wide")
            fname = f"pre-{sat_iso.replace('-', '')}-{chart_seq:02d}.svg"
            spec["file"] = fname
            spec.setdefault("alt", str(item.get("caption") or item.get("title") or fname))
            try:
                svg_text = render_svg_chart(spec)
                ok, reason = is_valid_chart_svg(svg_text)
                if not ok:
                    print(f"[precharts] 丢弃空图/残缺图（{sec} - {item.get('title')}）：{reason}", file=sys.stderr)
                    continue
                cand_title = str(item.get("title") or f"图 {chart_seq}").strip()[:120]
                cand_alt = str(spec.get("alt") or item.get("caption") or "")[:600]
                cand_caption = str(item.get("caption") or spec.get("note") or "")[:600]
                if issue11_check_fn is not None:
                    with contextlib.redirect_stdout(io.StringIO()):
                        issue11_check_fn({"title": cand_title, "alt": cand_alt, "caption": cand_caption, "spec": spec})
                if dry_run:
                    blob_url = f"/_blob/prechart{chart_seq:02d}00000000000000000000"
                else:
                    _, blob_url = store_blob(svg_text.encode("utf-8"), "svg")
                verified_charts.append(
                    {
                        "section": sec,
                        "file": fname,
                        "url": blob_url,
                        "type": spec.get("type"),
                        "title": cand_title,
                        "alt": cand_alt,
                        "caption": cand_caption,
                        "kind": "chart",
                        "span": "wide",
                        "verify": reason,
                    }
                )
                chart_seq += 1
            except Exception as e:
                print(f"[precharts] 图表渲染失败跳过（{sec} - {item.get('title')}）：{e}", file=sys.stderr)

    pack = {
        "issueDay": sat_iso,
        "generatedAt": iso_bj(),
        "total": len(verified_charts),
        "charts": verified_charts,
        "weekDchartsCount": len(week_dcharts),
    }

    reading_class.friday(editorial_plan, sat_iso, pack, dry_run)
    md_text = render_precharts_markdown(pack)

    if dry_run:
        print(f"[precharts] dry-run 生成 {len(verified_charts)} 张通过校验的图表")
        return pack

    PLANS_DIR.mkdir(parents=True, exist_ok=True)
    save_json(out_json, pack)
    out_md.write_text(md_text, encoding="utf-8")
    gallery_path = render_precharts_gallery(sat_iso)
    print(f"[precharts] 已写入 {out_json}、{out_md} 与 {gallery_path}（共 {len(verified_charts)} 张 100% 校验非空图表）")
    return pack


def main() -> None:
    ap = argparse.ArgumentParser(description="周五提前绘制并校验周六正刊全套 SVG 图表包")
    ap.add_argument("--day", help="基准日期或目标周六 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--force", action="store_true", help="若当期图表包已存在则覆盖")
    ap.add_argument("--dry-run", action="store_true", help="仅测试不落盘")
    args = ap.parse_args()
    generate_precharts(args.day, force=args.force, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
