"""12-07 speaker labels: sidecar binding, the fold rule, the importer, the background run's guards. No audio, no model, no real diarization."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import podcast_speakers as ps

SHA = 'a' * 64

def item(n=6, sha=SHA):
    segs = [{'id': 'seg-%05d' % (i + 1), 'start_ms': i * 1000, 'end_ms': (i + 1) * 1000, 'text': 't%d' % i} for i in range(n)]
    return {'transcript': {'text_sha256': sha, 'segments': segs}}

def aligned(it, spec):
    return [{'id': s['id'], 'start_ms': s['start_ms'], 'end_ms': s['end_ms'], 'speaker': sp, 'overlap_ratio': ov} for s, (sp, ov) in zip(it['transcript']['segments'], spec)]

class Fold(unittest.TestCase):
    def test_uncertain_codes(self):
        al = [{'speaker': 0, 'overlap_ratio': .9}, {'speaker': 1, 'overlap_ratio': .49}, {'speaker': None, 'overlap_ratio': 0}, {'speaker': 2, 'overlap_ratio': .5}]
        self.assertEqual(ps.uncertain_codes(al), ['0', None, None, '2'])
    def test_between_same_speaker_takes_it(self):
        self.assertEqual(ps.fold(['0', None, '0']), ['0', '0', '0'])
    def test_stays_uncertain_where_speaker_changes(self):
        self.assertEqual(ps.fold(['0', None, '1']), ['0', None, '1'])
    def test_ends_take_the_neighbour(self):
        self.assertEqual(ps.fold([None, None, '1', '1', None]), ['1', '1', '1', '1', '1'])
    def test_all_uncertain_stays(self):
        self.assertEqual(ps.fold([None, None]), [None, None])

class Sidecar(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = Path(t.name)
        self.it = item()
        self.al = aligned(self.it, [(0, .9), (0, .3), (0, .9), (1, .9), (1, .9), (2, .9)])
    def test_importer_output(self):
        path, doc = ps.import_aligned(self.root, self.it, self.al, {'0': 'A', '1': 'B'})
        self.assertEqual(path, self.root / 'podcast-speakers' / (SHA + '.json'))
        self.assertEqual((doc['transcript_sha'], doc['segment_count'], doc['method']), (SHA, 6, 'sherpa-onnx local'))
        self.assertEqual(doc['segments']['seg-00002'], '0')           # folded: both neighbours are speaker 0
        # key 2 holds 1 of 6 seconds (17%): kept; shares sum to 1 among speaking lines
        self.assertEqual([s['key'] for s in doc['speakers']], ['0', '1', '2'])
        self.assertEqual([(s['name'], s['name_basis']) for s in doc['speakers']], [('A', 'self_intro'), ('B', 'self_intro'), (None, None)])
        self.assertAlmostEqual(sum(s['share'] for s in doc['speakers']), 1, places=2)
    def test_load_returns_codes_in_transcript_order(self):
        ps.import_aligned(self.root, self.it, self.al, {})
        sp = ps.load(self.root, self.it)
        self.assertEqual(sp['codes'], ['0', '0', '0', '1', '1', '2']);self.assertEqual(sp['method'], 'sherpa-onnx local')
    def test_binding_mismatch_is_ignored(self):
        ps.import_aligned(self.root, self.it, self.al, {})
        self.assertIsNotNone(ps.load(self.root, self.it))
        self.assertIsNone(ps.load(self.root, item(sha='b' * 64)))            # other transcript: no file
        longer = item(7);self.assertIsNone(ps.load(self.root, longer))        # same sha, different segment count
        path = ps.sidecar_path(self.root, SHA);doc = json.loads(path.read_text())
        doc['transcript_sha'] = 'c' * 64;path.write_text(json.dumps(doc));self.assertIsNone(ps.load(self.root, self.it))
        doc['transcript_sha'] = SHA;doc['segments']['seg-00003'] = 'zz';path.write_text(json.dumps(doc));self.assertIsNone(ps.load(self.root, self.it))
        path.write_text('{not json');self.assertIsNone(ps.load(self.root, self.it))
        self.assertIsNone(ps.load(self.root, {'transcript': None}));self.assertIsNone(ps.load(self.root, {}))
    def test_importer_rejects_other_segments(self):
        with self.assertRaises(ValueError): ps.import_aligned(self.root, self.it, self.al[:-1], {})
    def test_small_cluster_becomes_uncertain_and_folds(self):
        it = item(60);spec = [(0, .9)] * 59 + [(1, .9)]                       # speaker 1: 1/60 = 1.7% < 2%
        _, doc = ps.import_aligned(self.root, it, aligned(it, spec), {})
        self.assertEqual([s['key'] for s in doc['speakers']], ['0'])
        self.assertEqual(doc['segments']['seg-00060'], '0')                    # uncertain at the end next to a known speaker
    def test_unnamed_has_null_names(self):
        _, doc = ps.import_aligned(self.root, self.it, self.al, None)
        self.assertTrue(all(s['name'] is None and s['name_basis'] is None for s in doc['speakers']))

class Background(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = Path(t.name)
        self.tr = item()['transcript']
    def test_missing_tools_start_nothing_and_write_nothing(self):
        with patch.object(ps, 'tools', return_value=None), patch.object(ps, '_diarize') as d:
            self.assertFalse(ps.start_background(self.root, self.root / 'a.mp3', self.tr, wait=True)); d.assert_not_called()
        self.assertFalse((self.root / 'podcast-speakers').exists())
    def test_failure_writes_nothing_and_never_raises(self):
        with patch.object(ps, 'tools', return_value=('py', 'm')), patch.object(ps, '_diarize', side_effect=RuntimeError('x')):
            self.assertTrue(ps.start_background(self.root, self.root / 'a.mp3', self.tr, wait=True))
        self.assertFalse((self.root / 'podcast-speakers').exists());self.assertFalse(ps._RUNNING)
    def test_existing_sidecar_is_not_redone_and_never_two_at_once(self):
        with patch.object(ps, 'tools', return_value=('py', 'm')), patch.object(ps, '_diarize') as d:
            ps._RUNNING = True
            try: self.assertFalse(ps.start_background(self.root, self.root / 'a.mp3', self.tr, wait=True))
            finally: ps._RUNNING = False
            d.assert_not_called()
            ps.write(self.root, {'transcript_sha': SHA})
            self.assertFalse(ps.start_background(self.root, self.root / 'a.mp3', self.tr, wait=True)); d.assert_not_called()
    def test_align_by_max_overlap(self):
        rows = [{'start_ms': 0, 'end_ms': 4000}, {'start_ms': 4000, 'end_ms': 8000}, {'start_ms': 20000, 'end_ms': 21000}]
        diar = [{'s': 0, 'e': 3, 'spk': 1}, {'s': 3, 'e': 6, 'spk': 0}]
        al = ps.align(rows, diar)
        self.assertEqual((al[0]['speaker'], al[0]['overlap_ratio']), (1, .75));self.assertEqual(al[1]['speaker'], 0);self.assertIsNone(al[2]['speaker'])

class Names(unittest.TestCase):
    """12-07 r3: one model call after diarization. The call is always a mock; the ledger test mocks the CLI invoke underneath the real call path."""
    TEXTS = ['大家好，我是付宇', '欢迎收听', '我是Bessie，今天来聊聊', '我是凛十七', '好的']
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = Path(t.name)
        segs = [{'id': 'seg-%05d' % (i + 1), 'start_ms': i * 1000, 'end_ms': (i + 1) * 1000, 'text': x} for i, x in enumerate(self.TEXTS)]
        self.it = {'title': '测试一集', 'description_source': {'content': {'text': '嘉宾：李明。主持：付宇。'}}, 'transcript': {'text_sha256': SHA, 'segments': segs}}
        al = aligned(self.it, [(0, .9), (0, .9), (1, .9), (2, .9), (0, .9)])
        ps.import_aligned(self.root, self.it, al, {})
    def doc(self): return json.loads(ps.sidecar_path(self.root, SHA).read_text())
    def names(self): return {s['key']: (s['name'], s['name_basis']) for s in self.doc()['speakers']}
    def reply(self, rows): return lambda root, source, step, prompt, schema, **k: ({'speakers': rows}, 'm')
    def test_valid_names_and_bases(self):
        r = ps.infer_names(self.root, self.it, call=self.reply([
            {'key': '0', 'name': '付宇', 'evidence': ['seg-00001']}, {'key': '1', 'name': 'Bessie', 'evidence': ['seg-00003']},
            {'key': '2', 'name': '李明', 'evidence': []}]))
        self.assertEqual(r['state'], 'DONE')
        self.assertEqual(self.names(), {'0': ('付宇', 'self_intro'), '1': ('Bessie', 'self_intro'), '2': ('李明', 'show_notes')})
        self.assertEqual(self.doc()['names_state'], 'DONE')
        self.assertEqual(ps.load(self.root, self.it)['speakers'][0]['name'], '付宇')
    def test_name_absent_from_cited_text_and_notes_is_dropped(self):
        ps.infer_names(self.root, self.it, call=self.reply([
            {'key': '0', 'name': '王五', 'evidence': ['seg-00001']},          # not in the cited line, not in the notes
            {'key': '1', 'name': 'Bessie', 'evidence': ['seg-00001']},        # in the transcript, but not in the line it cites
            {'key': '2', 'name': '凛十七', 'evidence': ['seg-99999']}]))      # cites a line that was never offered
        self.assertEqual(self.names(), {'0': (None, None), '1': (None, None), '2': (None, None)})
        self.assertEqual(self.doc()['names_state'], 'DONE')
    def test_a_name_given_to_two_keys_is_rejected(self):
        ps.infer_names(self.root, self.it, call=self.reply([
            {'key': '0', 'name': '付宇', 'evidence': ['seg-00001']}, {'key': '1', 'name': '付宇', 'evidence': ['seg-00001']},
            {'key': '2', 'name': '凛十七', 'evidence': ['seg-00004']}]))
        self.assertEqual(self.names(), {'0': (None, None), '1': (None, None), '2': ('凛十七', 'self_intro')})
    def test_failure_leaves_nulls_and_never_raises(self):
        def boom(*a, **k): raise ValueError('模型调用失败')
        r = ps.infer_names(self.root, self.it, call=boom)
        self.assertEqual(r['state'], 'FAILED');self.assertEqual(self.doc()['names_state'], 'FAILED')
        self.assertTrue(all(v == (None, None) for v in self.names().values()))
        self.assertIsNotNone(ps.load(self.root, self.it))                      # the sidecar still serves
    def test_malformed_reply_keeps_nulls(self):
        ps.infer_names(self.root, self.it, call=lambda *a, **k: ({'speakers': [None, {'key': '0'}, {'key': '9', 'name': 'x', 'evidence': []}, 'z']}, 'm'))
        self.assertTrue(all(v == (None, None) for v in self.names().values()))
    def test_dry_run_calls_nothing_and_writes_nothing(self):
        before = ps.sidecar_path(self.root, SHA).read_text()
        def never(*a, **k): raise AssertionError('called')
        r = ps.infer_names(self.root, self.it, call=never, dry_run=True)
        self.assertEqual(r['state'], 'DRY_RUN');self.assertGreater(r['prompt_chars'], 0);self.assertEqual(r['lines'], 5)
        self.assertEqual(ps.sidecar_path(self.root, SHA).read_text(), before);self.assertFalse((self.root / 'model-usage.jsonl').exists())
    def test_named_speakers_are_kept_and_all_named_skips_the_call(self):
        ps.import_aligned(self.root, self.it, aligned(self.it, [(0, .9), (0, .9), (1, .9), (2, .9), (0, .9)]), {'0': 'A', '1': 'B', '2': 'C'})
        def never(*a, **k): raise AssertionError('called')
        before = ps.sidecar_path(self.root, SHA).read_text()
        self.assertEqual(ps.infer_names(self.root, self.it, call=never, dry_run=True)['state'], 'SKIPPED');self.assertEqual(ps.sidecar_path(self.root, SHA).read_text(), before)
        self.assertEqual(ps.infer_names(self.root, self.it, call=never)['state'], 'SKIPPED');self.assertEqual(self.doc()['names_state'], 'SKIPPED')
        self.assertEqual(self.names()['0'], ('A', 'self_intro'))
    def test_window_and_cap(self):
        long = {'transcript': {'text_sha256': SHA, 'segments': [{'id': 's%d' % i, 'start_ms': i * 60000, 'end_ms': i * 60000 + 1000, 'text': 'x' * 2000} for i in range(15)]}}
        lines = ps.opening_lines(long, ['0'] * 15)
        self.assertLessEqual(len(lines), 3)                                    # 6000 characters, three 2000-character lines at most
        self.assertTrue(all(i in ('s0', 's1', 's2') for i, _, _ in lines))
        self.assertEqual(ps.opening_lines(long, [None] * 15), [])
        late = {'transcript': {'segments': [{'id': 'a', 'start_ms': 700000, 'end_ms': 701000, 'text': 'late'}]}}
        self.assertEqual(ps.opening_lines(late, ['0']), [])
    def test_real_call_path_writes_one_ledger_row_with_the_names_source(self):
        import codex_backend as cb
        def fake(prompt, schema, cfg, run, data=None):
            run.mkdir(parents=True, exist_ok=True)
            self.assertIn('seg-00001 [0] 大家好，我是付宇', prompt)
            return {'speakers': [{'key': '0', 'name': '付宇', 'evidence': ['seg-00001']}]}
        with patch.object(cb, 'invoke', side_effect=fake):
            r = ps.infer_names(self.root, self.it)
        self.assertEqual(r['state'], 'DONE');self.assertEqual(self.names()['0'], ('付宇', 'self_intro'))
        rows = [json.loads(l) for l in (self.root / 'model-usage.jsonl').read_text().splitlines()]
        self.assertEqual([(x['source'], x['status']) for x in rows if x.get('meter_duplicate')], [('speakers:names', 'RETURNED')])
        import youdianyisi_store as st
        self.assertGreater(st.today_spend(self.root, ('speakers:names',)), 0)
        self.assertEqual(st.today_spend(self.root), st.today_spend(self.root, ('speakers:names',)))
    def test_run_hands_the_item_to_the_names_step_only_after_a_sidecar(self):
        with patch.object(ps, '_diarize', return_value=None), patch.object(ps, 'infer_names') as n:
            ps._run(self.root, 'a', self.it['transcript'], self.it)
        n.assert_not_called()
        with patch.object(ps, '_diarize', return_value=Path('x')), patch.object(ps, 'infer_names', side_effect=RuntimeError('x')) as n:
            ps._run(self.root, 'a', self.it['transcript'], self.it)             # even a crash never escapes
        n.assert_called_once()


if __name__ == '__main__':
    unittest.main()
