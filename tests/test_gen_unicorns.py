"""Regression tests for scripts.gen.gen_unicorns dedup, changelog, week merge, and charts dedup."""
from __future__ import annotations

import copy
from datetime import date
import unittest

from scripts.gen import gen_unicorns as gu


class TestGenUnicornsDedupAndChangelog(unittest.TestCase):
    def _sample_state(self):
        doc = {
            "asOf": "2026年12月23日",
            "updatedAt": "2026-12-23T10:00:00Z",
            "count": 2,
            "fx": {"USD": 1.0, "CNY": 6.7069},
            "graduated": [],
            "changelog": [{"date": "2026-12-23", "text": "初始记录"}],
            "week": {
                "range": "12月11日—12月23日",
                "items": [
                    {
                        "name": "Plaud",
                        "what": "AI 录音硬件",
                        "deal": "完成 7300 万美元 A 轮（12/21）",
                        "tag": "新晋",
                        "src": {"label": "S1", "url": "https://example.com/plaud", "level": "媒体转述"},
                    },
                    {
                        "name": "中科第五纪",
                        "what": "具身大脑",
                        "deal": "连续完成 A3 及 Pre-B 轮（12/21）",
                        "tag": "新晋",
                        "src": {"label": "S2", "url": "https://example.com/zk", "level": "媒体转述"},
                    },
                    {
                        "name": "OldCo",
                        "what": "旧条目",
                        "deal": "B 轮（12/10）",
                        "tag": "新晋",
                        "src": {"label": "S3", "url": "https://example.com/old", "level": "媒体转述"},
                    },
                ],
            },
        }
        roster = [
            {
                "name": "Plaud",
                "region": "海外",
                "country": "美国",
                "layer": "应用",
                "what": "AI 录音硬件",
                "orig": {"amount": 10.0, "currency": "USD"},
                "val": "超 10 亿美元",
                "valUsd": 10.0,
                "basis": "投后",
                "date": "2026.12",
                "round": "A 轮 7300 万美元",
                "higher": "",
                "status": "新晋",
                "note": "",
                "added": "2026-12-23",
                "src": {"label": "S1", "url": "https://example.com/plaud", "level": "媒体转述"},
            },
            {
                "name": "中科第五纪",
                "region": "中国",
                "country": "中国",
                "layer": "具身智能",
                "what": "具身大脑",
                "orig": {"amount": 10.0, "currency": "USD"},
                "val": "超 10 亿美元",
                "valUsd": 10.0,
                "basis": "投后",
                "date": "2026.12",
                "round": "A3/Pre-B",
                "higher": "",
                "status": "新晋",
                "note": "",
                "added": "2026-12-23",
                "src": {"label": "S2", "url": "https://example.com/zk", "level": "媒体转述"},
            },
            {
                "name": "OldCo",
                "region": "海外",
                "country": "美国",
                "layer": "应用",
                "what": "旧条目",
                "orig": {"amount": 12.0, "currency": "USD"},
                "val": "12 亿美元",
                "valUsd": 12.0,
                "basis": "投后",
                "date": "2026.12",
                "round": "B 轮",
                "higher": "",
                "status": "新晋",
                "note": "",
                "added": "2026-12-10",
                "src": {"label": "S3", "url": "https://example.com/old", "level": "媒体转述"},
            },
        ]
        excluded = []
        return doc, roster, excluded

    def test_duplicate_add_skipped_and_changelog_deterministic(self):
        doc, roster, excluded = self._sample_state()
        patch = {
            "add": [
                {
                    "name": "Plaud",
                    "region": "海外",
                    "country": "美国",
                    "layer": "应用",
                    "what": "端侧AI录音硬件",
                    "orig": {"amount": 10.0, "currency": "USD"},
                    "val": "超 10 亿美元",
                    "valUsd": 10.0,
                    "basis": "投后",
                    "date": "2026.12",
                    "round": "A轮",
                    "added": "2026-12-26",
                    "src": {"label": "TradedVC", "url": "https://traded.co/plaud", "level": "第三方可核实"},
                }
            ],
            "exclude": [
                {
                    "name": "Nyobolt",
                    "reason": "电池储能硬件制造，非核心AI标的",
                    "src": {"label": "News", "url": "https://example.com/nyobolt"},
                }
            ],
            "week": {
                "range": "12月19日—12月26日",
                "items": [
                    {
                        "name": "Plaud",
                        "what": "端侧AI录音硬件",
                        "deal": "完成7300万美元A轮（12/21）",
                        "tag": "新晋",
                        "src": {"label": "TradedVC", "url": "https://traded.co/plaud", "level": "第三方可核实"},
                    }
                ],
            },
            # Even if LLM emits wrong count in changelog_text, deterministic builder overrides it
            "changelog_text": "新增 1 家（Plaud）",
        }

        new_doc, new_roster, new_excl, summary = gu.apply_patch(
            copy.deepcopy(doc), copy.deepcopy(roster), copy.deepcopy(excluded), patch, date(2026, 12, 26)
        )

        self.assertEqual(summary["added"], [])
        self.assertEqual(summary["updated"], [])
        self.assertEqual(summary["skipped_existing"], ["Plaud"])
        self.assertEqual(summary["excluded_added"], ["Nyobolt"])
        self.assertEqual(len(new_roster), 3)

        # Original added date for Plaud preserved
        plaud = next(x for x in new_roster if x["name"] == "Plaud")
        self.assertEqual(plaud["added"], "2026-12-23")

        # OldCo aged out after 14 days
        oldco = next(x for x in new_roster if x["name"] == "OldCo")
        self.assertEqual(oldco["status"], "在册")

        # Changelog reflects actual 0 additions and mentions skipped Plaud & excluded Nyobolt
        cl = new_doc["changelog"][0]["text"]
        self.assertTrue(cl.startswith("新增 0 家；估值更新 0 家；毕业 0 家"))
        self.assertIn("未列入新增 1 家（Nyobolt：电池储能硬件制造，非核心AI标的）", cl)
        self.assertIn("已收录未重复计入：Plaud", cl)

        # week.items preserves in-window 中科第五纪 (12/21) and drops out-of-window OldCo (12/10)
        wk_names = [it["name"] for it in new_doc["week"]["items"]]
        self.assertEqual(wk_names, ["Plaud", "中科第五纪"])

    def test_charts_row_dedup_within_30_days(self):
        existing_rows = [
            {"name": "Plaud", "date": "2026-12-21", "round": "A 轮", "valuation_yi": 10.0}
        ]
        dup_item = {"name": "Plaud", "date": "2026-12-26", "round": "A轮", "valuation_yi": 10.0}
        new_round_item = {"name": "Plaud", "date": "2027-03-01", "round": "B 轮", "valuation_yi": 25.0}

        self.assertTrue(gu._charts_row_is_duplicate(dup_item, existing_rows))
        self.assertFalse(gu._charts_row_is_duplicate(new_round_item, existing_rows))


if __name__ == "__main__":
    unittest.main()
