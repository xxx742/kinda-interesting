"""Synthetic v2 transport/content contract attacks; no model or real-data mutations."""
import copy,json,tempfile,unittest
from pathlib import Path
from test_transcript_evidence import fixture
import deep_intelligence_v2 as v2,source_locations as sl,podcast_deep_request as pdr
from candidate_provider import request_body
class V2ContractTest(unittest.TestCase):
 def setUp(self):
  self.item=fixture();self.item['transcript']['version']='TEST_ONLY';self.mapping=pdr.mapping(self.item)
  ref={'span_id':'S1'};self.atom={'text':'SYNTHETIC 来源命题','support_status':'SOURCE-SUPPORTED','evidence':[ref]}
  self.raw={'title':'TEST_ONLY title','text':'TEST_ONLY understanding','themes':[{'id':'t1','title':'TEST_ONLY theme','viewpoint':copy.deepcopy(self.atom),'details':[copy.deepcopy(self.atom)],'cases':[],'explanation':[],'limits':[]}],'evidence_boundaries':[{'text':'机器稿未核实','support_status':'UNVERIFIED','evidence':[]}],'challenges':[],'method_candidates':[]}
  self.schema=pdr.wire_schema(v2.schema(self.item),self.mapping)
 def resolve(self,raw):
  sl.validate_wire(raw,self.schema);result=sl.resolve(pdr.expand(raw,self.mapping,self.item),self.item);v2.validate(result,self.item);return result
 def method(self,origin='SOURCE_DERIVED'):
  return {'id':'m1','name':'TEST_ONLY method','origin_type':origin,'description':copy.deepcopy(self.atom),'mechanism':[copy.deepcopy(self.atom)],'procedure':[],'conditions':[{'text':'TEST_ONLY condition','support_status':'AI-INFERRED','evidence':[]}],'limits':[{'text':'TEST_ONLY limit','support_status':'UNVERIFIED','evidence':[]}],'evidence':[{'span_id':'S1'}],'adaptation':'仅来源整理'}
 def test_zero_methods_zero_challenges_no_forced_steps(self):
  self.resolve(self.raw);self.assertNotIn('steps',self.schema['required']);self.assertNotIn('transferable_framework',self.schema['required'])
 def test_parallel_themes_and_multiple_methods(self):
  self.raw['themes'].append({**copy.deepcopy(self.raw['themes'][0]),'id':'t2'});self.raw['method_candidates']=[self.method(),{**self.method(),'id':'m2'}];self.resolve(self.raw)
 def test_origin_boundaries(self):
  self.raw['method_candidates']=[self.method('AI_ADAPTED')]
  with self.assertRaises(ValueError):self.resolve(self.raw)
  self.raw['method_candidates'][0]['mechanism'][0].update(support_status='AI-INFERRED',evidence=[]);self.resolve(self.raw)
  self.raw['method_candidates'][0]['origin_type']='SOURCE_DERIVED'
  with self.assertRaises(ValueError):self.resolve(self.raw)
 def test_reject_false_alias_version_and_duplicate_theme(self):
  bad=copy.deepcopy(self.raw);bad['themes'][0]['viewpoint']['evidence'][0]['span_id']='S999'
  with self.assertRaises(ValueError):self.resolve(bad)
  bad=copy.deepcopy(self.mapping);bad['source_revision']='WRONG'
  with self.assertRaises(ValueError):pdr.expand(self.raw,bad,self.item)
  self.raw['themes']*=2
  with self.assertRaises(ValueError):self.resolve(self.raw)
 def test_exact_result_reference_required(self):
  result=self.resolve(self.raw);result['themes'][0]['viewpoint']['evidence'][0]['quote']='fabricated'
  with self.assertRaises(ValueError):v2.validate(result,self.item)
 def test_method_requires_source_conditions_limits(self):
  for field in ['mechanism','conditions','limits','evidence']:
   with self.subTest(field=field):
    self.raw['method_candidates']=[self.method()];self.raw['method_candidates'][0][field]=[]
    with self.assertRaises(ValueError):self.resolve(self.raw)
 def test_pilot_reservation_does_not_reset_v1_and_never_repeats(self):
  body=request_body('TEST_ONLY',{},dict(provider='deepseek',model='deepseek-flash',effort='high',max_output_tokens=16000));record={**self.mapping,'source_revision':v2.PILOT_REVISION,'source_id':'8fa0b58e-8359-4609-8e84-30c9a632df50'}
  with tempfile.TemporaryDirectory() as tmp:
   f=Path(tmp)/'candidate/user-clicks';f.mkdir(parents=True);old=f/'e255-one-call.reservation';old.write_text('TEST_ONLY_v1_consumed');(f/'e255-v2-one-call.approval').write_text(json.dumps({'request_sha256':pdr.sha(body),'mapping_sha256':record['mapping_sha256'],'max_calls':1,'max_preflight_usd':.20,'strategy':v2.STRATEGY}))
   v2.reserve(tmp,body,record,'TEST_ONLY')
   with self.assertRaises(FileExistsError):v2.reserve(tmp,body,record,'TEST_ONLY')
   self.assertEqual(old.read_text(),'TEST_ONLY_v1_consumed')
 def test_export_keeps_v2_themes_and_methods(self):
  from knowledge_export import render
  self.raw['method_candidates']=[self.method()];a=self.resolve(self.raw);a.update(schema_version=v2.SCHEMA_VERSION,analysis_id='a'*64);source=copy.deepcopy(self.item);source.update(title='TEST_ONLY',source={**source['source'],'name':'TEST_ONLY'})
  row={'source_snapshot':source,'analysis':a,'saved_at':'TEST_ONLY'};md=render(row);self.assertIn('TEST_ONLY theme',md);self.assertIn('TEST_ONLY method',md);self.assertIn('SOURCE_DERIVED',md)
 def test_failed_billed_receipt_is_projected_without_mutation_or_retry(self):
  from candidate_clicks import read
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);jobs=root/'candidate/user-clicks';jobs.mkdir(parents=True);run=root/'model-runs/deep-20261023T000000000000';run.mkdir(parents=True)
   job={'id':'a'*64,'status':'ERROR','analysis_strategy':v2.STRATEGY,'result':{'status':'FAILED','retry_available':False,'diagnostic':{'run':run.name}}};p=jobs/('a'*64+'.json');p.write_text(json.dumps(job));before=p.read_bytes()
   (run/'execution.json').write_text(json.dumps({'status':'FAILED','usage':{'prompt_tokens':100,'completion_tokens':16000}}));(run/'provider-response.json').write_text(json.dumps({'choices':[{'finish_reason':'length'}]}));value=read(root,'a'*64)
   self.assertEqual(value['finish_reason'],'length');self.assertEqual(value['usage']['completion_tokens'],16000);self.assertTrue(value['cost_usd_range'][0]>0);self.assertEqual(value['result']['status'],'FAILED');self.assertEqual(p.read_bytes(),before)
