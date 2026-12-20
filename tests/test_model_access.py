"""SYNTHETIC access-state and failure-path tests; zero real inference."""
from paths import FIXTURES_ROOT
import json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import codex_backend as cb
import candidate_clicks as clicks
import deep_reader_v2 as deep

MODEL='gpt-6.2-sol'
def denied(model=MODEL):return json.dumps({'type':'error','message':json.dumps({'type':'error','status':400,'error':{'code':'model_not_found','message':f"The '{model}' model is not supported when using Codex with a ChatGPT account."}})})
class AccessTest(unittest.TestCase):
 def test_manual_new_models_use_explicit_new_cli_without_changing_other_routes(self):
  with patch.object(cb,'source_release',return_value=False),patch.object(cb.shutil,'which',return_value='/SYNTHETIC/original'),patch.dict(os.environ,{'PERSONAL_INSIGHT_DEEP_CODEX_BINARY':'/SYNTHETIC/modern'}):
   self.assertEqual(cb.deep_binary(cb.MODEL),'/SYNTHETIC/original');self.assertEqual(cb.deep_binary(MODEL),'/SYNTHETIC/modern')
  # The default model keeps the original CLI on every route; a non-default model (here on the Focus route) must use the
  # CLI that lists it: the original one answered model_not_found for Luna 6 on 2026-11-05.
  default={**cb.deep_config('luna56'),'analysis_strategy':'focus-brief-v1'}
  with tempfile.TemporaryDirectory() as tmp,patch.object(cb,'capability',return_value={'available':False}) as plain,patch.object(cb,'deep_capability') as manual,patch.object(cb.subprocess,'Popen') as proc:
   with self.assertRaises(ValueError):cb.invoke('SYNTHETIC',{},default,Path(tmp)/'run',data=tmp)
   plain.assert_called_once();manual.assert_not_called();proc.assert_not_called()
  other={**cb.deep_config('sol61'),'analysis_strategy':'focus-brief-v1'}
  with tempfile.TemporaryDirectory() as tmp,patch.object(cb,'capability') as plain,patch.object(cb,'deep_capability',return_value={'available':False}) as manual,patch.object(cb.subprocess,'Popen') as proc:
   with self.assertRaises(ValueError):cb.invoke('SYNTHETIC',{},other,Path(tmp)/'run',data=tmp)
   manual.assert_called_once();plain.assert_not_called();proc.assert_not_called()
 def test_only_explicit_model_access_error_is_classified(self):
  error=cb.provider_error(denied(),MODEL);self.assertEqual(error['kind'],'MODEL_ACCESS_DENIED');self.assertEqual(error['http_status'],400)
  self.assertIsNone(cb.provider_error(denied('gpt-6-luna'),MODEL));self.assertIsNone(cb.provider_error('SYNTHETIC network timeout',MODEL))
  self.assertIsNone(cb.provider_error(json.dumps({'type':'error','message':'SYNTHETIC schema invalid'}),MODEL))
 def receipt(self,root,status='RETURNED',binary='/SYNTHETIC/modern',version='SYNTHETIC v1'):
  run=Path(root)/'model-runs/deep-reader-v2-20261031T000000000000';run.mkdir(parents=True)
  receipt={'requested':{'model':MODEL,'effort':'medium'},'cli_binary':binary,'cli_version':version,'status':status,'exit_code':0 if status=='RETURNED' else 1,'finished_at':'2026-10-31T00:00:00Z'}
  (run/'execution.json').write_text(json.dumps(receipt));return run
 def test_receipt_verification_is_bound_to_model_binary_and_cli_version(self):
  with tempfile.TemporaryDirectory() as tmp:
   self.receipt(tmp)
   self.assertEqual(cb.latest_observation(tmp,MODEL,'/SYNTHETIC/modern','SYNTHETIC v1')['state'],'VERIFIED')
   self.assertEqual(cb.latest_observation(tmp,MODEL,'/SYNTHETIC/old','SYNTHETIC v1'),{})
   self.assertEqual(cb.latest_observation(tmp,MODEL,'/SYNTHETIC/modern','SYNTHETIC v2'),{})
   self.assertEqual(cb.latest_observation(tmp,'gpt-6-luna','/SYNTHETIC/modern','SYNTHETIC v1'),{})
 def test_known_denial_blocks_same_route_without_a_new_process(self):
  with tempfile.TemporaryDirectory() as tmp:
   run=self.receipt(tmp,'FAILED');(run/'stdout.jsonl').write_text(denied())
   observation=cb.latest_observation(tmp,MODEL,'/SYNTHETIC/modern','SYNTHETIC v1');self.assertEqual(observation['state'],'ACCESS_DENIED')
   with patch.object(cb,'deep_binary',return_value='/SYNTHETIC/modern'),patch('pathlib.Path.is_file',return_value=True),patch.object(cb,'capability',return_value={'status':'ACCESS_DENIED','available':False}):
    state=cb.deep_capability(tmp,MODEL);self.assertFalse(state['can_invoke']);self.assertEqual(state['state'],'ACCESS_DENIED')
 def test_cli_rejection_is_retained_and_not_mislabelled_as_schema_failure(self):
  with tempfile.TemporaryDirectory() as tmp:
   cfg={**cb.deep_config('sol61'),'analysis_strategy':'deep-reader-v2','user_click':True};run=Path(tmp)/'model-runs/deep-reader-v2-20261031T000000000000'
   access={'available':True,'cli_version':'SYNTHETIC v1'}
   with patch.object(cb,'deep_capability',return_value=access),patch.object(cb.subprocess,'Popen') as proc:
    proc.return_value.returncode=1;proc.return_value.communicate.return_value=(denied(),'SYNTHETIC')
    with self.assertRaisesRegex(RuntimeError,'Sol 6.2 当前无法使用'):cb.invoke('SYNTHETIC',{},cfg,run,data=tmp)
    self.assertEqual(proc.call_count,1)
   execution=json.loads((run/'execution.json').read_text());self.assertEqual(execution['provider_error']['kind'],'MODEL_ACCESS_DENIED')
   failed=deep.failure({'model':MODEL},run,RuntimeError('SYNTHETIC'));self.assertEqual(failed['failure_stage'],'MODEL_ACCESS');self.assertNotIn('结构',failed['text']);self.assertFalse(failed['retry_available'])
 def test_historical_failure_read_projection_keeps_disk_records_unchanged(self):
  with tempfile.TemporaryDirectory() as tmp:
   run=self.receipt(tmp,'FAILED');(run/'stdout.jsonl').write_text(denied())
   job={'id':'a'*64,'status':'ERROR','model':MODEL,'analysis_strategy':'deep-reader-v2','result':{'text':'old generic validation failure','diagnostic':{'run':run.name}}}
   p=clicks.folder(tmp)/('a'*64+'.json');p.write_text(json.dumps(job));before=p.read_bytes()
   projected=clicks.read(tmp,'a'*64);self.assertEqual(projected['result']['failure_stage'],'MODEL_ACCESS');self.assertEqual(projected['phase'],'模型访问失败');self.assertEqual(p.read_bytes(),before)
 def test_configured_catalog_without_inference_is_never_verified(self):
  with patch.object(cb,'deep_binary',return_value='/SYNTHETIC/cli'),patch('pathlib.Path.is_file',return_value=True),patch.object(cb,'capability',return_value={'available':True,'status':'CONFIGURED_NOT_INFERENCE_VERIFIED','current_inference_verified':False}):
   state=cb.deep_capability('SYNTHETIC',MODEL);self.assertEqual(state['state'],'UNVERIFIED');self.assertTrue(state['can_invoke'])
