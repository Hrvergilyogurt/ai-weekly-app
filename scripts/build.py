"""把网站页面、网站数据库的导出和网站用到的图片文件，生成可安装的 App（输出到 docs/，由 GitHub Pages 发布）。

输入
  source/site.html            网站页面（Artifact read 下载的完整 HTML，原样保存）
  data/<集合>/<doc_id>.json    网站数据库导出（ArtifactData list 的 out_dir 格式），集合见 COLLECTIONS
  assets/blob/<编号>.<扩展名>   网站里 /_blob/<编号> 指向的图片、PDF 等文件
  assets/fonts/               标题、数据字体（scripts/fetch_fonts.py 下载），App 不再连 Google Fonts
  app.config.json             baseUrl：App 的公开网址（用于分享卡片），可留空

用法：python3 scripts/build.py
同样的输入总是生成同样的输出，所以没有变化时 git 不会产生提交。
"""
import hashlib, json, re, shutil, sys
from pathlib import Path

if __package__:
    from .reading import site as reading_site
else:
    from reading import site as reading_site

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source" / "site.html"
DATA = ROOT / "data"
APP = ROOT / "scripts" / "app"
ASSETS = ROOT / "assets"
OUT = ROOT / "docs"

NAME = "AI商业周刊"
DESC = "AI商业周刊：算力 · Token · 资本 · 企业。每天早上更新每日简报，周六出刊。"
LIGHT, DARK = "#f1f4f1", "#0d1316"

# 集合名: (排序字段, 最多保留几条)。排序字段为 None 时按文档编号排。
# 每个集合单独一个数据文件，文件名带内容指纹：没变的集合读者不用重新下载。
COLLECTIONS = {
    "briefs": ("day", 60),
    "weekly": ("day", 12),
    "issues": ("day", 60),
    "dcharts": ("day", 60),
    "charts": (None, 20),
    "specials": (None, 50),
    "sitedata": (None, 20),
}


def warn(msg): print("警告：" + msg, file=sys.stderr)


def load(name):
    docs = []
    for p in sorted((DATA / name).glob("*.json")):
        try: docs.append({"id": p.stem, "data": json.loads(p.read_text("utf-8"))})
        except json.JSONDecodeError as e: warn(f"{p} 不是合法 JSON，已跳过（{e}）")
    return docs


def special_date(doc):
    data = doc["data"]
    for value in (data.get("asOf"), data.get("day")):
        match = re.search(r"(\d{4})[年-](\d{1,2})[月-](\d{1,2})日?", str(value))
        if match:
            return tuple(map(int, match.groups()))
    return (0, 0, 0)


def build_feed():
    feed = {}
    for name, (order, limit) in COLLECTIONS.items():
        docs = load(name)
        if order: docs.sort(key=lambda d: str(d["data"].get(order, "")), reverse=True)
        if name == "specials" and len(docs) > limit:
            docs.sort(key=special_date, reverse=True)
        feed[name] = docs[:limit] if limit else docs
    return feed


