"""Isolated Store tests: fixture analyses are not real user judgments."""
import copy,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from server import Store,Conflict
from insight_runtime import analysis_descriptor
class SavedTest(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);(self.root/'imports/wechat').mkdir(parents=True)
  text='unit fixture';h=hashlib.sha256(text.encode()).hexdigest();self.item={'schema_version':'1.0','id':'fixture','kind':'article','title':'TEST ONLY','source':{'system':'test','name':'fixture','url':'https://example.com','published_at':None,'captured_at':'2026-10-17T00:00:00Z','record_id':'fixture:1'},'access':{'status':'partial','reason':'fixture'},'content':{'text':text,'sha256':h},'evidence':[{'id':'p0','kind':'text','content_sha256':h,'locator':{'start':0,'end':len(text)}}],'recommendation':{'priority':'READ','reasons':[],'evidence_ids':['p0'],'method':'test'},'processing':{'status':'complete','is_fixture':True,'limitations':[]}}
  (self.root/'imports/wechat/test.json').write_text(json.dumps(self.item));self.store=Store(self.root)
  self.analysis=analysis_descriptor(self.item,{'text':'TEST ONLY analysis','boundary':'fixture only','prompt_version':'unit','model':'UNIT','effort':'medium'})
  self.mock=patch('server.available_analyses',return_value=[self.analysis]);self.mock.start();i=self.store.imports()[0][0];self.payload={'item':i['_key'],'source_revision':i['_revision'],'analysis_id':self.analysis['analysis_id']}
 def tearDown(self):self.store.close();self.mock.stop();self.temp.cleanup()
 def test_save_idempotent_and_restart_without_confirm(self):
  first=self.store.save_analysis(self.payload);again=self.store.save_analysis(self.payload);self.assertFalse(first['reused']);self.assertTrue(again['reused']);self.assertEqual(first['saved'],again['saved']);self.assertEqual(self.store.events,[]);self.assertFalse(first['saved']['user_confirmed']);self.assertEqual(len(list((self.root/'workspace/saved-analyses').glob('*.json'))),1)
  self.store.close();self.store=Store(self.root);saved=self.store.saved_analyses();self.assertEqual(saved[0]['analysis']['text'],'TEST ONLY analysis');self.assertEqual(saved[0]['status'],'SAVED');self.assertEqual(self.store.events,[])
 def test_client_text_and_stale_source_rejected(self):
  with self.assertRaises(ValueError):self.store.save_analysis({**self.payload,'analysis_id':'a'*64,'text':'fabricated'})
  with self.assertRaises(Conflict):self.store.save_analysis({**self.payload,'source_revision':'changed'})
 def test_saved_survives_import_removal_and_detects_tamper(self):
  self.store.save_analysis(self.payload);(self.root/'imports/wechat/test.json').unlink();self.assertEqual(self.store.saved_analyses()[0]['source_snapshot']['content']['text'],'unit fixture')
  p=next((self.root/'workspace/saved-analyses').glob('*.json'));x=json.loads(p.read_text());x['analysis']['text']='tampered';p.write_text(json.dumps(x));self.assertEqual(self.store.saved_analyses(),[])
 def test_frozen_and_old_formats_can_be_saved(self):
  for mode in ['frozen-example','model-cache']:
   a=analysis_descriptor(self.item,{'text':'old '+mode,'boundary':'legacy','skill_version':'v3' if mode=='frozen-example' else 'v2'},mode)
   with patch('server.available_analyses',return_value=[a]):self.store.save_analysis({**self.payload,'analysis_id':a['analysis_id']})
  self.assertEqual(len(self.store.saved_analyses()),2)
