"""Exercise the actual meeting entry point without contacting Gemini or publishing."""
from copy import deepcopy
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from scripts.gen import common, gen_plan
from scripts.gen.gemini import ResearchResult
from scripts.gen.meeting_materials import load_materials


class TestMeetingMaterials(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = common.load_spec("course_outline")
        cls.materials = load_materials(11, cls.index)

    def test_course_and_brief(self):
        m = self.materials
        self.assertGreaterEqual(m.summary["poolCount"], 28)
        self.assertIn("2.3 教学案例　光互连需求下调的边界", m.context)
        self.assertIn("4.5 教学案例　光模块企业的两张现金流量表", m.context)
        self.assertIn("4.6 融资辨析　已到账、已定价与预计预收", m.context)
        self.assertIn("4.11 估值练习　产业增长、企业盈利与市场定价", m.context)
        b = next(b for b in m.summary["briefs"] if b["number"] == 28)
        self.assertEqual(b["figures"], ["图一", "图二"])
        self.assertGreaterEqual(b["sourceCount"], 5)
        self.assertIn(28, m.summary["held"])
        self.assertNotIn("#28 ", m.context)
        self.assertIn("#28 ", m.restriction)
        self.assertIn("locked_for_issue_11", m.context)
        self.assertNotIn("_for_issue_12", m.context)

    def test_rolling_candidate_is_not_an_assignment(self):
        brief = next(b for b in self.materials.summary["briefs"] if b["number"] == 57)
        if brief["status"] != "candidate_from_issue_12":
            self.skipTest("选题池状态已变更")
        self.assertNotIn("#57 ", self.materials.context)
        self.assertEqual(len(brief["planSha256"]), 64)
        self.assertEqual(brief["figures"], ["图一", "图二"])
        self.assertGreaterEqual(brief["sourceCount"], 10)
        for issue in (12, 13):
            with self.subTest(issue=issue):
                meeting = load_materials(issue, self.index)
                self.assertEqual(meeting.context.count("#57 "), 1)
                self.assertIn("#57 candidate（未排期，仅供比较）", meeting.context)
                self.assertIn("SM100 只确认架构", meeting.context)
                self.assertNotIn(57, meeting.summary["held"])
                self.assertNotIn("#57 ", meeting.restriction)

    def test_research_reference(self):
        m = self.materials
        brief = next(b for b in m.summary["briefs"] if b["number"] == 30)
        if brief["status"] != "research_reference":
            self.skipTest("研究题已变更排期状态")
        self.assertIn("6.1.1 企业内部的纵向与横向劳动分工", m.context)
        self.assertIn("重新分配任务与审核责任", m.context)
        self.assertIn("专家审核工时和招聘流量", m.context)
        self.assertEqual(len(brief["planSha256"]), 64)
        self.assertTrue(m.errors({"theme": "谁拿走了新人的第一稿"}))

    def test_broken_index_or_missing_brief_stops_meeting(self):
        with self.assertRaises(ValueError):
            load_materials(11, "无来源的索引")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "reference").mkdir()
            (root / "reference/course_outline").symlink_to(common.ROOT / "reference/course_outline")
            (root / "data").symlink_to(common.ROOT / "data")
            with self.assertRaises(FileNotFoundError):
                load_materials(11, self.index, root)

    def test_no_automatic_reuse_but_unrelated_watch_is_allowed(self):
        check = self.materials.errors
        renamed = "光模块备货，谁来承担现金压力"
        for doc in (
            {"theme": renamed}, {"coverStory": {"workingTitle": renamed}},
            {"columns": [{"workingTitle": "光模块厂商", "angle": "采购付现与回款脱节"}]},
            {"articles": [{"title": "中际旭创与新易盛的扩产资金来源"}]},
            {"special": {"primary": {"suggestedSlug": "optical-order-cash"}}},
            {"special": {"backups": [{"workingTitle": "从 备货 到收现"}]}},
            {"weeklyGuidance": {"focusThemes": [renamed]}},
            {"nextPreviewIdeas": [renamed]}, {"editorialNotes": renamed},
        ):
            with self.subTest(doc=doc):
                self.assertTrue(check(doc))
        self.assertFalse(check({
            "columns": [{"section": "AI算力产业链投资观察", "workingTitle": "光模块端口与交换芯片的速率升级"},
                        {"workingTitle": "云厂商的现金回收与垫资"}],
            "inputsSummary": {"recentSpecials": ["optical-order-cash"]},
            "sources": [{"title": renamed}],
        }))

    def test_replay_11_no_writes_with_conflict_and_retry(self):
        # Replay only the model boundary with the previous issue. Use real repo inputs.
        prior = json.loads((common.ROOT / "data/plans/2026-12-26.json").read_text("utf-8"))
        conflict = deepcopy(prior)
        conflict["special"]["backups"][0]["suggestedSlug"] = "optical-order-cash"
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(gen_plan, "next_issue_no", return_value=11) as issue,
            patch.object(gen_plan.plan_evidence, "primary_sources", return_value=[{"url":"https://example.org/news","level":"企业披露","label":"模拟公告"},{"url":"https://example.net/news","level":"企业披露","label":"模拟公告二"}]),
            patch.object(gen_plan, "research_with_search", return_value=ResearchResult("离线回放")) as research,
            patch.object(gen_plan, "generate_json", side_effect=[conflict, prior]) as gen,
            patch.object(gen_plan, "save_json", side_effect=AssertionError("dry-run 写入 JSON")),
            patch.object(Path, "write_text", side_effect=AssertionError("dry-run 写入文本")),
        ):
            result = gen_plan.generate_plan("2026-12-27", dry_run=True, issue_body_out=str(Path(td) / "issue.md"))
        self.assertEqual(str(issue.call_args.args[0]), "2027-01-02")
        self.assertEqual(result["issueNo"], 11)
        self.assertEqual(result["special"]["targetDay"], "2026-12-30")
        self.assertEqual(gen.call_count, 2)
        self.assertIn("储备题 #28", gen.call_args.args[0])
        self.assertEqual(research.call_count, 2)
        self.assertIn("只做检索", research.call_args.args[0])
        for prompt in (research.call_args_list[0].args[0], gen.call_args.args[0]):
            self.assertIn(self.materials.restriction, prompt)
            self.assertIn(self.materials.context, prompt)
            self.assertIn("西弗吉尼亚州梅森县", prompt)
            self.assertIn("区间重叠、禁止相加", prompt)
        self.assertIn(self.index, gen.call_args.args[0])
        self.assertEqual(result["inputsSummary"]["materials"], self.materials.summary)
        self.assertEqual(result["inputsSummary"]["factcheck"]["path"], "data/plans/2027-01-02.factcheck.md")
        self.assertEqual(len(result["inputsSummary"]["factcheck"]["sha256"]), 64)
        self.assertEqual(self.materials.errors(result), [])
        self.assertEqual(len(set(c["section"] for c in result["columns"])), 20)

    def test_missing_factcheck_note(self):
        with tempfile.TemporaryDirectory() as td:
            text, meta = gen_plan._load_factcheck_note(Path(td), "2099-01-01")
            self.assertEqual(text, "")
            self.assertIsNone(meta)

