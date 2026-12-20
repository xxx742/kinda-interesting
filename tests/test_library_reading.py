"""Synthetic transport/cache fixtures; not accepted user knowledge."""
import copy,tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
import sys
from library_reading import item_summary
import candidate_reading as cr
class LazyReadingTests(unittest.TestCase):
 def setUp(self):cr._READ_CACHE.clear()
 def test_summary_preserves_identity_without_replacing_canonical_body(self):
  i={'title':'TEST_ONLY','kind':'article','source':{'name':'TEST_ONLY'},'_key':'test:1','_revision':'r','content':{'text':'长正文'*1000,'sha256':'immutable'},'evidence':[{'id':'p1'}],'_analyses':[{'analysis_id':'a','methods':[{'name':'full framework'}],'text':'summary','status':'SUCCESS'}]};old=copy.deepcopy(i);out=item_summary(i)
  self.assertEqual(i,old);self.assertTrue(out['_reader_summary']);self.assertEqual(out['content']['sha256'],'immutable');self.assertLess(len(out['content']['text']),len(i['content']['text']));self.assertNotIn('methods',out['_analyses'][0]);self.assertEqual(out['_revision'],'r')
 def test_projection_cache_invalidates_content_and_reviews_and_isolated_return(self):
  item={'kind':'article','content':{'text':'TEST_ONLY'},'candidates':[]};a={'analysis_id':'test','text':'original'}
  with tempfile.TemporaryDirectory() as root,patch.object(cr,'project',side_effect=lambda a,i,r:{'text':a['text'],'nested':[]}) as fn:
   x=cr.cached_project(a,item,root);x['nested'].append('do not leak');y=cr.cached_project(a,item,root);self.assertEqual(fn.call_count,1);self.assertEqual(y['nested'],[])
   cr.cached_project({**a,'text':'changed'},item,root);self.assertEqual(fn.call_count,2)
   cr.cached_project(a,{**item,'content':{'text':'changed source'}},root);self.assertEqual(fn.call_count,3)
   p=Path(root)/'candidate'/cr.ROUND/'reviews/test.json';p.parent.mkdir(parents=True);p.write_text('{}');cr.cached_project(a,item,root);self.assertEqual(fn.call_count,4)
 def test_product_review_update_invalidates_cache(self):
  with tempfile.TemporaryDirectory() as root,patch.object(cr,'project',return_value={'text':'TEST_ONLY'}) as fn:
   a={'analysis_id':'test'};item={'content':{'text':'TEST_ONLY'}};cr.cached_project(a,item,root)
   p=Path(root)/'candidate'/cr.ci.ROUND/'product-review.json';p.parent.mkdir(parents=True);p.write_text('{}');cr.cached_project(a,item,root);self.assertEqual(fn.call_count,2)

class TargetedReaderTests(unittest.TestCase):
 def test_targeted_import_does_not_validate_unopened_items(self):
  import sys
  from server import Store
  with tempfile.TemporaryDirectory() as root:
   store=Store.__new__(Store);store.root=Path(root);store._import_cache={}
   folder=store.root/'imports/wechat';folder.mkdir(parents=True)
   for name in ('one','unopened'):(folder/(name+'--test.json')).write_text('{}')
   source={'id':'one','kind':'article','source':{'system':'Synthetic','name':'TEST_ONLY','captured_at':'2026-01-01T00:00:00Z','published_at':'2026-01-01T00:00:00Z','record_id':'one'},'content':{'text':'TEST_ONLY','sha256':'test'}}
   def load(p):
    if p.name.startswith('unopened'):raise AssertionError('No unopened Reader validation')
    return copy.deepcopy(source)
   with patch.object(store,'load_import',side_effect=load) as loader:
    items,_,_=store.imports({'Synthetic:one'});self.assertEqual([i['_key'] for i in items],['Synthetic:one']);self.assertEqual(loader.call_count,1)
 def test_reader_rejects_changed_revision(self):
  from server import Store,Conflict
  store=Store.__new__(Store)
  with patch.object(store,'view_items',return_value=([{'_key':'Synthetic:one','_revision':'new'}],[],0)):
   with self.assertRaises(Conflict):store.reader({'item':'Synthetic:one','revision':'old'})
 def test_invalid_reader_identity_never_reaches_filesystem(self):
  from server import Store
  store=Store.__new__(Store)
  with patch.object(store,'view_items',side_effect=AssertionError('No filesystem access')):
   with self.assertRaises(ValueError):store.reader({'item':'../../private'})

class PresentationScopeTests(unittest.TestCase):
 def test_podcast_cover_does_not_enumerate_wechat_xml(self):
  import candidate_media
  with tempfile.TemporaryDirectory() as root,patch('candidate_media.manifest',return_value={}),patch('candidate_media.channel_logos',side_effect=AssertionError('No unrelated RSS traversal')),patch('podcast_reading.artwork',return_value=None):
   item={'kind':'episode','source':{'system':'PublisherRSS','name':'TEST_ONLY','record_id':'test'},'content':{'text':'TEST_ONLY','sha256':'test'}}
   self.assertEqual(candidate_media.rows(item,root),[])
