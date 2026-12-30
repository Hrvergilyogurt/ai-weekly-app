"""Unit tests for the Monday Editorial Planning Meeting mechanism."""
from __future__ import annotations

import copy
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

from scripts import build as site_build
from scripts.gen import (
    common,
    gen_brief,
    gen_dchart,
    gen_issue,
    gen_plan,
    gen_special,
    meeting_audit,
    gen_weekly,
    run as gen_run,
)
from scripts.gen.gemini import SourceLink, _sanitize_schema_for_gemini


def _make_sample_plan(
    *,
    issue_day: str = "2026-12-19",
    issue_no: int = 9,
    meeting_day: str = "2026-12-14",
    status: str = "draft",
    special_selected: str = "primary",
    editorial_notes: str = "",
) -> dict:
    columns = []
    for idx, sec in enumerate(gen_plan.FIXED_SECTIONS_18, start=1):
        columns.append(
            {
                "section": sec,
                "workingTitle": f"{sec}独立测试选题标题{idx:02d}",
                "angle": f"针对{sec}栏目的独立切入角度与事实核验边界说明，确保绝不与封面撞题。",
                "module": f"课程模块{((idx - 1) % 8) + 1} · {((idx - 1) % 8) + 1}.1",
                "flexibility": "fixed" if idx <= 4 else ("adaptable" if idx <= 12 else "open"),
                "watchDuringWeek": f"跟踪{sec}周中最新财报与公告",
            }
        )
    return {
        "issueDay": issue_day,
        "issueNo": issue_no,
        "meetingDay": meeting_day,
        "weekRange": "12月12日—12月18日",
        "status": status,
        "editorialNotes": editorial_notes,
        "generated": {"at": "2026-12-14T01:15:00Z", "by": common.GENERATOR_BY},
        "updatedAt": "2026-12-14T09:15:00+08:00",
        "inputsSummary": {
            "prevIssueDay": "2026-12-12",
            "prevIssueNo": 8,
            "prevTheme": "上期测试主题",
            "briefDays": ["2026-12-12", "2026-12-13", "2026-12-14"],
            "chartsAsOf": "2026-12-14",
            "activeWatchers": ["watch-ai-capex", "watch-midterms-ai"],
            "recentSpecials": ["ai-compute-inflection"],
        },
        "theme": "算力基建转向电力与政策双约束，验证商业兑现与信用扩张边界",
        "coverStory": {
            "workingTitle": "封面故事独立测试选题标题01",
            "hypothesis": "美国数据中心暂停法案听证会与中国国产非GPU出货超车标志着算力竞赛进入物理与政策双约束周期。",
            "module": "课程模块二 · 2.2",
            "keyDataToVerify": ["美参院听证会涉及的GW装机规模", "国内非GPU加速卡年度出货占比"],
            "falsificationCriteria": "若周四参院听证会延期或核心条款撤回，则切换至云厂商推理毛利视角。",
            "backupAngle": "云厂商自研ASIC与GPU推理单位成本对比",
            "coverArtConcept": "高压电网塔与芯片晶圆交错的三色版画",
            "relatedTrackers": ["watch-ai-capex", "watch-midterms-ai"],
        },
        "special": {
            "targetDay": "2026-12-16",
            "selected": special_selected,
            "primary": {
                "workingTitle": "美国数据中心暂停法案与电力审批博弈深度拆解",
                "suggestedSlug": "dc-moratorium-hearing",
                "angle": "从美参院听证会切入，拆解2026—2028年北美AI数据中心并网与融资节奏的实质影响。",
                "module": "课程模块七 · 7.1",
                "tracker": "watch-midterms-ai",
                "keyQuestions": ["法案在两院通过的现实概率有多高？", "哪些新云与电力开发商敞口最大？"],
                "mustCheckData": ["PJM容量拍卖最新清算价", "受影响州在建数据中心GW数"],
                "promoteToIssueSection": "行业分析",
            },
            "backups": [
                {
                    "workingTitle": "海光深算四号与国产非GPU加速器生态突围",
                    "suggestedSlug": "china-non-gpu-shift",
                    "angle": "结合光合组织大会，评估国产加速器在推理与训练两端的真实替代进度与软件栈瓶颈。",
                    "module": "课程模块二 · 2.4",
                    "tracker": "watch-ai-capex",
                    "keyQuestions": ["非GPU出货反超的统计口径是什么？", "大厂内部推理迁移比例达到多少？"],
                    "mustCheckData": ["国内加速卡出货量拆分", "主要国产芯片互联带宽参数"],
                    "promoteToIssueSection": "深度",
                }
            ],
        },
        "weeklyGuidance": {
            "focusThemes": ["北美数据中心电力与监管听证会", "中国国产算力生态大会"],
            "watchSegments": [
                {"seg": "能源与数据中心", "reason": "关注美参院听证会及北美并网排队进展"},
                {"seg": "中国 AI 产业链", "reason": "跟踪光合组织大会与国产芯片新品发布"},
            ],
            "bubbleWatch": [
                {"dim": "debt", "checkpoint": "核查新云厂商私募信贷利差是否继续走阔"},
                {"dim": "crowd", "checkpoint": "跟踪费城半导体指数周度资金净流向"},
            ],
            "calendarEvents": [
                {"date": "12.16", "event": "光合组织大会", "watch": "海光深算四号与国产互联生态进展"},
                {"date": "12.17", "event": "美参院AI数据中心暂停法案听证会", "watch": "两党议员对电力成本分摊的表态"},
            ],
        },
        "columns": columns,
        "dailyGuidance": {
            "briefPriorities": ["优先跟踪北美数据中心电力审批与听证会动态", "跟踪国产算力新品与大厂采购"],
            "dchartIdeas": ["北美各州数据中心在建GW与电网备用率对比", "中美AI推理Token价格季度走势"],
            "watchPriorities": ["更新 watch-midterms-ai 参院听证会节点"],
        },
        "nextPreviewIdeas": ["下周跟踪台积电先进封装CoWoS年度扩产指引", "关注年底大模型API价格战新动向"],
        "sources": [
            {
                "label": "路透社：美参院安排数据中心能耗听证会（2026-12-13）",
                "url": "https://www.reuters.com/technology/example-dc-hearing",
                "level": "媒体转述",
            }
        ],
    }


