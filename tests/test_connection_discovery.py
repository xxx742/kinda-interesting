"""Deterministic fixtures for user-initiated connection discovery. SYNTHETIC data only; no model, no network."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import connection_discovery as cd
import connection_semantic as cs
from framework_knowledge import catalog, evidence_error, project


def source(key, paragraphs, revision='r1'):
    text, evidence, at = '', [], 0
    for i, p in enumerate(paragraphs):
        evidence.append({'id': f'p{i}', 'kind': 'text', 'locator': {'start': at, 'end': at + len(p)}})
        text += p + '\n'; at = len(text)
    return {'_key': key, 'id': key, 'kind': 'article', '_revision': revision, 'title': key,
            'content': {'text': text, 'sha256': hashlib.sha256(text.encode()).hexdigest()}, 'evidence': evidence}


def item(key, paragraphs, methods, revision='r1'):
    x = source(key, paragraphs, revision)
    x['_analyses'] = [{'schema_version': 'shared-intelligence-v1', 'status': 'SUCCESS', 'analysis_id': 'A-' + key, 'methods': methods}]
    return x


RISK = ['风险分层决定权限边界，权限边界决定责任归属。', '风险较高的动作需要人工复核，责任归属必须明确。']
AUTO = ['自动化的边界取决于风险和责任：风险越高，越需要人工复核。', '责任归属不清时，权限边界应当收紧。']
FOOD = ['豆豉鲮鱼罐头的口味变化很慢。', '工厂的产量和口味都很稳定。']
M = lambda name, text: {'id': 'M1', 'name': name, 'mechanism': text, 'conditions': text}


class Discovery(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.items = [item('a', RISK, [M('风险分层的权限递进', '风险分层 权限边界 责任归属 人工复核 风险分层 权限边界 责任归属 人工复核')]),
                      item('b', AUTO, [M('风险与责任导向的自动化边界', '风险 责任归属 权限边界 人工复核 自动化 风险 责任归属 权限边界 人工复核 自动化')]),
                      item('c', FOOD, [M('罐头口味', '口味 产量 稳定 口味 产量 稳定')])]
        self.knowledge = {'relationships': []}

    def run_find(self, items=None):
        cd.find(self.root, items or self.items, [], self.knowledge, 'a')
        return cd.runs(self.root, 'a')[-1]

    def refresh(self, items):
        return cd.refresh(self.root, items, [], self.knowledge, 'a')

    def test_precheck_is_cheap_and_writes_nothing(self):
        nodes = catalog(self.items, [])
        pre = cd.preliminary(nodes, 'a')
        self.assertEqual([p['b'] for p in pre['pairs']], ['method:A-b:M1'])
        self.assertIn('责任', pre['pairs'][0]['shared_terms'])
        self.assertEqual(pre['model_calls'], 0)
        self.assertFalse((self.root / cd.FOLDER).exists())

    def test_find_records_grounded_candidates_that_never_promote(self):
        row = self.run_find()
        self.assertEqual(row['model_calls'], 0); self.assertEqual(row['initiated_by'], 'USER_ACTION')
        [c] = row['candidates']
        self.assertEqual((c['status'], c['user_confirmed'], c['saved'], c['relation_type']), ('SYSTEM_CANDIDATE', False, False, None))
        nodes = catalog(self.items, [])
        for e in c['evidence']:
            self.assertIsNone(evidence_error(e, nodes), 'every quote is exact and inside its paragraph')
        self.assertEqual({e['node_id'] for e in c['evidence']}, {c['a']['id'], c['b']['id']})

    def test_a_saved_method_is_one_endpoint_and_never_a_duplicate_pair(self):
        # Item b's method is also a Saved Framework: the catalog holds saved:Fb and method:A-b:M1 for one framework.
        b = self.items[1]
        saved = [{'framework_id': 'Fb', 'item': 'b', 'parent_analysis_id': 'A-b', 'source_snapshot': b, 'framework': b['_analyses'][0]['methods'][0]}]
        nodes = catalog(self.items, saved)
        self.assertEqual(cd.canonical(nodes)['method:A-b:M1'], 'saved:Fb')
        pre = cd.preliminary(nodes, 'a')
        self.assertEqual([(p['a'], p['b']) for p in pre['pairs']], [('method:A-a:M1', 'saved:Fb')], 'one lead, named by the saved entry')
        found = cd.compare(nodes, 'a')
        self.assertEqual([c['b']['id'] for c in found], ['saved:Fb'])
        # Seen from b, the own side is the saved entry, so the lead is incident to the Saved Framework the reader selects.
        self.assertEqual({p['a'] for p in cd.preliminary(nodes, 'b')['pairs']}, {'saved:Fb'})
        # A stored relationship recorded on the twin still counts as the same pair.
        self.assertEqual(cd.preliminary(nodes, 'a', [('method:A-a:M1', 'method:A-b:M1')])['pairs'], [])

    def test_every_own_object_keeps_its_own_leads(self):
        # The first method overlaps strongly with six targets; the second weakly with one. A page-wide top five would hide it.
        strong = '风险分层 权限边界 责任归属 人工复核 风险分层 权限边界 责任归属 人工复核'
        weak = '工厂 口味 产量 稳定 工厂 口味 产量 稳定'
        targets = [item(f't{i}', RISK, [M(f'目标{i}', strong)]) for i in range(6)] + [item('food', FOOD, [M('罐头口味', weak)])]
        page = item('a', RISK + FOOD, [M('强', strong), {**M('弱', weak), 'id': 'M2'}])
        nodes = catalog([page, *targets], [])
        pre = cd.preliminary(nodes, 'a')
        by = lambda a: [p['b'] for p in pre['pairs'] if p['a'] == a]
        self.assertEqual(len(by('method:A-a:M1')), cd.LIMIT)
        self.assertEqual(by('method:A-a:M2'), ['method:A-food:M1'])

    def test_existing_stored_relation_is_not_rediscovered(self):
        self.knowledge = {'relationships': [{'id': 'r', 'type': 'DEEPENS', 'a': {'id': 'method:A-a:M1'}, 'b': {'id': 'method:A-b:M1'}, 'binding_valid': True}]}
        self.assertEqual(self.run_find()['candidates'], [])

    def test_repeated_find_and_unchanged_refresh_add_no_duplicate_snapshots(self):
        self.run_find()
        again = cd.find(self.root, self.items, [], self.knowledge, 'a')
        self.assertFalse(again['changed']); self.assertIn('没有新的或变化的线索', again['message'])
        same = self.refresh(self.items)
        self.assertFalse(same['changed']); self.assertIn('没有新增记录', same['message'])
        self.assertEqual(len(cd.runs(self.root, 'a')), 1)

    def test_refresh_detects_revision_change_keeps_history_and_reports_changes(self):
        first = self.run_find()
        # Source b is re-imported with a new revision: the stored lead no longer binds.
        changed = [self.items[0], item('b', AUTO, self.items[1]['_analyses'][0]['methods'], revision='r2'), self.items[2]]
        view = cd.view(self.root, changed, [], self.knowledge, 'a')
        self.assertFalse(view['latest']['candidates'][0]['binding_valid'])
        self.assertIn('来源版本不匹配', view['latest']['candidates'][0]['issues'])
        out = self.refresh(changed)
        self.assertTrue(out['changed']); self.assertEqual(out['diff']['rebound'], [first['candidates'][0]['id']])
        second = cd.runs(self.root, 'a')[-1]
        self.assertEqual(second['candidates'][0]['b']['source_revision'], 'r2')
        lines = cd.path_for(self.root, 'a').read_text().splitlines()
        self.assertEqual(len(lines), 2); self.assertEqual(json.loads(lines[0])['run_id'], first['run_id'], 'earlier runs are never rewritten')
        # The match disappears entirely: reported as stale, not silently removed.
        gone = [self.items[0], item('b', FOOD, [M('无关', '口味 产量 稳定 口味 产量 稳定')], revision='r3'), self.items[2]]
        third = self.refresh(gone)
        self.assertEqual(third['diff']['stale'], [first['candidates'][0]['id']]); self.assertEqual(cd.runs(self.root, 'a')[-1]['candidates'], [])

    def test_item_without_knowledge_objects_is_refused(self):
        with self.assertRaises(ValueError):
            cd.find(self.root, [source('z', FOOD)], [], self.knowledge, 'z')


class Semantic(Discovery):
    """P2 with deterministic fixtures only: no model is called."""
    def semantic(self, invoke=cs.fixture):
        lead = self.run_find()['candidates'][0]['id']
        row = cs.compare(self.root, self.items, [], 'a', [lead], invoke, {'provider': 'fixture', 'model': 'deterministic-fixture-v1'})
        cd.append(self.root, row); return row

    def test_valid_result_can_be_saved_as_unconfirmed_relationship(self):
        row = self.semantic(); [r] = row['results']
        self.assertEqual((r['verdict'], r['status'], r['user_confirmed']), ('MEANINGFUL', 'VALID', False))
        self.assertEqual(row['model_calls'], 0, 'fixture runs are never counted as model calls')
        cs.review(self.root, self.items, [], self.knowledge, 'a', row['run_id'], 'P1', 'SAVE')
        stored = project(self.items, [], self.root)
        [rel] = stored['relationships']
        self.assertTrue(rel['binding_valid']); self.assertFalse(rel['user_confirmed']); self.assertEqual(rel['origin'], 'USER_SAVED_SEMANTIC_CANDIDATE')
        self.assertEqual(stored['diagnostics'], [])
        with self.assertRaises(ValueError): cs.review(self.root, self.items, [], stored, 'a', row['run_id'], 'P1', 'REJECT')

    def test_fabricated_quotes_are_dropped_and_block_saving(self):
        def model(prompt, schema, req):
            p = req['pairs'][0]
            return {'pairs': [{'pair_id': 'P1', 'verdict': 'MEANINGFUL', 'relation_type': 'DEEPENS', 'direction': 'A_TO_B', 'explanation': 'x', 'shared_mechanism': 'x',
                               'differences': 'x', 'limits': 'x', 'uncertainties': 'x', 'challenge': [],
                               'support': [{'side': 'A', 'paragraph_id': p['paragraphs']['A'][0]['id'], 'quote': '来源里没有这句话', 'why': ''},
                                           {'side': 'B', 'paragraph_id': 'p999', 'quote': '风险', 'why': ''}]}]}
        row = self.semantic(model); [r] = row['results']
        self.assertEqual((r['status'], r['dropped_citations'], r['support']), ('UNSUPPORTED', 2, []))
        with self.assertRaises(ValueError): cs.review(self.root, self.items, [], self.knowledge, 'a', row['run_id'], 'P1', 'SAVE')

    def test_no_meaningful_relationship_is_a_normal_result_and_reject_only_records(self):
        def model(prompt, schema, req):
            self.assertIn('共同词汇本身不构成关系', prompt)
            return {'pairs': [{'pair_id': 'P1', 'verdict': 'NO_MEANINGFUL_RELATIONSHIP', 'relation_type': 'NONE', 'direction': 'NONE', 'explanation': '只是用词相近', 'shared_mechanism': '无',
                               'differences': '无', 'limits': '无', 'uncertainties': '无', 'support': [], 'challenge': []}]}
        row = self.semantic(model)
        self.assertEqual(row['results'][0]['status'], 'NO_MEANINGFUL_RELATIONSHIP')
        cs.review(self.root, self.items, [], self.knowledge, 'a', row['run_id'], 'P1', 'REJECT')
        self.assertFalse((self.root / 'framework-relations').exists())
        view = cd.view(self.root, self.items, [], self.knowledge, 'a')
        self.assertEqual(view['semantic'][0]['results'][0]['review']['decision'], 'REJECT')

    def echoed_ids(self, prefix):
        """A model that echoes the prompt's paragraph label, as the real Luna run of 2026-10-31 did (`A:p0063`)."""
        def model(prompt, schema, req):
            p = req['pairs'][0]; cite = lambda k: {'side': k, 'paragraph_id': prefix(k) + p['paragraphs'][k][0]['id'], 'quote': p['paragraphs'][k][0]['text'][:12], 'why': ''}
            return {'pairs': [{'pair_id': 'P1', 'verdict': 'MEANINGFUL', 'relation_type': 'DEEPENS', 'direction': 'A_TO_B', **{k: 'x' for k in cs.TEXT},
                               'support': [cite('A'), cite('B')], 'challenge': []}]}
        return model

    def test_side_prefixed_paragraph_ids_are_grounded(self):
        [r] = self.semantic(self.echoed_ids(lambda k: k + ':'))['results']
        self.assertEqual((r['status'], r['dropped_citations']), ('VALID', 0))
        self.assertTrue(all(':' not in e['paragraph_id'] for e in r['support']))

    def test_prefix_naming_the_other_side_is_refused(self):
        [r] = self.semantic(self.echoed_ids(lambda k: ('B' if k == 'A' else 'A') + ':'))['results']
        self.assertEqual((r['status'], r['dropped_citations']), ('UNSUPPORTED', 2))

    def test_schema_only_offers_the_paragraphs_in_the_prompt(self):
        seen = {}
        def model(prompt, schema, req):
            seen['ids'] = schema['properties']['pairs']['items']['properties']['support']['items']['properties']['paragraph_id']['enum']
            self.assertNotIn('[A:', prompt); return cs.fixture(prompt, schema, req)
        self.semantic(model)
        self.assertEqual(seen['ids'], sorted({'p0', 'p1'}))

    def test_revalidation_rechecks_the_stored_response_without_a_model_call(self):
        lead = self.run_find()['candidates'][0]['id']
        def receipted(prompt, schema, req):
            out = {'pairs': [{'pair_id': 'P1', 'verdict': 'MEANINGFUL', 'relation_type': 'DEEPENS', 'direction': 'A_TO_B', **{k: 'x' for k in cs.TEXT}, 'challenge': [],
                              'support': [{'side': k, 'paragraph_id': f'{k}:' + req['pairs'][0]['paragraphs'][k][0]['id'], 'quote': req['pairs'][0]['paragraphs'][k][0]['text'][:10], 'why': ''} for k in 'AB']}]}
            d = self.root / cs.RECEIPTS / ('t-' + req['prompt_sha256'][:8]); d.mkdir(parents=True)
            (d / 'execution.json').write_text(json.dumps({'prompt_sha256': req['prompt_sha256']})); (d / 'response.json').write_text(json.dumps(out))
            return out
        row = cs.compare(self.root, self.items, [], 'a', [lead], receipted, {'provider': 'codex-cli', 'model': 'm'})
        # Simulate the record written by the earlier validator, which dropped every citation.
        row['results'][0].update(status='UNSUPPORTED', support=[], dropped_citations=2); cd.append(self.root, row)
        again = cs.revalidate(self.root, self.items, [], 'a', row['run_id']); cd.append(self.root, again)
        [r] = again['results']
        self.assertEqual((again['model_calls'], again['revalidation_of'], r['status'], r['dropped_citations']), (0, row['run_id'], 'VALID', 0))
        lines = cd.path_for(self.root, 'a').read_text().splitlines()
        self.assertEqual(json.loads(lines[1])['results'][0]['status'], 'UNSUPPORTED', 'the original record is kept as it was')
        with self.assertRaises(ValueError): cs.revalidate(self.root, self.items, [], 'a', row['run_id'])
        cs.review(self.root, self.items, [], self.knowledge, 'a', again['run_id'], 'P1', 'SAVE')
        self.assertFalse(project(self.items, [], self.root)['relationships'][0]['user_confirmed'])

    def test_revalidation_refuses_when_offered_paragraphs_cannot_be_reproduced(self):
        lead = self.run_find()['candidates'][0]['id']
        row = cs.compare(self.root, self.items, [], 'a', [lead], cs.fixture, {'provider': 'codex-cli', 'model': 'm'}); cd.append(self.root, row)
        changed = [item('a', RISK + ['新增一段。'], self.items[0]['_analyses'][0]['methods']), *self.items[1:]]
        with self.assertRaises(ValueError): cs.revalidate(self.root, changed, [], 'a', row['run_id'])

    def test_legacy_prompt_is_reproducible(self):
        nodes = catalog(self.items, []); [c] = self.run_find()['candidates']
        self.assertIn('[A:p0]', cs.request(nodes, [c], legacy=True)['prompt'])
        self.assertIn('该侧给出的编号，', cs.request(nodes, [c], legacy=True)['prompt'])


if __name__ == '__main__':
    unittest.main()
