"""Unit tests for M3 deterministic citation, figure, text hygiene, and full-spec guards."""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen import gen_issue
from scripts.gen.common import EDITORIAL_SYSTEM_PROMPT, load_spec


def _base_doc(day: str = "2026-12-12") -> dict:
    return {
        "no": 8,
        "day": day,
        "dateLabel": "2026年12月12日",
        "asOf": "2026年12月11日（美股为美东12月11日收盘）",
        "front": {
            "title": "算力账本",
            "byline": "主编",
            "paras": ["本期聚焦资本开支与现金流。"],
            "figures": [
                {
                    "value": "1,325",
                    "unit": "亿美元",
                    "text": "在手收入",
                    "src": {
                        "label": "CoreWeave：2026Q3 财报（2026-11-10）",
                        "url": "https://investors.coreweave.com/news/q3-2026",
                        "level": "企业披露",
                    },
                }
            ],
        },
        "articles": [
            {
                "id": "n08-01",
                "section": "封面故事",
                "column": "封面",
                "title": "从两张图看算力账本",
                "deck": "导语：资本开支增至 4.5 倍（增幅 350%），符合行业标准。",
                "body": [
                    {"t": "h", "text": "核心数据"},
                    {"t": "p", "text": "一切符合标准口径。"},
                ],
                "figures": [
                    {"title": "图一", "caption": "柱状图", "url": "/_blob/testfig1", "after": "核心数据"},
                    {"title": "图二", "caption": "折线图", "url": "/_blob/testfig2", "after": "核心数据"},
                ],
                "related": [{"view": "ai-compute-inflection", "label": "算力拐点模型"}],
                "sources": [
                    {
                        "label": "SEC：Nvidia FY27 Q3 10-Q（2026-11-19）",
                        "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025-10q.htm",
                        "level": "企业披露",
                    }
                ],
            }
        ],
    }


class TestSpecAndPromptHardening(unittest.TestCase):
    def test_issue_spec_not_truncated_in_gen_issue(self):
        src = Path(gen_issue.__file__).read_text("utf-8")
        self.assertIn('load_spec("issue")', src)
        self.assertIsNone(
            re.search(r'load_spec\(["\']issue["\']\)\s*\[', src),
            "gen_issue.py must not slice load_spec('issue')",
        )
        self.assertIsNone(
            re.search(r"\bissue_spec\s*\[", src),
            "gen_issue.py must not slice issue_spec when injecting into prompts",
        )

    def test_issue_spec_and_prompt_include_audit_rules(self):
        spec = load_spec("issue")
        self.assertGreater(len(spec), 3000)
        self.assertIn("硬核证据、引文与防错红线", spec)
        self.assertIn("vertexaisearch.cloud.google.com", spec)
        self.assertIn("vertexaisearch.cloud.google.com", EDITORIAL_SYSTEM_PROMPT)
        self.assertIn("1,325 亿美元", EDITORIAL_SYSTEM_PROMPT)


