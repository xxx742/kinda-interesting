"""Package M integration checks. All provider HTTP is fake."""
import json
import os
import stat
import urllib.error
from unittest.mock import Mock

import pytest

import api_channel as api
import candidate_provider as provider
import insight_runtime as runtime
import model_routes as routes
import reader_settings as settings
import youdianyisi_net as net
import youdianyisi_store as store
from test_attach_batched import SKIP_NEW, done, fake
from test_deepseek_cards_attach import Response

KEY = 'fixture-test-0000000000000000000000000000'
OTHER_KEY = 'fixture-test-1111111111111111111111111111'
CONFIG = {'service': 'other', 'base_url': 'http://127.0.0.1:11434/v1', 'model': 'qwen3:8b'}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['answer'],
          'properties': {'answer': {'type': 'string'}}}


@pytest.fixture(autouse=True)
def fake_transport(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('未预期的模型调用')
    monkeypatch.setattr(provider, '_open_api', unexpected)
    monkeypatch.setattr('urllib.request.urlopen', unexpected)
    monkeypatch.setattr('model_backend.invoke', unexpected)


def configure(root, config=CONFIG, agent_test=False):
    return settings.save(root, {'action': 'api_model', **config}, agent_test=agent_test)


def save_key(root, key=KEY, agent_test=False):
    return settings.save_model_key(root, {'provider': 'api', 'key': key}, agent_test=agent_test)


def select(root, stages=api.STAGES, agent_test=False):
    return settings.save(root, {'action': 'model', **{s + '_model': 'api' for s in stages}},
                         agent_test=agent_test)


@pytest.mark.parametrize('base', [
    'https://models.example/v1/', 'http://localhost:11434/v1',
    'http://127.0.0.1:11434/v1', 'http://[::1]:11434/v1',
])
def test_valid_urls(base):
    assert api.completion_url(base) == base.rstrip('/') + '/chat/completions'


@pytest.mark.parametrize('base', [
    'http://models.example/v1', 'http://127.0.0.2/v1', 'http://localhost.example/v1',
    'ftp://localhost/v1', 'https://user:pass@models.example/v1',
    'https://@models.example/v1', 'https://models.example/v1#fragment',
    'https://models.example/v1#', 'https://models.example:99999/v1', 'https:///v1',
])
def test_rejected_urls(base):
    with pytest.raises(ValueError):
        api.completion_url(base)


def test_preset_settings_use_fixed_addresses_and_no_name_suffix(tmp_path):
    for service in ('openai', 'gemini'):
        config = configure(tmp_path, {**CONFIG, 'service': service})['settings']['api_model']
        assert config['base_url'] == api.PRESETS[service]
        assert api.label(config) == CONFIG['model']


def test_key_save_remove_no_exposure_and_symlink_refusal(tmp_path):
    path = tmp_path / 'local-auth/api-model.key'
    result = save_key(tmp_path)
    assert KEY not in json.dumps(result)
    assert result['model_keys']['api'] == {'set': True, 'last4': '0000'}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text() == KEY
    removed = settings.save_model_key(tmp_path, {'provider': 'api', 'remove': True})
    assert removed['model_keys']['api'] == {'set': False, 'last4': ''}
    assert not path.exists()
    other = tmp_path / 'fake-target'
    other.write_text(OTHER_KEY)
    path.symlink_to(other)
    with pytest.raises(ValueError, match='符号链接'):
        save_key(tmp_path)
    with pytest.raises(ValueError, match='符号链接'):
        settings.save_model_key(tmp_path, {'provider': 'api', 'remove': True})
    assert other.read_text() == OTHER_KEY


def test_agent_test_settings_and_key_are_isolated(tmp_path):
    configure(tmp_path, {**CONFIG, 'model': 'live-test-model'})
    save_key(tmp_path, OTHER_KEY)
    original_settings = settings.path(tmp_path).read_bytes()
    environment = dict(os.environ)
    assert not routes.authorization(tmp_path, ('api',), agent_test=True)['api']['ok']
    configure(tmp_path, agent_test=True)
    save_key(tmp_path, agent_test=True)
    result = select(tmp_path, agent_test=True)['settings']
    assert result['api_model']['model'] == CONFIG['model']
    assert result['stage_models']['screening'] == 'api'
    assert result['model_keys']['api']['last4'] == '0000'
    assert (tmp_path / 'local-auth-agent-test/api-model.key').read_text() == KEY
    settings.save_model_key(tmp_path, {'provider': 'api', 'remove': True}, agent_test=True)
    assert (tmp_path / 'local-auth/api-model.key').read_text() == OTHER_KEY
    assert settings.path(tmp_path).read_bytes() == original_settings
    assert dict(os.environ) == environment
    assert settings.view(tmp_path)['api_model']['model'] == 'live-test-model'


def test_availability_and_diagnostics(tmp_path):
    save_key(tmp_path)
    assert not routes.authorization(tmp_path, ('api',))['api']['ok']
    configure(tmp_path)
    assert routes.authorization(tmp_path, ('api',))['api']['ok']
    matrix = routes.matrix(tmp_path)
    assert {'id': 'api', 'label': 'qwen3:8b · 未验证'} in matrix['models']
    assert routes.selectable(tmp_path, 'screening', 'api')['status'] == 'IMPLEMENTED_UNVERIFIED'
    with pytest.raises(ValueError, match='尚不支持'):
        select(tmp_path, ('connections',))
    settings.save_model_key(tmp_path, {'provider': 'api', 'remove': True})
    assert not routes.authorization(tmp_path, ('api',))['api']['ok']
    with pytest.raises(ValueError, match='Key'):
        select(tmp_path)


@pytest.mark.parametrize('stage,max_tokens', [
    ('screening', 2500), ('quick', 8192), ('focus', 32768), ('cards', 16000), ('attach', 16000),
])
def test_api_body_matches_deepseek_without_reasoning_fields(tmp_path, stage, max_tokens):
    configure(tmp_path)
    original = provider.request_body('来源', SCHEMA, routes.config('deepseek', stage))
    assert original['thinking'] == {'type': 'disabled' if stage == 'screening' else 'enabled'}
    assert 'reasoning_effort' in original if stage != 'screening' else 'reasoning_effort' not in original
    body = provider.request_body('来源', SCHEMA, routes.config('api', stage, tmp_path))
    assert set(body) == {'model', 'messages', 'response_format', 'max_tokens', 'stream'}
    assert body['model'] == CONFIG['model']
    assert body['messages'] == original['messages']
    assert body['max_tokens'] == original['max_tokens'] == max_tokens
    assert body['response_format'] == {'type': 'json_object'}
    assert body['stream'] is False


def mock_response(content, monkeypatch):
    response = Response(content)
    response.payload.update(model='qwen3:8b-2026-12', usage={'prompt_tokens': 123, 'completion_tokens': 45})
    transport = Mock(return_value=response)
    monkeypatch.setattr(provider, '_open_api', transport)
    return transport


def test_receipt_echo_usage_and_dated_model(tmp_path, monkeypatch):
    configure(tmp_path)
    save_key(tmp_path)
    transport = mock_response({'answer': '有效', 'type': 'json_object'}, monkeypatch)
    run = tmp_path / 'run'
    cfg = routes.config('api', 'cards', tmp_path)
    assert provider.invoke('测试', SCHEMA, cfg, run, data=tmp_path) == {'answer': '有效'}
    transport.assert_called_once()
    request = transport.call_args.args[0]
    assert request.full_url == 'http://127.0.0.1:11434/v1/chat/completions'
    assert request.get_header('Authorization') == 'Bearer ' + KEY
    assert KEY not in request.data.decode() and KEY not in request.full_url
    receipt = json.loads((run / 'execution.json').read_text())
    assert receipt['returned_model'] == 'qwen3:8b-2026-12'
    assert receipt['usage'] == {'prompt_tokens': 123, 'completion_tokens': 45}
    assert receipt['estimated_cost_usd'] is None
    assert receipt['wire_normalizations'] == ['removed echoed top-level type=json_object']
    assert all(KEY not in p.read_text() for p in run.iterdir())


def test_other_extra_keys_still_fail_schema(tmp_path, monkeypatch):
    configure(tmp_path)
    save_key(tmp_path)
    transport = mock_response({'answer': 'x', 'type': 'json_object', 'extra': True}, monkeypatch)
    with pytest.raises(provider.ProviderError) as error:
        provider.invoke('测试', SCHEMA, routes.config('api', 'cards', tmp_path), tmp_path / 'run', data=tmp_path)
    assert error.value.error_class == 'VALIDATION'
    transport.assert_called_once()


@pytest.mark.parametrize('status', [401, 429, 500])
def test_http_errors_no_retry_or_fallback(tmp_path, monkeypatch, status):
    configure(tmp_path)
    save_key(tmp_path)
    select(tmp_path)
    error = urllib.error.HTTPError(api.completion_url(CONFIG['base_url']), status, '', {}, None)
    transport = Mock(side_effect=error)
    monkeypatch.setattr(provider, '_open_api', transport)
    with pytest.raises(ValueError, match=f'HTTP {status}'):
        store.default_call(tmp_path, 'refresh:cards', 'points', '测试', SCHEMA, model=store.stage_model(tmp_path, 'cards'))
    transport.assert_called_once()
    receipt, = (tmp_path / 'reading-records/runs').glob('*/execution.json')
    assert json.loads(receipt.read_text())['error_class'] == f'HTTP_{status}'


def test_stage_settings_route_to_api_and_record_usage(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    configure(tmp_path)
    save_key(tmp_path)
    select(tmp_path)
    assert runtime.stage_config('screening', tmp_path)['provider'] == 'api'
    assert runtime.stage_config('quick', tmp_path)['provider'] == 'api'
    transport = mock_response({'answer': 'x'}, monkeypatch)
    assert store.default_call(tmp_path, 'refresh:cards', 'points', '测试', SCHEMA,
                              model=store.stage_model(tmp_path, 'cards')) == ({'answer': 'x'}, 'qwen3:8b')
    transport.assert_called_once()
    row, = (r for r in map(json.loads, (tmp_path / 'model-usage.jsonl').read_text().splitlines()) if r.get('meter_duplicate'))
    assert (row['input_tokens'], row['output_tokens'], row['estimated_cost_usd']) == (123, 45, None)
    assert routes.selectable(tmp_path, 'cards', 'api')['status'] == 'VERIFIED'
    configure(tmp_path, {**CONFIG, 'base_url': 'https://another.example/v1'})
    assert routes.selectable(tmp_path, 'cards', 'api')['status'] == 'IMPLEMENTED_UNVERIFIED'
    settings.save_model_key(tmp_path, {'provider': 'api', 'remove': True})
    with pytest.raises(ValueError, match='Key'):
        store.default_call(tmp_path, 'refresh:cards', 'points', '测试', SCHEMA,
                           model=store.stage_model(tmp_path, 'cards'))
    transport.assert_called_once()


def test_api_attach_new_points_in_threes_then_one_pool_batch(monkeypatch):
    calls = []
    monkeypatch.setattr(net, 'attach', fake([done(3), done(2), SKIP_NEW, done(0)], calls))
    assert net.attach_batched('unused', model='api')['new_points'] == 5
    assert [(c['max_points'], c['offer_pool']) for c in calls[:3]] == [(3, False)] * 3
    assert calls[-1]['pool_only'] and calls[-1]['pool_limit'] == 10
    assert all(c['model'] == 'api' for c in calls)


def test_selected_focus_uses_api_and_keeps_usage(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    import datetime
    import focus_brief as focus

    configure(tmp_path)
    save_key(tmp_path)
    select(tmp_path, ('focus',))
    monkeypatch.delenv('PERSONAL_INSIGHT_FOCUS_FIXTURE', raising=False)
    monkeypatch.setattr(focus, 'available_sources', lambda *_: [])
    monkeypatch.setattr(focus, 'pool', lambda *_: [])
    monkeypatch.setattr(focus, 'prompt', lambda *_: '测试')
    monkeypatch.setattr(focus, 'schema', lambda *_: SCHEMA)
    transport = mock_response({'answer': 'x'}, monkeypatch)
    ledger = tmp_path / 'usage.jsonl'
    output, _, usage = focus.run_model(items=[], snapshot={'input_key': 'test'}, events=[],
                                       rf={'rf_version': 'test', '_sha256': 'x'},
                                       as_of=datetime.datetime.now(datetime.timezone.utc),
                                       data=tmp_path, ledger=ledger)
    assert output == {'answer': 'x'}
    assert usage == {'prompt_tokens': 123, 'completion_tokens': 45}
    assert [json.loads(row)['status'] for row in ledger.read_text().splitlines()] == ['IN_FLIGHT', 'RETURNED']
    transport.assert_called_once()


def test_refresh_does_not_resend_api_transport_failure(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    from types import SimpleNamespace
    from refresh import Refresh

    configure(tmp_path)
    save_key(tmp_path)
    select(tmp_path, ('screening',))
    job = Refresh(SimpleNamespace(root=tmp_path))
    job.active = {'config': runtime.stage_config('screening', tmp_path), 'model_calls': [],
                  'failures': [], 'retry_failed': False, 'id': 'test'}
    job._save = Mock()
    operation = Mock(side_effect=provider.ProviderError('offline', provider.PRE_SEND))
    assert job._call('quick', 'test', operation) is False
    operation.assert_called_once()
    assert job.active['model_calls'][0]['requested']['provider'] == 'api'
