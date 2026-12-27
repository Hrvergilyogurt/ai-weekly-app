"""Offline chart regressions. Run as python -m unittest scripts.gen.render.tests.test_chart_layouts."""
import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from scripts.gen.render.svgchart import render, text_width
from scripts.gen.render.svg_sanitize import sanitize_svg

ROOT = Path(__file__).resolve().parents[4]


class ChartLayoutTests(unittest.TestCase):
    def measured(self, spec):
        raw = render(spec)
        self.assertEqual(raw, render(spec))
        sanitize_svg(raw, strict=True)
        svg = ET.fromstring(raw)
        self.assertEqual(svg.findtext("{*}title"), svg.get("aria-label"))
        w, h = map(float, svg.attrib["viewBox"].split()[2:])
        for t in svg.iter("{*}text"):
            size = float(t.get("font-size"))
            width = text_width(t.text, size)
            x = float(t.get("x")) - width * {"end": 1, "middle": .5}.get(t.get("text-anchor"), 0)
            self.assertTrue(-1 <= x <= w - width + 1, (t.text, x, width, w))
            self.assertTrue(0 <= float(t.get("y")) < h, (t.text, h))
        return raw

    def test_long_labels_and_negative_values(self):
        out = self.measured(dict(type="hbar", unit="亿元", width="narrow", min=3,
                                 data=[dict(label="半导体设备与晶圆制造合计（中国内地）", value=-28, note="示例"),
                                       dict(label="出口", value=7), dict(label="库存", value=0)]))
        self.assertIn("示例", out)
        self.assertIn("−28", out)
        self.assertIn("（中国内地）", out)

    def test_dash_gaps_and_legend(self):
        out = self.measured(dict(type="line", x=["甲", "乙", "丙"], unit="%", alt="A & B",
                                 series=[dict(name="组一", values=[1, None, 2]),
                                         dict(name="组二", values=[1, 1.25, 2])]))
        self.assertIn("stroke-dasharray", out)
        self.assertIn("A &amp; B", out)
        self.assertEqual(len(re.findall(r'<path d="M[^"]*L',out)), 1)

    def test_column_rows_and_bad_series(self):
        self.assertIn("888", self.measured(dict(type="column", rows=[dict(label="甲", value=888)])))
        for values in ([], [None], [1, 2], [float("nan")]):
            with self.assertRaises(ValueError):
                render(dict(type="column", x=["甲"], series=[dict(values=values)]))

    def test_daily_catalog(self):
        files = list((ROOT/"docs/feed").glob("dcharts.*.json"))
        if not files:
            self.skipTest("No generated daily catalog")
        count = 0
        for row in json.loads(files[0].read_text("utf-8")):
            spec = row["data"].get("spec")
            if not spec or spec.get("type") not in {"hbar","column","line","dumbbell"}:
                continue
            with self.subTest(chart=row["id"]):
                self.measured(spec)
            count += 1
        print(f"Replayed {count} daily specs")
        self.assertGreater(count, 0)

    def test_archive_art(self):
        variants = json.loads((ROOT/"assets/chart-layouts.json").read_text("utf-8"))
        for old, new in variants.items():
            original = ROOT/"assets/blob"/(old+".svg")
            variant = ROOT/"assets/blob"/(new+".svg")
            svg = variant.read_text("utf-8")
            sanitize_svg(svg, strict=True)
            self.assertEqual(ET.parse(original).getroot().get("aria-label"),
                             ET.fromstring(svg).get("aria-label"))
            self.assertEqual(variant.read_bytes(), (ROOT/"docs/_blob"/variant.name).read_bytes())
            self.assertIn(f'"{old}":"{new}.svg"', (ROOT/"docs/index.html").read_text("utf-8"))
