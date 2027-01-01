import ast
import hashlib
import json
import re
import unittest
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET

from scripts.gen import precharts_mapping as m
from scripts.gen import issue11_review as gate

ROOT=Path(__file__).resolve().parents[1]
DAY='2027-01-02'
PLANS=ROOT/'data/plans'
BLOBS=ROOT/'assets/blob'

class ReviewedPrecharts(unittest.TestCase):
    def setUp(self):
        self.plan=json.loads((PLANS/f'{DAY}.json').read_text())
        self.pack=json.loads((PLANS/f'{DAY}.charts.json').read_text())
        node=ast.parse((ROOT/'scripts/gen/gen_issue.py').read_text())
        raw=next(ast.literal_eval(n.value) for n in node.body if isinstance(n,ast.AnnAssign)
                 and isinstance(n.target,ast.Name) and n.target.id=='ARTICLE_BATCHES')
        self.batches=[b for b in raw if not all(s=='国产替代观察' for s,_ in b[1])]
    def test_mapping_exact_and_unique(self):
        mapping=m.map_pack(self.pack,self.plan,self.batches,BLOBS)
        slots=[slot for v in mapping.values() for slot in v]
        self.assertEqual(sorted(s['articleNo'] for s in slots),list(range(1,29)))
        self.assertEqual(len([c for s in slots for c in s['charts']]),25)
        self.assertTrue(all(c['articleNo']==s['articleNo'] for s in slots for c in s['charts']))
        self.assertEqual({s['articleNo'] for s in slots if s['section']=='公司观察'},{15,16,17})
        debate=next(s for s in slots if s['articleNo']==7)
        art={'section':'辩论','figures':[{'url':'/_blob/old'}],'body':[{'t':'h','text':'分析'}],'sources':[]}
        m.attach_reviewed(art,debate)
        self.assertEqual([c['url'] for c in art['figures']],[c['url'] for c in debate['charts']])
        self.assertTrue(any('openrouter.ai' in r['url'] for r in art['sources']))
        art['id']='n11-06'
        expected={art['id']:[c['url'] for c in debate['charts']]}
        m.verify_attachment([art],expected)
        with self.assertRaises(ValueError): m.verify_attachment([art, {'id':'wrong','figures':art['figures']}],expected)
        with self.assertRaises(ValueError):m.attach_reviewed({'section':'人物'},debate)
    def test_corrupt_or_misbound_fails_and_legacy_unaffected(self):
        self.pack['charts'][0]['articleNo']=7
        with self.assertRaises(ValueError):m.map_pack(self.pack,self.plan,self.batches,BLOBS)
        self.assertIsNone(m.map_pack({'charts':[]},self.plan,self.batches))
    def test_files_and_claims(self):
        for c in self.pack['charts']:
            bid=c['url'].split('/')[-1]
            b=(BLOBS/f'{bid}.svg').read_bytes()
            self.assertEqual(hashlib.md5(b).hexdigest(),bid)
            root=ET.fromstring(b)
            self.assertTrue(root.tag.endswith('svg'))
            self.assertGreater(float(root.attrib['viewBox'].split()[-1]),200)
            self.assertTrue(len(root.findall('.//{http://www.w3.org/2000/svg}rect')) > 2 or len(root.findall('.//{http://www.w3.org/2000/svg}circle')) > 1)
        checks=gate.read_checks(PLANS)
        # Review status is time-dependent; this test verifies the dated record as of its latest timestamp.
        gate.check_copy(self.pack,checks)
    def test_quantitative_recalculation(self):
        by_no={c['articleNo']:c for c in self.pack['charts'] if c['type']=='hbar'}
        c=next(c for c in self.pack['charts'] if c['title']=='四大科技集团季度现金购建额')
        self.assertEqual(sum(D(str(row[1])) for row in c['data']['rows']),D('2019.23'))
        self.assertEqual([row[1] for row in c['data']['rows']],[772.59,513.55,393.67,339.42])
        self.assertEqual(sum(D(str(row[1])) for row in by_no[23]['data']['rows']),D('100.00'))
        self.assertEqual(sum(D(str(row[1])) for row in by_no[10]['data']['rows']),D('424.74'))
        self.assertAlmostEqual(366.46/424.74,0.863,places=3)
        self.assertAlmostEqual((7.6/44)/(8.2/31)-1,-.347,places=3)
