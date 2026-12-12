"""Unit tests for course_outline full loading and _collect_week_context specials ingestion."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen import gen_issue, gen_special
from scripts.gen.common import check_sources, load_spec, validate_against_schema


class TestCourseOutlineNotTruncated(unittest.TestCase):
    def test_course_outline_spec_contains_module_8_and_appendix_7(self):
        outline = load_spec("course_outline")
        self.assertGreater(len(outline), 10000)
        self.assertIn("模块八", outline)
        self.assertIn("附录七", outline)

    def test_gen_issue_and_gen_special_do_not_truncate_course_outline(self):
        for mod in (gen_issue, gen_special):
            src = Path(mod.__file__).read_text("utf-8")
            with self.subTest(module=mod.__name__):
                self.assertIn('load_spec("course_outline")', src)
                self.assertIsNone(
                    re.search(r'load_spec\(["\']course_outline["\']\)\s*\[', src),
                    f"{mod.__name__} must not slice load_spec('course_outline')",
                )
                self.assertIsNone(
                    re.search(r'course_outline\s*\[', src),
                    f"{mod.__name__} must not slice course_outline",
                )


class TestCollectWeekContextSpecials(unittest.TestCase):
    def test_collect_week_context_includes_recent_specials_for_issue_08(self):
        ctx, dcharts = gen_issue._collect_week_context(dt.date(2026, 12, 12))
        self.assertIn("【本周特别报道", ctx)
        self.assertIn('view: "ai-compute-inflection"', ctx)
        self.assertIn("AI算力产能扩张与硬件景气拐点模型", ctx)
        self.assertIn("openrouter-guide", ctx)
        self.assertIn("remote-access-rule", ctx)
        self.assertIn("ai-consciousness-guide", ctx)
        # Out-of-window November specials must not be included
        self.assertNotIn("supply-chain-split", ctx)
        self.assertNotIn("a-share-china-ai", ctx)
        self.assertGreaterEqual(len(dcharts), 6)

    def test_ai_compute_inflection_special_integrity(self):
        p = REPO_ROOT / "data" / "specials" / "ai-compute-inflection.json"
        self.assertTrue(p.exists())
        doc = json.loads(p.read_text("utf-8"))
        self.assertEqual(validate_against_schema("specials", doc), [])
        self.assertEqual(check_sources(doc.get("sources") or []), [])
        self.assertEqual(doc.get("asOf"), "2026年12月12日")
        self.assertEqual(doc.get("tracker"), "watch-ai-capex")

        headings = {b["text"] for b in doc["body"] if isinstance(b, dict) and b.get("t") == "h"}
        figures = doc.get("figures") or []
        self.assertEqual(len(figures), 3)
        for fig in figures:
            self.assertIn(fig["after"], headings)
            blob_id = fig["url"].removeprefix("/_blob/")
            blob_file = REPO_ROOT / "assets" / "blob" / f"{blob_id}.svg"
            self.assertTrue(blob_file.exists(), f"Missing SVG blob {blob_file}")


if __name__ == "__main__":
    unittest.main()
