"""Compile the public reading desk from launch lessons, web exclusives and released issues."""
from html import escape as esc
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET
from urllib.parse import urlparse
from hashlib import sha256

ROOT=Path(__file__).resolve().parents[2]
SRC=ROOT/'scripts/reading'


def navigation(html):
    """Insert real links into the two existing React entry points, preserving its state."""
    search='(0,o.jsx)("button",{className:"nav-search"'
    grid='className:"colgrid",children:eo.map('
    if html.count(search)!=1 or html.count(grid)!=1:
        raise ValueError("周刊主导航或栏目目录结构已变化，请更新读图课入口")
    anchor='(0,o.jsx)("a",{className:"reading-link",href:"./reading/",children:"读图课"}),'
    start=html.index(grid)
    stop=html.index('},n.name))})',start)+len('},n.name))')
    card=('(0,o.jsxs)("a",{className:"col reading-link",href:"./reading/",children:['
          '(0,o.jsx)("h3",{children:"读图课"}),(0,o.jsx)("p",{children:"从一张图读懂工艺、成本和产业决策。附算例、原始资料与自测。"}),'
          '(0,o.jsx)("span",{className:"count",children:"进入 →"})]},"reading")')
    html=html[:stop]+']'+html[stop:]
    return html.replace(grid,'className:"colgrid",children:['+card+',...eo.map(').replace(search,anchor+search)


def miniature(slug):
    ink,green,red,pale='#133937','#07776b','#bc4d2b','#a8d1c3'
    start='<svg viewBox="0 0 300 138" aria-hidden="true" fill="none" xmlns="http://www.w3.org/2000/svg">'
    def bar(x,y,w,h,color):return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="2" fill="{color}"/>'
    def dot(x,y,r,c):return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>'
    art=''
    if slug=='swiss-credit':
        for i,(w,c) in enumerate([(258,red),(223,green),(179,green),(85,green),(81,green),(49,green),(40,green)]):
            art+=bar(26,9+18*i,w,12,c)
        art+=bar(22,4,2,130,ink)
    elif slug=='wafer-to-package':
        art+=f'<circle cx="72" cy="69" r="64" stroke="{ink}" stroke-width="3"/>'
        for i in range(-6,7):
            for j in range(-6,7):
                if i*i+j*j<=39:art+=bar(68+i*9,65+j*9,8,8,red if i==2 and j==-2 else green if (i+j)%4 else '#489a89')
        art+=f'<path stroke="{ink}" stroke-width="2.5" d="M143 69h32l-8-7m8 7-8 7"/>'
        art+=bar(184,18,108,102,ink)+bar(189,23,98,92,pale)+bar(215,39,46,60,ink)
        for j in range(2):
            art+=bar(218+21*j,42,19,54,green)
            for k in range(3):art+=bar(193+j*73,37+k*23,17,18,red)
    elif slug=='service-recovery':
        for i,(mins,c) in enumerate([(45,red),(20,ink),(5,green)]):
            y=18+39*i
            art+=bar(46,y,225,22,'#d5e6de')+bar(46,y,5*mins,22,c)
            art+=f'<text x="37" y="{y+17}" text-anchor="end" font-size="17" fill="{ink}" font-weight="650">{mins}</text>'
    elif slug=='two-safety-clocks':
        for j,c in enumerate([green,ink]):
            y=36+64*j
            art+=bar(24,y,254,3,c)
            for k in range(12):art+=bar(24+23*k,y-7,2,17,c)
            for k in (0,5+j,11):
                x=25+23*k
                art+=dot(x,y,12,c)+dot(x,y,6,'#e8f0ec')
            art+=bar(38,y-19,87 if not j else 110,7,red if j else c)
    elif slug=='proof-checks':
        for i in range(4):
            x=16+i*69;y=38-i%2*12;c=red if i==1 else green
            art+=bar(x,y,56,80,'#ffffff')+bar(x,y,56,6,c)
            for j in range(3):art+=bar(x+9,y+16+j*9,27+j*5,4,pale)
            art+=f'<path stroke="{c}" d="M{x+14} {y+57}l9 9 20-20" stroke-width="6"/>'
    elif slug=='spv-waterfall':
        for i,(y,h,c) in enumerate([(66,58,ink),(66,8,red),(74,50,ink),(23,51,green),(23,12,red),(35,89,green)]):
            art+=bar(11+47*i,y,40,h,c)
        art+=bar(8,125,284,2,ink)
    else:
        for i,w in enumerate((103,137,171,206)):
            art+=dot(26,24+30*i,9,red if i==1 else pale)+bar(49,15+30*i,w,18,green)
        art+=bar(47,9,2,120,ink)
    return start+art+'</svg>'


