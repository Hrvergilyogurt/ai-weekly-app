"""Re-typeset the existing 11th issue in a private working tree. Never generate new copy."""
import copy
import datetime as dt
import hashlib
import html
import json
import re
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from unittest.mock import patch

from . import issue11_review as gate, common, audit_issue
from .render.issue_pdf import render_issue_pdf

DAY = gate.DAY
BRANCH = 'issue-review/' + DAY
META = Path(f'data/issues/{DAY}.json')
WEEK = Path(f'data/weekly/{DAY}.json')
PROOF = META.with_suffix('.proofread.md')
PLAN = Path(f'data/plans/{DAY}.json')
RECORD = PLAN.parent / 'rechecks' / PLAN.name
RECEIPT = META.with_suffix('.refresh.md')
BLOBS = Path('assets/blob')
KEYS = ('s6088', 'platform')
TITLES = {'s6088': 'S. 6088', 'platform': 'Character.AI'}
BEGIN = '<!-- issue11:refresh -->'
END = '<!-- /issue11:refresh -->'


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(p):
    return json.loads(p.read_text(encoding='utf-8'))


def encoded(doc):
    return (json.dumps(doc, ensure_ascii=False, indent=2) + '\n').encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def norm(s):
    return re.sub(r'\s+|[\u200b\u00ad]', '', unicodedata.normalize('NFKC', s))


def plan_ok(doc):
    require((doc.get('issueDay'), doc.get('issueNo')) == (DAY, 11)
            and doc.get('status') in ('draft', 'confirmed', 'locked'),
            '期号、日期或状态有变，拒绝刷新')


def ready(record, now):
    require(record['issueDay'] == DAY and set(record['checks']) == set(KEYS), '复核记录期次不符')
    checks = record['checks']
    gate.review(checks, now)
    for k, item in checks.items():
        require(item['status'] in ('verified', 'unresolved'), f'{k} 尚未完成复核')
        require(dt.datetime.fromisoformat(item['checkedAt']) >= dt.datetime.fromisoformat(gate.WINDOWS[k]),
                f'{k} 尚未到复核时间')
        require(8 <= len(item['wording'].strip()) <= 100 and '\n' not in item['wording'], '请使用8至100字独立结论')
        if item['status'] == 'unresolved':
            require(not re.search(r'已(?:经|正式)?(?:完成交割|交割|签署|成法|生效|成为法律|终止)|自动(?:终止|生效)', item['wording']),
                    '未决结论不可断言后续结果')
    require(dt.datetime.fromisoformat(checks['s6088']['checkedAt']) >=
            dt.datetime.fromisoformat('2027-01-02T13:05:00+08:00'), '尚未完成13:05复核')
    return checks


def load(root):
    meta = read(root / META)
    require(re.fullmatch('[0-9a-f]{32}', meta['contentAsset']), '正文指针异常')
    doc = read(root / BLOBS / (meta['contentAsset'] + '.json'))
    weekly = read(root / WEEK)
    for obj in (doc, meta, weekly):
        require(obj['day'] == DAY and obj['no'] == 11, '审阅稿期次不符')
    require(meta['pdf'] == doc['pdf'], '原有 PDF 指针冲突')
    return meta, doc, weekly


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k not in ('sources', 'src', 'url', 'pdf', 'generated', 'related'):
                yield from strings(v)


