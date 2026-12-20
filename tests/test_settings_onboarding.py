"""Focused SYNTHETIC Settings policy tests. No live requests or AI."""
import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import reader_settings as settings
import sys
import publisher_sync as rss
class SettingsOnboarding(unittest.TestCase):
 def test_remove_default_keeps_tombstone_and_readd_restores(self):
  with tempfile.TemporaryDirectory() as tmp:
   row=next(s for s in settings.sources(tmp) if s['name']=='面基');settings.save(tmp,{'action':'remove','id':row['id']});self.assertFalse(any(s['id']==row['id'] for s in settings.sources(tmp)));self.assertTrue(next(s for s in settings.sources(tmp,True) if s['id']==row['id'])['removed'])
   settings.save(tmp,row);self.assertTrue(next(s for s in settings.sources(tmp) if s['id']==row['id'])['enabled'])
 def test_canonical_show_deduplicates_different_feed_urls(self):
  with tempfile.TemporaryDirectory() as tmp:
   row={'kind':'podcast','name':'SYNTHETIC','url':'https://example.com/rss','podcast_id':'a'*24};settings.save(tmp,row)
   with self.assertRaises(ValueError):settings.save(tmp,{**row,'url':'https://other.example.com/rss'})
   saved=next(s for s in settings.sources(tmp) if s['name']=='SYNTHETIC');settings.save(tmp,{**saved,'enabled':False});self.assertFalse(next(s for s in settings.sources(tmp) if s['name']=='SYNTHETIC')['enabled'])
 def test_verify_actual_xml_parent_identity_not_just_http(self):
  xml=b'<rss><channel><title>SYNTHETIC</title><link>https://www.xiaoyuzhoufm.com/podcast/aaaaaaaaaaaaaaaaaaaaaaaa</link></channel></rss>'
  with tempfile.TemporaryDirectory() as tmp,patch.object(rss,'fetch_feed',return_value=xml):
   row={'kind':'podcast','name':'SYNTHETIC','url':'https://example.com/rss','podcast_id':'a'*24};self.assertEqual(settings.validate(tmp,row)['podcast_id'],'a'*24)
   with self.assertRaises(ValueError):settings.validate(tmp,{**row,'podcast_id':'b'*24})
  with self.assertRaises(ValueError):rss.parse_channel(b'<html>HTTP 200 challenge</html>')
 def test_disabled_sources_are_not_captured(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(rss,'fetch_feed') as fetch:
   for row in settings.sources(tmp):
    if row['kind']=='podcast':settings.save(tmp,{'action':'remove','id':row['id']})
   self.assertEqual(rss.capture(root=Path(tmp)),[]);fetch.assert_not_called()

class SourceVisibility(unittest.TestCase):
 def test_archive_identity_alias_collision_and_restore_preserve_sources(self):
  import copy
  with tempfile.TemporaryDirectory() as tmp:
   row=next(r for r in settings.sources(tmp) if r['name']=='面基')
   settings.save(tmp,{'action':'remove','id':row['id']})
   canonical={'_key':'SYNTHETIC:publisher','kind':'episode','source':{'name':'Historical label','url':'https://thatisbiz.fireside.fm/1'},'podcast':{'feed_url':row['url']},'_aliases':['SYNTHETIC:legacy']}
   legacy={'_key':'SYNTHETIC:legacy','kind':'episode','source':{'name':'面基','url':'https://example.com/old'}}
   other={'_key':'SYNTHETIC:other','kind':'episode','source':{'name':'面基','url':'https://example.com/other'},'podcast':{'feed_url':'https://other.example.com/rss'}}
   items=[canonical,legacy,other];before=copy.deepcopy(items);settings.project_visibility(items,tmp)
   self.assertTrue(items[0]['_discovery_hidden']);self.assertTrue(items[1]['_discovery_hidden']);self.assertFalse(items[2]['_discovery_hidden'])
   self.assertEqual([i['source'] for i in items],[i['source'] for i in before]);self.assertTrue(next(r for r in settings.view(tmp)['sources'] if r['id']==row['id'])['removed'])
   settings.save(tmp,{**row,'enabled':False});settings.project_visibility(items,tmp);self.assertTrue(all(not i['_discovery_hidden'] for i in items))
 def test_archived_search_is_hidden_and_saved_is_not_searched(self):
  from content_search import search
  item={'_key':'SYNTHETIC:archived','kind':'episode','title':'SYNTHETIC retained episode','source':{'name':'SYNTHETIC removed','published_at':'2026-10-22T00:00:00Z'},'content':{'text':'SYNTHETIC text'},'evidence':[],'_discovery_hidden':True}
  saved={'item':item['_key'],'source_snapshot':item,'analysis':{'analysis_id':'SYNTHETIC-analysis','text':'SYNTHETIC saved result'}}
  snapshot={'items':[item],'saved_analyses':[saved]}
  self.assertEqual(search(snapshot,'SYNTHETIC',{'scope':'all'}),[])
  self.assertEqual(search(snapshot,'SYNTHETIC',{'scope':'sources'}),[])
  self.assertEqual(search(snapshot,'SYNTHETIC',{'scope':'insights'}),[])  # 12-07 r5: saved analyses are no longer searched

class PodcastEvidencePreference(unittest.TestCase):
 def test_only_substantive_screened_podcast_gets_soft_preference(self):
  import copy,datetime
  from lean_editorial import picks,podcast_advantage
  now=datetime.datetime(2026,10,23,tzinfo=datetime.timezone.utc)
  source={'name':'SYNTHETIC show','published_at':'2026-10-22T00:00:00Z','record_id':'SYNTHETIC'}
  q={'status':'SUCCESS','method_version':'daily-brief-screen-v1','priority':'READ','editorial_priority':'HIGH','reading_depth':'QUICK','reason':'SYNTHETIC','attention_value':'SYNTHETIC value','evidence':[{'locator':{'start':0,'end':8}},{'locator':{'start':8,'end':16}}]}
  episode={'_key':'SYNTHETIC:podcast','kind':'episode','title':'如何评估AI工作流','source':source,'content':{'text':'SYNTHETIC AI如何降低成本。'*30},'_preview':q}
  article={**episode,'_key':'SYNTHETIC:article','kind':'article','source':{**source,'name':'SYNTHETIC article','published_at':'2026-10-22T23:00:00Z'}}
  self.assertTrue(podcast_advantage(episode));self.assertEqual(picks([article,episode],now)[0]['item_key'],episode['_key'])
  thin={**episode,'content':{'text':'SYNTHETIC very thin notes'}};self.assertFalse(podcast_advantage(thin))
  low={**episode,'_preview':{**q,'priority':'UNKNOWN','editorial_priority':'LOW'}};self.assertFalse(podcast_advantage(low))
  old={**episode,'source':{**source,'published_at':'2020-01-01T00:00:00Z'}};self.assertEqual(picks([old],now),[])
  self.assertEqual(picks([article,low],now),picks([article],now))
  self.assertEqual(picks([{**episode,'_discovery_hidden':True}],now),[])
  self.assertEqual([p['item_key'] for p in picks([{**episode,'podcast':{'duration':'00:01:00'}},article],now)],[p['item_key'] for p in picks([{**episode,'podcast':{'duration':'10:00:00'}},article],now)])
