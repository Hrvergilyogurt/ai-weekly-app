"""Bind the approved main-branch records to the exact files deployed by Pages."""
import hashlib
import json
import re
import subprocess
from pathlib import Path
from . import build


def may_publish(main_message, upstream):
    tag = "[issue11-review-only]"
    if tag in main_message.lower():
        return False
    original = (upstream.get("head_commit") or {}).get("message") or ""
    return upstream.get("event") != "push" or tag not in original.lower()


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def manifest(site=Path("docs")):
    require(not site.is_symlink() and not any(p.is_symlink() for p in site.rglob("*")),
            "Pages cannot contain symlinks")
    checks = {}

    def add(name):
        require(not Path(name).is_absolute() and not {"", ".", ".."}.intersection(name.split("/"))
                and not re.search(r"[\\\x00-\x1f?#]", name), "Invalid path " + name)
        data = (site / name).read_bytes()
        require(data, "Empty file " + name)
        checks[name] = hashlib.sha256(data).hexdigest()
        return data

    for name in ("sw.js", "reading/index.html", "reading/swiss-credit/index.html",
                 "reading/reading.js", "regulation/index.html"):
        add(name)
    page = add("index.html").decode()
    index = json.loads(add("feed.json"))
    blobs = index["blobs"]
    require(blobs and "window.__aiwBlobs=" + build.script_json(blobs) + "</script>" in page,
            "Initial page and update attachment maps differ")
    feed = build.build_feed()
    expected, files = build.feed_files(feed, blobs)
    require(index == expected, "Feed and main differ: " + str(expected["files"]))
    for name, body in files.items():
        require(add(name) == body.encode(), "Stale or corrupted collection " + name)

    # Compare staged assets with their source Git objects without downloading a second set of PDFs.
    def objects(folder):
        lines = subprocess.check_output(["git", "ls-tree", "-rz", "HEAD", folder]).split(b"\0")
        return {line.split(b"\t", 1)[1].decode(): line.split()[2] for line in lines if line}

    sources, public = objects("assets/blob"), objects("docs")
    require(all(re.fullmatch(r"[a-zA-Z0-9_-]{4,120}", k) and k != "__proto__" and
                re.fullmatch(r"[A-Za-z0-9_-]+\.[a-zA-Z0-9]+|pdf/[^/\\?#\x00-\x1f]+\.pdf", v)
                for k, v in blobs.items()), "Invalid attachment map")

    def asset(key):
        target = blobs[key]
        pdf = target.startswith("pdf/")
        name = target if pdf else "_blob/" + target
        original = "assets/blob/" + (key + ".pdf" if pdf else target)
        require(sources.get(original) and sources[original] == public.get("docs/" + name),
                "Asset does not match its original: " + name)
        return name

    for key in blobs:
        asset(key)
    require(index["latest"] and feed["briefs"][0]["id"] == index["latest"]
            and all(r["data"].get("items") for r in feed["briefs"]), "Incomplete daily brief")
    require(feed["specials"] and all(r["data"].get("body") and r["data"].get("title") and
            re.fullmatch(r"[a-z0-9-]{1,40}", r["id"]) for r in feed["specials"]), "Invalid special")
    print("Brief", index["latest"], "items", len(feed["briefs"][0]["data"]["items"]),
          "specials", len(feed["specials"]), "latest by asOf",
          [r["id"] for r in sorted(feed["specials"], key=build.special_date, reverse=True)[:4]])
    require(feed["issues"], "No released issues")
    # Local checks cover every asset; online checks also cover the most recent issue's illustrations.
    references = build.referenced_blobs("", feed)
    latest_refs = set()
    articles = 0
    for i, row in enumerate(feed["issues"]):
        meta = row["data"]
        body = json.loads(add(asset(meta["contentAsset"])))
        require(body["day"] == row["id"] == meta["day"] and body["no"] == meta["no"] and
                body["theme"] == meta["theme"] and body["articles"] and
                all(a.get("title") and a.get("body") for a in body["articles"]), "Issue " + row["id"])
        # The live app uses the catalog PDF, including corrected reprints of older issues.
        pdf = meta["pdf"]
        key = pdf.get("id") or pdf["url"].removeprefix("/_blob/")
        require(pdf["url"] == "/_blob/" + key and asset(key) == "pdf/" + pdf["name"]
                and pdf["name"] == f"AI商业周刊-第{meta['no']:02d}期-{row['id'].replace('-', '')}.pdf",
                "Incorrect PDF mapping " + row["id"])
        data = add(asset(key))
        require(data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:]
                and len(data) == pdf.get("sizeBytes", len(data)), "Broken PDF " + row["id"])
        refs = build.referenced_blobs("", {"articles": dict(body, pdf=pdf)})
        references |= refs
        if i == 0:
            latest_refs = refs
        articles += len(body["articles"])
        print("Issue", meta["no"], "articles", len(body["articles"]), "PDF", pdf["name"], len(data))
    require(not (references - blobs.keys()), "Unmapped assets " + str(references - blobs.keys()))
    focus = {"dcharts": feed["dcharts"][:1], "specials": feed["specials"], "briefs": feed["briefs"][:1]}
    for key in sorted(latest_refs | build.referenced_blobs("", focus)):
        if asset(key) not in checks:
            add(asset(key))
    print("Verified collections", len(files), "attached files", len(blobs), "articles", articles,
          "issues and PDFs", len(feed["issues"]), "live targets before marker", len(checks))
    return index, checks


if __name__ == "__main__":
    manifest()
