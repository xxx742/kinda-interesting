"""Synthetic contract/transport safety checks. No API calls or production writes."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import e227_editorial as e
from test_deep_intelligence_v2 import V2ContractTest
from candidate_provider import request_body

class E227Test(unittest.TestCase):
 def setUp(self):
  base=V2ContractTest();base.setUp();self.item=base.item
  self.guard=patch.object(e,'check_item');self.guard.start();self.addCleanup(self.guard.stop)
 def wire(self):
  return {'title':'TEST_ONLY','text':'TEST_ONLY interpretation','sections':[{'heading':'TEST_ONLY','paragraphs':[{'id':'p1','text':'TEST_ONLY prose'}]}], 'anchors':[{'paragraph_ids':['p1'],'label':'TEST_ONLY','evidence':[{'span_id':'S1'}]}], 'methods':[{'id':'m1','name':'TEST_ONLY conceptual relation','framework_type':'EXPLANATORY','origin_type':'SOURCE_DERIVED','use':'TEST_ONLY repeated question','mechanism':'TEST_ONLY actor response under condition','applicability':'TEST_ONLY','limits':'TEST_ONLY unverified','adaptation':'TEST_ONLY no added procedure','evidence':[{'span_id':'S1'}]}], 'private_disposition':[{'topic_id':'t1','paragraph_ids':['p1'],'reason':'TEST_ONLY'}], 'private_method_disposition':[{'lead_id':'m1','decision':'RETAIN','retained_ids':['m1'],'reason':'TEST_ONLY reusable explanation without checklist'}], 'boundary':'TEST_ONLY ASR unknown'}
 def test_group_transport_roundtrip(self):
  m=e.mapping(self.item);r=e.resolve({'evidence':[{'span_id':'S1','end_span_id':list(m['entries'])[-1]}]},self.item,m)
  self.assertEqual('\n'.join(z['quote'] for z in r['evidence']),self.item['content']['text'])
  for bad in [{'span_id':'S999'},{'span_id':'S1','quote':'injected'},{'span_id':'S2','end_span_id':'S1'}]:
   with self.assertRaises(ValueError):e.resolve({'evidence':[bad]},self.item,m)
 def test_conceptual_framework_needs_no_checklist(self):
  wire=self.wire();r=e.validate(wire,self.item,wire=True)
  self.assertEqual(r['methods'][0]['framework_type'],'EXPLANATORY')
  self.assertNotIn('steps',r['methods'][0])
 def test_map_dispositions_and_links(self):
  wire=self.wire();mr={'wire_map':{'topics':[{'id':'t1'}],'methods':[{'id':'m1'}]}}
  e.validate(wire,self.item,wire=True,map_record=mr)
  for key in ['private_disposition','private_method_disposition']:
   bad=copy.deepcopy(wire);bad[key]=[]
   with self.assertRaises(ValueError):e.validate(bad,self.item,wire=True,map_record=mr)
  bad=copy.deepcopy(wire);bad['sections'][0]['paragraphs'][0]['id']='lead'
  with self.assertRaises(ValueError):e.validate(bad,self.item,wire=True)
  bad=copy.deepcopy(wire);bad['private_method_disposition'][0]['retained_ids']=['invented']
  with self.assertRaises(ValueError):e.validate(bad,self.item,wire=True)
 def test_allowance_exclusive_and_exact(self):
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp)/'candidate/user-clicks';folder.mkdir(parents=True)
   old=folder/'e255-editorial-1.reservation';old.write_text('HISTORICAL')
   c={'provider':'deepseek','model':'deepseek-flash','effort':'none','thinking':'disabled','max_output_tokens':6000,'analysis_strategy':e.VERSION,'e227_stage':'map','e227_slot':1}
   body=request_body('TEST_ONLY',{},c);m={'source_revision':e.REVISION,'mapping_sha256':'TEST_ONLY'}
   approved={'strategy':e.VERSION,'slot':1,'stage':'map','request_sha256':e.pdr.sha(body),'mapping_sha256':'TEST_ONLY','max_calls':3,'total_upper_usd':.5}
   (folder/'e227-transfer-1.approval').write_text(json.dumps(approved))
   with self.assertRaises(ValueError):e.reserve(tmp,{**body,'max_tokens':5},m,'TEST_ONLY',c)
   e.reserve(tmp,body,m,'TEST_ONLY',c)
   with self.assertRaises(ValueError):e.reserve(tmp,body,m,'TEST_ONLY',c)
   self.assertEqual(old.read_text(),'HISTORICAL')
 def test_fixed_source_gate(self):
  self.guard.stop()
  with self.assertRaises(ValueError):e.check_item(self.item)
  self.guard.start()
 def test_provider_limit_is_scoped(self):
  c={'provider':'deepseek','model':'deepseek-flash','effort':'high','max_output_tokens':32000}
  with self.assertRaises(ValueError):request_body('TEST_ONLY',{},c)
  c['analysis_strategy']=e.VERSION
  self.assertLess(e.budget(request_body('TEST_ONLY',{},c),'synthesis')['estimated_upper_usd'],.5)

if __name__=='__main__':unittest.main()
