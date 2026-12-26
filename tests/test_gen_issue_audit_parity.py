"""Unit tests verifying parity between gen_issue sanitizers/proofreader and audit_issue hard gates."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.gen import audit_issue, gen_issue


class TestSanitizeSourceParity(unittest.TestCase):
    def test_rejects_banned_hosts(self) -> None:
        for url in (
            "https://aiweek.cn/post/1",
            "https://aiweekly.cn/models/capex-lcoe-2026",
            "https://aibusinessweekly.com/methodology/btm-power-lcoe-2026",
            "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc",
            "https://drive.google.com/file/d/123/view",
            "https://t.co/xyz",
        ):
            self.assertIsNone(gen_issue._sanitize_source({"label": "测试", "url": url, "level": "媒体转述"}))

    def test_rejects_guessed_ft_url_and_allows_uuid(self) -> None:
        bad = gen_issue._sanitize_source(
            {"label": "FT：测试", "url": "https://www.ft.com/content/nvidia-export-bill", "level": "媒体转述"}
        )
        self.assertIsNone(bad)
        good = gen_issue._sanitize_source(
            {
                "label": "FT：Anthropic credit",
                "url": "https://www.ft.com/content/88a23075-8422-48df-b4a1-05a8ce5f22e7",
                "level": "媒体转述",
            }
        )
        self.assertIsNotNone(good)
        assert good is not None
        self.assertEqual(good["level"], "媒体转述")

    def test_rejects_bare_homepage(self) -> None:
        for url in ("https://www.bloomberg.com/", "https://reuters.com", "https://www.sec.gov/"):
            self.assertIsNone(gen_issue._sanitize_source({"label": "首页", "url": url, "level": "第三方可核实"}))

    def test_rejects_sec_cik_mismatch_and_allows_match(self) -> None:
        bad = gen_issue._sanitize_source(
            {
                "label": "Oracle FY27 Q2 10-Q",
                "url": "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000010/q.htm",
                "level": "企业披露",
            }
        )
        self.assertIsNone(bad)
        good = gen_issue._sanitize_source(
            {
                "label": "Oracle FY27 Q2 10-Q",
                "url": "https://www.sec.gov/Archives/edgar/data/1341439/000119312526497485/orcl-20261130.htm",
                "level": "企业披露",
            }
        )
        self.assertIsNotNone(good)
        assert good is not None
        self.assertEqual(good["level"], "企业披露")

    def test_rejects_fomc_minutes_mislabeled_as_statement(self) -> None:
        bad = gen_issue._sanitize_source(
            {
                "label": "美联储议息决议声明（2026-12）",
                "url": "https://www.federalreserve.gov/monetarypolicy/fomcminutes20261209.htm",
                "level": "第三方可核实",
            }
        )
        self.assertIsNone(bad)

    def test_downgrades_mislabeled_primary(self) -> None:
        media = gen_issue._sanitize_source(
            {
                "label": "WSJ：报道",
                "url": "https://www.wsj.com/tech/ai/example-article",
                "level": "企业披露",
            }
        )
        self.assertIsNotNone(media)
        assert media is not None
        self.assertEqual(media["level"], "媒体转述")

        official = gen_issue._sanitize_source(
            {
                "label": "BIS：规则公告",
                "url": "https://www.bis.gov/press-release/example",
                "level": "企业披露",
            }
        )
        self.assertIsNotNone(official)
        assert official is not None
        self.assertEqual(official["level"], "第三方可核实")


class TestProofreadAuditParity(unittest.TestCase):
    def test_proofread_clears_all_audit_issue_errors(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            blob_dir = tmp_root / "assets" / "blob"
            blob_dir.mkdir(parents=True)
            fake_svg = blob_dir / "deadbeef.svg"
            fake_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300"></svg>', encoding="utf-8")

            doc = {
                "day": "2026-12-26",
                "no": 10,
                "dateLabel": "2026年12月26日",
                "theme": "测试主题",
                "asOf": "2026年12月25日",
                "front": {"title": "卷首", "byline": "编者", "paras": ["测试正文"], "figures": []},
                "articles": [
                    {
                        "id": "n10-01",
                        "section": "封面故事",
                        "column": "封面故事",
                        "title": "重复标题",
                        "deck": "赋能行业并重塑格局",
                        "body": [
                            {"t": "h", "text": "第一节"},
                            {"t": "p", "text": "参考 ai-compute-inflection 报告，范式跃迁正在发生。"},
                            {"t": "ask", "q": "只有问题没有回答", "a": ""},
                            {"t": "ask", "q": "", "a": ""},
                            {"t": "table", "head": ["指标", "gpu-debt-clearing"], "rows": [["A", "颠覆"]]},
                        ],
                        "figures": [
                            {
                                "file": "f1.svg",
                                "url": "/_blob/deadbeef",
                                "title": "测试图",
                                "alt": "测试",
                                "caption": "测试说明",
                                "after": "不存在的小标题",
                                "kind": "chart",
                                "span": "wide",
                            }
                        ],
                        "sources": [
                            gen_issue._sanitize_source(
                                {
                                    "label": "GovInfo：S. 6088",
                                    "url": "https://www.govinfo.gov/content/pkg/BILLS-119s6088enr/html/BILLS-119s6088enr.htm",
                                    "level": "第三方可核实",
                                }
                            )
                        ],
                    },
                    {
                        "id": "n10-02",
                        "section": "社论",
                        "column": "社论",
                        "title": "重复标题",
                        "deck": "导语",
                        "body": [
                            {"t": "h", "text": "正文"},
                            {"t": "p", "text": "正文包含 claude.ai 外链字样与史诗级增长。"},
                        ],
                        "figures": [],
                        "sources": [],
                    },
                ],
            }

            cleaned, report_md = gen_issue.proofread_issue(doc, run_llm_pass=False, dry_run=True)
            self.assertIn("门禁自动规整", report_md)

            content_blob = blob_dir / "cafebabe.json"
            content_blob.write_text(json.dumps(cleaned, ensure_ascii=False), encoding="utf-8")
            meta_path = tmp_root / "2026-12-26.json"
            meta_path.write_text(json.dumps({"contentAsset": "cafebabe"}, ensure_ascii=False), encoding="utf-8")

            with patch.object(audit_issue, "ROOT", tmp_root):
                errors, _ = audit_issue.audit_issue_file(meta_path)
            self.assertEqual(errors, [], f"Expected 0 audit errors, got: {errors}")

            a1, a2 = cleaned["articles"]
            self.assertNotEqual(a1["title"], a2["title"])
            self.assertEqual(a1["figures"][0]["after"], "第一节")
            self.assertNotIn("ai-compute-inflection", json.dumps(a1, ensure_ascii=False))
            self.assertNotIn("gpu-debt-clearing", json.dumps(a1, ensure_ascii=False))
            self.assertNotIn("claude.ai", json.dumps(a2, ensure_ascii=False))
            # Incomplete ask converted to p; completely empty ask dropped
            ask_blocks = [b for b in a1["body"] if b.get("t") == "ask"]
            self.assertEqual(ask_blocks, [])
            self.assertTrue(any(b.get("t") == "p" and "只有问题没有回答" in b.get("text", "") for b in a1["body"]))


class TestSanitizeArticleParity(unittest.TestCase):
    def test_sanitize_article_drops_missing_svg_reanchors_and_normalizes_ask(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_blob = Path(td)
            real_svg = tmp_blob / "real1234.svg"
            real_svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300"></svg>', encoding="utf-8")

            raw = {
                "title": "测试稿件",
                "deck": "导语",
                "body": [
                    {"t": "h", "text": "核心拆解"},
                    {"t": "ask", "question": "为何改写？", "answer": "对齐门禁。"},
                    {"t": "ask", "question": "只有问题"},
                    {"t": "ask"},
                ],
                "figures": [
                    {
                        "file": "ghost.svg",
                        "url": "/_blob/nonexistent123",
                        "title": "幻觉图",
                        "caption": "不存在的 SVG 文件",
                        "after": "核心拆解",
                    },
                    {
                        "file": "real.svg",
                        "url": "/_blob/real1234",
                        "title": "真实图",
                        "caption": "磁盘上真实存在的 SVG 文件",
                        "after": "失效小标题",
                    },
                ],
                "sources": [
                    {
                        "label": "GovInfo：S. 6088",
                        "url": "https://www.govinfo.gov/content/pkg/BILLS-119s6088enr/html/BILLS-119s6088enr.htm",
                        "level": "第三方可核实",
                    }
                ],
            }
            with patch.object(gen_issue, "BLOB_DIR", tmp_blob):
                art = gen_issue._sanitize_article(
                    raw,
                    1,
                    10,
                    fallback_sources=[],
                    default_section="热点话题",
                    default_column="热点话题",
                    dry_run=False,
                )

            self.assertEqual([f["url"] for f in art["figures"]], ["/_blob/real1234"])
            self.assertEqual(art["figures"][0]["after"], "核心拆解")
            ask_blocks = [b for b in art["body"] if b.get("t") == "ask"]
            self.assertEqual(ask_blocks, [{"t": "ask", "q": "为何改写？", "a": "对齐门禁。"}])
            self.assertTrue(any(b.get("t") == "p" and b.get("text") == "只有问题" for b in art["body"]))

    def test_proofread_drops_missing_svg_when_not_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            blob_dir = tmp_root / "assets" / "blob"
            blob_dir.mkdir(parents=True)
            (blob_dir / "keep9999.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300"></svg>', encoding="utf-8"
            )
            doc = {
                "day": "2026-12-26",
                "no": 10,
                "dateLabel": "2026年12月26日",
                "theme": "测试",
                "asOf": "2026年12月25日",
                "front": {"title": "卷首", "byline": "编者", "paras": ["正文"], "figures": []},
                "articles": [
                    {
                        "id": "n10-01",
                        "section": "热点话题",
                        "column": "热点话题",
                        "title": "标题",
                        "deck": "导语",
                        "body": [
                            {"t": "h", "text": "第一节"},
                            {"t": "ask", "question": "问", "answer": "答"},
                        ],
                        "figures": [
                            {"file": "ghost.svg", "url": "/_blob/missing888", "title": "缺失", "after": "第一节"},
                            {"file": "keep.svg", "url": "/_blob/keep9999", "title": "保留", "after": "不存在"},
                        ],
                        "sources": [],
                    }
                ],
            }
            with patch.object(gen_issue, "BLOB_DIR", blob_dir), patch.object(gen_issue, "ROOT", tmp_root):
                cleaned, report_md = gen_issue.proofread_issue(doc, run_llm_pass=False, dry_run=False)

            self.assertIn("缺失 SVG 剔除 1 处", report_md)
            self.assertEqual([f["url"] for f in cleaned["articles"][0]["figures"]], ["/_blob/keep9999"])
            self.assertEqual(cleaned["articles"][0]["figures"][0]["after"], "第一节")

            content_blob = blob_dir / "abcd1234.json"
            content_blob.write_text(json.dumps(cleaned, ensure_ascii=False), encoding="utf-8")
            meta_path = tmp_root / "2026-12-26.json"
            meta_path.write_text(json.dumps({"contentAsset": "abcd1234"}, ensure_ascii=False), encoding="utf-8")
            with patch.object(audit_issue, "ROOT", tmp_root):
                errors, _ = audit_issue.audit_issue_file(meta_path)
            self.assertEqual(errors, [])


class TestSchemaComplianceParity(unittest.TestCase):
    def test_strips_hallucinated_art_coerces_items_and_adds_heading_for_figures(self) -> None:
        from scripts.gen.common import validate_against_schema

        with tempfile.TemporaryDirectory() as td:
            tmp_root = Path(td)
            blob_dir = tmp_root / "assets" / "blob"
            blob_dir.mkdir(parents=True)
            (blob_dir / "validfig1.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 300"></svg>', encoding="utf-8"
            )
            raw = {
                "title": "国产异构混训",
                "deck": "短导语",
                "art": {
                    "file": "p-strazik.svg",
                    "url": "/_blob/p-strazik-gas-turbine-backlog.svg",
                    "alt": "幻觉插图",
                    "credit": "插图",
                },
                "body": [
                    {"t": "p", "text": "本文无任何小标题但含配图与对象数组。"},
                    {
                        "t": "list",
                        "items": [
                            {"text": "==显存带宽敏感层==：留在存量集群。"},
                            {"title": "流水线并行", "detail": "传递激活值张量。"},
                            {"name": "保留结构", "note": "合法 name+note 对象"},
                        ],
                    },
                    {"t": "steps", "items": [{"text": "步骤一"}]},
                ],
                "figures": [
                    {
                        "file": "valid.svg",
                        "url": "/_blob/validfig1",
                        "title": "有效图",
                        "caption": "有效图的完整说明文字不少于十字",
                        "after": "",
                    }
                ],
                "sources": [
                    {
                        "label": "GovInfo：S. 6088",
                        "url": "https://www.govinfo.gov/content/pkg/BILLS-119s6088enr/html/BILLS-119s6088enr.htm",
                        "level": "第三方可核实",
                    }
                ],
            }
            with patch.object(gen_issue, "BLOB_DIR", blob_dir):
                art = gen_issue._sanitize_article(
                    raw,
                    1,
                    10,
                    fallback_sources=[],
                    default_section="企业案例",
                    default_column="企业案例",
                    dry_run=False,
                )

            self.assertNotIn("art", art)
            self.assertEqual(art["body"][0], {"t": "h", "text": "核心拆解"})
            self.assertEqual(art["figures"][0]["after"], "核心拆解")
            list_blk = [b for b in art["body"] if b["t"] == "list"][0]
            self.assertEqual(list_blk["items"][0], "==显存带宽敏感层==：留在存量集群。")
            self.assertEqual(list_blk["items"][1], "流水线并行：传递激活值张量。")
            self.assertEqual(list_blk["items"][2], {"name": "保留结构", "note": "合法 name+note 对象"})

            issue_doc = {
                "day": "2026-12-26",
                "no": 10,
                "dateLabel": "2026年12月26日",
                "asOf": "2026年12月25日",
                "theme": "2026年算力基建年终考测试主题句",
                "generated": {"at": "2026-12-26T14:00:00Z", "by": "AI商业周刊（自动采编）"},
                "pdf": {
                    "id": "pdf1234",
                    "name": "AI商业周刊-第10期-20261226.pdf",
                    "url": "/_blob/pdf1234",
                    "pages": 80,
                    "sizeBytes": 1024,
                },
                "front": {
                    "title": "卷首语标题示例",
                    "byline": "编者",
                    "paras": ["这是一段满足最小长度要求的卷首语测试段落内容。"],
                    "figures": [
                        {
                            "value": "122",
                            "unit": "GW",
                            "text": "GE Vernova在手燃机积压订单规模",
                            "src": {
                                "label": "GE Vernova Q3 2026",
                                "url": "https://www.gevernova.com/news/press-releases/ge-vernova-reports-strong-third-quarter-2026",
                                "level": "企业披露",
                            },
                        }
                    ],
                },
                "articles": [art],
            }
            schema_errs = validate_against_schema("issue", issue_doc)
            self.assertEqual(schema_errs, [], f"Expected 0 schema errors, got: {schema_errs}")

            content_blob = blob_dir / "efgh5678.json"
            content_blob.write_text(json.dumps(issue_doc, ensure_ascii=False), encoding="utf-8")
            meta_path = tmp_root / "2026-12-26.json"
            meta_path.write_text(json.dumps({"contentAsset": "efgh5678"}, ensure_ascii=False), encoding="utf-8")
            with patch.object(audit_issue, "ROOT", tmp_root):
                audit_errs, _ = audit_issue.audit_issue_file(meta_path)
            self.assertEqual(audit_errs, [], f"Expected 0 audit errors, got: {audit_errs}")


if __name__ == "__main__":
    unittest.main()
