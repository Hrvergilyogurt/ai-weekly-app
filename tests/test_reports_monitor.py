"""Unit tests for CB Insights & PitchBook report monitor, library renderer, TOPIC_POOL sync, and upstream hooks."""
from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

# gen_unicorns imports openpyxl at module top-level; stub it if absent in offline test env
if "openpyxl" not in sys.modules:
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        stub = types.ModuleType("openpyxl")
        styles = types.ModuleType("openpyxl.styles")
        styles.Alignment = object
        styles.Font = object
        styles.PatternFill = object
        stub.styles = styles
        sys.modules["openpyxl"] = stub
        sys.modules["openpyxl.styles"] = styles

from scripts.gen import gen_plan, gen_reports, gen_unicorns, gen_watch
from scripts.gen.common import check_sources, validate_against_schema
from scripts.gen.render.research_library import render_research_library


def _sample_report(**overrides):
    base = {
        "source": "CB Insights",
        "title": "State of AI Q4'26",
        "title_cn": "2026Q4 AI 态势：融资与独角兽季度盘点",
        "published_date": "2026-12-20",
        "report_type": "季度/年度旗舰",
        "categories": ["AI产业生态", "AI独角兽"],
        "url": "https://www.cbinsights.com/research/report/ai-trends-q4-2026/",
        "access_tier": "公开摘要",
        "evidence_level": "第三方估算",
        "summary": "本季度报告基于公开交易数据库统计全球私营人工智能公司的融资额、交易笔数、巨额轮占比与新晋独角兽名单，重点观察资金集中度与并购退出节奏变化。",
        "key_metrics": [
            {"metric": "全球 AI 融资额", "value": "$110B", "scope": "公开摘要", "period": "2026Q4"}
        ],
        "unicorns_mentioned": ["Databricks", "Anthropic"],
        "course_modules": ["课程模块四 · 4.12"],
        "editorial_score": 5,
        "proposed_angle": "对比季度环比变化与巨额轮集中度。",
    }
    base.update(overrides)
    return base


class TestUrlAndValidationGates(unittest.TestCase):
    def test_normalize_report_url_strips_tracking_and_upgrades_https(self):
        u = "http://www.cbinsights.com/research/report/ai-trends-q3-2026/?utm_source=x&fbclid=y&keep=1"
        norm = gen_reports.normalize_report_url(u)
        self.assertEqual(norm, "https://www.cbinsights.com/research/report/ai-trends-q3-2026?keep=1")
        # Trailing slash removed on path without query
        self.assertEqual(
            gen_reports.normalize_report_url("https://pitchbook.com/news/reports/q3-2026-ai-report/"),
            "https://pitchbook.com/news/reports/q3-2026-ai-report",
        )

    def test_is_valid_report_url_blocks_bad_links(self):
        bad_cases = [
            ("https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc", "CB Insights"),
            ("https://bit.ly/12345", "PitchBook"),
            ("https://drive.google.com/file/d/abc/view", "CB Insights"),
            ("https://www.cbinsights.com/research/", "CB Insights"),
            ("https://www.cbinsights.com/research/report/", "CB Insights"),
            ("https://pitchbook.com/news/reports/", "PitchBook"),
            ("https://pitchbook.com/news/reports/technology-software/artificial-intelligence", "PitchBook"),
            ("https://example.com/research/report/fake", "CB Insights"),
            ("https://www.cbinsights.com/research/report/ai-trends-q3-2026/", "PitchBook"),
        ]
        for url, src in bad_cases:
            with self.subTest(url=url, src=src):
                ok, _ = gen_reports.is_valid_report_url(url, src)
                self.assertFalse(ok)

        ok1, _ = gen_reports.is_valid_report_url("https://www.cbinsights.com/research/report/ai-trends-q3-2026/", "CB Insights")
        ok2, _ = gen_reports.is_valid_report_url("https://pitchbook.com/news/reports/q3-2026-ai-report-fundraising", "PitchBook")
        self.assertTrue(ok1)
        self.assertTrue(ok2)

    def test_validate_and_filter_candidates_dedup_future_buzzword_and_allowlist(self):
        run_day = dt.date(2026, 12, 26)
        existing = [
            {
                "id": "cbi-2026-10-08-state-of-ai-q3-2026",
                "source": "CB Insights",
                "title": "State of AI Q3'26",
                "url": "https://www.cbinsights.com/research/report/ai-trends-q3-2026/",
            }
        ]
        allowed = {
            "https://www.cbinsights.com/research/report/ai-trends-q4-2026/",
            "https://www.cbinsights.com/research/report/ai-trends-q3-2026/",
            "https://www.cbinsights.com/research/report/future-report/",
            "https://www.cbinsights.com/research/report/buzz-report/",
        }
        candidates = [
            _sample_report(),  # valid
            _sample_report(title="State of AI Q4'26 Copy", url="https://www.cbinsights.com/research/report/ai-trends-q4-2026"),  # dup URL
            _sample_report(title="State of AI Q3'26", url="https://www.cbinsights.com/research/report/ai-trends-q3-2026/"),  # dup existing
            _sample_report(title="Future AI Report", url="https://www.cbinsights.com/research/report/future-report/", published_date="2026-12-27"),  # future
            _sample_report(title="Buzz AI Report", url="https://www.cbinsights.com/research/report/buzz-report/", title_cn="重磅来袭：全面爆发的AI报告"),  # buzzword
            _sample_report(title="Unlisted URL Report", url="https://www.cbinsights.com/research/report/not-in-search/"),  # not in allowlist
        ]
        accepted, rejected = gen_reports.validate_and_filter_candidates(candidates, allowed, existing, run_day)
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["title"], "State of AI Q4'26")
        self.assertEqual(accepted[0]["topic_status"], "未入池")
        self.assertEqual(len(rejected), 5)


