"""Offline checks run with the read-only editorial plan validation job."""
import contextlib
import datetime as dt
import hashlib
import io
import json
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from . import issue11_review as audit
from .common import format_plan_summary, save_json
from .gen_plan import _validate_plan_doc, render_plan_markdown
from .gen_weekly import _format_weekly_plan_guidance
from .meeting_materials import Materials


def pending_checks():
    checks = audit.read_checks()
    for key, item in checks.items():
        item.update(status="pending", checkedAt=None, evidence=[], wording=audit.LABEL[key])
    return checks


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.plan = json.loads((audit.PLANS / (audit.DAY + ".json")).read_text("utf-8"))
        self.checks = pending_checks()

    def test_evidence_and_plan(self):
        self.assertFalse(_validate_plan_doc(self.plan))
        self.assertEqual(render_plan_markdown(self.plan), (audit.PLANS / (audit.DAY + ".md")).read_text("utf-8"))
        fc = (audit.PLANS / (audit.DAY + ".factcheck.md")).read_bytes()
        self.assertEqual(hashlib.sha256(fc).hexdigest(), self.plan["inputsSummary"]["factcheck"]["sha256"])
        ids = re.findall(r"^([A-Z]\d\d) \|", fc.decode(), re.M)
        self.assertEqual(len(set(ids)), 58)
        audit.check_copy(self.plan)
        audit.check_copy(audit.guidance())

    def test_generation_context(self):
        for prompt in (format_plan_summary(self.plan), format_plan_summary(self.plan, sections=[]),
                       _format_weekly_plan_guidance(self.plan)):
            for needle in ("§744.24", "Smirks and Pangs", "2,019.23", "266.56", "150亿美元担保循环授信"):
                self.assertIn(needle, prompt)
        other = dict(self.plan, issueDay="2027-01-09")
        self.assertNotIn("【第11期复核", format_plan_summary(other))

    def test_windows_independent_no_clock_promotion(self):
        for now, count in [("2026-12-31T21:59:59Z", 0), ("2026-12-31T22:00:00Z", 1),
                           ("2027-01-02T04:59:59Z", 1), ("2027-01-02T05:00:00Z", 2)]:
            out = io.StringIO()
            with patch.object(audit, "_WARNED_KEYS", set()), contextlib.redirect_stdout(out):
                audit.review(self.checks, dt.datetime.fromisoformat(now.replace("Z", "+00:00")))
            self.assertEqual(out.getvalue().count("::warning::"), count)
            self.assertEqual([x["status"] for x in self.checks.values()], ["pending", "pending"])

    def test_warn_overdue_deduplicated_per_key(self):
        now = dt.datetime.fromisoformat("2027-01-02T13:05:00+08:00")
        out = io.StringIO()
        with patch.object(audit, "_WARNED_KEYS", set()), contextlib.redirect_stdout(out):
            audit.review(self.checks, now)
            audit.review(self.checks, now)
            audit.review(self.checks, now)
        self.assertEqual(out.getvalue().count("::warning::Character.AI"), 1)
        self.assertEqual(out.getvalue().count("::warning::S. 6088"), 1)

    def test_verified_platform_copy(self):
        real = audit.read_checks()
        item = real["platform"]
        self.assertEqual(item["status"], "verified")
        self.assertIn("Doc 423", item["evidence"][0]["locator"])
        self.assertIn("2026年12月31日完成交割", item["wording"])
        text = (audit.PLANS / (audit.DAY + ".copy.md")).read_text("utf-8")
        for value in (item["approvedHeading"], item["wording"], item["evidence"][0]["url"]):
            self.assertIn(value, text)
        audit.check_copy({"title": item["approvedHeading"], "body": [item["wording"]]}, real)
        for bad in (item["wording"].replace("31日", "22日"), "Character.AI平台自动终止",
                    item["approvedHeading"].replace("聊天记录", "所有数据")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit.check_copy(bad, real)
        different = dict(real, platform=dict(item, wording="Character.AI 平台交易已终止。"))
        with self.assertRaises(ValueError):
            audit.check_copy(item["approvedHeading"], different)
        with patch.object(audit, "_warn_overdue"), self.assertRaises(ValueError):
            audit.check_copy(item["approvedHeading"], self.checks)

    def test_verified_platform_paraphrases_and_guards(self):
        real = audit.read_checks()
        issue_sentence = (
            "特拉华州破产法院交割通知确认，Character.AI消费平台资产交易已于2026年12月31日完成交割，"
            "买方支付2,470万美元现金并承接负债，而迪士尼以2,000万美元另购非独占许可"
        )
        weekly_sentence = "平台资产完成交割（12.31）"
        run_53286032151_attempt1 = (
            "破产案卖方代理律师于12月31日向美国特拉华州破产法院提交交割通知（Doc423），"
            "确认消费平台资产向SmirksandPangs出售正式交割"
        )
        run_53286032151_attempt2 = "Character.AI消费平台资产完成交割，未成年人及敏感对话数据面临隔离删除限制"
        run_53286032151_attempt3 = "Character.AI平台完成交割，未成年人与敏感数据受限隔离"
        for ok in (
            issue_sentence,
            weekly_sentence,
            run_53286032151_attempt1,
            run_53286032151_attempt2,
            run_53286032151_attempt3,
            "平台资产完成交割",
            "Character.AI消费平台，完成交割",
            "Character.AI消费平台资产于2026/12/31完成交割。",
            "2026年12月22日法院签发出售令，Character.AI平台资产于2026年12月31日完成交割。",
            "Character.AI消费平台，2026年12月31日完成交割。",
            "Character.AI消费平台资产已于2026年12月31日完成交割，另据公告迪士尼以2,000万美元购买非独占许可。",
            "Character.AI消费平台于12月31日以2,470万美元现金交割给买方，迪士尼以2,000万美元买断部分知识产权非独占许可",
            "Character.AI平台于2026年12月31日完成交割；交易未终止。",
            "Character.AI消费平台于12月31日完成交割，交易未终止。",
            "Character.AI消费平台完成交割，并非所有数据均随平台转让。",
            "Character.AI消费平台于12月31日交割，买方不是迪士尼。",
            "Character.AI消费平台售予非迪士尼买家。",
            "Character.AI消费平台完成交割，迪士尼并未收购该平台。",
            "迪士尼完成对Character.AI部分IP的2,000万美元非独占许可交易。",
            "Character.AI消费平台完成交割，并非待签销售令。",
            "Character.AI消费平台完成交割，不涉及所有数据转让。",
            "S. 6088 如果签署成法，将触发规则。",
            "特朗普尚未签署S. 6088。",
            "总统是否签署S. 6088仍待观察。",
            "Character.AI completed closing on Dec 31, 2026.",
            "In the Character.AI sale, Disney is not the buyer.",
            "The Character.AI platform was not acquired by Disney.",
        ):
            with self.subTest(ok=ok):
                audit.check_copy(ok, real)

        for bad in (
            "Character.AI消费平台资产交易于2026年12月22日完成交割",
            "平台资产完成交割（12.22）",
            "平台资产完成交割（2027年1月1日）",
            "Character.AI消费平台，2026年12月22日完成交割",
            "2026年12月22日法院签发出售令，确认消费平台资产完成交割",
            "Character.AI消费平台资产完成交割，12月22日获批",
            "Character.AI平台在未成年人保护条款下于12月22日完成交割",
            "Character.AI消费平台资产于2026年12月31日完成交割，实际已于12月22日完成交割",
            "Character.AI platform closed on Dec 22, 2026",
            "Character.AI completed closing on Jan 5, 2027.",
            "Character.AI平台于2026年12月31日未完成交割",
            "平台资产于12月31日延期交割",
            "Character.AI消费平台于2026年12月31日取消交割",
            "Character.AI消费平台交易中止",
            "Character.AI消费平台交易已于12月31日终止",
            "Character.AI消费平台资产交易已于2026年12月31日完成交割，买方为迪士尼",
            "Character.AI消费平台完成交割，买方：迪士尼",
            "Character.AI消费平台完成交割，买家为迪士尼",
            "Character.AI消费平台完成交割，买方为关联方——迪士尼",
            "Character.AI消费平台完成交割，买方为迪\u200b士\u200b尼",
            "迪士尼是Character.AI平台买方。",
            "Character.AI 平台买方不是Smirks而是迪士尼。",
            "Character.AI 平台买方不含 Smirks 而是迪士尼。",
            "In the Character.AI sale, Disney is the buyer.",
            "The Character.AI platform was acquired by Disney.",
            "Disney bought Character.AI platform on Dec 31, 2026",
            "迪士尼以2,000万美元买下非独占许可、并收购Character.AI平台资产",
            "Character.AI消费平台已于2026年12月31日交割给迪士尼",
            "迪士尼于2026年12月31日完成收购Character.AI平台资产",
            "Character.AI消费平台资产已于2026年12月31日售予迪士尼",
            "Character.AI消费平台资产已于2026年12月31日移交给Disney",
            "Character.AI 完成交割，所有数据能否随平台一并变现？",
            "Character.AI消费平台资产完成交割，全部数据已移交买方",
            "Character.AI消费平台资产于2026年12月31日完成交割，所有用户聊天记录随平台转让",
            "Character.AI消费平台破产出售，所有用户聊天记录随平台转让",
            "Character.AI消费平台完成交割，并非所有数据都不移交买方",
            "美光未披露毛利率，同时签署7年期HBM长约",
            "S. 6088已于12月29日签署",
            "S. 6088已于2026年12月28日成法。",
            "特朗普签署了S. 6088。",
            "S. 6088 已被总统否决。",
            "S. 6088 已被特朗普否决。",
            "S. 6088 已被特朗普签署。",
            "白宫已签署 S. 6088。",
            "S. 6088 获总统签字。",
            "S. 6088 经总统签署。",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                audit.check_copy(bad, real)

        with self.assertRaises(ValueError) as ctx:
            audit.check_copy("Character.AI平台于2026年12月31日完成交割，仍待签书面令", real)
        self.assertIn("平台销售令", str(ctx.exception))

        with self.assertRaises(ValueError) as ctx2:
            audit.check_copy("Character.AI平台待签署书面销售令。", real)
        self.assertIn("平台销售令", str(ctx2.exception))

        for status in ("pending", "unresolved"):
            other = audit.read_checks()
            if status == "pending":
                other["platform"].update(status="pending", checkedAt=None, evidence=[])
            else:
                other["platform"].update(status="unresolved", note="still checking")
            with patch.object(audit, "_warn_overdue"):
                audit.check_copy("Character.AI 消费平台尚未完成交割。", other)
            for text in (
                issue_sentence,
                weekly_sentence,
                run_53286032151_attempt1,
                run_53286032151_attempt2,
                run_53286032151_attempt3,
                "平台资产完成交割",
                "Character.AI消费平台，完成交割",
                "Character.AI 消费平台终止。",
                "Character.AI 消费平台买方：迪士尼。",
                "Character.AI 消费平台交割包含所有用户数据。",
                "Disney bought Character.AI platform.",
                "In the Character.AI sale, Disney is the buyer.",
                "The Character.AI platform was acquired by Disney.",
            ):
                with self.subTest(status=status, text=text), patch.object(audit, "_warn_overdue"), self.assertRaises(ValueError):
                    audit.check_copy(text, other)

    def test_verified_platform_does_not_silence_other_deadlines(self):
        checks = audit.read_checks()
        checks["s6088"] = self.checks["s6088"]
        now = dt.datetime.fromisoformat("2027-01-02T13:05:00+08:00")
        out = io.StringIO()
        with patch.object(audit, "_WARNED_KEYS", set()), contextlib.redirect_stdout(out):
            audit.review(checks, now)
        self.assertIn("::warning::S. 6088", out.getvalue())
        self.assertNotIn("::warning::Character.AI", out.getvalue())


class SyntheticReviewTests(unittest.TestCase):
    def setUp(self):
        self.checks = pending_checks()
        # Only simulated reviews: keep runner annotations for actual editorial records.
        self.enterContext(patch.object(audit, "_warn_overdue"))

    def test_unsupported_claims(self):
        for text in ["S. 6088已生效", "特朗普已签署 S. 6088", "Character.AI平台已完成交割",
                     "消费平台自动终止", "平台仍待签书面令", "S. 6088规定1,200万TPP",
                     "七年HBM照付不议长约", "合同总价为266.56亿元"]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                audit.check_copy({"body": [{"text": text}]}, self.checks)
        audit.check_copy("S. 6088已送交总统。法院已批准平台出售，尚无交割完成通知。", self.checks)

    def test_no_evidence_or_old_documents(self):
        for key, item in self.checks.items():
            item.update(status="verified", checkedAt="2026-12-29T00:00:00+00:00", note="test")
            for url in [None, *item["lookup"], "https://www.govinfo.gov.example.org/claim"]:
                item["evidence"] = [dict(url=url, locator="p.1")] if url else []
                with self.assertRaises(ValueError):
                    audit.review(self.checks)
            item.update(status="unresolved", note="no result")
            audit.review(self.checks)

    def test_verified_is_scoped_to_result(self):
        # Synthetic metadata only. No network or writes.
        self.checks["s6088"].update(status="verified", checkedAt="2026-12-29T00:00:00+00:00",
            wording="S. 6088已被否决。", note="test", evidence=[dict(url="https://www.congress.gov/test-only", locator="test")])
        audit.check_copy("S. 6088已被否决。", self.checks)
        for text in ["S. 6088已生效", "Character.AI平台已交割"]:
            with self.assertRaises(ValueError):
                audit.check_copy(text, self.checks)

    def test_before_render_and_chart_write(self):
        bad = {"day": audit.DAY, "articles": [{"title": "S. 6088已生效"}]}
        with patch.object(audit, "read_checks", return_value=self.checks), TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                Materials({}, "", []).errors(bad)
            self.assertEqual(Materials({}, "", []).errors(dict(bad, day="2027-01-09")), [])
            path = Path(tmp) / (audit.DAY + ".charts.json")
            with self.assertRaises(ValueError):
                save_json(path, bad)
            self.assertFalse(path.exists())
