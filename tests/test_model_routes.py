"""Model matrix: status comes from authorization and on-machine records, never from a name. No model call."""
import json, os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
import model_routes as mr
import codex_backend as cb

AUTH = {'deepseek': {'ok': True, 'message': 'key'}, 'luna56': {'ok': True, 'message': 'ok'}, 'luna': {'ok': False, 'message': 'denied'}, 'sol61': {'ok': True, 'message': 'ok'}, 'hydrogen': {'ok': True, 'message': ''}, 'hydrogen_low': {'ok': False, 'message': '额度已用完'}}


class Routes(unittest.TestCase):
    def test_status_needs_a_record_on_the_current_contract(self):
        seen = {('gpt-6.2-sol', 'shared-intelligence-v2'): ['r1'], ('gpt-5.6-luna', 'shared-intelligence-v1'): ['old']}
        with patch.object(mr, 'authorization', return_value=AUTH), patch.object(mr, 'evidence', return_value=seen), patch.object(cb, 'app_cli_installed', return_value=True):
            cells = {(c['model'], c['stage']): c for c in mr.matrix('unused')['cells']}
        self.assertEqual(cells[('sol61', 'deep')]['status'], 'VERIFIED')
        legacy = mr.cell('luna56', 'deep', AUTH, seen)
        self.assertEqual(legacy['status'], 'IMPLEMENTED_UNVERIFIED')
        self.assertEqual(legacy['older_contracts'], ['shared-intelligence-v1'])
        self.assertEqual({m for m, _ in cells}, {'sol61', 'deepseek', 'hydrogen'})

    def test_fixture_and_failed_records_are_not_evidence(self):
        with tempfile.TemporaryDirectory() as root:
            d = Path(root) / 'insight-results'; d.mkdir()
            (d / 'a.json').write_text(json.dumps({'status': 'SUCCESS', 'model': 'gpt-6-luna', 'method_version': 'shared-intelligence-v2', 'test_fixture': True}))
            (d / 'b.json').write_text(json.dumps({'status': 'READ_ONLY_NOT_ADOPTED', 'model': 'gpt-6-luna', 'method_version': 'shared-intelligence-v2'}))
            (d / 'c.json').write_text(json.dumps({'status': 'SUCCESS', 'model': 'deepseek-flash', 'method_version': 'daily-brief-screen-v1'}))
            self.assertEqual(mr.evidence(root), {('deepseek-flash', 'daily-brief-screen-v1'): ['c.json']})

    def test_unauthorized_route_cannot_be_selected(self):
        with patch.object(mr, 'authorization', return_value=AUTH), patch.object(mr, 'evidence', return_value={}):
            with self.assertRaisesRegex(ValueError, 'Luna 6'):
                mr.selectable('unused', 'quick', 'luna')
            self.assertEqual(mr.selectable('unused', 'quick', 'sol61')['status'], 'IMPLEMENTED_UNVERIFIED')

    def test_brief_stage_config_follows_settings_and_requires_a_channel(self):
        import insight_runtime as ir
        with tempfile.TemporaryDirectory() as root:
            with patch('model_routes._has_deepseek_key', return_value=False), patch('codex_backend.deep_capability', return_value={'can_invoke': False}), patch('agy_backend.capability', return_value={'available': False}):
                self.assertIsNone(ir.stage_config('screening', root, use_preset=False))
            (Path(root) / 'workspace').mkdir()
            with patch('reader_settings.load', return_value={'screening_model': 'sol61', 'quick_model': 'luna56'}):
                s, q = ir.stage_config('screening', root, use_preset=False), ir.stage_config('quick', root, use_preset=False)
            self.assertEqual((s['provider'], s['model'], s['method'], s['analysis_strategy'], s['user_click']), ('codex-cli', 'gpt-6.2-sol', 'daily-brief-screen-v1', 'daily-brief-screen-v1', True))
            self.assertEqual(q['method'], 'daily-brief-reader-v4')
            # A different model is a different cache identity: switching never reuses another model's result.
            self.assertNotEqual(s, ir.screen_config())  # the config is part of the cache key
            self.assertIn('daily-brief-screen-v1', cb.MANUAL_STRATEGIES)

    def test_deepseek_deep_v2_uses_the_api_adapter_and_needs_authorization(self):
        import candidate_clicks as clicks
        import shared_intelligence_v2 as si
        item = {'_key': 'TEST:a', '_revision': 'r1', 'kind': 'article', 'id': 'a', 'source': {'system': 'Test', 'record_id': 'TEST:a'}, 'content': {'text': 'x', 'sha256': 'y'}, 'evidence': []}
        body = {'contract': si.VERSION, 'provider_choice': 'deepseek', 'thinking_objective': 'open_discovery', 'decision_context': {}}
        with tempfile.TemporaryDirectory() as root:
            with patch.object(mr, 'authorization', return_value={**AUTH, 'deepseek': {'ok': False, 'message': 'no key'}}):
                with self.assertRaisesRegex(ValueError, 'DeepSeek 未授权'):
                    clicks.start(root, item, body)
            seen = {}
            def fake(item, cfg, **kw):
                seen.update(cfg); return {'status': 'READ_ONLY_NOT_ADOPTED', 'text': 'x'}
            with patch.object(mr, 'authorization', return_value=AUTH), patch('candidate_clicks.deep_insight', side_effect=fake):
                job = clicks.start(root, item, body); time.sleep(.2)
            self.assertEqual((job['provider'], seen['provider'], seen['analysis_strategy']), ('deepseek', 'deepseek', si.VERSION))


