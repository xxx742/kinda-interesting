"""Offline contract and backend safety checks; all content is SYNTHETIC."""
import copy,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import codex_backend as cb
import shared_intelligence as si
import source_locations as sl

class SharedTest(unittest.TestCase):
 def setUp(self):
  text='TEST_ONLY synthetic: time saved does not create demand.'
  self.item={'schema_version':'1.0','id':'synthetic','kind':'article','title':'TEST_ONLY','source':{'system':'Test','name':'TEST_ONLY','record_id':'TEST_ONLY','url':'https://example.com','published_at':None,'captured_at':'2026-10-24T00:00:00Z'},'content':{'text':text,'sha256':__import__('hashlib').sha256(text.encode()).hexdigest()},'evidence':[{'id':'p1','kind':'text','locator':{'start':0,'end':len(text)}}]}
  self.cfg={'provider':'codex-cli','model':cb.MODEL,'effort':cb.EFFORT,'analysis_strategy':si.VERSION}
 def wire(self):
  return {'title':'TEST_ONLY','text':'TEST_ONLY core understanding','sections':[{'heading':'TEST_ONLY reasoning','paragraphs':[{'id':'p1','text':'TEST_ONLY coherent explanation'}]}],'alternatives':[],'understanding_gains':'TEST_ONLY gain','anchors':[{'paragraph_ids':['p1'],'label':'TEST_ONLY evidence','evidence':[{'span_id':'S1'}]}],'methods':[{'id':'m1','name':'TEST_ONLY explanation','question':'TEST_ONLY why','origin_type':'AI_ADAPTED','use':'TEST_ONLY transfer','limits':'TEST_ONLY limitation','adaptation':'TEST_ONLY added structure','evidence':[{'span_id':'S1'}],'framework_type':'EXPLANATORY','dimensions':[{'id':'d1','name':'TEST_ONLY capacity','meaning':'TEST_ONLY why'},{'id':'d2','name':'TEST_ONLY demand','meaning':'TEST_ONLY why'}],'relations':[{'from_dimension':'d1','to_dimension':'d2','mechanism':'TEST_ONLY conditional relation'}],'branches':[{'condition':'TEST_ONLY fixed demand','outcome':'TEST_ONLY no sales growth'}],'observations':{'supports':['TEST_ONLY sales'],'weakens':['TEST_ONLY demand grows']}}],'private_method_disposition':[{'candidate':'TEST_ONLY','decision':'RETAIN','retained_ids':['m1'],'reason':'TEST_ONLY reusable mechanism'}],'boundary':'TEST_ONLY source not verified'}
 def test_explanatory_and_operational_have_distinct_structures(self):
  wire=self.wire();si.validate(wire,self.item)
  m=wire['methods'][0]
  for key in ['dimensions','relations','branches','observations']:m.pop(key)
  m.update(framework_type='OPERATIONAL',inputs=['TEST_ONLY input'],mechanism='TEST_ONLY operating mechanism',steps=[{'action':'TEST_ONLY check demand','choice':'TEST_ONLY expand only with sales'}],criteria={'success':'TEST_ONLY sales','failure_or_escalation':'TEST_ONLY no demand'})
  si.validate(wire,self.item)
  m['dimensions']=[]
  with self.assertRaises(ValueError):si.validate(wire,self.item)
 def test_alias_identity_and_framework_selection_are_enforced(self):
  for change in [lambda w:w['anchors'][0].update(paragraph_ids=['unknown']),lambda w:w['methods'][0]['relations'][0].update(to_dimension='unknown'),lambda w:w.update(private_method_disposition=[]),lambda w:w['methods'].append(copy.deepcopy(w['methods'][0])),lambda w:w['anchors'][0]['evidence'][0].update(span_id='unknown')]:
   wire=self.wire();change(wire)
   with self.assertRaises(ValueError):si.validate(wire,self.item)
 def test_zero_framework_is_legal_and_immutable_projection_checked(self):
  w=self.wire();w.update(methods=[],private_method_disposition=[]);resolved=si.validate(w,self.item)
  record={**resolved,'method_version':si.VERSION,'source_revision':sl.revision(self.item),'wire_payload':w}
  si.validate_record(record,self.item);record['text']='changed'
  with self.assertRaises(ValueError):si.validate_record(record,self.item)
 def test_source_input_never_includes_answers_or_user_reviews(self):
  self.item.update(_analyses=[{'text':'SECRET_OLD_ANSWER'}],candidates=[{'text':'SECRET_OLD_ANSWER'}],_reviews='SECRET_OLD_ANSWER')
  prepared=si.prepare(self.item,self.cfg)
  self.assertEqual(prepared['source_payload']['full_text'],self.item['content']['text'])
  self.assertNotIn('SECRET_OLD_ANSWER',prepared['prompt'])
  self.assertNotEqual(prepared['identity'],si.prepare(self.item,{**self.cfg,'effort':'high'})['identity'])
  resolved=si.validate(self.wire(),self.item);sl.validate_locations(resolved,self.item)
 def test_tools_or_noncompleted_output_rejected(self):
  ok=json.dumps({'type':'turn.completed','usage':{'output_tokens':3}})
  self.assertEqual(cb.inspect_events(ok),{'output_tokens':3})
  for bad in [{'type':'item.completed','item':{'type':'command_execution'}},{'type':'turn.failed'}]:
   with self.assertRaises(ValueError):cb.inspect_events(json.dumps(bad)+'\n'+ok)
 def test_cli_is_locked_and_never_inherits_api_keys(self):
  args=cb.command('/test/codex','/tmp/synthetic',Path('/tmp/run'))
  self.assertIn('forced_login_method="chatgpt"',args);self.assertIn('read-only',args);self.assertIn('project_doc_max_bytes=0',args)
  self.assertNotIn('--dangerously-bypass-approvals-and-sandbox',args)
  for feature in ['shell_tool','multi_agent','apps','plugins','hooks']:self.assertIn(feature,args)
  with patch.dict(os.environ,{'OPENAI_API_KEY':'TEST_ONLY','DEEPSEEK_API_KEY':'TEST_ONLY','CODEX_API_KEY':'TEST_ONLY'}):
   self.assertNotIn('OPENAI_API_KEY',cb.environment());self.assertNotIn('CODEX_API_KEY',cb.environment());self.assertNotIn('DEEPSEEK_API_KEY',cb.environment())
 def test_backend_dispatch_cannot_fall_back_to_deepseek(self):
  from candidate_provider import invoke
  with patch('codex_backend.invoke',side_effect=RuntimeError('TEST_ONLY unavailable')) as call,patch('candidate_provider.credentials') as credentials:
   with tempfile.TemporaryDirectory() as root, self.assertRaises(RuntimeError):
    invoke('TEST_ONLY',{},self.cfg,Path(root)/'run',data=root)
   self.assertEqual(call.call_count,1);credentials.assert_not_called()
 def test_failed_output_is_retained_as_read_only_draft(self):
  with tempfile.TemporaryDirectory() as root:
   def failed(prompt,schema,c,run,**kwargs):
    Path(run).mkdir(parents=True);(Path(run)/'output.txt').write_text('TEST_ONLY invalid original');(Path(run)/'execution.json').write_text('{"status":"FAILED"}');raise ValueError('TEST_ONLY invalid')
   with patch('candidate_provider.invoke',side_effect=failed):result=si.run(self.item,self.cfg,root)
   self.assertEqual(result['status'],'READ_ONLY_NOT_ADOPTED');self.assertEqual(result['raw_output_text'],'TEST_ONLY invalid original');self.assertFalse((Path(root)/'insight-results').exists())
 def test_saved_deep_stores_canonical_snapshot_not_reader_view(self):
  import sys
  from server import Store,Conflict
  from insight_runtime import analysis_descriptor
  with tempfile.TemporaryDirectory() as root:
   store=Store(root)
   try:
    canonical={**self.item,'_key':'Test:synthetic','_revision':sl.revision(self.item)}
    view={**canonical,'candidates':[{'id':'TEST_ONLY','text':'reader view field'}]}
    wire=self.wire();record={**si.validate(wire,canonical),'schema_version':si.VERSION,'method_version':si.VERSION,'interface_version':si.VERSION,'source_revision':canonical['_revision'],'wire_payload':wire,'status':'SUCCESS','model':cb.MODEL,'effort':'medium'}
    a=analysis_descriptor(canonical,record);payload={'item':view['_key'],'source_revision':view['_revision'],'analysis_id':a['analysis_id']}
    with patch.object(store,'view_items',return_value=([view],[],0)),patch.object(store,'imports',return_value=([canonical],[],0)),patch('server.available_analyses',return_value=[a]),patch('runtime_mode.reading_enabled',return_value=False):
     saved=store.save_analysis(payload)['saved']
     self.assertNotIn('candidates',saved['source_snapshot']);self.assertEqual(sl.revision(saved['source_snapshot']),saved['source_revision'])
    drifted={**canonical,'title':'TEST_ONLY changed after the view was built'}
    with patch.object(store,'view_items',return_value=([view],[],0)),patch.object(store,'imports',return_value=([drifted],[],0)),patch('server.available_analyses',return_value=[{**a,'analysis_id':'f'*64}]),patch('runtime_mode.reading_enabled',return_value=False):
     with self.assertRaises(Conflict):store.save_analysis({**payload,'analysis_id':'f'*64})
   finally:store.close() if hasattr(store,'close') else None
 def test_shared_manual_framework_save_and_export_reuse_existing_store(self):
  import sys
  from server import Store
  from insight_runtime import analysis_descriptor
  with tempfile.TemporaryDirectory() as root:
   store=Store(root)
   try:
    item={**self.item,'_key':'Test:synthetic','_revision':sl.revision(self.item)}
    wire=self.wire();record={**si.validate(wire,item),'schema_version':si.VERSION,'method_version':si.VERSION,'interface_version':si.VERSION,'source_revision':item['_revision'],'wire_payload':wire,'status':'SUCCESS','model':cb.MODEL,'effort':'medium'}
    a=analysis_descriptor(item,record);payload={'item':item['_key'],'source_revision':item['_revision'],'analysis_id':a['analysis_id'],'candidate_id':'m1'}
    with patch.object(store,'view_items',return_value=([item],[],0)),patch.object(store,'imports',return_value=([item],[],0)),patch('server.available_analyses',return_value=[a]),patch('runtime_mode.reading_enabled',return_value=True):
     first=store.save_framework(payload);second=store.save_framework(payload)
     self.assertFalse(first['reused']);self.assertTrue(second['reused']);self.assertFalse(first['framework']['user_confirmed']);self.assertEqual(store.events,[]);self.assertEqual(store.saved_analyses(),[])
     exported=store.export_analysis({'framework_id':first['framework']['framework_id']});body=(Path(root)/exported['file']).read_text();self.assertIn('TEST_ONLY conditional relation',body)
     with self.assertRaises(ValueError):store.save_framework({**payload,'candidate_id':'unknown'})
     a['status']='READ_ONLY_NOT_ADOPTED'
     with self.assertRaises(ValueError):store.save_framework(payload)
   finally:store.close()

if __name__=='__main__':unittest.main()
