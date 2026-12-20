"""Offline: synthetic stand-in of the 2026-10-31 screening failure shape. No model call."""
from paths import FIXTURES_ROOT
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from jsonschema import Draft202012Validator
import candidate_provider as cp
from insight_runtime import bounded_paragraphs
FIX=json.loads(((FIXTURES_ROOT / 'screen_batch_failures_20261031.json')).read_text())
class ScreenReliability(unittest.TestCase):
 def item_errors(self,batch):
  schema=FIX[batch]['schema'];v=Draft202012Validator(schema['properties']['results']['items'])
  return [bool(list(v.iter_errors(x))) for x in FIX[batch]['response']['results']]
 def test_echoed_type_batch_all_valid_entries(self):
  self.assertEqual(FIX['136511']['response']['type'],'json_object')
  self.assertEqual(self.item_errors('136511'),[False,False,False])
 def test_overlong_evidence_rejects_only_its_entry(self):
  self.assertEqual(self.item_errors('e7e6ee'),[False,False,True])
 def provider_run(self,payload,tmp):
  class R:
   status=200
   def __enter__(s):return s
   def __exit__(s,*a):return False
   def read(s):return json.dumps({'id':'x','model':'deepseek-flash','choices':[{'finish_reason':'stop','message':{'content':json.dumps(payload)}}],'usage':{'prompt_tokens':1,'completion_tokens':1}}).encode()
   headers={}
  cfg={'provider':'deepseek','model':'deepseek-flash','effort':'none','method':'daily-brief-screen-v1','thinking':'disabled'}
  with patch.dict('os.environ',{'DEEPSEEK_API_KEY':'SYNTHETIC'}),patch('urllib.request.urlopen',return_value=R()):
   return cp.invoke('P',FIX['136511']['schema'],cfg,Path(tmp)/'run')
 def test_provider_strips_only_the_exact_echo_and_records_it(self):
  with tempfile.TemporaryDirectory() as t:
   out=self.provider_run(FIX['136511']['response'],t)
   self.assertEqual(set(out),{'results'})
   self.assertTrue(json.loads((Path(t)/'run/execution.json').read_text())['wire_normalizations'])
 def test_other_top_level_fields_still_reject(self):
  for extra in ({'type':'other','results':[]},{'note':'x','results':[]}):
   with tempfile.TemporaryDirectory() as t,self.assertRaisesRegex(RuntimeError,'additionalProperties'):self.provider_run(extra,t)
 def test_short_paragraph_article_uses_the_budget(self):
  rows=[{'id':'p%d'%n,'text':'字'*(30+n%90)} for n in range(126)]
  out=bounded_paragraphs(rows,3600);total=sum(len(p['text']) for p in out)
  self.assertGreaterEqual(total,3500);self.assertLessEqual(total,3600)
  self.assertEqual(out[0]['id'],'p0');self.assertEqual(out[-1]['id'],'p125')
  self.assertEqual(len({p['id'] for p in out}),len(out))
if __name__=='__main__':unittest.main()
