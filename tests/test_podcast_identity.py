"""Synthetic display rules; no stored identity/evidence mutation."""
import copy,unittest,json,tempfile,hashlib
from pathlib import Path
from podcast_reading import show_label,artwork
from content_search import search
class IdentityTest(unittest.TestCase):
 def item(self,system,name,id,show=None):
  return {'_key':system+':'+id,'id':id,'kind':'episode','title':'E227 synthetic','source':{'system':system,'name':name,'record_id':id,'published_at':None},'podcast':{'show_name':show} if show else {},'evidence':[],'content':{'text':'','sha256':'test'}}
 def test_same_episode_number_stays_distinct_and_filter_uses_show(self):
  a=self.item('Xiaoyuzhou','小宇宙','one','知行小酒馆');b=self.item('PublisherRSS','硅谷101','two');snapshot={'items':[a,b]};before=copy.deepcopy(snapshot);rows=search(snapshot,'E227');self.assertEqual(len(rows),2);self.assertEqual({r['source_label'] for r in rows},{'知行小酒馆','硅谷101'});self.assertEqual(len(search(snapshot,'E227',{'source':'知行小酒馆'})),1);self.assertEqual(snapshot,before)
 def test_unknown_show_is_explicit_not_inferred(self):
  self.assertEqual(show_label(self.item('Xiaoyuzhou','小宇宙','one')),'节目名未核实 · 小宇宙')
 def test_artwork_requires_matching_snapshot_identity_and_hash(self):
  i=self.item('Xiaoyuzhou','小宇宙','one','知行小酒馆')
  with tempfile.TemporaryDirectory() as d:
   raw=('<script id="__NEXT_DATA__">'+json.dumps({'props':{'pageProps':{'episode':{'eid':'one','podcast':{'title':'知行小酒馆','image':{'picUrl':'https://example.org/art.jpg'}}}}}})+'</script>').encode();p=Path(d)/'page.html';p.write_bytes(raw);i['podcast']['metadata_provenance']={'snapshot_path':'page.html','snapshot_sha256':hashlib.sha256(raw).hexdigest()};self.assertEqual(artwork(i,d),'https://example.org/art.jpg');p.write_bytes(b'changed');self.assertIsNone(artwork(i,d))
class SnapshotPresentationTest(unittest.TestCase):
 def test_snapshot_projection_is_pure_and_does_not_guess_artwork(self):
  from podcast_reading import presentation
  old={'kind':'episode','title':'old','source':{'name':'小宇宙','system':'Xiaoyuzhou'},'podcast':{},'content':{'text':'old'}}
  before=copy.deepcopy(old)
  with tempfile.TemporaryDirectory() as d:
   result=presentation(old,d)
  self.assertEqual(old,before);self.assertIsNone(result['_podcast_artwork']);self.assertEqual(result['_source_label'],'节目名未核实 · 小宇宙')
  self.assertEqual(result['_paragraphs'],[])
 def test_publisher_snapshot_uses_its_own_cover(self):
  from podcast_reading import presentation
  old={'kind':'episode','title':'old','source':{'name':'Old show','system':'PublisherRSS'},'podcast':{'cover_url':'https://example.org/old.jpg'},'content':{'text':'old'}}
  with tempfile.TemporaryDirectory() as d:result=presentation(old,d)
  self.assertEqual(result['_source_label'],'Old show');self.assertEqual(result['_podcast_artwork'],'https://example.org/old.jpg')
if __name__=='__main__':unittest.main()
