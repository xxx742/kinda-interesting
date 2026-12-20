"""SYNTHETIC isolated processing acceptance; all inference/network replaced."""
from paths import FIXTURES_ROOT
import copy,datetime as dt,hashlib,json,os,subprocess,sys,tempfile,threading,unittest
from pathlib import Path
from unittest.mock import patch
from server import Store
from wechat_acquisition import export_items,atomic_json
from insight_runtime import record_path,brief_config,quick_batch
from daily_brief import build,published
import refresh

def fixture(rid,kind='article',age=0):
    text=('SYNTHETIC fixture material about costs and choices. '*28);h=hashlib.sha256(text.encode()).hexdigest();stamp=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=age)).isoformat()
    return {'schema_version':'1.0','id':rid,'kind':kind,'title':'SYNTHETIC 如何理解成本 '+rid,'source':{'system':'WeChatRSS' if kind=='article' else 'PublisherRSS','name':'SYNTHETIC show' if kind=='episode' else 'SYNTHETIC publisher','url':'https://example.com/'+rid,'published_at':stamp,'captured_at':stamp,'record_id':rid},'access':{'status':'partial','reason':'SYNTHETIC valid RSS text'},'content':{'text':text,'sha256':h},'evidence':[{'id':'p0','kind':'text','content_sha256':h,'locator':{'start':0,'end':len(text)}}],'recommendation':{'priority':'CANNOT_ASSESS','reasons':[],'evidence_ids':[],'method':'SYNTHETIC'},'processing':{'status':'pending','is_fixture':False,'limitations':['SYNTHETIC TEST ONLY; not accepted evidence']},**({'podcast':{'duration':'01:00:00','audio_url':'https://example.com/never-fetch.mp3'}} if kind=='episode' else {})}

