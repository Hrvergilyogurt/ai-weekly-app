"""Non-publishing Chrome smoke test for the magazine and chart reader."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess

from scripts.gen.render.issue_pdf import _chrome_bin, render_issue_pdf

ROOT = Path(__file__).resolve().parents[4]


def reading_test(tmp):
    # A local fixture exercises the reader separately from the website's API and PWA.
    js = (ROOT/"scripts/app/extras.js").read_text("utf-8")
    js = js[js.index("(function chartReader()"):]
    css = (ROOT/"scripts/app/extras.css").read_text("utf-8")
    html = """<!doctype html><meta charset="utf-8">
    <figure class="liv-chart"><figcaption class="liv-chart-t">交付量</figcaption>
    <img src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1200' height='450'/%3E" alt="合格成品"><p class="liv-chart-n">教学假设</p></figure>
    <script>__JS__</script><style>__CSS__</style>
    <script>
    window.addEventListener('load', () => {
      const button=document.querySelector('.aiw-expand');
      button.click();
      const d=document.querySelector('dialog[open]');
      if (!d || !d.textContent.includes('教学假设') || !d.textContent.includes('合格成品')) return;
      const out=d.querySelector('output');
      if(out.textContent !== (innerWidth < 620 ? '200%' : '100%')) return;
      d.querySelector('[aria-label="放大图表"]').click();
      if(out.textContent !== (innerWidth < 620 ? '250%' : '125%')) return;
      d.querySelector('[aria-label="恢复适合屏宽"]').click();
      if(out.textContent !== '100%') return;
      d.addEventListener('close',()=>{
        if(document.activeElement!==button || d.isConnected) return;
        document.body.insertAdjacentHTML('beforeend','<figure class="fig"><div class="fig-box"><svg viewBox="0 0 1200 500"></svg></div></figure>');
        setTimeout(()=>{if(document.querySelectorAll('.aiw-expand').length===2)document.body.dataset.passed=String(innerWidth)},50);
      });
      d.querySelector('[data-exit]').click();
    });
    </script>""".replace("__JS__", js).replace("__CSS__", css)
    path = tmp / "chart.html"
    path.write_text(html, "utf-8")
    for width in (390, 1280):
        result = subprocess.run([_chrome_bin(),"--headless","--disable-gpu","--no-first-run",
            "--disable-background-networking","--user-data-dir="+str(tmp/f"profile{width}"),
            f"--window-size={width},860","--virtual-time-budget=4000","--dump-dom",path.as_uri()],
            capture_output=True, text=True, timeout=40, check=True)
        if 'data-passed="' not in result.stdout:
            raise RuntimeError(f"Reader test failed at {width}: {result.stderr[-300:]}")
        print(f"Reader OK at requested width {width}")


def print_test(tmp):
    # Use the stable issue 10 fixture, render a private temp copy, never replace it.
    issue = json.loads((ROOT/"assets/blob/e7dcc2909e532c9bea41c567d46b5715.json").read_text("utf-8"))
    overrides = json.loads((ROOT/"assets/chart-layouts.json").read_text("utf-8"))
    count = 0
    for article in issue["articles"]:
        for fig in article.get("figures", []):
            key = fig["url"].rsplit("/",1)[1]
            key = overrides.get(key,key)
            assert (ROOT/"assets/blob"/(key+".svg")).is_file()
            fig["url"] = "/_blob/"+key
            count += 1
    assert count == 50
    src = tmp/"fixture.json"
    src.write_text(json.dumps(issue,ensure_ascii=False), "utf-8")
    out = render_issue_pdf(src, tmp/"proof.pdf", repo_root=ROOT)
    assert out["pages"] > 10 and out["sizeBytes"] > 100000
    print(f"Print OK with {count} figures across {out['pages']} pages")


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        reading_test(Path(tmp))
        print_test(Path(tmp))
