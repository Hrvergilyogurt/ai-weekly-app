#!/usr/bin/env python3
"""
AI Compute Capacity Expansion & Hardware Supply Chain Inflection Verification Model
===================================================================================
Quantitative engine for:
  1. Nominal vs. Real CapEx price-volume decomposition (BOM Deflator).
  2. Six-link series bottleneck capacity model (Min-constraint / Barrel Effect)
     identifying annual binding bottlenecks and bottleneck rotation (2024-2028E).
  3. Data center power & physical delivery funnel (Planned -> Under Construction ->
     Energized -> Paid Effective Load GW).
  4. Six-dimension, 18-indicator falsifiable hardware supply chain inflection
     verification model distinguishing:
       - Path A: Supply & Power Delivery Bottleneck (Delay / Deferral)
       - Path B: ROI & Financing Scrutiny (Active Cut / Cancellation)
  5. Scenario stress-testing & sub-sector transmission sensitivity matrix.
  6. Export to JSON, CSV, and multi-sheet formatted Excel (.xlsx) workbooks.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_DATA_PATH = Path(__file__).parent / "data" / "supply_chain_baseline_2026.json"


@dataclass
class ScenarioParams:
    """Configurable parameters for stress-testing capacity & inflection triggers."""
    name: str
    label_cn: str
    capex_2027_yoy_pct: float          # Broad AI infra nominal CapEx YoY% in 2027E
    capex_2028_yoy_pct: float          # Broad AI infra nominal CapEx YoY% in 2028E
    memory_price_2027_delta_pct: float # Additional % shift on 2027E memory price index
    memory_price_2028_delta_pct: float # Additional % shift on 2028E memory price index
    power_delay_rate_pct: float        # % of incremental planned GW delayed in 2027-2028E
    credit_spread_shock_bp: int        # Additional bp shock to Neocloud / ABS spreads
    paid_util_shift_pct: float         # Shift in paid utilization rate (percentage points)
    substrate_gap_extra_pct: float = 0.0  # Extra % supply shortfall on substrates in 2027-2028


PRESET_SCENARIOS: Dict[str, ScenarioParams] = {
    "base": ScenarioParams(
        name="base",
        label_cn="基准情景 (温和降速 + 瓶颈向载板轮动)",
        capex_2027_yoy_pct=34.1,
        capex_2028_yoy_pct=12.9,
        memory_price_2027_delta_pct=0.0,
        memory_price_2028_delta_pct=0.0,
        power_delay_rate_pct=25.0,
        credit_spread_shock_bp=0,
        paid_util_shift_pct=0.0,
    ),
    "supply_delay": ScenarioParams(
        name="supply_delay",
        label_cn="路径A：电力与交付瓶颈情景 (想花花不出去 / 项目后移)",
        capex_2027_yoy_pct=22.0,
        capex_2028_yoy_pct=24.0,
        memory_price_2027_delta_pct=6.0,
        memory_price_2028_delta_pct=4.0,
        power_delay_rate_pct=42.0,
        credit_spread_shock_bp=80,
        paid_util_shift_pct=-2.0,
        substrate_gap_extra_pct=8.0,
    ),
    "capex_cut": ScenarioParams(
        name="capex_cut",
        label_cn="路径B：回报审视与融资紧缩情景 (主动削减 / 信用收缩)",
        capex_2027_yoy_pct=-5.0,
        capex_2028_yoy_pct=-12.0,
        memory_price_2027_delta_pct=-24.0,
        memory_price_2028_delta_pct=-32.0,
        power_delay_rate_pct=18.0,
        credit_spread_shock_bp=350,
        paid_util_shift_pct=-11.0,
    ),
}


class CapacityExpansionModel:
    """Computes real vs. nominal CapEx, series bottleneck ceiling, and GW delivery funnel."""

    def __init__(self, baseline: Dict[str, Any]):
        self.data = baseline
        self.years: List[int] = baseline["years"]

    def compute_bom_deflator(self, scenario: ScenarioParams) -> Dict[int, float]:
        """Calculate weighted hardware BOM price index (2024 = 100)."""
        weights = self.data["bom_deflator"]["weights"]
        comp = self.data["bom_deflator"]["component_price_index"]
        if not math.isclose(sum(weights.values()), 1.0, rel_tol=1e-6):
            raise ValueError(f"BOM weights must sum to 1.0, got {sum(weights.values())}")

        deflator: Dict[int, float] = {}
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
            deflator[y] = round(idx, 2)
        return deflator

    def compute_capex_trajectory(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        """Decompose nominal CapEx growth into price inflation vs. real physical volume growth."""
        base_nom = self.data["hyperscaler_capex_usd_bn"]["extended_ai_infra_pool_usd_bn"]["base_nominal"]
        consensus_2027 = self.data["hyperscaler_capex_usd_bn"]["extended_ai_infra_pool_usd_bn"]["sellside_consensus_2027"]
        deflator = self.compute_bom_deflator(scenario)

        nom_by_year: Dict[int, float] = {
            2024: float(base_nom["2024"]),
            2025: float(base_nom["2025"]),
            2026: float(base_nom["2026"]),
        }
        nom_by_year[2027] = round(nom_by_year[2026] * (1.0 + scenario.capex_2027_yoy_pct / 100.0), 1)
        nom_by_year[2028] = round(nom_by_year[2027] * (1.0 + scenario.capex_2028_yoy_pct / 100.0), 1)

        rows: List[Dict[str, Any]] = []
        prev_nom: Optional[float] = None
        prev_real: Optional[float] = None
        for y in self.years:
            nom = nom_by_year[y]
            d = deflator[y]
            real_2024_usd = round(nom / (d / 100.0), 1)
            nom_yoy = None if prev_nom is None else round((nom / prev_nom - 1.0) * 100.0, 1)
            real_yoy = None if prev_real is None else round((real_2024_usd / prev_real - 1.0) * 100.0, 1)
            price_contrib = None if (nom_yoy is None or real_yoy is None) else round(nom_yoy - real_yoy, 1)
            vs_consensus = round((nom / consensus_2027 - 1.0) * 100.0, 1) if y == 2027 else None

            rows.append({
                "year": y,
                "nominal_capex_usd_bn": nom,
                "bom_deflator_idx": d,
                "real_capex_2024usd_bn": real_2024_usd,
                "nominal_yoy_pct": nom_yoy,
                "real_volume_yoy_pct": real_yoy,
                "price_inflation_pp": price_contrib,
                "vs_2027_consensus_pct": vs_consensus,
            })
            prev_nom = nom
            prev_real = real_2024_usd
        return rows

    def compute_series_bottleneck(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        """Solve min-constraint across 5 chip-making links to find binding bottleneck each year."""
        links = self.data["series_bottleneck_supply"]["links"]
        base_demand = self.data["series_bottleneck_supply"]["accelerator_demand_m_units_base"]["total"]
        asic_share = self.data["series_bottleneck_supply"]["accelerator_demand_m_units_base"]["asic_share"]

        # Scale 2027-2028 accelerator demand by real CapEx ratio vs base scenario
        base_traj = {r["year"]: r["real_capex_2024usd_bn"] for r in self.compute_capex_trajectory(PRESET_SCENARIOS["base"])}
        scen_traj = {r["year"]: r["real_capex_2024usd_bn"] for r in self.compute_capex_trajectory(scenario)}

        rows: List[Dict[str, Any]] = []
        for y in self.years:
            ys = str(y)
            link_caps: Dict[str, float] = {}
            for k, info in links.items():
                cap = float(info["equiv_accelerator_m_units"][ys])
                if k == "substrate_and_materials" and y >= 2027 and scenario.substrate_gap_extra_pct > 0:
                    cap *= (1.0 - scenario.substrate_gap_extra_pct / 100.0)
                link_caps[k] = round(cap, 2)

            binding_key = min(link_caps, key=lambda k: link_caps[k])
            effective_supply = link_caps[binding_key]
            second_key = sorted(link_caps.keys(), key=lambda k: link_caps[k])[1]
            second_supply = link_caps[second_key]

            demand_scale = scen_traj[y] / base_traj[y] if y >= 2027 else 1.0
            demand = round(float(base_demand[ys]) * demand_scale, 2)
            balance_m = round(effective_supply - demand, 2)
            supply_demand_ratio = round(effective_supply / demand, 3)

            rows.append({
                "year": y,
                "euv_cap_m": link_caps["euv_lithography"],
                "logic_wafer_cap_m": link_caps["advanced_logic_wafer"],
                "hbm_cap_m": link_caps["hbm_memory_wafer"],
                "cowos_cap_m": link_caps["advanced_packaging_cowos"],
                "substrate_cap_m": link_caps["substrate_and_materials"],
                "effective_supply_m": effective_supply,
                "binding_bottleneck_key": binding_key,
                "binding_bottleneck_cn": links[binding_key]["name_cn"],
                "second_bottleneck_cn": links[second_key]["name_cn"],
                "headroom_to_second_m": round(second_supply - effective_supply, 2),
                "accelerator_demand_m": demand,
                "asic_share_pct": round(float(asic_share[ys]) * 100.0, 1),
                "supply_minus_demand_m": balance_m,
                "supply_demand_ratio": supply_demand_ratio,
            })
        return rows

    def compute_power_funnel(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        """Model Planned -> Under Construction -> Energized -> Paid Effective Load GW."""
        pf = self.data["power_delivery_funnel_gw"]
        chip_ratio = float(pf["chip_power_ratio"])
        rows: List[Dict[str, Any]] = []

        # Base delay rate is 25%; adjust incremental energized additions for 2027-2028
        base_delay = PRESET_SCENARIOS["base"].power_delay_rate_pct
        delay_factor = (100.0 - scenario.power_delay_rate_pct) / (100.0 - base_delay)

        prev_energized = float(pf["energized_base_gw"]["2026"])
        for y in self.years:
            ys = str(y)
            planned = float(pf["planned_cumulative_gw"][ys])
            under_const = float(pf["under_construction_cumulative_gw"][ys])
            if y <= 2026:
                energized = float(pf["energized_base_gw"][ys])
            else:
                base_inc = float(pf["energized_base_gw"][ys]) - float(pf["energized_base_gw"][str(y - 1)])
                # In capex_cut scenario, planned & energized additions also contract
                demand_adj = 0.80 if scenario.capex_2027_yoy_pct < 0 else 1.0
                energized = round(prev_energized + base_inc * delay_factor * demand_adj, 1)
                prev_energized = energized

            chip_it_gw = round(energized * chip_ratio, 1)
            util = max(0.35, min(0.95, float(pf["paid_utilization_base"][ys]) + (scenario.paid_util_shift_pct / 100.0 if y >= 2027 else 0.0)))
            paid_effective_gw = round(energized * util, 1)
            conversion_rate = round(energized / planned * 100.0, 1)

            rows.append({
                "year": y,
                "planned_gw": planned,
                "under_construction_gw": under_const,
                "energized_gw": energized,
                "chip_it_load_gw": chip_it_gw,
                "paid_utilization_pct": round(util * 100.0, 1),
                "paid_effective_gw": paid_effective_gw,
                "planned_to_energized_pct": conversion_rate,
            })
        return rows


class InflectionVerificationModel:
    """Six-dimension falsifiable inflection point verification & sub-sector transmission engine."""

    def __init__(self, baseline: Dict[str, Any]):
        self.data = baseline
        self.indicators: List[Dict[str, Any]] = baseline["inflection_indicators"]
        self.subsectors: List[Dict[str, Any]] = baseline["subsector_transmission"]

    def evaluate_signals(self, scenario: ScenarioParams) -> Dict[str, Any]:
        """Evaluate all 18 indicators under a scenario and classify Path A vs Path B regime."""
        path_a_triggered = 0
        path_a_warning = 0
        path_a_total = 0
        path_b_triggered = 0
        path_b_warning = 0
        path_b_total = 0

        evaluated: List[Dict[str, Any]] = []
        for ind in self.indicators:
            item = dict(ind)
            val = float(ind["current_value"])

            # Apply scenario stress adjustments to forward-looking indicators
            if ind["id"] == "L1_01":
                # Paid utilization drop compresses model revenue/compute ratio
                val = round(val + scenario.paid_util_shift_pct * 0.025, 2)
            elif ind["id"] == "L1_02":
                # Enterprise token spend growth slows under ROI/utilization contraction
                val = round(val + scenario.paid_util_shift_pct * 1.1, 1)
            elif ind["id"] == "L2_01":
                # CapEx cut narrows near-term cash bleed only with a lag; credit/ROI stress widens FCF gap first
                if scenario.credit_spread_shock_bp >= 200:
                    val = round(val - 40.0, 1)
            elif ind["id"] == "L2_03":
                consensus_2027 = self.data["hyperscaler_capex_usd_bn"]["extended_ai_infra_pool_usd_bn"]["sellside_consensus_2027"]
                nom_2026 = float(self.data["hyperscaler_capex_usd_bn"]["extended_ai_infra_pool_usd_bn"]["base_nominal"]["2026"])
                nom_2027 = nom_2026 * (1.0 + scenario.capex_2027_yoy_pct / 100.0)
                val = round((nom_2027 / consensus_2027 - 1.0) * 100.0, 1)
            elif ind["id"] == "L3_01":
                val = round(val + scenario.credit_spread_shock_bp, 1)
            elif ind["id"] == "L3_02":
                # DDTL pricing tracks ~65% of credit spread shock
                val = round(val + (scenario.credit_spread_shock_bp * 0.65) / 100.0, 2)
            elif ind["id"] == "L3_03":
                val = round(val + scenario.credit_spread_shock_bp * 0.35, 1)
            elif ind["id"] == "L4_01":
                val = round(scenario.power_delay_rate_pct, 1)
            elif ind["id"] == "L5_01":
                # Approximate 2027 DRAM pricing signal
                val = round(15.0 + scenario.memory_price_2027_delta_pct, 1) if scenario.name != "base" else val
            elif ind["id"] == "L5_03":
                val = round(val + scenario.substrate_gap_extra_pct, 1)

            direction = ind["direction"]
            warn_t = float(ind["warn_threshold"])
            conf_t = float(ind["confirm_threshold"])

            if direction == "higher_is_worse":
                if val >= conf_t:
                    status = "triggered"
                elif val >= warn_t:
                    status = "warning"
                else:
                    status = "normal"
            else:  # lower_is_worse
                if val <= conf_t:
                    status = "triggered"
                elif val <= warn_t:
                    status = "warning"
                else:
                    status = "normal"

            item["evaluated_value"] = val
            item["evaluated_status"] = status
            evaluated.append(item)

            if ind["path_mapping"] == "Path_A":
                path_a_total += 1
                if status == "triggered":
                    path_a_triggered += 1
                elif status == "warning":
                    path_a_warning += 1
            else:
                path_b_total += 1
                if status == "triggered":
                    path_b_triggered += 1
                elif status == "warning":
                    path_b_warning += 1

        path_a_intensity = round((path_a_triggered * 1.0 + path_a_warning * 0.5) / max(1, path_a_total) * 100.0, 1)
        path_b_intensity = round((path_b_triggered * 1.0 + path_b_warning * 0.5) / max(1, path_b_total) * 100.0, 1)

        if path_b_intensity >= 65.0:
            regime_code = "PATH_B_CONTRACTION"
            regime_cn = "路径B确认：回报与融资审视触发主动削减（硬件景气下行拐点）"
        elif path_a_intensity >= 65.0 and path_b_intensity < 55.0:
            regime_code = "PATH_A_BOTTLENECK_DELAY"
            regime_cn = "路径A主导：电力/载板交付瓶颈致项目后移（高景气延续但节奏错配）"
        elif path_a_intensity >= 50.0 and path_b_intensity >= 45.0:
            regime_code = "DUAL_PRESSURE_TRANSITION"
            regime_cn = "双路径叠加预警：供给瓶颈与融资回报审视并存（景气斜率放缓临界区）"
        else:
            regime_code = "EXPANSION_HEALTHY"
            regime_cn = "高景气扩张延续：供需偏紧且融资传导顺畅"

        return {
            "scenario": scenario.name,
            "scenario_cn": scenario.label_cn,
            "regime_code": regime_code,
            "regime_cn": regime_cn,
            "path_a_summary": {
                "total": path_a_total,
                "triggered": path_a_triggered,
                "warning": path_a_warning,
                "intensity_pct": path_a_intensity,
            },
            "path_b_summary": {
                "total": path_b_total,
                "triggered": path_b_triggered,
                "warning": path_b_warning,
                "intensity_pct": path_b_intensity,
            },
            "indicators": evaluated,
        }

    def compute_subsector_impact(self, scenario: ScenarioParams) -> List[Dict[str, Any]]:
        """Estimate 2027E revenue growth sensitivity vs. consensus across 7 hardware sub-sectors."""
        consensus_growth = 58.0  # FactSet 2027E sell-side consensus
        capex_gap_pp = scenario.capex_2027_yoy_pct - consensus_growth

        results: List[Dict[str, Any]] = []
        for s in self.subsectors:
            elast = float(s["revenue_elasticity_to_capex"])
            est_rev_yoy_2027 = round(scenario.capex_2027_yoy_pct * elast, 1)
            vs_consensus_pp = round(capex_gap_pp * elast, 1)
            results.append({
                "sector": s["sector"],
                "representatives": s["representatives"],
                "gross_margin_2026q3": s["gross_margin_2026q3"],
                "contract_buffer": s["contract_buffer"],
                "lead_months_path_a": s["lead_months_path_a"],
                "lead_months_path_b": s["lead_months_path_b"],
                "revenue_elasticity": elast,
                "est_2027_rev_yoy_pct": est_rev_yoy_2027,
                "vs_consensus_pp": vs_consensus_pp,
                "path_a_impact": s["path_a_impact"],
                "path_b_impact": s["path_b_impact"],
            })
        return results


def run_full_suite(data_path: Path = DEFAULT_DATA_PATH) -> Dict[str, Any]:
    """Run all preset scenarios and compile unified output payload."""
    with open(data_path, "r", encoding="utf-8") as f:
        baseline = json.load(f)

    cap_model = CapacityExpansionModel(baseline)
    inf_model = InflectionVerificationModel(baseline)

    scenarios_out: Dict[str, Any] = {}
    for key, params in PRESET_SCENARIOS.items():
        scenarios_out[key] = {
            "params": params.__dict__,
            "capex_trajectory": cap_model.compute_capex_trajectory(params),
            "series_bottleneck": cap_model.compute_series_bottleneck(params),
            "power_funnel": cap_model.compute_power_funnel(params),
            "inflection_eval": inf_model.evaluate_signals(params),
            "subsector_impact": inf_model.compute_subsector_impact(params),
        }

    return {
        "metadata": baseline["metadata"],
        "four_hyperscalers_nominal": baseline["hyperscaler_capex_usd_bn"]["four_hyperscalers_nominal"],
        "off_balance_sheet_commitments": baseline["hyperscaler_capex_usd_bn"]["off_balance_sheet_commitments_2026q3_usd_bn"],
        "china_supply_chain": baseline["china_supply_chain"],
        "scenarios": scenarios_out,
    }


def export_csv_and_excel(results: Dict[str, Any], out_dir: Path) -> Tuple[Path, List[Path]]:
    """Export structured CSV files and a multi-sheet formatted Excel workbook."""
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_files: List[Path] = []

    def write_csv(filename: str, rows: List[Dict[str, Any]]) -> Path:
        p = out_dir / filename
        if not rows:
            return p
        with open(p, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        csv_files.append(p)
        return p

    base = results["scenarios"]["base"]
    write_csv("01_capex_price_volume_base.csv", base["capex_trajectory"])
    write_csv("02_series_bottleneck_2024_2028.csv", base["series_bottleneck"])
    write_csv("03_power_delivery_funnel_gw.csv", base["power_funnel"])
    write_csv("04_inflection_18_indicators_2026q4.csv", base["inflection_eval"]["indicators"])
    write_csv("05_subsector_transmission_matrix.csv", base["subsector_impact"])

    # Build scenario comparison table
    scen_comp = []
    for skey, sdata in results["scenarios"].items():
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
    write_csv("06_scenario_stress_comparison.csv", scen_comp)

    xlsx_path = out_dir / "AI算力产能扩张与景气拐点验证模型_20261211.xlsx"
    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill, Border, Side

        wb = openpyxl.Workbook()
        # Remove default sheet
        wb.remove(wb.active)

        header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        body_font = Font(name="Calibri", size=10)
        warn_fill = PatternFill(start_color="FFF2CC", end_color="FFF2CC", fill_type="solid")
        trig_fill = PatternFill(start_color="F8CBAD", end_color="F8CBAD", fill_type="solid")
        ok_fill = PatternFill(start_color="E2EFDA", end_color="E2EFDA", fill_type="solid")
        thin = Side(style="thin", color="D9D9D9")
        border = Border(left=thin, right=thin, top=thin, bottom=thin)

        def add_sheet(title: str, rows: List[Dict[str, Any]], status_col: Optional[str] = None) -> None:
            ws = wb.create_sheet(title=title)
            if not rows:
                return
            headers = list(rows[0].keys())
            ws.append(headers)
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = border

            for r_idx, row in enumerate(rows, start=2):
                ws.append([row[h] for h in headers])
                for c_idx, h in enumerate(headers, start=1):
                    cell = ws.cell(row=r_idx, column=c_idx)
                    cell.font = body_font
                    cell.border = border
                    cell.alignment = Alignment(vertical="center", wrap_text=True)
                    if status_col and h == status_col:
                        v = str(row[h])
                        if v == "triggered":
                            cell.fill = trig_fill
                        elif v == "warning":
                            cell.fill = warn_fill
                        elif v == "normal":
                            cell.fill = ok_fill

            ws.freeze_panes = "A2"
            for col in ws.columns:
                max_len = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 12), 42)

        add_sheet("1_情景对比总览", scen_comp)
        add_sheet("2_CapEx价量拆解(基准)", base["capex_trajectory"])
        add_sheet("3_串联瓶颈木桶测算", base["series_bottleneck"])
        add_sheet("4_电力交付漏斗(GW)", base["power_funnel"])
        add_sheet("5_18项景气拐点验证看板", base["inflection_eval"]["indicators"], status_col="evaluated_status")
        add_sheet("6_硬件子环节传导矩阵", base["subsector_impact"])

        # Sheet 7: Four Hyperscalers & Off-balance-sheet commitments
        hyp_rows = []
        for comp, info in results["four_hyperscalers_nominal"].items():
            obs = results["off_balance_sheet_commitments"]["companies"].get(comp, {})
            hyp_rows.append({
                "company": comp,
                "capex_basis": info["basis"],
                "2024_usd_bn": info["values"]["2024"],
                "2025_usd_bn": info["values"]["2025"],
                "2026E_usd_bn": info["values"]["2026"],
                "2027E_usd_bn": info["values"]["2027"],
                "2028E_usd_bn": info["values"]["2028"],
                "off_bs_uncommenced_leases_2026q3": obs.get("uncommenced_leases", ""),
                "off_bs_purchase_construct_2026q3": obs.get("purchase_and_construction", ""),
                "off_bs_total_2026q3": obs.get("total", ""),
                "evidence": info["evidence"],
            })
        ora_obs = results["off_balance_sheet_commitments"]["companies"]["Oracle"]
        hyp_rows.append({
            "company": "Oracle",
            "capex_basis": "单列表外承诺(截至2026-08-31)",
            "2024_usd_bn": "", "2025_usd_bn": "", "2026E_usd_bn": "", "2027E_usd_bn": "", "2028E_usd_bn": "",
            "off_bs_uncommenced_leases_2026q3": ora_obs["uncommenced_leases"],
            "off_bs_purchase_construct_2026q3": ora_obs["purchase_and_construction"],
            "off_bs_total_2026q3": ora_obs["total"],
            "evidence": "10-Q独立重建",
        })
        add_sheet("7_云厂CapEx与表外承诺", hyp_rows)

        # Sheet 8: China Supply Chain Snapshot
        cn = results["china_supply_chain"]
        cn_rows = [
            {"category": "加速卡市场", "metric": "2025年中国AI加速卡出货总量(百万张)", "value": cn["accelerator_market"]["2025_total_shipments_m"], "source": cn["accelerator_market"]["evidence"]},
            {"category": "加速卡市场", "metric": "2025年本土厂商出货占比(%)", "value": cn["accelerator_market"]["2025_domestic_share_pct"], "source": cn["accelerator_market"]["evidence"]},
            {"category": "加速卡市场", "metric": "2026H1英伟达在华份额(%) / 同比(%)", "value": f"{cn['accelerator_market']['2026h1_nvidia_share_pct']}% ({cn['accelerator_market']['2026h1_nvidia_yoy_pct']}%)", "source": cn["accelerator_market"]["evidence"]},
            {"category": "加速卡市场", "metric": "2026H1华为在华份额(%)", "value": cn["accelerator_market"]["2026h1_huawei_share_pct"], "source": cn["accelerator_market"]["evidence"]},
            {"category": "大厂资本开支", "metric": "2026Q3阿里/腾讯/百度合计CapEx(亿元/约亿美元)", "value": f"{cn['big3_capex_2026q3_rmb_bn']['total_rmb_bn']}亿元 (~${cn['big3_capex_2026q3_rmb_bn']['total_usd_bn_approx']}B)", "source": "企业季报披露"},
            {"category": "融资与利用率", "metric": "中国大厂长期人民币债票息 vs 美大厂有效利率(%)", "value": f"{cn['financing_and_utilization']['rmb_bond_coupon_pct']}% vs {cn['financing_and_utilization']['us_hyperscaler_bond_rate_pct']}%", "source": "Rhodium第三方估算"},
            {"category": "融资与利用率", "metric": "2026H1新增智算融资租赁渗透率(%)", "value": cn["financing_and_utilization"]["leasing_penetration_2026h1_pct"], "source": "信通院转述"},
            {"category": "融资与利用率", "metric": "全国智能算力实际利用率(%)", "value": cn["financing_and_utilization"]["national_ai_dc_utilization_pct"], "source": "媒体综合"},
            {"category": "制造供给", "metric": "中芯国际2026Q3产能利用率(%)", "value": cn["financing_and_utilization"]["smic_utilization_2026q3_pct"], "source": "企业披露"},
            {"category": "海外订单链", "metric": "中际旭创2026前三季营收/净利(亿元)", "value": f"{cn['us_capex_export_chain']['innolight_2026_9m_rev_rmb_bn']} / {cn['us_capex_export_chain']['innolight_2026_9m_net_profit_rmb_bn']} (美国客户占57.3%)", "source": "三季报/招股书"},
            {"category": "海外订单链", "metric": "工业富联2026前三季营收/净利(亿元)", "value": f"{cn['us_capex_export_chain']['fii_2026_9m_rev_rmb_bn']} / {cn['us_capex_export_chain']['fii_2026_9m_net_profit_rmb_bn']}", "source": "三季报"},
        ]
        add_sheet("8_中国算力链对照快照", cn_rows)

        wb.save(xlsx_path)
    except ImportError:
        xlsx_path = out_dir / "EXCEL_SKIPPED_NO_OPENPYXL.txt"
        xlsx_path.write_text("openpyxl not installed", encoding="utf-8")

    return xlsx_path, csv_files


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Compute Capacity & Inflection Verification Model")
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--export-dir", type=Path, default=Path(__file__).parent / "outputs")
    parser.add_argument("--export-summary", action="store_true")
    args = parser.parse_args()

    results = run_full_suite(args.data)
    if args.export_summary:
        args.export_dir.mkdir(parents=True, exist_ok=True)
        summary_json = args.export_dir / "model_results_20261211.json"
        summary_json.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        xlsx_path, csv_files = export_csv_and_excel(results, args.export_dir)
        print(f"Exported JSON: {summary_json}")
        print(f"Exported Excel: {xlsx_path}")
        print(f"Exported {len(csv_files)} CSV files in {args.export_dir}")

    # Print concise executive console summary
    for skey, sdata in results["scenarios"].items():
        ie = sdata["inflection_eval"]
        c27 = next(r for r in sdata["capex_trajectory"] if r["year"] == 2027)
        b27 = next(r for r in sdata["series_bottleneck"] if r["year"] == 2027)
        print(
            f"[{skey:12s}] 2027E NomCapEx=${c27['nominal_capex_usd_bn']}B ({c27['nominal_yoy_pct']:+.1f}%), "
            f"RealVol={c27['real_volume_yoy_pct']:+.1f}%, Bottleneck={b27['binding_bottleneck_cn']}, "
            f"PathA={ie['path_a_summary']['intensity_pct']}%, PathB={ie['path_b_summary']['intensity_pct']}% -> {ie['regime_code']}"
        )


if __name__ == "__main__":
    main()
