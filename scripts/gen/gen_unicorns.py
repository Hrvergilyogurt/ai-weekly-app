#!/usr/bin/env python3
"""每周同步更新 AI 独角兽名录（JSON 资产 + 6 表 Excel + sitedata + charts）并联动更新课件提纲。

用法：
  python3 -m scripts.gen.gen_unicorns [--day YYYY-MM-DD] [--dry-run]
  python3 -m scripts.gen.gen_unicorns --apply-patch path/to/patch.json [--day YYYY-MM-DD]
  python3 -m scripts.gen.gen_unicorns --sync-course-only [--day YYYY-MM-DD]

设计原则：
  1. 以 `data/sitedata/unicorns.json` 指向的 `assets/blob/<rosterAsset>.json`（若缺失则回退解析最新 `.xlsx`）为单一事实源。
  2. 每次更新自动重排估值（按 `valUsd` 降序；未披露估值的收录条目不排序、排名记 `—`），并将进入名录满 14 天的 `新晋` 自动转为 `在册`。
  3. 自动生成并更新：
     - `assets/blob/<md5>.json`（站点「本周独角兽」页全量数据）
     - `assets/blob/<md5>.xlsx`（`AI独角兽名录-YYYYMMDD.xlsx`，含 6 张工作表、动态统计公式与超链接）
     - `data/sitedata/unicorns.json`（含 `asOf`、`count`、`week`、`graduated`、`changelog`、`download`、`rosterAsset`）
     - `data/charts/unicorns.json`（追加本次新增/估值跃升/毕业重点事件）
     - `scripts/gen/specs/course_outline.md`（同步 4.12 节与附录六在册家数、快照日与已毕业家数）
     - `data/sitedata/unicorns_course_sync.md`（每周随刊同步至 Word 版课件提纲 4.12 & 附录六的完整统计表与前 20 名快照）
  4. 自动清理被替换的旧版独角兽 JSON / Excel 孤儿 blob 文件。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill

from .common import (
    DATA_DIR,
    EDITORIAL_SYSTEM_PROMPT,
    ROOT,
    fmt_date_cn,
    iso_utc,
    parse_day,
    save_json,
    validate_against_schema,
)
from .gemini import format_sources_for_prompt, generate_json, research_with_search

ASSETS_BLOB_DIR = ROOT / "assets" / "blob"
SITEDATA_PATH = DATA_DIR / "sitedata" / "unicorns.json"
CHARTS_PATH = DATA_DIR / "charts" / "unicorns.json"
COURSE_SPEC_PATH = ROOT / "scripts" / "gen" / "specs" / "course_outline.md"
COURSE_SYNC_MD_PATH = DATA_DIR / "sitedata" / "unicorns_course_sync.md"

VALID_LAYERS = ("模型", "基础设施", "应用", "具身智能", "芯片")
VALID_LEVELS = ("企业披露", "第三方可核实", "第三方估算", "本刊推算", "媒体转述")
VALID_STATUSES = ("在册", "新晋", "即将毕业")

TOP12_COUNTRIES = [
    "美国", "中国", "英国", "德国", "法国", "以色列",
    "加拿大", "印度", "韩国", "新加坡", "日本", "澳大利亚",
]

FX_META = {
    "CNY": ("人民币", "per_usd", "1 美元 = X 人民币"),
    "EUR": ("欧元", "usd_per", "1 欧元 = X 美元"),
    "GBP": ("英镑", "usd_per", "1 英镑 = X 美元"),
    "HKD": ("港元", "per_usd", "1 美元 = X 港元"),
    "JPY": ("日元", "per_usd", "1 美元 = X 日元"),
    "KRW": ("韩元", "per_usd", "1 美元 = X 韩元"),
    "CAD": ("加元", "usd_per", "1 加元 = X 美元"),
    "INR": ("印度卢比", "per_usd", "1 美元 = X 印度卢比"),
}


def _md5_bytes(data: bytes) -> str:
    return hashlib.md5(data).hexdigest()


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if s in ("", "—", "-", "N/A"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _norm_level(val: str) -> str:
    s = _clean_str(val)
    return s if s in VALID_LEVELS else "媒体转述"


def _norm_layer(val: str) -> str:
    s = _clean_str(val)
    return s if s in VALID_LAYERS else "应用"


def _norm_region(region: str, country: str) -> str:
    if _clean_str(region) == "中国" or _clean_str(country) == "中国":
        return "中国"
    return "海外"


def _cell_url(ws: Any, row: int, col: int) -> str:
    cell = ws.cell(row, col)
    if cell.hyperlink and cell.hyperlink.target:
        return str(cell.hyperlink.target).strip()
    v = _clean_str(cell.value)
    return v if v.startswith("http") else ""


def load_from_excel(xlsx_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """从现有 Excel 工作簿解析 (roster, excluded)。"""
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    roster: list[dict[str, Any]] = []
    ws1 = wb["名录（按估值）"]
    for r in range(5, ws1.max_row + 1):
        name = _clean_str(ws1.cell(r, 2).value)
        if not name:
            continue
        region = _norm_region(_clean_str(ws1.cell(r, 3).value), _clean_str(ws1.cell(r, 4).value))
        country = _clean_str(ws1.cell(r, 4).value) or ("中国" if region == "中国" else "美国")
        layer = _norm_layer(_clean_str(ws1.cell(r, 5).value))
        what = _clean_str(ws1.cell(r, 6).value)
        val_usd = _to_float(ws1.cell(r, 7).value)
        orig_amt = _to_float(ws1.cell(r, 8).value)
        orig_cur = _clean_str(ws1.cell(r, 9).value) or "USD"
        val_text = _clean_str(ws1.cell(r, 10).value) or "未披露"
        basis = _clean_str(ws1.cell(r, 11).value)
        val_date = _clean_str(ws1.cell(r, 12).value)
        rnd = _clean_str(ws1.cell(r, 13).value)
        higher = _clean_str(ws1.cell(r, 14).value)
        status = _clean_str(ws1.cell(r, 15).value)
        if status not in VALID_STATUSES:
            status = "在册"
        level = _norm_level(_clean_str(ws1.cell(r, 16).value))
        src_label = _clean_str(ws1.cell(r, 17).value) or name
        src_url = _cell_url(ws1, r, 18)
        added = _clean_str(ws1.cell(r, 19).value)
        note = _clean_str(ws1.cell(r, 20).value)

        item: dict[str, Any] = {
            "name": name,
            "region": region,
            "country": country,
            "layer": layer,
            "what": what,
            "orig": {"amount": orig_amt, "currency": orig_cur},
            "val": val_text,
            "valUsd": round(val_usd, 2) if val_usd is not None else None,
            "basis": basis,
            "date": val_date,
            "round": rnd,
            "higher": higher,
            "status": status,
            "note": note,
            "added": added,
            "src": {"label": src_label, "url": src_url, "level": level},
        }
        roster.append(item)

    excluded: list[dict[str, Any]] = []
    if "未列入" in wb.sheetnames:
        ws4 = wb["未列入"]
        for r in range(3, ws4.max_row + 1):
            nm = _clean_str(ws4.cell(r, 1).value)
            if not nm:
                continue
            excluded.append({
                "name": nm,
                "reason": _clean_str(ws4.cell(r, 2).value),
                "src_label": _clean_str(ws4.cell(r, 3).value),
                "src_url": _cell_url(ws4, r, 4),
            })
    return roster, excluded


def load_state() -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    """读取 sitedata/unicorns.json、roster 列表与 excluded 列表。"""
    doc = json.loads(SITEDATA_PATH.read_text("utf-8"))
    roster_id = doc.get("rosterAsset") or ""
    roster_json_path = ASSETS_BLOB_DIR / f"{roster_id}.json"
    dl = doc.get("download") or {}
    xlsx_id = dl.get("id") or ""
    xlsx_path = ASSETS_BLOB_DIR / f"{xlsx_id}.xlsx"

    roster: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    if roster_json_path.is_file():
        blob = json.loads(roster_json_path.read_text("utf-8"))
        roster = blob.get("roster") or []
        excluded = blob.get("excluded") or []
    if not roster and xlsx_path.is_file():
        roster, excluded = load_from_excel(xlsx_path)
    elif not excluded and xlsx_path.is_file():
        _, excluded = load_from_excel(xlsx_path)

    if not roster:
        raise RuntimeError("未能从 rosterAsset JSON 或 Excel 加载独角兽名录")
    return doc, roster, excluded


def _compute_val_usd(orig_amt: float | None, orig_cur: str, fx: dict[str, Any], explicit_usd: float | None = None) -> float | None:
    if explicit_usd is not None:
        return round(float(explicit_usd), 2)
    if orig_amt is None:
        return None
    cur = (orig_cur or "USD").upper()
    if cur == "USD":
        return round(float(orig_amt), 2)
    rate = _to_float(fx.get(cur))
    if not rate:
        return None
    mode = FX_META.get(cur, ("", "per_usd", ""))[1]
    val = orig_amt / rate if mode == "per_usd" else orig_amt * rate
    return round(val, 2)


def _sort_roster(roster: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def _key(item: dict[str, Any]) -> tuple[int, float, str]:
        vu = _to_float(item.get("valUsd"))
        if vu is not None and vu > 0:
            return (0, -vu, item.get("name", "").lower())
        return (1, 0.0, item.get("name", "").lower())
    return sorted(roster, key=_key)


def _age_out_new_status(roster: list[dict[str, Any]], as_of_day: date) -> list[str]:
    """进入名录满 14 天的 '新晋' 自动转为 '在册'，返回转换的公司名列表。"""
    cutoff = as_of_day - timedelta(days=14)
    aged: list[str] = []
    for item in roster:
        if item.get("status") != "新晋":
            continue
        added = _clean_str(item.get("added"))
        try:
            d_add = date.fromisoformat(added[:10])
        except ValueError:
            continue
        if d_add <= cutoff:
            item["status"] = "在册"
            aged.append(item["name"])
    return aged


def _parse_week_item_date(item: dict[str, Any], roster_by_name: dict[str, dict[str, Any]], as_of_day: date) -> date | None:
    """尽最大可能解析 week.items 条目的交易或入册日期，用于判断是否仍在最近 7 天窗口内。"""
    deal = _clean_str(item.get("deal"))
    # 1) 优先从 deal 文案中提取类似 (12/21)、12月21日、2026-12-21 的日期
    m_iso = re.search(r"(20\d{2})-(\d{1,2})-(\d{1,2})", deal)
    if m_iso:
        try:
            return date(int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3)))
        except ValueError:
            pass
    m_md = re.search(r"(?<!\d)(\d{1,2})[/月](\d{1,2})日?(?!\d)", deal)
    if m_md:
        mo, dy = int(m_md.group(1)), int(m_md.group(2))
        yr = as_of_day.year
        # 处理跨年（如 1 月初窗口包含 12 月下旬）
        if mo > as_of_day.month + 6:
            yr -= 1
        try:
            return date(yr, mo, dy)
        except ValueError:
            pass
    # 2) 回退到名录中的 added 日期
    r_item = roster_by_name.get(_clean_str(item.get("name")).lower())
    if r_item:
        added = _clean_str(r_item.get("added"))
        try:
            return date.fromisoformat(added[:10])
        except ValueError:
            pass
    return None


def _is_material_valuation_change(existing: dict[str, Any], new_val_usd: float | None, new_val_text: str) -> bool:
    """判断同名公司的新条目是否构成实质性估值变化（避免同轮次重复抓入被误计为估值更新）。"""
    old_vu = _to_float(existing.get("valUsd"))
    if new_val_usd is None:
        return False
    if old_vu is None:
        return True
    if abs(new_val_usd - old_vu) > 0.05:
        return True
    old_val = _clean_str(existing.get("val"))
    return bool(new_val_text and old_val and new_val_text != old_val and "超" not in old_val and "超" not in new_val_text)


def _format_changelog_entries(names: list[str], notes_by_name: dict[str, str]) -> str:
    if not names:
        return ""
    items = []
    for n in names:
        detail = _clean_str(notes_by_name.get(n.lower()))
        items.append(f"{n}：{detail}" if detail else n)
    return "（" + "；".join(items) + "）"


def apply_patch(
    doc: dict[str, Any],
    roster: list[dict[str, Any]],
    excluded: list[dict[str, Any]],
    patch: dict[str, Any],
    day: date,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """把结构化更新补丁（新增/估值更新/毕业/移出/未列入）应用到名录与元数据。"""
    fx = doc.get("fx") or {}
    day_iso = day.isoformat()
    date_cn = fmt_date_cn(day)
    by_name = {x["name"].strip().lower(): x for x in roster}

    added_names: list[str] = []
    updated_names: list[str] = []
    skipped_existing_names: list[str] = []
    graduated_names: list[str] = []
    removed_names: list[str] = []
    excluded_added_names: list[str] = []
    detail_notes: dict[str, str] = {}

    # 1) 新增（若已在册且估值无实质变化，跳过重复写入并保留原 added 日期）
    for entry in patch.get("add") or []:
        name = _clean_str(entry.get("name"))
        if not name:
            continue
        src = entry.get("src") or {}
        if not _clean_str(src.get("url")).startswith("https://"):
            continue
        orig = entry.get("orig") or {"amount": entry.get("valUsd"), "currency": "USD"}
        orig_amt = _to_float(orig.get("amount"))
        orig_cur = _clean_str(orig.get("currency")) or "USD"
        val_usd = _compute_val_usd(orig_amt, orig_cur, fx, _to_float(entry.get("valUsd")))
        val_text = _clean_str(entry.get("val")) or (f"{val_usd:g} 亿美元" if val_usd else "未披露")
        item = {
            "name": name,
            "region": _norm_region(_clean_str(entry.get("region")), _clean_str(entry.get("country"))),
            "country": _clean_str(entry.get("country")) or "美国",
            "layer": _norm_layer(_clean_str(entry.get("layer"))),
            "what": _clean_str(entry.get("what")),
            "orig": {"amount": orig_amt, "currency": orig_cur},
            "val": val_text,
            "valUsd": val_usd,
            "basis": _clean_str(entry.get("basis")) or "未说明",
            "date": _clean_str(entry.get("date")) or f"{day.year}.{day.month}",
            "round": _clean_str(entry.get("round")),
            "higher": _clean_str(entry.get("higher")),
            "status": entry.get("status") if entry.get("status") in VALID_STATUSES else "新晋",
            "note": _clean_str(entry.get("note")),
            "added": _clean_str(entry.get("added")) or day_iso,
            "src": {
                "label": _clean_str(src.get("label")) or name,
                "url": _clean_str(src.get("url")),
                "level": _norm_level(_clean_str(src.get("level"))),
            },
        }
        key = name.lower()
        if key in by_name:
            existing = by_name[key]
            old_val_usd = _to_float(existing.get("valUsd"))
            if _is_material_valuation_change(existing, val_usd, val_text):
                # 保留原有入册日期
                item["added"] = _clean_str(existing.get("added")) or item["added"]
                existing.update(item)
                updated_names.append(existing["name"])
                if old_val_usd is not None and val_usd is not None:
                    detail_notes[key] = f"{old_val_usd:g}→{val_usd:g} 亿美元"
                else:
                    detail_notes[key] = val_text
            else:
                skipped_existing_names.append(existing["name"])
        else:
            roster.append(item)
            by_name[key] = item
            added_names.append(name)
            detail_notes[key] = f"{item['round']}，估值 {val_text}" if item["round"] else f"估值 {val_text}"

    # 2) 估值/信息更新
    for upd in patch.get("update") or []:
        name = _clean_str(upd.get("name"))
        key = name.lower()
        if key not in by_name:
            continue
        target = by_name[key]
        old_vu = _to_float(target.get("valUsd"))
        new_vu = old_vu
        if upd.get("orig"):
            orig_amt = _to_float(upd["orig"].get("amount"))
            orig_cur = _clean_str(upd["orig"].get("currency")) or "USD"
            new_vu = _compute_val_usd(orig_amt, orig_cur, fx, _to_float(upd.get("valUsd")))
            target["orig"] = {"amount": orig_amt, "currency": orig_cur}
            target["valUsd"] = new_vu
        elif upd.get("valUsd") is not None:
            vu = _to_float(upd.get("valUsd"))
            new_vu = round(vu, 2) if vu is not None else old_vu
            target["valUsd"] = new_vu
            target["orig"] = {"amount": target["valUsd"], "currency": "USD"}
        for fld in ("val", "basis", "date", "round", "higher", "note", "what"):
            if upd.get(fld) is not None:
                target[fld] = _clean_str(upd[fld])
        if upd.get("status") in VALID_STATUSES:
            target["status"] = upd["status"]
        if upd.get("src") and _clean_str(upd["src"].get("url")).startswith("https://"):
            target["src"] = {
                "label": _clean_str(upd["src"].get("label")) or target["src"]["label"],
                "url": _clean_str(upd["src"].get("url")),
                "level": _norm_level(_clean_str(upd["src"].get("level"))),
            }
        if target["name"] not in updated_names:
            updated_names.append(target["name"])
        if old_vu is not None and new_vu is not None and abs(new_vu - old_vu) > 0.05:
            detail_notes[key] = f"{old_vu:g}→{new_vu:g} 亿美元"
        elif target.get("val"):
            detail_notes[key] = target["val"]

    # 3) 毕业（上市或被收购）
    grad_list: list[dict[str, Any]] = list(doc.get("graduated") or [])
    grad_existing = {g["name"].strip().lower() for g in grad_list}
    for g in patch.get("graduate") or []:
        name = _clean_str(g.get("name"))
        if not name:
            continue
        src = g.get("src") or {}
        if not _clean_str(src.get("url")).startswith("https://"):
            continue
        key = name.lower()
        if key in by_name:
            roster = [x for x in roster if x["name"].strip().lower() != key]
            by_name.pop(key, None)
        if key not in grad_existing:
            how = _clean_str(g.get("how"))
            grad_list.insert(0, {
                "name": name,
                "date": _clean_str(g.get("date")) or f"{day.year}.{day.month}.{day.day}",
                "how": how,
                "src": {
                    "label": _clean_str(src.get("label")) or name,
                    "url": _clean_str(src.get("url")),
                    "level": _norm_level(_clean_str(src.get("level"))),
                },
            })
            grad_existing.add(key)
            graduated_names.append(name)
            if how:
                detail_notes[key] = how

    # 4) 移出（破产/估值跌破门槛）
    excl_by_name = {e["name"].strip().lower(): e for e in excluded}
    for rem in patch.get("remove") or []:
        name = _clean_str(rem.get("name"))
        key = name.lower()
        reason = _clean_str(rem.get("reason")) or "移出名录"
        if key in by_name:
            roster = [x for x in roster if x["name"].strip().lower() != key]
            by_name.pop(key, None)
            removed_names.append(name)
            detail_notes[key] = reason
        if name and key not in excl_by_name:
            excluded.append({
                "name": name,
                "reason": reason,
                "src_label": _clean_str((rem.get("src") or {}).get("label")),
                "src_url": _clean_str((rem.get("src") or {}).get("url")),
            })
            excl_by_name[key] = excluded[-1]

    # 5) 未列入新增/更新
    for ex in patch.get("exclude") or []:
        name = _clean_str(ex.get("name"))
        if not name:
            continue
        key = name.lower()
        entry = {
            "name": name,
            "reason": _clean_str(ex.get("reason")),
            "src_label": _clean_str((ex.get("src") or {}).get("label")) or _clean_str(ex.get("src_label")),
            "src_url": _clean_str((ex.get("src") or {}).get("url")) or _clean_str(ex.get("src_url")),
        }
        if key in excl_by_name:
            excl_by_name[key].update({k: v for k, v in entry.items() if v})
        else:
            excluded.append(entry)
            excl_by_name[key] = entry
            excluded_added_names.append(name)
            if entry["reason"]:
                detail_notes[key] = entry["reason"]

    # 6) 满 14 天的新晋转为在册 & 排序
    aged_names = _age_out_new_status(roster, day)
    roster = _sort_roster(roster)
    by_name = {x["name"].strip().lower(): x for x in roster}

    # 7) 更新 doc 元数据
    doc["asOf"] = date_cn
    doc["updatedAt"] = iso_utc()
    doc["count"] = len(roster)
    doc["graduated"] = grad_list

    # 8) 合并本周动态（保留同一 7 天窗口内已入册条目，防止例行检索漏掉同周前几日新晋/跃升公司）
    week_start = day - timedelta(days=7)
    default_range = f"{week_start.month}月{week_start.day}日—{day.month}月{day.day}日"
    patch_week = patch.get("week") if isinstance(patch.get("week"), dict) else None
    if patch_week is not None:
        if patch.get("replace_week") is True:
            doc["week"] = patch_week
        else:
            merged_items: list[dict[str, Any]] = []
            seen_week: set[str] = set()
            # 先纳入本次补丁给出的有效条目（要求公司仍在册或刚毕业）
            for it in patch_week.get("items") or []:
                nm = _clean_str(it.get("name"))
                k = nm.lower()
                if not nm or k in seen_week:
                    continue
                if k not in by_name and k not in grad_existing:
                    continue
                merged_items.append(it)
                seen_week.add(k)
            # 再保留原 doc["week"]["items"] 中仍在 7 天窗口内的条目
            prev_items = (doc.get("week") or {}).get("items") or []
            for it in prev_items:
                nm = _clean_str(it.get("name"))
                k = nm.lower()
                if not nm or k in seen_week:
                    continue
                if k not in by_name and k not in grad_existing:
                    continue
                it_day = _parse_week_item_date(it, by_name, day)
                if it_day is not None and week_start <= it_day <= day:
                    merged_items.append(it)
                    seen_week.add(k)
            doc["week"] = {
                "range": _clean_str(patch_week.get("range")) or default_range,
                "items": merged_items[:12],
            }

    # 9) 按代码实际净增/去重结果生成 changelog，仅在显式 changelog_override=True 时采用人工手写文案
    if patch.get("changelog_override") is True and _clean_str(patch.get("changelog_text")):
        changelog_text = _clean_str(patch.get("changelog_text"))
    else:
        parts = [
            f"新增 {len(added_names)} 家{_format_changelog_entries(added_names, detail_notes)}",
            f"估值更新 {len(updated_names)} 家{_format_changelog_entries(updated_names, detail_notes)}",
            f"毕业 {len(graduated_names)} 家{_format_changelog_entries(graduated_names, detail_notes)}",
        ]
        if removed_names:
            parts.append(f"移出 {len(removed_names)} 家{_format_changelog_entries(removed_names, detail_notes)}")
        if excluded_added_names:
            parts.append(f"未列入新增 {len(excluded_added_names)} 家{_format_changelog_entries(excluded_added_names, detail_notes)}")
        if skipped_existing_names:
            parts.append(f"已收录未重复计入：{'、'.join(skipped_existing_names)}")
        if aged_names:
            parts.append(f"{'、'.join(aged_names)} 进入名录满 14 天，由新晋转为在册")
        changelog_text = "；".join(parts)

    changelog = list(doc.get("changelog") or [])
    if changelog and changelog[0].get("date") == day_iso:
        changelog[0]["text"] = changelog_text
    else:
        changelog.insert(0, {"date": day_iso, "text": changelog_text})
    doc["changelog"] = changelog

    summary = {
        "added": added_names,
        "updated": updated_names,
        "skipped_existing": skipped_existing_names,
        "graduated": graduated_names,
        "removed": removed_names,
        "excluded_added": excluded_added_names,
        "aged": aged_names,
        "count": len(roster),
        "graduated_count": len(grad_list),
    }
    return doc, roster, excluded, summary


def build_excel(
    doc: dict[str, Any],
    roster: list[dict[str, Any]],
    excluded: list[dict[str, Any]],
    out_path: Path,
) -> None:
    """生成 6 工作表的标准《AI独角兽名录-YYYYMMDD.xlsx》。"""
    wb = openpyxl.Workbook()
    title_font = Font(name="Calibri", size=14, bold=True, color="111827")
    sub_font = Font(name="Calibri", size=10, color="4B5563")
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="1E3A5F")
    sec_font = Font(name="Calibri", size=11, bold=True, color="1E3A5F")
    link_font = Font(name="Calibri", size=10, color="1D4ED8", underline="single")
    body_font = Font(name="Calibri", size=10, color="111827")

    as_of = doc.get("asOf", "")
    fx = doc.get("fx") or {}

    # --- Sheet 1: 名录（按估值） ---
    ws1 = wb.active
    ws1.title = "名录（按估值）"
    ws1.append(["AI 独角兽名录 · 按估值排序（AI商业周刊）"])
    ws1.cell(1, 1).font = title_font
    ws1.append([
        f"数据截至 {as_of}。入选：未上市、最近一轮估值不低于 10 亿美元（或等值外币）、以 AI 为核心业务。"
        "估值口径不一，仅作排序用，不相加。"
    ])
    ws1.cell(2, 1).font = sub_font
    ws1.append([])
    headers1 = [
        "排名", "公司", "地区", "国家", "层级", "做什么",
        "估值（亿美元，排序用）", "原币金额（亿）", "币种", "估值原文",
        "口径", "估值时间", "最近一轮", "其他估值（不计入排序）",
        "状态", "证据等级", "来源", "链接", "进入名录", "备注",
    ]
    ws1.append(headers1)
    for col in range(1, len(headers1) + 1):
        c = ws1.cell(4, col)
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    rank_idx = 0
    for idx, item in enumerate(roster, start=5):
        vu = _to_float(item.get("valUsd"))
        if vu is not None and vu > 0:
            rank_idx += 1
            rank_val: Any = rank_idx
        else:
            rank_val = "—"
        orig = item.get("orig") or {}
        orig_amt = _to_float(orig.get("amount"))
        orig_cur = _clean_str(orig.get("currency")) or "USD"
        src = item.get("src") or {}
        url = _clean_str(src.get("url"))

        row_vals = [
            rank_val,
            item.get("name", ""),
            item.get("region", ""),
            item.get("country", ""),
            item.get("layer", ""),
            item.get("what", ""),
            round(vu, 2) if vu is not None else None,
            orig_amt,
            orig_cur,
            item.get("val", ""),
            item.get("basis", ""),
            item.get("date", ""),
            item.get("round", ""),
            item.get("higher", ""),
            item.get("status", "在册"),
            src.get("level", ""),
            src.get("label", ""),
            "打开" if url else "",
            item.get("added", ""),
            item.get("note", ""),
        ]
        ws1.append(row_vals)
        for col in range(1, len(headers1) + 1):
            ws1.cell(idx, col).font = body_font
        if url:
            lc = ws1.cell(idx, 18)
            lc.hyperlink = url
            lc.font = link_font

    last_row = 4 + len(roster)
    ws1.freeze_panes = "C5"
    col_widths1 = [6, 22, 8, 10, 10, 32, 16, 12, 8, 22, 20, 10, 36, 36, 10, 12, 38, 8, 12, 36]
    for i, w in enumerate(col_widths1, start=1):
        ws1.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # --- Sheet 2: 分布统计 ---
    ws2 = wb.create_sheet("分布统计")
    ws2.append(["名录分布（家数；公式随名录页自动更新）"])
    ws2.cell(1, 1).font = title_font
    ws2.append([])

    def _add_dist_block(title: str, rows_spec: list[tuple[str, str]], note_col4: str = "") -> None:
        r0 = ws2.max_row + 1
        ws2.cell(r0, 1, title).font = sec_font
        if note_col4:
            ws2.cell(r0, 4, note_col4).font = sub_font
        rh = r0 + 1
        ws2.cell(rh, 1, "类别").font = hdr_font
        ws2.cell(rh, 1).fill = hdr_fill
        ws2.cell(rh, 2, "家数").font = hdr_font
        ws2.cell(rh, 2).fill = hdr_fill
        for label, formula in rows_spec:
            rr = ws2.max_row + 1
            ws2.cell(rr, 1, label).font = body_font
            ws2.cell(rr, 2, formula).font = body_font
        ws2.append([])

    rng_c = f"'名录（按估值）'!$C$5:$C${last_row}"
    rng_d = f"'名录（按估值）'!$D$5:$D${last_row}"
    rng_b = f"'名录（按估值）'!$B$5:$B${last_row}"
    rng_e = f"'名录（按估值）'!$E$5:$E${last_row}"
    rng_o = f"'名录（按估值）'!$O$5:$O${last_row}"
    rng_g = f"'名录（按估值）'!$G$5:$G${last_row}"
    rng_a = f"'名录（按估值）'!$A$5:$A${last_row}"

    _add_dist_block(
        "按地区",
        [
            ("中国", f"=COUNTIF({rng_c},A5)"),
            ("海外", f"=COUNTIF({rng_c},A6)"),
            ("合计", "=SUM(B5:B6)"),
        ],
        note_col4="口径不同的估值不相加，这里只数家数。",
    )
    _add_dist_block(
        "按国家（前 12）",
        [(c, f"=COUNTIF({rng_d},A{11 + i})") for i, c in enumerate(TOP12_COUNTRIES)]
        + [
            ("其他国家和地区", f"=COUNTA({rng_b})-SUM(B11:B22)"),
            ("合计", "=SUM(B11:B23)"),
        ],
    )
    _add_dist_block(
        "按层级",
        [(ly, f"=COUNTIF({rng_e},A{28 + i})") for i, ly in enumerate(VALID_LAYERS)]
        + [("合计", "=SUM(B28:B32)")],
    )
    _add_dist_block(
        "按状态",
        [(st, f"=COUNTIF({rng_o},A{37 + i})") for i, st in enumerate(VALID_STATUSES)]
        + [("合计", "=SUM(B37:B39)")],
    )
    _add_dist_block(
        "按估值区间（亿美元）",
        [
            ("1000 亿美元及以上", f'=COUNTIFS({rng_g},">=1000")'),
            ("100—1000 亿美元", f'=COUNTIFS({rng_g},">=100",{rng_g},"<1000")'),
            ("50—100 亿美元", f'=COUNTIFS({rng_g},">=50",{rng_g},"<100")'),
            ("20—50 亿美元", f'=COUNTIFS({rng_g},">=20",{rng_g},"<50")'),
            ("10—20 亿美元", f'=COUNTIFS({rng_g},">=10",{rng_g},"<20")'),
            ("低于 10 亿美元（下限口径，待核）", f'=COUNTIFS({rng_g},"<10")'),
            ("估值未核实（不排序）", f'=COUNTIF({rng_a},"—")'),
            ("合计", "=SUM(B44:B50)"),
        ],
    )
    ws2.column_dimensions["A"].width = 30
    ws2.column_dimensions["B"].width = 12
    ws2.column_dimensions["D"].width = 40

    # --- Sheet 3: 已毕业 ---
    ws3 = wb.create_sheet("已毕业")
    ws3.append(["已毕业（上市或被收购，移出名录）"])
    ws3.cell(1, 1).font = title_font
    headers3 = ["公司", "怎么毕业", "时间", "证据等级", "来源", "链接"]
    ws3.append(headers3)
    for col in range(1, len(headers3) + 1):
        c = ws3.cell(2, col)
        c.font = hdr_font
        c.fill = hdr_fill
    for idx, g in enumerate(doc.get("graduated") or [], start=3):
        src = g.get("src") or {}
        url = _clean_str(src.get("url"))
        ws3.append([
            g.get("name", ""),
            g.get("how", ""),
            g.get("date", ""),
            src.get("level", ""),
            src.get("label", ""),
            "打开" if url else "",
        ])
        if url:
            lc = ws3.cell(idx, 6)
            lc.hyperlink = url
            lc.font = link_font
    for i, w in enumerate([22, 60, 14, 14, 42, 8], start=1):
        ws3.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # --- Sheet 4: 未列入 ---
    ws4 = wb.create_sheet("未列入")
    ws4.append(["核查过但未列入名录的公司（估值未披露、未达门槛或 AI 非核心）"])
    ws4.cell(1, 1).font = title_font
    headers4 = ["公司", "原因", "来源", "链接"]
    ws4.append(headers4)
    for col in range(1, len(headers4) + 1):
        c = ws4.cell(2, col)
        c.font = hdr_font
        c.fill = hdr_fill
    for idx, ex in enumerate(excluded, start=3):
        url = _clean_str(ex.get("src_url"))
        ws4.append([
            ex.get("name", ""),
            ex.get("reason", ""),
            ex.get("src_label", ""),
            "打开" if url else "",
        ])
        if url:
            lc = ws4.cell(idx, 4)
            lc.hyperlink = url
            lc.font = link_font
    for i, w in enumerate([24, 56, 44, 8], start=1):
        ws4.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # --- Sheet 5: 汇率与口径 ---
    ws5 = wb.create_sheet("汇率与口径")
    ws5.append(["折算汇率（只用于排序）"])
    ws5.cell(1, 1).font = title_font
    ws5.append([f"汇率日期：{fx.get('date', '')}。{fx.get('note', '')}"])
    ws5.cell(2, 1).font = sub_font
    headers5 = ["币种", "名称", "汇率", "方式", "说明"]
    ws5.append(headers5)
    for col in range(1, len(headers5) + 1):
        c = ws5.cell(3, col)
        c.font = hdr_font
        c.fill = hdr_fill
    for code, (cname, mode, desc) in FX_META.items():
        if code in fx:
            ws5.append([code, cname, fx[code], mode, desc])
    for i, w in enumerate([10, 14, 12, 12, 32], start=1):
        ws5.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w

    # --- Sheet 6: 更新记录 ---
    ws6 = wb.create_sheet("更新记录")
    headers6 = ["日期", "改了什么"]
    ws6.append(headers6)
    for col in range(1, 3):
        c = ws6.cell(1, col)
        c.font = hdr_font
        c.fill = hdr_fill
    for ch in doc.get("changelog") or []:
        ws6.append([ch.get("date", ""), ch.get("text", "")])
    ws6.column_dimensions["A"].width = 14
    ws6.column_dimensions["B"].width = 110

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)


def _charts_row_is_duplicate(item: dict[str, Any], rows: list[dict[str, Any]]) -> bool:
    """判断待写入 charts/unicorns.json 的行是否与已有记录重复（同日同名，或 30 天内同名同估值/同轮次）。"""
    nm = _clean_str(item.get("name")).lower()
    dt_str = _clean_str(item.get("date"))
    val_yi = _to_float(item.get("valuation_yi"))
    rd = re.sub(r"\s+", "", _clean_str(item.get("round"))).lower()
    try:
        dt = date.fromisoformat(dt_str[:10])
    except ValueError:
        dt = None

    for r in rows:
        if _clean_str(r.get("name")).lower() != nm:
            continue
        r_dt_str = _clean_str(r.get("date"))
        if dt_str and r_dt_str == dt_str:
            return True
        r_val = _to_float(r.get("valuation_yi"))
        r_rd = re.sub(r"\s+", "", _clean_str(r.get("round"))).lower()
        try:
            r_dt = date.fromisoformat(r_dt_str[:10])
        except ValueError:
            r_dt = None
        same_val = (val_yi is not None and r_val is not None and abs(val_yi - r_val) <= 0.05)
        same_round = bool(rd and r_rd and rd == r_rd)
        if (same_val or same_round) and (dt is None or r_dt is None or abs((dt - r_dt).days) <= 30):
            return True
    return False


def sync_charts_unicorns(
    patch: dict[str, Any],
    day: date,
    summary: dict[str, Any] | None = None,
) -> None:
    """将本次实际新增、估值跃升或毕业的重点独角兽同步追加到 data/charts/unicorns.json。"""
    if not CHARTS_PATH.is_file():
        return
    charts = json.loads(CHARTS_PATH.read_text("utf-8"))
    rows: list[dict[str, Any]] = list(charts.get("rows") or [])
    skipped_set = {
        _clean_str(n).lower() for n in ((summary or {}).get("skipped_existing") or [])
    }

    day_iso = day.isoformat()
    date_cn = fmt_date_cn(day)
    added = 0
    for item in patch.get("charts_rows") or []:
        nm = _clean_str(item.get("name")).lower()
        if not nm or nm in skipped_set:
            continue
        if _charts_row_is_duplicate(item, rows):
            continue
        rows.append(item)
        added += 1

    if added > 0:
        charts["asOf"] = date_cn
        charts["report"] = f"数据周报 {day_iso}"
        charts["updatedAt"] = iso_utc()
        charts["rows"] = rows
        errs = validate_against_schema("charts", charts)
        if errs:
            print(f"[unicorns] charts/unicorns.json 校验失败，跳过写入：{errs[:3]}", file=sys.stderr)
            return
        save_json(CHARTS_PATH, charts)
        print(f"[unicorns] 已同步更新 {CHARTS_PATH}（新增 {added} 行，共 {len(rows)} 行）")


def sync_course_outline(doc: dict[str, Any], roster: list[dict[str, Any]], day: date) -> None:
    """同步更新 scripts/gen/specs/course_outline.md 并生成 Word 提纲同步底稿 unicorns_course_sync.md。"""
    day_iso = day.isoformat()
    date_cn = fmt_date_cn(day)
    total = len(roster)
    grad_count = len(doc.get("graduated") or [])

    # 1) 统计分布（层级 × 地区）
    layer_dist: dict[str, dict[str, int]] = {ly: {"美国": 0, "中国": 0, "其他": 0, "合计": 0} for ly in VALID_LAYERS}
    for x in roster:
        ly = x.get("layer", "应用")
        if ly not in layer_dist:
            ly = "应用"
        c = x.get("country", "")
        bucket = "美国" if c == "美国" else ("中国" if c == "中国" or x.get("region") == "中国" else "其他")
        layer_dist[ly][bucket] += 1
        layer_dist[ly]["合计"] += 1

    sum_us = sum(v["美国"] for v in layer_dist.values())
    sum_cn = sum(v["中国"] for v in layer_dist.values())
    sum_oth = sum(v["其他"] for v in layer_dist.values())

    # 估值分档
    buckets = [
        ("1000 亿美元及以上", lambda v: v is not None and v >= 1000),
        ("100—1000 亿美元", lambda v: v is not None and 100 <= v < 1000),
        ("50—100 亿美元", lambda v: v is not None and 50 <= v < 100),
        ("20—50 亿美元", lambda v: v is not None and 20 <= v < 50),
        ("10—20 亿美元", lambda v: v is not None and 10 <= v < 20),
        ("估值未核实（不排序）", lambda v: v is None),
    ]
    val_dist = [(label, sum(1 for x in roster if fn(_to_float(x.get("valUsd"))))) for label, fn in buckets]

    # Top 20 快照
    ranked = [x for x in roster if _to_float(x.get("valUsd")) is not None]
    top20 = ranked[:20]

    # 2) 生成 data/sitedata/unicorns_course_sync.md（供每周六随刊直接同步至 Word 课件提纲）
    lines = [
        f"# 课件提纲独角兽同步底稿（截至 {date_cn}）",
        "",
        f"> 本文件由 `scripts/gen/gen_unicorns.py` 自动生成，对应《AI赋能产业跃迁》课程提纲 **4.12 AI独角兽图谱** 与 **附录六 AI独角兽名录：口径与快照**。",
        f"> 名录快照日：**{day_iso}**｜在册：**{total} 家**（美国 {sum_us} 家、中国 {sum_cn} 家、其他 {sum_oth} 家）｜2025 年以来已毕业：**{grad_count} 家**。",
        "",
        "## 一、4.12 节同步句与分布表",
        "",
        f"本节问题：2.12看上市公司的收入、利润和市值落在哪一层，本节看未上市公司。样本是本刊维护的AI独角兽名录，截至{date_cn}在册{total}家，2025年以来已毕业{grad_count}家。它回答一级市场把钱押在哪一层、这些公司怎样退出，不回答谁已经赚到钱。",
        "",
        f"### 按层级与地区分布（{day_iso}）",
        "",
        "| 层级 | 美国 | 中国 | 其他 | 合计 |",
        "|---|---:|---:|---:|---:|",
    ]
    for ly in VALID_LAYERS:
        d = layer_dist[ly]
        lines.append(f"| {ly} | {d['美国']} | {d['中国']} | {d['其他']} | {d['合计']} |")
    lines.append(f"| **合计** | **{sum_us}** | **{sum_cn}** | **{sum_oth}** | **{total}** |")
    lines.extend([
        "",
        f"### 按估值分档（{day_iso}）",
        "",
        "| 估值区间 | 家数 |",
        "|---|---:|",
    ])
    for label, cnt in val_dist:
        lines.append(f"| {label} | {cnt} |")
    lines.extend([
        "",
        f"## 二、附录六：前 20 名快照（{day_iso}）",
        "",
        "| 排名 | 公司 | 地区/国家 | 层级 | 估值（亿美元） | 估值原文 | 估值时间 | 口径 |",
        "|---:|---|---|---|---:|---|---|---|",
    ])
    for i, x in enumerate(top20, start=1):
        lines.append(
            f"| {i} | {x['name']} | {x['country']} | {x['layer']} | {x['valUsd']:g} | {x['val']} | {x['date']} | {x['basis']} |"
        )
    lines.extend([
        "",
        "## 三、最新变动摘要",
        "",
        f"- **最近更新（{day_iso}）**：{(doc.get('changelog') or [{}])[0].get('text', '')}",
        "",
    ])
    COURSE_SYNC_MD_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"[unicorns] 已生成课件提纲同步底稿 {COURSE_SYNC_MD_PATH}")

    # 3) 同步更新 scripts/gen/specs/course_outline.md 中的 4.12 与 附录六
    if not COURSE_SPEC_PATH.is_file():
        return
    md = COURSE_SPEC_PATH.read_text("utf-8")
    md = re.sub(
        r"截至\d{4}年\d{1,2}月\d{1,2}日在册\d+家，2025年以来已毕业\d+家",
        f"截至{date_cn}在册{total}家，2025年以来已毕业{grad_count}家",
        md,
    )
    md = re.sub(
        r"前20名快照（\d{4}-\d{2}-\d{2}）",
        f"前20名快照（{day_iso}）",
        md,
    )
    md = re.sub(
        r"已毕业（2025年以来，\d+家）",
        f"已毕业（2025年以来，{grad_count}家）",
        md,
    )
    # 同步标注最近一次独角兽同步日
    sync_tag = f"（独角兽名录已自动同步至 {day_iso}，在册 {total} 家、已毕业 {grad_count} 家，详见 `data/sitedata/unicorns_course_sync.md`）"
    if "（独角兽名录已自动同步至" in md:
        md = re.sub(r"（独角兽名录已自动同步至[^）]+）", sync_tag, md)
    else:
        md = md.replace(
            "### 附录六　AI独角兽名录：口径与快照",
            f"### 附录六　AI独角兽名录：口径与快照\n> {sync_tag}",
            1,
        )
    COURSE_SPEC_PATH.write_text(md, encoding="utf-8")
    print(f"[unicorns] 已同步更新 {COURSE_SPEC_PATH}")


def _collect_recent_briefs(day: date, lookback_days: int = 10) -> str:
    snippets: list[str] = []
    for delta in range(lookback_days + 1):
        d = (day - timedelta(days=delta)).isoformat()
        p = DATA_DIR / "briefs" / f"{d}.json"
        if not p.is_file():
            continue
        data = json.loads(p.read_text("utf-8"))
        for it in data.get("items") or []:
            title = _clean_str(it.get("t") or it.get("title"))
            body = _clean_str(it.get("b") or it.get("body"))
            if any(k in (title + body) for k in ("估值", "融资", "独角兽", "上市", "IPO", "收购", "轮")):
                snippets.append(f"- [{d}] {title}：{body[:160]}")
    return "\n".join(snippets[:30])


def _collect_recent_report_unicorn_hints(day: date, lookback_days: int = 30) -> str:
    """从 CB Insights / PitchBook 研报资料库提取近期提及的独角兽与估值/退出线索。"""
    rep_path = DATA_DIR / "reports" / "cb_pitchbook.json"
    if not rep_path.is_file():
        return ""
    try:
        data = json.loads(rep_path.read_text("utf-8"))
    except Exception:
        return ""
    cutoff = (day - timedelta(days=lookback_days)).isoformat()
    hints: list[str] = []
    for r in data.get("reports") or []:
        if not isinstance(r, dict):
            continue
        pub = str(r.get("published_date") or "")
        disc = str(r.get("discovered_date") or "")
        if pub < cutoff and disc < cutoff:
            continue
        names = [str(u).strip() for u in (r.get("unicorns_mentioned") or []) if str(u).strip()]
        is_unicorn_rep = "AI独角兽" in (r.get("categories") or []) or r.get("report_type") == "独角兽追踪"
        if not names and not is_unicorn_rep:
            continue
        m_str = "；".join(
            f"{m.get('metric', '')} {m.get('value', '')}"
            for m in (r.get("key_metrics") or [])[:3]
            if isinstance(m, dict)
        )
        line = f"- [{r.get('source', '')} {pub}] 《{r.get('title_cn', '')}》"
        if names:
            line += f"｜提及：{', '.join(names[:10])}"
        if m_str:
            line += f"｜关键读数：{m_str}"
        line += f"（{r.get('url', '')}）"
        hints.append(line)
    return "\n".join(hints[:12])


def research_weekly_patch(doc: dict[str, Any], roster: list[dict[str, Any]], day: date) -> dict[str, Any]:
    """调用 Gemini Search 自动检索自上次更新日以来的 AI 独角兽新动态。"""
    day_iso = day.isoformat()
    date_cn = fmt_date_cn(day)
    prev_as_of = doc.get("asOf", "")
    brief_hints = _collect_recent_briefs(day)
    report_hints = _collect_recent_report_unicorn_hints(day)
    top_names = ", ".join(x["name"] for x in roster[:40])

    research_prompt = f"""当前日期为 {date_cn}（{day_iso}）。请核查自 {prev_as_of} 至 {day_iso} 期间全球 AI 独角兽（未上市、最近一轮估值 ≥ 10 亿美元、以 AI 为核心业务）的以下四类确凿变化：
