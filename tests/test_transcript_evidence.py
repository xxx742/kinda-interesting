"""Synthetic integrity attacks, not real-audio acceptance evidence."""
import copy
import json
import unittest
from unittest.mock import patch

from transcript_evidence import (coverage_report, has_full_transcript,
                                 validate_transcript_binding, validate_raw_binding, sha,
                                 bound_final_segment)
import insight_runtime as rt
from test_deep_recovery import DeepRecoveryTest


def fixture():
    segs = [{'id': 's1', 'start_ms': 0, 'end_ms': 30000, 'text': '第一层是事实。'},
            {'id': 's2', 'start_ms': 30000, 'end_ms': 60000, 'text': '第二层是日志。'}]
    text = '\n'.join(s['text'] for s in segs)
    t = {'segments': segs, 'coverage': 'FULL_ASR_UNREVIEWED',
         'text_sha256': sha(text), 'audio_sha256': 'a' * 64,
         'quality_report': coverage_report(segs, 60000),
         'provenance': {'audio_sha256': 'a' * 64, 'raw_asr_sha256': 'b' * 64,
                        'model_sha256': 'c' * 64, 'tool_version': 'TEST_ONLY',
                        'processed_at': '2026-10-17T00:00:00Z', 'raw_asr_path': 'raw.json',
                        'model_name': 'SYNTHETIC', 'processing_seconds': 1}}
    item = {'kind': 'episode', 'source': {'record_id': 'TEST_ONLY', 'url': 'https://example.org'},
            'content': {'text': text, 'sha256': sha(text)}, 'transcript': t,
            'audio': {'sha256': 'a' * 64, 'duration_ms': 60000}, 'evidence': []}
    offset = 0
    for s in segs:
        item['evidence'].append({'id': s['id'], 'kind': 'text', 'content_sha256': sha(text),
                                 'locator': {'start': offset, 'end': offset + len(s['text']),
                                             'segment_id': s['id'], 'start_ms': s['start_ms'],
                                             'end_ms': s['end_ms']}})
        offset += len(s['text']) + 1
    return item


