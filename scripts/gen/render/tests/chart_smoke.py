"""Non-publishing Chrome smoke test for the magazine and chart reader."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import threading

from scripts.gen.render.issue_pdf import _chrome_bin, render_issue_pdf

ROOT = Path(__file__).resolve().parents[4]


def reading_test(tmp):
    # A local fixture exercises the reader separately from the website's API and PWA.
    js = (ROOT / "scripts/app/extras.js").read_text("utf-8")
    js = js[js.index("(function chartReader()"):]
    css = (ROOT / "scripts/app/extras.css").read_text("utf-8")
    html = """<!doctype html><meta charset="utf-8">
    <figure class="liv-chart"><figcaption class="liv-chart-t">交付量</figcaption>
    <img src="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1200' height='450'/%3E" alt="合格成品"><p class="liv-chart-n">教学假设</p></figure>
    <script>__JS__</script><style>__CSS__</style>
    <script>
    const report = (payload) => fetch('/report', {method: 'POST', body: JSON.stringify(payload)});
    window.addEventListener('error', (e) => report({ok: false, error: 'window.error: ' + e.message}));
    window.addEventListener('load', () => {
      const button = document.querySelector('.aiw-expand');
      if (!button) return report({ok: false, error: 'missing .aiw-expand'});
      button.click();
      const d = document.querySelector('dialog[open]');
      if (!d || !d.textContent.includes('教学假设') || !d.textContent.includes('合格成品')) {
        return report({ok: false, error: 'missing dialog content'});
      }
      const paneWidth = d.querySelector('.aiw-scroll').clientWidth;
      const compact = paneWidth < 620;
      const out = d.querySelector('output');
      if (out.textContent !== (compact ? '200%' : '100%')) {
        return report({ok: false, error: 'unexpected initial zoom: ' + out.textContent, innerWidth, paneWidth, compact});
      }
      d.querySelector('[aria-label="放大图表"]').click();
      if (out.textContent !== (compact ? '250%' : '125%')) {
        return report({ok: false, error: 'unexpected zoom-in value: ' + out.textContent, innerWidth, paneWidth, compact});
      }
      d.querySelector('[aria-label="恢复适合屏宽"]').click();
      if (out.textContent !== '100%') {
        return report({ok: false, error: 'unexpected reset zoom: ' + out.textContent, innerWidth, paneWidth, compact});
      }
      d.addEventListener('close', () => {
        if (document.activeElement !== button || d.isConnected) {
          return report({ok: false, error: 'invalid close state', active: document.activeElement?.className, connected: d.isConnected});
        }
        document.body.insertAdjacentHTML('beforeend', '<figure class="fig"><div class="fig-box"><svg viewBox="0 0 1200 500"></svg></div></figure>');
        queueMicrotask(() => {
          const count = document.querySelectorAll('.aiw-expand').length;
          if (count === 2) {
            report({ok: true, innerWidth, paneWidth, compact, count});
          } else {
            setTimeout(() => {
              const count2 = document.querySelectorAll('.aiw-expand').length;
              report({ok: count2 === 2, error: count2 === 2 ? '' : 'dynamic expand count=' + count2, innerWidth, paneWidth, compact, count: count2});
            }, 50);
          }
        });
      }, {once: true});
      d.querySelector('[data-exit]').click();
    });
    </script>""".replace("__JS__", js).replace("__CSS__", css).encode("utf-8")

    for width in (390, 1280):
        done = threading.Event()
        result_box = {}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(html)

            def do_POST(self):
                n = int(self.headers.get("Content-Length", "0"))
                try:
                    result_box["data"] = json.loads(self.rfile.read(n).decode("utf-8"))
                except Exception as exc:
                    result_box["data"] = {"ok": False, "error": f"invalid report JSON: {exc}"}
                self.send_response(204)
                self.end_headers()
                done.set()

        srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = srv.server_address[1]
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        err_path = tmp / f"chrome-{width}.err"
        proc = None
        try:
            with err_path.open("wb") as err_file:
                proc = subprocess.Popen(
                    [
                        _chrome_bin(),
                        "--headless",
                        "--no-sandbox",
                        "--disable-gpu",
                        "--disable-dev-shm-usage",
                        "--no-first-run",
                        "--no-default-browser-check",
                        "--disable-background-networking",
                        f"--user-data-dir={tmp / f'profile{width}'}",
                        f"--window-size={width},860",
                        f"http://127.0.0.1:{port}/chart.html",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=err_file,
                )
                finished = done.wait(30)
        finally:
            if proc is not None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait(5)
            srv.shutdown()
            srv.server_close()

        stderr_tail = err_path.read_text("utf-8", errors="replace")[-300:] if err_path.exists() else ""
        data = result_box.get("data")
        if not finished or not isinstance(data, dict) or data.get("ok") is not True or data.get("compact") != (width < 620):
            raise RuntimeError(f"Reader test failed at {width}: data={data!r} stderr={stderr_tail}")
        print(f"Reader OK at requested width {width}", flush=True)


def print_test(tmp):
    # Use the stable issue 10 fixture, render a private temp copy, never replace it.
    issue = json.loads((ROOT / "assets/blob/e7dcc2909e532c9bea41c567d46b5715.json").read_text("utf-8"))
    overrides = json.loads((ROOT / "assets/chart-layouts.json").read_text("utf-8"))
    count = 0
    for article in issue["articles"]:
        for fig in article.get("figures", []):
            key = fig["url"].rsplit("/", 1)[1]
            key = overrides.get(key, key)
            assert (ROOT / "assets/blob" / (key + ".svg")).is_file()
            fig["url"] = "/_blob/" + key
            count += 1
    assert count == 50
    src = tmp / "fixture.json"
    src.write_text(json.dumps(issue, ensure_ascii=False), "utf-8")
    out = render_issue_pdf(src, tmp / "proof.pdf", repo_root=ROOT)
    assert out["pages"] > 10 and out["sizeBytes"] > 100000
    print(f"Print OK with {count} figures across {out['pages']} pages", flush=True)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        reading_test(Path(tmp))
        print_test(Path(tmp))
