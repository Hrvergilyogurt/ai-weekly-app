from pathlib import Path
import json
import unittest
from unittest.mock import patch

from scripts import build
from scripts.verify_publication import may_publish
from scripts.gen import meeting_audit, special_evidence
from scripts.gen.gemini import ResearchResult, SourceLink


class SyncTests(unittest.TestCase):
    def test_review_only_marker_does_not_follow_a_writer(self):
        review = "[issue11-review-only] Merge #15"
        main = "自动更新（daily）：简报至 2026-12-30"
        pages = Path(".github/workflows/pages.yml").read_text()
        self.assertNotIn("!contains(github.event.workflow_run.head_commit.message", pages)
        self.assertIn("may_publish(message,", pages)
        for event in ("schedule", "workflow_dispatch", "push"):
            upstream = {"event": event, "head_commit": {"message": review}}
            self.assertEqual(may_publish(main, upstream), event != "push")
            self.assertFalse(may_publish(review, upstream))
        self.assertFalse(may_publish(review, {}))
        self.assertTrue(may_publish(main, {}))

    def test_every_writer_watched_by_real_name(self):
        root = Path(".github/workflows")
        pages = (root / "pages.yml").read_text()
        watched = pages.split("  workflow_run:", 1)[1].split("    types:", 1)[0]
        for stem in ("weekly", "daily", "special", "reports-monitor", "reading-check"):
            name = (root / (stem + ".yml")).read_text().splitlines()[0].removeprefix("name: ")
            self.assertIn("- '" + name + "'", watched)
        self.assertIn("- 'docs/**'", pages)
        self.assertIn("[issue11-review-only]", pages)

    def test_mixed_dates_before_limit(self):
        rows = [dict(id=str(i), data={"asOf": "2026年12月29日"}) for i in range(51)]
        rows += [dict(id="z", data={"asOf": "2026-12-30"}), dict(id="zz", data={"day": "2026-12-31"})]
        with patch.object(build, "load", side_effect=lambda n: rows if n == "specials" else []):
            docs = build.build_feed()["specials"]
            self.assertEqual((len(docs), docs[0]["id"], docs[1]["id"]), (50, "zz", "z"))

    def test_attachment_revision(self):
        first, _ = build.feed_files({"briefs": []}, {"image": "a.svg"})
        second, _ = build.feed_files({"briefs": []}, {"image": "b.svg"})
        self.assertNotEqual(first["rev"], second["rev"])

    def setUp(self):
        self.links = [SourceLink("fixture", "https://example.org/" + str(i)) for i in range(8)]
        self.doc = {"body": [{"text": "已披露的实际供电容量为20兆瓦"}],
                    "sources": [{"url": s.url} for s in self.links[:6]]}
        self.enterContext(patch.object(meeting_audit, "get_text", side_effect=self.fetch))

    @staticmethod
    def fetch(url):
        return dict(final=url, text="Reported capacity 20 MW " + url, chars=60,
                    sha256=url, refs=[], status="待复核")

    @staticmethod
    def review(prompt, *, kind="一手", quote="capacity 20 MW", verdict="支持", **kwargs):
        statements, rows = json.loads(prompt.split("\n", 1)[1])
        key = "special.body[0].text"
        return {"rows": [dict(id=r["id"], kind=kind, status="已比对", checks=[
            dict(field=key, claim=statements[key], verdict=verdict, quote=quote)]) for r in rows]}

    def test_zero_even_with_editorial_leads(self):
        with patch("scripts.gen.gemini.research_with_search", return_value=ResearchResult("https://example.org/fake")) as search:
            with self.assertRaises(RuntimeError):
                special_evidence.retrieve(search, "题目", "", self.doc["sources"])
            self.assertEqual(search.call_count, 3)

    def test_inaccessible_or_duplicate_redirects(self):
        for response in (dict(status="无法核验"), self.fetch("https://example.org/same")):
            with patch.object(meeting_audit, "get_text", return_value=response):
                with self.assertRaises(RuntimeError):
                    special_evidence.retrieve(lambda *a, **kw: ResearchResult("", self.links), "题目", "")

    def test_zero_recovery_and_original_text(self):
        with patch("scripts.gen.gemini.research_with_search",
                   side_effect=[ResearchResult(""), ResearchResult("text", self.links)]) as search:
            _, pool = special_evidence.retrieve(search, "题目", "")
            self.assertEqual(search.call_count, 2)
        for params in ({}, {"kind": "转述"}, {"quote": "made up quote"}, {"verdict": "冲突"}):
            with patch.object(meeting_audit, "generate_json", side_effect=lambda *a, **kw: self.review(*a, **kw, **params)):
                self.assertEqual(bool(special_evidence.verify(self.doc, pool)), bool(params))
        self.doc["sources"][0]["url"] = "https://example.org/never-returned"
        self.assertTrue(special_evidence.verify(self.doc, pool))


class ReviewedChartPublicationTests(unittest.TestCase):
    def test_reviewed_charts_are_in_generated_site(self):
        root = Path(__file__).resolve().parents[1]
        plan = json.loads((root / "data/plans/2027-01-02.charts.json").read_text())
        feed = json.loads((root / "docs/feed.json").read_text())
        self.assertEqual(len(plan["charts"]), 25)
        for chart in plan["charts"]:
            bid = chart["url"].rsplit("/", 1)[1]
            with self.subTest(blob=bid):
                name = feed["blobs"][bid]
                self.assertEqual(name, bid + ".svg")
                self.assertEqual((root / "docs/_blob" / name).read_bytes(),
                                 (root / "assets/blob" / name).read_bytes())
        self.assertEqual((root / "docs/precharts/index.html").read_bytes(),
                         (root / "assets/precharts/index.html").read_bytes())
