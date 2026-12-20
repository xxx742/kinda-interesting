"""Isolated unit tests; mocks verify guards, never count as real generation evidence."""
import copy,datetime,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import insight_runtime as rt
class RuntimeTest(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.patch=patch.object(rt,'DATA',self.root);self.patch.start();self.c={'model':'TEST_ONLY','effort':'medium'}
  self.item={'source':{'record_id':'test:1'},'content':{'text':'evidence','sha256':hashlib.sha256(b'evidence').hexdigest()},'title':'unit fixture','kind':'article','evidence':[{'id':'p0000','kind':'text','locator':{'start':0,'end':8}}]}
  self.result={'results':[{'record_id':'test:1','content_sha256':self.item['content']['sha256'],'quick_insight':'test only','priority':'UNKNOWN','reason':'test','evidence_ids':['p0000'],'boundary':'unit test'}]}
 def tearDown(self):self.patch.stop();self.t.cleanup()
 def test_save_and_reuse_no_model_call(self):
  with patch.object(rt,'invoke',return_value=self.result) as m:
   first=rt.quick_batch([self.item],self.c,self.root/'run');second=rt.quick_batch([self.item],self.c,self.root/'not-created');self.assertEqual(first,second);self.assertEqual(m.call_count,1);self.assertFalse((self.root/'not-created').exists());self.assertFalse(json.loads(Path(first[0]).read_text())['user_confirmed'])
 def test_episode_quick_scope_always_describes_the_input(self):
  for transcript in (None, {'coverage':'FULL_ASR_UNREVIEWED'}):
   root=self.root/('with-transcript' if transcript else 'without-transcript')
   source={**self.item['source'],'published_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
   episode={**self.item,'source':source,'kind':'episode','transcript':transcript}
   with patch.object(rt,'invoke',return_value=self.result) as invoke:
    rt.quick_batch([episode],self.c,root/'run',data=root)
   prompt=invoke.call_args.args[0]
   self.assertIn('"scope": "依据节目简介，未读转录"',prompt)
   self.assertNotIn('"scope": "节目简介，未转录',prompt)
 def test_reject_hash_and_evidence(self):
  for field,value in [('content_sha256','bad'),('evidence_ids',['not-present'])]:
   bad=copy.deepcopy(self.result);bad['results'][0][field]=value
   with patch.object(rt,'invoke',return_value=bad),self.assertRaises(ValueError):rt.quick_batch([self.item],self.c,self.root/'bad')
   self.assertFalse(rt.record_path(self.item,self.c).exists())
 def test_cache_changes_with_source_model_prompt(self):
  a=rt.key(self.item,self.c);self.assertNotEqual(a,rt.key(self.item,{**self.c,'model':'other'}));self.assertNotEqual(a,rt.key(self.item,self.c,'different'))
  changed=copy.deepcopy(self.item);changed['content']['sha256']='changed';self.assertNotEqual(a,rt.key(changed,self.c))
 def test_no_tool_execution_accepted(self):
  from wechat_acquisition import contains_tool_execution
  self.assertTrue(contains_tool_execution('{"item":{"type":"tool_call"}}'))
 def test_dynamic_identity_schema(self):
  with patch.object(rt,'invoke',return_value=self.result) as m:rt.quick_batch([self.item],self.c,self.root/'run')
  props=m.call_args.args[1]['properties']['results']['items']['properties'];self.assertEqual(props['content_sha256']['enum'],[self.item['content']['sha256']])
if __name__=='__main__':unittest.main()
