"""Operational behavior on isolated copies of real stored sources. Model outputs mocked."""
from paths import FIXTURES_ROOT
import copy, datetime as dt, json, sys, tempfile, threading, unittest, subprocess
from pathlib import Path
from unittest.mock import patch
import refresh
from insight_runtime import record_path
from server import Store
from wechat_acquisition import atomic_json,export_items

class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve()
        self.item=json.loads(((FIXTURES_ROOT / 'wechat_item_synthetic.json')).read_text())
        self.item['source']['published_at']=refresh.now()
        export_items([self.item],self.root)
        self.store=Store(self.root);self.manager=self.store.refresh
        self.config=patch('refresh.model_config',return_value={'model':'mock','effort':'medium'});self.config.start()
        self.quick=patch('refresh.quick_batch',side_effect=self.mock_quick);self.q=self.quick.start()
        self.editor=patch('refresh.editorial.generate',side_effect=self.mock_editor);self.e=self.editor.start()
        self.acquire=patch.object(self.manager,'_acquire',return_value=[{'name':'test source','status':'SUCCESS'}]);self.acquire.start()
    def tearDown(self):
        if self.manager.thread:self.manager.thread.join(5)
        patch.stopall();self.store.close();self.tmp.cleanup()
    def mock_quick(self,items,config,run,data=None):
        Path(run).mkdir(parents=True)
        for i in items:atomic_json(record_path(i,config,data),{'status':'SUCCESS','evidence':i['evidence'],'quick_insight':'MOCK OUTPUT','priority':'READ'},self.root)
    def mock_editor(self,items,config,data=None,force=False,run_dir=None):
        Path(run_dir).mkdir(parents=True)
        row={'generated_at':refresh.now(),'input_key':refresh.editorial.input_key(refresh.editorial.payload(items)),'inputs':refresh.editorial.payload(items),'picks':[],'status':'CANDIDATE','schema_version':refresh.editorial.VERSION,**config}
        atomic_json(self.root/'editorial/batches'/(str(len(list((self.root/'editorial/batches').glob('*.json'))))+'.json'),row,self.root)
        return row
    def run_refresh(self,**kw):
        self.manager.start(**kw);self.manager.thread.join(5)
        self.assertFalse(self.manager.thread.is_alive());return self.manager.status()['latest']
    def test_new_and_duplicate_refresh_no_duplicate_model_calls(self):
        first=self.run_refresh();self.assertEqual(first['quick_created'],1);self.assertEqual(first['status'],'SUCCESS')
        self.run_refresh();self.assertEqual(self.q.call_count,1);self.assertEqual(self.e.call_count,1)
        self.assertIsNotNone(self.manager.status()['last_successful_at'])
    def test_one_new_item_persists_with_stable_original_id_and_dates(self):
        self.run_refresh();new=copy.deepcopy(self.item);new['id']+='-new';new['source']['record_id']+='-new'
        def acquire(token):export_items([new,new],self.root);return [{'name':'test','status':'SUCCESS'}]
        self.manager._acquire=acquire;r=self.run_refresh();self.assertEqual(r['new_items'],1);self.assertEqual(r['quick_created'],1)
        rows,_,_=self.store.imports();self.assertEqual(len(rows),2);self.assertEqual(next(i for i in rows if i['id']==new['id'])['source'],new['source'])
    def test_reader_v4_quick_is_not_a_screening_but_a_preview_or_screen_style_quick_is(self):
        from insight_view import add_context as real
        def plan(**extra):
            def ctx(items,root):
                out=real(items,root)
                for i in out:i.pop('_preview',None);i.pop('_reader_quick',None);i.update(_quick_source_stale=False,**extra)
                return out
            with patch('insight_view.add_context',ctx),patch('daily_brief.admission',return_value=None),patch('refresh.editorial.quick_error',return_value=None):
                self.manager.active={'id':'plan-test','status':'RUNNING','started_at':refresh.now()};self.manager._brief_plan(self.store.imports()[0]);return self.manager.active['tasks']
        v4={'status':'SUCCESS','method_version':'daily-brief-reader-v4','reasoning':['x']}
        t=plan(_quick=v4)[0];self.assertEqual((t['stage'],t['status']),('SCREEN','PENDING'));self.assertNotIn('reused',t)
        t=plan(_quick={**v4,'method_version':'daily-brief-screen-v1'})[0];self.assertEqual((t['status'],t.get('reused')),('DONE',True))
        t=plan(_quick=v4,_preview={'status':'SUCCESS'})[0];self.assertEqual((t['status'],t.get('reused')),('DONE',True))
    def test_source_partial_failure_keeps_other_work(self):
        self.manager._acquire=lambda token:[{'name':'source','status':'AUTH_REQUIRED'},{'name':'podcast','status':'SUCCESS'}]
        r=self.run_refresh();self.assertEqual(r['status'],'PARTIAL');self.assertEqual(r['quick_created'],1);self.assertEqual(len(self.store.imports()[0]),1)
    def test_model_failure_requires_explicit_bounded_retry(self):
        self.q.side_effect=RuntimeError('mock failure')
        self.assertEqual(self.run_refresh()['status'],'PARTIAL');self.run_refresh();self.assertEqual(self.q.call_count,1)
        self.run_refresh(retry_failed=True);self.run_refresh(retry_failed=True);self.assertEqual(self.q.call_count,2);self.assertEqual(self.e.call_count,0)
    def test_interrupted_reservation_does_not_repeat_call_on_restart(self):
        cfg=refresh.model_config();identity=record_path(self.item,cfg,self.root).stem
        atomic_json(self.manager.folder/'interrupted'/'1.json',{'id':'interrupted','started_at':refresh.now(),'status':'RUNNING','model_calls':[{'identity':identity,'run':'reserved','state':'RESERVED'}]},self.root)
        self.assertEqual(self.manager.status()['latest']['status'],'INTERRUPTED')
        self.run_refresh();self.q.assert_not_called();self.run_refresh(retry_failed=True);self.assertEqual(self.q.call_count,1)
    def test_hard_process_exit_releases_owner_and_restart_does_not_repeat(self):
        self.store.close()
        script="""
import os,sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / 'app'))
import refresh
from server import Store
refresh.model_config=lambda:{'model':'mock','effort':'medium'}
s=Store(sys.argv[1]);s.refresh._acquire=lambda token:[]
refresh.quick_batch=lambda *a,**kw:os._exit(17)
s.refresh.start();s.refresh.thread.join(5)
os._exit(18)
"""
        result=subprocess.run([sys.executable,'-c',script,str(self.root)],capture_output=True,timeout=10)
        self.assertEqual(result.returncode,17,result.stderr.decode())
        self.store=Store(self.root);self.manager=self.store.refresh
        self.manager._acquire=lambda token:[]
        self.assertEqual(self.manager.status()['latest']['status'],'INTERRUPTED')
        self.run_refresh();self.q.assert_not_called()
        self.run_refresh(retry_failed=True);self.assertEqual(self.q.call_count,1)
    def test_editorial_failure_preserves_history_and_does_not_backfill(self):
        self.run_refresh();old=list((self.root/'editorial/batches').glob('*.json'))[0];before=old.read_bytes()
        self.e.side_effect=RuntimeError('mock editorial failure')
        r=self.run_refresh(curate=True);self.assertEqual(r['status'],'PARTIAL');self.assertEqual(old.read_bytes(),before)
        self.assertIsNotNone(refresh.editorial.current([],data=self.root))
    def test_concurrent_refresh_refused_and_store_remains_usable(self):
        gate=threading.Event();self.manager._acquire=lambda token:(gate.wait(2) or [])
        self.manager.start()
        try:
            with self.assertRaises(refresh.RefreshBusy):self.manager.start()
            self.assertEqual(len(self.store.snapshot()['items']),1)
        finally:gate.set();self.manager.thread.join(5)
    def test_no_published_at_never_used_as_current_editorial(self):
        self.item['source']['published_at']=None;self.item['source']['captured_at']=refresh.now();export_items([self.item],self.root)
        r=self.run_refresh();self.assertEqual(r['editorial_inputs'],0);self.e.assert_not_called()
    def test_expired_snapshot_refresh_creates_new_snapshot(self):
        self.run_refresh();p=next((self.root/'editorial/batches').glob('*.json'));row=json.loads(p.read_text());row['generated_at']=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=49)).isoformat();p.write_text(json.dumps(row))
        self.run_refresh();self.assertEqual(self.e.call_count,2);self.assertEqual(len(list((self.root/'editorial/batches').glob('*.json'))),2)

if __name__=='__main__':unittest.main()
