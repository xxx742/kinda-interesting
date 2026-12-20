"""Focused synthetic regression checks; no inference, network or private writes."""
import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import source_locations as sl
from test_shared_intelligence import SharedTest

class ReaderPerformanceTest(unittest.TestCase):
 def test_project_does_not_copy_unrelated_reader_analyses(self):
  from candidate_reading import project
  class Unrelated:
   def __deepcopy__(self,memo):raise AssertionError('Unrelated Reader analyses must not be recursively copied')
  item={'candidates':[{'id':'source'}],'_producer_candidates':{'present':False},'_analyses':[Unrelated()]}
  original=item['candidates']
  out=project({'text':'TEST_ONLY legacy'},item,'TEST_ONLY')
  self.assertEqual(out['text'],'TEST_ONLY legacy');self.assertIs(item['candidates'],original)
 def test_search_reuses_existing_search_without_reader_or_jobs(self):
  import sys
  from server import Store
  fixture=SharedTest();fixture.setUp();item={**fixture.item,'title':'E227 TEST_ONLY','_key':'Test:synthetic','_revision':sl.revision(fixture.item)}
  before=copy.deepcopy(item)
  with tempfile.TemporaryDirectory() as root:
   store=Store.__new__(Store);store.root=Path(root)
   with patch.object(store,'view_items',return_value=([item],[],0)),patch.object(store,'snapshot',side_effect=AssertionError('Full app snapshot is not needed for search')),patch.object(store,'saved_analyses',return_value=[]),patch.object(store,'saved_frameworks',return_value=[]),patch('insight_view.model_config',return_value={'model':'TEST_ONLY','effort':'medium'}),patch('insight_view.media_for',side_effect=AssertionError('No article image parsing for text search')),patch('candidate_media.project',side_effect=AssertionError('No media projection for text search')),patch('candidate_provider.invoke',side_effect=AssertionError('No inference on search')):
    results=store.search('E227')
    self.assertEqual(len(results),1);self.assertEqual(results[0]['item_key'],item['_key'])
   for key in before:self.assertEqual(item[key],before[key])
 def test_search_corpus_is_cached_until_library_changes(self):
  import sys
  from server import Store
  fixture=SharedTest();fixture.setUp();item={**fixture.item,'title':'E227 TEST_ONLY','_key':'Test:synthetic','_revision':sl.revision(fixture.item)}
  with tempfile.TemporaryDirectory() as root:
   store=Store.__new__(Store);store.root=Path(root);(Path(root)/'imports').mkdir()
   with patch.object(store,'view_items',return_value=([item],[],0)) as views,patch.object(store,'saved_analyses',return_value=[]),patch.object(store,'saved_frameworks',return_value=[]),patch('insight_view.model_config',return_value={'model':'TEST_ONLY','effort':'medium'}):
    store.search('E227');store.search('TEST_ONLY')
    self.assertEqual(views.call_count,1)
    (Path(root)/'imports'/'new.json').write_text('{}')
    import os;st=(Path(root)/'imports').stat();os.utime(Path(root)/'imports',ns=(st.st_atime_ns,st.st_mtime_ns+10**9))
    store.search('E227')
    self.assertEqual(views.call_count,2)
 def test_failed_draft_listing_is_reused_and_retained(self):
  import insight_runtime as rt
  fixture=SharedTest();fixture.setUp();item=fixture.item
  record={'source_id':item['source']['record_id'],'source_revision':sl.revision(item),'status':'READ_ONLY_NOT_ADOPTED','text':'TEST_ONLY failed draft'}
  with tempfile.TemporaryDirectory() as root,patch('insight_runtime.load_failed_analysis_records',side_effect=AssertionError('Do not rescan per item')):
   rows=rt.available_analyses(item,root,records=[],failed_records=[record])
   self.assertEqual(len(rows),1);self.assertEqual(rows[0]['origin'],'failed-research-draft')
   self.assertEqual(rt.available_analyses({**item,'title':'changed'},root,records=[],failed_records=[record]),[])

if __name__=='__main__':unittest.main()
