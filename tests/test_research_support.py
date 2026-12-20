import unittest
from scripts.gen.research_support import desk_support, match_topics, topics


class DeskTest(unittest.TestCase):
    def test_topics(self):
        self.assertEqual(len({r["id"] for r in topics()}), len(topics()))
        for row in topics():
            self.assertEqual(match_topics(" ".join(row["terms"]))[0]["id"], row["id"])
            self.assertTrue(all(row.get(k) for k in ("primary", "method", "limit", "question")))

    def test_limits(self):
        self.assertFalse(match_topics("rapid capital carriage"))
        self.assertEqual(match_topics("34GW，数据中心并网与实际交付")[0]["id"], "delivery")
        self.assertIn("期末余额", desk_support("special", "GPU 质押融资额度和债务"))
        self.assertIn("验收", desk_support("issue", "制造业机器人产线"))
        self.assertIn("暂未匹配", desk_support("plan", ""))

    def test_private_content_never_echoed(self):
        for stage in ("plan", "special", "issue"):
            text = desk_support(stage, "https://private.invalid/secret?token=abc 算力园区")
            self.assertNotIn("private.invalid", text)
            self.assertNotIn("abc", text)
            self.assertIn("不能作为事实来源", text)