class BriefTests(unittest.TestCase):
    def setUp(self):
        # These fixtures exercise the legacy wire format, model routing and batch sizes.
        patch('update_preset.UPDATE_PRESET', None).start()
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.store=Store(self.root);self.manager=self.store.refresh
        self.acquire=patch.object(self.manager,'_acquire',return_value=[]);self.acquire.start();self.provider=patch('candidate_provider.invoke',side_effect=self.fake);self.call=self.provider.start()
        patch.dict(os.environ, {'DEEPSEEK_API_KEY': 'fixture-test-placeholder'}).start()
        patch('model_routes.authorization', side_effect=lambda root, only: {model: {'ok': True} for model in only}).start()
        # A fresh root's default route must not depend on whether this machine happens to be logged in to Codex or Antigravity.
        patch('codex_backend.deep_capability', return_value={'can_invoke': False}).start();patch('agy_backend.capability', return_value={'available': False}).start()
        patch.object(refresh,'SCREEN_BATCH',3).start()  # these tests pin the batch mechanics at the pre-12-10 size; test_nov05_stabilization covers SCREEN_BATCH itself
    def tearDown(self):
        if self.manager.thread:self.manager.thread.join(5)
        patch.stopall();self.store.close();self.tmp.cleanup()
    def put(self,item):
        if item['kind']=='article':export_items([item],self.root)
        else:
            folder=self.root/'imports/podcast';folder.mkdir(parents=True,exist_ok=True);atomic_json(folder/(item['id']+'.json'),item,self.root)
    def fake(self,prompt,schema,c,run,**kw):
        Path(run).mkdir(parents=True);Path(run,'execution.json').write_text(json.dumps({'status':'RETURNED','requested':c,'returned_model':c['model'],'fixture':'SYNTHETIC mocked transport'}))
        self.assertNotIn('never-fetch.mp3',prompt)
        props=schema['properties']['results']['items']['properties']
        return {'results':[{'record_id':rid,'content_sha256':sha,'quick_insight':'SYNTHETIC source analysis explains a concrete choice and the evidence available.','priority':'READ','reason':'SYNTHETIC evidence-based fixture','evidence_ids':['p0'],'boundary':'SYNTHETIC not real model output','attention_value':'SYNTHETIC attention value','editorial_priority':'MEDIUM','reading_depth':'TRANSCRIBE_FIRST' if rid.startswith('PublisherRSS:') else 'DEEP',**({'learn':'当一个机制成立时，读者可以据此判断类似情境下的选择；SYNTHETIC 夹具，非模型输出。'} if 'learn' in props else {})} for rid,sha in zip(props['record_id']['enum'],props['content_sha256']['enum'])]}
    def run_job(self,**kw):
        self.manager.start(mode='brief',**kw);self.manager.thread.join(5);self.assertFalse(self.manager.thread.is_alive());return self.manager.status()['brief']
    def test_loop_publishes_article_and_metadata_only_podcast_without_archive(self):
        for i in (fixture('article'),fixture('podcast','episode'),fixture('old','article',5),fixture('pod-old','episode',22)):self.put(i)
        invalid=fixture('missing');invalid['source']['published_at']=None;self.put(invalid)
        with patch('podcast_jobs.start',side_effect=AssertionError('No ASR')):
            job=self.run_job()
        self.assertEqual(job['status'],'SUCCESS');self.assertEqual(job['counts']['done'],2);self.assertEqual(job['counts']['skipped'],3);self.assertEqual(self.call.call_count,1)
        snap=self.store.snapshot();self.assertEqual(snap['daily_brief']['mode'],'published_brief');self.assertEqual(len(snap['daily_brief']['picks']),2);self.assertTrue(snap['daily_brief']['recommendations_updated_at'])
        pod=next(i for i in snap['items'] if i['id']=='podcast');self.assertEqual(pod['_preview']['stage'],'METADATA_ONLY');self.assertEqual(pod['_screening']['reading_depth'],'TRANSCRIBE_FIRST')
        repeat=self.run_job();self.assertEqual(self.call.call_count,1);self.assertEqual(repeat['recommendations_recomputed'],0);self.assertEqual(repeat['recommendation_key'],job['recommendation_key'])
    def test_hand_imported_old_episode_competes_on_the_import_day_and_nothing_transcribes(self):
        # 12-07 r4: an item the user imported by hand counts as new on its import day; no pin, no label, no ASR.
        import user_imports
        for i in (fixture('imported','episode',40),fixture('untouched','episode',40),fixture('fresh','episode')):self.put(i)
        user_imports.record(self.root,'PublisherRSS:imported')
        with patch('podcast_jobs.start',side_effect=AssertionError('No ASR')):
            job=self.run_job()
        done={t['item'] for t in job['tasks'] if t['status']=='DONE'}
        self.assertIn('PublisherRSS:imported',done);self.assertIn('PublisherRSS:fresh',done);self.assertNotIn('PublisherRSS:untouched',done)
        snap=self.store.snapshot();self.assertIn('PublisherRSS:imported',snap['daily_brief']['item_keys']);self.assertNotIn('PublisherRSS:untouched',snap['daily_brief']['item_keys'])
        imported=next(i for i in snap['items'] if i['_key']=='PublisherRSS:imported');self.assertTrue(imported['source']['imported_at']);self.assertNotIn('pinned',imported)
    def test_hand_import_stops_counting_as_new_after_its_window_ages_out(self):
        import user_imports
        from daily_brief import admission
        self.put(fixture('imported','episode',40))
        user_imports.record(self.root,'PublisherRSS:imported',dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=25))
        item=next(i for i in self.store.imports()[0] if i['id']=='imported')
        self.assertEqual(admission(item),'PODCAST_ARCHIVE')
    def test_fifteen_new_items_only_screen_five_batches_and_explicit_quick_survives(self):
        for n in range(15):self.put(fixture('new'+str(n)))
        job=self.run_job()
        self.assertEqual(self.call.call_count,5)
        self.assertEqual({t['stage'] for t in job['tasks']},{'SCREEN'})
        self.assertEqual(len(job['tasks']),15)
        key=self.store.snapshot()['items'][0]['_key']
        self.manager.start(mode='quick',item=key);self.manager.thread.join(5)
        self.assertEqual(self.call.call_count,6)
        self.assertEqual(self.manager.records()[0]['tasks'][0]['stage'],'QUICK')

    def test_changed_source_version_only_new_call_no_overwrite(self):
        self.put(fixture('article'));self.run_job();files={p.name:p.read_bytes() for p in (self.root/'insight-results').glob('quick-*.json')}
        i=fixture('article');i['title']+=' revised title';i['source']['captured_at']=refresh.now();self.put(i)
        self.run_job();self.assertEqual(self.call.call_count,2);self.assertEqual(len(list((self.root/'insight-results').glob('quick-*.json'))),2)
        for name,raw in files.items():self.assertEqual((self.root/'insight-results'/name).read_bytes(),raw)
    def test_incomplete_and_auth_required_articles_are_not_analyzed(self):
        a=fixture('incomplete');a['processing']['limitations']+=['INCOMPLETE_CONTENT'];self.put(a)
        a=fixture('auth');a['access']['reason']='AUTH_REQUIRED';self.put(a)
        a=fixture('short');a['content']={'text':'Short only','sha256':hashlib.sha256(b'Short only').hexdigest()};a['evidence'][0].update(content_sha256=a['content']['sha256'],locator={'start':0,'end':10});self.put(a)
        job=self.run_job();self.call.assert_not_called();self.assertEqual(job['counts']['skipped'],3)
    def test_failed_batch_is_not_reissued_on_repeat_and_retry_is_capped(self):
        self.put(fixture('article'));self.call.side_effect=RuntimeError('SYNTHETIC transport error')
        first=self.run_job();self.assertEqual(first['counts']['failed'],1);self.assertEqual(first['status'],'PARTIAL')
        self.run_job();self.assertEqual(self.call.call_count,1)
        self.run_job(retry_failed=True);self.assertEqual(self.call.call_count,2)
        self.run_job(retry_failed=True);self.assertEqual(self.call.call_count,2)
    def test_partial_publication_is_visible_while_next_batch_runs_and_reload(self):
        for n in range(4):self.put(fixture('article'+str(n)))
        gate=threading.Event();entered=threading.Event();original=self.fake;count=0
        def slow(*args,**kw):
            nonlocal count
            count+=1
            if count==2:entered.set();gate.wait(3)
            return original(*args)
        self.call.side_effect=slow;self.manager.start(mode='brief');self.assertTrue(entered.wait(3))
        try:
            snapshot=self.store.snapshot();job=snapshot['refresh']['brief'];self.assertEqual(job['counts']['done'],3);self.assertEqual(job['counts']['running'],1);self.assertEqual(job['published_items'],3)
            self.assertTrue(self.manager.records()[0]['updated_at']);self.assertEqual(snapshot['daily_brief']['publication_job_id'],job['id'])
            with self.assertRaises(refresh.RefreshBusy):self.manager.start(mode='brief')
        finally:gate.set();self.manager.thread.join(5)
        self.store.close();self.store=Store(self.root);self.manager=self.store.refresh;self.assertEqual(self.manager.status()['brief']['counts']['done'],4)
    def test_hard_exit_resumes_only_unissued_work_not_reserved_request(self):
        for n in range(4):self.put(fixture('article'+str(n)))
        self.store.close()
        script="""import os,sys
from pathlib import Path
sys.path.insert(0, str(Path.cwd() / 'app'))
import refresh
from server import Store
import update_preset
update_preset.UPDATE_PRESET=None
refresh.SCREEN_BATCH=3
s=Store(sys.argv[1]);s.refresh._acquire=lambda token:[]
s.refresh.check_brief_models=lambda:None
import codex_backend,agy_backend
codex_backend.deep_capability=lambda *a:{'can_invoke':False};agy_backend.capability=lambda *a:{'available':False}
refresh.quick_batch=lambda *a,**kw:os._exit(17)
s.refresh.start(mode='brief');s.refresh.thread.join(5)
os._exit(18)
"""
        result=subprocess.run([sys.executable,'-c',script,str(self.root)],capture_output=True,timeout=8);self.assertEqual(result.returncode,17,result.stderr.decode())
        self.store=Store(self.root);self.manager=self.store.refresh;self.manager._acquire=lambda token:[]
        interrupted=self.manager.status()['brief'];self.assertEqual(interrupted['status'],'INTERRUPTED');self.assertEqual(interrupted['counts']['running'],0)
        done=self.run_job();self.assertEqual(done['id'],interrupted['id']);self.assertEqual(done['counts']['failed'],3);self.assertEqual(done['counts']['done'],1);self.assertEqual(self.call.call_count,1)

    def test_source_revision_change_invalidates_legacy_same_body_cache(self):
        from insight_view import model_config
        from daily_brief import instant
        item=fixture('article');self.put(item)
        original=self.store.imports()[0][0];cfg=model_config()
        q={'status':'SUCCESS','record_id':item['source']['record_id'],'content_sha256':item['content']['sha256'],'generated_at':refresh.now(),'quick_insight':'SYNTHETIC old Quick','priority':'READ','reason':'SYNTHETIC','evidence':item['evidence'],'coverage':'RSS_TEXT_ONLY','model':cfg['model'],'effort':cfg['effort']}
        atomic_json(record_path(original,cfg,self.root),q,self.root)
        self.run_job();self.call.assert_not_called()
        revised=copy.deepcopy(item);revised['title']+=' revised';revised['source']['captured_at']=refresh.now();self.put(revised)
        self.run_job();self.assertEqual(self.call.call_count,1)

    def test_same_guid_different_publishers_keep_distinct_publication_identity(self):
        a=fixture('pod-shared','episode');b=copy.deepcopy(a);b['id']='other-show';b['source']['name']='SYNTHETIC other show';self.put(a);self.put(b)
        job=self.run_job();self.assertEqual(job['status'],'SUCCESS');self.assertEqual(job['published_items'],2)
        self.assertEqual(len(self.store.snapshot()['daily_brief']['picks']),2)

    def test_successful_explicit_retry_restores_ready_and_retains_diagnostics(self):
        self.put(fixture('article'));self.call.side_effect=RuntimeError('SYNTHETIC failure');first=self.run_job();self.assertEqual(first['status'],'PARTIAL')
        self.call.side_effect=self.fake;last=self.run_job(retry_failed=True)
        self.assertEqual(last['id'],first['id']);self.assertEqual(last['status'],'SUCCESS');self.assertEqual(last['counts']['done'],1);self.assertEqual(last['counts']['failed'],0)
        self.assertTrue(last['failures'][0]['resolved_at']);self.assertEqual(self.call.call_count,2)

    def test_pause_across_freshness_boundary_does_not_analyze_expired_pending_items(self):
        self.put(fixture('article'));self.call.side_effect=RuntimeError('SYNTHETIC failure');self.run_job()
        future=dt.datetime.now(dt.timezone.utc)+dt.timedelta(days=3)
        self.call.side_effect=self.fake
        with patch('daily_brief.datetime') as clock:
            clock.now.return_value=future;clock.fromisoformat=dt.datetime.fromisoformat
            job=self.run_job(retry_failed=True)
        self.assertEqual(self.call.call_count,1);self.assertEqual(job['published_items'],0);self.assertEqual(job['counts']['skipped'],1)

    def test_wrong_revision_cache_never_promoted_or_reissued(self):
        self.put(fixture('article'));self.run_job();path=next((self.root/'insight-results').glob('quick-*.json'));q=json.loads(path.read_text());q['source_revision']='0'*64;path.write_text(json.dumps(q));raw=path.read_bytes()
        for other in (self.root/'insight-results').glob('quick-*.json'):
            r=json.loads(other.read_text());r['source_revision']='0'*64;other.write_text(json.dumps(r))
        raw=path.read_bytes()
        second=self.run_job();self.assertEqual(second['counts']['failed'],1);self.assertEqual(second['published_items'],0);self.assertEqual(self.call.call_count,1);self.assertEqual(path.read_bytes(),raw)
        self.run_job(retry_failed=True);self.assertEqual(self.call.call_count,1)

    def test_offline_reindex_reconciles_stale_legacy_cache_without_inference(self):
        from insight_view import model_config
        item=fixture('article');self.put(item);cfg=model_config();original=self.store.imports()[0][0]
        q={'status':'SUCCESS','record_id':item['source']['record_id'],'content_sha256':item['content']['sha256'],'generated_at':refresh.now(),'quick_insight':'SYNTHETIC old','priority':'READ','reason':'SYNTHETIC','evidence':item['evidence'],'coverage':'RSS_TEXT_ONLY','model':cfg['model'],'effort':cfg['effort']}
        atomic_json(record_path(original,cfg,self.root),q,self.root);first=self.run_job();self.call.assert_not_called();self.assertEqual(first['published_items'],1)
        changed=copy.deepcopy(item);changed['title']+=' revised';changed['source']['captured_at']=refresh.now();self.put(changed)
        self.manager.start(mode='reindex');self.manager.thread.join(5);brief=self.manager.status()['brief']
        self.assertEqual(brief['id'],first['id']);self.assertEqual(brief['counts']['pending'],1);self.assertEqual(brief['published_items'],0);self.assertEqual(brief['status'],'WAITING');self.call.assert_not_called()
        self.assertTrue(self.store.snapshot()['items'][0]['_quick_source_stale'])