class TestCitationIntegrity(unittest.TestCase):
    def test_clean_doc_returns_no_warnings(self):
        self.assertEqual(gen_issue.check_citation_integrity(_base_doc()), [])

    def test_flags_redirect_shortener_and_drive_links(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "跳转（2026-12-10）",
                "url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc",
                "level": "媒体转述",
            },
            {
                "label": "短链（2026-12-10）",
                "url": "https://bit.ly/3xyz",
                "level": "媒体转述",
            },
            {
                "label": "谷歌跳转（2026-12-10）",
                "url": "https://www.google.com/url?q=https://example.com",
                "level": "媒体转述",
            },
            {
                "label": "私有云盘（2026-12-10）",
                "url": "https://drive.google.com/file/d/12345/view",
                "level": "本刊推算",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertTrue(any("vertexaisearch" in w for w in warns), warns)
        self.assertTrue(any("bit.ly" in w for w in warns), warns)
        self.assertTrue(any("google.com/url" in w for w in warns), warns)
        self.assertTrue(any("drive.google.com" in w for w in warns), warns)

    def test_benkan_tuisuan_domain_rules(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "本刊模型（2026-12-10）",
                "url": "https://www.economist.com/finance/2026/12/10/other",
                "level": "本刊推算",
            },
            {
                "label": "本刊站点专题（2026-12-10）",
                "url": "https://hrvergilyogurt.github.io/ai-weekly-app/#model",
                "level": "本刊推算",
            },
            {
                "label": "本刊测算底稿：参考宏观数据（2026-12-10）",
                "url": "https://www.kristal.ai/blog/macro-note",
                "level": "本刊推算",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("economist.com", warns[0])

    def test_tier_vs_domain_mismatch_for_enterprise_disclosure(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "博通财报（2026-12-10）",
                "url": "https://www.sesamedisk.com/broadcom-ai/",
                "level": "企业披露",
            },
            {
                "label": "英伟达（2026-12-10）",
                "url": "https://fortune.com/company/nvidia/",
                "level": "企业披露",
            },
            {
                "label": "评论（2026-12-10）",
                "url": "https://seekingalpha.com/article/123",
                "level": "企业披露",
            },
            {
                "label": "正常转述（2026-12-10）",
                "url": "https://aktiencheck.de/artikel/chip",
                "level": "媒体转述",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 3, warns)
        self.assertTrue(any("sesamedisk.com" in w for w in warns))
        self.assertTrue(any("fortune.com" in w for w in warns))
        self.assertTrue(any("seekingalpha.com" in w for w in warns))

    def test_fomcminutes_and_sec_form_mismatch(self):
        doc = _base_doc(day="2026-12-12")
        doc["articles"][0]["sources"] = [
            {
                "label": "美联储：FOMC 12月议息声明（2026-12-09）",
                "url": "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm",
                "level": "第三方可核实",
            },
            {
                "label": "美联储：FOMC 12月会议纪要（2026-12-09）",
                "url": "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261210.htm",
                "level": "第三方可核实",
            },
            {
                "label": "美联储：FOMC 11月会议纪要（2026-12-01）",
                "url": "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261105.htm",
                "level": "第三方可核实",
            },
            {
                "label": "SEC：某公司 NT 10-Q 延期申报（2026-11-15）",
                "url": "https://www.sec.gov/Archives/edgar/data/1/0001/foo-10q.htm",
                "level": "企业披露",
            },
            {
                "label": "SEC：某公司 10-Q 季报（2026-11-15）",
                "url": "https://www.sec.gov/Archives/edgar/data/2/0002/bar-nt10q.htm",
                "level": "企业披露",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 4, warns)
        self.assertTrue(any("声明/决议" in w for w in warns))
        self.assertTrue(any("不足 21 天" in w for w in warns))
        self.assertEqual(sum(1 for w in warns if "SEC 申报文种" in w), 2)

    def test_fabricated_economist_slug_from_related_view(self):
        doc = _base_doc()
        doc["front"]["figures"][0]["src"]["url"] = "https://www.economist.com/finance-and-economics/2026/12/12/ai-compute-inflection"
        doc["front"]["figures"][0]["src"]["level"] = "媒体转述"
        doc["articles"][0]["sources"].append(
            {
                "label": "经济学人：真实报道（2026-12-10）",
                "url": "https://www.economist.com/business/2026/12/10/some-real-article",
                "level": "媒体转述",
            }
        )
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("ai-compute-inflection", warns[0])

    def test_duplicate_url_cross_label_or_tier(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "美联储：利率决议（2026-12-09）",
                "url": "https://example.org/report/",
                "level": "第三方可核实",
            },
            {
                "label": "BLS：就业数据（2026-12-09）",
                "url": "http://example.org/report",
                "level": "媒体转述",
            },
            {
                "label": "路透：同一报道（2026-12-10）",
                "url": "https://www.reuters.com/tech/same-story",
                "level": "媒体转述",
            },
            {
                "label": "路透：同一报道（2026-12-10）",
                "url": "https://www.reuters.com/tech/same-story/",
                "level": "媒体转述",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("example.org/report", warns[0])


class TestFigureAndTextHygiene(unittest.TestCase):
    def test_clean_doc_with_valid_svg_returns_no_warnings(self):
        with tempfile.TemporaryDirectory() as td:
            blob_dir = Path(td) / "assets" / "blob"
            blob_dir.mkdir(parents=True)
            (blob_dir / "testfig2.svg").write_text('<svg><polyline points="0,10 10,0"/></svg>', encoding="utf-8")
            self.assertEqual(gen_issue.check_figure_and_text_hygiene(_base_doc(), repo_root=td), [])

    def test_flags_figure_count_mismatch(self):
        doc = _base_doc()
        doc["articles"][0]["title"] = "从五张图看 AI 算力"
        doc["articles"][0]["deck"] = "这里还提到三幅图。"
        warns = gen_issue.check_figure_and_text_hygiene(doc)
        self.assertEqual(len(warns), 2, warns)
        self.assertTrue(any("五张图" in w and "实际 `figures` 为 2 张" in w for w in warns))
        self.assertTrue(any("三幅图" in w for w in warns))

    def test_flags_typo_and_ambiguous_multiple(self):
        doc = _base_doc()
        doc["front"]["paras"] = ["这是行业标椎。"]
        doc["articles"][0]["body"].append({"t": "table", "head": ["指标"], "rows": [["价格上涨 4.5 倍"]]})
        warns = gen_issue.check_figure_and_text_hygiene(doc)
        self.assertEqual(len(warns), 2, warns)
        self.assertTrue(any("标椎" in w for w in warns))
        self.assertTrue(any("上涨 4.5 倍" in w for w in warns))

    def test_flags_missing_line_elements_in_svg(self):
        with tempfile.TemporaryDirectory() as td:
            blob_dir = Path(td) / "assets" / "blob"
            blob_dir.mkdir(parents=True)
            (blob_dir / "testfig2.svg").write_text('<svg><rect x="0" y="0" width="10" height="20"/></svg>', encoding="utf-8")
            warns = gen_issue.check_figure_and_text_hygiene(_base_doc(), repo_root=td)
            self.assertEqual(len(warns), 1, warns)
            self.assertIn("testfig2.svg", warns[0])

    def test_flags_post_cutoff_source_dates_and_ignores_invalid(self):
        doc = _base_doc(day="2026-12-11")
        doc["articles"][0]["sources"] = [
            {"label": "路透：周六消息（2026-12-12）", "url": "https://example.com/1", "level": "媒体转述"},
            {"label": "彭博：2026年12月13日快讯", "url": "https://example.com/2", "level": "媒体转述"},
            {"label": "正常日期（2026-12-11）", "url": "https://example.com/3", "level": "媒体转述"},
            {"label": "无效日期（2026-02-30）", "url": "https://example.com/4", "level": "媒体转述"},
        ]
        warns = gen_issue.check_figure_and_text_hygiene(doc)
        self.assertEqual(len(warns), 2, warns)
        self.assertTrue(any("2026-12-12" in w for w in warns))
        self.assertTrue(any("2026-12-13" in w for w in warns))


class TestProofreadIssueIntegration(unittest.TestCase):
    def test_proofread_issue_includes_new_audit_sections_without_llm(self):
        clean_doc = _base_doc()
        out_doc, clean_md = gen_issue.proofread_issue(clean_doc, run_llm_pass=False, dry_run=True)
        self.assertIs(out_doc, clean_doc)
        self.assertEqual(len(out_doc["articles"][0]["figures"]), 2)
        self.assertIn("引文与来源完整性预警**：0 项（无异常）", clean_md)
        self.assertIn("图表与文本卫生预警**：0 项（无异常）", clean_md)
        self.assertNotIn("## 引文与来源完整性预警", clean_md)

        dirty_doc = _base_doc(day="2026-12-11")
        dirty_doc["articles"][0]["body"].append({"t": "p", "text": "采用新标椎。"})
        dirty_doc["articles"][0]["sources"].append(
            {
                "label": "跳转（2026-12-12）",
                "url": "https://vertexaisearch.cloud.google.com/grounding-api-redirect/x",
                "level": "媒体转述",
            }
        )
        _, dirty_md = gen_issue.proofread_issue(dirty_doc, run_llm_pass=False, dry_run=True)
        self.assertIn("## 引文与来源完整性预警", dirty_md)
        self.assertIn("## 图表与文本卫生预警", dirty_md)
        self.assertIn("vertexaisearch", dirty_md)
        self.assertIn("标椎", dirty_md)
        self.assertIn("2026-12-12", dirty_md)

    def test_malformed_ipv6_urls_do_not_crash(self):
        bad_urls = [
            "http://[invalid",
            "https://[invalid]:80/a",
            "http://[::1",
        ]
        for u in bad_urls:
            self.assertEqual(gen_issue._normalize_url_for_dedup(u), gen_issue.normalize_url_https(u).strip().lower())
            doc = _base_doc()
            valid = doc["articles"][0]["sources"][0]
            doc["articles"][0]["sources"] = [{"label": "坏链", "url": u, "level": "媒体转述"}, valid]
            warns = gen_issue.check_citation_integrity(doc)
            self.assertEqual(len(warns), 1, (u, warns))
            self.assertIn("URL 格式无效", warns[0])
            _, md = gen_issue.proofread_issue(doc, run_llm_pass=False, dry_run=True)
            self.assertIn("URL 格式无效", md)
            self.assertIn("已剔除", md)
            self.assertEqual([s["url"] for s in doc["articles"][0]["sources"]], [valid["url"]])

    def test_non_dict_root_and_non_list_collections_do_not_crash(self):
        for bad_root in (None, [], "bad", 123):
            self.assertEqual(gen_issue.check_citation_integrity(bad_root), [])
            self.assertEqual(gen_issue.check_figure_and_text_hygiene(bad_root), [])
        for bad_doc in (
            {"articles": 123},
            {"articles": "bad"},
            {"front": {"paras": 42, "figures": "bad"}},
            {"articles": [{"id": "a1", "sources": 42, "figures": 99, "body": "bad", "related": 7}]},
        ):
            self.assertEqual(gen_issue.check_citation_integrity(bad_doc), [])
            self.assertEqual(gen_issue.check_figure_and_text_hygiene(bad_doc), [])


class TestAuditGuardRegressions(unittest.TestCase):
    def test_post_cutoff_trailing_date_and_deadline_prefixes(self):
        doc = _base_doc(day="2026-11-28")
        doc["articles"][0]["sources"] = [
            {
                "label": "同花顺转生意社：对美两用物项管制暂停至2027年1月27日（2026-11-25）",
                "url": "https://example.com/a",
                "level": "媒体转述",
            },
            {
                "label": "日本贸易振兴机构：延长到2027年1月10日（2026年11月13日）",
                "url": "https://example.com/b",
                "level": "媒体转述",
            },
            {
                "label": "财报：FY2027截至2027年1月31日展望",
                "url": "https://example.com/c",
                "level": "企业披露",
            },
            {
                "label": "公告：意见期至2027-01-19且延长到2027年2月1日",
                "url": "https://example.com/d",
                "level": "第三方可核实",
            },
            {
                "label": "超期尾部日期：说明（2026-12-01）",
                "url": "https://example.com/e",
                "level": "媒体转述",
            },
        ]
        warns = gen_issue.check_figure_and_text_hygiene(doc)
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("2026-12-01", warns[0])

    def test_fig_count_ignores_ordinals_demonstratives_and_compounds(self):
        doc = _base_doc()
        doc["articles"][0]["title"] = "第一张图与每一张图及这一张图和那两张图"
        doc["articles"][0]["deck"] = "全报告含十一张图、十二张图与二十张图，均不误报。"
        self.assertEqual(gen_issue.check_figure_and_text_hygiene(doc), [])

    def test_sec_cjk_boundary_and_prior_delay_no_false_positive(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "某公司季报10-Q披露（2026-11-15）",
                "url": "https://www.sec.gov/Archives/edgar/data/1/0001/bar-nt10q.htm",
                "level": "企业披露",
            },
            {
                "label": "某公司NT10-Q披露（2026-11-15）",
                "url": "https://www.sec.gov/Archives/edgar/data/2/0002/foo-10q.htm",
                "level": "企业披露",
            },
            {
                "label": "SEC 10-Q（此前曾延期）（2026-11-15）",
                "url": "https://www.sec.gov/Archives/edgar/data/3/0003/baz-10q.htm",
                "level": "企业披露",
            },
            {
                "label": "SEC：某公司延迟申报通知（2026-11-15）",
                "url": "https://www.sec.gov/Archives/edgar/data/4/0004/qux-10q.htm",
                "level": "企业披露",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 3, warns)
        self.assertTrue(any("bar-nt10q" in w for w in warns))
        self.assertTrue(any("foo-10q" in w for w in warns))
        self.assertTrue(any("qux-10q" in w for w in warns))
        self.assertFalse(any("baz-10q" in w for w in warns))

    def test_stockanalysis_and_tikr_flagged_as_secondary_disclosure(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "博通电话会（2026-12-09）",
                "url": "https://stockanalysis.com/stocks/avgo/transcripts/742996-q4-2026/",
                "level": "企业披露",
            },
            {
                "label": "OpenAI 收入（2026-12-05）",
                "url": "https://www.tikr.com/blog/openai-revenue",
                "level": "企业披露",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 2, warns)
        self.assertTrue(any("stockanalysis.com" in w for w in warns))
        self.assertTrue(any("tikr.com" in w for w in warns))

    def test_uppercase_http_scheme_deduplication(self):
        doc = _base_doc()
        doc["articles"][0]["sources"] = [
            {
                "label": "机构甲：报告（2026-12-09）",
                "url": "HTTP://EXAMPLE.ORG/report",
                "level": "媒体转述",
            },
            {
                "label": "机构乙：报告（2026-12-09）",
                "url": "https://example.org/report/",
                "level": "媒体转述",
            },
        ]
        warns = gen_issue.check_citation_integrity(doc)
        self.assertEqual(len(warns), 1, warns)
        self.assertIn("example.org/report", warns[0])


if __name__ == "__main__":
    unittest.main()
