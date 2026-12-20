"""Synthetic fixtures for derived-state freshness and Saved transport sharing; no canonical data."""
import copy,json,os,tempfile,time,unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from unittest.mock import patch
import sys
import state_freshness as sf
from library_reading import share_snapshot_fields

NOW=datetime(2026,10,27,12,0,tzinfo=timezone.utc)
FAR=NOW+timedelta(days=30)

def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(value))
    st=path.stat();os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns))

class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
        write(self.root/'imports/wechat/a.json',{'title':'A'});write(self.root/'workspace/settings.json',{'x':1})
        self.cache=sf.Cache();self.builds=0
    def tearDown(self):self.tmp.cleanup()
    def make(self):
        self.builds+=1
        rows=[json.loads(p.read_text()) for p in sorted((self.root/'imports/wechat').glob('*.json'))]
        settings=json.loads((self.root/'workspace/settings.json').read_text())
        return {'items':rows,'settings':settings},[]
    def fresh(self,key=('k',),now=NOW):
        entry=self.cache.get(self.root,list(key),now)
        if entry:return entry,'hit'
        time.sleep(0.002)
        return self.cache.build(self.root,list(key),self.make,lambda _:FAR),'miss'
    def test_recording_is_scoped_to_the_build(self):
        with sf.recording() as reads:(self.root/'workspace/settings.json').read_text();list((self.root/'imports').iterdir())
        (self.root/'imports/wechat/a.json').read_text()
        self.assertIn(str(self.root/'workspace/settings.json'),reads[0]);self.assertIn(str(self.root/'imports'),reads[1])
        self.assertNotIn(str(self.root/'imports/wechat/a.json'),reads[0])
    def test_unchanged_inputs_reuse_the_exact_body(self):
        first,_=self.fresh();second,state=self.fresh()
        self.assertEqual(state,'hit');self.assertEqual(self.builds,1);self.assertEqual(first['body'],second['body'])
    def test_modified_added_and_removed_inputs_rebuild(self):
        self.fresh();time.sleep(0.002)
        write(self.root/'imports/wechat/a.json',{'title':'A changed'});entry,state=self.fresh()
        self.assertEqual(state,'miss');self.assertIn(b'A changed',entry['body'])
        time.sleep(0.002);write(self.root/'imports/wechat/b.json',{'title':'B'});entry,state=self.fresh()
        self.assertEqual(state,'miss');self.assertIn(b'"B"',entry['body'])
        time.sleep(0.002);(self.root/'imports/wechat/b.json').unlink();entry,state=self.fresh()
        self.assertEqual(state,'miss');self.assertNotIn(b'"B"',entry['body'])
        time.sleep(0.002);write(self.root/'workspace/settings.json',{'x':2});entry,state=self.fresh()
        self.assertEqual(state,'miss');self.assertIn(b'"x": 2',entry['body'])
    def test_same_size_rewrite_with_preserved_mtime_rebuilds(self):
        self.fresh();p=self.root/'imports/wechat/a.json';st=p.stat();time.sleep(0.002)
        p.write_text(json.dumps({'title':'Z'}));os.utime(p,ns=(st.st_atime_ns,st.st_mtime_ns))
        entry,state=self.fresh();self.assertEqual(state,'miss');self.assertIn(b'"Z"',entry['body'])
    def test_memory_key_and_clock_window_expire_entry(self):
        self.fresh();self.assertEqual(self.fresh(key=('other',))[1],'miss')
        self.assertEqual(self.fresh(key=('other',),now=FAR)[1],'miss')
    def test_write_during_build_is_not_cached(self):
        def racing():
            value=self.make();write(self.root/'imports/wechat/a.json',{'title':'late'});return value
        self.cache.build(self.root,['k'],racing,lambda _:FAR)
        self.assertIsNone(self.cache.get(self.root,['k'],NOW))
    def test_etag_names_the_body(self):
        entry,_=self.fresh();self.assertEqual(entry['etag'],'"'+__import__('hashlib').sha256(entry['body']).hexdigest()[:32]+'"')
    def test_valid_until_uses_nearest_window_edge_or_local_midnight(self):
        window=timedelta(hours=48)
        from zoneinfo import ZoneInfo
        from podcast_policy import local_timezone_name
        zone=ZoneInfo(local_timezone_name())
        following=NOW.astimezone(zone).date()+timedelta(days=1)
        midnight=datetime.combine(following,datetime.min.time(),zone).astimezone(timezone.utc)
        self.assertEqual(sf.valid_until([],window,NOW),midnight)
        self.assertEqual(sf.valid_until([NOW-timedelta(hours=47)],window,NOW),NOW+timedelta(hours=1))
        self.assertEqual(sf.valid_until([NOW+timedelta(minutes=5),None],window,NOW),NOW+timedelta(minutes=5))
        self.assertEqual(sf.valid_until([NOW-timedelta(days=9)],window,NOW),midnight)

