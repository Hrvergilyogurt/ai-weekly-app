"""Unit tests for scripts/gen/render (svgchart, svg_sanitize, issue_pdf)."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

RENDER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = RENDER_DIR.parents[2]
if str(RENDER_DIR) not in sys.path:
    sys.path.insert(0, str(RENDER_DIR))

import issue_pdf
import svg_sanitize
import svgchart


class TestSvgChart(unittest.TestCase):
    def test_all_existing_dcharts_render_valid_svg(self):
        dchart_files = sorted((REPO_ROOT / "data" / "dcharts").glob("*.json"))
        self.assertGreaterEqual(len(dchart_files), 27)
        for f in dchart_files:
            with self.subTest(file=f.name):
                d = json.loads(f.read_text("utf-8"))
                svg = svgchart.render(d["spec"])
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))
                self.assertIn("viewBox", root.attrib)
                clean, warns = svg_sanitize.sanitize_svg(svg, strict=True)
                self.assertEqual(warns, [])
                self.assertIn("<svg", clean)

    def test_extra_chart_types(self):
        specs = [
            {
                "type": "dumbbell",
                "unit": "亿美元",
                "startName": "年初",
                "endName": "9月末",
                "data": [
                    {"label": "递延收入", "start": 15.8, "end": 94.1},
                    {"label": "债务", "start": 41.3, "end": 141.9, "highlight": True},
                ],
                "note": "测试说明",
            },
            {
                "type": "stacked_hbar",
                "unit": "票",
                "percent": True,
                "series": [{"name": "赞成", "color": "accent"}, {"name": "反对", "color": "alert"}],
                "data": [{"label": "法案A", "values": [42, 2]}, {"label": "法案B", "values": [36, 8]}],
            },
            {
                "type": "stacked_column",
                "unit": "亿美元",
                "x": ["自由现金流", "资本分配"],
                "series": [
                    {"name": "回购", "color": "ink", "values": [0, 612]},
                    {"name": "投资", "color": "alert", "values": [0, 486]},
                    {"name": "自由现金流", "color": "accent", "values": [1137, 0]},
                ],
            },
            {
                "type": "bignum",
                "unit": "对比",
                "items": [
                    {"value": "52%", "label": "买方预期削减", "sub": "10月为30%", "color": "alert"},
                    {"value": "+58%", "label": "卖方预期增长", "sub": "FactSet一致预期", "color": "accent"},
                ],
            },
        ]
        for spec in specs:
            with self.subTest(type=spec["type"]):
                svg = svgchart.render(spec)
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))

    def test_store_blob(self):
        with tempfile.TemporaryDirectory() as td:
            payload = b"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10'/>"
            expected_md5 = hashlib.md5(payload).hexdigest()
            bid, url = svgchart.store_blob(payload, "svg", repo_root=td)
            self.assertEqual(bid, expected_md5)
            self.assertEqual(url, f"/_blob/{expected_md5}")
            p = Path(td) / "assets" / "blob" / f"{expected_md5}.svg"
            self.assertTrue(p.exists())
            self.assertEqual(p.read_bytes(), payload)


class TestSvgSanitize(unittest.TestCase):
    def test_existing_cover_svgs_pass_strict(self):
        issue_files = sorted((REPO_ROOT / "data" / "issues").glob("*.json"))
        checked = 0
        for f in issue_files:
            d = json.loads(f.read_text("utf-8"))
            ca = d.get("coverArt")
            if not ca:
                continue
            bid = ca["url"].split("/")[-1]
            svg_path = REPO_ROOT / "assets" / "blob" / f"{bid}.svg"
            raw = svg_path.read_text("utf-8")
            clean, warns = svg_sanitize.sanitize_svg(
                raw,
                expected_viewbox=(1200, 800),
                allow_text=False,
                strict=True,
            )
            self.assertEqual(warns, [])
            self.assertIn("viewBox=", clean)
            checked += 1
        self.assertGreaterEqual(checked, 5)

    def test_strips_dangerous_elements_and_attrs(self):
        bad = (
            '```svg\n'
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" onload="alert(1)">'
            '<script>alert(1)</script>'
            '<foreignObject><div/></foreignObject>'
            '<image href="https://evil.example/a.png"/>'
            '<rect width="50" height="50" fill="url(https://evil.example/x)" onclick="x()"/>'
            '<circle cx="10" cy="10" r="5" fill="#121b22"/>'
            '</svg>\n```'
        )
        clean, warns = svg_sanitize.sanitize_svg(bad, strict=False)
        self.assertNotIn("script", clean.lower())
        self.assertNotIn("foreignobject", clean.lower())
        self.assertNotIn("onload", clean.lower())
        self.assertNotIn("onclick", clean.lower())
        self.assertNotIn("evil.example", clean)
        self.assertIn("circle", clean)
        self.assertGreaterEqual(len(warns), 4)

        with self.assertRaises(svg_sanitize.SVGValidationError):
            svg_sanitize.sanitize_svg(bad, strict=True)

    def test_rejects_doctype_and_oversize_and_missing_viewbox(self):
        with self.assertRaises(svg_sanitize.SVGValidationError):
            svg_sanitize.sanitize_svg('<!DOCTYPE svg><svg viewBox="0 0 10 10"/>')
        with self.assertRaises(svg_sanitize.SVGValidationError):
            svg_sanitize.sanitize_svg('<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>')
        with self.assertRaises(svg_sanitize.SVGValidationError):
            svg_sanitize.sanitize_svg('<svg viewBox="0 0 10 10">' + ("<rect/>" * 50) + "</svg>", max_bytes=100)


class TestIssuePdfHtml(unittest.TestCase):
    def test_build_html_issue_07(self):
        ca = json.loads((REPO_ROOT / "assets" / "blob" / "d71a79388c1ae29ae4573c901a1821e1.json").read_text("utf-8"))
        wk = json.loads((REPO_ROOT / "data" / "weekly" / "2026-12-05.json").read_text("utf-8"))
        doc = issue_pdf.build_html(ca, weekly_data=wk, repo_root=REPO_ROOT)
        self.assertIn("No.07", doc)
        self.assertIn("目录", doc)
        self.assertIn("一周行业纵览", doc)
        self.assertIn("关于本刊", doc)
        self.assertIn("<mark>1180亿美元</mark>", doc)
        self.assertIn("753e36176a535b5896e1ff0466571b6f.svg", doc)


if __name__ == "__main__":
    unittest.main()
