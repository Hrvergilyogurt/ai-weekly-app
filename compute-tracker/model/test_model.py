#!/usr/bin/env python3
"""Zero-dependency unittest suite for AI Compute Tracker v2."""
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ai_compute_model import (
    DEFAULT_DATA_PATH,
    DEFAULT_SNAPSHOTS_DIR,
    PRESET_SCENARIOS,
    CapacityExpansionModel,
    compute_wow_diff,
    run_full_suite,
)

VALID_RUNGS = {"规划", "送样认证", "正式订单", "实际出货验收", "收入毛利现金流"}
VALID_HYP_STATUS = {"维持", "增强", "削弱", "修订"}


class TestComputeModelV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = json.loads(DEFAULT_DATA_PATH.read_text("utf-8"))
        cls.curr = run_full_suite(DEFAULT_DATA_PATH)
        cls.snap11 = run_full_suite(DEFAULT_SNAPSHOTS_DIR / "2026-12-11.json")
        cls.snap25 = run_full_suite(DEFAULT_SNAPSHOTS_DIR / "2026-12-25.json")
        curr_date = cls.curr["metadata"]["as_of_date"]
        earlier = sorted(p for p in DEFAULT_SNAPSHOTS_DIR.glob("*.json") if p.stem < curr_date)
        cls.prev = run_full_suite(earlier[-1])

    def test_bom_weights_and_deflator_identity(self):
        weights = self.baseline["bom_deflator"]["weights"]
        self.assertTrue(math.isclose(sum(weights.values()), 1.0, rel_tol=1e-6))
        d = CapacityExpansionModel(self.baseline).compute_bom_deflator(PRESET_SCENARIOS["base"])
        self.assertTrue(math.isclose(d[2024], 100.0, rel_tol=1e-6))
        self.assertGreater(d[2026], d[2025] + 10.0)

    def test_nominal_vs_real_capex_separation(self):
        traj = self.curr["scenarios"]["base"]["capex_trajectory"]
        r26 = next(r for r in traj if r["year"] == 2026)
        self.assertLess(r26["real_volume_yoy_pct"], r26["nominal_yoy_pct"])
        self.assertGreater(r26["price_volume_gap_pp"], 10.0)

    def test_series_bottleneck_min_constraint_and_rotation(self):
        rows = self.curr["scenarios"]["base"]["series_bottleneck"]
        for r in rows:
            caps = [v for k, v in r.items() if k.startswith("cap_")]
            self.assertTrue(math.isclose(r["effective_ceiling_m_units"], min(caps), rel_tol=1e-6))
        keys = [r["binding_bottleneck_key"] for r in rows]
        self.assertGreaterEqual(len(set(keys)), 2)

    def test_power_funnel_monotonicity(self):
        for sk in ("base", "path_a", "path_b"):
            rows = self.curr["scenarios"][sk]["power_funnel"]
            for r in rows:
                self.assertGreaterEqual(r["planned_gw"], r["under_construction_gw"])
                self.assertGreaterEqual(r["under_construction_gw"], r["energized_gw"])
                self.assertGreaterEqual(r["energized_gw"], r["paid_effective_gw"])
                self.assertGreaterEqual(r["paid_effective_gw"], r["chip_it_effective_gw"])

    def test_inflection_regime_separation_path_a_vs_path_b(self):
        pa = self.curr["scenarios"]["path_a"]["inflection_eval"]
        pb = self.curr["scenarios"]["path_b"]["inflection_eval"]
        self.assertGreater(pa["path_a_summary"]["intensity_pct"], 70.0)
        self.assertGreater(pb["path_b_summary"]["intensity_pct"], 60.0)
        self.assertNotEqual(pa["regime_cn"], pb["regime_cn"])

    def test_off_balance_sheet_commitments_sum_integrity(self):
        obs = self.curr["off_balance_sheet_commitments"]
        self.assertTrue(math.isclose(obs["computed_total_usd_bn"], 3199.85, abs_tol=0.05))

    def test_wow_diff_calculation(self):
        # Historical baseline migration check (18 -> 20 indicators, Validation separated)
        wow_hist = compute_wow_diff(self.snap11, self.snap25)
        self.assertEqual(wow_hist["prev_date"], "2026-12-11")
        self.assertEqual(wow_hist["curr_date"], "2026-12-25")
        new_ids = {c["id"] for c in wow_hist["changed_indicators"] if c["change_type"] == "NEW"}
        self.assertEqual(new_ids, {"L4_04", "L4_05"})
        # Current rolling WoW diff check
        wow = compute_wow_diff(self.prev, self.curr)
        self.assertLess(wow["prev_date"], wow["curr_date"])
        self.assertGreaterEqual(len(wow["changed_indicators"]), 1)
        pa_tot = self.curr["scenarios"]["base"]["inflection_eval"]["path_a_summary"]["total"]
        pb_tot = self.curr["scenarios"]["base"]["inflection_eval"]["path_b_summary"]["total"]
        self.assertEqual((pa_tot, pb_tot), (5, 13))

    def test_hypothesis_ledger_and_evidence_ladder_schema(self):
        ledger = self.curr["hypothesis_ledger"]
        self.assertEqual(len(ledger), 8)
        ids = [h["id"] for h in ledger]
        self.assertEqual(ids, [f"H0{i}" for i in range(1, 9)])
        for h in ledger:
            self.assertIn(h["evidence_rung"], VALID_RUNGS)
            self.assertIn(h["status"], VALID_HYP_STATUS)
            self.assertTrue(h["next_check_date"].startswith("2027-"))
            self.assertGreaterEqual(len(h["sources"]), 1)
            for s in h["sources"]:
                self.assertTrue(s["url"].startswith("https://"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
