"""Render the live regulation watch list as a searchable, linkable static page."""
from html import escape as e
from pathlib import Path
import json
from urllib.parse import urlparse


def build(root: Path, out: Path):
    panel = json.loads((root / "data/sitedata/watch-ai-regulation.json").read_text("utf8"))
    categories = list(dict.fromkeys(x["theme"] for x in panel["items"]))
    filters = "".join(f'<button type="button" aria-pressed="{str(not c).lower()}" data-group="{e(c)}">{e(c or "全部")}</button>' for c in ["", *categories])
    cards = []
    for i, x in enumerate(panel["items"], 1):
        links = []
        for s in x["sources"]:
            if urlparse(s["url"]).scheme != "https":
                raise ValueError("外链须使用 HTTPS")
            links.append(f'<a href="{e(s["url"])}" target="_blank" rel="noreferrer">{e(s["label"])} ↗</a>')
        fields = "".join(f'<dt>{t}</dt><dd>{e(x[k])}</dd>' for t,k in (("适用对象","actor"),("触发条件","trigger"),("决定权","authority"),("核查重点","pro"),("判断边界","con")))
        history = "".join(f'<p>{e(a["date"])}　{e(a["text"])}</p>' for a in x["history"])
        if history:
            history = '<h3>历史记录</h3>'+history
        cards.append(f"""<article data-kind="{e(x['theme'])}" id="{e(x['id'])}">
<div class="side"><b>{i:02d}　{e(x['theme'])}</b><span>{e(x['scope'])}</span></div>
<div class="copy"><div class="meta"><span>{e(x['provision'])}</span><strong>{e(x['statusLabel'])}</strong></div>
<h2>{e(x['name'])}</h2><p>{e(x['latest']['text'])}</p>
<details><summary>适用条件与决定权</summary><dl>{fields}</dl>{history}</details>
<div class="sources">{' '.join(links)}</div>
<small>文件节点　{e(x['whenLabel'])}　·　记录更新　{e(x['latest']['date'])}</small></div></article>""")
    page = (Path(__file__).parent / "regulation.html").read_text("utf8")
    values = dict(FILTERS=filters, ITEMS="".join(cards), N=str(len(cards)), DATE=e(panel["updatedAt"][:10]))
    for key, value in values.items():
        page = page.replace("{{"+key+"}}", value)
    out.mkdir(exist_ok=True, parents=True)
    (out / "index.html").write_text(page, encoding="utf8")
