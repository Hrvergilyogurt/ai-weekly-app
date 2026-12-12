"""用无头 Chrome 把 SVG 栅格化成 PNG，以及生成「原图 | 新图」对照图。

  python3 scripts/gen/render/raster.py png <in.svg> <out.png>
  python3 scripts/gen/render/raster.py compare <orig.svg> <new.svg> <out.png>

只依赖系统里的 google-chrome（或环境变量 CHROME 指定的可执行文件）。
"""
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def chrome_bin():
    c = os.environ.get("CHROME")
    if c:
        return c
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        p = shutil.which(name)
        if p:
            return p
    if Path("/usr/bin/google-chrome").exists():
        return "/usr/bin/google-chrome"
    raise RuntimeError("找不到 Chrome/Chromium，可用环境变量 CHROME 指定")


CHROME_FLAGS = ["--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars",
                "--disable-dev-shm-usage", "--no-first-run", "--no-default-browser-check",
                "--force-device-scale-factor=1"]


def svg_size(svg_text):
    m = re.search(r'viewBox="\s*[-\d.]+[ ,]+[-\d.]+[ ,]+([\d.]+)[ ,]+([\d.]+)', svg_text)
    if m:
        return int(float(m.group(1)) + 0.5), int(float(m.group(2)) + 0.5)
    w = re.search(r'\bwidth="([\d.]+)', svg_text)
    h = re.search(r'\bheight="([\d.]+)', svg_text)
    return (int(float(w.group(1))) if w else 800, int(float(h.group(1))) if h else 600)


def screenshot(url, out_png, width, height, timeout=60):
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="chrome-") as prof:
        cmd = [chrome_bin(), *CHROME_FLAGS, f"--user-data-dir={prof}",
               f"--screenshot={out_png}", f"--window-size={width},{height}", url]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=timeout, check=True)
    return out_png


def svg_to_png(svg_path, out_png):
    svg_path = Path(svg_path).resolve()
    w, h = svg_size(svg_path.read_text("utf-8"))
    return screenshot(svg_path.as_uri(), out_png, w, h)


def compare(orig_svg, new_svg, out_png, labels=("原图", "新渲染")):
    """把两张 SVG 并排放进一个 HTML 页面截图（各自按 1:1 显示，上方标注）。"""
    a, b = Path(orig_svg).resolve(), Path(new_svg).resolve()
    wa, ha = svg_size(a.read_text("utf-8"))
    wb, hb = svg_size(b.read_text("utf-8"))
    gap, head = 24, 34
    W = wa + wb + gap * 3
    H = max(ha, hb) + head + gap * 2
    page = f"""<!doctype html><meta charset="utf-8"><style>
body{{margin:0;background:#888;font:600 18px sans-serif;color:#fff}}
.row{{display:flex;gap:{gap}px;padding:{gap}px}} .c{{display:flex;flex-direction:column;gap:8px}}
img{{display:block;background:#fff}}</style><div class="row">
<div class="c"><div>{html.escape(labels[0])} · {wa}×{ha}</div><img src="{a.as_uri()}" width="{wa}" height="{ha}"></div>
<div class="c"><div>{html.escape(labels[1])} · {wb}×{hb}</div><img src="{b.as_uri()}" width="{wb}" height="{hb}"></div>
</div>"""
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(page)
        tmp = f.name
    try:
        return screenshot(Path(tmp).as_uri(), out_png, W, H)
    finally:
        os.unlink(tmp)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "png":
        print(svg_to_png(sys.argv[2], sys.argv[3]))
    elif len(sys.argv) == 5 and sys.argv[1] == "compare":
        print(compare(sys.argv[2], sys.argv[3], sys.argv[4]))
    else:
        sys.exit(__doc__)
