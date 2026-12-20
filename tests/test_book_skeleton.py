"""SYNTHETIC book skeleton (D5): positional signposts, ids limited to those sent, claims re-checked. No model call."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import book_skeleton as bs


def book(root, titles=('Prologue', '1 One', '2 Two', '3 Three'), n=14):
    chapters = []
    for k, t in enumerate(titles):
        cid = f'c{k}'; paras = [f'{t} paragraph {i}.' for i in range(n)]; text = '\n\n'.join(paras); ev = []; off = 0
        for i, p in enumerate(paras):
            ev.append({'id': 'pg%03d-%03d' % (k * 10 + 1, i + 1), 'kind': 'text', 'locator': {'page': k * 10 + 1, 'start': off, 'end': off + len(p), 'heading': i == 0}})
            off += len(p) + 2
        (root / 'imports/book').mkdir(parents=True, exist_ok=True)
        (root / 'imports/book' / (cid + '.json')).write_text(json.dumps({'id': cid, 'content': {'text': text}, 'evidence': ev}))
        chapters.append({'chapter_id': cid, 'item': 'book:' + cid, 'title': t, 'page_start': k * 10 + 1, 'page_end': k * 10 + 9, 'auxiliary': False})
    chapters.append({'chapter_id': 'aux', 'item': 'book:aux', 'title': 'Photos', 'page_start': 90, 'page_end': 99, 'auxiliary': True})
    return {'title': 'T', 'authors': ['A'], 'edition_sha256': 'e' * 64, 'chapters': chapters}


class Skeleton(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name); self.book = book(self.root)

    def tearDown(self): self.tmp.cleanup()

    def test_signposts_are_positional(self):
        sp = bs.signposts(self.root, self.book)
        self.assertEqual([c['chapter_id'] for c in sp], ['c0', 'c1', 'c2', 'c3'])  # auxiliary pages excluded
        self.assertEqual([len(c['paragraphs']) for c in sp], [13, 13, 10, 13])  # intro whole; heading dropped; closing chapter longer
        self.assertEqual(sp[2]['paragraphs'][0]['id'], 'pg021-002'); self.assertEqual(sp[2]['paragraphs'][-1]['id'], 'pg021-014')
        s = bs.schema(sp)
        self.assertEqual(set(s['properties']['thesis']['properties']['evidence_ids']['items']['enum']), {p['id'] for c in sp for p in c['paragraphs']})
        self.assertEqual(s['properties']['chapters']['minItems'], 4)

    def test_claims_without_own_or_surviving_citations_are_marked(self):
        sp = bs.signposts(self.root, self.book)
        out = {'central_questions': [{'question': 'q', 'evidence_ids': ['pg001-002']}], 'thesis': {'statement': 't', 'evidence_ids': ['pg999-001']},
               'chapters': [{'chapter_id': 'c0', 'declared_role': 'r', 'relation_to_thesis': 'x', 'evidence_ids': ['pg001-003']},
                            {'chapter_id': 'c1', 'declared_role': 'r', 'relation_to_thesis': 'x', 'evidence_ids': ['pg001-004']},
                            {'chapter_id': 'c2', 'declared_role': 'r', 'relation_to_thesis': 'x', 'evidence_ids': ['pg021-002']}],
               'counterarguments': [], 'not_stated': []}
        def check(item, root):
            if item['id'] == 'c2': raise ValueError('mismatch')
        with patch('book_intake.validate_source', check):
            v = bs.validate(self.root, self.book, sp, out)
        self.assertEqual(out['central_questions'][0]['support'], 'CITED')
        self.assertEqual(out['thesis']['support'], 'UNSUPPORTED')            # an id that was never sent
        self.assertEqual(out['chapters'][1]['support'], 'UNSUPPORTED')       # chapter 1's role cites only the Prologue
        self.assertEqual(out['chapters'][2]['support'], 'UNSUPPORTED')       # its source no longer re-extracts
        self.assertEqual(v['missing_chapters'], ['c3']); self.assertEqual(v['sources_failed'], ['c2'])

    def test_import_starts_one_skeleton_for_a_new_book(self):
        # 11-10: EPUB as well as PDF; importing the book is the authorization.
        calls = []
        with patch.object(bs, 'start', lambda root, ed, **k: calls.append(k) or 'started'):
            self.assertEqual(bs.on_import(self.root, {**self.book, 'format': 'epub'}), 'started')
            d = bs.folder(self.root, 'e' * 64); d.mkdir(parents=True); (d / '1.json').write_text(json.dumps({'status': 'SUCCESS'}))
            self.assertIsNone(bs.on_import(self.root, {**self.book, 'format': 'pdf'}))  # an existing record is kept
        self.assertEqual(calls, [{'user_click': True, 'trigger': 'IMPORT'}])

    def test_deepseek_runs_through_the_shared_provider_route(self):
        sp = bs.signposts(self.root, self.book); seen = {}
        out = {'central_questions': [{'question': 'q', 'evidence_ids': [sp[0]['paragraphs'][0]['id']]}], 'thesis': {'statement': 't', 'evidence_ids': [sp[0]['paragraphs'][0]['id']]},
               'chapters': [{'chapter_id': c['chapter_id'], 'declared_role': 'r', 'relation_to_thesis': 'x', 'evidence_ids': [c['paragraphs'][0]['id']]} for c in sp],
               'counterarguments': [], 'not_stated': []}
        def invoke(text, schema, cfg, run, data=None): seen.update(cfg); return out
        with patch('reader_settings.load', lambda root: {'skeleton_model': 'deepseek'}), patch('book_intake.maps', lambda root: [self.book]), \
             patch('candidate_provider.invoke', invoke), patch('book_intake.validate_source', lambda item, root: None):
            rec = bs.run(self.root, 'e' * 64, user_click=True)
        self.assertEqual(rec['status'], 'SUCCESS')
        self.assertEqual((seen['provider'], seen['model'], seen['max_output_tokens']), ('deepseek', 'deepseek-flash', 16000))

    def test_only_an_explicit_click_runs(self):
        with self.assertRaises(ValueError): bs.run(self.root, 'e' * 64, user_click=False)
        with self.assertRaises(ValueError): bs.start(self.root, 'e' * 64, user_click=None)


if __name__ == '__main__': unittest.main()