class TestEditorialEvidence(unittest.TestCase):
    def test_empty_and_fabricated(self):
        import datetime
        from scripts.gen import plan_evidence as ev
        with patch.object(ev, "fetch", return_value=None):
            with self.assertRaises(RuntimeError):
                ev.primary_sources(datetime.date(2026,12,27))
        doc = {"sources":[{"url":"https://example.invalid/false"}], "inputsSummary":{}}
        rows = [{"url":"https://example.org/report","label":"测试记录","level":"企业披露"}]
        ev.bind(doc, rows, [])
        self.assertEqual(doc["sources"],rows)

    def test_theme(self):
        from scripts.gen.plan_evidence import theme
        doc = {"theme":" ", "coverStory":{"hypothesis":"算力扩张能否在本季度转化为真实回款？"}}
        self.assertEqual(theme(doc),"coverStory.hypothesis")
        self.assertEqual(doc["theme"],doc["coverStory"]["hypothesis"])
        self.assertEqual(theme(doc),"theme")
        self.assertEqual(theme({"theme":"太短"}),"missing")

    def test_search_formats(self):
        from scripts.gen.gemini import _extract_grounding
        for a,b in [("grounding_metadata","grounding_chunks"),("groundingMetadata","groundingChunks")]:
            rows,_ = _extract_grounding({a:{b:[{"web":{"uri":"https://example.org/news"}}]}},False)
            self.assertEqual(rows[0].url,"https://example.org/news")

    def test_feed_requires_matching_title_and_date(self):
        import datetime
        from scripts.gen import plan_evidence as ev
        feed = b"<rss><channel><item><title>Model announcement</title><link>https://openai.com/index/example/</link><pubDate>Sun, 27 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>"
        with patch.object(ev, "read", side_effect=[feed,feed,b"<title>Forbidden</title>",feed,b"<h1>Model announcement</h1>"]):
            self.assertIsNone(ev.fetch("OpenAI",datetime.date(2026,12,26)))
            self.assertIsNone(ev.fetch("OpenAI",datetime.date(2026,12,27)))
            self.assertEqual(ev.fetch("OpenAI",datetime.date(2026,12,27))["url"],"https://openai.com/index/example/")

    def test_byline_and_feed_dates(self):
        import datetime as dt
        from scripts.gen.plan_evidence import publication_date
        day = dt.date(2026,12,24)
        page = '<time property="datePublished" datetime="2026-12-24T01:00:00Z">23 DEC 2026</time>'
        self.assertEqual(publication_date("AWS ML",page,day),(dt.date(2026,12,23),"正文日期"))
        self.assertEqual(publication_date("AWS ML","",day),(day,"RSS日期"))