def correction(doc, weekly, change, root):
    """Exact text edits only. Never replace entire objects or accept user-supplied paths."""
    scope = change['scope']
    old, new = change['old'], change['new']
    require(isinstance(old, str) and isinstance(new, str) and 3 <= len(old) <= 1000 and
            1 <= len(new) <= 1200 and old != new, '无效勘误片段')
    if scope.startswith('svg:'):
        bid = scope[4:]
        require(re.fullmatch(r'[a-zA-Z0-9_-]{4,120}', bid), '图表编号异常')
        refs = [f for a in doc['articles'] for f in a.get('figures', []) if f['url'] == '/_blob/' + bid]
        require(refs, '未找到引用图表')
        path = root / BLOBS / (bid + '.svg')
        svg = path.read_text('utf-8')
        require(svg.count(old) == 1 and re.search(r'>[^<>]*' + re.escape(old) + r'[^<>]*<', svg),
                '图表文字不唯一或已修改')
        require(not re.search(r'[<>]', old), '只能修订图表纯文字')
        data = svg.replace(old, html.escape(new, quote=True)).encode()
        import xml.etree.ElementTree as ET
        ET.fromstring(data)
        new_id = hashlib.md5(data).hexdigest()
        (root / BLOBS / (new_id + '.svg')).write_bytes(data)
        for fig in refs:
            fig['url'] = '/_blob/' + new_id
        return
    scopes = {a['id']: a for a in doc['articles']}
    scopes.update(front=doc['front'], weekly=weekly)
    if scope == 'theme':
        target, key = doc, 'theme'
    else:
        require(scope in scopes, '未知稿号或字段')
        target = scopes[scope]
        path = change['path']
        require(isinstance(path, list) and path and all(
            (type(p) is int and p >= 0) or p in {
                'title','deck','body','text','rows','head','note','items','name','q','a','paras',
                'figures','value','caption','alt','overview','reading','headline','news','summary',
                'ahead','event','watch','focus','description','sub','bubble','dims','key','markets','lines'
            } for p in path), '只允许修改正文、图注和周纵览文字')
        for part in path[:-1]:
            target = target[part]
        key = path[-1]
    require(isinstance(target[key], str) and target[key].count(old) == 1, f'{scope} 原句不存在或不唯一，保留人工改动')
    target[key] = target[key].replace(old, new)


def sources(check):
    if check['status'] == 'verified':
        return [dict(label=str(e['locator'])[:300], url=e['url'], level='第三方可核实')
                for e in check['evidence']]
    return [dict(label='复核依据（仅说明原阶段）', url=check['lookup'][1], level='第三方可核实')]


def annotate(target, check):
    seen = {s['url'] for s in target['sources']}
    for src in sources(check):
        if src['url'] not in seen:
            target['sources'].append(src)
            seen.add(src['url'])


def prepare(doc, weekly, record, root):
    checks = record['checks']
    for change in record['refresh'].get('edits', []):
        correction(doc, weekly, change, root)
    # Reconcile literal old outcome sentences that remain after editorial edits.
    # Old outcomes are supplied by the reviewer, never inferred from the clock.
    stamp = dt.datetime.fromisoformat(checks['s6088']['checkedAt']).astimezone(common.BJ_TZ)
    label = stamp.strftime('%m月%d日 %H:%M')
    texts = [checks[k]['wording'].strip() for k in KEYS]
    for key, text in zip(KEYS, texts):
        check = checks[key]
        # Standalone, evidence-bound sentences. Do not renumber existing articles or figures.
        for a in doc['articles']:
            sec = a['section']
            hits = re.search(r'S\.\s*6088|芯片出口法案' if key == 's6088' else r'Character\.\s*AI|Smirks and Pangs',
                             ' '.join(strings(a)), re.I)
            if not (hits or sec in ('每周要闻', '本周辟误') or (key == 's6088' and sec == '封面故事')):
                continue
            if not any(text in s for s in strings(a['body'])):
                a['body'].append({'t':'note', 'text':f'{label} 更新。{text}'})
            annotate(a, check)
        seg = '宏观与政策' if key == 's6088' else '应用、软件与入口'
        for row in weekly['overview']:
            if row['seg'] == seg and text not in row['headline']:
                require(len(row['headline'] + ' ' + text) <= 300, '周纵览标题过长，请提供精确改稿')
                row['headline'] += ' ' + text
                if len(row['sources']) < 3:
                    for src in sources(check):
                        if len(row['sources']) < 3 and all(s['url'] != src['url'] for s in row['sources']):
                            row['sources'].append(src)
    # A dated block is guaranteed to print, even if a segment is absent from the weekly.
    addition = f'{label} 发刊前更新。' + ''.join(texts)
    paras = doc['front']['paras']
    if addition not in paras:
        if len(paras) < 12:
            paras.insert(0, addition)
        else:
            paras[0] = addition + ' ' + paras[0]
    cover = next(a for a in doc['articles'] if a['section'] == '封面故事')
    if texts[0] not in cover['deck'][:105]:
        cover['deck'] = texts[0] + ' ' + cover['deck']
    doc['asOf'] = stamp.strftime('%Y年%m月%d日 %H:%M（北京时间）')
    doc.pop('pdf', None)
    return texts


