import copy,hashlib,unittest
import test_framework_knowledge as fixture
from framework_knowledge import catalog,endpoint
from application_context import prepare
class ApplicationTest(unittest.TestCase):
 def setUp(self):
  self.f=fixture.KnowledgeTests();self.f.setUp();self.addCleanup(self.f.tearDown)
  source=self.f.saved[0]['source_snapshot'];source['source']['record_id']='TEST:a';source['content']['sha256']=hashlib.sha256(source['content']['text'].encode()).hexdigest()
  self.f.saved[0]['parent_analysis']={'evidence':[{'id':'p1','quote':source['content']['text']}]}
  self.ref=endpoint(catalog([],self.f.saved)['saved:saved1'])
 def test_context_question_binding_read_only_privacy(self):
  before=copy.deepcopy(self.f.saved);p=prepare([],self.f.saved,self.ref,'TEST_ONLY actual problem')
  self.assertIn('TEST_ONLY actual problem',p['context_package']);self.assertIn(self.ref['version'],p['context_package']);self.assertEqual(p['writes'],0);self.assertFalse(p['user_confirmed']);self.assertEqual(before,self.f.saved);self.assertEqual(len(p['evidence']),1)
 def test_portable_reference(self):
  p=prepare([],self.f.saved,self.ref,"q",origin="http://127.0.0.1:4481")
  self.assertTrue(p["reference"].startswith("/?pi_item="))
  self.assertIn("http://127.0.0.1:4481"+p["reference"],p["context_package"])
 def test_stale_framework_or_source_blocked(self):
  for key in ['version','source_revision']:
   with self.assertRaises(ValueError):prepare([],self.f.saved,{**self.ref,key:'STALE'},'q')
 def test_missing_or_changed_evidence_blocked(self):
  self.f.saved[0]['parent_analysis']['evidence'][0]['quote']='not in source'
  with self.assertRaisesRegex(ValueError,'absent'):prepare([],self.f.saved,self.ref,'q')
 def test_no_evidence_or_invalid_question_blocked(self):
  with self.assertRaises(ValueError):prepare([],self.f.saved,self.ref,' ')
  self.f.saved[0]['parent_analysis']={}
  with self.assertRaisesRegex(ValueError,'No grounded'):prepare([],self.f.saved,self.ref,'q')
 def test_hash_mismatch_blocked(self):
  self.f.saved[0]['source_snapshot']['content']['text']+='mutation'
  ref=endpoint(catalog([],self.f.saved)['saved:saved1'])
  with self.assertRaisesRegex(ValueError,'hash'):prepare([],self.f.saved,ref,'q')
 def test_unrelated_private_source_not_included(self):
  unrelated=copy.deepcopy(self.f.saved[0]);unrelated['framework_id']='private-other';unrelated['framework']['name']='UNRELATED_PRIVATE_SECRET'
  p=prepare([],self.f.saved+[unrelated],self.ref,'q')
  self.assertNotIn('UNRELATED_PRIVATE_SECRET',p['context_package'])
 def test_ambiguous_legacy_quote_blocked(self):
  source=self.f.saved[0]['source_snapshot'];source['content']['text']='same same';source['content']['sha256']=hashlib.sha256(b'same same').hexdigest();source['evidence'][0]['locator']['end']=9
  self.f.saved[0]['parent_analysis']['evidence'][0]['quote']='same';ref=endpoint(catalog([],self.f.saved)['saved:saved1'])
  with self.assertRaisesRegex(ValueError,'ambiguous'):prepare([],self.f.saved,ref,'q')
if __name__=='__main__':unittest.main()


class SnapshotEquivalenceTest(unittest.TestCase):
 """SYNTHETIC: a view snapshot that only adds Quick candidates is provably the bound source."""
 def test_only_view_candidates_difference_is_accepted(self):
  import application_context as ac,source_locations as sl
  base={'id':'TEST_ONLY','kind':'article','content':{'text':'TEST_ONLY','sha256':'x'}}
  bound=sl.revision(base);items=[{**base,'_key':'Test:one'}]
  self.assertIsNotNone(ac.snapshot_equivalent({**base,'candidates':[{'id':'c'}]},bound,items,'Test:one'))
  self.assertIsNone(ac.snapshot_equivalent({**base,'candidates':[],'title':'changed'},bound,items,'Test:one'))
  self.assertIsNone(ac.snapshot_equivalent({**base,'title':'changed'},bound,items,'Test:one'))
  self.assertIsNone(ac.snapshot_equivalent({**base,'candidates':[]},bound,items,'Test:other'))