class TestTopicPoolAndRenderers(unittest.TestCase):
    def test_append_to_topic_pool_increments_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            pool_path = Path(td) / "TOPIC_POOL.md"
            pool_path.write_text("# 选题池\n\n## 23. 《现有选题》\n\n- 状态：active\n", encoding="utf-8")
            doc = {
                "reports": [
                    {
                        **_sample_report(),
                        "id": "cbi-2026-12-20-state-of-ai-q4-26",
                        "discovered_date": "2026-12-26",
                        "topic_status": "未入池",
                    }
                ]
            }
            added1 = gen_reports.append_to_topic_pool(doc, pool_path, dt.date(2026, 12, 26))
            self.assertEqual(len(added1), 1)
            self.assertEqual(doc["reports"][0]["topic_pool_id"], "#24")
            self.assertEqual(doc["reports"][0]["topic_status"], "已入选题池")
            md = pool_path.read_text("utf-8")
            self.assertIn("## 24. 《2026Q4 AI 态势：融资与独角兽季度盘点》", md)

            # Second run must not duplicate
            added2 = gen_reports.append_to_topic_pool(doc, pool_path, dt.date(2026, 12, 26))
            self.assertEqual(added2, [])
            self.assertEqual(pool_path.read_text("utf-8").count("## 24."), 1)

    def test_render_research_library_escapes_script_injection(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "index.html"
            sample_doc = {
                "title": "测试库",
                "asOf": "2026-12-26",
                "updatedAt": "2026-12-26T00:00:00+08:00",
                "note": "备注",
                "reports": [
                    {
                        **_sample_report(summary="包含 </script><!-- dangerous --> 字符串的摘要用于测试安全转义机制是否正常生效。"),
                        "id": "cbi-2026-12-20-xss-test",
                        "discovered_date": "2026-12-26",
                        "topic_status": "仅存档",
                    }
                ],
            }
            render_research_library(out_path=out, data=sample_doc)
            html = out.read_text("utf-8")
            self.assertIn("<\\/script>", html)
            self.assertIn("<\\!-- dangerous -->", html)
            self.assertNotIn("包含 </script>", html)


class TestUpstreamIntegrationsAndLiveArtifacts(unittest.TestCase):
    def test_watch_vc_reports_is_weekly_managed(self):
        self.assertIn("watch-vc-reports", gen_watch.WEEKLY_MANAGED_WATCHES)

    def test_gen_plan_signal_7_includes_reports(self):
        ctx, _ = gen_plan._collect_monday_signals(dt.date(2026, 12, 28), dt.date(2027, 1, 2))
        self.assertIn("【信号7：CB Insights / PitchBook 最新机构研报", ctx)
        self.assertTrue("CB Insights" in ctx and "PitchBook" in ctx)

    def test_gen_unicorns_report_hints_returns_clues(self):
        hints = gen_unicorns._collect_recent_report_unicorn_hints(dt.date(2026, 12, 26))
        self.assertIn("PitchBook", hints)
        self.assertIn("Databricks", hints)

    def test_live_artifacts_integrity(self):
        rep_path = REPO_ROOT / "data" / "reports" / "cb_pitchbook.json"
        watch_path = REPO_ROOT / "data" / "sitedata" / "watch-vc-reports.json"
        sp_path = REPO_ROOT / "data" / "specials" / "vc-ai-reports-tracker.json"
        html_path = REPO_ROOT / "docs" / "research-library" / "index.html"

        for p in (rep_path, watch_path, sp_path, html_path):
            self.assertTrue(p.exists(), f"Missing artifact: {p}")

        rep_doc = json.loads(rep_path.read_text("utf-8"))
        self.assertEqual(validate_against_schema("reports", rep_doc), [])
        self.assertGreaterEqual(len(rep_doc["reports"]), 15)

        watch_doc = json.loads(watch_path.read_text("utf-8"))
        self.assertEqual(validate_against_schema("sitedata", watch_doc), [])
        for it in watch_doc["items"]:
            self.assertLessEqual(len(it["statusLabel"]), 20)
            self.assertEqual(check_sources(it["sources"], require_https=True), [])

        sp_doc = json.loads(sp_path.read_text("utf-8"))
        self.assertEqual(validate_against_schema("specials", sp_doc), [])
        self.assertEqual(sp_doc.get("tracker"), "watch-vc-reports")
        self.assertEqual(check_sources(sp_doc["sources"], require_https=True), [])
        for blk in sp_doc["body"]:
            if isinstance(blk, dict) and blk.get("t") == "p":
                self.assertNotIn("`", blk.get("text", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