class TestCommonDateAndIssueHelpers(unittest.TestCase):
    def test_issue_saturday_all_seven_weekdays(self):
        # 2026-12-13 (Sun) through 2026-12-19 (Sat) all map to 2026-12-19 (Sat)
        expected = dt.date(2026, 12, 19)
        for offset in range(7):
            d = dt.date(2026, 12, 13) + dt.timedelta(days=offset)
            with self.subTest(day=d.isoformat(), weekday=d.weekday()):
                self.assertEqual(common.issue_saturday(d), expected)
        # Next Sunday 2026-12-20 maps to 2026-12-26
        self.assertEqual(common.issue_saturday(dt.date(2026, 12, 20)), dt.date(2026, 12, 26))

    def test_next_issue_no_before_and_after_publication(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            issues_dir = td_path / "issues"
            issues_dir.mkdir()
            with mock.patch.object(common, "DATA_DIR", td_path):
                # Empty repo falls back to 1
                self.assertEqual(common.next_issue_no(dt.date(2026, 12, 19)), 1)

                # Latest issue is No. 8 (2026-12-12)
                (issues_dir / "2026-12-12.json").write_text(json.dumps({"no": 8, "day": "2026-12-12"}), encoding="utf-8")
                # Before next issue published -> 9
                self.assertEqual(common.next_issue_no(dt.date(2026, 12, 19)), 9)
                # For already-published issue Saturday -> returns its own no (8)
                self.assertEqual(common.next_issue_no(dt.date(2026, 12, 12)), 8)

    def test_load_editorial_plan_and_format_summary(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            with mock.patch.object(common, "DATA_DIR", td_path):
                # Missing plan -> None
                self.assertIsNone(common.load_editorial_plan(dt.date(2026, 12, 16)))

                plans_dir = td_path / "plans"
                plans_dir.mkdir()
                plan = _make_sample_plan(editorial_notes="本周重点盯紧电力审批听证会")
                (plans_dir / "2026-12-19.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

                # Wednesday 2026-12-16 resolves to 2026-12-19.json
                loaded = common.load_editorial_plan(dt.date(2026, 12, 16))
                self.assertIsNotNone(loaded)
                assert loaded is not None
                self.assertEqual(loaded["issueNo"], 9)

                summary = common.format_plan_summary(loaded, sections=["深度", "行业分析"])
                self.assertIn("本周重点盯紧电力审批听证会", summary)
                self.assertIn("[深度]", summary)
                self.assertIn("[行业分析]", summary)
                self.assertNotIn("[本周独角兽]", summary)

                # Invalid JSON -> None
                (plans_dir / "2026-12-26.json").write_text("{bad json", encoding="utf-8")
                self.assertIsNone(common.load_editorial_plan(dt.date(2026, 12, 23)))


class TestPlanSchemaAndGeminiSanitizer(unittest.TestCase):
    def test_plan_schema_has_no_ref_or_defs_and_sanitizes_for_gemini(self):
        raw_text = (common.SCHEMAS_DIR / "plan.json").read_text("utf-8")
        self.assertNotIn('"$ref"', raw_text)
        self.assertNotIn('"$defs"', raw_text)

        schema = common.load_schema("plan")
        sanitized = _sanitize_schema_for_gemini(schema)
        self.assertIsInstance(sanitized, dict)
        self.assertNotIn("$schema", sanitized)
        self.assertNotIn("title", sanitized)
        self.assertIn("properties", sanitized)
        self.assertIn("special", sanitized["properties"])
        self.assertIn("primary", sanitized["properties"]["special"]["properties"])

    def test_valid_and_invalid_plan_documents(self):
        valid = _make_sample_plan()
        self.assertEqual(common.validate_against_schema("plan", valid), [])

        # Missing required field
        missing_theme = copy.deepcopy(valid)
        del missing_theme["theme"]
        self.assertTrue(any("theme" in e for e in common.validate_against_schema("plan", missing_theme)))

        # Invalid status enum
        bad_status = copy.deepcopy(valid)
        bad_status["status"] = "published"
        self.assertTrue(common.validate_against_schema("plan", bad_status))

        # Invalid special.selected enum
        bad_sel = copy.deepcopy(valid)
        bad_sel["special"]["selected"] = "backup_9"
        self.assertTrue(common.validate_against_schema("plan", bad_sel))


class TestGenPlanModesAndValidation(unittest.TestCase):
    def test_gen_plan_does_not_truncate_course_outline(self):
        src = Path(gen_plan.__file__).read_text("utf-8")
        self.assertIn('load_spec("course_outline")', src)
        self.assertIsNone(re.search(r'load_spec\(["\']course_outline["\']\)\s*\[', src))
        self.assertIsNone(re.search(r'course_outline\s*\[', src))

    def test_validate_plan_doc_enforces_18_sections_and_anti_duplication(self):
        valid = _make_sample_plan()
        self.assertEqual(gen_plan._validate_plan_doc(valid), [])

        # Missing a fixed section (replace one section with duplicate)
        missing_sec = copy.deepcopy(valid)
        missing_sec["columns"][-1]["section"] = "社论"
        errs = gen_plan._validate_plan_doc(missing_sec)
        self.assertTrue(any("本周辟误" in e for e in errs))

        # Duplicate workingTitle between 深度 and 封面故事
        dup = copy.deepcopy(valid)
        for col in dup["columns"]:
            if col["section"] == "深度":
                col["workingTitle"] = dup["coverStory"]["workingTitle"]
        dup_errs = gen_plan._validate_plan_doc(dup)
        self.assertTrue(any("深度" in e and "封面故事" in e for e in dup_errs))

    def test_plan_revise_approve_lock_sync_lifecycle(self):
        sample = _make_sample_plan()
        revised = copy.deepcopy(sample)
        revised["theme"] = "修订后总主题：电力约束叠加国产算力商业化加速验证"
        revised["editorialNotes"] = "按主编意见强化国产算力与电力并网对比"

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            issue_body_path = td_path / "issue_body.md"
            fake_research = SimpleNamespace(
                text="调研纪要文本",
                sources=[SourceLink(title="Reuters: Hearing", url="https://www.reuters.com/technology/example")],
                queries=["AI data center"],
            )

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "DATA_DIR", td_path),
                mock.patch.object(gen_plan.plan_evidence, "primary_sources", return_value=[{"url": "https://example.org/news", "level": "企业披露", "label": "离线测试公告"}, {"url":"https://example.net/release","level":"第三方可核实","label":"测试版本发布"}]),
                mock.patch.object(gen_plan, "research_with_search", return_value=fake_research) as m_res,
                mock.patch.object(gen_plan, "generate_json", return_value=copy.deepcopy(sample)) as m_gen,
            ):
                # 1. mode=plan
                doc = gen_plan.generate_plan(
                    "2026-12-14",
                    mode="plan",
                    feedback="重点关注电力审批",
                    issue_body_out=str(issue_body_path),
                )
                self.assertEqual(doc["issueDay"], "2026-12-19")
                self.assertEqual(doc["status"], "draft")
                self.assertEqual(m_res.call_count, 1)
                self.assertEqual(m_gen.call_count, 1)
                json_file = td_path / "plans" / "2026-12-19.json"
                md_file = td_path / "plans" / "2026-12-19.md"
                self.assertTrue(json_file.exists())
                self.assertTrue(md_file.exists())
                self.assertTrue(issue_body_path.exists())
                md_text = md_file.read_text("utf-8")
                self.assertIn("https://github.com/Hrvergilyogurt/ai-weekly-app/edit/main/data/plans/2026-12-19.json", md_text)
                self.assertIn("editorial.yml", md_text)
                self.assertIn("dc-moratorium-hearing", md_text)

            # 2. mode=revise (preserves inputsSummary, updates updatedAt)
            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "generate_json", return_value=copy.deepcopy(revised)) as m_rev,
            ):
                rev_doc = gen_plan.generate_plan(
                    "2026-12-14",
                    mode="revise",
                    feedback="强化国产算力视角",
                    reviewer="Hrvergilyogurt",
                )
                self.assertEqual(m_rev.call_count, 1)
                self.assertEqual(rev_doc["theme"], revised["theme"])
                self.assertEqual(rev_doc["reviewedBy"], "Hrvergilyogurt")
                self.assertIn("updatedAt", rev_doc)

            # 3. mode=approve (deterministic, zero Gemini calls)
            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "generate_json", side_effect=AssertionError("must not call Gemini")),
                mock.patch.object(gen_plan, "research_with_search", side_effect=AssertionError("must not call Gemini")),
            ):
                app_doc = gen_plan.generate_plan(
                    "2026-12-14",
                    mode="approve",
                    feedback="同意按主选题推进",
                    reviewer="Hrvergilyogurt",
                )
                self.assertEqual(app_doc["status"], "confirmed")
                self.assertIn("同意按主选题推进", app_doc["editorialNotes"])
                self.assertIn("reviewedAt", app_doc)

                # 4. mode=lock (deterministic, zero Gemini calls)
                lock_doc = gen_plan.generate_plan(
                    "2026-12-14",
                    mode="lock",
                    feedback="锁定封面与特别报道",
                    reviewer="Hrvergilyogurt",
                )
                self.assertEqual(lock_doc["status"], "locked")
                self.assertIn("锁定封面与特别报道", lock_doc["editorialNotes"])

                # 5. mode=sync (deterministic, re-renders .md)
                md_file.unlink()
                sync_doc = gen_plan.generate_plan("2026-12-14", mode="sync")
                self.assertEqual(sync_doc["status"], "locked")
                self.assertTrue(md_file.exists())
                self.assertIn("`locked`", md_file.read_text("utf-8"))