class TranscriptIntegrityTest(unittest.TestCase):
    def test_only_documented_short_tail_can_be_isolated(self):
        segs=fixture()['transcript']['segments']
        self.assertFalse(coverage_report(segs,80000)['complete'])
        tail={'start_ms':60000,'end_ms':80000,'status':'MACHINE_CROSSCHECK_PENDING_HUMAN',
              'excluded_segment_ids':['s3'],'audit_sha256':'a'*64}
        report=coverage_report(segs,80000,tail)
        self.assertFalse(report['complete']);self.assertEqual(report['coverage_ratio'],.75)
        # The 90% coverage minimum still applies to exclusions.
        long=copy.deepcopy(segs);long[-1]['end_ms']=600000
        tail.update(start_ms=600000,end_ms=620000)
        self.assertTrue(coverage_report(long,620000,tail)['complete'])
        tail['end_ms']=640000
        self.assertFalse(coverage_report(long,640000,tail)['complete'])

    def test_archive_binding_rejects_words_changed_with_consistent_derived_hash(self):
        item=fixture();rows=[{'offsets':{'from':s['start_ms'],'to':s['end_ms']},'text':s['text']} for s in item['transcript']['segments']]
        for n,s in enumerate(item['transcript']['segments'],1):s['id']=f'seg-{n:05d}'
        validate_raw_binding(item,{'transcription':rows})
        rows[0]['text']='different'
        with self.assertRaisesRegex(ValueError,'differs'):validate_raw_binding(item,{'transcription':rows})

    def test_only_padded_final_window_is_bounded(self):
        segs=[{'id':'seg-00001','start_ms':0,'end_ms':3680060},{'id':'seg-00002','start_ms':3710060,'end_ms':3740040}]
        bounded,record=bound_final_segment(segs,3712683)
        self.assertEqual(bounded[-1]['end_ms'],3712683);self.assertEqual(segs[-1]['end_ms'],3740040)
        self.assertEqual(record,{'rule':'whisper-final-window-v1','segment_id':'seg-00002','raw_end_ms':3740040,'bounded_end_ms':3712683})
        for case,duration in [(segs,3709000),(segs,3700000),([{**segs[0],'end_ms':3720000},segs[1]],3712683)]:
            # Final segment starting after the end, overshoot beyond one window, or an earlier overshoot: untouched.
            self.assertEqual(bound_final_segment(case,duration),(case,None))
        self.assertEqual(bound_final_segment(segs,3740040),(segs,None))

    def test_raw_binding_requires_declared_final_bound(self):
        item=fixture();item['audio']['duration_ms']=50000
        rows=[{'offsets':{'from':0,'to':30000},'text':'第一层是事实。'},{'offsets':{'from':30000,'to':60000},'text':'第二层是日志。'}]
        item['transcript']['segments']=[{'id':'seg-00001','start_ms':0,'end_ms':30000,'text':'第一层是事实。'},{'id':'seg-00002','start_ms':30000,'end_ms':50000,'text':'第二层是日志。'}]
        with self.assertRaisesRegex(ValueError,'not declared'):validate_raw_binding(item,{'transcription':rows})
        item['transcript']['provenance']['final_segment_bounded']={'rule':'whisper-final-window-v1','segment_id':'seg-00002','raw_end_ms':60000,'bounded_end_ms':50000}
        validate_raw_binding(item,{'transcription':rows})
        item['transcript']['segments'][-1]['end_ms']=45000
        with self.assertRaisesRegex(ValueError,'differs'):validate_raw_binding(item,{'transcription':rows})

    def test_span_does_not_hide_large_internal_gap(self):
        s = fixture()['transcript']['segments']
        s[0]['end_ms'] = 1000; s[1]['start_ms'] = 59000
        report = coverage_report(s, 60000)
        self.assertFalse(report['complete']); self.assertEqual(report['last_ms'], 60000)

    def test_label_and_forged_report_cannot_open_gate(self):
        item = fixture(); self.assertTrue(has_full_transcript(item))
        item['transcript']['segments'][0]['end_ms'] = 500
        self.assertFalse(has_full_transcript(item))
        item = fixture(); item['transcript']['coverage'] = 'FULL_VERIFIED'
        self.assertFalse(has_full_transcript(item))

    def test_audio_text_and_evidence_tampering_all_fail(self):
        for mutate in [lambda i: i['audio'].update(sha256='d'*64),
                       lambda i: i['content'].update(text='wrong'),
                       lambda i: i['evidence'][0]['locator'].update(segment_id='s2'),
                       lambda i: i['transcript']['provenance'].update(raw_asr_sha256='unknown')]:
            item = fixture(); mutate(item)
            with self.assertRaises(ValueError): validate_transcript_binding(item)

    def test_legacy_null_and_incomplete_do_not_launch_model(self):
        self.assertFalse(has_full_transcript({'transcript': None}))
        for coverage in ['INCOMPLETE', 'FULL_VERIFIED']:
            item = fixture(); item['transcript']['coverage'] = coverage
            with patch.object(rt, 'invoke') as call:
                self.assertEqual(rt.deep_insight(item, {})['status'], 'TRANSCRIPT_REQUIRED')
                call.assert_not_called()

    def test_cache_isolated_by_timestamps_and_provenance_but_quick_reuses_description(self):
        item = fixture(); other = copy.deepcopy(item)
        other['transcript']['provenance']['raw_asr_sha256'] = 'd'*64
        self.assertNotEqual(rt.key(item, {}, 'deep-unit'), rt.key(other, {}, 'deep-unit'))
        item['description_source'] = {'content': {'text': 'original', 'sha256': sha('original')}, 'evidence': []}
        original = {**item, **item['description_source']}
        self.assertEqual(rt.record_path(item, {}), rt.record_path(original, {}))


