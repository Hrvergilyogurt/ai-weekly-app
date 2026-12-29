"""Five offline scenarios, using real printing and the same code as the review job."""
from pathlib import Path
import copy
import datetime as dt
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from . import refresh11 as f
from . import issue11_review as v
from . import common as c

DAY, CA, LAW = f.DAY, 'platform', 's6088'
EARLY='2027-01-01T06:05:00+08:00'
AM='2027-01-02T09:45:00+08:00'
PM='2027-01-02T13:05:00+08:00'
date=dt.datetime.fromisoformat
REAL=v.review
base=v.read_checks()
plan=f.read(c.ROOT/f.PLAN)
for key in f.KEYS:
    base[key].update(checkedAt=None,status='pending',wording='模拟原阶段待核查。',evidence=[])

def result(checks,key,ok,t):
    assert date(t)>=date(checks[key]['reviewAfter'])
    ev=[]
    if ok:
        # Synthetic reference, used offline solely for matching the existing URL allowlist.
        domain='cases.stretto.com' if key==CA else 'www.govinfo.gov'
        ev=[dict(url=f'https://{domain}/__offline_test_only__/{key}',locator='纯模拟材料，第1段，非真实文书')]
    word={CA:('法院已批准出售。尚无平台交割凭证。','Character.AI平台已完成交割。'),
          LAW:('S. 6088已送交总统。尚无最终处置凭证。','S. 6088已成为法律。')}[key][int(ok)]
    checks[key].update(status='verified' if ok else 'unresolved',checkedAt=t,
                       wording=word,evidence=ev,note='离线模拟，非现实结论。'+('匹配模拟原件。' if ok else '无后续原件。'))
    REAL(checks,date(t))
def marker(checks,key):
    return {CA:dict(verified='平台核实',unresolved='平台未决'),LAW:dict(verified='法案核实',unresolved='法案未决',pending='法案待查')}[key][checks[key]['status']]
def line(checks,key):
    return '模拟检验。'+marker(checks,key)+'。'+checks[key]['wording']
def src(key):
    return {'label':'销售令背景' if key==CA else '送签背景','url':base[key]['lookup'][1],'level':'第三方可核实'}
def nodes(checks):
    return [dict(value=marker(checks,k),unit='模拟',text=checks[k]['wording'],src=src(k)) for k in (LAW,CA)]
def make(checks):
    label='试排样张 · 禁止发布'
    doc=dict(no=11,day=DAY,dateLabel='2027年1月2日 · 模拟严禁发布',asOf='模拟审阅 09:45',theme=plan['theme'],
      generated={'at':AM,'by':label},front=dict(title='审阅稿版本核查（模拟）',byline=label,
      paras=[line(checks,k) for k in (LAW,CA)],figures=nodes(checks)),articles=[])
    weekly={'day':DAY,'range':'离线对照样张','overview':[]}
    for k,seg in [(LAW,'宏观与政策'),(CA,'应用、软件与入口')]:
        weekly['overview'].append(dict(seg=seg,temp='持平',headline=line(checks,k),reading='本行只供排版演练',sources=[src(k)]))
    for i,a in enumerate(plan['columns'],1):
        keys=[LAW,CA] if i in (1,27,28) else [LAW] if i in (2,4,8,12,16) else [CA] if i==25 else []
        title=a['workingTitle']
        deck='本页为第11期同步测试用缩样，保留原栏目顺序和标题。'
        body=[dict(t='p',text='本页仅供验证复核后其他稿件是否保持原样，未载入正式内文。')]
        if keys:
            deck=''.join(line(checks,k) for k in keys)
            body=[dict(t='p',text=line(checks,k)) for k in keys]
            if i==27: body.append(dict(t='table',head=['核对项','模拟结果'],rows=[[k,line(checks,k)] for k in keys],note='仅供测试，不得刊发。'))
        doc['articles'].append(dict(id=f'n11-{i:02}',section=a['section'],title=title,deck=deck,byline=label,minutes=1,module=a['module'],
             body=body,sources=[src(k) for k in keys] or [dict(label='本期选题说明',url='https://github.com/Hrvergilyogurt/ai-weekly-app/issues/13',level='第三方可核实')]))
    return doc,weekly

def morning(root, checks):
    d, w = make(checks)
    d['articles'][0]['body'][0]['text'] += '保留编辑补写的句子。'
    d['articles'][6]['body'][0]['text'] = '手工改写的第七篇第三段。'
    d['theme']='上午待查版本与算力融资'
    weekly=f.read(c.ROOT/'data/weekly/2026-12-26.json')
    weekly.update(day=DAY,no=11)
    weekly['overview']=w['overview']+[dict(x,headline='对照行，检验非目标段落是否保留。',reading='保留原记录')
                                      for x in weekly['overview'] if x['seg'] not in ('宏观与政策','应用、软件与入口')]
    c.save_json(root/f.WEEK,weekly)
    src=root/'morning.json'
    c.save_json(src,d)
    tmp=root/'morning.pdf'
    info=f.render_issue_pdf(src,tmp,repo_root=root)
    with patch.object(c,'BLOB_DIR',root/f.BLOBS):
        pid,url=c.store_blob(tmp.read_bytes(),'pdf')
        d['pdf']=dict(id=pid,url=url,pages=info['pages'],sizeBytes=info['sizeBytes'],name='morning.pdf')
        cid,_=c.store_blob(f.encoded(d),'json')
    m={k:d[k] for k in ('no','day','theme','dateLabel','generated','asOf','pdf')}
    m.update(contentAsset=cid,articles=[])
    c.save_json(root/f.META,m)
    (root/f.PROOF).write_text('原稿人工批注须保留\n','utf-8')
    return d,weekly


