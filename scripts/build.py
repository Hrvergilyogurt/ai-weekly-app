"""把网站页面、网站数据库的导出和网站用到的图片文件，生成可安装的 App（输出到 docs/，由 GitHub Pages 发布）。

输入
  source/site.html            网站页面（Artifact read 下载的完整 HTML，原样保存）
  data/<集合>/<doc_id>.json    网站数据库导出（ArtifactData list 的 out_dir 格式），集合见 COLLECTIONS
  assets/blob/<编号>.<扩展名>   网站里 /_blob/<编号> 指向的图片、PDF 等文件
  app.config.json             baseUrl：App 的公开网址（用于分享卡片），可留空

用法：python3 scripts/build.py
同样的输入总是生成同样的输出，所以没有变化时 git 不会产生提交。
"""
import hashlib, json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "source" / "site.html"
DATA = ROOT / "data"
APP = ROOT / "scripts" / "app"
ASSETS = ROOT / "assets"
OUT = ROOT / "docs"

NAME = "AI商业周刊"
DESC = "AI商业周刊：算力 · Token · 资本 · 企业。每天早上更新每日简报，周六出刊。"
LIGHT, DARK = "#f1f4f1", "#0d1316"

# 集合名: (排序字段, 最多保留几条, 首屏内置几条)。排序字段为 None 时按文档编号排；首屏 0 条表示不内置，等 feed.json。
COLLECTIONS = {
    "briefs": ("day", 60, 10),
    "weekly": ("day", 12, 2),
    "issues": ("day", 60, 60),
    "dcharts": ("day", 60, 10),
    "charts": (None, 20, 20),
    "specials": (None, 30, 0),
    "sitedata": (None, 10, 0),
    "votes": (None, None, None),   # 投票：只留票数，去掉用户编号和时间
    "dvotes": (None, None, None),
}
PRIVATE = {"votes", "dvotes"}

VOTE_TIP = "App 版暂不支持投票，这里显示目前的投票结果。"
TEXT_FIXES = [
    ("在 claude.ai 登录后打开本页即可投票；当前环境只能阅读。", VOTE_TIP),
    ('你当前的访问身份只能查看结果，不能投票（需要"参与者"及以上权限）。', VOTE_TIP),
    ("你当前的访问身份只能查看结果，不能投票（需要「参与者」及以上权限）。", VOTE_TIP),
]
# 网站的组件挂载后才开始监听数据；挂载时立刻按当前数据重画一次，免得错过挂载前就到的数据
PATCHES = [
    ("s.subs.add(f);return()=>{s.subs.delete(f)}", "s.subs.add(f);f();return()=>{s.subs.delete(f)}", "数据订阅代码"),
]


def warn(msg): print("警告：" + msg, file=sys.stderr)


def load(name):
    docs = []
    for p in sorted((DATA / name).glob("*.json")):
        try: docs.append({"id": p.stem, "data": json.loads(p.read_text("utf-8"))})
        except json.JSONDecodeError as e: warn(f"{p} 不是合法 JSON，已跳过（{e}）")
    return docs


def anonymize_votes(docs):
    """投票文档按人存（doc_id 是 claude.ai 用户编号）。App 只需要票数：去掉编号和时间，只留 pre/post 选项。"""
    out = []
    for i, d in enumerate(sorted(docs, key=lambda d: hashlib.sha256(d["id"].encode()).hexdigest())):
        data = {k: {p: v[p] for p in ("pre", "post") if isinstance(v.get(p), str)}
                for k, v in d["data"].items() if isinstance(v, dict)}
        data = {k: v for k, v in data.items() if v}
        if data: out.append({"id": f"v{i + 1:04d}", "data": data})
    return out