class NewAttemptTest(unittest.TestCase):
 item={'_key':'SYN','_revision':'r','kind':'article','id':'syn','source':{'record_id':'x'},'content':{'sha256':'a','text':'t'}}
 p={'deep_v2':True,'provider_choice':'luna56','thinking_objective':'open_discovery'}
 def go(self,tmp,invoke,**extra):
  import time
  j=clicks.start(tmp,self.item,{**self.p,**extra});time.sleep(.2);return j
 def test_failure_is_rerun_only_on_explicit_new_attempt_and_keeps_old_record(self):
  with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_DEEP_V2':'1'}),patch.object(cb,'capability',return_value={'available':True}),patch('candidate_media.rows',return_value=[]),patch.object(clicks,'deep_insight',return_value={'status':'FAILED','text':'SYNTHETIC'}) as invoke:
   first=self.go(t,invoke);self.assertEqual(invoke.call_count,1)
   before=(clicks.folder(t)/(first['id']+'.json')).read_bytes()
   self.go(t,invoke);self.assertEqual(invoke.call_count,1)
   second=self.go(t,invoke,new_attempt=True);self.assertEqual(invoke.call_count,2);self.assertNotEqual(second['id'],first['id'])
   third=self.go(t,invoke,new_attempt=True);self.assertEqual(invoke.call_count,3);self.assertNotIn(third['id'],(first['id'],second['id']))
   self.assertEqual((clicks.folder(t)/(first['id']+'.json')).read_bytes(),before)
 def test_success_is_never_recalled_by_new_attempt(self):
  with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_DEEP_V2':'1'}),patch.object(cb,'capability',return_value={'available':True}),patch('candidate_media.rows',return_value=[]),patch.object(clicks,'analysis_descriptor',side_effect=lambda i,r:r),patch.object(clicks,'project',side_effect=lambda r,i,d:r),patch.object(clicks,'deep_insight',return_value={'status':'SUCCESS'}) as invoke:
   self.go(t,invoke);out=self.go(t,invoke,new_attempt=True);self.assertEqual(invoke.call_count,1);self.assertTrue(out.get('cache_hit'))
 def test_contract_routes(self):
  with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_DEEP_V2':'1'}),patch.object(cb,'capability',return_value={'available':True}),patch.object(cb,'deep_capability',return_value={'can_invoke':True}),patch('candidate_media.rows',return_value=[]),patch.object(clicks,'deep_insight',return_value={'status':'FAILED','text':'S'}) as invoke:
   clicks.start(t,self.item,{'contract':'shared-intelligence-v1','provider_choice':'sol61','thinking_objective':'open_discovery'});import time;time.sleep(.15)
   cfg=invoke.call_args.args[1];self.assertEqual((cfg['analysis_strategy'],cfg['model']),('shared-intelligence-v1','gpt-6.2-sol'))
   with self.assertRaises(ValueError):clicks.start(t,self.item,{'contract':'shared-intelligence-v1','provider_choice':'luna56','thinking_objective':'decision_focus','decision_context':{'decision_question':'Q'}})
class SyntheticEventStreamTest(unittest.TestCase):
 # Synthetic CLI 0.164 streams exercising known startup notices.
 streams=json.loads(((FIXTURES_ROOT / 'codex_cli_0164_events.json')).read_text())
 def raw(self,name,*extra):return '\n'.join(json.dumps(e) for e in [*self.streams[name],*extra])
 def test_startup_notices_pass_and_are_recorded(self):
  for name in self.streams:
   self.assertEqual(cb.inspect_events(self.raw(name))['output_tokens'],15);self.assertEqual(len(cb.cli_notices(self.raw(name))),3)
 def test_real_failures_still_reject(self):
  for bad in ({'type':'item.completed','item':{'type':'command_execution','command':'ls'}},{'type':'item.completed','item':{'type':'error','message':'stream disconnected'}},{'type':'turn.failed','error':{'message':'x'}}):
   with self.assertRaises(ValueError):cb.inspect_events(self.raw('sol61',bad))
if __name__=='__main__':unittest.main()
