"""Offline checks of the one research contract: open and question inputs. All content is SYNTHETIC."""
import copy,json,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
import codex_backend as cb
import shared_intelligence as v1
import shared_intelligence_v2 as si
import source_locations as sl
from test_shared_intelligence import SharedTest
from thinking_objective import prepare as task

OPEN=task('open_discovery',{})
ASKED=task('decision_focus',{'decision_question':'TEST_ONLY question?'})

class ContractV2(unittest.TestCase):
 def setUp(self):
  helper=SharedTest('test_cli_is_locked_and_never_inherits_api_keys');helper.setUp()
  self.item=helper.item;self.base=helper.wire()
  self.cfg={'provider':'codex-cli','model':cb.MODEL,'effort':cb.EFFORT,'analysis_strategy':si.VERSION}
 def wire(self,question=False):
  w=copy.deepcopy(self.base);w['reversal_conditions']=[];w['alternatives']=[{'heading':'TEST_ONLY','text':'TEST_ONLY','distinguishing_evidence':''}]
  ref=w['anchors'][0]['evidence'][0]
  if question:w['answer']={'verdict':'TEST_ONLY verdict','reasoning':'TEST_ONLY reasoning','source_coverage':'DIRECT','confidence':'MEDIUM','what_would_change':'TEST_ONLY','evidence':[copy.deepcopy(ref)]}
  return w
 def test_open_and_question_are_one_contract(self):
  a,b=si.prepare(self.item,self.cfg,OPEN),si.prepare(self.item,self.cfg,ASKED)
  self.assertNotIn('answer',a['schema']['properties']);self.assertIn('answer',b['schema']['required'])
  for key in ('methods','sections','private_method_disposition','reversal_conditions'):
   self.assertIn(key,a['schema']['required']);self.assertIn(key,b['schema']['required'])
  self.assertIn('TEST_ONLY question?',b['prompt']);self.assertNotIn('TEST_ONLY question?',a['prompt'])
  self.assertEqual(a['alias_map']['version'],si.VERSION);self.assertNotEqual(a['identity'],b['identity'])
 def test_answer_is_required_only_when_asked(self):
  si.validate(self.wire(),self.item,OPEN);si.validate(self.wire(True),self.item,ASKED)
  with self.assertRaises(ValueError):si.validate(self.wire(),self.item,ASKED)
  with self.assertRaises(ValueError):si.validate(self.wire(True),self.item,OPEN)
 def test_answer_must_be_grounded_or_say_the_source_does_not_cover_it(self):
  w=self.wire(True);w['answer']['evidence']=[]
  with self.assertRaisesRegex(ValueError,"answer"):si.validate(w,self.item,ASKED)
  w['answer'].update(source_coverage='INSUFFICIENT')
  with self.assertRaisesRegex(ValueError,"answer"):si.validate(w,self.item,ASKED)
  w['answer'].update(confidence='UNDETERMINED');si.validate(w,self.item,ASKED)
 def test_contract_revision_is_part_of_job_identity(self):
  import candidate_clicks as clicks
  item={**self.item,'_key':'TEST:a','_revision':'r1'}
  with tempfile.TemporaryDirectory() as root,patch('codex_backend.capability',return_value={'available':True}),patch('candidate_clicks.deep_insight',return_value={'status':'READ_ONLY_NOT_ADOPTED','text':'x'}):
   body={'contract':si.VERSION,'provider_choice':'luna56','thinking_objective':'open_discovery','decision_context':{}}
   first=clicks.start(root,item,body);time.sleep(.1)
   with patch.object(si,'REVISION','OTHER'):second=clicks.start(root,item,body)
   time.sleep(.1);self.assertNotEqual(first['id'],second['id'])
 def test_methods_stay_optional_and_checked_on_both_inputs(self):
  w=self.wire(True);w.update(methods=[],private_method_disposition=[]);si.validate(w,self.item,ASKED)
  w=self.wire(True);w.update(private_method_disposition=[])
  with self.assertRaisesRegex(ValueError,'selection incomplete'):si.validate(w,self.item,ASKED)
 def test_record_projection_is_immutable(self):
  w=self.wire(True);resolved=si.validate(w,self.item,ASKED)
  record={**resolved,'method_version':si.VERSION,'source_revision':sl.revision(self.item),'wire_payload':w,'thinking_task':ASKED}
  si.validate_record(record,self.item)
  self.assertEqual(record['answer']['evidence'][0]['quote'] in self.item['content']['text'],True)
  record['answer']={**record['answer'],'verdict':'changed'}
  with self.assertRaises(ValueError):si.validate_record(record,self.item)
 def test_prompt_never_carries_old_answers(self):
  self.item.update(_analyses=[{'text':'SECRET_OLD_ANSWER'}],_reviews='SECRET_OLD_ANSWER')
  self.assertNotIn('SECRET_OLD_ANSWER',si.prepare(self.item,self.cfg,ASKED)['prompt'])
 def test_v1_prompt_and_schema_are_untouched(self):
  # Historical identities depend on these bytes.
  mapping=v1.source(self.item)[1]
  self.assertEqual(mapping['version'],'shared-intelligence-v1')
  self.assertNotIn('reversal_conditions',v1.schema(mapping)['properties'])
  self.assertNotIn('distinguishing_evidence',v1.GUIDANCE)
  w=copy.deepcopy(self.base);v1.validate(w,self.item)
 def test_markdown_carries_answer_and_leaves_v1_alone(self):
  r=si.validate(self.wire(True),self.item,ASKED);r={**r,'research_question':{'text':'TEST_ONLY question?'}}
  self.assertIn('TEST_ONLY verdict',v1.markdown(r))
  old=v1.validate(copy.deepcopy(self.base),self.item);self.assertNotIn('研究问题',v1.markdown(old))
 def test_failed_output_is_read_only_and_success_is_cached_without_second_call(self):
  with tempfile.TemporaryDirectory() as root:
   def failed(prompt,schema,c,run,**k):
    Path(run).mkdir(parents=True);(Path(run)/'output.txt').write_text('TEST_ONLY');(Path(run)/'execution.json').write_text('{}');raise ValueError('TEST_ONLY')
   with patch('candidate_provider.invoke',side_effect=failed):out=si.run(self.item,self.cfg,root,ASKED)
   self.assertEqual(out['status'],'READ_ONLY_NOT_ADOPTED');self.assertFalse(list(Path(root).glob('insight-results/*.json')))
   self.assertEqual(out['thinking_task'],ASKED)
   wire=self.wire(True)
   def ok(prompt,schema,c,run,**k):
    Path(run).mkdir(parents=True);(Path(run)/'execution.json').write_text('{}');return wire
   with patch('candidate_provider.invoke',side_effect=ok) as call:
    first=si.run(self.item,self.cfg,root,ASKED);second=si.run(self.item,self.cfg,root,ASKED)
   self.assertEqual(call.call_count,1);self.assertEqual(first['status'],'SUCCESS');self.assertTrue(second['_cache_hit'])
   self.assertEqual(first['research_question'],{'text':'TEST_ONLY question?','origin':'USER_ENTERED'})
   self.assertIs(first['user_confirmed'],False)
   self.assertTrue(list(Path(root).glob('insight-results/deep-shared-v2-*.json')))
 def test_click_route_keeps_one_contract_for_question_and_model(self):
  import candidate_clicks as clicks
  from candidate_reading import project
  item={**self.item,'_key':'TEST:a','_revision':'r1'}
  with tempfile.TemporaryDirectory() as root,patch('codex_backend.capability',return_value={'available':True}),patch('codex_backend.deep_capability',return_value={'can_invoke':True,'available':True}),patch('candidate_clicks.rows',create=True),patch('candidate_clicks.deep_insight',return_value={'status':'READ_ONLY_NOT_ADOPTED','text':'x'}) as invoke:
   for choice,objective,context in [('luna56','open_discovery',{}),('sol61','decision_focus',{'decision_question':'Q?'})]:
    clicks.start(root,item,{'contract':si.VERSION,'provider_choice':choice,'thinking_objective':objective,'decision_context':context});time.sleep(.15)
    cfg=invoke.call_args.args[1];self.assertEqual(cfg['analysis_strategy'],si.VERSION);self.assertEqual(invoke.call_args.kwargs['objective'],objective)
    self.assertEqual(cfg['model'],cb.DEEP_MODELS[choice])
 def test_failed_job_with_text_diagnostic_stays_readable(self):
  # A real failed run: the record carries diagnostic as text. Reading the job must not break the whole state.
  import candidate_clicks as clicks
  with tempfile.TemporaryDirectory() as root:
   run=Path(root)/'model-runs/shared-v2-20261101T003456275728';run.mkdir(parents=True);(run/'stdout.jsonl').write_text('')
   job={'id':'a'*64,'status':'ERROR','analysis_strategy':si.VERSION,'model':cb.MODEL,'result':{'status':'READ_ONLY_NOT_ADOPTED','diagnostic':'Rejected candidate retained','run':str(run)}}
   (clicks.folder(root)/('a'*64+'.json')).write_text(json.dumps(job))
   self.assertEqual(clicks.statuses(root)[0]['status'],'ERROR')
 def test_failed_draft_is_listed_when_state_item_has_moved_candidates_aside(self):
  import insight_runtime as rt
  record={'source_id':self.item['source']['record_id'],'source_revision':'BOUND','status':'READ_ONLY_NOT_ADOPTED','text':'TEST_ONLY'}
  with tempfile.TemporaryDirectory() as root:
   self.assertEqual(len(rt.available_analyses({**self.item,'_revision':'BOUND'},root,records=[],failed_records=[record])),1)
   self.assertEqual(rt.available_analyses({**self.item,'_revision':'OTHER'},root,records=[],failed_records=[record]),[])
 def test_failed_run_never_blocks_the_whole_state(self):
  # Regression: a real failed run once made /api/state answer 400 and left the app unusable.
  import http.client,os,sys
  from server import make_server
  import threading,candidate_clicks as clicks
  with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_DEEP_V2':'1'}):
   from test_deep_model_selection import DeepModelTest
   f=DeepModelTest('test_http_routes_new_models_only_when_deep_v2_is_explicit');f.setUp();source={k:v for k,v in f.item.items() if not k.startswith('_')}
   folder=Path(root)/'imports/wechat';folder.mkdir(parents=True);(folder/'synthetic.json').write_text(json.dumps(source))
   server=make_server(root,0);threading.Thread(target=server.serve_forever,daemon=True).start()
   try:
    item=server.store.imports()[0][0]
    run=Path(root)/'model-runs/shared-v2-20261101T003456275728';run.mkdir(parents=True);(run/'stdout.jsonl').write_text('')
    failed={'source_id':source['source']['record_id'],'source_revision':item['_revision'],'schema_version':si.VERSION,'status':'READ_ONLY_NOT_ADOPTED','read_only':True,'text':'x','sections':[],'methods':[],'anchors':[],'boundary':'x','diagnostic':'Rejected candidate retained','run':str(run),'transcript_binding_sha256':None,'wire_payload':{},'raw_output_text':'x','thinking_task':ASKED}
    (run/'shared-failed-preview.json').write_text(json.dumps(failed))
    (clicks.folder(root)/('a'*64+'.json')).write_text(json.dumps({'id':'a'*64,'item':item['_key'],'source_revision':item['_revision'],'started_at':'2026-11-01','status':'ERROR','analysis_strategy':si.VERSION,'model':cb.MODEL,'result':failed}))
    conn=http.client.HTTPConnection('127.0.0.1',server.server_port);conn.request('GET','/api/state');r=conn.getresponse();state=json.loads(r.read());conn.close()
    self.assertEqual(r.status,200)
    self.assertEqual([a['status'] for a in state['items'][0]['_analyses']],['READ_ONLY_NOT_ADOPTED'])
    self.assertEqual(state['deep_jobs'][0]['status'],'ERROR')
   finally:server.shutdown();server.server_close();server.store.close()
 def test_rejected_candidate_cannot_retain_a_method(self):
  w=self.wire(True);w['private_method_disposition'][0].update(decision='REJECT')
  with self.assertRaisesRegex(ValueError,'private_method_disposition'):si.validate(w,self.item,ASKED)
  self.assertIn('retained_ids必须是空数组',si.GUIDANCE)
 def test_terminology_rule_reaches_both_prompts_without_rewriting_quotes(self):
  for objective in (OPEN,ASKED):
   prompt=si.prepare(self.item,self.cfg,objective)['prompt']
   self.assertIn('首次实质出现时写作“Token（词元）”',prompt);self.assertIn('直接引用原文时保留原词',prompt)
   self.assertIn('上下文不能确认等同时不要强行对应',prompt);self.assertIn('Token用量、推理成本、Token定价与经济价值应分别说明',prompt)
 def test_historical_import_accepts_the_contract(self):
  import historical_import as h
  self.assertIs(h.CONTRACTS[si.VERSION],si);self.assertIs(h.CONTRACTS['shared-intelligence-v1'],v1)

if __name__=='__main__':unittest.main()