class TestClaimAudit(unittest.TestCase):
    def test_exact_claim_and_quote(self):
        from scripts.gen.meeting_audit import judge
        r={"refs":[],"text":"First quarter revenue was 42 million."}
        statements={"theme":"首季收入4200万美元"}
        entry=dict(field="theme",claim=statements["theme"],verdict="支持",quote="revenue was 42 million")
        judge(r,{"checks":[entry]},statements)
        self.assertEqual(r["status"],"支持")
        judge(r,{"checks":[dict(entry,quote="revenue was 52 million")]},statements)
        self.assertEqual(r["status"],"引文未定位")
        judge(r,{"checks":[dict(entry,claim="另一笔收入")]},statements)
        self.assertEqual(r["status"],"未对齐原句")
        judge(r,{"checks":[entry],"status":"材料不全"},statements)
        self.assertEqual(r["status"],"材料不全")

    def test_candidate_archive(self):
        from scripts.gen import meeting_audit as a
        doc=dict(theme="待核查的判断",issueDay="2027-01-02",inputsSummary={},sources=[])
        with tempfile.TemporaryDirectory() as folder, patch.object(a,"get_text",return_value={"status":"无法核验"}):
            a.audit(doc, ["https://example.org/a","https://example.net/b"],folder)
            raw=json.loads((Path(folder)/"evidence.json").read_text())
            self.assertEqual(len(raw["rows"]),2)
            self.assertEqual(raw["statements"]["theme"],doc["theme"])
            self.assertEqual(doc["sources"],[])

    def test_null_quote_and_invalid_batch_member(self):
        from scripts.gen import meeting_audit as a
        rows=[dict(id=i,final="https://example.org",refs=[],text="revenue was 42 million",status="待复核") for i in range(3)]
        check=dict(field="theme",claim="收入",verdict="支持",quote=rows[0]["text"])
        data={"rows":[None,dict(id=0,checks=[dict(check,quote=None)]),
                      dict(id=1,checks=[None,dict(check,field=[]),check]),dict(id=2,checks=[check])]}
        with patch.object(a,"generate_json",return_value=data):
            a.review(rows,{"theme":"收入"})
        self.assertEqual([r["status"] for r in rows],["引文未定位","未对齐原句","支持"])

    def test_missing_checks(self):
        from scripts.gen.meeting_audit import judge
        for res in (None,[],{"checks":None},{"checks":"bad"}):
            row={}
            judge(row,res,{})
            self.assertEqual(row["status"],"核查未完成")
