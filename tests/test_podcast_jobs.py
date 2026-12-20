"""Controlled artifact/recovery integration tests. No real ASR, network or models."""
from paths import SERVER_FILE
import copy
import hashlib
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import podcast_jobs as jobs
import podcast_processing as pp
import podcast_derivative as pd
from transcript_evidence import has_full_transcript, select_revision, validate_raw_binding
from source_locations import revision


class JobsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.model = self.root / 'model.bin'; self.model.write_bytes(b'SYNTHETIC MODEL')
        tools = patch('podcast_jobs.missing_tools', return_value=[]); tools.start(); self.addCleanup(tools.stop)  # 12-19 preflight; ASR itself is faked
        self.audio = self.root / 'audio.mp3'; self.audio.write_bytes(b'SYNTHETIC AUDIO')
        text = 'SYNTHETIC shownotes'
        self.item = {'schema_version':'1.0','id':'publisher-test-only','kind':'episode','title':'SYNTHETIC',
                     'source':{'system':'PublisherRSS','name':'TEST_ONLY','url':'https://example.org/test',
                               'record_id':'TEST_ONLY','published_at':None,'captured_at':'2026-10-01T00:00:00Z'},
                     'content':{'text':text,'sha256':pp.sha256_bytes(text.encode())},
                     'evidence':[{'id':'p0','kind':'text','content_sha256':pp.sha256_bytes(text.encode()),'locator':{'start':0,'end':len(text)}}],
                     'processing':{'is_fixture':False},'podcast':{'audio_url':'https://example.org/audio.mp3'}}
        self.item['_key']='PublisherRSS:publisher-test-only';self.item['_revision']=revision(self.item)
        self.params={'engine':'SYNTHETIC','model_sha256':pp.sha256_file(self.model),'model':self.model.name,
                     'language':'zh','gpu':True,'whisper_version':'TEST TOOL','ffmpeg_version':'TEST FFMPEG'}
        for target, value in [('config', (self.model,self.params)),('measure_audio',10000),('_publisher_draft',None)]:
            p=patch.object(jobs,target,return_value=value);p.start();self.addCleanup(p.stop)
        p=patch.object(jobs.shutil,'disk_usage',return_value=Mock(free=10*1024**3));p.start();self.addCleanup(p.stop)
        self.download=patch.object(pp,'download_audio',return_value=(self.audio,pp.sha256_file(self.audio),'audio/mpeg')).start();self.addCleanup(patch.stopall)
        self.asr=patch.object(pp,'transcribe',side_effect=self.fake_asr).start()
        self.diar=patch.object(jobs.podcast_speakers,'start_background',return_value=True).start()  # never a real diarization in tests

    def fake_asr(self,audio,model,workdir,*args,provenance_out=None,**kwargs):
        doc={'transcription':[{'offsets':{'from':0,'to':5000},'text':'SYNTHETIC beginning'},
                              {'offsets':{'from':5000,'to':10000},'text':'SYNTHETIC end'}]}
        raw=json.dumps(doc).encode();h=pp.sha256_bytes(raw);path=workdir/('asr-raw-'+h+'.json');path.write_bytes(raw)
        provenance={'audio_sha256':pp.sha256_file(audio),'raw_asr_sha256':h,'model_sha256':pp.sha256_file(model),
                    'raw_asr_filename':path.name,'tool_version':'TEST TOOL','ffmpeg_version':'TEST FFMPEG',
                    'model_name':model.name,'completed_at':'2026-10-23T00:00:00Z','processing_seconds':1,
                    'duration_ms':10000,'language':'zh','gpu_requested':True}
        (workdir/'asr-provenance-test.json').write_text(json.dumps(provenance))
        provenance_out.update(provenance)
        return pp.parse_whisper_json(doc),'SYNTHETIC'

    def wait(self, job):
        for _ in range(200):
            v=jobs.read(self.root,job['id'])
            if v['status']!='RUNNING' and job['id'] not in jobs._ACTIVE:return v
            time.sleep(.01)
        self.fail('job did not terminate')

    def adopted(self,job):return json.loads((self.root/job['adopted_path']).read_text())

    def test_manual_budget_allows_150_minutes_without_loosening_other_guards(self):
        self.assertEqual(jobs.LIMITS["max_duration_ms"],240*60*1000)
        self.assertEqual(jobs.LIMITS["asr_timeout_seconds"],3600);self.assertEqual(jobs.LIMITS['max_full_asr_attempts'],1)
        self.assertEqual(jobs.LIMITS["max_audio_bytes"],500*1024*1024)
    def test_adoption_persists_real_inputs_and_machine_scope_and_is_idempotent(self):
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ADOPTED',job)
        item=self.adopted(job);self.assertTrue(has_full_transcript(item));self.assertEqual(item['transcript']['verification_status'],'MACHINE_CHECKED_NOT_WORD_VERIFIED')
        self.assertEqual(item['transcript']['provenance']['quality_screening_scope'],'MACHINE_CHECKED_NOT_WORD_VERIFIED')
        self.assertEqual(job['audio']['duration_ms'],10000);self.assertTrue(job['decoded']);self.assertEqual(job['full_asr_attempts'],1)
        again=self.wait(jobs.start(self.root,self.item,retry=True));self.assertEqual(again['status'],'ADOPTED',again)
        self.assertEqual(job['adopted_path'],again['adopted_path']);self.assertEqual(self.download.call_count,1);self.assertEqual(self.asr.call_count,1)
        item.update(_key=self.item['_key'],_revision=revision(item))
        self.assertEqual(jobs.start(self.root,item)['status'],'EXISTING')

    def test_speaker_diarization_hook_fires_once_on_adopted(self):
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ADOPTED',job)
        self.assertEqual(self.diar.call_count,1);args=self.diar.call_args.args
        self.assertEqual(args[0],self.root);self.assertEqual(args[1],self.root/job['audio']['path'])
        self.assertEqual(args[2]['text_sha256'],self.adopted(job)['transcript']['text_sha256'])

    def test_speaker_diarization_hook_does_not_fire_when_not_adopted(self):
        self.asr.side_effect=RuntimeError('simulated ASR failure')
        self.assertEqual(self.wait(jobs.start(self.root,self.item))['status'],'ERROR');self.diar.assert_not_called()

    def test_failed_download_explicit_retry_and_duplicate_click(self):
        self.download.side_effect=[OSError('simulated download interruption'),(self.audio,pp.sha256_file(self.audio),'audio/mpeg')]
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ERROR');self.assertEqual(self.asr.call_count,0)
        self.assertEqual(jobs.start(self.root,self.item)['status'],'ERROR');self.assertEqual(self.download.call_count,1)
        recovered=self.wait(jobs.start(self.root,self.item,retry=True));self.assertEqual(recovered['status'],'ADOPTED',recovered);self.assertEqual(self.asr.call_count,1)

    def test_interruption_after_completed_asr_recovers_without_second_asr(self):
        def interrupted(*a,**kw):self.fake_asr(*a,**kw);raise RuntimeError('simulated crash before job commit')
        self.asr.side_effect=interrupted
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ERROR');self.assertEqual(self.asr.call_count,1)
        path=jobs.folder(self.root)/(job['id']+'.json');job['status']='RUNNING';path.write_text(json.dumps(job))
        self.assertEqual(jobs.read(self.root,job['id'])['status'],'INTERRUPTED')
        self.asr.side_effect=AssertionError('must reuse raw')
        resumed=self.wait(jobs.start(self.root,self.item,retry=True));self.assertEqual(resumed['status'],'ADOPTED',resumed)
        self.assertTrue(resumed['asr_reused']);self.assertEqual(self.download.call_count,1);self.assertEqual(self.asr.call_count,1)

    def test_failed_full_asr_does_not_automatically_rerun(self):
        self.asr.side_effect=RuntimeError('simulated ASR failure')
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ERROR')
        retried=self.wait(jobs.start(self.root,self.item,retry=True));self.assertEqual(retried['status'],'ERROR');self.assertIn('预算',retried['phase']);self.assertEqual(self.asr.call_count,1);self.assertEqual(self.download.call_count,1)

    def test_busy_and_same_job_deduplication(self):
        entered=threading.Event();release=threading.Event()
        def blocked(*a,**kw):entered.set();release.wait(3);return self.fake_asr(*a,**kw)
        self.asr.side_effect=blocked
        job=jobs.start(self.root,self.item);self.assertTrue(entered.wait(2))
        try:
            self.assertEqual(jobs.start(self.root,self.item)['id'],job['id'])
            other=copy.deepcopy(self.item);other['_key']='other';other['id']='publisher-other'
            self.assertEqual(jobs.start(self.root,other)['status'],'BUSY')
        finally:release.set()
        self.assertEqual(self.wait(job)['status'],'ADOPTED')

    def test_old_invalid_transcript_can_be_replaced_without_overwrite(self):
        self.item['transcript']={'coverage':'INCOMPLETE','segments':[]};before=copy.deepcopy(self.item)
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ADOPTED',job);self.assertEqual(self.item,before)

    def test_incomplete_quality_is_draft_not_adopted(self):
        jobs.measure_audio.return_value=100000
        # Original decoded duration must also match the completed ASR duration.
        def incomplete(*a,**kw):
            result=self.fake_asr(*a,**kw);kw['provenance_out']['duration_ms']=100000;return result
        self.asr.side_effect=incomplete
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'DRAFT_READY',job)
        self.assertEqual(list((self.root/'imports/podcast').glob('*.json')),[])

    def padded_asr(self,end_ms):
        # E256 shape: whisper.cpp's final window ends after the measured PCM (3,740,040 vs 3,712,683 ms).
        def run(audio,model,workdir,*args,provenance_out=None,**kwargs):
            doc={'transcription':[{'offsets':{'from':0,'to':5000},'text':'SYNTHETIC beginning'},
                                  {'offsets':{'from':5000,'to':end_ms},'text':'SYNTHETIC end'}]}
            raw=json.dumps(doc).encode();h=pp.sha256_bytes(raw);path=workdir/('asr-raw-'+h+'.json');path.write_bytes(raw)
            provenance={'audio_sha256':pp.sha256_file(audio),'raw_asr_sha256':h,'model_sha256':pp.sha256_file(model),
                        'raw_asr_filename':path.name,'tool_version':'TEST TOOL','ffmpeg_version':'TEST FFMPEG',
                        'model_name':model.name,'completed_at':'2026-10-23T00:00:00Z','processing_seconds':1,
                        'duration_ms':10000,'language':'zh','gpu_requested':True}
            (workdir/'asr-provenance-test.json').write_text(json.dumps(provenance));provenance_out.update(provenance)
            return pp.parse_whisper_json(doc),'SYNTHETIC'
        return run

    def test_padded_final_window_draft_resumes_to_adoption_without_new_asr(self):
        self.asr.side_effect=self.padded_asr(37000)
        with patch.object(jobs,'bound_final_segment',side_effect=lambda s,d:(s,None)):
            draft=self.wait(jobs.start(self.root,self.item))
        self.assertEqual(draft['status'],'DRAFT_READY');self.assertIn('invalid segment identity or timestamp',draft['phase'])
        raw=(self.root/draft['transcript_artifact']).read_bytes()
        resumed=self.wait(jobs.start(self.root,self.item,retry=True));self.assertEqual(resumed['status'],'ADOPTED',resumed)
        self.assertEqual(self.asr.call_count,1);self.assertEqual(resumed['full_asr_attempts'],1)
        self.assertEqual((self.root/draft['transcript_artifact']).read_bytes(),raw)
        bound={'rule':'whisper-final-window-v1','segment_id':'seg-00002','raw_end_ms':37000,'bounded_end_ms':10000}
        self.assertEqual(resumed['quality']['final_segment_bounded'],bound)
        item=self.adopted(resumed);self.assertTrue(has_full_transcript(item))
        self.assertEqual(item['transcript']['segments'][-1]['end_ms'],10000);self.assertEqual(item['transcript']['provenance']['final_segment_bounded'],bound)
        self.assertEqual(len(list(jobs.folder(self.root).glob('*.attempts/*.json'))),1)

    def rows_asr(self,extra):
        # 250 ordinary 40 ms segments over the 10 s fixture, plus the rows under test inserted at 5 s.
        def run(audio,model,workdir,*args,provenance_out=None,**kwargs):
            rows=[{'offsets':{'from':n*40,'to':(n+1)*40},'text':f'SYNTHETIC {n}'} for n in range(250)]
            doc={'transcription':rows[:125]+extra+rows[125:]}
            raw=json.dumps(doc).encode();h=pp.sha256_bytes(raw);path=workdir/('asr-raw-'+h+'.json');path.write_bytes(raw)
            provenance={'audio_sha256':pp.sha256_file(audio),'raw_asr_sha256':h,'model_sha256':pp.sha256_file(model),
                        'raw_asr_filename':path.name,'tool_version':'TEST TOOL','ffmpeg_version':'TEST FFMPEG',
                        'model_name':model.name,'completed_at':'2026-10-23T00:00:00Z','processing_seconds':1,
                        'duration_ms':10000,'language':'zh','gpu_requested':True}
            (workdir/'asr-provenance-test.json').write_text(json.dumps(provenance));provenance_out.update(provenance)
            return pp.parse_whisper_json(doc),'SYNTHETIC'
        return run

    def test_rare_zero_duration_segment_is_excluded_and_recorded(self):
        # E257 shape: one word with from == to among thousands of segments.
        self.asr.side_effect=self.rows_asr([{'offsets':{'from':5000,'to':5000},'text':'SYNTHETIC zero'}])
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'ADOPTED',job)
        zero={'rule':'whisper-zero-duration-v1','excluded':[{'segment_id':'seg-00126','at_ms':5000,'text':'SYNTHETIC zero'}]}
        self.assertEqual(job['quality']['zero_duration_excluded'],zero)
        item=self.adopted(job);self.assertTrue(has_full_transcript(item))
        self.assertEqual(item['transcript']['provenance']['zero_duration_excluded'],zero)
        self.assertNotIn('seg-00126',[s['id'] for s in item['transcript']['segments']]);self.assertEqual(len(item['transcript']['segments']),250)
        raw=json.loads((self.root/item['transcript']['provenance']['raw_asr_path']).read_text())
        validate_raw_binding(item,raw)
        item['transcript']['provenance'].pop('zero_duration_excluded')
        with self.assertRaisesRegex(ValueError,'not declared'):validate_raw_binding(item,raw)

    def test_zero_duration_segments_above_limit_stay_draft(self):
        self.asr.side_effect=self.rows_asr([{'offsets':{'from':5000,'to':5000},'text':'SYNTHETIC zero a'},
                                            {'offsets':{'from':5000,'to':5000},'text':'SYNTHETIC zero b'}])
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'DRAFT_READY',job)
        self.assertIn('invalid segment identity or timestamp',job['phase']);self.assertNotIn('zero_duration_excluded',job['quality'])
        self.assertEqual(list((self.root/'imports/podcast').glob('*.json')),[])

    def test_reversed_offsets_still_rejected(self):
        self.asr.side_effect=self.rows_asr([{'offsets':{'from':5000,'to':4990},'text':'SYNTHETIC reversed'}])
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'DRAFT_READY',job)
        self.assertIn('no clamping permitted',job['phase'])
        self.assertEqual(list((self.root/'imports/podcast').glob('*.json')),[])

    def test_overshoot_beyond_one_window_stays_draft(self):
        self.asr.side_effect=self.padded_asr(40001)
        job=self.wait(jobs.start(self.root,self.item));self.assertEqual(job['status'],'DRAFT_READY');self.assertNotIn('final_segment_bounded',job['quality'])
        self.assertEqual(list((self.root/'imports/podcast').glob('*.json')),[])

    def test_tampered_raw_rejected_without_new_asr(self):
        job=self.wait(jobs.start(self.root,self.item));(self.root/job['transcript_artifact']).write_bytes(b'{}')
        result=self.wait(jobs.start(self.root,self.item,retry=True));self.assertEqual(result['status'],'ERROR');self.assertEqual(self.asr.call_count,1)

    def test_metadata_refresh_keeps_exact_adopted_revision_only_for_same_audio(self):
        job=self.wait(jobs.start(self.root,self.item));adopted=self.adopted(job)
        adopted['_revision']=revision(adopted)
        newer=copy.deepcopy(self.item);newer['source']['captured_at']='2026-10-24T00:00:00Z';newer['_revision']=revision(newer)
        self.assertIs(select_revision([newer,adopted]),adopted)
        newer['podcast']['audio_url']='https://example.org/replaced.mp3'
        self.assertIs(select_revision([newer,adopted]),newer)

    def test_store_metadata_revision_cannot_hide_or_rebind_transcript(self):
        job=self.wait(jobs.start(self.root,self.item));adopted=self.adopted(job)
        import importlib.util
        spec=importlib.util.spec_from_file_location('podcast_mvp_test_store',SERVER_FILE)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        store=object.__new__(module.Store);store.root=self.root
        metadata=copy.deepcopy(adopted);metadata.pop('transcript');metadata.pop('audio')
        metadata['content']=copy.deepcopy(self.item['content']);metadata['evidence']=copy.deepcopy(self.item['evidence'])
        metadata['source']['captured_at']='2026-10-24T00:00:00Z'
        (self.root/'imports/podcast/new-metadata.json').write_text(json.dumps(metadata))
        items,q,d=store.imports();self.assertEqual(q,[]);self.assertEqual(len(items),1)
        self.assertTrue(has_full_transcript(items[0]));self.assertEqual(items[0]['source']['captured_at'],adopted['source']['captured_at'])
        metadata['podcast']['audio_url']='https://example.org/different.mp3'
        (self.root/'imports/podcast/new-metadata.json').write_text(json.dumps(metadata))
        items,q,d=store.imports();self.assertEqual(q,[]);self.assertNotIn('transcript',items[0])

    def test_revision_conflict_retains_artifacts_and_resume_adopts_latest(self):
        newer=copy.deepcopy(self.item);newer['_revision']='changed'
        job=self.wait(jobs.start(self.root,self.item,current_item=lambda:newer));self.assertEqual(job['status'],'ERROR');self.assertTrue((self.root/job['transcript_artifact']).is_file())
        job=self.wait(jobs.start(self.root,newer,retry=True,current_item=lambda:newer));self.assertEqual(job['status'],'ADOPTED',job);self.assertEqual(self.asr.call_count,1)

    def test_budget_prevents_asr(self):
        job=self.wait(jobs.start(self.root,self.item,limits={'max_duration_ms':5000}));self.assertEqual(job['status'],'ERROR');self.assertEqual(self.asr.call_count,0)

    def test_asr_prompt_contains_exact_times_and_machine_boundary(self):
        job=self.wait(jobs.start(self.root,self.item));item=self.adopted(job)
        from candidate_deep_interface import prepare
        prompt=prepare(item)['prompt'];self.assertIn('start_ms',prompt);self.assertIn('MACHINE_CHECKED_NOT_WORD_VERIFIED',prompt);self.assertIn('说话人',prompt)
        item['transcript']['coverage']='INCOMPLETE'
        with self.assertRaises(ValueError):prepare(item)

    def test_exact_runtime_preflight_never_invokes_provider(self):
        job=self.wait(jobs.start(self.root,self.item));item=self.adopted(job)
        frozen=self.root/'insight-thinking-pilot/20261016-v2/personal-insight-thinking'
        (frozen/'references').mkdir(parents=True)
        (frozen/'SKILL.md').write_text('SYNTHETIC frozen skill')
        (frozen/'references/REASONING_METHODS.md').write_text('SYNTHETIC methods')
        receipt=self.root/'overnight/20261017/model.json';receipt.parent.mkdir(parents=True);receipt.write_text('{"smoke_passed":true}')
        from insight_runtime import deep_insight
        from candidate_reading import config
        with patch.dict('os.environ',{'PERSONAL_INSIGHT_MAIN':'1'}), patch('candidate_provider.invoke',side_effect=AssertionError('no model')) as provider:
            result=deep_insight(item,{**config('deepseek'),'user_click':True},data=self.root,
                                objective='open_discovery',contract_recovery=True,preflight=True)
        self.assertFalse(provider.called);self.assertFalse(result['model_called'])
        self.assertEqual(result['request']['model'],'deepseek-flash')
        self.assertIn('start_ms',result['prompt']);self.assertIn('未经逐字听校',result['prompt'])
        self.assertEqual(list((self.root/'model-runs').glob('*')),[])


if __name__=='__main__':unittest.main()