class TieredTests(BriefTests):
    # Inherit the existing isolated Store/provider harness, not its old single-stage assertions.
    def test_short_complete_argument_is_eligible(self):
        from daily_brief import admission
        i=fixture('short-argument');text='SYNTHETIC complete short methodology argument. '*5
        i['content']={'text':text,'sha256':hashlib.sha256(text.encode()).hexdigest()};i['evidence'][0].update(content_sha256=i['content']['sha256'],locator={'start':0,'end':len(text)})
        self.assertIsNone(admission(i));self.put(i);j=self.run_job();self.assertEqual(j['counts']['failed'],0)
    def test_distributed_input_is_bounded_and_retains_end(self):
        from insight_runtime import bounded_paragraphs
        rows=[{'id':str(n),'text':str(n)+'x'*800} for n in range(50)]
        result=bounded_paragraphs(rows,3600)
        self.assertLessEqual(sum(len(p['text']) for p in result),3600);self.assertEqual(result[0]['id'],'0');self.assertEqual(result[-1]['id'],'49')
    def test_one_failed_screen_batch_does_not_block_other_content(self):
        for n in range(6):self.put(fixture('article'+str(n)))
        calls=0
        def provider(*args,**kw):
            nonlocal calls
            calls+=1
            if calls==1:raise RuntimeError('SYNTHETIC connection reset')
            return self.fake(*args)
        self.call.side_effect=provider;j=self.run_job()
        self.assertEqual(j['counts']['failed'],3);self.assertGreaterEqual(j['published_items'],3)
        snap=self.store.snapshot();self.assertTrue(snap['daily_brief']['picks']);self.assertTrue(any(i.get('_preview') for i in snap['items']))
        self.assertFalse(any(i.get('_preview') for i in snap['items'] if i['_key'] in {t['item'] for t in j['tasks'] if t['status']=='FAILED'}))
    def test_invalid_peer_does_not_discard_valid_screen_results(self):
        from insight_runtime import screen_config
        items=[fixture('a'),fixture('b')]
        for i in items:self.put(i)
        items=self.store.imports()[0];original=self.fake
        def bad(*args,**kw):
            result=original(*args);result['results'][0]['evidence_ids']=['not-in-source'];return result
        self.call.side_effect=bad
        with self.assertRaises(ValueError):quick_batch(items,screen_config(),self.root/'runs/partial',data=self.root)
        self.assertEqual(sum(record_path(i,screen_config(),self.root).exists() for i in items),1)
    def test_on_demand_quick_is_cached_without_refreshing_sources(self):
        self.put(fixture('article'));self.run_job();before=self.call.call_count
        item=self.store.imports()[0][0]
        with patch.object(self.manager,'_acquire',side_effect=AssertionError('on-demand must not fetch RSS')):
            self.manager.start(mode='quick',item=item['_key']);self.manager.thread.join(5)
        self.assertEqual(self.call.call_count,before+1)
        self.manager.start(mode='quick',item=item['_key']);self.manager.thread.join(5)
        self.assertEqual(self.call.call_count,before+1)

