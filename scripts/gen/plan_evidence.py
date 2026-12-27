"""Live first-party publication records for editorial meetings. No model URL is fetched."""
import datetime as dt
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener
from xml.etree import ElementTree as ET

FEEDS = {
    "OpenAI": "https://openai.com/news/rss.xml",
    "Google AI": "https://blog.google/technology/ai/rss/",
    "NVIDIA": "https://nvidianews.nvidia.com/releases.xml",
    "AWS ML": "https://aws.amazon.com/blogs/machine-learning/feed/",
}
PROJECTS = ("vllm-project/vllm", "huggingface/transformers", "sgl-project/sglang", "pytorch/pytorch")


class SameHost(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urlsplit(newurl).scheme == "https" and urlsplit(newurl).netloc == urlsplit(req.full_url).netloc:
            return super().redirect_request(req, fp, code, msg, headers, newurl)
        return None


def read(url):
    req = Request(url, headers={"User-Agent": "AIWeeklyEditorial/1.0"})
    with build_opener(SameHost()).open(req, timeout=10) as res:
        if res.status != 200:
            raise ValueError("HTTP status")
        return res.read(8000000)


def norm(s):
    return re.sub(r"[\W_]", "", html.unescape(s).casefold())


def publication_date(name, page, feed_date):
    # AWS renders its editorial publication date in the post byline.
    if name == "AWS ML":
        for tag in re.findall(r'<(?:time|span)\b[^>]*>[^<]*', page, re.I):
            if "datepublished" not in tag.lower():
                continue
            match = re.search(r'>(?:\s*)(\d{1,2} [A-Z]{3} 20\d{2})', tag, re.I)
            if match:
                return dt.datetime.strptime(match[1], "%d %b %Y").date(), "正文日期"
    return feed_date, "RSS日期"


def fetch(name, day):
    if name in FEEDS:
        feed = FEEDS[name]
        for item in ET.fromstring(read(feed)).iter("item"):
            try:
                date = parsedate_to_datetime(item.findtext("pubDate")).date()
                title = " ".join(item.findtext("title").split())
                url = item.findtext("link").strip()
                u = urlsplit(url)
                if not (0 <= (day-date).days <= 60 and u.scheme == "https"
                        and u.netloc == urlsplit(feed).netloc and len(u.path)>5
                        and len(norm(title)) >= 10):
                    continue
                page = read(url).decode("utf-8", "replace")
                heads = re.findall(r"<(?:title|h1)\b[^>]*>(.*?)</(?:title|h1)>", page, re.I|re.S)
                if any(norm(title) in norm(re.sub("<[^>]+>", "", h)) for h in heads):
                    stamp, basis = publication_date(name, page, date)
                    if 0 <= (day-stamp).days <= 60:
                        return dict(label=f"{name}《{title[:145]}》（{basis} {stamp}）", url=url, level="企业披露")
            except (ValueError, TypeError, AttributeError):
                continue
    else:
        api = f"https://api.github.com/repos/{name}/releases"
        for row in json.loads(read(api+"?per_page=15")):
            if row.get("draft") or row.get("prerelease") or not row.get("published_at"):
                continue
            date = dt.date.fromisoformat(row["published_at"][:10])
            if not 0 <= (day-date).days <= 90:
                continue
            url = row["html_url"]
            if not url.startswith(f"https://github.com/{name}/releases/tag/"):
                continue
            detail = json.loads(read(api+"/"+str(int(row["id"]))))
            if (all(detail[k] == row[k] for k in ("id","tag_name","html_url","published_at","draft","prerelease"))
                    and row["tag_name"] in html.unescape(read(url).decode("utf-8","replace"))):
                return dict(label=f"{date} {name} 发布 {row['tag_name'][:70]}（UTC）",
                            url=url, level="第三方可核实")
            break


def primary_sources(day):
    def find(name):
        try:
            return fetch(name, day)
        except Exception as exc:
            print(f"[primary] {name} unavailable: {type(exc).__name__}")
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = [v for v in pool.map(find, [*FEEDS,*PROJECTS]) if v]
    rows = list({r["url"]: r for r in rows}.values())
    if len(rows) < 2:
        raise RuntimeError("未取得两份独立官方发布记录，停止生成选题会草案")
    return rows


def theme(doc):
    original = doc.get("theme")
    if isinstance(original, str) and 12 <= len(original.strip()) <= 80:
        doc["theme"] = original.strip()
        return "theme"
    cover = doc.get("coverStory")
    if not isinstance(cover, dict):
        cover = {}
    for key, value in (("issueTheme",doc.get("issueTheme")), ("weeklyTheme",doc.get("weeklyTheme")),
                       ("coverStory.hypothesis",cover.get("hypothesis"))):
        if not isinstance(value, str):
            continue
        for sentence in [value.strip(), *re.split(r"(?<=[。！？])", value)]:
            if 12 <= len(sentence.strip()) <= 80:
                doc["theme"] = sentence.strip()
                return key
    doc.pop("theme", None)
    return "missing"


def bind(doc, primary, candidates):
    # Only independently retrieved records are labelled as primary evidence.
    allowed = {x.url for x in candidates if x.url.startswith("https://")}
    used = {r["url"] for r in primary}
    refs = list(primary)
    for r in (doc.get("sources") or []):
        if not isinstance(r, dict):
            continue
        url = r.get("url")
        if isinstance(url, str) and url in allowed and url not in used and len(refs)<40:
            used.add(url)
            refs.append(dict(r, level="第三方可核实") if r.get("level")=="企业披露" else r)
    doc["sources"] = refs
    doc["inputsSummary"]["primaryUrls"] = [r["url"] for r in primary]