def edits(doc, weekly, before, after):
    changes=[dict(scope='theme',old='上午待查版本',new='下午复核版本')]
    def walk(scope,obj,path):
        if isinstance(obj,str):
            for k in f.KEYS:
                if marker(before,k)==marker(after,k):
                    continue
                for old,new in [(marker(before,k),marker(after,k)),(before[k]['wording'],after[k]['wording'])]:
                    if old in obj:
                        changes.append(dict(scope=scope,path=path,old=old,new=new))
        elif isinstance(obj,list):
            for i,value in enumerate(obj):
                walk(scope,value,path+[i])
        elif isinstance(obj,dict):
            for name,value in obj.items():
                if name not in ('sources','src'):
                    walk(scope,value,path+[name])
    for a in doc['articles']:
        walk(a['id'],a,[])
    walk('front',doc['front'],[])
    walk('weekly',weekly,[])
    forbid=['法案待查','上午待查版本','模拟原阶段待核查']
    if marker(before,CA)!=marker(after,CA):
        forbid+=['平台未决','尚无平台交割凭证']
    return dict(edits=changes,forbid=forbid,head='a'*40)


class ReviewRefresh(unittest.TestCase):
    def test_5_outcomes(self):
        cases=[('VV',True,True,False),('VU',True,False,False),('UV',False,True,False),
               ('UU',False,False,False),('late',False,True,True)]
        with tempfile.TemporaryDirectory() as temp, patch.object(v,'review',lambda checks,now=None:REAL(checks,now or date(PM))):
            for name,first,law,late in cases:
                with self.subTest(case=name):
                    before=copy.deepcopy(base)
                    result(before,CA,first,EARLY)
                    am=Path(temp)/('morning-'+str(first))
                    if not am.exists():
                        am.mkdir()
                        morning(am,before)
                    m,d,w=f.load(am)
                    root=Path(temp)/name
                    shutil.copytree(am,root)
                    checks=copy.deepcopy(before)
                    if not first:
                        result(checks,CA,late,PM)
                    result(checks,LAW,law,PM)
                    record=dict(issueDay=DAY,checks=checks,refresh=edits(d,w,before,checks))
                    with self.assertRaises(ValueError):
                        f.verify(root,record)
                    with self.assertRaises(ValueError):
                        f.correction(copy.deepcopy(d),w,dict(scope='n11-01',path=['deck'],old='已被人工改写',new='新稿'),root)
                    meta=f.refresh(root,record,date(PM))
                    hits,_,sha=f.verify(root,record)
                    new,doc,wk=f.load(root)
                    self.assertEqual(m,f.load(am)[0])
                    self.assertNotEqual(m['pdf']['id'],meta['pdf']['id'])
                    self.assertNotEqual(m['contentAsset'],meta['contentAsset'])
                    self.assertEqual(d['articles'][6],doc['articles'][6])
                    self.assertEqual(len(doc['articles']),28)
                    self.assertIn('保留编辑补写的句子',str(doc['articles'][0]))
                    self.assertIn('原稿人工批注须保留',(root/f.PROOF).read_text())
                    self.assertIn(sha,(root/f.PROOF).read_text())
                    self.assertEqual(w['overview'][2:],wk['overview'][2:])
                    for k in f.KEYS:
                        self.assertIn(checks[k]['wording'],str(wk['overview']))
                        self.assertIn(checks[k]['wording'],str(doc['articles'][26]['body'][-1]))
                    args=['owner/repo','a'*40,new['pdf']['id'],'https://example.org/artifact',(root/f.RECEIPT).read_text()]
                    link=f.pr_body('人工批注',*args)
                    self.assertIn(new['pdf']['id']+'.pdf',link)
                    self.assertIn('人工批注',link)
                    self.assertEqual(f.pr_body(link,*args),link)
                    # Both references point to the same valid but obsolete morning PDF.
                    new['pdf']=doc['pdf']=m['pdf']
                    with patch.object(c,'BLOB_DIR',root/f.BLOBS):
                        new['contentAsset'],_=c.store_blob(f.encoded(doc),'json')
                    c.save_json(root/f.META,new)
                    with self.assertRaisesRegex(ValueError,'仍有旧结论|PDF 缺少|复核时点'):
                        f.verify(root,record)
                    print(f'[PASS] {name} articles=28 PDF={meta["pdf"]["pages"]} pages SHA256={sha} hits={hits} manual=preserved stale=blocked PR=verified')

    def test_lock_and_early(self):
        for status in ('confirmed','locked'):
            with self.assertRaises(ValueError):
                f.plan_ok(dict(plan,status=status))
        with self.assertRaises(ValueError):
            f.ready(dict(issueDay=DAY,checks=base),date(AM))
