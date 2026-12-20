"""Synthetic safety tests for the two authorized calls; never invoke a provider."""
import copy,json,tempfile,unittest
from pathlib import Path
from test_deep_intelligence_v2 import V2ContractTest
import two_stage_deep as ts, podcast_deep_request as pdr, source_locations as sl
from candidate_provider import request_body

class TwoStageTest(unittest.TestCase):
 def setUp(self):
  base=V2ContractTest();base.setUp();self.item=base.item;self.mapping=base.mapping;self.raw=base.raw
 def test_range_is_reversible_and_exact(self):
  raw=copy.deepcopy(self.raw);raw['themes'][0]['viewpoint']['evidence']=[{'span_id':'S1','end_span_id':'S2'}]
  schema=ts.range_schema(pdr.wire_schema(ts.dv2.schema(self.item),self.mapping),self.mapping)
  sl.validate_wire(raw,schema);expanded=ts.expand_ranges(raw,self.mapping)
  self.assertEqual(len(expanded['themes'][0]['viewpoint']['evidence']),2)
  resolved=sl.resolve(pdr.expand(expanded,self.mapping,self.item),self.item);ts.dv2.validate(resolved,self.item)
 def test_reject_unknown_reverse_and_smuggled_ranges(self):
  for ref in [{'span_id':'S2','end_span_id':'S1'},{'span_id':'S1','end_span_id':'S99999'},{'span_id':'S1','quote':'invented'}]:
   with self.subTest(ref=ref),self.assertRaises(ValueError):ts.expand_ranges({'evidence':[ref]},self.mapping)
 def test_output_raise_only_for_new_synthesis(self):
  cfg={'provider':'deepseek','model':'deepseek-flash','effort':'high','max_output_tokens':32000}
  with self.assertRaises(ValueError):request_body('TEST_ONLY',{},cfg)
  cfg.update(two_stage_phase='synthesis',analysis_strategy=ts.STRATEGY)
  self.assertEqual(ts.budget(request_body('TEST_ONLY',{},cfg),'synthesis')['output_limit'],32000)
  with self.assertRaises(ValueError):ts.budget(request_body('TEST_ONLY',{},cfg),'map')
 def test_exclusive_stage_reservations_bind_requests_and_keep_old(self):
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp)/'candidate/user-clicks';folder.mkdir(parents=True)
   old=folder/'e255-v2-one-call.reservation';old.write_text('OLD_UNCHANGED')
   record={**self.mapping,'source_revision':ts.dv2.PILOT_REVISION,'source_id':'8fa0b58e-8359-4609-8e84-30c9a632df50'}
   for stage,limit in [('map',6000),('synthesis',32000)]:
    cfg={'provider':'deepseek','model':'deepseek-flash','effort':'high','thinking':'disabled' if stage=='map' else 'enabled','max_output_tokens':limit,'two_stage_phase':stage,'analysis_strategy':ts.STRATEGY,'stage1_map_sha256':'TEST_MAP' if stage=='synthesis' else None}
    body=request_body('TEST_ONLY',{},cfg);approval={'strategy':ts.STRATEGY,'stage':stage,'request_sha256':pdr.sha(body),'mapping_sha256':record['mapping_sha256'],'map_sha256':cfg['stage1_map_sha256'],'max_calls':1,'max_preflight_usd':.20}
    path=folder/('e255-two-stage-'+stage+'.approval');path.write_text(json.dumps(approval))
    bad=copy.deepcopy(body);bad['messages'][1]['content']='DIFFERENT'
    with self.assertRaises(ValueError):ts.reserve(tmp,bad,record,'TEST_ONLY',cfg)
    ts.reserve(tmp,body,record,'TEST_ONLY',cfg)
    with self.assertRaises(FileExistsError):ts.reserve(tmp,body,record,'TEST_ONLY',cfg)
   self.assertEqual(old.read_text(),'OLD_UNCHANGED')
 def test_map_schema_rejects_missing_source_anchors(self):
  raw={'title':'TEST_ONLY','topics':[{'id':'t','title':'topic','claim':'claim','anchors':[],'cases':[],'questions':[]}],'methods':[],'uncertainties':[{'issue':'TEST_ONLY machine uncertainty','anchors':[{'span_id':'S1'}]}]}
  with self.assertRaises(ValueError):sl.validate_wire(raw,ts.map_schema(self.item))


class EditorialContractTest(unittest.TestCase):
 def setUp(self):
  base=V2ContractTest();base.setUp();self.item=base.item
  self.wire={'title':'TEST_ONLY','text':'TEST_ONLY opening','sections':[{'heading':'TEST_ONLY','paragraphs':[{'id':'p1','text':'TEST_ONLY prose'}]}],'anchors':[{'paragraph_ids':['p1'],'label':'TEST_ONLY','evidence':[{'span_id':'S1','end_span_id':'S2'}]}],'methods':[],'private_disposition':[{'topic_id':'TEST_ONLY','paragraph_ids':[],'reason':'TEST_ONLY editorial omission'}],'boundary':'TEST_ONLY metadata boundary'}
 def test_narrative_schema_zero_methods_and_invalid_links(self):
  sl.validate_wire(self.wire,ts.editorial_schema(self.item))
  bad=copy.deepcopy(self.wire);bad['methods']={}
  with self.assertRaises(ValueError):sl.validate_wire(bad,ts.editorial_schema(self.item))
  # Fixed-source binding is part of validation, not a transferable generic pilot.
  with self.assertRaises(ValueError):ts.validate_editorial(self.wire,self.item,wire=True)
 def test_partial_failed_markdown_never_hides_prose(self):
  bad={**self.wire,'status':'FAILED','methods':{},'anchors':[None,{'evidence':None}]}
  result=ts.editorial_markdown(bad)
  self.assertIn('TEST_ONLY prose',result);self.assertIn('READ-ONLY',result)
 def test_budget_and_historical_gate_isolation(self):
  cfg={'provider':'deepseek','model':'deepseek-flash','effort':'high','analysis_strategy':ts.EDITORIAL_STRATEGY,'max_output_tokens':32000}
  body=request_body('TEST_ONLY',ts.editorial_schema(self.item),cfg)
  self.assertLess(ts.editorial_budget(body)['estimated_upper_usd'],.2)
  for field,val in [('model','OTHER'),('max_tokens',64000),('reasoning_effort','low')]:
   bad={**body,field:val}
   with self.assertRaises(ValueError):ts.editorial_budget(bad)

 def test_authorization_metadata_is_not_a_click_job(self):
  from unittest.mock import patch
  import candidate_clicks
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp)/'candidate/user-clicks';folder.mkdir(parents=True)
   (folder/'e255-editorial-2-targeted-change.json').write_text('{}')
   (folder/('a'*64+'.json')).write_text('{}')
   with patch.object(candidate_clicks,'read',return_value={'TEST_ONLY':True}) as read:
    self.assertEqual(candidate_clicks.statuses(tmp),[{'TEST_ONLY':True}]);read.assert_called_once_with(tmp,'a'*64)

if __name__=='__main__':unittest.main()
