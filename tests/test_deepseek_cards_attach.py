"""DeepSeek post-reading stages through the real adapter with a fake HTTP response."""
import json
import urllib.error
from unittest.mock import patch

import pytest

import candidate_provider as cp
import model_routes as mr
import reader_settings as rs
import youdianyisi_cards as cards
import youdianyisi_dutou as dutou
import youdianyisi_net as net
import youdianyisi_service as service
import youdianyisi_store as st
from test_youdianyisi import Fake, FakeNet, put_card, seeded_net
from test_youdianyisi_wiring import loader


USAGE = {'prompt_tokens': 3200, 'prompt_cache_hit_tokens': 1200, 'prompt_cache_miss_tokens': 2000,
         'completion_tokens': 900, 'completion_tokens_details': {'reasoning_tokens': 600}}
TOKENS = {'input_tokens': 3200, 'cached_input_tokens': 1200, 'output_tokens': 900, 'reasoning_output_tokens': 600}
STAGES = ('screening', 'focus', 'quick', 'cards', 'attach')


class Response:
    status = 200
    headers = {'x-request-id': 'test'}

    def __init__(self, content, finish='stop'):
        self.payload = {'model': 'deepseek-flash', 'usage': USAGE,
                        'choices': [{'finish_reason': finish, 'message': {'content': json.dumps(content)}}]}

    def __enter__(self): return self
    def __exit__(self, *exc): pass
    def read(self): return json.dumps(self.payload).encode()


@pytest.fixture(autouse=True)
def forbid_unmocked_calls(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('未预期的模型调用')
    monkeypatch.setattr('urllib.request.urlopen', unexpected)
    monkeypatch.setattr('model_backend.invoke', unexpected)
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'SYNTHETIC')


def choose_deepseek(root):
    return rs.save(root, {'action': 'model', **{s + '_model': 'deepseek' for s in STAGES}})


def rows(root):
    return [r for r in map(json.loads, (root / 'model-usage.jsonl').read_text().splitlines()) if r.get('meter_duplicate')]


def receipts(root):
    return sorted((root / 'reading-records' / 'runs').glob('*/execution.json'))


@pytest.mark.parametrize('flow', ['refresh', 'dutou'])
def test_stored_stage_models_use_deepseek_for_generation_and_checks(tmp_path, flow, monkeypatch):
    monkeypatch.setattr(net, 'POOL_BATCH', 0)  # the old-pool batch DeepSeek adds after the new points is covered in test_attach_batched
    choose_deepseek(tmp_path)
    seeded_net(tmp_path)
    card_fake, net_fake = Fake(), FakeNet([0])
    expected = iter([
        ('cards', 'points', cards.SCHEMA, card_fake),
        ('cards', 'check', cards.CHECK_SCHEMA, card_fake),
        ('attach', 'attach', net.ATTACH_SCHEMA, net_fake),
        ('attach', 'check', net.CHECK_SCHEMA, net_fake),
    ])

    def http(req, **kwargs):
        stage, step, schema, fake = next(expected)
        body = json.loads(req.data)
        assert req.full_url == 'https://api.deepseek.com/chat/completions'
        assert body['model'] == 'deepseek-flash'
        assert body['thinking'] == {'type': 'enabled'}
        assert body['reasoning_effort'] == 'medium'
        assert body['max_tokens'] == 16000
        assert body['response_format'] == {'type': 'json_object'}
        assert json.loads(body['messages'][0]['content'].split('JSON Schema:\n')[1]) == schema
        result, _ = fake(tmp_path, f'{flow}:{stage}', step, body['messages'][1]['content'], schema)
        return Response(result)

    with patch('urllib.request.urlopen', side_effect=http) as request:
        if flow == 'refresh':
            result = service.refresh_step(tmp_path, ['test'], loader)
        else:
            result = dutou.dutou_step(tmp_path, 'test', loader)
    assert result['state'] == 'DONE' and len(result['attach']['added']) == 1
    assert request.call_count == 4
    assert cards.cards_for(tmp_path, 'test')['marker'] == 'AI_INTERPRETATION'
    recorded = rows(tmp_path)
    assert [(r['source'], r['step']) for r in recorded] == [
        (f'{flow}:cards', 'points'), (f'{flow}:cards', 'check'),
        (f'{flow}:attach', 'attach'), (f'{flow}:attach', 'check'),
    ]
    for row in recorded:
        assert row['marker'] == 'AI_INTERPRETATION' and row['status'] == 'RETURNED'
        assert {k: row[k] for k in TOKENS} == TOKENS
    total = 4 * (TOKENS['input_tokens'] + TOKENS['output_tokens'])
    assert st.today_spend(tmp_path) == total
    assert st.over_cap(tmp_path, 1, cap=total)
    for path in receipts(tmp_path):
        assert {'prompt.txt', 'schema.json', 'request.json', 'response.json', 'provider-response.json'} <= {
            p.name for p in path.parent.iterdir()}
        receipt = json.loads(path.read_text())
        assert receipt['status'] == 'RETURNED'
        assert receipt['estimated_cost_usd_range'] == cp.usage_cost_range(USAGE)