class TestDownstreamIntegrationAndFallback(unittest.TestCase):
    def _fake_special_doc(self) -> dict:
        return {
            "title": "测试特别报道标题：北美数据中心电力审批博弈",
            "section": "特别报道 · 网站先发",
            "column": "特别报道",
            "issueLabel": "网站先发",
            "day": "2026-12-16",
            "asOf": "2026年12月16日",
            "updatedAt": "2026-12-16T10:00:00+08:00",
            "deck": "这是一段用于单元测试的导语，检验特别报道生成器在读取周一选题会框架与无计划回退时的完整行为。",
            "minutes": 12,
            "module": "课程模块七 · 7.1",
            "body": [{"t": "h", "text": "核心脉络"}, {"t": "p", "text": "测试正文段落内容。"}],
            "sources": [
                {
                    "label": "路透社：测试新闻（2026-12-16）",
                    "url": "https://www.reuters.com/technology/test-special",
                    "level": "媒体转述",
                }
            ],
        }

    def _special_sources(self, result):
        # Exercise the real six-source gate without external I/O or model credentials.
        result.sources.extend(SourceLink("fixture", f"https://example.org/item/{i}") for i in range(5))

        def fetch(url):
            return dict(text="reported facts " + url, chars=60, final=url, refs=[], sha256=url, status="待复核")

        def judge(prompt, **kwargs):
            statements, packet = json.loads(prompt.split("\n", 1)[1])
            return {"rows": [dict(id=r["id"], kind="一手", status="已比对", checks=[
                dict(field="special.body[1].text", claim=statements["special.body[1].text"],
                     quote="reported facts", verdict="支持")]) for r in packet]}

        self.enterContext(mock.patch.object(meeting_audit, "get_text", side_effect=fetch))
        self.enterContext(mock.patch.object(meeting_audit, "generate_json", side_effect=judge))
        return [dict(label="测试来源", url=link.url, level="第三方可核实") for link in result.sources]

    def test_gen_special_plan_skip_override_and_fallback(self):
        fake_res = SimpleNamespace(
            text="调研文本",
            sources=[SourceLink(title="Reuters", url="https://www.reuters.com/technology/test-special")],
            queries=["test"],
        )
        sources = self._special_sources(fake_res)
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "specials").mkdir()
            (td_path / "briefs").mkdir()
            (td_path / "plans").mkdir()

            # Case A: special.selected == "skip" -> zero Gemini calls
            skip_plan = _make_sample_plan(special_selected="skip")
            (td_path / "plans" / "2026-12-19.json").write_text(json.dumps(skip_plan, ensure_ascii=False), encoding="utf-8")
            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "research_with_search", side_effect=AssertionError("should skip")),
            ):
                slug, doc = gen_special.generate_special(day_str="2026-12-16", dry_run=True)
                self.assertEqual(slug, "")
                self.assertEqual(doc, {})

            # Case B: special.selected == "backup_1" -> injects backup_1 angle/slug/tracker
            bk_plan = _make_sample_plan(special_selected="backup_1", editorial_notes="务必核实国产互联带宽")
            (td_path / "plans" / "2026-12-19.json").write_text(json.dumps(bk_plan, ensure_ascii=False), encoding="utf-8")
            captured_prompts: list[str] = []

            def _cap_res(prompt, **kwargs):
                captured_prompts.append(prompt)
                return fake_res

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "research_with_search", side_effect=_cap_res),
                mock.patch.object(gen_special, "generate_json", return_value=dict(self._fake_special_doc(), sources=sources)),
            ):
                slug, doc = gen_special.generate_special(day_str="2026-12-16", dry_run=True)
                self.assertEqual(slug, "china-non-gpu-shift")
                self.assertEqual(doc.get("tracker"), "watch-ai-capex")
                self.assertIn("海光深算四号", captured_prompts[-1])
                self.assertIn("务必核实国产互联带宽", captured_prompts[-1])

                # Case C: CLI --topic overrides plan
                slug_cli, _ = gen_special.generate_special(
                    "自定义突发专题题目",
                    slug="custom-breaking",
                    day_str="2026-12-16",
                    dry_run=True,
                )
                self.assertEqual(slug_cli, "custom-breaking")
                self.assertIn("自定义突发专题题目", captured_prompts[-1])

            # Case D: No plan -> graceful fallback to auto-pick
            (td_path / "plans" / "2026-12-19.json").unlink()
            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "research_with_search", side_effect=_cap_res),
                mock.patch.object(gen_special, "generate_json", return_value=dict(self._fake_special_doc(), sources=sources)),
            ):
                gen_special.generate_special(day_str="2026-12-16", dry_run=True)
                self.assertIn("选定 1 个最值得写成深度", captured_prompts[-1])

    def test_gen_special_retries_issue11_check_copy_and_normalizes_meta(self):
        fake_res = SimpleNamespace(
            text="调研文本",
            sources=[SourceLink(title="GovInfo", url="https://www.govinfo.gov/content/pkg/BILLS-119s6088enr/html/BILLS-119s6088enr.htm")],
            queries=["S. 6088"],
        )
        sources = self._special_sources(fake_res)
        real_plan_path = Path(__file__).resolve().parents[4] / "data" / "plans" / "2027-01-02.json"
        real_plan = json.loads(real_plan_path.read_text("utf-8"))

        def _make_doc(text: str, **overrides) -> dict:
            d = self._fake_special_doc()
            d.update(
                day="2026-12-30",
                asOf="2026年12月30日",
                body=[{"t": "h", "text": "核心脉络"}, {"t": "p", "text": text}],
                sources=[
                    {
                        "label": "GovInfo：S. 6088 送签稿（2026-12-21）",
                        "url": "https://www.govinfo.gov/content/pkg/BILLS-119s6088enr/html/BILLS-119s6088enr.htm",
                        "level": "第三方可核实",
                    }
                ],
            )
            d["sources"] = sources
            d.update(overrides)
            return d

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            (td_path / "specials").mkdir()
            (td_path / "briefs").mkdir()
            (td_path / "plans").mkdir()
            (td_path / "plans" / "2027-01-02.json").write_text(
                json.dumps(real_plan, ensure_ascii=False), encoding="utf-8"
            )

            synth_prompts: list[str] = []
            responses = [
                _make_doc("S. 6088已生效，相关企业须立即遵从。", section="错误栏目", column="错误", minutes="15", tracker=""),
                _make_doc("美国国会已于12月21日将 S. 6088 送交总统，截稿时未取得后续正式处置文件。", section="错误栏目", column="错误", minutes=14.6, tracker=""),
            ]

            def _fake_gen(prompt, **kwargs):
                synth_prompts.append(prompt)
                return responses[len(synth_prompts) - 1]

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "research_with_search", return_value=fake_res),
                mock.patch.object(gen_special, "generate_json", side_effect=_fake_gen),
            ):
                slug, doc = gen_special.generate_special(day_str="2026-12-30", dry_run=True)

            self.assertEqual(slug, "export-controls-and-compute-debt")
            self.assertEqual(len(synth_prompts), 2)
            self.assertIn("【第11期硬门禁措辞红线", synth_prompts[0])
            self.assertIn("https://www.govinfo.gov/content/pkg/BILLS-119s6088enr/html/BILLS-119s6088enr.htm", synth_prompts[0])
            self.assertIn("法案处置未核", synth_prompts[1])
            self.assertEqual(doc["section"], "特别报道 · 网站先发")
            self.assertEqual(doc["column"], "特别报道")
            self.assertEqual(doc["tracker"], "watch-compute-supply")
            self.assertEqual(doc["minutes"], 15)

            # All 4 attempts failing check_copy must raise RuntimeError and write nothing.
            fail_prompts: list[str] = []

            def _always_bad(prompt, **kwargs):
                fail_prompts.append(prompt)
                return _make_doc("S. 6088已生效，相关企业须立即遵从。")

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "DATA_DIR", td_path),
                mock.patch.object(gen_special, "research_with_search", return_value=fake_res),
                mock.patch.object(gen_special, "generate_json", side_effect=_always_bad),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    gen_special.generate_special(day_str="2026-12-30", dry_run=False)
            self.assertEqual(len(fail_prompts), 4)
            self.assertIn("法案处置未核", str(ctx.exception))
            self.assertFalse((td_path / "specials" / "export-controls-and-compute-debt.json").exists())

    def test_gen_weekly_injects_plan_and_falls_back_cleanly(self):
        plan = _make_sample_plan(editorial_notes="重点核查新云私募信贷利差")
        formatted = gen_weekly._format_weekly_plan_guidance(plan)
        self.assertIn("重点核查新云私募信贷利差", formatted)
        self.assertIn("能源与数据中心", formatted)
        self.assertIn("debt", formatted)
        self.assertIn("光合组织大会", formatted)
        self.assertEqual(gen_weekly._format_weekly_plan_guidance(None), "")

    def test_gen_issue_preserves_collect_week_context_and_filters_batches(self):
        # Verify _collect_week_context still returns 2-tuple (ctx, dcharts)
        res = gen_issue._collect_week_context(dt.date(2026, 12, 12))
        self.assertIsInstance(res, tuple)
        self.assertEqual(len(res), 2)

        plan = _make_sample_plan(editorial_notes="主编硬指令：第09期严禁撞题")
        fake_res = SimpleNamespace(
            text="调研文本",
            sources=[SourceLink(title="Reuters", url="https://www.reuters.com/technology/test-issue")],
            queries=["test"],
        )
        captured_json_prompts: list[str] = []

        def _fake_gen_json(prompt, **kwargs):
            captured_json_prompts.append(prompt)
            if len(captured_json_prompts) == 1:
                return {
                    "theme": plan["theme"],
                    "front": {
                        "title": "卷首语测试标题",
                        "byline": "编者",
                        "paras": ["第一段测试正文。"],
                        "figures": [],
                    },
                }
            # Batch call: return minimal articles for the batch
            batch_idx = len(captured_json_prompts) - 2
            _, sec_pairs = gen_issue.ARTICLE_BATCHES[batch_idx]
            return {
                "articles": [
                    {
                        "section": s,
                        "column": c,
                        "title": f"{s}独立标题",
                        "deck": "导语测试",
                        "byline": "本刊产业组",
                        "minutes": 5,
                        "module": "课程模块一 · 1.1",
                        "body": [{"t": "p", "text": "正文测试。"}],
                        "sources": [
                            {
                                "label": "路透社：测试（2026-12-19）",
                                "url": "https://www.reuters.com/technology/test-issue",
                                "level": "媒体转述",
                            }
                        ],
                    }
                    for s, c in sec_pairs
                ]
            }

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            for sub in ("briefs", "dcharts", "weekly", "specials", "issues", "plans"):
                (td_path / sub).mkdir()
            (td_path / "plans" / "2026-12-19.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "research_with_search", return_value=fake_res),
                mock.patch.object(gen_issue, "generate_json", side_effect=_fake_gen_json),
            ):
                doc = gen_issue.generate_issue("2026-12-19", dry_run=True, skip_pdf=True)
                self.assertEqual(len(doc["articles"]), sum(len(pairs) for _, pairs in gen_issue.ARTICLE_BATCHES))
                # 1 front prompt + 1 prompt per production batch
                self.assertEqual(len(captured_json_prompts), 1 + len(gen_issue.ARTICLE_BATCHES))
                # Front prompt has editorialNotes & nextPreviewIdeas
                self.assertIn("主编硬指令：第09期严禁撞题", captured_json_prompts[0])
                self.assertIn("CoWoS", captured_json_prompts[0])
                # Deep-dive prompt has 深度 & anti-dup guard, but NOT 本周独角兽 (Batch 3)
                batch2_prompt = next(p for p in captured_json_prompts[1:] if "[深度]" in p)
                self.assertIn("[深度]", batch2_prompt)
                self.assertIn("防重硬约束", batch2_prompt)
                self.assertNotIn("[本周独角兽]", batch2_prompt)

    def test_gen_brief_and_gen_dchart_soft_guidance_and_fallback(self):
        plan = _make_sample_plan()
        brief_hint = gen_brief._format_brief_plan_hint(plan)
        self.assertIn("优先跟踪北美数据中心电力审批", brief_hint)
        self.assertEqual(gen_brief._format_brief_plan_hint(None), "")

        dchart_hint = gen_dchart._format_dchart_plan_hint(plan)
        self.assertIn("北美各州数据中心在建GW", dchart_hint)
        self.assertEqual(gen_dchart._format_dchart_plan_hint(None), "")

    def test_build_py_isolates_plans_from_public_feed(self):
        self.assertNotIn("plans", site_build.COLLECTIONS)
        feed_path = REPO_ROOT / "docs" / "feed.json"
        if feed_path.exists():
            feed = json.loads(feed_path.read_text("utf-8"))
            self.assertNotIn("plans", feed.get("files", {}))