class StoreLibraryStateTests(unittest.TestCase):
    def test_events_saved_records_and_refresh_progress_invalidate(self):
        from server import Store
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve();write(root/'workspace/saved-analyses/a.json',{'n':1})
            store=Store.__new__(Store);store.root=root;store.events=[];store.recovery=[];store.library_cache=sf.Cache()
            store.refresh=type('R',(),{'active':None})();calls=[]
            def snapshot(library=False):
                calls.append(1);rows=[json.loads(p.read_text()) for p in sorted((root/'workspace/saved-analyses').glob('*.json'))]
                return {'items':[{'source':{'published_at':'2026-01-01T00:00:00Z'}}],'saved':rows,'events':len(store.events),'refresh':store.refresh.active}
            with patch.object(store,'snapshot',side_effect=snapshot):
                time.sleep(0.002);first,state=store.library_state('t');self.assertEqual(state,'miss')
                self.assertEqual(store.library_state('t')[1],'hit')
                store.events.append({'version':1});self.assertEqual(store.library_state('t')[1],'miss');self.assertEqual(store.library_state('t')[1],'hit')
                time.sleep(0.002);write(root/'workspace/saved-analyses/b.json',{'n':2});entry,state=store.library_state('t')
                self.assertEqual(state,'miss');self.assertIn(b'"n": 2',entry['body'])
                store.refresh.active={'status':'RUNNING','stage':'rss'};entry,state=store.library_state('t');self.assertEqual(state,'miss');self.assertIn(b'RUNNING',entry['body'])
                store.refresh.active['stage']='quick';entry,state=store.library_state('t');self.assertEqual(state,'miss');self.assertIn(b'quick',entry['body'])
                self.assertEqual(json.loads(entry['body'])['csrf'],'t')

class SnapshotSharingTests(unittest.TestCase):
    item={'_key':'s:1','_revision':'current','content':{'text':'正文','sha256':'h'},'evidence':[{'id':'p1','quote':'q'}],'transcript':{'segments':[{'id':'s1','text':'t'}]}}
    def row(self,**snap):
        base={'revision':'historical','title':'历史标题','content':copy.deepcopy(self.item['content']),'evidence':copy.deepcopy(self.item['evidence']),'transcript':copy.deepcopy(self.item['transcript'])}
        return {'item':'s:1','analysis':{'analysis_id':'a'},'source_snapshot':{**base,**snap}}
    def test_exactly_equal_fields_are_shared_and_history_kept(self):
        row=self.row();before=copy.deepcopy(row);out=share_snapshot_fields(row,self.item)
        self.assertEqual(row,before)
        self.assertEqual(out['source_snapshot']['_shared_with_item'],['content','evidence','transcript'])
        self.assertEqual(out['source_snapshot']['revision'],'historical');self.assertEqual(out['source_snapshot']['title'],'历史标题')
        self.assertNotIn('content',out['source_snapshot'])
    def test_different_historical_content_is_never_replaced(self):
        out=share_snapshot_fields(self.row(content={'text':'旧正文','sha256':'old'}),self.item)
        self.assertEqual(out['source_snapshot']['content'],{'text':'旧正文','sha256':'old'})
        self.assertEqual(out['source_snapshot']['_shared_with_item'],['evidence','transcript'])
    def test_type_differences_that_python_treats_equal_are_kept(self):
        item={**self.item,'evidence':[{'id':'p1','flag':1}]}
        out=share_snapshot_fields(self.row(evidence=[{'id':'p1','flag':True}]),item)
        self.assertEqual(out['source_snapshot']['evidence'],[{'id':'p1','flag':True}])
    def test_missing_item_or_field_keeps_snapshot(self):
        row=self.row();self.assertIs(share_snapshot_fields(row,None),row)
        item={k:v for k,v in self.item.items() if k!='transcript'}
        self.assertIn('transcript',share_snapshot_fields(row,item)['source_snapshot'])

if __name__=='__main__':unittest.main()
