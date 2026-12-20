"""SYNTHETIC offline model-selection checks. All inference is mocked."""
import copy,json,tempfile,unittest,sys
from pathlib import Path
from unittest.mock import patch
import codex_backend as cb
import candidate_clicks as clicks
import deep_reader_v2 as deep
import test_deep_reader_v2 as fixtures
from thinking_objective import prepare

class DeepModelTest(unittest.TestCase):
 def setUp(self):
  f=fixtures.DeepReaderV2Test();f.setUp();self.item=f.item;self.wire=f.wire()
  self.item.update(access={'status':'full','reason':'SYNTHETIC'},processing={'status':'complete','is_fixture':True,'limitations':['SYNTHETIC']},recommendation={'priority':'READ','reasons':[],'evidence_ids':['p1'],'method':'SYNTHETIC'})
  self.item['evidence'][0]['content_sha256']=self.item['content']['sha256']
  self.item['_revision']=__import__('source_locations').revision(self.item)
 def cfg(self,choice):return {**cb.deep_config(choice),'analysis_strategy':deep.STRATEGY,'method':deep.VERSION,'guidance_revision':deep.GUIDANCE_REVISION,'user_click':True}
 def test_settings_rows_report_the_check_that_gates_the_call(self):
  import reader_settings as settings
  def check(state,live):return {'available':live,'auth':'CHATGPT','status':'X','state':state,'message':state,'can_invoke':live,'current_inference_verified':state=='VERIFIED'}
  for state,live,availability in (('UNVERIFIED',True,'live-capable'),('ACCESS_DENIED',False,'unavailable')):
   with self.subTest(state=state),tempfile.TemporaryDirectory() as tmp,patch.object(cb,'deep_capability',lambda root,model:check(state,live)),patch.object(cb,'capability',lambda root:{'available':True,'auth':'CHATGPT'}):
    rows={r['id']:r for r in settings.view(tmp)['models']}
    for choice in ('luna','sol61'):
     r=rows[choice];self.assertEqual((r['availability'],r['generation'],r['capabilities']['deep']),(availability,live,availability));self.assertEqual(r['verification_gap'],state);self.assertFalse(r['current_inference_verified'])
     self.assertNotIn('尚未接入',r['authorization'])
 def test_command_and_request_provenance_use_each_selected_model(self):
  for choice,model in cb.DEEP_MODELS.items():
   with self.subTest(choice=choice),tempfile.TemporaryDirectory() as tmp:
    run=Path(tmp)/'run';cfg=self.cfg(choice)
    class Process:
     returncode=0
     def __init__(_,args,**kwargs):
      self.assertEqual(args[args.index('--model')+1],model);self.assertIn('model_reasoning_effort="medium"',args)
      (run/'output.txt').write_text(json.dumps({'synthetic':True}))
     def communicate(_,prompt,timeout):return (json.dumps({'type':'turn.completed','usage':{'output_tokens':1}}),'')
    with patch.object(cb,'capability',return_value={'available':True}),patch.object(cb.subprocess,'Popen',Process),patch('source_locations.validate_wire'):
     cb.invoke('SYNTHETIC',{},cfg,run,data=tmp)
    request=json.loads((run/'request.json').read_text());receipt=json.loads((run/'execution.json').read_text())
    self.assertEqual(request['model'],model);self.assertEqual(receipt['requested'],cfg);self.assertIsNone(receipt['returned_model']);self.assertEqual(receipt['effective_model'],'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS')
 def test_failure_makes_one_call_and_never_substitutes(self):
  for choice in cb.DEEP_MODELS:
   with self.subTest(choice=choice),tempfile.TemporaryDirectory() as tmp:
    with patch.object(cb,'capability',return_value={'available':True}),patch.object(cb.subprocess,'Popen') as proc:
     proc.return_value.returncode=1;proc.return_value.communicate.return_value=('','SYNTHETIC unavailable')
     with self.assertRaisesRegex(RuntimeError,'未重试或切换模型'):cb.invoke('SYNTHETIC',{},self.cfg(choice),Path(tmp)/'run',data=tmp)
     self.assertEqual(proc.call_count,1)
 def test_new_models_cannot_leak_into_other_workflows(self):
  for choice in ('luna','sol61'):
   with patch.object(cb.subprocess,'Popen') as proc:
    with self.assertRaisesRegex(ValueError,'manual Deep v2'):cb.invoke('SYNTHETIC',{}, {**self.cfg(choice),'analysis_strategy':'shared-intelligence-v1','user_click':False},'unused')
    proc.assert_not_called()
  with self.assertRaises(ValueError):cb.deep_config('invented')
 def test_explicit_click_passes_choice_and_unavailable_stops_before_job(self):
  class Inline:
   def __init__(self,target,**kw):self.target=target
   def start(self):self.target()
  for choice,model in cb.DEEP_MODELS.items():
   with self.subTest(choice=choice),tempfile.TemporaryDirectory() as tmp:
    with patch('runtime_mode.deep_v2_enabled',return_value=True),patch.object(cb,'capability',return_value={'available':True}),patch.object(clicks.threading,'Thread',Inline),patch.object(clicks,'deep_insight',return_value={'status':'FAILED','text':'SYNTHETIC'}) as invoke:
     job=clicks.start(tmp,self.item,{'provider_choice':choice,'deep_v2':True})
     self.assertEqual(invoke.call_args.args[1],self.cfg(choice));self.assertEqual(job['model'],model);self.assertEqual(invoke.call_count,1)
    with patch('runtime_mode.deep_v2_enabled',return_value=True),patch.object(cb,'capability',return_value={'available':False}),patch.object(clicks,'deep_insight') as invoke:
     with self.assertRaisesRegex(ValueError,'当前无法使用'):clicks.start(tmp,self.item,{'provider_choice':choice,'deep_v2':True})
     invoke.assert_not_called()
 def test_same_prompt_schema_different_model_cache_identity(self):
  results=[deep.prepare(self.item,self.cfg(c),prepare('open_discovery')) for c in cb.DEEP_MODELS]
  self.assertEqual(len({r['identity'] for r in results}),3)
  self.assertTrue(all(r['prompt']==results[0]['prompt'] and r['schema']==results[0]['schema'] for r in results))
 def test_generation_and_save_preserve_provenance_without_confirmation(self):
  from server import Store
  from insight_runtime import analysis_descriptor
  import source_locations as sl
  for choice in cb.DEEP_MODELS:
   with self.subTest(choice=choice),tempfile.TemporaryDirectory() as tmp:
    cfg=self.cfg(choice)
    receipt={'requested':cfg,'returned_model':None,'effective_model':'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS','usage':{'output_tokens':1},'exit_code':0}
    def fake(prompt,schema,config,run,**kw):
     self.assertEqual(config,cfg);run.mkdir(parents=True);(run/'execution.json').write_text(json.dumps(receipt));return copy.deepcopy(self.wire)
    with patch('candidate_provider.invoke',side_effect=fake) as invoke:
     record=deep.run(self.item,cfg,tmp,prepare('open_discovery'))
     self.assertEqual(record['status'],'SUCCESS');self.assertEqual(record['model'],cfg['model']);self.assertEqual(record['execution'],receipt)
     cached=deep.run(self.item,cfg,tmp,prepare('open_discovery'));self.assertTrue(cached['_cache_hit']);self.assertEqual(invoke.call_count,1)
    a=analysis_descriptor(self.item,record);item={**self.item,'_revision':sl.revision(self.item)};store=Store(tmp)
    try:
     with patch.object(store,'view_items',return_value=([item],[],0)),patch.object(store,'imports',return_value=([item],[],0)),patch('server.available_analyses',return_value=[a]):
      saved=store.save_analysis({'item':item['_key'],'source_revision':item['_revision'],'analysis_id':a['analysis_id']})['saved']
     self.assertEqual(saved['analysis']['execution'],receipt);self.assertEqual(saved['analysis']['model'],cfg['model']);self.assertEqual(saved['analysis']['effort'],'medium');self.assertFalse(saved['user_confirmed']);self.assertEqual(store.events,[])
     self.assertEqual(store.saved_analyses()[0]['analysis']['execution'],receipt)
    finally:store.close()
 def test_catalog_preflight_never_claims_inference_verification(self):
  with tempfile.TemporaryDirectory() as tmp:
   Path(tmp,'models_cache.json').write_text(json.dumps({'models':[{'slug':'gpt-6.2-sol','supported_reasoning_levels':[{'effort':'medium'}]}]}))
   binary = Path(tmp, 'codex'); binary.touch()
   with patch.dict('os.environ',{'CODEX_HOME':tmp}),patch.object(cb.shutil,'which',return_value=str(binary)),patch.object(cb.subprocess,'run') as run:
    run.return_value.returncode=0;run.return_value.stdout='Logged in using ChatGPT';run.return_value.stderr=''
    ready=cb.capability(tmp,'gpt-6.2-sol');self.assertTrue(ready['available']);self.assertFalse(ready['current_inference_verified']);self.assertEqual(ready['status'],'CONFIGURED_NOT_INFERENCE_VERIFIED')
    self.assertFalse(cb.capability(tmp,'gpt-6-luna')['available'])
    missing=cb.capability(tmp,'gpt-6-luna',manual=True);self.assertTrue(missing['available']);self.assertFalse(missing['catalog_visible']);self.assertFalse(missing['current_inference_verified']); self.assertEqual(run.call_count, 2)
 def test_http_routes_new_models_only_when_deep_v2_is_explicit(self):
  import http.client,threading,os
  from server import make_server
  with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_DEEP_V2':'1'}):
   folder=Path(tmp)/'imports/wechat';folder.mkdir(parents=True)
   item={k:v for k,v in self.item.items() if not k.startswith('_')};(folder/'synthetic.json').write_text(json.dumps(item))
   server=make_server(tmp,0);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    canonical=server.store.imports()[0][0]
    with patch('candidate_clicks.start',return_value={'id':'SYNTHETIC','status':'RUNNING'}) as start,patch('candidate_provider.invoke',side_effect=AssertionError('No real inference')):
     for choice in cb.DEEP_MODELS:
      conn=http.client.HTTPConnection('127.0.0.1',server.server_port)
      body={'item':canonical['_key'],'source_revision':canonical['_revision'],'provider_choice':choice,'contract':'shared-intelligence-v2'}
      headers={'Origin':f'http://127.0.0.1:{server.server_port}','X-Workspace-CSRF':server.token,'Content-Type':'application/json'}
      conn.request('POST','/api/deep',json.dumps(body),headers);response=conn.getresponse();response.read();conn.close()
      self.assertEqual(response.status,202);self.assertEqual(start.call_args.args[2],body)
     self.assertEqual(start.call_count,3)
     for retired in ({'deep_v2':True,'provider_choice':'luna56'},{'contract':'shared-intelligence-v1','provider_choice':'luna56'},{'contract':'reading-mechanism-v1','provider_choice':'deepseek'},{'contract':'shared-intelligence-v2','provider_choice':'unknown-model'}):
      conn=http.client.HTTPConnection('127.0.0.1',server.server_port)
      conn.request('POST','/api/deep',json.dumps({'item':canonical['_key'],'source_revision':canonical['_revision'],**retired}),headers);response=conn.getresponse();response.read();conn.close()
      self.assertEqual(response.status,400)
     self.assertEqual(start.call_count,3)
   finally:server.shutdown();server.server_close();server.store.close();thread.join()
if __name__=='__main__':unittest.main()
