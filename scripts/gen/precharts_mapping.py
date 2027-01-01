"""Opt-in article-level routing for manually reviewed precharts.

Legacy packs are unchanged; reviewed packs must match the current locked plan.
Do not silently fall back to section FIFO if a reviewed pack fails validation.
"""
from collections import defaultdict, Counter
from pathlib import Path
import re

def map_pack(pack, plan, batches, blob_dir=None):
    if not pack or 'mappingVersion' not in pack:
        return None
    if pack['mappingVersion'] != 1 or not isinstance(plan,dict) or plan.get('status') != 'locked' or pack.get('issueDay') != plan.get('issueDay'):
        raise ValueError('reviewed prechart plan mismatch')
    cols=plan.get('columns') or []
    charts=pack.get('charts') or []
    if pack.get('total') != len(charts) or not charts:
        raise ValueError('reviewed prechart count mismatch')
    by_number=defaultdict(list)
    seen=set()
    for ch in charts:
        n=ch.get('articleNo')
        if type(n) is not int or not 1<=n<=len(cols):
            raise ValueError('invalid reviewed article number')
        col=cols[n-1]
        if (ch.get('section'),ch.get('articleTitle')) != (col.get('section'),col.get('workingTitle')):
            raise ValueError(f'reviewed prechart does not match plan #{n}')
        url=ch.get('url','')
        if not re.fullmatch(r'/_blob/[a-f0-9]{32}',url) or url in seen:
            raise ValueError('invalid or duplicate reviewed figure')
        if blob_dir is not None and not (Path(blob_dir)/(url.rsplit('/',1)[1]+'.svg')).is_file():
            raise ValueError(f'missing reviewed figure {url}')
        seen.add(url)
        by_number[n].append(ch)
    by_section=defaultdict(list)
    for n,c in enumerate(cols,1):
        by_section[c['section']].append(n)
    actual=Counter(s for _,pairs in batches for s,_ in pairs)
    expected=Counter(c['section'] for c in cols)
    if actual != expected:
        raise ValueError('locked plan and generator article slots differ')
    occurrence=Counter()
    result={}
    for bidx,(_,pairs) in enumerate(batches):
        result[bidx]=[]
        for sec,_ in pairs:
            n=by_section[sec][occurrence[sec]]
            occurrence[sec]+=1
            result[bidx].append({'articleNo':n,'articleTitle':cols[n-1]['workingTitle'],
                'section':sec,'charts':by_number[n]})
    return result

def attach_reviewed(article, slot):
    """Only use reviewed charts for this slot; source list is deduplicated by URL."""
    if article.get('section') != slot['section']:
        raise ValueError(f"wrong section for locked plan slot {slot['articleNo']}")
    charts=slot['charts']
    if not charts:
        return
    body=article.setdefault('body',[])
    hs=[b.get('text') for b in body if b.get('t')=='h' and b.get('text')]
    if not hs:
        hs=['核心拆解'];body.insert(0,{'t':'h','text':hs[0]})
    # Reviewed artwork takes priority; no unreviewed generated inline chart for that slot.
    article['figures']=[{k:c[k] for k in ('file','url','title','alt','caption','kind','span')} |
        {'after':hs[min(i,len(hs)-1)]} for i,c in enumerate(charts)]
    sources=article.setdefault('sources',[])
    existing={s.get('url') for s in sources if isinstance(s,dict)}
    for ch in charts:
        for ref in ch.get('sources') or []:
            url=ref.get('url','')
            if url.startswith('https://') and url not in existing:
                sources.append({k:ref[k] for k in ('label','url','level')})
                existing.add(url)

def verify_attachment(articles, expected):
    """After proofread, all approved figures must still be on their intended draft."""
    actual={}
    approved={u for urls in expected.values() for u in urls}
    for article in articles:
        for figure in article.get('figures') or []:
            url=figure.get('url')
            if url in approved:
                actual.setdefault(url,[]).append(article.get('id'))
    for article_id, urls in expected.items():
        for url in urls:
            if actual.get(url) != [article_id]:
                raise ValueError(f"reviewed chart missing, duplicated or moved: {article_id} {url}")
