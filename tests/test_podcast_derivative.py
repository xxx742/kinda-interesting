"""SYNTHETIC unit fixtures, never user or release acceptance evidence."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import podcast_processing as pp
import podcast_derivative as pd
from transcript_evidence import has_full_transcript, validate_transcript_binding


class DerivativeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.audio = self.root / 'audio.wav'; self.audio.write_bytes(b'SYNTHETIC AUDIO')
        self.model = self.root / 'model.bin'; self.model.write_bytes(b'SYNTHETIC MODEL')
        self.raw = self.root / 'raw.json'
        self.raw.write_text(json.dumps({'transcription': [
            {'offsets': {'from': 0, 'to': 5000}, 'text': 'SYNTHETIC beginning'},
            {'offsets': {'from': 5000, 'to': 10000}, 'text': 'SYNTHETIC end'}]}))
        text = 'SYNTHETIC description'
        self.item = {'schema_version':'1.0','id':'publisher-test-only','kind':'episode','title':'SYNTHETIC',
                     'source': {'system':'PublisherRSS','name':'TEST_ONLY','url':'https://example.org/episode/test',
                                'record_id':'TEST_ONLY','published_at':None,'captured_at':'2026-01-01T00:00:00Z'},
                     'content':{'text':text,'sha256':pp.sha256_bytes(text.encode())},
                     'evidence': [{'id':'p0','kind':'text','content_sha256':pp.sha256_bytes(text.encode()),
                                   'locator':{'start':0,'end':len(text)}}],
                     'processing':{'is_fixture':False},'podcast':{'guid':'TEST_ONLY','feed_url':'https://example.org/rss'}}
        self.provenance = {'audio_sha256':pp.sha256_file(self.audio),'raw_asr_sha256':pp.sha256_file(self.raw),
                           'model_sha256':pp.sha256_file(self.model),'tool_version':'TEST_ONLY',
                           'model_name':'TEST_ONLY','completed_at':'2026-10-17T00:00:00Z',
                           'processing_seconds':1.2,'duration_ms':10000}

    def adopt(self):
        return pd.attach_transcript(self.item,self.raw,self.audio,self.model,self.provenance,self.root,quality_screened=True)

    def test_identity_source_description_and_exact_evidence_are_preserved(self):
        before = copy.deepcopy(self.item)
        result, derivative = self.adopt()
        self.assertEqual(self.item,before)
        for key in ('id','title'):
            self.assertEqual(result[key],before[key])
        for key,value in before['source'].items():
            if key != 'captured_at':self.assertEqual(result['source'][key],value)
        self.assertEqual(result['description_source'],{'content':before['content'],'evidence':before['evidence']})
        self.assertEqual(result['podcast']['guid'],'TEST_ONLY')
        self.assertEqual(result['transcript']['verification_status'],'UNREVIEWED')
        self.assertTrue(has_full_transcript(result))
        self.assertTrue(derivative.is_file())
        for evidence in result['evidence']:
            loc=evidence['locator'];seg=next(s for s in result['transcript']['segments'] if s['id']==loc['segment_id'])
            if evidence['kind']=='text':
                self.assertEqual(result['content']['text'][loc['start']:loc['end']],seg['text'])
            self.assertEqual((loc['start_ms'],loc['end_ms']),(seg['start_ms'],seg['end_ms']))
        published=pd.publish_revision(result,self.root)
        self.assertEqual(json.loads(published.read_text())['id'],before['id'])

    def test_tampered_source_provenance_is_rejected(self):
        self.raw.write_text('{}')
        with self.assertRaisesRegex(pp.ProcessingError,'raw_asr_sha256 mismatch'):self.adopt()

    def test_incomplete_transcript_is_not_full(self):
        self.provenance['duration_ms']=100000
        result,_=self.adopt()
        self.assertEqual(result['transcript']['coverage'],'INCOMPLETE')
        self.assertEqual(result['access']['status'],'partial')
        self.assertFalse(has_full_transcript(result))

    def test_modified_quote_locator_fails_binding(self):
        result,_=self.adopt();result['evidence'][0]['locator']['start_ms']=1
        with self.assertRaisesRegex(ValueError,'binding mismatch'):validate_transcript_binding(result)

    def test_old_derivative_raw_and_import_are_never_overwritten(self):
        result,path=self.adopt();original=path.read_bytes()
        result2,path2=self.adopt()
        self.assertEqual(path,path2);self.assertEqual(path.read_bytes(),original)
        with self.assertRaisesRegex(pp.ProcessingError,'Immutable artifact'):
            pp._write_immutable(path,b'overwrite')
        self.assertEqual(path.read_bytes(),original)

    def test_unknown_processing_time_and_unscreened_model_fail_closed(self):
        with self.assertRaisesRegex(pp.ProcessingError,'quality screening'):
            pd.attach_transcript(self.item,self.raw,self.audio,self.model,self.provenance,self.root)
        self.provenance['processing_seconds']=float('nan')
        with self.assertRaisesRegex(pp.ProcessingError,'finite'):self.adopt()

    def test_raw_malformed_timestamps_do_not_gain_full_coverage_by_clamping(self):
        self.raw.write_text(json.dumps({'transcription': [
            {'offsets': {'from': -10, 'to': 10000}, 'text': 'SYNTHETIC'}]}))
        self.provenance['raw_asr_sha256']=pp.sha256_file(self.raw)
        with self.assertRaisesRegex(pp.ProcessingError,'invalid raw millisecond offsets'):self.adopt()

    def test_publish_rechecks_retained_raw_hash(self):
        result,_=self.adopt()
        raw=self.root/result['transcript']['provenance']['raw_asr_path']
        raw.write_bytes(b'altered')
        with self.assertRaisesRegex(pp.ProcessingError,'Archived raw ASR'):pd.publish_revision(result,self.root)

    def test_transcribe_preserves_actual_raw_json_and_execution_metadata(self):
        out=self.root/'work';out.mkdir()
        raw=self.raw.read_bytes()
        def fake_run(command,**kwargs):
            if command[1:] == ['--version']:
                return mock.Mock(stdout='TEST tool 1.0',stderr='',returncode=0)
            if '-of' in command:
                prefix=Path(command[command.index('-of')+1]);prefix.with_suffix('.json').write_bytes(raw)
            else:
                import wave
                with wave.open(str(command[-1]), 'wb') as w:
                    w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000);w.writeframes(b'\x00\x00'*160000)
            return mock.Mock(returncode=0,stdout='',stderr='')
        with mock.patch.object(pp,'_resolve_tool',side_effect=lambda exe,name:exe),mock.patch.object(pp.shutil,'which',return_value='/test/tool'),mock.patch.object(pp.subprocess,'run',side_effect=fake_run):
            segments,version,provenance=pd.transcribe_with_provenance(self.audio,self.model,out,'ffmpeg','whisper')
        self.assertEqual(len(segments),2)
        self.assertEqual((out/provenance['raw_asr_filename']).read_bytes(),raw)
        self.assertEqual(provenance['raw_asr_sha256'],pp.sha256_bytes(raw))
        self.assertGreaterEqual(provenance['processing_seconds'],0)
        self.assertEqual(provenance['model_sha256'],pp.sha256_file(self.model))
        self.assertEqual(len(list(out.glob('asr-provenance-*.json'))),1)

    def test_cross_process_asr_lock_refuses_second_execution(self):
        import fcntl
        out=self.root/'work';out.mkdir()
        with (self.root/'.asr.lock').open('a+b') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            with mock.patch.object(pp,'_resolve_tool',side_effect=lambda exe,name:exe),mock.patch.object(pp.shutil,'which',return_value='/test/tool'),mock.patch.object(pp.subprocess,'run',side_effect=AssertionError('must not start ASR')):
                with self.assertRaisesRegex(pp.ProcessingError,'busy'):
                    pp.transcribe(self.audio,self.model,out,'ffmpeg','whisper')

    def test_machine_adopter_rejects_long_repetition_even_with_full_timing(self):
        rows=[{'offsets':{'from':n*100,'to':(n+1)*100},'text':'repeated' if n<8 else 'unique '+str(n)} for n in range(100)]
        self.raw.write_text(json.dumps({'transcription':rows}));self.provenance['raw_asr_sha256']=pp.sha256_file(self.raw)
        with self.assertRaisesRegex(pp.ProcessingError,'Machine quality'):
            pd.attach_transcript(self.item,self.raw,self.audio,self.model,self.provenance,self.root,machine_checked=True)
        self.assertEqual(list((self.root/'imports/podcast').glob('*.json')),[])


if __name__=='__main__':unittest.main()