class TestMultiArticle28Layout(unittest.TestCase):
    def _make_28_article_plan(self) -> dict:
        plan = _make_sample_plan(editorial_notes="对齐往期28篇标准版式，严守字数与配图配额")
        cols = []
        seq = 1
        for sec, count, _ in gen_plan.STANDARD_SECTION_QUOTAS:
            for k in range(1, count + 1):
                if sec == "封面故事":
                    t_chars = 7200
                    charts = ["北美算力GW需求曲线", "电力并网排队时长对比", "新云资本开支杠杆率"]
                elif sec == "深度":
                    t_chars = 5000
                    charts = [f"{sec}{k}-成本拆解图", f"{sec}{k}-产能爬坡图"]
                elif sec == "公司观察":
                    t_chars = 2400
                    charts = [f"{sec}{k}-收入增速图"]
                elif sec in ("行业分析", "资本市场", "AI算力产业链投资观察", "国产替代观察"):
                    t_chars = 3800
                    charts = [f"{sec}-图1", f"{sec}-图2"]
                elif sec == "图表精选":
                    t_chars = 2500
                    charts = ["引用dchart1", "引用dchart2", "引用dchart3", "引用dchart4"]
                elif sec == "人物":
                    t_chars = 4500
                    charts = []
                else:
                    t_chars = 2200
                    charts = []
                cols.append(
                    {
                        "section": sec,
                        "workingTitle": f"{sec}第{k}篇独立测试标题{seq:02d}",
                        "angle": f"针对{sec}第{k}篇的独立切入角度、关键论据与去重边界。",
                        "module": f"课程模块{((seq - 1) % 8) + 1} · {((seq - 1) % 8) + 1}.1",
                        "flexibility": "fixed" if sec in ("封面故事", "深度") else "adaptable",
                        "target_chars": t_chars,
                        "chart_ideas": charts,
                        "watchDuringWeek": f"跟踪{sec}第{k}篇周中动态",
                    }
                )
                seq += 1
        plan["columns"] = cols
        plan["coverStory"]["workingTitle"] = next(c["workingTitle"] for c in cols if c["section"] == "封面故事")
        return plan

    def test_28_article_plan_validates_and_renders_totals_chars_and_charts(self):
        plan = self._make_28_article_plan()
        self.assertEqual(len(plan["columns"]), 29)
        self.assertEqual(common.validate_against_schema("plan", plan), [])
        self.assertEqual(gen_plan._validate_plan_doc(plan), [])

        md = gen_plan.render_plan_markdown(plan)
        self.assertIn("共 **29** 篇", md)
        self.assertIn("总目标字数约", md)
        self.assertIn("规划配图 **22** 张", md)
        self.assertIn("7,200", md)
        self.assertIn("北美算力GW需求曲线", md)

        # format_plan_summary for Batch 2 includes both 深度 articles, 国产替代观察, and all 3 公司观察 articles
        batch2_summary = common.format_plan_summary(
            plan, sections=["深度", "行业分析", "资本市场", "公司观察", "AI算力产业链投资观察", "国产替代观察"]
        )
        self.assertIn("共 9 篇", batch2_summary)
        self.assertIn("深度第1篇独立测试标题", batch2_summary)
        self.assertIn("深度第2篇独立测试标题", batch2_summary)
        self.assertIn("国产替代观察第1篇独立测试标题", batch2_summary)
        self.assertIn("公司观察第3篇独立测试标题", batch2_summary)
        self.assertIn("目标约5000字", batch2_summary)
        self.assertIn("配图规划(2张)", batch2_summary)
        self.assertNotIn("社论第1篇", batch2_summary)

    def test_global_duplicate_working_title_rejected_across_any_two_articles(self):
        plan = self._make_28_article_plan()
        # Duplicate between two 社论 articles (not involving 封面故事)
        plan["columns"][2]["workingTitle"] = plan["columns"][1]["workingTitle"]
        errs = gen_plan._validate_plan_doc(plan)
        self.assertTrue(any("重复 workingTitle" in e for e in errs))

    def test_gen_issue_injects_all_multi_article_entries_per_batch(self):
        plan = self._make_28_article_plan()
        fake_res = SimpleNamespace(
            text="调研文本",
            sources=[SourceLink(title="Reuters", url="https://www.reuters.com/technology/test-27")],
            queries=["test"],
        )
        captured_prompts: list[str] = []

        def _fake_gen_json(prompt, **kwargs):
            captured_prompts.append(prompt)
            if len(captured_prompts) == 1:
                return {
                    "theme": plan["theme"],
                    "front": {"title": "卷首语", "byline": "编者", "paras": ["测试正文。"], "figures": []},
                }
            batch_idx = len(captured_prompts) - 2
            _, sec_pairs = gen_issue.ARTICLE_BATCHES[batch_idx]
            return {
                "articles": [
                    {
                        "section": s,
                        "column": c,
                        "title": f"{s}输出标题",
                        "deck": "导语",
                        "byline": "本刊产业组",
                        "minutes": 5,
                        "module": "课程模块一 · 1.1",
                        "body": [{"t": "p", "text": "正文。"}],
                        "sources": [
                            {
                                "label": "路透社：测试（2026-12-19）",
                                "url": "https://www.reuters.com/technology/test-27",
                                "level": "媒体转述",
                            }
                        ],
                    }
                    for s, c in sec_pairs
                ]
            }

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            for sub in ("briefs", "dcharts", "weekly", "specials", "issues", "plans"):
                (td_path / sub).mkdir()
            (td_path / "plans" / "2026-12-19.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "research_with_search", return_value=fake_res),
                mock.patch.object(gen_issue, "generate_json", side_effect=_fake_gen_json),
            ):
                gen_issue.generate_issue("2026-12-19", dry_run=True, skip_pdf=True)
                def section_prompt(section):
                    return next(p for p in captured_prompts[1:] if f"[{section}]" in p)

                self.assertIn("社论第4篇独立测试标题", section_prompt("社论"))
                self.assertIn("热点话题第2篇独立测试标题", section_prompt("热点话题"))
                self.assertIn("目标约7200字", section_prompt("封面故事"))
                self.assertIn("北美算力GW需求曲线", section_prompt("封面故事"))
                self.assertIn("AI算力产业链投资观察第1篇", section_prompt("AI算力产业链投资观察"))
                self.assertIn("国产替代观察第1篇", section_prompt("国产替代观察"))
                self.assertIn("国产替代进度", section_prompt("国产替代观察"))
                batch3_prompt = section_prompt("企业案例")
                self.assertIn("企业案例第1篇独立测试标题", batch3_prompt)
                self.assertIn("企业案例第2篇独立测试标题", batch3_prompt)

    def test_validate_plan_doc_domestic_column_rollout_boundary(self):
        legacy_plan = self._make_28_article_plan()
        legacy_plan["issueNo"] = 11
        legacy_plan["issueDay"] = "2027-01-02"
        legacy_plan["columns"] = [c for c in legacy_plan["columns"] if c["section"] != "国产替代观察"]
        self.assertEqual(len(legacy_plan["columns"]), 28)
        self.assertEqual(gen_plan._validate_plan_doc(legacy_plan), [])

        issue12_plan = copy.deepcopy(legacy_plan)
        issue12_plan["issueNo"] = 12
        issue12_plan["issueDay"] = "2027-01-09"
        errs = gen_plan._validate_plan_doc(issue12_plan)
        self.assertTrue(any("国产替代观察" in e for e in errs))

    def test_gen_issue_preserves_locked_issue11_28_articles(self):
        base_plan = self._make_28_article_plan()
        fake_res = SimpleNamespace(
            text="调研文本",
            sources=[SourceLink(title="Reuters", url="https://www.reuters.com/technology/test-rollout")],
            queries=["test"],
        )

        def _make_fake_gen(active_batches):
            calls = []

            def _fake_gen_json(prompt, **kwargs):
                calls.append(prompt)
                if len(calls) == 1:
                    return {
                        "theme": base_plan["theme"],
                        "front": {"title": "卷首语", "byline": "编者", "paras": ["测试正文。"], "figures": []},
                    }
                batch_idx = len(calls) - 2
                _, sec_pairs = active_batches[batch_idx]
                return {
                    "articles": [
                        {
                            "section": s,
                            "column": c,
                            "title": f"{s}输出标题",
                            "deck": "导语",
                            "byline": "本刊产业组",
                            "minutes": 5,
                            "module": "课程模块一 · 1.1",
                            "body": [{"t": "p", "text": "正文。"}],
                            "sources": [
                                {
                                    "label": "路透社：测试（2027-01-02）",
                                    "url": "https://www.reuters.com/technology/test-rollout",
                                    "level": "媒体转述",
                                }
                            ],
                        }
                        for s, c in sec_pairs
                    ]
                }

            return _fake_gen_json

        # Issue 11 locked 20-section plan keeps 28 articles (skips 国产替代观察)
        plan11 = copy.deepcopy(base_plan)
        plan11["issueNo"] = 11
        plan11["issueDay"] = "2027-01-02"
        plan11["status"] = "locked"
        plan11["columns"] = [c for c in plan11["columns"] if c["section"] != "国产替代观察"]
        batches11 = [b for b in gen_issue.ARTICLE_BATCHES if not all(s == "国产替代观察" for s, _ in b[1])]

        # Issue 12 plan runs all 18 batches / 29 articles
        plan12 = copy.deepcopy(base_plan)
        plan12["issueNo"] = 12
        plan12["issueDay"] = "2027-01-09"

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            for sub in ("briefs", "dcharts", "weekly", "specials", "issues", "plans"):
                (td_path / sub).mkdir()
            (td_path / "plans" / "2027-01-02.json").write_text(json.dumps(plan11, ensure_ascii=False), encoding="utf-8")
            (td_path / "plans" / "2027-01-09.json").write_text(json.dumps(plan12, ensure_ascii=False), encoding="utf-8")

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "research_with_search", return_value=fake_res),
                mock.patch.object(gen_issue, "generate_json", side_effect=_make_fake_gen(batches11)),
            ):
                doc11 = gen_issue.generate_issue("2027-01-02", dry_run=True, skip_pdf=True)
                self.assertEqual(len(doc11["articles"]), 28)
                self.assertFalse(any(a["section"] == "国产替代观察" for a in doc11["articles"]))

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "DATA_DIR", td_path),
                mock.patch.object(gen_issue, "research_with_search", return_value=fake_res),
                mock.patch.object(gen_issue, "generate_json", side_effect=_make_fake_gen(gen_issue.ARTICLE_BATCHES)),
            ):
                doc12 = gen_issue.generate_issue("2027-01-09", dry_run=True, skip_pdf=True)
                self.assertEqual(len(doc12["articles"]), 29)
                self.assertTrue(any(a["section"] == "国产替代观察" for a in doc12["articles"]))


