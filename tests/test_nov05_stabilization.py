"""SYNTHETIC Nov 5 stabilization (4393): unsent requests, model switch, labels, usage, book scope, fixtures, GPT-only.
All providers are mocked; no network, no model call."""
import glob, json, unittest
from pathlib import Path
from unittest.mock import patch
import refresh
import model_routes as mr
from candidate_provider import ProviderError, PRE_SEND, pre_send
import test_brief_processing as tbp
fixture = tbp.fixture


class Nov05Brief(unittest.TestCase):
    # Helpers borrowed from test_brief_processing (referenced through the module so that class is not collected twice).
    tearDown, put, run_job, fake = tbp.BriefTests.tearDown, tbp.BriefTests.put, tbp.BriefTests.run_job, tbp.BriefTests.fake

    def setUp(self):
        tbp.BriefTests.setUp(self)
        self.sleep = patch.object(refresh, 'PRE_SEND_RETRY_SECONDS', 0); self.sleep.start()

    def checkpoints(self, job):
        return [json.loads(Path(p).read_text()) for p in sorted(glob.glob(str(self.root / 'workspace/refresh' / job['id'] / '2*.json')))]

    def choose(self, model):
        p = self.root / 'workspace/settings.json'
        v = json.loads(p.read_text()) if p.exists() else {'sources': []}
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(json.dumps({**v, 'screening_model': model}))

    def test_unsent_request_is_retried_once_then_items_stay_pending(self):
        self.put(fixture('a'))
        self.call.side_effect = ProviderError('Provider unreachable before the request was received', PRE_SEND)
        job = self.run_job()
        self.assertEqual(self.call.call_count, 2)  # one batch, sent twice, never more
        self.assertEqual(job['status'], 'WAITING')
        self.assertEqual({t['status'] for t in job['tasks']}, {'PENDING'})
        self.assertEqual(job['tasks'][0]['attempts'], 0)
        self.assertIn('无法连接', job['stage'])
        self.assertTrue(all(c['error_class'] == PRE_SEND for c in job['model_calls']))

    def test_unsent_then_returned_completes_without_counting_an_attempt(self):
        self.put(fixture('a'))
        effects = [ProviderError('reset', PRE_SEND), self.fake]
        self.call.side_effect = lambda *a, **k: (effects.pop(0)(*a, **k) if callable(effects[0]) and not isinstance(effects[0], Exception) else (_ for _ in ()).throw(effects.pop(0)))
        job = self.run_job()
        self.assertEqual(self.call.call_count, 2)
        self.assertEqual(job['counts']['done'], 1)

    def test_failure_after_send_is_not_resent_and_a_new_model_retries_it(self):
        self.put(fixture('a'))
        self.call.side_effect = ValueError('Wire schema mismatch')
        first = self.run_job()
        self.assertEqual(self.call.call_count, 1)
        self.assertEqual(first['tasks'][0]['status'], 'FAILED')
        self.assertEqual(first['tasks'][0]['failed_config']['model'], 'deepseek-flash')
        self.assertEqual(first['tasks'][0]['error_class'], 'VALIDATION')
        # Same model, next update: the failure is reported, not resent.
        again = self.run_job(); self.assertEqual(self.call.call_count, 1); self.assertEqual(again['tasks'][0]['status'], 'FAILED')
        # The user switches Screening to Sol 6.2: the next update sends the failed item to Sol, once.
        self.call.side_effect = self.fake; self.choose('sol61')
        switched = self.run_job()
        self.assertEqual(self.call.call_count, 2)
        self.assertEqual(self.call.call_args[0][2]['model'], 'gpt-6.2-sol')
        self.assertEqual(switched['tasks'][0]['status'], 'DONE')
        self.assertEqual(switched['tasks'][0]['previous_failure']['model'], 'deepseek-flash')
        self.assertTrue(any(c['stage'] == '短预览初筛 · Sol 6.2' for c in self.checkpoints(switched)))
        self.assertFalse(any('DeepSeek' in c['stage'] for c in self.checkpoints(switched)))
        saved = json.loads(next((self.root / 'insight-results').glob('quick-*.json')).read_text())
        self.assertEqual(saved['provider'], 'codex-cli')  # the record names the provider that answered

    def test_screen_schema_lists_only_the_sent_evidence_ids(self):
        self.put(fixture('a'))
        seen = []
        def capture(prompt, schema, c, run, **kw):
            seen.append(schema['properties']['results']['items']['properties']['evidence_ids']['items'])
            return self.fake(prompt, schema, c, run, **kw)
        self.call.side_effect = capture
        self.run_job()
        self.assertTrue(seen[0]['enum'])
        self.assertTrue(all(i.startswith('p') and '-' not in i and ' ' not in i for i in seen[0]['enum']))

    def test_parallel_waves_send_each_item_once(self):
        for n in range(15): self.put(fixture('w' + str(n)))
        with patch.object(refresh, 'SCREEN_PARALLEL', 3):
            job = self.run_job()
        self.assertEqual(self.call.call_count, -(-15 // refresh.SCREEN_BATCH))  # 15 items, batches of SCREEN_BATCH (5 since 12-10 T3), three at a time
        self.assertEqual(job['counts']['done'], 15)
        sent = [rid for c in self.call.call_args_list for rid in __import__('re').findall(r'"record_id": "([^"]+)"', c[0][0])]
        self.assertEqual(len(sent), len(set(sent)))

    def test_recommendations_get_quick_automatically_when_enabled(self):
        for n in range(3): self.put(fixture('p' + str(n)))
        with patch.object(refresh, 'PICK_QUICK', True):
            job = self.run_job()
        picks = [t for t in job['tasks'] if t.get('automatic') == 'PICK']
        self.assertTrue(picks)
        self.assertEqual({t['stage'] for t in picks}, {'QUICK'})
        self.assertEqual({t['status'] for t in picks}, {'DONE'})
        self.assertEqual(job['pick_counts'], {'total': len(picks), 'done': len(picks), 'failed': 0})  # the chip's own stage
        again = self.run_job()  # a Quick that exists is reused, never re-sent
        self.assertFalse([t for t in again['tasks'] if t.get('automatic') == 'PICK'])

    def test_pick_quick_batches_three_picks_per_call(self):
        """12-10 T2 (user approved): picks share a full-Quick call, up to PICK_BATCH each."""
        for n in range(6): self.put(fixture('b' + str(n)))
        with patch.object(refresh, 'PICK_QUICK', True):
            before = self.call.call_count; job = self.run_job()
        picks = [t for t in job['tasks'] if t.get('automatic') == 'PICK']
        quick_calls = [c for c in self.call.call_args_list[before:] if '为精选内容写Quick Insight' in c[0][0]]
        self.assertGreater(len(picks), 1, len(picks))
        self.assertEqual(len(quick_calls), -(-len(picks) // refresh.PICK_BATCH))
        self.assertTrue(all(len(__import__('re').findall(r'"record_id": "', c[0][0])) <= refresh.PICK_BATCH for c in quick_calls))
        self.assertEqual({t['status'] for t in picks}, {'DONE'})

    def test_codex_command_carries_the_lean_instruction(self):
        import codex_backend as cb
        args = cb.command('/x/codex', '/tmp/w', Path('/tmp/r'), cb.MODEL)
        self.assertIn('include_environment_context=false', args)
        self.assertTrue(any(a.startswith('instructions=') for a in args))

    def test_legacy_unsent_failure_record_is_not_an_attempt(self):
        self.assertTrue(pre_send({'reason': 'Provider/JSON validation failed: <urlopen error [Errno 54] Connection reset by peer>; no retry'}))
        self.assertFalse(pre_send({'reason': 'Some Quick results rejected; valid peers preserved: x: Model source identity/hash/evidence mismatch'}))

    def test_codex_usage_is_counted(self):
        self.put(fixture('a'))
        def fake(prompt, schema, c, run, **kw):
            out = self.fake(prompt, schema, c, run, **kw)
            Path(run, 'execution.json').write_text(json.dumps({'status': 'RETURNED', 'requested': c, 'usage': {'input_tokens': 22000, 'output_tokens': 900}}))
            return out
        self.call.side_effect = fake
        job = self.run_job()
        self.assertEqual((job['metrics']['usage']['input_tokens'], job['metrics']['usage']['output_tokens']), (22000, 900))


class Nov05Contracts(unittest.TestCase):
    def test_book_payload_is_extracted_text_not_asr(self):
        import candidate_deep_interface as ci
        text = 'Productivity rises. Wages may not.'
        item = {'kind': 'book', 'id': 'b', 'title': 'T', 'book': {'format': 'pdf'}, 'source': {'system': 'book', 'record_id': 'book:b'},
                'content': {'text': text, 'sha256': 'x'}, 'evidence': [{'id': 'pg001-001', 'kind': 'text', 'locator': {'start': 0, 'end': len(text), 'page': 1}}]}
        with patch('source_locations.prompt_catalog', return_value=[]), patch('source_locations.revision', return_value='r'):
            payload = ci.source_payload(item)
        self.assertEqual(payload['evidence_scope'], 'BOOK_TEXT_EXTRACTED')
        self.assertIn('不是机器转录', payload['source_boundary'])
        self.assertNotIn('transcript_context', payload)

    def test_fixture_output_never_enters_the_catalog(self):
        from framework_knowledge import catalog
        method = {'id': 'm1', 'name': '【测试夹具，不是模型】方法'}
        real = {'analysis_id': 'real', 'schema_version': 'shared-intelligence-v2', 'status': 'SUCCESS', 'model': 'gpt-6.2-sol', 'methods': [dict(method, name='真实方法')]}
        fake = {'analysis_id': 'fx', 'schema_version': 'shared-intelligence-v2', 'status': 'SUCCESS', 'model': 'test-fixture', 'test_fixture': True, 'methods': [method]}
        items = [{'_key': 'a', 'kind': 'article', 'id': 'a', '_revision': 'r', '_analyses': [real, fake]}]
        saved = [{'framework_id': 'f', 'item': 'a', 'parent_analysis_id': 'fx', 'parent_analysis': fake, 'framework': method, 'source_snapshot': {'content': {'sha256': 'x'}}}]
        with patch('framework_knowledge.revision', return_value='r'):
            nodes = catalog(items, saved)
        self.assertEqual(sorted(nodes), ['method:real:m1'])

    def test_cross_language_lead_quotes_the_methods_own_span(self):
        import connection_discovery as cd
        text = 'Productivity rose, but wages did not follow.'
        node = {'id': 'method:a:m1', 'source_revision': 'r', '_framework': {'evidence': [{'source_locator': {'paragraph_id': 'pg001-001'}}]},
                '_source': {'content': {'text': text, 'sha256': 'x'}, 'evidence': [{'id': 'pg001-001', 'kind': 'text', 'locator': {'start': 0, 'end': len(text)}}]}}
        q = cd.quote_for(node, ['工资', '收益'])  # Chinese method terms never occur in the English source
        self.assertEqual((q['paragraph_id'], q['basis'], q['quote']), ('pg001-001', 'METHOD_CITED_SPAN', text))
        self.assertIsNone(cd.quote_for({**node, '_framework': {}}, ['工资']))  # nothing cited: no lead, never a guess

    def test_gpt_defaults_leave_deepseek_available(self):
        with patch.object(mr, 'GPT_ONLY', True), patch('reader_settings.models', return_value=[{'id': 'deepseek', 'secret_present': True}]), \
             patch('codex_backend.deep_capability', return_value={'can_invoke': True}), \
             patch.object(mr, 'evidence', return_value={('deepseek-flash', 'daily-brief-screen-v1'): ['r1']}):
            cells = {(c['model'], c['stage']): c for c in mr.matrix('unused')['cells']}
            self.assertEqual(cells[('deepseek', 'screening')]['status'], 'VERIFIED')  # not used by default, not switched off
            self.assertEqual(cells[('deepseek', 'screening')]['runs'], 1)
            mr.selectable('unused', 'screening', 'deepseek')
        self.assertEqual(mr.label_for({'model': 'gpt-6-luna'}), 'Luna 6')


if __name__ == '__main__':
    unittest.main()


class FocusStage(unittest.TestCase):
    """Recommendation selection is a Settings stage (2026-11-06); the old environment variable is only its default."""
    def test_focus_model_comes_from_settings_then_environment(self):
        import tempfile, os, focus_brief
        with tempfile.TemporaryDirectory() as tmp, patch('update_preset.UPDATE_PRESET', None), patch.dict(os.environ, {'PERSONAL_INSIGHT_FOCUS_MODEL': 'luna56'}):
            self.assertEqual(focus_brief.focus_model(tmp), 'luna')
            (Path(tmp) / 'workspace').mkdir(); (Path(tmp) / 'workspace/settings.json').write_text(json.dumps({'focus_model': 'sol61'}))
            self.assertEqual(focus_brief.focus_model(tmp), 'sol61')

    def test_focus_records_count_as_evidence_and_deepseek_is_selectable(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / 'focus-brief/selections'; d.mkdir(parents=True)
            (d / 'a.json').write_text(json.dumps({'schema_version': 'focus-brief-v1', 'origin': {'kind': 'MODEL_RUN', 'model': 'luna'}}))
            (d / 'b.json').write_text(json.dumps({'schema_version': 'focus-brief-v1', 'origin': {'kind': 'MODEL_RUN', 'model': 'deterministic-fixture'}}))
            self.assertEqual(len(mr.evidence(tmp)[(mr.MODEL_ID['luna'], 'focus-brief-v1')]), 1)
        auth = {m: {'ok': True} for m in mr.MODELS}
        # DeepSeek can be chosen for recommendation selection; until it has run here it is connected but unverified.
        self.assertEqual(mr.cell('deepseek', 'focus', auth, {})['status'], 'IMPLEMENTED_UNVERIFIED')
        self.assertEqual(mr.config('deepseek', 'focus')['provider'], 'deepseek')

    def test_one_choice_sets_recommendation_and_picks_quick(self):
        import tempfile, reader_settings as rs
        with tempfile.TemporaryDirectory() as tmp, patch.object(mr, 'selectable', lambda root, stage, model: {}):
            rs.save(tmp, {'action': 'model', 'focus_model': 'sol61', 'quick_model': 'sol61'})
            stored = rs.load(tmp)
            self.assertEqual((stored['focus_model'], stored['quick_model']), ('sol61', 'sol61'))


class BookExtraction(unittest.TestCase):
    """Figures by numbered caption in an outline-named photo section; back matter listed in print but absent here."""
    def test_figures_and_missing_back_matter(self):
        import book_pdf
        pages = ['CONTENTS\nPrologue\nBibliographic Essay\nIndex\n', 'text', '1. A canal digger.\n', '  2. A long caption that\n  wraps onto a second line.\n']
        bounds = [{'label': 'Prologue', 'page': 2}, {'label': 'Photos', 'page': 3}]
        figs = book_pdf._figures(pages, bounds)
        self.assertEqual([(f['id'], f['page']) for f in figs], [('fig001', 3), ('fig002', 4)])
        self.assertEqual(figs[1]['caption'], 'A long caption that wraps onto a second line.')
        self.assertEqual(book_pdf._back_matter(pages, [{'label': 'Prologue'}, {'label': 'Index'}]), ['Bibliographic Essay'])
        self.assertEqual(book_pdf._note_markers(['a claim.12 next', 'no markers here']), 1)
