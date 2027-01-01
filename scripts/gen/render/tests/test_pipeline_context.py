"""Unit tests for course_outline full loading and _collect_week_context specials ingestion."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen import gen_issue, gen_special
from scripts.gen.common import DATA_DIR, check_sources, load_spec, validate_against_schema


class TestIssue11PlatformSources(unittest.TestCase):
    def test_corrections_batch_receives_approved_copy_and_sources(self):
        from scripts.gen import issue11_review as review
        plan = json.loads((DATA_DIR / "plans" / (review.DAY + ".json")).read_text("utf-8"))
        platform = review.read_checks()["platform"]
        column = plan["columns"][27]
        self.assertEqual(column["section"], "本周辟误")
        urls = {s["url"] for s in column["sources"]}
        self.assertIn(platform["evidence"][0]["url"], urls)
        with mock.patch.object(gen_issue, "generate_json", return_value={"articles": []}) as generate, \
             mock.patch.object(gen_issue, "research_with_search", side_effect=AssertionError("offline")):
            gen_issue._write_one_batch(
                0, "本周辟误", [("本周辟误", "更正与核对")], no=11, theme=plan["theme"],
                asof="2027-01-01", date_label=review.DAY, friday_iso="2027-01-01",
                week_ctx="", plan_research_text="", base_sources=[], week_dcharts=[],
                editorial_plan=plan, course_outline="", issue_spec="", do_batch_search=False)
        prompt = generate.call_args.args[0]
        for value in (platform["wording"], platform["approvedHeading"], platform["evidence"][0]["url"],
                      "2,470万美元", "3,200万美元", "2,000万美元", "36个月",
                      "receives-court-approval-for-sales-to-smirks-and-pangs-and-disney/",
                      "portal.ct.gov/ag/", ".pdf#page=66", ".pdf#page=122"):
            self.assertIn(value, prompt)
        for stale in ("交割须另证", "截稿时尚未取得平台交割完成公告", "查Doc 405后续"):
            self.assertNotIn(stale, prompt)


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


class TestParseSpecialDates(unittest.TestCase):
    def test_non_dict_inputs_return_empty_list(self):
        for bad in ([], ["a"], None, "2026-12-12", 12345):
            with self.subTest(bad=bad):
                self.assertEqual(gen_issue._parse_special_dates(bad), [])

    def test_malformed_dates_ignored(self):
        doc = {
            "day": "2026-13-45",
            "date": "not-a-date",
            "asOf": "2026年2月30日",
            "updatedAt": "2026-12",
        }
        self.assertEqual(gen_issue._parse_special_dates(doc), [])

    def test_iso_and_cn_asof_parsing(self):
        self.assertEqual(
            gen_issue._parse_special_dates({"asOf": "2026-12-05"}),
            [dt.date(2026, 12, 5)],
        )
        self.assertEqual(
            gen_issue._parse_special_dates({"asOf": "2026年12月5日"}),
            [dt.date(2026, 12, 5)],
        )

    def test_updated_at_fallback_only_when_primary_dates_missing(self):
        # Fallback when day/date/asOf are absent
        self.assertEqual(
            gen_issue._parse_special_dates({"updatedAt": "2026-12-11T09:00:00+08:00"}),
            [dt.date(2026, 12, 11)],
        )
        # Ignored when day/asOf already provide publication dates from an older month
        old_doc = {
            "day": "2026-10-15",
            "asOf": "2026年10月15日",
            "updatedAt": "2026-12-11T09:00:00+08:00",
        }
        parsed = gen_issue._parse_special_dates(old_doc)
        self.assertEqual(parsed, [dt.date(2026, 10, 15), dt.date(2026, 10, 15)])
        self.assertNotIn(dt.date(2026, 12, 11), parsed)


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

    def test_saturday_special_not_double_counted_next_week(self):
        ctx_next, _ = gen_issue._collect_week_context(dt.date(2026, 12, 19))
        self.assertNotIn('view: "ai-compute-inflection"', ctx_next)

    def test_collect_week_context_survives_malformed_special_json_types(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            for sub in ("briefs", "dcharts", "weekly"):
                (td_path / sub).mkdir()
            sp_dir = td_path / "specials"
            sp_dir.mkdir()
            (sp_dir / "bad-list.json").write_text('["not", "a", "dict"]', encoding="utf-8")
            (sp_dir / "weird-types.json").write_text(
                json.dumps(
                    {
                        "day": "2026-12-11",
                        "title": 999,
                        "module": None,
                        "deck": 12345,
                        "body": "not-a-list",
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(gen_issue, "DATA_DIR", td_path):
                ctx, _ = gen_issue._collect_week_context(dt.date(2026, 12, 12))
            self.assertIn('slug="weird-types"', ctx)
            self.assertIn("摘要：12345", ctx)

    def test_realistic_weekly_context_not_truncated_in_prompts_and_dchart_note(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            for sub in ("briefs", "dcharts", "specials"):
                (td_path / sub).symlink_to(DATA_DIR / sub)
            (td_path / "weekly").mkdir()
            (td_path / "weekly" / "2026-12-12.json").write_text(
                (DATA_DIR / "weekly" / "2026-12-05.json").read_text("utf-8"),
                encoding="utf-8",
            )
            (td_path / "issues").mkdir()

            captured_research: list[str] = []
            captured_json_prompts: list[str] = []

            def fake_research(prompt: str, **kwargs):
                captured_research.append(prompt)
                return SimpleNamespace(text="模拟补充调研摘要", sources=[])

            def fake_generate_json(prompt: str, **kwargs):
                captured_json_prompts.append(prompt)
                if len(captured_json_prompts) == 1:
                    return {
                        "theme": "测试主题",
                        "front": {"title": "卷首语", "byline": "编者", "paras": ["测试"], "figures": []},
                    }
                return {"articles": []}

            with (
                mock.patch.object(gen_issue, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "research_with_search", side_effect=fake_research),
                mock.patch.object(gen_issue, "generate_json", side_effect=fake_generate_json),
            ):
                gen_issue.generate_issue("2026-12-12", dry_run=True, skip_pdf=True)

            self.assertEqual(len(captured_research), 1)
            self.assertEqual(len(captured_json_prompts), 1 + len(gen_issue.ARTICLE_BATCHES))

            all_prompts = captured_research + captured_json_prompts
            for idx, prompt in enumerate(all_prompts):
                with self.subTest(prompt_index=idx):
                    for slug in (
                        "ai-compute-inflection",
                        "openrouter-guide",
                        "remote-access-rule",
                        "ai-consciousness-guide",
                    ):
                        self.assertIn(f'view: "{slug}"', prompt)
                    briefs_pos = prompt.find("【本周每日简报】")
                    self.assertNotEqual(briefs_pos, -1)
                    self.assertIn("[2026-12-11]", prompt[briefs_pos:])
                    self.assertIn("【本周每日图表", prompt)

            # Concurrent batches can finish in any order.
            chart_prompts = [p for p in captured_json_prompts[1:] if "本周已生成的每日图表" in p]
            self.assertEqual(len(chart_prompts), 1)
            note = chart_prompts[0].split("本周已生成的每日图表", 1)[1]
            dchart_note_section, separator, _ = note.partition("【周刊规范摘录】")
            self.assertTrue(separator)
            self.assertIn("2026-12-10", dchart_note_section)
            self.assertIn("2026-12-11", dchart_note_section)

    def test_ai_compute_inflection_special_integrity(self):
        p = REPO_ROOT / "data" / "specials" / "ai-compute-inflection.json"
        self.assertTrue(p.exists())
        doc = json.loads(p.read_text("utf-8"))
        self.assertEqual(validate_against_schema("specials", doc), [])
        self.assertEqual(check_sources(doc.get("sources") or []), [])
        self.assertRegex(doc.get("asOf", ""), r"^202[6-9]年\d{1,2}月\d{1,2}日$")
        self.assertEqual(doc.get("tracker"), "watch-compute-supply")

        for blk in doc["body"]:
            if isinstance(blk, dict) and blk.get("t") == "p":
                self.assertNotIn("`", blk.get("text", ""), "Body prose must not contain literal markdown backticks")

        headings = {b["text"] for b in doc["body"] if isinstance(b, dict) and b.get("t") == "h"}
        figures = doc.get("figures") or []
        self.assertEqual(len(figures), 3)
        for fig in figures:
            self.assertIn(fig["after"], headings)
            blob_id = fig["url"].removeprefix("/_blob/")
            blob_file = REPO_ROOT / "assets" / "blob" / f"{blob_id}.svg"
            self.assertTrue(blob_file.exists(), f"Missing SVG blob {blob_file}")

    def test_generate_cover_svg_unpacks_sanitize_svg_tuple(self):
        sample_svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 800" width="1200" height="800">'
            '<rect width="1200" height="800" fill="#f6f8f6"/>'
            '<circle cx="600" cy="400" r="120" fill="#b0381f"/>'
            "</svg>"
        )
        captured: dict[str, bytes] = {}

        def fake_store_blob(data: bytes, ext: str):
            captured["data"] = data
            return "deadbeef000000000000000000000000", "/_blob/deadbeef000000000000000000000000"

        with (
            mock.patch.object(gen_issue, "generate_text", return_value=sample_svg),
            mock.patch.object(gen_issue, "store_blob", side_effect=fake_store_blob),
        ):
            blob_id, blob_url, alt = gen_issue._generate_cover_svg("算力拐点", "名义开支与物理交付")
        self.assertEqual(blob_id, "deadbeef000000000000000000000000")
        self.assertEqual(blob_url, "/_blob/deadbeef000000000000000000000000")
        self.assertIn("名义开支与物理交付", alt)
        self.assertIsInstance(captured["data"], bytes)
        self.assertIn(b"<svg", captured["data"])

    def test_sanitize_article_normalizes_related_items(self):
        art = {
            "section": "封面故事",
            "column": "封面",
            "title": "算力拐点",
            "deck": "导语",
            "body": [{"t": "p", "text": "正文"}],
            "related": [
                {"title": "AI算力产能与景气拐点模型", "view": "ai-compute-inflection"},
                {"label": "OpenRouter 解析", "view": "openrouter-guide", "anchor": "sec-1"},
                {"label": "非法锚点", "view": "remote-access-rule", "anchor": "BAD ANCHOR!"},
                {"title": "缺少view应丢弃"},
                {"label": "第五条应截断", "view": "extra-5"},
            ],
        }
        cleaned = gen_issue._sanitize_article(art, 1, 8)
        self.assertEqual(
            cleaned["related"],
            [
                {"view": "ai-compute-inflection", "label": "AI算力产能与景气拐点模型"},
                {"view": "openrouter-guide", "label": "OpenRouter 解析", "anchor": "sec-1"},
                {"view": "remote-access-rule", "label": "非法锚点"},
            ],
        )

    def test_sanitize_article_filters_blob_source_urls_and_falls_back(self):
        art = {
            "section": "封面故事",
            "column": "封面",
            "title": "算力拐点",
            "deck": "导语",
            "body": [{"t": "p", "text": "正文"}],
            "sources": [
                {"label": "图表 blob", "url": "/_blob/6728a1d7d9fd8b12a0c6418d403698a6", "level": "第三方可核实"},
                {"label": "坏协议", "url": "javascript:alert(1)", "level": "媒体转述"},
            ],
        }
        fallback = [{"label": "SEC 10-Q", "url": "https://www.sec.gov/example", "level": "企业披露"}]
        cleaned = gen_issue._sanitize_article(art, 1, 8, fallback_sources=fallback)
        self.assertEqual(cleaned["sources"], fallback)

    def test_load_domestic_summary_contains_13_segments_and_no_internal_filenames(self):
        from scripts.gen.gen_domestic import load_domestic_summary
        summary = load_domestic_summary(REPO_ROOT / "data", max_events=6)
        self.assertIn("中国 AI 国产替代进度单一事实源", summary)
        current = json.loads((REPO_ROOT / "data/sitedata/domestic.json").read_text("utf-8"))
        self.assertRegex(current["asOf"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn(f"截至 {current['asOf']}", summary)
        self.assertNotIn("domestic.json", summary)
        for seg_id in (
            "ai-chips", "dram-hbm", "nand-ssd", "foundry-advanced",
            "equipment", "eda-ip", "materials", "advanced-packaging",
            "optical", "servers", "software-stack", "llm", "compute-services",
        ):
            self.assertIn(f"[{seg_id}]", summary)

    def test_gen_domestic_incremental_update_clamps_scores_and_validates_schema(self):
        from scripts.gen import gen_domestic
        base_doc = json.loads((REPO_ROOT / "data" / "sitedata" / "domestic.json").read_text("utf-8"))
        patch = {
            "has_updates": True,
            "changelog_entry": "测试增量巡检",
            "new_events": [
                {
                    "date": "2026-12-31",
                    "segment": "dram-hbm",
                    "text": "测试新增 HBM3E 良率爬坡事件，仅用于单测验证护栏。",
                    "src": {
                        "label": "测试机构：HBM3E 报告（2026-12-31）",
                        "url": "https://example.com/hbm3e-test-report",
                        "level": "第三方估算",
                    },
                },
                {
                    "date": "2026-12-31",
                    "segment": "invalid-seg",
                    "text": "非法环节应被丢弃。",
                    "src": {"label": "x", "url": "https://example.com/x", "level": "媒体转述"},
                },
            ],
            "segment_updates": [
                {
                    "id": "dram-hbm",
                    "stage": "全球领先",  # 距「起步」3 档，应被钳位至「替代中」
                    "scores": {"share": 5, "gap": 1},  # 2->5 钳位至 3；2->1 允许
                    "new_indicators": [
                        {
                            "name": "测试 HBM3E 指标",
                            "value": "良率测试值（单测）",
                            "date": "2026-12",
                            "src": {
                                "label": "测试来源（2026-12-31）",
                                "url": "https://example.com/hbm3e-ind",
                                "level": "媒体转述",
                            },
                        }
                    ],
                }
            ],
        }
        updated, changed = gen_domestic._apply_patch(base_doc, patch, "2026-12-31")
        self.assertTrue(changed)
        self.assertEqual(updated["asOf"], "2026-12-31")
        self.assertEqual(updated["events"][0]["date"], "2026-12-31")
        self.assertEqual(updated["events"][0]["segment"], "dram-hbm")
        dh = next(s for s in updated["segments"] if s["id"] == "dram-hbm")
        self.assertEqual(dh["stage"], "替代中")
        self.assertEqual(dh["scores"]["share"], 3)
        self.assertEqual(dh["scores"]["gap"], 1)
        self.assertEqual(dh["indicators"][0]["name"], "测试 HBM3E 指标")
        self.assertEqual(validate_against_schema("sitedata", updated), [])

    def test_plan_weekly_and_issue_inject_domestic_ssot(self):
        import datetime as dt
        import shutil
        from scripts.gen import gen_plan, gen_weekly
        signals_text, _ = gen_plan._collect_monday_signals(dt.date(2026, 12, 28), dt.date(2027, 1, 2))
        self.assertIn("信号5B：中国 AI 国产替代进度", signals_text)
        self.assertIn("[ai-chips]", signals_text)

        captured_prompts: list[str] = []
        fake_res = SimpleNamespace(text="调研", sources=[])

        def _cap_research(prompt, **kwargs):
            captured_prompts.append(prompt)
            return fake_res

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "weekly").mkdir()
            (td_path / "briefs").mkdir()
            with (
                mock.patch.object(gen_weekly, "DATA_DIR", td_path),
                mock.patch("scripts.gen.gen_domestic.DATA_DIR", td_path),
                mock.patch.object(gen_weekly, "research_with_search", side_effect=_cap_research),
                mock.patch.object(gen_weekly, "generate_json", side_effect=RuntimeError("stop-after-research")),
            ):
                (td_path / "sitedata").mkdir()
                shutil.copy2(REPO_ROOT / "data" / "sitedata" / "domestic.json", td_path / "sitedata" / "domestic.json")
                with self.assertRaisesRegex(RuntimeError, "stop-after-research"):
                    gen_weekly.generate_weekly("2027-01-02", dry_run=True)
        self.assertIn("中国 AI 国产替代进度单一事实源", captured_prompts[0])
        self.assertIn("中国 AI 产业链", captured_prompts[0])


if __name__ == "__main__":
    unittest.main()
