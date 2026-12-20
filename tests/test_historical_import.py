"""Offline historical-import checks; all content is SYNTHETIC and no model is called."""
import json,tempfile,unittest
from pathlib import Path
import historical_import as hi
import shared_intelligence as si
import source_locations as sl
import test_shared_intelligence as shared_fixture

class HistoricalImportTest(unittest.TestCase):
 def setUp(self):
  fixture=shared_fixture.SharedTest('test_zero_framework_is_legal_and_immutable_projection_checked');fixture.setUp()
  self.item=fixture.item;wire=fixture.wire()
  self.record={**si.validate(wire,self.item),'schema_version':si.VERSION,'method_version':si.VERSION,'interface_version':si.VERSION,'status':'SUCCESS','user_confirmed':False,'source_id':self.item['source']['record_id'],'content_sha256':self.item['content']['sha256'],'source_revision':sl.revision(self.item),'wire_payload':wire,'model':'TEST_ONLY','effort':'medium'}
  self.temp=tempfile.TemporaryDirectory();base=Path(self.temp.name);self.src=base/'preview';self.dst=base/'canonical'
  for root in (self.src,self.dst):(root/'imports/test').mkdir(parents=True);(root/'insight-results').mkdir();(root/'imports/test/synthetic.json').write_text(json.dumps(self.item))
  self.name='deep-shared-TEST.json'.lower();self.write(self.record)
 def tearDown(self):self.temp.cleanup()
 def write(self,record):(self.src/'insight-results'/self.name).write_text(json.dumps(record,ensure_ascii=False))
 def test_copies_bytes_once_with_ledger_and_never_saves(self):
  first=hi.apply(self.src,self.dst,[self.name],'HISTORICAL_UNREVIEWED','TEST_ONLY agent')
  self.assertEqual(first[0]['state'],'READY');self.assertEqual((self.dst/'insight-results'/self.name).read_bytes(),(self.src/'insight-results'/self.name).read_bytes())
  again=hi.apply(self.src,self.dst,[self.name],'HISTORICAL_UNREVIEWED','TEST_ONLY agent')
  self.assertEqual(again[0]['state'],'ALREADY_PRESENT');rows=hi.ledger(self.dst);self.assertEqual(len(rows),1)
  entry=next(iter(rows.values()));self.assertFalse(entry['user_reviewed']);self.assertFalse(entry['saved_to_my_insights']);self.assertFalse(entry['model_called'])
  self.assertFalse((self.dst/'workspace/saved-analyses').exists())
 def test_refuses_rebinding_tampering_overwrite_and_unsuccessful_records(self):
  changed={**self.item,'title':'TEST_ONLY newer revision'};(self.dst/'imports/test/synthetic.json').write_text(json.dumps(changed))
  with self.assertRaisesRegex(ValueError,'not rebinding'):hi.check(self.src,self.dst,self.name)
  (self.dst/'imports/test/synthetic.json').write_text(json.dumps(self.item))
  self.write({**self.record,'text':'TEST_ONLY tampered projection'})
  with self.assertRaises(ValueError):hi.check(self.src,self.dst,self.name)
  self.write({**self.record,'status':'FAILED'})
  with self.assertRaises(ValueError):hi.check(self.src,self.dst,self.name)
  self.write(self.record);(self.dst/'insight-results'/self.name).write_text('{"different":true}')
  with self.assertRaisesRegex(ValueError,'already exists'):hi.apply(self.src,self.dst,[self.name],'HISTORICAL_UNREVIEWED','TEST_ONLY agent')
  self.assertEqual(hi.ledger(self.dst),{})
if __name__=='__main__':unittest.main()
