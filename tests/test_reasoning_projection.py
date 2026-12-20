import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import test_framework_knowledge as fixtures
from framework_knowledge import VERSION,QUALITY_VERSION,digest
from reasoning_projection import plan,publish,inspect,DESTINATION

class ProjectionTest(unittest.TestCase):
 def setUp(self):
  self.case=fixtures.KnowledgeTests();self.case.setUp();self.root=self.case.root.resolve();self.dest=self.root/DESTINATION
  c=self.case;c.edge.update(demonstration='OFFLINE_INSPECTED_V1',adoption_state='NOT_ADOPTED',independent_review='PENDING',semantic_status='CANDIDATE',direction_rationale='TEST_ONLY directional deepening',explanatory_gain='TEST_ONLY gain',conditions='TEST_ONLY conditions',differences='TEST_ONLY differences',provenance='TEST_ONLY offline fixture')
  c.quality_review();c.run_view();self.p=plan(self.root,self.dest,c.items,c.saved,[c.edge['id']])
  # Tests use synthetic in-memory source ownership with real relation sidecars.
  # Production load_plan reloads immutable imports/Saved from Store instead.
  loader=patch('reasoning_projection.load_plan',side_effect=lambda root,dest,ids,**kw:plan(root,dest,c.items,c.saved,ids,**kw))
  loader.start();self.addCleanup(loader.stop)
 def tearDown(self):self.case.tearDown()
 def test_preview_zero_writes_links_and_repeated_publish(self):
  v=inspect(self.p);self.assertEqual(v['writes'],0);self.assertFalse(self.dest.exists());self.assertGreater(v['wikilink_targets'],0)
  publish(self.root,self.p,str(self.dest));a={str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()};v=publish(self.root,self.p,str(self.dest));self.assertEqual(v['writes'],0);self.assertEqual(a,{str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()})
  for f,s in self.p['files'].items():
   if f.endswith('.md'):self.assertIn('user_confirmed: false',s);self.assertIn('test_only: true',s)
 def test_projection_uses_selected_port(self):
  c=self.case;p=plan(self.root,self.dest,c.items,c.saved,[c.edge['id']],port=4481)
  self.assertIn('http://127.0.0.1:4481/?pi_item=', '\n'.join(p['files'].values()))
  self.assertGreater(publish(self.root,p,str(self.dest))['writes'],0)
 def test_edited_notes_and_missing_notes_fail_without_writes(self):
  publish(self.root,self.p,str(self.dest));p=self.dest/'Home.md';p.write_text('TEST_ONLY user edit')
  with self.assertRaisesRegex(ValueError,'Edited'):publish(self.root,self.p,str(self.dest))
  self.assertEqual(p.read_text(),'TEST_ONLY user edit')
 def test_symlink_and_nested_vault_rejected(self):
  with self.assertRaises(ValueError):plan(self.root,self.root/'real',self.case.items,self.case.saved,[self.case.edge['id']])
  self.dest.parent.mkdir(parents=True);(self.dest.parent/'.obsidian').mkdir()
  with self.assertRaisesRegex(ValueError,'existing Vault'):plan(self.root,self.dest,self.case.items,self.case.saved,[self.case.edge['id']])
 def test_note_symlink_or_unknown_destination_refused(self):
  self.dest.mkdir(parents=True);(self.dest/'Home.md').write_text('TEST_ONLY unrelated file')
  with self.assertRaisesRegex(ValueError,'Unknown destination'):publish(self.root,self.p,str(self.dest))
  (self.dest/'Home.md').unlink();self.dest.rmdir();publish(self.root,self.p,str(self.dest))
  outside=self.root/'outside.txt';outside.write_text('TEST_ONLY private');note=self.dest/'Home.md';note.unlink();note.symlink_to(outside)
  with self.assertRaises(ValueError):publish(self.root,self.p,str(self.dest))
  self.assertEqual(outside.read_text(),'TEST_ONLY private')
 def test_stale_semantics_and_unconfirmed_destination_fail(self):
  with self.assertRaises(ValueError):publish(self.root,self.p,str(self.root/'elsewhere'))
  changed=copy.deepcopy(self.case.items);changed[0]['_revision']='wrong'
  with self.assertRaises(ValueError):plan(self.root,self.dest,changed,self.case.saved,[self.case.edge['id']])
 def test_source_changed_after_preview_blocks_before_destination_creation(self):
  self.case.items[0]['_revision']='TEST_ONLY changed after preview'
  with self.assertRaisesRegex(ValueError,'Changed endpoint'):publish(self.root,self.p,str(self.dest))
  self.assertFalse(self.dest.exists())
 def test_relation_changed_after_preview_preserves_published_snapshot(self):
  publish(self.root,self.p,str(self.dest))
  before={str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()}
  self.case.edge['reason']='TEST_ONLY new comparison interpretation'
  self.case.quality_review();self.case.run_view()
  with self.assertRaisesRegex(ValueError,'changed after preview'):publish(self.root,self.p,str(self.dest))
  self.assertEqual(before,{str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()})
 def test_caller_edited_plan_cannot_publish_noncanonical_text(self):
  altered=copy.deepcopy(self.p);altered['files']['Home.md']='TEST_ONLY invented accepted knowledge'
  with self.assertRaisesRegex(ValueError,'changed after preview'):publish(self.root,altered,str(self.dest))
  self.assertFalse(self.dest.exists())
 def test_partial_publication_exact_retry(self):
  from unittest.mock import patch
  import reasoning_projection as rp
  original=rp.kp.exclusive_note;counter=[0]
  def interrupt(*args):
   counter[0]+=1
   if counter[0]==2:raise RuntimeError('TEST_ONLY interruption')
   return original(*args)
  with patch.object(rp.kp,'exclusive_note',interrupt):
   with self.assertRaises(RuntimeError):publish(self.root,self.p,str(self.dest))
  publish(self.root,self.p,str(self.dest));self.assertEqual(inspect(self.p)['create'],[])
 def legacy(self):
  """A real v1-style owned snapshot; no canonical/Saved mutation."""
  from reasoning_projection import LEGACY_VERSION
  self.dest.mkdir(parents=True)
  files={'Home.md':'TEST_ONLY old home','Framework-old-hash.md':'TEST_ONLY old explanation','TEST_ONLY.txt':__import__('reasoning_projection').MARKER}
  expected={k:__import__('knowledge_publisher').sha(v) for k,v in files.items()}
  m={'schema_version':LEGACY_VERSION,'destination':str(self.dest),'expected':expected,'plan_sha256':digest(expected)}
  for fn,v in files.items():(self.dest/fn).write_text(v)
  (self.dest/'projection-manifest.json').write_text(json.dumps(m));(self.dest/'projection-complete.json').write_text(json.dumps({'plan_sha256':m['plan_sha256'],'status':'COMPLETE'}))
  return files
 def test_upgrade_preserves_snapshot_and_is_idempotent(self):
  import reasoning_projection as rp
  old=self.legacy();v=rp.update(self.root,self.p,str(self.dest));self.assertGreater(v['writes'],0)
  self.assertFalse((self.dest/'Framework-old-hash.md').exists())
  backup=Path(v['backup'])
  self.assertEqual({fn:(backup/fn).read_text() for fn in old},old)
  self.assertEqual(rp.update(self.root,self.p,str(self.dest))['writes'],0)
 def test_upgrade_preserves_manual_edits_without_any_writes(self):
  import reasoning_projection as rp
  self.legacy();(self.dest/'Home.md').write_text('MANUAL EDIT')
  before={str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()}
  with self.assertRaisesRegex(ValueError,'Edited'):rp.update(self.root,self.p,str(self.dest))
  self.assertEqual(before,{str(p):p.read_bytes() for p in self.dest.rglob('*') if p.is_file()})
 def test_upgrade_interruption_exact_retry(self):
  import reasoning_projection as rp
  self.legacy();original=rp.replace_owned
  def interrupt(path,*a):
   if path.name=='projection-manifest.json':raise RuntimeError('INTERRUPTED')
   return original(path,*a)
  with patch.object(rp,'replace_owned',interrupt):
   with self.assertRaises(RuntimeError):rp.update(self.root,self.p,str(self.dest))
  self.assertTrue((self.dest/'projection-update.json').exists())
  rp.update(self.root,self.p,str(self.dest));self.assertEqual(rp.inspect(self.p)['create'],[])
 def test_upgrade_refuses_unowned_human_filename_collision(self):
  import reasoning_projection as rp
  self.legacy();fn=next(n for n in self.p['files'] if n not in {'Home.md','TEST_ONLY.txt'});(self.dest/fn).write_text('MY NOTE')
  with self.assertRaisesRegex(ValueError,'Unowned'):rp.update(self.root,self.p,str(self.dest))
  self.assertEqual((self.dest/fn).read_text(),'MY NOTE')
 def test_substantive_framework_fields_are_faithfully_projected(self):
  import reasoning_projection as rp
  f={'decision_question':'SYNTHETIC central question','dimensions':[{'name':'SYNTHETIC variable','diagnostic_question':'SYNTHETIC diagnostic'}],'relations':[{'mechanism':'SYNTHETIC interaction'}],'boundary':'SYNTHETIC boundary','evidence':[{'quote':'MUST NOT DUMP'}]}
  body=rp.explanation(f)
  for v in ['SYNTHETIC central question','SYNTHETIC variable','SYNTHETIC interaction','SYNTHETIC boundary']:self.assertIn(v,body)
  self.assertNotIn('MUST NOT DUMP',body)
 def test_rejected_comparison_is_not_projected_as_edge(self):
  self.case.edge['semantic_status']='REJECTED';self.case.quality_review(disposition='NOT_RECOMMENDED');self.case.run_view()
  with self.assertRaisesRegex(ValueError,'No reviewable'):plan(self.root,self.dest,self.case.items,self.case.saved,[self.case.edge['id']])

if __name__=='__main__':unittest.main()