class MetadataReuseTests(BriefTests):
    def test_capture_and_publisher_decoration_do_not_repeat_inference(self):
        original=fixture('metadata-only-change');self.put(original);self.run_job();calls=self.call.call_count
        revised=copy.deepcopy(original);revised['title']='['+original['source']['name']+'] '+original['title'];revised['source']['captured_at']=refresh.now();self.put(revised)
        job=self.run_job();self.assertEqual(self.call.call_count,calls)
        item=self.store.snapshot()['items'][0];self.assertTrue(item['_preview']['_reused_source_revision']);self.assertEqual(item['_preview']['status'],'SUCCESS');self.assertFalse(item['_quick_source_stale'])
        self.assertTrue(self.store.snapshot()['daily_brief']['picks'])
    def test_body_or_real_title_change_requires_new_analysis(self):
        original=fixture('actual-change');self.put(original);self.run_job();calls=self.call.call_count
        revised=copy.deepcopy(original);revised['title']='SYNTHETIC substantively different question';revised['source']['captured_at']=refresh.now();self.put(revised);self.run_job();self.assertGreater(self.call.call_count,calls)

class ReaderContractTests(unittest.TestCase):
    def test_single_paragraph_contract_rejects_long_chapters_and_diagnostics(self):
        from insight_runtime import reader_quick_error
        good={'quick_insight':'作者用一个组织协作的例子说明，提高工具产出速度并不必然改善最终结果。关键在于先重新定义需要解决的问题，再让工具围绕可观察的结果工作，而不是继续生产同一种交付物。','reason':'将工具能力与实际结果区分开。'}
        self.assertIsNone(reader_quick_error(good))
        for text in [good['quick_insight']+'\n第二段。','问题设定：'+good['quick_insight'],'中'*251]:
            self.assertIsNotNone(reader_quick_error({**good,'quick_insight':text}))
        self.assertIsNotNone(reader_quick_error({**good,'reasoning':['Mini Deep']}))
    def test_new_wire_has_no_chapters_and_old_config_identity_is_retained(self):
        from insight_runtime import reader_config,previous_reader_config,key
        item=fixture('reader-contract')
        def provider(prompt,schema,c,run,**kw):
            fields=schema['properties']['results']['items']['properties']
            self.assertNotIn('reasoning',fields);self.assertEqual(fields['quick_insight']['pattern'],r'^[^\r\n]+$')
            self.assertIn('100–180',prompt)
            self.assertIn('与普通SCREEN',prompt)
            self.assertIn('不得融合',prompt)
            self.assertIn('能学到什么',prompt);self.assertIn('learn',schema['properties']['results']['items']['required'])
            return {'results':[{'record_id':'WeChatRSS:reader-contract','content_sha256':item['content']['sha256'],'quick_insight':'SYNTHETIC output explains the source claim and one concrete example.','priority':'READ','reason':'A specific example makes this useful.','evidence_ids':['p0'],'boundary':'SYNTHETIC only','attention_value':'SYNTHETIC','editorial_priority':'MEDIUM','reading_depth':'QUICK','learn':'当一个机制成立时，读者可以据此判断类似情境下的选择；SYNTHETIC 夹具，非模型输出。'}]}
        with tempfile.TemporaryDirectory() as tmp,patch('candidate_provider.invoke',side_effect=provider):
            out=quick_batch([item],reader_config(),Path(tmp)/'run',data=tmp)
            self.assertEqual(len(out),1)
            self.assertNotEqual(key(item,reader_config()),key(item,previous_reader_config()))

    def test_editorial_quick_requires_why_inside_the_only_paragraph(self):
        from insight_runtime import reader_quick_error
        reason='对比同一政策的公关起源与经营成本，提供事件报道之外的解释。'
        text='文章从星巴克入座政策切入，说明危机公关如何变成需要重新计算的商业成本。'+reason
        self.assertIsNone(reader_quick_error({'quick_insight':text,'reason':reason},editorial=True))
        self.assertIsNotNone(reader_quick_error({'quick_insight':text,'reason':'只在另一个字段里的推荐原因，没有进入Quick。'},editorial=True))