@pytest.mark.parametrize('stage', ['cards', 'attach'])
def test_provider_failure_fails_stage_without_fallback(tmp_path, stage):
    choose_deepseek(tmp_path)
    if stage == 'attach':
        put_card(tmp_path, 'test', [('新机制', '有意思', True)])
    if stage == 'cards':
        # A truncated response still costs tokens.
        reply = {'return_value': Response({}, finish='length')}
    else:
        reply = {'side_effect': urllib.error.HTTPError('https://api.deepseek.com/chat/completions', 503, '', {}, None)}
    with patch('urllib.request.urlopen', **reply) as request:
        result = service.refresh_step(tmp_path, ['test'], loader)
    assert result['state'] == 'FAILED'
    assert 'DeepSeek 调用未完成' in result['label'] and 'model_error' not in result['label']
    if stage == 'attach':
        assert result['attach']['status'] == 'FAILED'
    assert request.call_count == 1
    path, = receipts(tmp_path)
    receipt = json.loads(path.read_text())
    assert receipt['status'] == 'FAILED'
    row, = rows(tmp_path)
    assert row['source'] == f'refresh:{stage}' and row['status'] == 'FAILED'
    if stage == 'cards':
        assert {k: row[k] for k in TOKENS} == TOKENS
        assert receipt['estimated_cost_usd_range'] == cp.usage_cost_range(USAGE)


def test_missing_key_blocks_selection_and_a_previously_saved_route(tmp_path, monkeypatch):
    choose_deepseek(tmp_path)
    monkeypatch.delenv('DEEPSEEK_API_KEY')
    with pytest.raises(ValueError, match='未配置 DeepSeek API key'):
        choose_deepseek(tmp_path)
    for stage in ('cards', 'attach'):
        with pytest.raises(ValueError, match='未配置 DeepSeek API key'):
            st.default_call(tmp_path, f'refresh:{stage}', 'check', '测试', {}, model=st.stage_model(tmp_path, stage))
    assert receipts(tmp_path) == []


def test_update_settings_save_all_five_and_matrix_reports_new_routes(tmp_path):
    choose_deepseek(tmp_path)
    assert all(rs.load(tmp_path)[s + '_model'] == 'deepseek' for s in STAGES)
    cells = {c['stage']: c for c in mr.matrix(tmp_path)['cells'] if c['model'] == 'deepseek'}
    for stage in ('cards', 'attach'):
        assert cells[stage]['status'] == 'IMPLEMENTED_UNVERIFIED'
        assert cells[stage]['runs'] == 0
        assert cells[stage]['cost'] == 'DeepSeek API，按 Token 计费（应用 API key）'


def test_echoed_json_object_type_is_removed_and_recorded(tmp_path, monkeypatch):
    """12-13: DeepSeek echoed type=json_object into a 挂接 answer; only that key is dropped, and the receipt says so."""
    monkeypatch.setattr(net, 'POOL_BATCH', 0)
    choose_deepseek(tmp_path)
    seeded_net(tmp_path)
    card_fake, net_fake = Fake(), FakeNet([0])
    fakes = iter([('cards', 'points', card_fake), ('cards', 'check', card_fake), ('attach', 'attach', net_fake), ('attach', 'check', net_fake)])

    def http(req, **kwargs):
        body = json.loads(req.data)
        schema = json.loads(body['messages'][0]['content'].split('JSON Schema:\n')[1])
        stage, step, fake = next(fakes)
        result, _ = fake(tmp_path, f'refresh:{stage}', step, body['messages'][1]['content'], schema)
        return Response({'type': 'json_object', **result})

    with patch('urllib.request.urlopen', side_effect=http):
        result = service.refresh_step(tmp_path, ['test'], loader)
    assert result['state'] == 'DONE' and len(result['attach']['added']) == 1
    notes = [json.loads(p.read_text()).get('wire_normalizations') for p in receipts(tmp_path)]
    assert notes and all(n == ['removed echoed top-level type=json_object'] for n in notes)