class TestHardeningAndWorkflowSafety(unittest.TestCase):
    def test_editorial_workflow_inline_python_snippets_compile_cleanly(self):
        wf_path = REPO_ROOT / ".github" / "workflows" / "editorial.yml"
        wf_text = wf_path.read_text("utf-8")
        snippets = re.findall(r"python3\s+-c\s+'([^']*)'", wf_text)
        self.assertGreaterEqual(len(snippets), 4, "expected inline python3 -c snippets in editorial.yml")
        for idx, code in enumerate(snippets):
            with self.subTest(snippet_index=idx, code=code):
                compile(code, f"editorial.yml:snippet_{idx}", "exec")
        # Ensure strongly-consistent issue listing (no --search) and --feedback= syntax
        self.assertNotIn("--search", wf_text)
        self.assertIn('--feedback="${INPUT_FEEDBACK}"', wf_text)
        self.assertIn("--limit 100 --json number,title", wf_text)

        # Ensure validate-plan.yml declares read-only permissions
        val_wf = (REPO_ROOT / ".github" / "workflows" / "validate-plan.yml").read_text("utf-8")
        self.assertRegex(val_wf, r"permissions:\s*\n\s+contents:\s*read")

    def test_run_py_parses_leading_dash_feedback_with_equals_syntax(self):
        for fb in ("---", "--skip-special", "-p", "- 封面改为电力"):
            with self.subTest(feedback=fb):
                argv = ["run.py", "plan", "--mode", "revise", "--skip-build", f"--feedback={fb}"]
                with (
                    mock.patch.object(sys, "argv", argv),
                    mock.patch.object(gen_plan, "generate_plan", return_value={}) as m_gen,
                ):
                    gen_run.main()
                    self.assertEqual(m_gen.call_count, 1)
                    self.assertEqual(m_gen.call_args.kwargs["feedback"], fb)

    def test_validate_plan_doc_rejects_whitespace_case_and_any_section_cover_collisions(self):
        # 1. Internal-whitespace duplicate between two columns
        p_ws = _make_sample_plan()
        p_ws["columns"][1]["workingTitle"] = "AI 芯片算力拐点"
        p_ws["columns"][2]["workingTitle"] = "AI   芯片算力拐点"
        errs_ws = gen_plan._validate_plan_doc(p_ws)
        self.assertTrue(any("重复 workingTitle" in e for e in errs_ws))

        # 2. ASCII-case duplicate between two columns
        p_case = _make_sample_plan()
        p_case["columns"][1]["workingTitle"] = "OpenAI Inference Economics"
        p_case["columns"][2]["workingTitle"] = "openai inference economics"
        errs_case = gen_plan._validate_plan_doc(p_case)
        self.assertTrue(any("重复 workingTitle" in e for e in errs_case))

        # 3. Non-cover section outside {深度, 热点话题, 行业分析} colliding with coverStory.workingTitle
        p_cover = _make_sample_plan()
        p_cover["coverStory"]["workingTitle"] = "AI Compute Power Bottleneck"
        # Keep 封面故事 column distinct so only coverStory.workingTitle collides with 社论
        for col in p_cover["columns"]:
            if col["section"] == "封面故事":
                col["workingTitle"] = "封面故事独立副标题01"
            elif col["section"] == "社论":
                col["workingTitle"] = "ai  compute power bottleneck"
        errs_cover = gen_plan._validate_plan_doc(p_cover)
        self.assertTrue(any("社论" in e and "封面故事" in e for e in errs_cover))

    def test_render_plan_markdown_sanitizes_newlines_pipes_backticks_and_multiline_notes(self):
        plan = _make_sample_plan(editorial_notes="第一行备注\n第二行备注 `code`\r\n## 不要逃逸为标题")
        plan["coverStory"]["module"] = "模块 `1.2` | 算力"
        plan["special"]["primary"]["module"] = "`7.1` 政策"
        plan["columns"][0]["workingTitle"] = "标题含|管道\n与换行"
        plan["columns"][0]["angle"] = "切入点第一行|管道\r\n切入点第二行"
        plan["columns"][0]["module"] = "模块一\n1.1|核心"
        plan["columns"][0]["chart_ideas"] = ["图表A|对比\n第二行"]
        plan["columns"][0]["watchDuringWeek"] = "周三听证会\n周四|表决"

        md = gen_plan.render_plan_markdown(plan)

        # Every line of multiline editorialNotes stays inside blockquote
        self.assertIn("> **主编备注**：第一行备注\n> 第二行备注 `code`\n> ## 不要逃逸为标题", md)

        # Inline code spans containing backticks use multi-backtick fences cleanly
        self.assertIn("``模块 `1.2` | 算力``", md)
        self.assertIn("`` `7.1` 政策 ``", md)

        # All GFM table rows remain intact single lines starting and ending with '|'
        in_table = False
        table_rows = []
        for line in md.splitlines():
            if line.startswith("| 批次 |"):
                in_table = True
            if in_table:
                if not line.strip():
                    break
                table_rows.append(line)
        self.assertEqual(len(table_rows), 2 + len(plan["columns"]))
        for row in table_rows:
            self.assertTrue(row.startswith("|") and row.endswith("|"), f"malformed table row: {row!r}")
        self.assertIn("标题含\\|管道 与换行", table_rows[2])
        self.assertIn("切入点第一行\\|管道 切入点第二行", table_rows[2])
        self.assertIn("图表A\\|对比 第二行", table_rows[2])
        self.assertIn("周三听证会 周四\\|表决", table_rows[2])

    def test_total_charts_consistent_with_empty_or_whitespace_chart_ideas(self):
        plan = _make_sample_plan()
        plan["columns"][0]["chart_ideas"] = ["", "   "]
        plan["columns"][1]["chart_ideas"] = ["图1", ""]
        plan["columns"][2]["chart_ideas"] = ["  图2  ", "   "]

        summary = common.format_plan_summary(plan)
        md = gen_plan.render_plan_markdown(plan)
        self.assertIn("规划配图 2 张", summary)
        self.assertIn("规划配图 **2** 张", md)
        self.assertIn("配图规划(1张)：图1", summary)

        # Schema itself rejects empty string "" in chart_ideas (minLength: 1)
        errs = common.validate_against_schema("plan", plan)
        self.assertTrue(any("chart_ideas" in e for e in errs))

    def test_revise_preserves_status_and_generate_json_omits_schema(self):
        sample = _make_sample_plan(status="confirmed")
        # Mock LLM attempts to mutate status back to "draft"
        mutated = copy.deepcopy(sample)
        mutated["status"] = "draft"
        mutated["theme"] = "修订后总主题：保持 confirmed 状态不被模型覆盖"

        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            plans_dir = td_path / "plans"
            plans_dir.mkdir()
            (plans_dir / "2026-12-19.json").write_text(json.dumps(sample, ensure_ascii=False), encoding="utf-8")

            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "generate_json", return_value=mutated) as m_rev,
            ):
                rev_doc = gen_plan.generate_plan(
                    "2026-12-14",
                    mode="revise",
                    feedback="微调主题但保留已确认状态",
                    reviewer="Hrvergilyogurt",
                )
                self.assertEqual(rev_doc["status"], "confirmed")
                self.assertIsNone(m_rev.call_args.kwargs.get("schema"))

            # Also verify mode=plan calls generate_json without schema=
            fake_research = SimpleNamespace(
                text="调研纪要",
                sources=[SourceLink(title="Reuters", url="https://www.reuters.com/technology/example")],
                queries=["AI"],
            )
            with (
                mock.patch.object(common, "DATA_DIR", td_path),
                mock.patch.object(gen_plan, "DATA_DIR", td_path),
                mock.patch.object(gen_plan.plan_evidence, "primary_sources", return_value=[{"url": "https://example.org/news", "level": "企业披露", "label": "离线测试公告"}, {"url":"https://example.net/release","level":"第三方可核实","label":"测试版本发布"}]),
                mock.patch.object(gen_plan, "research_with_search", return_value=fake_research),
                mock.patch.object(gen_plan, "generate_json", return_value=_make_sample_plan()) as m_plan,
            ):
                gen_plan.generate_plan("2026-12-14", mode="plan", force=True)
                self.assertIsNone(m_plan.call_args.kwargs.get("schema"))


if __name__ == "__main__":
    unittest.main()