if __name__ == '__main__':
    unittest.main()


def test_matrix_lists_only_configured_channels(tmp_path, monkeypatch):
    import api_channel
    import reader_settings as rs
    api = api_channel.normalize({'service': 'gemini', 'model': 'fake-api-model'})
    monkeypatch.setattr(rs, 'model_settings', lambda *_: {'api_model': api})
    monkeypatch.setattr(rs, 'models', lambda _: [])
    monkeypatch.setattr(mr, '_has_deepseek_key', lambda *a, **k: False)
    monkeypatch.setattr('agy_backend.capability', lambda _: {'available': False, 'message': ''})
    monkeypatch.setattr(mr, 'evidence', lambda _: {})
    for label, deepseek, api_key, local_cli, expected in (
        ('全无', False, False, False, []),
        ('只有 DeepSeek', True, False, False, ['deepseek']),
        ('只有 API 模型', False, True, False, ['api']),
        ('本机有 Codex', False, False, True, ['luna', 'sol61']),
    ):
        monkeypatch.setattr(rs, 'models', lambda _, ds=deepseek: [{'id': 'deepseek', 'secret_present': ds}])
        monkeypatch.setattr(api_channel, 'key_status', lambda *_, configured=api_key: {'set': configured})
        monkeypatch.setattr(cb, 'app_cli_installed', lambda installed=local_cli: installed)
        monkeypatch.setattr(cb, 'deep_capability', lambda *_, ready=local_cli: {'can_invoke': ready})
        matrix = mr.matrix(tmp_path)
        assert [x['id'] for x in matrix['models']] == expected
        print(label, expected)
        if api_key:
            assert matrix['models'][0]['label'] == 'fake-api-model'
            assert all(mr.selectable(tmp_path, stage, 'api')['status'] == 'IMPLEMENTED_UNVERIFIED'
                       for stage in (*api_channel.STAGES, 'skeleton'))


def test_card_and_attach_evidence_from_json_and_sqlite(tmp_path):
    import sqlite3
    from storage import research

    card = {'marker': 'AI_INTERPRETATION', 'origin': 'GENERATED', 'model': 'hydrogen_low'}
    audit = {'marker': 'AI_INTERPRETATION', 'model': 'gemini-4-hydrogen-medium',
             'rule': mr.CONTRACT['attach'][0], 'result': {'status': 'DONE'}}
    docs = {
        'youdianyisi/cards/real.json': card,
        'youdianyisi/cards/agent.json': {**card, 'agent_test': True},
        'youdianyisi/cards/fixture.json': {**card, 'test_fixture': True},
        'youdianyisi/cards/old-sol.json': {**card, 'model': 'gpt-6.1-sol'},
        'youdianyisi/cards/old-luna.json': {**card, 'model': 'gpt-5.6-luna'},
        'youdianyisi/attach/real.json': audit,
        'youdianyisi/attach/failed.json': {**audit, 'result': {'status': 'FAILED'}},
        'youdianyisi/attach/fake.json': {**audit, 'origin': {'kind': 'AGENT_TEST'}},
    }
    for name, row in docs.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(row))

    class Mirror(sqlite3.Connection):
        research_marks = docs.keys()

    with sqlite3.connect(':memory:', factory=Mirror) as db:
        for table in ('cards', 'net_runs'):
            db.execute(f'CREATE TABLE {table} (source_path TEXT, raw_json TEXT)')
        for name, row in docs.items():
            kind = name.split('/')[1]
            db.execute(f"INSERT INTO {research.DOCUMENTS[f'youdianyisi/{kind}/*.json']} VALUES (?, ?)",
                       (name, json.dumps(row)))
        json_seen = mr.evidence(tmp_path)
        for name in docs:
            (tmp_path / name).unlink()
        with research.using(tmp_path, db):
            assert mr.evidence(tmp_path) == json_seen

    assert json_seen[('gemini-4-hydrogen-low', mr.CONTRACT['cards'][0])] == ['real.json']
    assert json_seen[('gemini-4-hydrogen-medium', mr.CONTRACT['attach'][0])] == ['real.json']
    for choice in ('luna', 'sol61'):
        assert mr.cell(choice, 'cards', {choice: {'ok': True}}, json_seen)['status'] == 'IMPLEMENTED_UNVERIFIED'
