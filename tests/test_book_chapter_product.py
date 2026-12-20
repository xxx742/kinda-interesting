"""12-09 开始读透这一章: the product path of book_chapter_v1 (generate_chapter, chapters_view, the record's place in the Reader payload, the pending queue). Mocks only; no model is ever called."""
from paths import RESEARCH_ROOT
import json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(RESEARCH_ROOT / 'dec07-exp'))
import book_chapter_v1 as bk
import reading_record_live as L
import test_book_chapter_v1 as base
import youdianyisi_cards as cards
import youdianyisi_dutou as yd
import youdianyisi_store as st

REV = 'rev-chapter-1'


def make(tmp, skeleton=True):
    root = base.make_root(tmp)
    mp = bk.map_path(root, base.EDITION)
    m = json.loads(mp.read_text())
    m['edition_sha256'] = base.EDITION
    for c in m['chapters']: c['source_revision'] = REV if c['chapter_id'] == base.CHAPTER_ID else 'x'
    mp.write_text(json.dumps(m))
    if not skeleton:
        for f in (root / 'books' / 'skeletons' / base.EDITION).glob('*.json'): f.unlink()
    return root


class P(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = make(self.tmp.name)
        self.key = base.ITEM_KEY
        L.RUNNING.discard(self.key)

    # The product entry takes `invoke` like podcast_deep_v5.generate_episode (reading_record_live.call(..., invoke=)): patch the call layer with the shared mock instead.
    def go(self, regenerate=False, check_all=True, **kw):
        seen = []
        call = base.mock_call(base.good_output(), check_all=check_all, seen=seen)
        orig = L.call
        def fake(root, key, step, prompt, schema, invoke=None, model=None, image_count_dropped=0):
            return call(root, key, step, prompt, schema, model=model)
        L.call = fake
        try: rec = bk.generate_chapter(self.root, base.EDITION, self.key, regenerate=regenerate, **kw)
        finally: L.call = orig
        return rec, seen

    def test_record_card_pending_and_two_calls(self):
        rec, seen = self.go()
        self.assertEqual(seen, [bk.STEP_MAIN, bk.STEP_CHECK])
        self.assertEqual((rec['contract'], rec['version'], rec['marker'], rec['kind'], rec['key'], rec['source_revision']), ('book-chapter-v1', 'book-chapter-v1', 'AI_INTERPRETATION', 'AI_INTERPRETATION', self.key, REV))
        self.assertNotIn('origin', rec)
        stored = L.read_json(L.record_path(self.root, self.key), {})
        self.assertEqual(stored['contract'], 'book-chapter-v1'); self.assertEqual(stored['chapter']['number'], '1'); self.assertEqual(stored['chapter']['pages'], [19, 30])
        self.assertEqual(stored['pages'][base.pid(3)], 20)
        self.assertEqual(stored['skeleton']['file'], '20261106T145530412815.json')
        card = st.read_json(cards.card_path(self.root, self.key))
        self.assertEqual((card['origin'], card['contract'], card['marker'], card['checked'], card['source_revision']), ('book-chapter-v1', 'book-chapter-v1', 'AI_INTERPRETATION', True, REV))
        self.assertTrue(card['points']); self.assertTrue(all(x['sid'].count('-b1') == 1 and x['page'] >= 19 for x in card['points']))
        self.assertEqual(yd.pending_keys(self.root), [self.key])                       # the next Update attaches
        self.assertTrue(yd.is_single_pass(self.root, self.key))
        self.assertTrue(any(r['key'] == self.key for r in st.read_json(cards.index_path(self.root))))

    def test_reader_payload_serves_it_as_a_net_record(self):
        self.go()
        import reading_record as rr
        out = L.v3_payload(self.root, {'records': {}, 'questions': {}})
        r = out['records'][self.key]
        self.assertTrue(r['production']); self.assertEqual(r['contract'], 'book-chapter-v1')
        self.assertEqual(r['questions']['M01']['short'], '收益归谁'); self.assertFalse(r['questions']['M01']['new'])
        aug = L.augment(self.root, {'ladders': {}, 'questions': {}})
        self.assertNotIn(self.key, aug['ladders'])                                      # the article / atlas machinery leaves it alone

    def test_read_chapter_needs_explicit_regenerate_and_keeps_history(self):
        self.go()
        with self.assertRaisesRegex(ValueError, '重新生成'): self.go()
        rec, seen = self.go(regenerate=True)
        self.assertEqual(seen, [bk.STEP_MAIN, bk.STEP_CHECK])
        hist = list((self.root / 'reading-records' / 'history').glob('*.json'))
        self.assertEqual(len(hist), 1)
        self.assertEqual(yd.pending_keys(self.root), [self.key])                       # not duplicated

    def test_refusals_call_nothing(self):
        called = []
        orig = L.call
        L.call = lambda *a, **k: called.append(1)
        try:
            with self.assertRaisesRegex(L.Stale, '版本已变化'): bk.generate_chapter(self.root, base.EDITION, self.key, source_revision='other')
            with self.assertRaisesRegex(ValueError, '不是正文'): bk.generate_chapter(self.root, base.EDITION, 'book:book-t')
            with self.assertRaisesRegex(ValueError, '不在这本书'): bk.generate_chapter(self.root, base.EDITION, 'book:nope')
            old = bk.MAX_INPUT; bk.MAX_INPUT = 1000
            try:
                with self.assertRaisesRegex(ValueError, '上限'): bk.generate_chapter(self.root, base.EDITION, self.key)
            finally: bk.MAX_INPUT = old
            L.RUNNING.add(self.key)
            try:
                with self.assertRaisesRegex(ValueError, '正在读透'): bk.generate_chapter(self.root, base.EDITION, self.key)
            finally: L.RUNNING.discard(self.key)
        finally: L.call = orig
        self.assertEqual(called, [])
        self.assertFalse(L.record_path(self.root, self.key).exists()); self.assertEqual(yd.pending_keys(self.root), [])
        self.assertNotIn(self.key, L.RUNNING)

    def test_failed_main_call_writes_nothing(self):
        orig = L.call
        def boom(*a, **k): raise RuntimeError('provider down')
        L.call = boom
        try:
            with self.assertRaises(RuntimeError): bk.generate_chapter(self.root, base.EDITION, self.key)
        finally: L.call = orig
        self.assertFalse(L.record_path(self.root, self.key).exists()); self.assertEqual(yd.pending_keys(self.root), []); self.assertNotIn(self.key, L.RUNNING)

    def test_failed_check_keeps_record_and_unchecked_card(self):
        orig, n = L.call, []
        main = base.mock_call(base.good_output())
        def call(root, key, step, prompt, schema, invoke=None, model=None, image_count_dropped=0):
            if step == bk.STEP_CHECK: raise RuntimeError('check down')
            return main(root, key, step, prompt, schema, model=model)
        L.call = call
        try: rec = bk.generate_chapter(self.root, base.EDITION, self.key)
        finally: L.call = orig
        self.assertTrue(rec['points']['check'].startswith('FAILED')); self.assertEqual(rec['points']['visible'], 0)
        self.assertTrue(L.record_path(self.root, self.key).exists())

    def test_book_without_skeleton_reads_with_a_plain_notice(self):
        root = make(self.tmp.name + '/b', skeleton=False)
        item = bk.chapter_item_for(root, base.EDITION, self.key)
        prep = bk.prepare_product(root, item)
        self.assertIsNone(prep['skeleton']['file'])
        t = bk.build_prompt(prep, [])
        self.assertIn('没有全书骨架', t); self.assertNotIn('进步不会自动发生', t)

    def test_chapters_view(self):
        v = bk.chapters_view(self.root, base.EDITION)
        self.assertTrue(v['has_skeleton']); self.assertEqual(v['skeleton_estimate'], 42000)
        by = {c['item']: c for c in v['chapters']}
        self.assertFalse(by['book:book-t']['body']); self.assertIsNone(by['book:book-t']['estimate'])
        c = by[self.key]
        self.assertTrue(c['body']); self.assertFalse(c['read']); self.assertEqual(c['estimate']['check'], 22000)
        self.assertEqual(c['estimate']['total'], 15000 + c['chars'] // 4 + 22000)
        self.go()
        c = {c['item']: c for c in bk.chapters_view(self.root, base.EDITION)['chapters']}[self.key]
        self.assertTrue(c['read']); self.assertGreater(c['points'], 0); self.assertEqual(c['pages'], [19, 30])


if __name__ == '__main__':
    unittest.main()