def head(title,desc,base):
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#00685c">
<title>{esc(title)} · AI商业周刊</title><meta name="description" content="{esc(desc)}">
<link rel="stylesheet" href="{base}reading.css"><link rel="icon" href="{base}../icons/favicon-48.png">
<script defer src="{base}reading.js"></script></head><body><div class="wrap">
<header class="mast"><a class="brand" href="{base}../"><b>AI</b>商业周刊</a><nav aria-label="周刊导航">
<a href="{base}../">本期周刊</a><a href="{base}../#today">今日</a><a class="current" href="{base}">读图课</a></nav></header>'''


def end(base):
    return f'''<footer class="foot"><a href="{base}">AI商业周刊　/　读图课</a><a href="{base}../">返回周刊首页 ↗</a></footer></div></body></html>'''


def index(lessons):
    # Keep the paired semiconductor lessons consecutive in the directory.
    first=lessons[0] if lessons[0].get('no') else lessons[-1]
    issued=sum(bool(x.get('no')) for x in lessons)
    categories=list(dict.fromkeys(x['category'] for x in lessons))
    filters=''.join(f'<button data-topic="{esc(c)}" aria-pressed="{str(not c).lower()}">{esc(c or "全部")}</button>' for c in ['',*categories])
    listing=''
    for n,x in enumerate(lessons):
        slug=x['slug']
        listing+=f'''<a class="entry" data-topic="{esc(x["category"])}" href="./{slug}/">
<span class="number">{len(lessons)-n if x.get("no") else 1+n-issued:02d}</span><div class="thumb">{miniature(slug)}</div>
<div class="info"><span class="eyebrow">{esc(x["category"])}　/　{esc(x["kind"])}</span>
<h3>{esc(x["title"])}</h3><p>{esc(x["deck"])}</p></div><span class="arrow" aria-hidden="true">↗</span></a>'''
    title="从一张图读懂一个产业概念。沿着图中的数字、箭头和单位，找出影响商业判断的关键条件。"
    return head("读图课",title,"./")+f'''<main><div class="hero"><div><div class="eyebrow">AI 商业周刊　/　常设栏目</div><h1>读图课</h1><p>{title}</p></div>