1. 新晋 AI 独角兽（首次估值达到或超过 10 亿美元的 AI 公司，含中美欧以日韩等）
2. 在册 AI 独角兽的新一轮正式融资或估值跃升（仅采纳已宣布/已交割的定价轮，洽谈中不计入排序；当前头部名录示例：{top_names}）
3. 已毕业（完成 IPO 挂牌或正式宣布/完成被收购）
4. 重要但属 AI 非核心或未达门槛的备选公司（记入未列入）

近期本刊简报线索（仅供参考，仍需核实一手来源）：
{brief_hints or "（无）"}

近期 CB Insights / PitchBook 研报独角兽线索（仍需核实一手公告）：
{report_hints or "（无）"}

请逐条列出确凿事件、日期、金额、估值、领投方、所属层级（模型/基础设施/应用/具身智能/芯片）及可核实 `https://` 原文链接。"""

    print(f"[unicorns] 正在检索自 {prev_as_of} 至 {day_iso} 的 AI 独角兽动态...")
    research = research_with_search(research_prompt, system=EDITORIAL_SYSTEM_PROMPT)

    # 头部 60 家 + 最近 30 天新增/状态为“新晋”的公司，一并作为防重复入库对照
    recent_cutoff = (day - timedelta(days=30)).isoformat()
    seen_sample: set[str] = set()
    existing_sample: list[dict[str, Any]] = []
    for x in roster[:60] + [
        r for r in roster
        if r.get("status") == "新晋" or _clean_str(r.get("added")) >= recent_cutoff
    ]:
        k = _clean_str(x.get("name")).lower()
        if k in seen_sample:
            continue
        seen_sample.add(k)
        existing_sample.append(
            {
                "name": x["name"],
                "valUsd": x.get("valUsd"),
                "date": x.get("date"),
                "added": x.get("added"),
                "layer": x.get("layer"),
            }
        )
    week_start = day - timedelta(days=7)
    week_range = f"{week_start.month}月{week_start.day}日—{day.month}月{day.day}日"

    synth_prompt = f"""请将下方检索到的 {prev_as_of} 至 {day_iso} AI 独角兽变动整理为严格 JSON 补丁。