def validate_text(doc, weekly, record, root):
    gate.check_copy([doc, weekly], record['checks'])
    all_text = list(strings([doc, weekly]))
    for a in doc['articles']:
        for f in a.get('figures', []):
            url = f['url']
            require(re.fullmatch(r'/_blob/[a-zA-Z0-9_-]{4,120}', url), '图表路径异常')
            svg = (root / BLOBS / (url.split('/')[-1] + '.svg')).read_text('utf-8')
            all_text.append(html.unescape(re.sub(r'<[^>]+>', '', svg)))
    stale = record['refresh'].get('forbid', [])
    require(all(isinstance(s,str) and len(s) >= 3 for s in stale), '无效禁用片段')
    for text in all_text:
        require(not any(norm(s) in norm(text) for s in stale), '正文、周纵览或图表仍有旧结论')
    return stale


def verify(root, record):
    meta, doc, weekly = load(root)
    for schema, obj in [('issue_meta', meta), ('issue', doc), ('weekly', weekly)]:
        errors = common.validate_against_schema(schema, obj)
        require(not errors, str(errors[:3]))
    require(meta['theme'] == doc['theme'] and meta['asOf'] == doc['asOf'], '索引版本不匹配')
    body = (root / BLOBS / (meta['contentAsset']+'.json')).read_bytes()
    require(hashlib.md5(body).hexdigest() == meta['contentAsset'], '正文摘要不符')
    p = meta['pdf']
    require(re.fullmatch('[a-f0-9]{32}', p['id']) and p['url'] == '/_blob/' + p['id'], 'PDF 引用不匹配')
    pdf = root / BLOBS / (p['id']+'.pdf')
    data = pdf.read_bytes()
    require(hashlib.md5(data).hexdigest() == p['id'] and len(data) == p['sizeBytes'], 'PDF 文件不匹配')
    with patch.object(audit_issue, 'ROOT', root):
        errors, warnings = audit_issue.audit_issue_file(root / META)
    require(not errors, str(errors[:4]))
    stale = validate_text(doc, weekly, record, root)
    pages = subprocess.check_output(['pdftotext', '-raw', str(pdf), '-']).decode().split('\f')
    if not pages[-1].strip():
        pages.pop()
    require(len(pages) == p['pages'] and len(pages)>0, 'PDF 页数异常')
    found = {k: [] for k in KEYS}
    for i, page in enumerate(pages,1):
        s = norm(page)
        require(not any(norm(x) in s for x in stale), f'第{i}页仍有旧结论')
        for k in KEYS:
            if norm(record['checks'][k]['wording']) in s:
                found[k].append(i)
    require(1 in found['s6088'] and all(len(v)>=2 for v in found.values()), f'PDF 缺少最新结论 {found}')
    require(norm(doc['asOf']) in norm(pages[0]), 'PDF 复核时点不符')
    for key in KEYS:
        words = record['checks'][key]['wording'].strip()
        require(any(words in t for t in doc['front']['paras']), '卷首遗漏复核结论')
        for a in doc['articles']:
            if a['section'] in ('每周要闻','本周辟误') or (key=='s6088' and a['section']=='封面故事'):
                require(any(words in s for s in strings(a['body'])), '要闻、封面或辟误遗漏复核结论')
    return found, warnings, digest(data)