<a class="feature" href="./{first["slug"]}/"><div class="fline"><small>{'本周图解' if first.get('no') else '推荐阅读　/　动手算'}</small><span>阅读 ↗</span></div>
{miniature(first["slug"])}<h2>{esc(first["title"])}</h2></a></div>
<section class="catalog"><div class="catalog-head"><h2>全部图解</h2><small aria-live="polite" id="count">{len(lessons)} 篇</small>
<div class="filters" aria-label="按主题筛选" hidden>{filters}</div></div>{listing}</section></main>'''+end('./')


def simulator(key):
    cap=key=='capacity'
    if key not in ('capacity','returns'):return ''
    fields=[('每月投片',.5,3,.1,1,' 万片'),('存储配套',1,18,1,8,' 万套'),('封装能力',1,18,1,10,' 万套'),('终测通过率',50,100,1,90,'%')] if cap else [
      ('底层退出倍数',0,4,.1,2,' 倍'),('入场费率',0,20,1,10,'%'),('利润分成比例',0,40,1,20,'%'),('持有期限',1,12,1,5,' 年')]
    controls=''.join(f'<label for="v{i}">{label}<output for="v{i}"></output><input aria-label="{label}" type="range" id="v{i}" min="{lo}" max="{hi}" step="{step}" value="{v}" data-unit="{unit}"></label>' for i,(label,lo,hi,step,v,unit) in enumerate(fields))
    bars=''.join(f'<div class="meter"><span>{lab}</span><i></i><span></span></div>'for lab in ['逻辑','存储','封装']) if cap else ''
    heading='把每月投片从 1 万改到 2 万' if cap else '保持退出倍数，试着延后回款'
    hint='三条横线的单位为万套／月。固定产品分配 25%，每片 120 颗，裸片合格率 40%，每件用两颗。' if cap else '假定出资 100 万元，先付入场费，只对正增值提成，期末一次退出，不计税及其他费用。'
    return f'''<div id="experiment" class="lab" data-calc="{key}" hidden><div class="label">动手算　/　教学假设<button type="button">恢复初值</button></div>
<h2>{heading}</h2>{controls}{bars}<div class="result" aria-live="polite"><strong class="big"></strong><p class="explain"></p></div><p class="hint">{hint}</p></div>'''


def detail(x,previous,nxt):
    e=esc
    sections=x["sections"]
    toc=''.join(f'<a href="#part{i}">{e(part[0])}</a>' for i,part in enumerate(sections))
    article=''
    for i,part in enumerate(sections):
        paras=''.join(f'<p>{e(p)}</p>'for p in part[1:])
        article+=f'<section id="part{i}"><h2>{e(part[0])}</h2>{paras}</section>'
        if i==1:article+=simulator(x.get("calculator"))
    if x.get('quiz'):
        ask,ans=x['quiz']
        article+=f'<div class="quiz"><b>读图自测</b><h2>{e(ask)}</h2><details><summary>查看解答</summary><p>{e(ans)}</p></details></div>'
    refs=''
    for label,context,url in x['sources']:
        if urlparse(url).scheme!='https' or not urlparse(url).hostname:raise ValueError("参考链接须为 HTTPS")
        refs+=f'<li><a href="{e(url)}" target="_blank" rel="noopener noreferrer">{e(label)} ↗</a><span>{e(context)}</span></li>'
    indexlink='<a href="../">全部图解</a>'
    def link(other,direction):
        return f'<a href="../{other["slug"]}/"><small>{direction}</small>{e(other["title"])}</a>' if other else indexlink
    title=e(x["title"])
    return head(x['title']+' · 读图课',x['deck'],'../')+f'''<main><div class="crumb"><a href="../">← 读图课目录</a><time>{e(x["day"].replace("-","."))}</time></div>