def build_feed():
    feed = {}
    for name, (order, limit, _) in COLLECTIONS.items():
        docs = load(name)
        if name in PRIVATE: docs = anonymize_votes(docs)
        elif order: docs.sort(key=lambda d: str(d["data"].get(order, "")), reverse=True)
        feed[name] = docs[:limit] if limit else docs
    body = json.dumps(feed, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    latest = feed["briefs"][0]["data"].get("day", "") if feed["briefs"] else ""
    return {"rev": hashlib.sha256(body.encode()).hexdigest()[:16], "latest": latest, **feed}


def script_json(obj):
    js = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return js.replace("</", "<\\/").replace("<!--", "<\\!--").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")


def inline_feed(feed):
    part = {"rev": "inline-" + feed["rev"], "latest": feed["latest"]}
    for name, (_, _, first) in COLLECTIONS.items():
        if first is None: part[name] = feed[name]
        elif first: part[name] = feed[name][:first]
    return f"<script>window.__aiwFeedInit={script_json(part)}</script>"


def blob_map():
    """网站里的 /_blob/<编号> 没有扩展名；GitHub Pages 按扩展名决定文件类型（SVG 图片必须是 .svg），所以要一张对照表。"""
    return {p.stem: p.name for p in sorted((ASSETS / "blob").glob("*.*"))}


def referenced_blobs(html, feed):
    text = html + json.dumps(feed, ensure_ascii=False)
    ids = set(re.findall(r"/_blob/([A-Za-z0-9_-]{4,120})", text))
    for d in feed.get("issues", []):
        if isinstance(d["data"].get("contentAsset"), str): ids.add(d["data"]["contentAsset"])
    return ids


def replace_all(html, old, new, what):
    if old not in html:
        warn(f"没找到{what}，这一步跳过"); return html
    return html.replace(old, new)


def build_html(config, feed_tag, blobs):
    """feed_tag 为空时生成的是不含数据的页面模板，用来算 Service Worker 版本号。"""
    html = SRC.read_text("utf-8")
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
        f"<script>window.__aiwBlobs={script_json(blobs)}</script>{feed_tag}<script>{shim}</script>")
    html = re.sub(r"<html(?=[\s>])", '<html lang="zh-CN"', html, count=1)
    # 外壳脚本必须在网站代码之前运行：网站的脚本都在 <body> 里，所以放在 </head> 前
    i = html.find("</head>")
    if i < 0 or html.find("<script") < i: warn("网站页面结构变了，外壳脚本可能晚于网站代码运行")
    html = html[:i] + head + html[i:] if i >= 0 else head + html
    html, n = re.subn(r'<link rel="stylesheet" href="(https://fonts\.googleapis\.com/[^"]+)">',
                      "<link rel=\"stylesheet\" media=\"print\" onload=\"this.media='all'\" href=\"\\1\">", html)
    if not n: warn("没找到 Google Fonts 样式表")
    for old, new in TEXT_FIXES:
        if old in html: html = html.replace(old, new)
    if VOTE_TIP not in html: warn("没找到投票提示文案，App 里可能显示「去 claude.ai 登录」")
    for old, new, what in PATCHES: html = replace_all(html, old, new, what)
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
                      {"name": "本期目录", "url": "./", "icons": [{"src": "icons/icon-192.png", "sizes": "192x192"}]}]}


def write(path, text): path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text, "utf-8")


def main():
    if not SRC.exists(): sys.exit(f"缺少 {SRC}")
    cfg_path = ROOT / "app.config.json"
    config = json.loads(cfg_path.read_text("utf-8")) if cfg_path.exists() else {}
    feed = build_feed(); blobs = blob_map()
    html = build_html(config, inline_feed(feed), blobs); man = json.dumps(manifest(), ensure_ascii=False, indent=2)
    missing = sorted(referenced_blobs(SRC.read_text("utf-8"), feed) - set(blobs))
    if missing: warn(f"有 {len(missing)} 个网站文件还没下载，App 里会显示不出来：{' '.join(missing)}")
    if OUT.exists(): shutil.rmtree(OUT)
    shutil.copytree(ASSETS / "icons", OUT / "icons"); (OUT / "fonts").mkdir(parents=True)
    shutil.copytree(ASSETS / "blob", OUT / "_blob")
    shutil.copy(ASSETS / "mast-subset.woff2", OUT / "fonts" / "mast.woff2")
    write(OUT / "index.html", html); write(OUT / "feed.json", json.dumps(feed, ensure_ascii=False, separators=(",", ":")))
    write(OUT / "manifest.webmanifest", man)
    icons = b"".join(p.read_bytes() for p in sorted((ASSETS / "icons").glob("*.png")))
    version = hashlib.sha256((build_html(config, "", blobs) + man).encode() + icons).hexdigest()[:12]
    write(OUT / "sw.js", (APP / "sw.js").read_text("utf-8").replace("__VERSION__", version)); write(OUT / ".nojekyll", "")
    counts = "，".join(f"{k} {len(feed[k])}" for k in COLLECTIONS)
    print(f"docs/ 已生成：最新简报 {feed['latest'] or '无'}；{counts}；文件 {len(blobs)} 个；数据版本 {feed['rev']}，页面版本 {version}")


if __name__ == "__main__": main()
