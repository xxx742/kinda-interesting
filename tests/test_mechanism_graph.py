import json
import tempfile
import unittest
from pathlib import Path

import mechanism_graph as mg

P = [{'id': 'p001', 'text': '第一段，谁付钱谁决定。'}, {'id': 'p002', 'text': '第二段讲代理人偏向付钱的人，'}, {'id': 'p003', 'text': '而不是名义上的委托人。'},
     {'id': 'p004', 'text': '第四段无关。'}, {'id': 'p005', 'text': '第五段也无关，但有一句：激励决定行为。'}]


def link(**kw):
    base = {'node_id': 'PP-ch01-claim-2', 'relation': 'INSTANCE', 'title': '谁付钱，代理人就偏向谁', 'abstract_mechanism': 'a', 'material_instance': 'b',
            'evidence_paragraph_ids': ['p002'], 'quote': '代理人偏向付钱的人', 'difference': '', 'question_raised': 'q'}
    return {**base, **kw}


class Validate(unittest.TestCase):
    def test_quote_across_paragraphs_extends_to_adjacent(self):
        fit, links, dropped = mg.validate({'material_fit': {'fit': True, 'reason': ''}, 'connections': [link(quote='付钱的人，而不是名义上的委托人')], 'empty_reason': ''}, P)
        self.assertEqual(links[0]['evidence_paragraph_ids'], ['p002', 'p003'])
        self.assertIn('EVIDENCE_EXTENDED_TO_QUOTE', links[0]['issues'])

    def test_far_quote_is_shown_but_evidence_kept(self):
        fit, links, _ = mg.validate({'material_fit': {'fit': True, 'reason': ''}, 'connections': [link(quote='激励决定行为')], 'empty_reason': ''}, P)
        self.assertEqual(links[0]['evidence_paragraph_ids'], ['p002'])
        self.assertEqual([c['id'] for c in links[0]['context']], ['p002', 'p005'])
        self.assertIn('QUOTE_OUTSIDE_EVIDENCE', links[0]['issues'])

    def test_quote_not_in_source_and_not_fit_drop_links(self):
        _, links, dropped = mg.validate({'material_fit': {'fit': True, 'reason': ''}, 'connections': [link(quote='原文里没有这句')], 'empty_reason': ''}, P)
        self.assertEqual((links, dropped[0]['why']), ([], 'QUOTE_NOT_IN_SOURCE'))
        _, links, dropped = mg.validate({'material_fit': {'fit': False, 'reason': '工程细节'}, 'connections': [link()], 'empty_reason': ''}, P)
        self.assertEqual((links, dropped[0]['why']), ([], 'MATERIAL_NOT_FIT'))

    def test_flags_long_title_and_ciyuan(self):
        _, links, _ = mg.validate({'material_fit': {'fit': True, 'reason': ''}, 'connections': [link(title='这是一个明显超过二十二个字的标题，读者很难一眼读懂它', question_raised='词元投入')], 'empty_reason': ''}, P)
        self.assertEqual(set(links[0]['issues']), {'TITLE_TOO_LONG', 'TERM_CIYUAN'})