<article><div class="intro"><div class="eyebrow">{e(x["category"])}　/　{e(x["kind"])}</div><h1>{title}</h1><p>{e(x["deck"])}</p></div>
<figure class="liv-chart"><figcaption class="liv-chart-t">{title}</figcaption>
<img src="./figure.svg" alt="{e(x["alt"])}"><p class="liv-chart-n">{e(x["caption"])}</p>
<div class="figure-links"><a href="./figure.svg" target="_blank" rel="noopener">在新窗口查看原图 ↗</a></div></figure>
<div class="bodygrid"><nav class="toc" aria-label="本篇目录"><b>本篇导读</b>{toc}<a href="#references">来源与口径</a></nav>
<div class="text">{article}<div class="refs" id="references"><h2>来源与口径</h2><ol>{refs}</ol></div></div></div></article>
<nav class="endnav" aria-label="连续阅读">{link(previous,"← 上一篇")}{link(nxt,"下一篇 →")}</nav></main>'''+end('../')


def released(root):
    """An approved issue's content is the publication record. Never scan unmerged drafts."""
    for meta in sorted((root/'data/issues').glob('????-??-??.json'),reverse=True):
        m=json.loads(meta.read_text("utf8"))
        if int(m['no'])<12 or m["day"]<'2027-01-09' or not m.get('contentAsset'):continue
        key=m['contentAsset']
        if not re.fullmatch('[0-9a-f]{32}',key):raise ValueError("周刊内容编号无效")
        doc=json.loads((root/'assets/blob'/f'{key}.json').read_text("utf8"))
        for a in doc.get('articles',[]):
            if a.get('section')!='读图课':continue
            raw=json.dumps({k:v for k,v in a.items() if k!='readingProof'},ensure_ascii=False,sort_keys=True,separators=(',',':'))
            if (m['day'],m['no'])!=(doc['day'],doc['no']) or a['readingProof']['article']!=sha256(raw.encode()).hexdigest():
                raise ValueError("已刊讲解与核验记录不符")
            f=a['figures'][0]
            file=f["url"].split("/")[-1]
            if not re.fullmatch('[0-9a-f]{32}',file):raise ValueError("图表编号无效")
            svg=(root/'assets/blob'/f'{file}.svg').read_text("utf8")
            if a['readingProof']['svg']!=sha256(svg.encode()).hexdigest():raise ValueError("已刊图表与核验记录不符")
            parts=[]
            for p in a['body']:
                if p['t']=='h':parts.append([p['text']])
                elif p['t']=='p':parts[-1].append(p['text'])
            yield dict(slug='issue-'+m['day'],title=a['title'],deck=a['deck'],day=m['day'],no=m['no'],
                       sections=parts,category='每周新课',kind=f'第 {m["no"]} 期',caption=f['caption'],alt=f['alt'],
                       sources=[[r['label'],r['level'],r['url']]for r in a['sources']],svg=svg)


def build(out,root=ROOT):
    launch=json.loads((root/'data/reading/launch.json').read_text("utf8"))
    if len(launch)!=5:raise ValueError("创刊五课不完整")
    web=json.loads((root/'data/reading/web.json').read_text('utf8'))
    lessons=list(released(root))+launch+web
    out.mkdir(parents=True,exist_ok=True)
    app=root/'scripts/app'
    css=(app/'extras.css').read_text('utf8')
    css=css[css.index('/* Charts stay'):css.index('/* Main navigation')]
    viewer=(app/'extras.js').read_text('utf8')
    viewer=viewer[viewer.index('(function chartReader()'):]
    write=lambda file,text:file.write_text(text,encoding='utf8')
    write(out/'reading.css',(SRC/'reading.css').read_text('utf8')+css)
    write(out/'reading.js',(SRC/'reading.js').read_text('utf8')+'\n'+viewer)
    seen=set()
    for i,lesson in enumerate(lessons):
        slug=lesson['slug']
        if not re.fullmatch('[a-z0-9-]+',slug) or slug in seen:raise ValueError("重复或无效的课名")
        seen.add(slug)
        if lesson in web:
            folder=out/slug
            folder.mkdir(exist_ok=True)
            write(folder/'index.html',(SRC/(slug+'.html')).read_text('utf8'))
            continue
        svg=lesson.get('svg') or (root/'reference/editorial_briefs/figures'/f'{slug}.svg').read_text("utf8")
        if slug=='two-safety-clocks':
            svg=svg.replace('新模型可用','训练完成').replace('模型可用后','训练完成后').replace('第 3—5 页','第 3、20–21 页')
        if not lesson['sources'] or len(lesson['sections'])<3 or not ET.fromstring(svg).get('viewBox'):raise ValueError(slug)
        folder=out/slug
        folder.mkdir(exist_ok=True)
        write(folder/'figure.svg',svg)
        write(folder/'index.html',detail(lesson,lessons[i-1] if i else None,lessons[i+1] if i+1<len(lessons) else None))
    write(out/'index.html',index(lessons))
    if (root/'data/sitedata/watch-ai-regulation.json').is_file():
        from . import regulation
        regulation.build(root,out.parent/'regulation')