【严格口径】
- 仅收 AI 核心业务且估值 ≥ 10 亿美元（已宣布或已交割）的未上市公司；传统 SaaS、通用数据库、非 AI 金融科技、传统硬件记入 `exclude`。
- 若公司在下方「在册头部与近期新晋公司参考」中已存在且无更高的新定价轮，**不得**重复放入 `add`。
- 每条必须附真实 `https://` 链接（严禁 vertexaisearch、短链或官网首页）。
- `layer` 必须为五选一：模型 / 基础设施 / 应用 / 具身智能 / 芯片。
- `level` 必须为五选一：企业披露 / 第三方可核实 / 第三方估算 / 本刊推算 / 媒体转述。
- 若本期无某类变动，对应数组留空 `[]`。

【输出 JSON 结构】
{{
  "add": [{{ "name": "", "region": "海外|中国", "country": "", "layer": "", "what": "", "orig": {{"amount": 10, "currency": "USD"}}, "val": "", "valUsd": 10, "basis": "", "date": "2026.12", "round": "", "higher": "", "status": "新晋", "note": "", "added": "{day_iso}", "src": {{"label": "", "url": "https://...", "level": ""}} }}],
  "update": [{{ "name": "现有公司精确名称", "orig": {{"amount": 100, "currency": "USD"}}, "val": "", "valUsd": 100, "basis": "", "date": "2026.12", "round": "", "higher": "", "note": "", "src": {{"label": "", "url": "https://...", "level": ""}} }}],
  "graduate": [{{ "name": "", "date": "2026.12.23", "how": "", "src": {{"label": "", "url": "https://...", "level": ""}} }}],
  "remove": [],
  "exclude": [{{ "name": "", "reason": "", "src": {{"label": "", "url": "https://..."}} }}],
  "week": {{ "range": "{week_range}", "items": [{{ "name": "", "what": "", "deal": "", "tag": "新晋|估值跃升", "src": {{"label": "", "url": "https://...", "level": ""}} }}] }},
  "charts_rows": [{{ "name": "", "country": "", "what": "", "date": "{day_iso}", "round": "", "amount_yi": 1.0, "valuation_yi": 10.0, "valuation_basis": "", "lead": "", "status": "名录动态|已毕业", "evidence": "", "source_url": "https://...", "report": "数据周报 {day_iso}" }}]
}}

