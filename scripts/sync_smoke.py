"""Replay old → current → transient errors → same-revision recovery in one Chrome tab."""
from copy import deepcopy
from datetime import date, timedelta
import json
from pathlib import Path
import shutil
from urllib.parse import urlsplit, unquote

from playwright.sync_api import sync_playwright
from .build import feed_files, script_json, special_date

SITE = Path("docs")
BASE = "https://preview.invalid/ai-weekly-app/"


def main():
    ix = json.loads((SITE / "feed.json").read_bytes())
    feed = {n: json.loads((SITE / p).read_bytes()) for n, p in ix["files"].items()}
    issue = feed["issues"][0]["data"]
    key, pdf = issue["contentAsset"], issue["pdf"]
    chart = feed["dcharts"][0]["data"]["url"].split("/")[-1]
    old = deepcopy(feed)
    old_blobs = dict(ix["blobs"])
    for ident in (key, pdf["id"], chart):
        del old_blobs[ident]
    for name in ("issues", "briefs", "dcharts"):
        old[name].pop(0)
    # Move one real report into a new ISO date in memory only, to exercise the top-four cutoff.
    story = min(feed["specials"], key=special_date)
    old["specials"].remove(story)
    newest = max(map(special_date, feed["specials"]))
    story["data"]["asOf"] = (date(*newest) + timedelta(days=1)).isoformat()
    story["data"]["title"] = "ISO自动更新验收"
    before, old_files = feed_files(old, old_blobs)
    after, new_files = feed_files(feed, ix["blobs"])
    files = old_files | new_files
    html = (SITE / "index.html").read_text().replace("window.__aiwBlobs=" + script_json(ix["blobs"]),
                                                    "window.__aiwBlobs=" + script_json(old_blobs))
    current = before
    failures = {after["files"]["briefs"], "_blob/" + ix["blobs"][key]}

    def serve(route):
        url = route.request.url
        if not url.startswith(BASE):
            return route.abort()
        path = unquote(urlsplit(url).path).removeprefix("/ai-weekly-app/")
        if path == "":
            return route.fulfill(content_type="text/html; charset=utf-8", body=html)
        if path == "feed.json":
            return route.fulfill(json=current)
        if path in failures:
            failures.remove(path)
            return route.fulfill(status=503)
        if path in files:
            return route.fulfill(content_type="application/json", body=files[path])
        if (SITE / path).is_file() and (SITE / path).resolve().is_relative_to(SITE.resolve()):
            return route.fulfill(path=SITE / path)
        return route.fulfill(status=404)

    with sync_playwright() as p:
        chrome = shutil.which("google-chrome") or shutil.which("chromium")
        browser = p.chromium.launch(executable_path=chrome)
        page = browser.new_page(service_workers="block")
        page.set_default_timeout(16000)
        page.route("**/*", serve)
        page.goto(BASE, wait_until="domcontentloaded")
        page.wait_for_function("day => window.__aiwStore?.briefs?.[0]?.day === day && window.__aiwStore.issues?.length && window.__aiwSp", arg=before["latest"])
        assert not page.evaluate("key => !!window.__aiwBlobs[key]", key)
        print("Chrome loaded previous revision", before["latest"], flush=True)
        current = after
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_function("rev => window.__aiwFeed.rev === rev && document.querySelector('.liv-sp b')?.textContent.includes('ISO自动更新验收')", arg=after["rev"])
        page.wait_for_load_state("networkidle")
        assert not failures, failures
        assert page.evaluate("window.__aiwStore.briefs[0].day") == before["latest"]
        page.evaluate("window.dispatchEvent(new Event('online'))")
        page.wait_for_function("v => window.__aiwStore.briefs[0].day === v.day && window.__aiwStore.issues[0].no === v.no", arg={"day": ix["latest"], "no": issue["no"]})
        snapshot = page.evaluate("""() => {
            const x=window.__aiwStore.issues[0], a=document.createElement('a');
            a.href=x.pdf.url;
            return [x.articles.length, decodeURIComponent(a.pathname), x.articles[0].title];
        }""")
        body = json.loads((SITE / "_blob" / ix["blobs"][key]).read_bytes())
        assert snapshot == [len(body["articles"]), "/ai-weekly-app/pdf/" + pdf["name"], body["articles"][0]["title"]], snapshot
        assert page.evaluate("id => window.__aiwFixUrl('/_blob/'+id)", chart) == "/ai-weekly-app/_blob/" + ix["blobs"][chart]
        size = page.evaluate("""async url => {
            const r=await fetch(url), b=await r.arrayBuffer();
            return r.ok && new TextDecoder().decode(b.slice(0,5))==='%PDF-' ? b.byteLength : 0;
        }""", pdf["url"])
        assert size > 0 and size == pdf.get("sizeBytes", size), size
        assert page.evaluate("performance.getEntriesByType('navigation').length") == 1
        print("Same tab OK: ISO first, brief", ix["latest"], "chart", chart, "issue", issue["no"],
              "articles", snapshot[0], "PDF", size, "bytes, recovered both 503 responses")
        browser.close()


if __name__ == "__main__":
    main()
