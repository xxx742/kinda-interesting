"""Synthetic relationship fixtures; never user-confirmed knowledge."""
import copy,json,tempfile,unittest
from pathlib import Path
from framework_knowledge import catalog,endpoint,relation_id,project,VERSION,digest,QUALITY_VERSION

class KnowledgeTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);(self.root/'framework-relations').mkdir()
  source={'title':'SYNTHETIC','kind':'article','id':'a','source':{'system':'Synthetic','name':'TEST'},'content':{'text':'明确的来源段落。','sha256':'synthetic-sha'},'evidence':[{'id':'p1','kind':'text','locator':{'start':0,'end':9}}]}
  # Fix span using Unicode code points, as required by the actual source contract.
  source['evidence'][0]['locator']['end']=len(source['content']['text'])
  f={'name':'Synthetic saved'}
  self.saved=[{'framework_id':'saved1','parent_analysis_id':'a1','framework':f,'source_snapshot':source,'item':'TEST:a','user_confirmed':False}]
  self.items=[{**copy.deepcopy(source),'_key':'TEST:a','_revision':'r1','_analyses':[{'schema_version':'shared-intelligence-v1','status':'SUCCESS','analysis_id':'a2','source_revision':'r1','methods':[{'id':'M1','name':'Synthetic candidate'}]}]}]
  self.nodes=catalog(self.items,self.saved);a,b=list(self.nodes.values());self.a=a;self.b=b
  def ev(n):return {'node_id':n['id'],'source_revision':n['source_revision'],'content_sha256':'synthetic-sha','paragraph_id':'p1','start':0,'end':len(source['content']['text']),'quote':source['content']['text']}
  self.edge={'id':relation_id(a['id'],b['id'],'DEEPENS'),'a':endpoint(a),'b':endpoint(b),'type':'DEEPENS','reason':'Synthetic analytical reason','limits':'Synthetic boundary','evidence':[ev(a),ev(b)],'candidate':True,'user_confirmed':False,'epistemic_status':'AI_INFERRED'}
 def tearDown(self):self.tmp.cleanup()
 def run_view(self,edges=None):
  p=self.root/'framework-relations/test.json';p.write_text(json.dumps({'schema_version':VERSION,'relationships':edges if edges is not None else [self.edge]}));return project(self.items,self.saved,self.root)
 def quality_review(self,**changes):
  row={'relation_id':self.edge['id'],'relation_version':digest(self.edge),'a':copy.deepcopy(self.edge['a']),'b':copy.deepcopy(self.edge['b']),'disposition':'RECOMMENDED','candidate':True,'user_confirmed':False,'epistemic_status':'AI_INFERRED'}
  for field in ('relationship','gain','shared_mechanism','differences','generic_risk','rationale','summary','application','limits'):row[field]='SYNTHETIC review '+field
  row.update(changes);(self.root/'framework-relations/quality.json').write_text(json.dumps({'schema_version':QUALITY_VERSION,'evaluations':[row]}))
  return row
 def test_quality_is_separate_from_type_and_status(self):
  before=copy.deepcopy(self.edge);self.quality_review();v=self.run_view();r=v['relationships'][0];self.assertTrue(r['quality']['binding_valid']);self.assertEqual(r['quality']['disposition'],'RECOMMENDED');self.assertEqual(r['type'],before['type']);self.assertFalse(r['user_confirmed']);self.assertEqual(self.edge,before)
 def test_stale_quality_is_not_rebound(self):
  self.quality_review(relation_version='old');r=self.run_view()['relationships'][0];self.assertFalse(r['quality']['binding_valid']);self.assertTrue(r['binding_valid'])
 def test_quality_cannot_confirm_knowledge(self):
  self.quality_review(user_confirmed=True);v=self.run_view();self.assertNotIn('quality',v['relationships'][0]);self.assertTrue(v['diagnostics'])
 def test_generic_incomplete_review_cannot_recommend(self):
  self.quality_review(application='');v=self.run_view();self.assertNotIn('quality',v['relationships'][0]);self.assertTrue(v['diagnostics'])
 def test_quality_does_not_override_failed_evidence(self):
  self.edge['evidence'][0]['quote']='wrong';self.quality_review();r=self.run_view()['relationships'][0];self.assertFalse(r['binding_valid']);self.assertTrue(r['quality']['binding_valid'])
 def test_saved_and_candidate_version_identity_and_no_mutation(self):
  old=copy.deepcopy((self.items,self.saved));view=self.run_view();self.assertTrue(view['relationships'][0]['binding_valid']);self.assertEqual((self.items,self.saved),old);self.assertEqual([n['state'] for n in view['nodes']],['SAVED','CANDIDATE']);self.assertTrue(all(not n['user_confirmed'] for n in view['nodes']))
 def test_unresolved_target_is_retained_but_disabled(self):
  self.items[0]['_analyses']=[];v=self.run_view();self.assertFalse(v['relationships'][0]['binding_valid']);self.assertIn('目标不可用',v['relationships'][0]['issues'])
 def test_source_version_mismatch(self):
  self.edge['b']['source_revision']='wrong';v=self.run_view();self.assertFalse(v['relationships'][0]['binding_valid']);self.assertIn('来源版本不匹配',v['relationships'][0]['issues'])
 def test_changed_actual_source_does_not_rebind_old_method(self):
  self.items[0]['_revision']='new-source-revision'
  v=self.run_view();self.assertFalse(v['relationships'][0]['binding_valid']);self.assertIn('来源版本不匹配',v['relationships'][0]['issues'])
 def test_framework_version_mismatch(self):
  self.edge['b']['version']='wrong';self.assertIn('框架版本不匹配',self.run_view()['relationships'][0]['issues'])
 def test_invalid_quote_is_not_verified(self):
  self.edge['evidence'][0]['quote']='fabricated';self.assertIn('证据引文不匹配',self.run_view()['relationships'][0]['issues'])
 def test_duplicate_prevention(self):
  v=self.run_view([self.edge,self.edge]);self.assertEqual(len(v['relationships']),1);self.assertTrue(v['diagnostics'])
 def test_reverse_symmetric_link_is_same_identity(self):
  self.assertEqual(relation_id('A','B','RELATED_BY_ANALOGY'),relation_id('B','A','RELATED_BY_ANALOGY'));self.assertNotEqual(relation_id('A','B','COMPONENT_OF'),relation_id('B','A','COMPONENT_OF'))
 def test_no_automatic_confirmation(self):
  self.edge['user_confirmed']=True;v=self.run_view();self.assertEqual(v['relationships'],[]);self.assertTrue(v['diagnostics'])
 def test_both_endpoints_need_evidence(self):
  self.edge['evidence']=self.edge['evidence'][:1];self.assertEqual(self.run_view()['relationships'],[])