def revision(record):
    return digest(json.dumps(record,ensure_ascii=False,sort_keys=True).encode())


def refresh(root, record, now):
    checks = ready(record, now)
    meta, doc, weekly = load(root)
    require((root/PROOF).is_file(), '缺少上午校对报告')
    original = (root/PROOF).read_text('utf-8')
    original = original.split('<!-- issue11:history -->\n',1)[-1]
    require(not (root/RECEIPT).exists(), '已有刷新记录，请核对版本')
    prepare(doc, weekly, record, root)
    validate_text(doc, weekly, record, root)
    common.save_json(root/WEEK, weekly)
    with tempfile.TemporaryDirectory() as temp:
        src, dest = Path(temp)/'data.json', Path(temp)/'review.pdf'
        common.save_json(src,doc)
        info = render_issue_pdf(src,dest,repo_root=root)
        with patch.object(common,'BLOB_DIR',root/BLOBS):
            pid, url = common.store_blob(dest.read_bytes(),'pdf')
            doc['pdf'] = dict(id=pid, url=url, pages=info['pages'], sizeBytes=info['sizeBytes'],
                              name='AI商业周刊-第11期-20270102.pdf')
            meta['contentAsset'], _ = common.store_blob(encoded(doc),'json')
    meta.update(pdf=doc['pdf'], theme=doc['theme'], asOf=doc['asOf'])
    common.save_json(root/META, meta)
    found, warnings, sha = verify(root, record)
    lines = ['## 第11期复核校对报告', '', doc['asOf']+'　仅供审阅，未锁稿、未发布。', '']
    for k in KEYS:
        check = checks[k]
        outcome = '原件已核' if check['status']=='verified' else '证据不足，保留原阶段'
        lines += [f"### {TITLES[k]}　{outcome}", '', check['wording'], '',
                  'PDF 页码　'+ '、'.join(map(str,found[k])), '']
        lines += [f"- [{s['label']}]({s['url']})" for s in sources(check)] + ['']
    arts = doc['articles']
    lines += [f"正文共 {len(arts)} 篇，图表 {sum(len(a.get('figures',[])) for a in arts)} 张，来源 {sum(len(a['sources']) for a in arts)} 条。",
              f"本次校对通过结构、引用与 PDF 逐页复核。另有 {len(warnings)} 项提示。", *warnings,
              '', f"- 正文 ID　{meta['contentAsset']}", f"- PDF　{info['pages']} 页，{info['sizeBytes']} 字节，{pid}",
              f"- PDF SHA-256　{sha}", f"- 复核记录 SHA-256　{revision(record)}"]
    report = '\n'.join(lines) + '\n'
    (root/PROOF).write_text(report+'\n---\n\n## 上午校对及人工批注存档（历史数据）\n\n<!-- issue11:history -->\n'+original,'utf-8')
    (root/RECEIPT).write_text(report,'utf-8')
    return meta


def pr_body(old, repo, commit, pdf_id, artifact_url, report):
    require(BEGIN not in old or (old.count(BEGIN)==old.count(END)==1 and old.index(BEGIN)<old.index(END)),
            'PR 自动区块冲突')
    human = re.sub(re.escape(BEGIN)+'.*?'+re.escape(END)+r'\n*','',old,flags=re.S)
    human = human.replace('请在本 Run 页面顶部 Artifacts 下载，或合并后访问线上 PDF','上午附件仅作历史对照，请使用上方复核版')
    base = f'https://github.com/{repo}'
    body = (f'{BEGIN}\n## 第11期 · 最新复核版（待人工审阅）\n\n'
            f'[下载最新 PDF]({base}/raw/{commit}/{BLOBS}/{pdf_id}.pdf) · '
            f'[审阅附件]({artifact_url}) · [校对报告]({base}/blob/{commit}/{PROOF})\n\n'
            f'{report}\n以下为上午版本及人工说明，原下载附件仅供追溯。\n{END}\n\n'+human)
    require(len(body)<65536,'PR 描述过长，保留原文并停止')
    return body
