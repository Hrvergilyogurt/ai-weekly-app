"""Unit tests for Friday precharts gallery renderer and Markdown preview generation."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.gen import gen_precharts
from scripts.gen.render.precharts_gallery import render_precharts_gallery


class TestPrechartsMarkdownAndGallery(unittest.TestCase):
    def test_render_precharts_markdown_includes_gallery_links_and_details_preview(self):
        pack = {
            "issueDay": "2026-12-26",
            "generatedAt": "2026-12-26T01:14:01+08:00",
            "total": 1,
            "weekDchartsCount": 7,
            "charts": [
                {
                    "section": "封面故事",
                    "type": "column",
                    "title": "测试图表",
                    "caption": "测试图注说明",
                    "url": "/_blob/0453f507a937c6d7fb9438ae1733317a",
                    "verify": "ok(h=586,rects=4)",
                }
            ],
        }
        md = gen_precharts.render_precharts_markdown(pack)
        self.assertIn(gen_precharts.GALLERY_URL, md)
        self.assertIn("https://github.com/Hrvergilyogurt/ai-weekly-app/blob/main/assets/blob/0453f507a937c6d7fb9438ae1733317a.svg", md)
        self.assertIn("https://hrvergilyogurt.github.io/ai-weekly-app/_blob/0453f507a937c6d7fb9438ae1733317a.svg", md)
        self.assertIn("<details><summary>展开全部 1 张图表可视化预览", md)
        self.assertIn("![测试图表](https://raw.githubusercontent.com/Hrvergilyogurt/ai-weekly-app/main/assets/blob/0453f507a937c6d7fb9438ae1733317a.svg)", md)

    def test_render_precharts_gallery_pages_and_inline_modes(self):
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            pdir = td_path / "plans"
            bdir = td_path / "blob"
            pdir.mkdir()
            bdir.mkdir()
            (bdir / "abc123.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100"/></svg>', encoding="utf-8")
            (pdir / "2026-12-26.charts.json").write_text(
                json.dumps(
                    {
                        "issueDay": "2026-12-26",
                        "generatedAt": "2026-12-26T01:14:01+08:00",
                        "total": 1,
                        "weekDchartsCount": 2,
                        "charts": [
                            {
                                "section": "封面故事",
                                "type": "column",
                                "title": "安全测试 </script><!-- x -->",
                                "caption": "图注",
                                "url": "/_blob/abc123",
                                "verify": "ok(h=100,rects=1)",
                            }
                        ],
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            out_pages = td_path / "pages.html"
            render_precharts_gallery("2026-12-26", out_path=out_pages, inline_svgs=False, plans_dir=pdir, blob_dir=bdir)
            html_pages = out_pages.read_text("utf-8")
            self.assertIn("../_blob/abc123.svg", html_pages)
            self.assertIn("<\\/script>", html_pages)
            self.assertIn("<\\!-- x -->", html_pages)

            out_inline = td_path / "inline.html"
            render_precharts_gallery("2026-12-26", out_path=out_inline, inline_svgs=True, plans_dir=pdir, blob_dir=bdir)
            html_inline = out_inline.read_text("utf-8")
            self.assertIn("data:image/svg+xml;base64,", html_inline)

    def test_live_precharts_gallery_and_blobs(self):
        pack_path = REPO_ROOT / "data" / "plans" / "2026-12-26.charts.json"
        md_path = REPO_ROOT / "data" / "plans" / "2026-12-26.charts.md"
        gallery_path = REPO_ROOT / "docs" / "precharts" / "index.html"
        self.assertTrue(gallery_path.exists())
        self.assertIn(gen_precharts.GALLERY_URL, md_path.read_text("utf-8"))
        pack = json.loads(pack_path.read_text("utf-8"))
        for c in pack["charts"]:
            bid = c["url"].split("/_blob/", 1)[1]
            self.assertTrue((REPO_ROOT / "docs" / "_blob" / f"{bid}.svg").exists(), f"Missing docs/_blob/{bid}.svg")


if __name__ == "__main__":
    unittest.main(verbosity=2)
