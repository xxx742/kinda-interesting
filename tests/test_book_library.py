"""Synthetic view-policy tests; not EPUB parser or user-acceptance claims."""
import copy,unittest
from datetime import datetime,timezone
from content_search import search
from daily_brief import build

def chapter(key,title,body):
 return {'_key':'book:'+key,'_revision':'rev-'+key,'id':key,'kind':'book','title':'Synthetic book — '+title,'source':{'name':'Author','system':'book','record_id':'book:'+key,'published_at':None},'content':{'text':body,'sha256':'synthetic'},'evidence':[{'id':'p'+key,'kind':'text','locator':{'start':0,'end':len(body)}}],'book':{'edition_sha256':'edition1','chapter_title':title},'_discovery_hidden':True,'_library_visible':True}
class BookLibraryTest(unittest.TestCase):
 def setUp(self):self.items=[chapter('one','CHAPTER I','productivity first'),chapter('two','CHAPTER II','productivity second')]
 def test_one_edition_with_distinct_chapter_evidence(self):
  before=copy.deepcopy(self.items);r=search({'items':self.items},'productivity');self.assertEqual(len(r),1);self.assertEqual({h['chapter_item'] for h in r[0]['hits']},{'book:one','book:two'});self.assertEqual(r[0]['title'],'Synthetic book');self.assertEqual(before,self.items)
 def test_book_kind_metadata_and_explicit_missing_date(self):
  self.assertEqual(len(search({'items':self.items},'EPUB',{'kind':'book'})),1)
  self.assertEqual(search({'items':self.items},'productivity',{'from':'2020-01-01'}),[])
 def test_archived_nonbook_stays_hidden(self):
  a=copy.deepcopy(self.items[0]);a['kind']='article';a['_key']='article:one'
  self.assertEqual(search({'items':[a]},'productivity'),[])
 def test_book_never_daily_even_if_recent_and_visibility_flag_lost(self):
  now=datetime.now(timezone.utc)
  for i in self.items:i.update(_discovery_hidden=False);i['source']['published_at']=now.isoformat()
  out=build(self.items,{'schema_version':'daily-brief-v1','generated_at':now.isoformat(),'inputs':[],'picks':[]},now=now)
  self.assertEqual(out['picks'],[])
if __name__=='__main__':unittest.main()