class Records(unittest.TestCase):
    def test_review_appends_and_graph_reports_status(self):
        with tempfile.TemporaryDirectory() as d:
            _, links, _ = mg.validate({'material_fit': {'fit': True, 'reason': ''}, 'connections': [link()], 'empty_reason': ''}, P)
            mg.append(d, {'kind': 'RUN', 'run_id': 'r1', 'item': 'a', 'source_revision': 'v1', 'at': '2026-11-08T10:00:00+00:00', 'origin': 'USER_ACTION', 'fit': {'fit': True}, 'links': links})
            mg.review(d, 'a', 'r1', 'L1', 'ACCEPT')
            with self.assertRaises(ValueError):
                mg.review(d, 'a', 'r1', 'L9', 'ACCEPT')
            book = {'_key': 'book:c1', 'kind': 'book', 'title': 'Power and Progress — 1 Control over Technology', '_revision': 'x',
                    'book': {'chapter_title': '1 Control over Technology'},
                    '_analyses': [{'status': 'SUCCESS', 'model': 'm', 'schema_version': 'shared-intelligence-v2', 'generated_at': '1', 'analysis_id': 'an',
                                   'anchors': [{'label': 'one', 'paragraph_ids': []}, {'label': '工资分享', 'paragraph_ids': []}], 'methods': [], 'alternatives': [], 'reversal_conditions': [], 'sections': []}]}
            art = {'_key': 'a', 'kind': 'article', 'title': 'A', '_revision': 'v1', 'source': {'name': 'S'}}
            g = mg.graph(d, [book, art], [], [], [])
            self.assertEqual(g['links'][0]['status'], 'ACCEPTED')
            self.assertIn('PP-ch01-claim-2', g['mechanisms'])
            mg.review(d, 'a', 'r1', 'L1', 'RESET')
            self.assertEqual(mg.graph(d, [book, art], [], [], [])['links'][0]['status'], 'PROPOSED')
            rows = [json.loads(x) for x in mg.path_for(d, 'a').read_text().splitlines()]
            self.assertEqual([r['kind'] for r in rows], ['RUN', 'DECISION', 'DECISION'])


class Generate(unittest.TestCase):
    def test_not_fit_stops_after_first_call(self):
        calls = []

        def invoke(prompt, schema, req):
            calls.append(req['stage'])
            return {'fit': False, 'reason': '主体是工程细节', 'main_argument': ''}
        with tempfile.TemporaryDirectory() as d:
            item = {'_key': 'a', 'kind': 'article', 'title': 'A', '_revision': 'v1', 'content': {'text': '一段\n两段'}}
            row = mg.generate(d, [item], [], [], 'a', invoke, {'model': 'fixture'})
            self.assertEqual(calls, ['fit'])
            self.assertEqual((row['fit']['fit'], row['links']), (False, []))

    def test_chapter_reads_its_paragraphs_and_skips_its_own_book(self):
        # 11-10: a book chapter can look for links; its own book's chapters are never candidates.
        seen = {}

        def chapter(key, edition, title):
            an = {'status': 'SUCCESS', 'model': 'm', 'schema_version': 'shared-intelligence-v2', 'generated_at': '1', 'analysis_id': 'an-' + key,
                  'anchors': [{'label': 'claim', 'paragraph_ids': []}], 'methods': [], 'alternatives': [], 'reversal_conditions': [], 'sections': []}
            text = '标题\n\n第一段正文。\n\n第二段正文。'
            ev = [{'id': 'pg012-001', 'kind': 'text', 'locator': {'start': 0, 'end': 2, 'heading': True}},
                  {'id': 'pg012-002', 'kind': 'text', 'locator': {'start': 4, 'end': 10}}, {'id': 'pg012-003', 'kind': 'text', 'locator': {'start': 12, 'end': 18}}]
            return {'_key': key, 'kind': 'book', 'title': title, '_revision': 'r', 'book': {'edition_sha256': edition, 'chapter_title': title.split(' — ')[1]},
                    'content': {'text': text}, 'evidence': ev, '_analyses': [an]}

        def invoke(prompt, schema, req):
            if req['stage'] == 'fit':
                return {'fit': True, 'reason': '有因果论证', 'main_argument': 'x'}
            seen['nodes'] = schema['properties']['connections']['items']['properties']['node_id']['enum']
            seen['pids'] = schema['properties']['connections']['items']['properties']['evidence_paragraph_ids']['items']['enum']
            return {'material_fit': {'fit': True, 'reason': ''}, 'connections': [], 'empty_reason': '没有'}
        items = [chapter('book:a1', 'E1', 'Alpha — 1 One'), chapter('book:a2', 'E1', 'Alpha — 2 Two'), chapter('book:b1', 'E2', 'Beta — 1 Uno')]
        with tempfile.TemporaryDirectory() as d:
            mg.generate(d, items, [], [], 'book:a1', invoke, {'model': 'fixture'})
        self.assertEqual(seen['pids'], ['pg012-002', 'pg012-003'])
        self.assertTrue(seen['nodes'])
        self.assertTrue(all(n.startswith(mg._book_prefix('Beta')) for n in seen['nodes']), seen['nodes'])


if __name__ == '__main__':
    unittest.main()