class TranscriptRuntimeTest(DeepRecoveryTest):
    def test_actual_runtime_prompt_uses_bound_segments_and_unreviewed_scope(self):
        item = fixture(); response = copy.deepcopy(self.valid)
        response['source_thesis_parts'][0]['evidence'][0]['id'] = 's1'
        with patch.object(rt, 'invoke', return_value=response) as invoke:
            result = rt.deep_insight(item, self.config, require_transcript=True)
        self.assertEqual(result['status'], 'SUCCESS')
        self.assertEqual(result['evidence_scope'], 'FULL_ASR_UNREVIEWED')
        self.assertIn('transcript_binding_sha256', result)
        prompt = invoke.call_args.args[0]
        self.assertIn('"segment_id": "s1"', prompt)
        self.assertIn('未经人工逐字校对', prompt)
        self.assertNotIn('VERIFIED_TRANSCRIPT', prompt)
        self.assertEqual(rt.available_analyses(item)[0]['status'], 'SUCCESS')
        changed = copy.deepcopy(item); changed['transcript']['provenance']['raw_asr_sha256'] = 'e'*64
        self.assertEqual(rt.available_analyses(changed), [])


class DescriptionEvidenceDerivation(unittest.TestCase):
    def episode(self, evidence):
        body = ('简介一' * 10) + '\n\n' + ('简介二' * 10)
        notes = {'text': body, 'sha256': sha(body)}
        tr = {'content': {'text': '逐字稿正文', 'sha256': sha('逐字稿正文')},
              'evidence': [{'id': 'audio-s1', 'kind': 'audio', 'content_sha256': 'a' * 64, 'locator': {'segment_id': 's1', 'start_ms': 0, 'end_ms': 1}}]}
        return {'kind': 'episode', 'id': 'e', 'source': {'name': 'S', 'published_at': '2026-11-10T00:00:00Z'},
                'access': {'status': 'full'}, 'processing': {}, 'transcript': {'coverage': 'FULL_ASR_UNREVIEWED'},
                'description_source': {'content': notes, 'evidence': evidence}, **tr}

    def test_empty_description_evidence_is_derived_deterministically_and_exactly(self):
        from transcript_evidence import quick_source
        item = self.episode([])
        a, b = quick_source(item)['evidence'], quick_source(copy.deepcopy(item))['evidence']
        text = item['description_source']['content']['text']
        self.assertEqual(a, b)
        self.assertEqual([text[e['locator']['start']:e['locator']['end']] for e in a], ['简介一' * 10, '简介二' * 10])
        self.assertTrue(all(e['kind'] == 'text' and e['content_sha256'] == sha(text) for e in a))
        self.assertEqual(quick_source(item)['content']['text'], text)

    def test_transcript_evidence_untouched_and_admission_passes(self):
        import daily_brief
        from transcript_evidence import quick_source
        item = self.episode([])
        before = copy.deepcopy(item)
        self.assertIsNone(daily_brief.admission(item, now=daily_brief.datetime(2026, 11, 12, tzinfo=daily_brief.timezone.utc)))
        self.assertEqual(item, before)
        self.assertEqual([e['kind'] for e in item['evidence']], ['audio'])
        self.assertFalse(any(e['kind'] == 'audio' for e in quick_source(item)['evidence']))

    def test_recorded_description_evidence_and_empty_text_are_left_alone(self):
        from transcript_evidence import quick_source, description_evidence
        recorded = description_evidence('简介一\n\n简介二')[:1]
        self.assertEqual(quick_source(self.episode(recorded))['evidence'], recorded)
        item = self.episode([]); item['description_source']['content'] = {'text': ' ', 'sha256': sha(' ')}
        self.assertEqual(quick_source(item)['evidence'], [])


if __name__ == '__main__':
    unittest.main()