def feed_files(feed, blobs=None):
    """返回 (目录, {文件路径: 内容})。目录 feed.json 很小，每次打开都检查；数据文件按内容命名，可以一直缓存。"""
    files, names = {}, {}
    for name, docs in feed.items():
        body = json.dumps(docs, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        path = f"feed/{name}.{hashlib.sha256(body.encode()).hexdigest()[:12]}.json"
        files[path] = body; names[name] = path
    latest = feed["briefs"][0]["data"].get("day", "") if feed["briefs"] else ""
    index = {"latest": latest, "files": names, "blobs": dict(sorted((blobs or {}).items()))}
    index["rev"] = hashlib.sha256(json.dumps(index, sort_keys=True).encode()).hexdigest()[:16]
    return index, files


def script_json(obj):
    js = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return js.replace("</", "<\\/").replace("<!--", "<\\!--").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def blob_map():
    """网站里的 /_blob/<编号> 没有扩展名；GitHub Pages 按扩展名决定文件类型（SVG 图片必须是 .svg），所以要一张对照表。"""
    files = {p.stem: p.name for p in sorted((ASSETS / "blob").glob("*.*"))}
    # Web-only typography fixes: preserve archive IDs, immutable originals and PDFs.
    overrides = ASSETS / "chart-layouts.json"
    if overrides.exists():
        for source, variant in json.loads(overrides.read_text("utf-8")).items():
            if any(files.get(i) != i + ".svg" for i in (source, variant)):
                raise ValueError(f"Missing SVG layout variant: {source} -> {variant}")
            files[source] = files[variant]
    return files


def referenced_blobs(html, feed):
    text = html + json.dumps(feed, ensure_ascii=False)
    ids = set(re.findall(r"/_blob/([A-Za-z0-9_-]{4,120})", text))
    for d in feed.get("issues", []):
        if isinstance(d["data"].get("contentAsset"), str): ids.add(d["data"]["contentAsset"])
    for d in feed.get("sitedata", []):
        if isinstance(d["data"].get("rosterAsset"), str): ids.add(d["data"]["rosterAsset"])
    return ids


def build_html(config, blobs):
    html = reading_site.navigation(SRC.read_text("utf-8"))
    fonts_css = (ASSETS / "fonts" / "fonts.css").read_text("utf-8")
    shim = (APP / "shim.js").read_text("utf-8"); extras_js = (APP / "extras.js").read_text("utf-8"); extras_css = (APP / "extras.css").read_text("utf-8")
    base = (config.get("baseUrl") or "").rstrip("/")
    og = ""
    if base: og = (f'<meta property="og:type" content="website"><meta property="og:url" content="{base}/">'
                   f'<meta property="og:image" content="{base}/icons/icon-512.png">')
    head = (f'<meta name="description" content="{DESC}">'
        f'<meta property="og:title" content="{NAME}"><meta property="og:description" content="{DESC}">{og}'
        f'<meta name="theme-color" content="{LIGHT}" media="(prefers-color-scheme: light)">'
        f'<meta name="theme-color" content="{DARK}" media="(prefers-color-scheme: dark)">'
        '<link rel="manifest" href="manifest.webmanifest">'
        '<link rel="icon" type="image/png" sizes="48x48" href="icons/favicon-48.png">'
        '<link rel="apple-touch-icon" href="icons/apple-touch-icon.png">'
        '<meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes">'
        f'<meta name="apple-mobile-web-app-title" content="{NAME}">'
        '<meta name="apple-mobile-web-app-status-bar-style" content="default">'
        '<meta name="format-detection" content="telephone=no">'
        f"<style>{fonts_css}</style><script>window.__aiwBlobs={script_json(blobs)}</script><script>{shim}</script>")
    html = re.sub(r"<html(?=[\s>])", '<html lang="zh-CN"', html, count=1)
    # 外壳脚本必须在网站代码之前运行：网站的脚本都在 <body> 里，所以放在 </head> 前
    i = html.find("</head>")
    if i < 0 or html.find("<script") < i: warn("网站页面结构变了，外壳脚本可能晚于网站代码运行")
    html = html[:i] + head + html[i:] if i >= 0 else head + html
    # 去掉 Google Fonts（如果存在）：大陆经常连不上，请求挂着会拖住页面。字体改用 App 自带的（见 fonts.css）
    html = re.sub(r'<link rel="(?:stylesheet|preconnect)" href="https://fonts\.(?:googleapis|gstatic)\.com[^"]*"(?: crossorigin)?>\n?', "", html)
    if "fonts.googleapis.com" in html or "fonts.gstatic.com" in html: warn("页面里还有 Google Fonts 地址")
    i = html.rfind("</body>")
    if i < 0: warn("没找到 </body>，外壳加在文件末尾"); i = len(html)
    return html[:i] + f"<style>{extras_css}</style><script>{extras_js}</script>" + html[i:]


def manifest():
    return {"id": "./", "name": NAME, "short_name": NAME, "description": DESC, "lang": "zh-CN", "start_url": "./", "scope": "./",
        "display": "standalone", "background_color": LIGHT, "theme_color": LIGHT,
        "icons": [{"src": "icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                  {"src": "icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                  {"src": "icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}],
        "shortcuts": [{"name": "今日简报", "url": "./#today", "icons": [{"src": "icons/icon-192.png", "sizes": "192x192"}]},
                      {"name": "特别报道", "url": "./#specials", "icons": [{"src": "icons/icon-192.png", "sizes": "192x192"}]},
                      {"name": "本期目录", "url": "./", "icons": [{"src": "icons/icon-192.png", "sizes": "192x192"}]}]}


def write(path, text): path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text, "utf-8")


def issue_pdf_map(feed):
    """返回 {blob_id: 友好PDF文件名}，例如 {'f008...': 'AI商业周刊-第08期-20261212.pdf'}。"""
    out = {}
    for d in feed.get("issues", []):
        data = d.get("data") or {}
        pdf = data.get("pdf") or {}
        pid = pdf.get("id") or ""
        pname = pdf.get("name") or ""
        if not pid and isinstance(pdf.get("url"), str) and pdf["url"].startswith("/_blob/"):
            pid = pdf["url"].split("/_blob/", 1)[1]
        if pid and pname and pname.endswith(".pdf") and "/" not in pname and "\\" not in pname:
            out[pid] = pname
    return out


def main():
    if not SRC.exists(): sys.exit(f"缺少 {SRC}")
    cfg_path = ROOT / "app.config.json"
    config = json.loads(cfg_path.read_text("utf-8")) if cfg_path.exists() else {}
    feed = build_feed(); blobs = blob_map()
    pdf_names = issue_pdf_map(feed)
    for pid, pname in pdf_names.items():
        if pid in blobs:
            blobs[pid] = f"pdf/{pname}"
    index, files = feed_files(feed, blobs)
    html = build_html(config, blobs); man = json.dumps(manifest(), ensure_ascii=False, indent=2)
    missing = sorted(referenced_blobs(SRC.read_text("utf-8"), feed) - set(blobs))
    if missing: warn(f"有 {len(missing)} 个网站文件还没下载，App 里会显示不出来：{' '.join(missing)}")
    # 监管看板直接维护在 docs/regulation；重建采编输出时保留它。
    if OUT.exists():
        for child in OUT.iterdir():
            if child.name == "regulation": continue
            if child.is_symlink() or not child.is_dir(): child.unlink()
            else: shutil.rmtree(child)
    shutil.copytree(ASSETS / "icons", OUT / "icons")
    reading_site.build(OUT / "reading")
    if (ASSETS / "errata").exists():
        shutil.copytree(ASSETS / "errata", OUT / "errata")
    if (ASSETS / "compute-tracker").exists():
        shutil.copytree(ASSETS / "compute-tracker", OUT / "compute-tracker")
    if (ASSETS / "research-library").exists():
        shutil.copytree(ASSETS / "research-library", OUT / "research-library")
    if (ASSETS / "precharts").exists():
        shutil.copytree(ASSETS / "precharts", OUT / "precharts")
    shutil.copytree(ASSETS / "blob", OUT / "_blob")
    if pdf_names:
        (OUT / "pdf").mkdir(parents=True, exist_ok=True)
        for pid, pname in pdf_names.items():
            src_pdf = OUT / "_blob" / f"{pid}.pdf"
            if src_pdf.exists():
                src_pdf.rename(OUT / "pdf" / pname)
    shutil.copytree(ASSETS / "fonts", OUT / "fonts", ignore=shutil.ignore_patterns("*.css"))
    shutil.copy(ASSETS / "mast-subset.woff2", OUT / "fonts" / "mast.woff2")
    write(OUT / "index.html", html); write(OUT / "manifest.webmanifest", man)
    write(OUT / "feed.json", json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    for path, body in files.items(): write(OUT / path, body)
    icons = b"".join(p.read_bytes() for p in sorted((ASSETS / "icons").glob("*.png")))
    sw = (APP / "sw.js").read_text("utf-8")
    version = hashlib.sha256((html + man + sw).encode() + icons).hexdigest()[:12]
    write(OUT / "sw.js", sw.replace("__VERSION__", version)); write(OUT / ".nojekyll", "")
    counts = "，".join(f"{k} {len(feed[k])}" for k in COLLECTIONS)
    print(f"docs/ 已生成：最新简报 {index['latest'] or '无'}；{counts}；文件 {len(blobs)} 个；数据版本 {index['rev']}，页面版本 {version}")


if __name__ == "__main__": main()
