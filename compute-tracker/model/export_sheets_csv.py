#!/usr/bin/env python3
"""Export 4 normalized UTF-8 CSV files for Google Sheets rolling database."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "model"))

from ai_compute_model import run_full_suite  # noqa: E402

OUT_DIR = Path("/tmp/compute_sheets")


def _write_csv(path: Path, headers: list[str], rows: list[list[object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)
    print(f"Wrote {path} ({len(rows)} rows)")


def _count_status(inds: list[dict], path_name: str) -> tuple[int, int]:
    sub = [i for i in inds if i.get("path_mapping") == path_name]
    trig = sum(1 for i in sub if i.get("evaluated_status", i.get("status")) == "triggered")
    warn = sum(1 for i in sub if i.get("evaluated_status", i.get("status")) == "warning")
    return trig, warn


def main() -> None:
    snap_paths = sorted((ROOT / "data/snapshots").glob("*.json"))
    if not snap_paths:
        raise FileNotFoundError("No snapshots found in data/snapshots/")
    res = json.loads((ROOT / "outputs/model_results.json").read_text("utf-8"))
    latest_date = res["metadata"]["as_of_date"]

    def regime_row(date_str: str, ie: dict, cx: dict, bn: dict, pw: dict, note: str) -> list[object]:
        pa_t, pa_w = _count_status(ie["indicators"], "Path_A")
        pb_t, pb_w = _count_status(ie["indicators"], "Path_B")
        return [
            date_str,
            ie["regime_cn"],
            f"{ie['path_a_summary']['intensity_pct']:.1f}",
            f"{pa_t}/{pa_w}",
            f"{ie['path_b_summary']['intensity_pct']:.1f}",
            f"{pb_t}/{pb_w}",
            cx[2026]["nominal_capex_usd_bn"],
            cx[2026]["real_volume_yoy_pct"],
            cx[2026]["bom_deflator_idx"],
            cx[2027]["nominal_capex_usd_bn"],
            bn[2027]["binding_bottleneck_cn"],
            bn[2027]["supply_demand_ratio"],
            pw[2027]["delivery_conversion_pct"],
            note,
        ]

    default_notes = {
        "2026-12-11": "初始静态模型建档：18 项指标（Path A 5 / Path B 13）；CoWoS→HBM→IC载板轮动基准确立。",
        "2026-12-25": "双周回补：新增 2 项独立 Validation 指标（不稀释分母）；L4_01 延期指标 30%→32%；标普降英伟达 AA-（负面）；美光 FY27 Q1 $63.61B/RPO $172B；得州 PUCT 58000 号通过；BIS 新增 47 实体、S.6088 待签署。",
    }

    tab1_headers = [
        "日期", "Regime判定", "路径A强度%", "路径A触发/预警", "路径B强度%", "路径B触发/预警",
        "2026E名义CapEx($B)", "2026E实际物理增速%", "BOM平减指数", "2027E基准CapEx($B)",
        "2027E第一瓶颈", "2027E供需比", "2027E上电转化率%", "核心变化摘要",
    ]
    tab2_headers = [
        "日期", "指标ID", "维度", "指标名称", "路径归属", "当前读数",
        "数值", "状态", "预警阈值", "确认阈值", "证据层级", "失效条件", "信源URL",
    ]
    tab1_rows: list[list[object]] = []
    tab2_rows: list[list[object]] = []
    tab2_latest_rows: list[list[object]] = []

    for sp in snap_paths:
        snap = json.loads(sp.read_text("utf-8"))
        sd = snap["metadata"]["as_of_date"]
        sres = run_full_suite(sp)
        sb = sres["scenarios"]["base"]
        ie = sb["inflection_eval"]
        cx = {r["year"]: r for r in sb["capex_trajectory"]}
        bn = {r["year"]: r for r in sb["series_bottleneck"]}
        pw = {r["year"]: r for r in sb["power_funnel"]}
        note = snap["metadata"].get("snapshot_summary") or default_notes.get(sd) or snap["metadata"].get("headline", "")
        tab1_rows.append(regime_row(sd, ie, cx, bn, pw, note))
        for i in ie["indicators"]:
            row = [
                sd,
                i.get("id", ""),
                i.get("dimension", ""),
                i.get("name", ""),
                i.get("path_mapping", ""),
                i.get("current_reading", ""),
                i.get("current_value", ""),
                i.get("evaluated_status", i.get("status", "")),
                i.get("warn_threshold", ""),
                i.get("confirm_threshold", ""),
                i.get("evidence_tier", "基线归档" if sd == "2026-12-11" else ""),
                i.get("invalidation_rule", ""),
                i.get("source_url", ""),
            ]
            tab2_rows.append(row)
            if sd == latest_date:
                tab2_latest_rows.append(row)

    _write_csv(OUT_DIR / "tab1_regime.csv", tab1_headers, tab1_rows)
    _write_csv(OUT_DIR / "tab1_regime_latest.csv", tab1_headers, tab1_rows[-1:])
    _write_csv(OUT_DIR / "tab2_indicators.csv", tab2_headers, tab2_rows)
    _write_csv(OUT_DIR / "tab2_indicators_latest.csv", tab2_headers, tab2_latest_rows)

    base_latest = res["scenarios"]["base"]
    tab3_headers = [
        "日期", "传导顺位", "子环节", "代表公司", "2026Q3利润率", "合同缓冲垫",
        "路径A滞后(月)", "路径B滞后(月)", "基准2027E弹性", "路径B冲击",
        "证据阶梯", "周度方向", "周度更新摘要", "失效条件",
    ]
    pb_sub = {r["sector"]: r for r in res["scenarios"].get("path_b", base_latest)["subsector_impact"]}
    tab3_rows: list[list[object]] = []
    for idx, s in enumerate(base_latest["subsector_impact"], start=1):
        pb_row = pb_sub.get(s["sector"], s)
        tab3_rows.append([
            latest_date,
            f"第{idx}顺位",
            s.get("sector", ""),
            s.get("representatives_extended") or s.get("representatives", ""),
            s.get("gross_margin_2026q3", ""),
            s.get("contract_buffer", ""),
            s.get("lead_months_path_a", ""),
            s.get("lead_months_path_b", ""),
            f"+{s.get('est_2027_rev_yoy_pct', 0):.1f}%",
            f"{pb_row.get('est_2027_rev_yoy_pct', 0):+.1f}%（{s.get('path_b_impact', '')}）",
            s.get("evidence_rung", ""),
            s.get("weekly_direction", ""),
            s.get("weekly_summary", ""),
            s.get("invalidation_point", ""),
        ])
    _write_csv(OUT_DIR / "tab3_subsectors.csv", tab3_headers, tab3_rows)

    tab4_headers = [
        "日期", "假设ID", "领域", "核心假设", "证据阶梯", "当前状态",
        "最新证据", "反证条件", "下次检验日", "检验事件", "信源URL",
    ]
    tab4_rows: list[list[object]] = []
    for h in res["hypothesis_ledger"]:
        srcs = " | ".join(s.get("url", "") for s in (h.get("sources") or []) if s.get("url"))
        tab4_rows.append([
            h.get("as_of", latest_date),
            h.get("id", ""),
            h.get("domain", ""),
            h.get("hypothesis", ""),
            h.get("evidence_rung", ""),
            h.get("status", ""),
            h.get("latest_evidence", ""),
            h.get("counter_evidence", ""),
            h.get("next_check_date", ""),
            h.get("next_check_event", ""),
            srcs,
        ])
    _write_csv(OUT_DIR / "tab4_hypotheses.csv", tab4_headers, tab4_rows)


if __name__ == "__main__":
    main()