class SeparateReaderContractTests(unittest.TestCase):
    def test_new_quick_keeps_recommendation_in_its_own_field(self):
        from insight_runtime import reader_quick_error
        content='作者用媒体收购、融资估值和创业者复出的案例说明，一级市场如何用叙事将判断推迟到下一轮，而不是让用户需求检验产品。'
        reason='提供跨案例的创投激励地图，便于理解融资故事如何形成。'
        self.assertIsNone(reader_quick_error({'quick_insight':content,'reason':reason},separate=True))
        self.assertIsNotNone(reader_quick_error({'quick_insight':content+reason,'reason':reason},separate=True))
        self.assertIsNotNone(reader_quick_error({'quick_insight':content,'reason':'值得关注。'},separate=True))

class FocusLifecycleTests(BriefTests):
    """Research Focus as the default recommendation engine. SYNTHETIC; the Focus call is the labelled fixture or a mock."""
    # Only the harness is shared: the base scenarios assume Focus is off and already run in BriefTests.
    for _name in [n for n in dir(BriefTests) if n.startswith('test_')]:locals()[_name]=None
    del _name
    def setUp(self):
        self.env=patch.dict(os.environ,{'PERSONAL_INSIGHT_MAIN':'1','PERSONAL_INSIGHT_FOCUS_BRIEF':'1','PERSONAL_INSIGHT_FOCUS_FIXTURE':'1'});self.env.start()
        super().setUp()
        import shutil
        (self.root/'research-focus').mkdir();shutil.copy((FIXTURES_ROOT / 'rf-synthetic.json'),self.root/'research-focus')
        for n in range(10):
            item=fixture('fresh'+str(n));item['source']['name']='SYNTHETIC 来源 '+str(n);self.put(item)
    def tearDown(self):
        super().tearDown();self.env.stop()
    def calls(self):
        import focus_brief
        return focus_brief.calls(focus_brief.ledger_rows(self.root))
    def fb(self):return self.store.snapshot()['focus_brief']
    def test_refresh_selects_automatically_and_an_unchanged_snapshot_is_reused(self):
        job=self.run_job()
        self.assertEqual(job['focus']['state'],'SELECTED');self.assertEqual(self.calls(),1)
        fb=self.fb();self.assertEqual(fb['state'],'READY');self.assertEqual(fb['record']['publication_key'],job['recommendation_key'])
        self.assertTrue(6<=fb['record']['selection']['count']<=8,fb['record']['selection']['count'])
        self.assertTrue(all(r['learn'] for r in fb['record']['selection']['top']))
        again=self.run_job();self.assertEqual(again['focus']['state'],'REUSED');self.assertEqual(self.calls(),1)
    def test_old_snapshot_is_not_current(self):
        self.run_job();self.assertTrue(self.fb()['current'])
        with patch('daily_brief.recent',return_value=False):self.assertFalse(self.fb()['current'])
    def test_opening_the_brief_never_calls(self):
        self.store.snapshot();self.store.snapshot();self.assertEqual(self.calls(),0)
    def test_without_research_focus_no_call_and_no_focus_state(self):
        import shutil;shutil.rmtree(self.root/'research-focus')
        job=self.run_job();self.assertNotIn('focus',job);self.assertEqual(self.calls(),0)
        snap=self.store.snapshot();self.assertFalse(snap['focus_brief']['active']);self.assertIsNone(snap['focus_brief']['record']);self.assertLessEqual(len(snap['daily_brief']['picks']),4)
    def test_flag_off_keeps_the_original_brief(self):
        with patch.dict(os.environ,{'PERSONAL_INSIGHT_FOCUS_BRIEF':'0'}):
            job=self.run_job();self.assertNotIn('focus',job);self.assertEqual(self.calls(),0);self.assertIsNone(self.store.snapshot()['focus_brief'])
    def test_failed_call_is_reported_not_repeated_and_retry_is_explicit(self):
        from reader_settings import load, path
        path(self.root).write_text(json.dumps({**load(self.root), 'focus_model': 'luna'}))
        with patch.dict(os.environ,{'PERSONAL_INSIGHT_FOCUS_FIXTURE':'0'}),patch('codex_backend.invoke',side_effect=RuntimeError('boom')) as call:
            job=self.run_job();self.assertEqual(job['focus']['state'],'FAILED');self.assertEqual(call.call_count,1)
            fb=self.fb();self.assertEqual(fb['state'],'FAILED');self.assertIsNone(fb['record']);self.assertIn('boom',fb['generation']['last_error'])
            again=self.run_job();self.assertEqual(again['focus']['state'],'FAILED');self.assertEqual(call.call_count,1,'no automatic retry')
        out=self.store.focus_generate({'publication_key':fb['publication_key'],'retry':True});self.assertEqual(out['status'],'SUCCESS');self.assertEqual(self.fb()['state'],'READY')
    def test_invalid_output_is_a_recorded_failure(self):
        with patch('focus_brief.fixture_output',return_value={'generic_ranking':['C99'],'assessments':[],'rescue_requests':[],'risks':''}),patch('focus_brief.check',side_effect=ValueError('bad')):
            job=self.run_job()
        self.assertEqual(job['focus']['state'],'FAILED');self.assertEqual(self.fb()['state'],'FAILED');self.assertIn('选择规则',self.fb()['generation']['last_error'])
    def test_interrupted_call_is_not_repeated_on_the_next_refresh(self):
        import focus_brief,shutil
        job=self.run_job();shutil.rmtree(focus_brief.store(self.root)/'selections');(focus_brief.store(self.root)/'usage-ledger.jsonl').write_text(json.dumps({'call':'focus-brief','call_id':'dead','publication_key':job['recommendation_key'],'status':'IN_FLIGHT','error':None,'at':dt.datetime.now(dt.timezone.utc).isoformat()})+'\n')
        again=self.run_job();self.assertEqual(again['focus']['state'],'FAILED');self.assertEqual(self.calls(),1)
        fb=self.fb();self.assertEqual(fb['state'],'FAILED');self.assertTrue(fb['generation']['interrupted'])
    def test_unfinished_screening_still_selects_automatically_on_the_screened_candidates(self):
        # 12-07 r4: the user is never asked to choose; one pass that leaves screening open still runs the single Focus call.
        job=self.run_job(limit=1)
        self.assertEqual(job['status'],'WAITING');self.assertGreater(sum(t['status']=='PENDING' for t in job['tasks']),0)
        self.assertEqual(job['focus']['state'],'SELECTED',job['focus']);self.assertEqual(self.calls(),1)
        self.assertEqual(self.fb()['state'],'READY')
        for _ in range(4):
            done=self.run_job()
            if done['status']!='WAITING':break
        settled=self.calls();self.run_job();self.assertEqual(self.calls(),settled,'an unchanged snapshot is never selected twice')
    def test_blocked_provider_does_not_spend_the_focus_call_and_waits_for_the_next_pass(self):
        with patch.object(self.manager,'_focus_applies',return_value=True),patch.object(self.store,'focus_auto',side_effect=AssertionError('no call')):
            self.manager.active={'tasks':[{'status':'PENDING'}],'recommendation_key':'k'};self.manager._save=lambda:None
            self.manager._focus_stage(True,True)
            self.assertEqual(self.manager.active['focus']['state'],'WAITING_SCREENING')
            self.manager._focus_stage(False,True)  # nothing screened at all: still no call
            self.assertEqual(self.manager.active['focus']['state'],'WAITING_SCREENING')
    def test_daily_ceiling_reports_instead_of_calling(self):
        with patch.dict(os.environ,{'PERSONAL_INSIGHT_FOCUS_DAILY_CALLS':'0'}):
            job=self.run_job();self.assertEqual(job['focus']['state'],'BUDGET_EXHAUSTED');self.assertEqual(self.calls(),0);self.assertEqual(self.fb()['state'],'BUDGET_EXHAUSTED')