class LifecycleTest(SavedTest):
 def test_archive_restore_and_confirmed_removal_keep_records(self):
  aid=self.store.save_analysis(self.payload)['saved']['analysis']['analysis_id'];req={'kind':'analysis','id':aid}
  self.store.saved_lifecycle({**req,'action':'archive'});self.assertIn('_archived',self.store.saved_analyses()[0])
  self.assertTrue(self.store.saved_lifecycle({**req,'action':'archive'})['reused'])
  self.store.saved_lifecycle({**req,'action':'restore'});self.assertNotIn('_archived',self.store.saved_analyses()[0])
  with self.assertRaises(ValueError):self.store.saved_lifecycle({**req,'action':'remove'})
  self.store.saved_lifecycle({**req,'action':'remove','confirm':aid});self.assertEqual(self.store.saved_analyses(),[])
  kept=list((self.root/'workspace/saved-removed').glob('analysis-'+aid+'.*.json'));self.assertEqual(len(kept),1)
  self.assertEqual(json.loads(kept[0].read_text())['analysis']['analysis_id'],aid);self.assertEqual(self.store.events,[])
  again=self.store.save_analysis(self.payload);self.assertFalse(again['reused']);self.assertNotIn('_archived',self.store.saved_analyses()[0])
  self.assertEqual([e['action'] for e in map(json.loads,(self.root/'workspace/saved-lifecycle.jsonl').read_text().splitlines())],['archive','restore','remove'])
 def test_test_artifact_entry_covers_only_its_saved_instance(self):
  aid=self.store.save_analysis(self.payload)['saved']['analysis']['analysis_id'];first=self.store.saved_analyses()[0]['saved_at']
  (self.root/'workspace/test-artifacts.json').write_text(json.dumps({'entries':[{'kind':'saved_analysis','id':aid,'actor':'TEST_ONLY agent','recorded_at':first,'reason':'unit','saved_at':first,'user_decision':False}]}))
  self.assertIn('_test_artifact',self.store.saved_analyses()[0])
  self.store.saved_lifecycle({'kind':'analysis','id':aid,'action':'remove','confirm':aid})
  p=next((self.root/'workspace/saved-removed').glob('*.json'));row=json.loads(p.read_text());row['saved_at']='2099-01-01T00:00:00Z';(self.root/'workspace/saved-analyses'/(aid+'.json')).write_text(json.dumps(row))
  self.assertNotIn('_test_artifact',self.store.saved_analyses()[0])
 def test_referenced_framework_cannot_be_removed_but_can_be_archived(self):
  a=analysis_descriptor(self.item,{'text':'TEST ONLY','boundary':'unit','transferable_framework':{'status':'PROPOSED','name':'unit framework','shared_structure':'unit relation','decision_steps':['1. inspect'],'boundary':'test','reversal':'unit'}})
  with patch('server.available_analyses',return_value=[a]):fid=self.store.save_framework({**self.payload,'analysis_id':a['analysis_id']})['framework']['framework_id']
  (self.root/'framework-relations').mkdir();(self.root/'framework-relations/unit.json').write_text(json.dumps({'relations':[{'from':'saved:'+fid}]}))
  with self.assertRaises(Conflict):self.store.saved_lifecycle({'kind':'framework','id':fid,'action':'remove','confirm':fid})
  self.store.saved_lifecycle({'kind':'framework','id':fid,'action':'archive'});self.assertIn('_archived',self.store.saved_frameworks()[0])
  with self.assertRaises(ValueError):self.store.saved_lifecycle({'kind':'framework','id':'0'*64,'action':'archive'})
class FrameworkExportTest(SavedTest):
 def candidate(self):
  return analysis_descriptor(self.item,{'text':'TEST ONLY A &gt; B','boundary':'unit-only, not confirmed','transferable_framework':{'status':'PROPOSED','name':'unit framework','shared_structure':'unit relation','decision_steps':['1. inspect','2. choose'],'boundary':'test','reversal':'unit change'}})
 def test_framework_independent_idempotent_and_export(self):
  a=self.candidate();p={**self.payload,'analysis_id':a['analysis_id']}
  with patch('server.available_analyses',return_value=[a]):
   first=self.store.save_framework(p);second=self.store.save_framework(p)
  self.assertFalse(first['reused']);self.assertTrue(second['reused']);self.assertEqual(self.store.saved_analyses(),[]);self.assertEqual(self.store.events,[])
  exported=self.store.export_analysis({'framework_id':first['framework']['framework_id']});body=(self.root/exported['file']).read_text();self.assertIn('status: "SAVED"',body);self.assertIn('A > B',body);self.assertNotIn('1. 1.',body);self.assertIn('## source-evidence',body)
 def test_export_requires_save_and_never_overwrites_user_edit(self):
  with self.assertRaises(ValueError):self.store.export_analysis({'analysis_id':self.analysis['analysis_id']})
  self.store.save_analysis(self.payload);one=self.store.export_analysis({'analysis_id':self.analysis['analysis_id']});original=self.root/one['file'];original.write_text('USER EDIT')
  two=self.store.export_analysis({'analysis_id':self.analysis['analysis_id']});self.assertNotEqual(one['file'],two['file']);self.assertEqual(original.read_text(),'USER EDIT')
 def test_export_does_not_activate_unsafe_source_protocol(self):
  from knowledge_export import render
  row=self.store.save_analysis(self.payload)['saved'];row['source_snapshot']['source']['url']='javascript:alert(1)';text=render(row);self.assertNotIn('](javascript:',text)
 def test_none_cannot_be_saved_as_framework(self):
  with self.assertRaises(ValueError):self.store.save_framework(self.payload)
if __name__=='__main__':unittest.main()
