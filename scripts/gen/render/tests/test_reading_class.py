"""Offline weekly rehearsal. Never read API credentials or write to the release tree."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from scripts.gen import common, gen_plan, gen_precharts, reading_class as r, audit_issue
from scripts.gen.gemini import ResearchResult, SourceLink
from scripts.gen.meeting_materials import Materials, Hold
from scripts.reading import site

DAY='2027-01-09'
PLAN=dict(issueDay=DAY,issueNo=12,theme='单位成本与企业软件的验收')
URL='https://www.microsoft.com/en-us/research/testing-fixture'
QUOTE='The test team counts only accepted tasks.'
TEXT=(QUOTE+' This is a synthetic fixture for offline tests only. ')*8
RECORD=dict(status='待复核',text=TEXT,final=URL,chars=len(TEXT),sha256=r.digest(TEXT))
VERDICT=dict(primary=True,relevant=True,supported=True,mathAndUnits=True,noExtraClaims=True,cutoffOK=True,quote=QUOTE)
DRAFT=dict(
    title='同样的预算，不同的单位成本',deck='只改变最终通过验收的任务数量，就可以比较三种方案实际交付一件工作的成本。',
    claim='测试团队只把通过验收的任务计入交付量。',source='离线样本 · 交付方法说明',
    definition='返工后的单位成本用当月处理全部任务的总支出除以当月最终合格数量。前者包含人工、软件和复核成本。分母按通过验收的独立任务计算，同一件任务被退回重做多次也只能计一件。',
    assumption='假设各组当月总投入均为一千二百元，交付的任务规格相同，验收标准相同，分母是各组合格件数。',
    reading='由第一组移到第二组，合格件数增加，固定预算分摊到更多成品上。同样比较第二组与第三组，单位成本仍在下降，但下降幅度已经不同。',
    boundary='若提高通过率靠降低验收标准，前后的合格件就失去可比性。遗漏复核工时也会低估总支出，不能据此决定扩大采购。',
    unit='元/件',metric='每件合格成本',cases=[dict(label=k,inputs=[1200,n]) for k,n in zip(('甲组','乙组','丙组'),(60,80,100))])
DESK=Materials({},'',[])


def approved(root):
    plan=deepcopy(PLAN)
    blobs=root/'assets/blob'
    with (patch.object(r,'DATA_DIR',root/'data'),patch.object(common,'BLOB_DIR',blobs),patch.object(r,'BLOB_DIR',blobs),
          patch.object(r,'research_with_search',return_value=ResearchResult('测试',[SourceLink('测试',URL)])),
          patch.object(r.meeting_audit,'get_text',return_value=RECORD) as request,
          patch.object(r,'generate_json',side_effect=[DRAFT,VERDICT,VERDICT]) as model):
        r.prepare(plan)
        pack=dict(issueDay=DAY,charts=[])
        r.friday(plan,DAY,pack,False)
        assert pack['readingClass']['status']=='核验通过',pack['readingClass']
        path=root/'fixture.charts.json'
        common.save_json(path,pack)
        articles=[dict(section='图表精选'),dict(section='本周辟误')]
        report=r.saturday(plan,12,DAY,path,articles,DESK)
        assert len(articles)==3 and articles[1]['section']=='读图课',report
        assert model.call_count==3 and request.call_count==2
        return articles[1],plan,pack,path


class TestReading(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.enterContext(patch.object(r,'DATA_DIR',self.root/'data'))
        self.enterContext(patch.object(r,'BLOB_DIR',self.root/'assets/blob'))

    def test_11_sealed_even_with_wrong_date(self):
        for no,day in [(11,'2027-01-02'),(12,'2027-01-02'),(11,DAY)]:
            doc=dict(issueNo=no,issueDay=day,readingClass={'concept':'错误插入'})
            with patch.object(r,'research_with_search') as search,patch.object(r,'source') as src:
                pack={};articles=[]
                self.assertEqual(r.instruction(no,day),'')
                self.assertEqual(r.plan_lines(doc),[])
                r.friday(doc,day,pack,False)
                self.assertFalse(r.saturday(doc,no,day,None,articles,DESK))
                self.assertFalse(pack or articles or search.called or src.called)
                r.prepare(doc)
                self.assertNotIn('readingClass',doc)

    def test_plan_replay(self):
        prior=json.loads((common.ROOT/'data/plans/2026-12-26.json').read_text('utf8'))
        prior['columns'].append({
            'section': '国产替代观察',
            'workingTitle': '国产算力链本周量产验证与卡点复盘',
            'angle': '第12期起新增固定栏目回放测试，聚焦13环节卡点账本与供给良率核验，不与封面撞题。',
            'module': '课程模块一 · 1.2',
            'flexibility': 'adaptable',
        })
        with (patch.object(gen_plan,'next_issue_no',return_value=12),
              patch.object(gen_plan.plan_evidence,'primary_sources',return_value=[]),
              patch.object(gen_plan,'research_with_search',return_value=ResearchResult('离线回放')),
              patch.object(gen_plan,'generate_json',side_effect=lambda *a,**k:deepcopy(prior)) as model,
              patch.object(gen_plan,'save_json',side_effect=AssertionError('试排不可写入'))):
            doc=gen_plan.generate_plan('2027-01-04',dry_run=True)
        self.assertEqual(doc['issueDay'],DAY)
        self.assertIn('readingClass',model.call_args.args[0])
        self.assertFalse(r.problems(doc))
        self.assertIn('常设栏目 · 读图课',gen_plan.render_plan_markdown(doc))
        self.assertEqual(len(doc['columns']),len(prior['columns']))
        self.assertEqual(len(set(x['section'] for x in doc['columns'])),21)
        common.save_json(self.root/'data/plans/2027-01-09.json',doc)
        self.assertTrue(r.problems(dict(doc,issueDay='2027-01-16')))
        desk=Materials({},'',[Hold(99,'暂缓讨论','test-hold',('禁止复用',))])
        self.assertTrue(desk.errors(dict(readingClass=dict(concept='禁止复用'))))

    def test_numbers(self):
        for method,args,result in [('ratio',[1,3],33.33),('cost',[100,6],16.67),('bottleneck',[6,8,10],6),('net',[5,8],-3)]:
            self.assertEqual(r.compute(method,args)[0],result)
        for method,args in [('ratio',[2,1]),('ratio',[0,0]),('cost',[1,0]),('net',[True,2]),('cost',[1,float('inf')]),('net',[-2,3])]:
            with self.assertRaises(ValueError):r.compute(method,args)

    def test_weekly_print_and_archive_payload(self):
        a,plan,pack,path=approved(self.root)
        self.assertIn('一手原件',gen_precharts.render_precharts_markdown(pack))
        self.assertTrue(gen_precharts.is_valid_chart_svg(next(r.BLOB_DIR.glob('*.svg')).read_text())[0])
        self.assertIn('1200 ÷ 80 = 15 元/件',str(a))
        self.assertFalse(list(site.released(self.root)))
        key='a'*32
        meta=self.root/f'data/issues/{DAY}.json'
        common.save_json(meta,dict(contentAsset=key,day=DAY,no=12))
        blob=r.BLOB_DIR/(key+'.json')
        doc=dict(articles=[a],day=DAY,no=12)
        common.save_json(blob,doc)
        with patch.object(audit_issue,'ROOT',self.root):
            self.assertEqual(audit_issue.audit_issue_file(meta)[0],[])
        lesson,=site.released(self.root)
        self.assertIn('1200 ÷ 80 = 15 元/件',site.detail(lesson,None,None))
        a['deck']+='改稿'
        common.save_json(blob,doc)
        with self.assertRaises(ValueError):list(site.released(self.root))

    def test_held_when_source_or_claim_fails(self):
        plan=deepcopy(PLAN)
        r.prepare(plan)
        self.assertFalse(r.source_ok('https://www.microsoft.com.example.com/research'))
        for record,verdict in [(dict(status='无法核验'),VERDICT),(RECORD,dict(VERDICT,supported=False)),(RECORD,dict(VERDICT,quote='not found here'))]:
            with (patch.object(r,'research_with_search',return_value=ResearchResult('',[SourceLink('test',URL)])),
                  patch.object(r.meeting_audit,'get_text',return_value=record),
                  patch.object(r,'generate_json',side_effect=[DRAFT,verdict])):
                pack=dict(charts=[])
                r.friday(plan,DAY,pack,True)
                self.assertEqual(pack['readingClass']['status'],'留审')
                self.assertFalse(pack['charts'])

    def test_saturday_rejects_changes_without_touching_other_articles(self):
        a,plan,original,path=approved(self.root)
        for event in ['file','revision','caption','source','verdict','duplicate','plan','held','missing']:
            articles=[{'title':'原有文章'}]
            pack=deepcopy(original)
            revised=deepcopy(plan)
            desk=DESK
            record=RECORD
            verdict=VERDICT
            svg=next(r.BLOB_DIR.glob('*.svg'))
            old=svg.read_bytes()
            if event=='file':svg.write_bytes(old+b' ')
            if event=='revision':pack['readingClass']['draft']['cases'][0]['inputs'][0]=600
            if event=='caption':pack['charts'][0]['title']='图标题已变化'
            if event=='source':record=dict(status='无法核验')
            if event=='verdict':verdict=dict(VERDICT,supported=False)
            if event=='duplicate':articles.append(a)
            if event=='plan':revised['readingClass']['angle']+='另一个口径'
            if event=='held':desk=Materials({},'',[Hold(99,'返工后的单位成本','test-hold',())])
            if event=='missing':pack={}
            common.save_json(path,pack)
            before=deepcopy(articles)
            with patch.object(r.meeting_audit,'get_text',return_value=record),patch.object(r,'generate_json',return_value=verdict):
                self.assertIn('留审',r.saturday(revised,12,DAY,path,articles,desk),event)
            self.assertEqual(articles,before)
            svg.write_bytes(old)