【在册头部与近期新晋公司参考（避免重复 add）】
{json.dumps(existing_sample, ensure_ascii=False)}

【最新检索结果】
{research.text}

【检索来源清单】
{format_sources_for_prompt(research.sources)}

请直接输出 JSON。"""

    return generate_json(synth_prompt, system=EDITORIAL_SYSTEM_PROMPT, temperature=0.1)


def persist_all(
    doc: dict[str, Any],
    roster: list[dict[str, Any]],
    excluded: list[dict[str, Any]],
    patch: dict[str, Any],
    day: date,
    *,
    summary: dict[str, Any] | None = None,
    dry_run: bool = False,
) -> None:
    """写出 roster JSON blob、Excel blob、sitedata/unicorns.json、charts/unicorns.json 与课件提纲同步文件。"""
    old_roster_id = doc.get("rosterAsset") or ""
    old_xlsx_id = (doc.get("download") or {}).get("id") or ""

    # 1) 构建 roster JSON blob
    roster_payload = {
        "asOf": doc["asOf"],
        "updatedAt": doc["updatedAt"],
        "count": len(roster),
        "roster": roster,
        "excluded": excluded,
    }
    roster_bytes = json.dumps(roster_payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    new_roster_id = _md5_bytes(roster_bytes)
    doc["rosterAsset"] = new_roster_id

    # 2) 构建 Excel 到临时文件以计算 MD5
    day_compact = day.strftime("%Y%m%d")
    xlsx_name = f"AI独角兽名录-{day_compact}.xlsx"
    tmp_xlsx = Path("/tmp") / f"_unicorns_build_{day_compact}.xlsx"
    build_excel(doc, roster, excluded, tmp_xlsx)
    xlsx_bytes = tmp_xlsx.read_bytes()
    new_xlsx_id = _md5_bytes(xlsx_bytes)

    doc["download"] = {
        "at": doc["updatedAt"],
        "id": new_xlsx_id,
        "name": xlsx_name,
        "sizeBytes": len(xlsx_bytes),
        "url": f"/_blob/{new_xlsx_id}",
    }

    errs = validate_against_schema("sitedata", doc)
    if errs:
        raise RuntimeError(f"data/sitedata/unicorns.json Schema 校验失败：{errs[:5]}")

    if dry_run:
        print(f"[unicorns] dry-run 通过：在册 {len(roster)} 家，已毕业 {len(doc['graduated'])} 家，Excel {len(xlsx_bytes)} bytes")
        return

    ASSETS_BLOB_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_BLOB_DIR / f"{new_roster_id}.json").write_bytes(roster_bytes)
    (ASSETS_BLOB_DIR / f"{new_xlsx_id}.xlsx").write_bytes(xlsx_bytes)

    # 清理旧孤儿 blob
    if old_roster_id and old_roster_id != new_roster_id:
        old_p = ASSETS_BLOB_DIR / f"{old_roster_id}.json"
        if old_p.is_file():
            old_p.unlink()
    if old_xlsx_id and old_xlsx_id != new_xlsx_id:
        old_x = ASSETS_BLOB_DIR / f"{old_xlsx_id}.xlsx"
        if old_x.is_file():
            old_x.unlink()

    save_json(SITEDATA_PATH, doc)
    sync_charts_unicorns(patch, day, summary=summary)
    sync_course_outline(doc, roster, day)
    print(
        f"[unicorns] 更新完成：截至 {doc['asOf']}，在册 {len(roster)} 家、已毕业 {len(doc['graduated'])} 家；"
        f"rosterAsset={new_roster_id}，excel={new_xlsx_id} ({xlsx_name})"
    )


def generate_unicorns(
    day_str: str | None = None,
    *,
    patch_file: str | None = None,
    sync_course_only: bool = False,
    dry_run: bool = False,
) -> None:
    day = parse_day(day_str)
    doc, roster, excluded = load_state()

    if sync_course_only:
        sync_course_outline(doc, roster, day)
        return

    if patch_file:
        patch = json.loads(Path(patch_file).read_text("utf-8"))
    else:
        patch = research_weekly_patch(doc, roster, day)

    doc, roster, excluded, summary = apply_patch(doc, roster, excluded, patch, day)
    print(f"[unicorns] 补丁摘要：{json.dumps(summary, ensure_ascii=False)}")
    persist_all(doc, roster, excluded, patch, day, summary=summary, dry_run=dry_run)


def main() -> None:
    ap = argparse.ArgumentParser(description="更新 AI 独角兽名录并同步课件提纲")
    ap.add_argument("--day", help="目标日期 YYYY-MM-DD（默认北京时间今日）")
    ap.add_argument("--apply-patch", help="从本地 JSON 补丁文件应用已核实的更新")
    ap.add_argument("--sync-course-only", action="store_true", help="仅重算并同步课件提纲，不联网检索")
    ap.add_argument("--dry-run", action="store_true", help="试运行，不写盘")
    args = ap.parse_args()
    generate_unicorns(
        args.day,
        patch_file=args.apply_patch,
        sync_course_only=args.sync_course_only,
        dry_run=args.dry_run,
    )


if __name__ == "__main__":
    main()
