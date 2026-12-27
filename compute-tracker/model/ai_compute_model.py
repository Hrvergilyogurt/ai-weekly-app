#!/usr/bin/env python3
"""
AI Compute Capacity Expansion & Hardware Supply Chain Inflection Model (v2)
Zero-dependency Python 3.12 standard library engine with:
  1. Nominal vs. Real CapEx price-volume decomposition (BOM Deflator).
  2. Six-link series bottleneck capacity model (Min-constraint / Barrel Effect).
  3. Data center power & physical delivery funnel (GW).
  4. Six-dimension, 20-indicator (extensible) falsifiable inflection verifier.
  5. Cross-week WoW diff engine comparing latest state against previous snapshot.
  6. Exports 01-08 CSV + model_results.json + dashboard_data.json (with history).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_PATH = ROOT / "data" / "supply_chain_state.json"
DEFAULT_SNAPSHOTS_DIR = ROOT / "data" / "snapshots"
DEFAULT_OUT_DIR = ROOT / "outputs"


@dataclass
class ScenarioParams:
    name: str
    label_cn: str
    capex_2027_yoy_pct: float
    capex_2028_yoy_pct: float
    memory_price_2027_delta_pct: float
    memory_price_2028_delta_pct: float
    power_delay_rate_pct: float
    credit_spread_shock_bp: int
    paid_util_shift_pct: float
    substrate_gap_extra_pct: float = 0.0


PRESET_SCENARIOS: Dict[str, ScenarioParams] = {
    "base": ScenarioParams(
        name="base",
        label_cn="基准情景（交付后移与温和放缓）",
        capex_2027_yoy_pct=34.0,
        capex_2028_yoy_pct=12.0,
        memory_price_2027_delta_pct=0.0,
        memory_price_2028_delta_pct=0.0,
        power_delay_rate_pct=15.0,
        credit_spread_shock_bp=0,
        paid_util_shift_pct=0.0,
        substrate_gap_extra_pct=0.0,
    ),
    "path_a": ScenarioParams(
        name="path_a",
        label_cn="路径A强化（电力/载板严重卡点→被动后移）",
        capex_2027_yoy_pct=28.0,
        capex_2028_yoy_pct=18.0,
        memory_price_2027_delta_pct=8.0,
        memory_price_2028_delta_pct=4.0,
        power_delay_rate_pct=35.0,
        credit_spread_shock_bp=80,
        paid_util_shift_pct=2.0,
        substrate_gap_extra_pct=12.0,
    ),
    "path_b": ScenarioParams(
        name="path_b",
        label_cn="路径B强化（ROI/信用挤压→主动砍单）",
        capex_2027_yoy_pct=8.0,
        capex_2028_yoy_pct=-12.0,
        memory_price_2027_delta_pct=-18.0,
        memory_price_2028_delta_pct=-28.0,
        power_delay_rate_pct=20.0,
        credit_spread_shock_bp=300,
        paid_util_shift_pct=-10.0,
        substrate_gap_extra_pct=0.0,
    ),
}


class CapacityExpansionModel:
    def __init__(self, baseline: Dict[str, Any]):
        self.baseline = baseline
        self.years: List[int] = [int(y) for y in baseline["years"]]

    def compute_bom_deflator(self, scenario: ScenarioParams) -> Dict[int, float]:
        weights = self.baseline["bom_deflator"]["weights"]
        comp = self.baseline["bom_deflator"]["component_price_index"]
        out: Dict[int, float] = {}
        for y in self.years:
            ys = str(y)
            idx = 0.0
            for k, w in weights.items():
                val = float(comp[k][ys])
                if k == "memory_hbm_ddr_ssd":
                    if y == 2027:
                        val *= (1.0 + scenario.memory_price_2027_delta_pct / 100.0)
                    elif y == 2028:
                        val *= (1.0 + scenario.memory_price_2028_delta_pct / 100.0)
                idx += w * val
            out[y] = round(idx, 2)
        return out

    def compute_capex_trajectory(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        pool = self.baseline["hyperscaler_capex_usd_bn"]["extended_ai_infra_pool_usd_bn"]
        base_vals = pool["base_nominal"]
        cons_2027 = float(pool.get("sellside_consensus_2027", 1400.0))
        deflator = self.compute_bom_deflator(scenario)

        nom: Dict[int, float] = {}
        for y in self.years:
            if y <= 2026:
                nom[y] = float(base_vals[str(y)])
            elif y == 2027:
                nom[y] = round(nom[2026] * (1.0 + scenario.capex_2027_yoy_pct / 100.0), 1)
            elif y == 2028:
                nom[y] = round(nom[2027] * (1.0 + scenario.capex_2028_yoy_pct / 100.0), 1)

        rows = []
        prev_nom = prev_real = None
        for y in self.years:
            real_val = round(nom[y] / (deflator[y] / 100.0), 1)
            nom_yoy = round((nom[y] / prev_nom - 1.0) * 100.0, 1) if prev_nom else None
            real_yoy = round((real_val / prev_real - 1.0) * 100.0, 1) if prev_real else None
            gap_pp = round(nom_yoy - real_yoy, 1) if (nom_yoy is not None and real_yoy is not None) else None
            vs_cons = round((nom[y] / cons_2027 - 1.0) * 100.0, 1) if y == 2027 else None
            rows.append({
                "year": y,
                "nominal_capex_usd_bn": nom[y],
                "bom_deflator_idx": deflator[y],
                "real_capex_2024_usd_bn": real_val,
                "nominal_yoy_pct": nom_yoy,
                "real_volume_yoy_pct": real_yoy,
                "price_volume_gap_pp": gap_pp,
                "vs_2027_consensus_pct": vs_cons,
            })
            prev_nom, prev_real = nom[y], real_val
        return rows

    def compute_series_bottleneck(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        sb = self.baseline["series_bottleneck_supply"]
        links = sb["links"]
        demand = sb["accelerator_demand_m_units_base"]["total"]
        rows = []
        for y in self.years:
            ys = str(y)
            dem = float(demand[ys])
            if y == 2027:
                dem *= (1.0 + (scenario.capex_2027_yoy_pct - 34.0) / 100.0 * 0.6)
            elif y == 2028:
                dem *= (1.0 + (scenario.capex_2028_yoy_pct - 12.0) / 100.0 * 0.5)
            link_caps: Dict[str, float] = {}
            binding_k = None
            binding_v = math.inf
            for lk, lv in links.items():
                val = float(lv["equiv_accelerator_m_units"][ys])
                if lk == "substrate_and_materials" and y >= 2027 and scenario.substrate_gap_extra_pct > 0:
                    val *= max(0.3, 1.0 - scenario.substrate_gap_extra_pct / 100.0)
                val = round(val, 2)
                link_caps[lk] = val
                if val < binding_v:
                    binding_v = val
                    binding_k = lk
            ratio = round(binding_v / dem, 3) if dem > 0 else 1.0
            row = {
                "year": y,
                "accelerator_demand_m_units": round(dem, 2),
                "binding_bottleneck_key": binding_k,
                "binding_bottleneck_cn": links[binding_k]["name_cn"],
                "effective_ceiling_m_units": round(binding_v, 2),
                "supply_demand_ratio": ratio,
            }
            for lk, lv in link_caps.items():
                row[f"cap_{lk}"] = lv
            rows.append(row)
        return rows

    def compute_power_funnel(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        pf = self.baseline["power_delivery_funnel_gw"]
        planned = pf["planned_cumulative_gw"]
        uc = pf["under_construction_cumulative_gw"]
        energ = pf["energized_base_gw"]
        chip_ratio = float(pf["chip_power_ratio"])
        paid_base = pf["paid_utilization_base"]

        rows = []
        base_2026 = float(energ["2026"])
        for y in self.years:
            ys = str(y)
            p_gw = float(planned[ys])
            u_gw = min(p_gw, float(uc[ys]))
            e_gw = float(energ[ys])
            if y >= 2027:
                inc = e_gw - base_2026
                delay_factor = max(0.2, 1.0 - (scenario.power_delay_rate_pct - 15.0) / 100.0)
                e_gw = round(base_2026 + inc * delay_factor, 1)
            e_gw = min(u_gw, e_gw)
            paid_u = max(0.35, min(0.95, float(paid_base[ys]) + scenario.paid_util_shift_pct / 100.0))
            eff_gw = round(e_gw * paid_u, 1)
            chip_gw = round(eff_gw * chip_ratio, 1)
            rows.append({
                "year": y,
                "planned_gw": p_gw,
                "under_construction_gw": u_gw,
                "energized_gw": e_gw,
                "paid_utilization": round(paid_u, 3),
                "paid_effective_gw": eff_gw,
                "chip_it_effective_gw": chip_gw,
                "delivery_conversion_pct": round(e_gw / p_gw * 100.0, 1) if p_gw > 0 else 0.0,
            })
        return rows


class InflectionVerificationModel:
    def __init__(self, baseline: Dict[str, Any]):
        self.baseline = baseline

    @staticmethod
    def _eval_status(val: float, warn: float, trig: float, direction: str) -> str:
        if direction == "higher_is_worse":
            if val >= trig:
                return "triggered"
            if val >= warn:
                return "warning"
            return "normal"
        # lower_is_worse
        if val <= trig:
            return "triggered"
        if val <= warn:
            return "warning"
        return "normal"

    def evaluate_signals(self, scenario: ScenarioParams) -> Dict[str, Any]:
        evaluated = []
        pa_tot = pa_trig = pa_warn = 0
        pb_tot = pb_trig = pb_warn = 0
        counts = {"normal": 0, "warning": 0, "triggered": 0}

        for ind in self.baseline["inflection_indicators"]:
            val = float(ind["current_value"])
            # Scenario shocks for forward stress test
            iid = ind["id"]
            if scenario.name != "base":
                if iid == "L3_01":
                    val += scenario.credit_spread_shock_bp
                elif iid == "L3_03":
                    val += scenario.credit_spread_shock_bp * 0.25
                elif iid == "L4_01":
                    val += (scenario.power_delay_rate_pct - 15.0) * 0.5
                elif iid == "L5_03":
                    val += scenario.substrate_gap_extra_pct
                elif iid == "L5_01":
                    val += scenario.memory_price_2027_delta_pct * 3.0
                elif iid == "L2_03":
                    val += (scenario.capex_2027_yoy_pct - 34.0) * 0.8
                elif iid == "L1_02":
                    val += scenario.paid_util_shift_pct * 0.8

            st = self._eval_status(val, float(ind["warn_threshold"]), float(ind["confirm_threshold"]), ind["direction"])

            counts[st] += 1
            if ind["path_mapping"] == "Path_A":
                pa_tot += 1
                if st == "triggered":
                    pa_trig += 1
                elif st == "warning":
                    pa_warn += 1
            elif ind["path_mapping"] == "Path_B":
                pb_tot += 1
                if st == "triggered":
                    pb_trig += 1
                elif st == "warning":
                    pb_warn += 1

            row = dict(ind)
            row["evaluated_value"] = round(val, 2)
            row["evaluated_status"] = st
            evaluated.append(row)

        # Intensity weighting: triggered=1.0, warning=0.5, normal=0.0
        pa_int = round((pa_trig + 0.5 * pa_warn) / pa_tot * 100.0, 1) if pa_tot else 0.0
        pb_int = round((pb_trig + 0.5 * pb_warn) / pb_tot * 100.0, 1) if pb_tot else 0.0

        if pa_int >= 55.0 and pb_int >= 60.0:
            regime = "双路径共振：交付瓶颈与信用/ROI挤压并行（高波动防御）"
        elif pa_int >= pb_int + 12.0:
            regime = "路径A主导：电力/载板交付瓶颈致项目后移（高景气延续但节奏错配）"
        elif pb_int >= pa_int + 10.0:
            regime = "路径B主导：ROI与信用约束触发需求下修（防御优先、警惕去库）"
        else:
            regime = "双路径胶着：物理瓶颈与资本纪律拉锯（结构分化、重 cash flow）"

        return {
            "indicators": evaluated,
            "counts": counts,
            "path_a_summary": {"total": pa_tot, "triggered": pa_trig, "warning": pa_warn, "intensity_pct": pa_int},
            "path_b_summary": {"total": pb_tot, "triggered": pb_trig, "warning": pb_warn, "intensity_pct": pb_int},
            "regime_cn": regime,
        }

    def compute_subsector_impact(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        rows = []
        cons_yoy = 58.0
        for s in self.baseline["subsector_transmission"]:
            elast = float(s["revenue_elasticity_to_capex"])
            est_2027 = round(scenario.capex_2027_yoy_pct * elast, 1)
            vs_cons = round((scenario.capex_2027_yoy_pct - cons_yoy) * elast, 1)
            row = dict(s)
            row["est_2027_rev_yoy_pct"] = est_2027
            row["vs_consensus_pp"] = vs_cons
            rows.append(row)
        return rows


def run_full_suite(data_path: Path = DEFAULT_DATA_PATH) -> Dict[str, Any]:
    baseline = json.loads(data_path.read_text("utf-8"))
    cap_model = CapacityExpansionModel(baseline)
    inf_model = InflectionVerificationModel(baseline)

    scenarios_out: Dict[str, Any] = {}
    for skey, sparams in PRESET_SCENARIOS.items():
        scenarios_out[skey] = {
            "params": asdict(sparams),
            "capex_trajectory": cap_model.compute_capex_trajectory(sparams),
            "series_bottleneck": cap_model.compute_series_bottleneck(sparams),
            "power_funnel": cap_model.compute_power_funnel(sparams),
            "inflection_eval": inf_model.evaluate_signals(sparams),
            "subsector_impact": inf_model.compute_subsector_impact(sparams),
        }

    obs_raw = baseline["hyperscaler_capex_usd_bn"]["off_balance_sheet_commitments_2026q3_usd_bn"]
    # Support both legacy schema (companies dict) and nested values
    companies = obs_raw.get("companies", {})
    total_obs = round(sum(float(v["total"]) if isinstance(v, dict) else float(v) for v in companies.values()), 2)

    return {
        "metadata": baseline["metadata"],
        "years": baseline["years"],
        "four_hyperscalers_nominal": baseline["hyperscaler_capex_usd_bn"]["four_hyperscalers_nominal"],
        "off_balance_sheet_commitments": {"raw": obs_raw, "companies": companies, "computed_total_usd_bn": total_obs},
        "china_supply_chain": baseline["china_supply_chain"],
        "hypothesis_ledger": baseline.get("hypothesis_ledger", []),
        "catalyst_calendar": baseline.get("catalyst_calendar", []),
        "scenarios": scenarios_out,
    }


def compute_wow_diff(prev_results: Dict[str, Any], curr_results: Dict[str, Any]) -> Dict[str, Any]:
    p_ie = prev_results["scenarios"]["base"]["inflection_eval"]
    c_ie = curr_results["scenarios"]["base"]["inflection_eval"]
    p_map = {x["id"]: x for x in p_ie["indicators"]}
    c_map = {x["id"]: x for x in c_ie["indicators"]}

    def _latest_note(ind: Dict[str, Any]) -> str:
        note_keys = sorted(k for k in ind.keys() if k.startswith("note_"))
        if note_keys:
            return str(ind[note_keys[-1]])
        return str(ind.get("weekly_note") or ind["current_reading"])

    changes = []
    for iid, c_ind in c_map.items():
        if iid not in p_map:
            changes.append({
                "id": iid,
                "name": c_ind["name"],
                "dimension": c_ind["dimension"],
                "change_type": "NEW",
                "prev_value": None,
                "curr_value": c_ind["evaluated_value"],
                "prev_status": None,
                "curr_status": c_ind["evaluated_status"],
                "summary": _latest_note(c_ind),
            })
        else:
            p_ind = p_map[iid]
            val_chg = p_ind["evaluated_value"] != c_ind["evaluated_value"]
            st_chg = p_ind["evaluated_status"] != c_ind["evaluated_status"]
            rd_chg = p_ind["current_reading"] != c_ind["current_reading"]
            if val_chg or st_chg or rd_chg:
                changes.append({
                    "id": iid,
                    "name": c_ind["name"],
                    "dimension": c_ind["dimension"],
                    "change_type": "STATUS_SHIFT" if st_chg else ("VALUE_UPDATE" if val_chg else "EVIDENCE_UPDATE"),
                    "prev_value": p_ind["evaluated_value"],
                    "curr_value": c_ind["evaluated_value"],
                    "prev_status": p_ind["evaluated_status"],
                    "curr_status": c_ind["evaluated_status"],
                    "summary": _latest_note(c_ind),
                })

    return {
        "prev_date": prev_results["metadata"]["as_of_date"],
        "curr_date": curr_results["metadata"]["as_of_date"],
        "prev_path_a_pct": p_ie["path_a_summary"]["intensity_pct"],
        "curr_path_a_pct": c_ie["path_a_summary"]["intensity_pct"],
        "delta_path_a_pp": round(c_ie["path_a_summary"]["intensity_pct"] - p_ie["path_a_summary"]["intensity_pct"], 1),
        "prev_path_b_pct": p_ie["path_b_summary"]["intensity_pct"],
        "curr_path_b_pct": c_ie["path_b_summary"]["intensity_pct"],
        "delta_path_b_pp": round(c_ie["path_b_summary"]["intensity_pct"] - p_ie["path_b_summary"]["intensity_pct"], 1),
        "prev_regime": p_ie["regime_cn"],
        "curr_regime": c_ie["regime_cn"],
        "changed_count": len(changes),
        "changed_indicators": changes,
    }


def _write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        return
    fieldnames = list(rows[0].keys())
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            out_r = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in r.items()}
            w.writerow(out_r)


def export_all(
    data_path: Path = DEFAULT_DATA_PATH,
    snapshots_dir: Path = DEFAULT_SNAPSHOTS_DIR,
    out_dir: Path = DEFAULT_OUT_DIR,
) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    curr = run_full_suite(data_path)
    base_s = curr["scenarios"]["base"]

    # Build snapshot history for trend line & WoW diff
    snap_files = sorted(snapshots_dir.glob("*.json")) if snapshots_dir.exists() else []
    history = []
    prev_res = None
    curr_date = curr["metadata"]["as_of_date"]
    for sf in snap_files:
        sr = run_full_suite(sf)
        ie = sr["scenarios"]["base"]["inflection_eval"]
        history.append({
            "date": sr["metadata"]["as_of_date"],
            "path_a_pct": ie["path_a_summary"]["intensity_pct"],
            "path_b_pct": ie["path_b_summary"]["intensity_pct"],
            "triggered": ie["counts"]["triggered"],
            "warning": ie["counts"]["warning"],
            "normal": ie["counts"]["normal"],
            "total_indicators": len(ie["indicators"]),
            "regime_cn": ie["regime_cn"],
        })
        if sr["metadata"]["as_of_date"] < curr_date:
            prev_res = sr

    wow = compute_wow_diff(prev_res, curr) if prev_res else None

    scen_comp = []
    for skey, sdata in curr["scenarios"].items():
        c27 = next(r for r in sdata["capex_trajectory"] if r["year"] == 2027)
        c28 = next(r for r in sdata["capex_trajectory"] if r["year"] == 2028)
        b27 = next(r for r in sdata["series_bottleneck"] if r["year"] == 2027)
        p27 = next(r for r in sdata["power_funnel"] if r["year"] == 2027)
        ie = sdata["inflection_eval"]
        scen_comp.append({
            "scenario": skey,
            "scenario_cn": sdata["params"]["label_cn"],
            "2027_nominal_capex_bn": c27["nominal_capex_usd_bn"],
            "2027_nominal_yoy_pct": c27["nominal_yoy_pct"],
            "2027_real_vol_yoy_pct": c27["real_volume_yoy_pct"],
            "2027_vs_consensus_pct": c27["vs_2027_consensus_pct"],
            "2028_nominal_capex_bn": c28["nominal_capex_usd_bn"],
            "2027_binding_bottleneck": b27["binding_bottleneck_cn"],
            "2027_supply_demand_ratio": b27["supply_demand_ratio"],
            "2027_energized_gw": p27["energized_gw"],
            "2027_paid_effective_gw": p27["paid_effective_gw"],
            "path_a_intensity_pct": ie["path_a_summary"]["intensity_pct"],
            "path_b_intensity_pct": ie["path_b_summary"]["intensity_pct"],
            "regime_verdict": ie["regime_cn"],
        })

    _write_csv(out_dir / "01_capex_price_volume_base.csv", base_s["capex_trajectory"])
    _write_csv(out_dir / "02_series_bottleneck_2024_2028.csv", base_s["series_bottleneck"])
    _write_csv(out_dir / "03_power_delivery_funnel_gw.csv", base_s["power_funnel"])
    _write_csv(out_dir / "04_inflection_indicators_latest.csv", base_s["inflection_eval"]["indicators"])
    _write_csv(out_dir / "05_subsector_transmission_matrix.csv", base_s["subsector_impact"])
    _write_csv(out_dir / "06_scenario_stress_comparison.csv", scen_comp)
    if wow:
        _write_csv(out_dir / "07_wow_diff.csv", wow["changed_indicators"])
    if curr["hypothesis_ledger"]:
        _write_csv(out_dir / "08_hypothesis_ledger.csv", curr["hypothesis_ledger"])

    (out_dir / "model_results.json").write_text(json.dumps(curr, ensure_ascii=False, indent=2), "utf-8")
    dashboard_data = {
        "as_of_date": curr_date,
        "headline": curr["metadata"].get("headline", ""),
        "metadata": curr["metadata"],
        "history": history,
        "wow": wow,
        "scenarios": curr["scenarios"],
        "china_supply_chain": curr["china_supply_chain"],
        "hypothesis_ledger": curr["hypothesis_ledger"],
        "catalyst_calendar": curr["catalyst_calendar"],
        "off_balance_sheet_commitments": curr["off_balance_sheet_commitments"],
    }
    (out_dir / "dashboard_data.json").write_text(json.dumps(dashboard_data, ensure_ascii=False, indent=2), "utf-8")
    print(f"Exported 8 CSVs + model_results.json + dashboard_data.json to {out_dir}")
    print(f"  [openpyxl unavailable -> skipped .xlsx; Sheets/CSV serve as rolling workbook]")
    return dashboard_data


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    ap.add_argument("--snapshots", type=Path, default=DEFAULT_SNAPSHOTS_DIR)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR)
    args = ap.parse_args()
    export_all(args.data, args.snapshots, args.out)


if __name__ == "__main__":
    main()
