"""Package Q product paths. Every provider request is intercepted at HTTP."""
import json
import urllib.error

import pytest

import book_chapter_v1 as chapter
import book_skeleton as skeleton
import candidate_provider as provider
import model_routes as routes
import podcast_deep_v5 as podcast
import reader_settings as settings
import reading_record_live as live
import shared_intelligence_v2 as shared
import youdianyisi_store as store
import test_book_chapter_product as chapter_fixture
import test_book_skeleton as skeleton_fixture
import test_podcast_deep_v5 as podcast_fixture
import test_shared_intelligence_v2 as shared_fixture
from test_api_channel import CONFIG, configure, save_key
from test_deepseek_cards_attach import Response, USAGE
from test_reading_record_live import ARTICLE, output


@pytest.fixture(autouse=True)
def require_fake_http(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail('未预期的模型调用')
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    monkeypatch.delenv('PERSONAL_INSIGHT_MODEL_BACKEND', raising=False)
    monkeypatch.setattr(routes, 'GPT_ONLY', False)
    monkeypatch.setattr(provider, '_open_api', unexpected)
    monkeypatch.setattr('urllib.request.urlopen', unexpected)
    monkeypatch.setattr('model_backend.invoke', unexpected)


def setup_model(root, monkeypatch, model, stage=None):
    if model == 'api':
        configure(root)
        save_key(root)
    else:
        monkeypatch.setenv('DEEPSEEK_API_KEY', 'PACKAGE_Q_SYNTHETIC')
    if stage:
        settings.save(root, {'action': 'model', stage + '_model': model})


def transport(monkeypatch, model, answer, *, finish='stop', http_status=None):
    requests = []

    def open_request(request, **kwargs):
        body = json.loads(request.data)
        requests.append(body)
        if http_status:
            raise urllib.error.HTTPError(request.full_url, http_status, 'test', {}, None)
        value = answer(body['messages'][1]['content']) if callable(answer) else answer
        response = Response(value, finish)
        response.payload['model'] = body['model']
        return response

    path = 'candidate_provider._open_api' if model == 'api' else 'urllib.request.urlopen'
    monkeypatch.setattr(path, open_request)
    return requests


def article_wire():
    wire = output(ref='')
    wire['sections'].append({**wire['sections'][0], 'id': 'R3', 'heading': '第三节'})
    wire.update(type='json_object', inventory=[], solutions=[])
    wire.pop("moves", None)
    for node in wire['up'] + wire['down']:
        del node['shownotes_quote']
    return wire


def read_article(root, item=ARTICLE):
    return live.handle(root, [item], {'item': item['_key'], 'source_revision': item['_revision']})


def receipt(root):
    path, = (root / 'reading-records' / 'runs').glob('*/execution.json')
    return json.loads(path.read_text())


@pytest.mark.parametrize('model', live.HTTP_MODELS)
def test_article_http_shape_saved_record_and_cap(tmp_path, monkeypatch, model):
    setup_model(tmp_path, monkeypatch, model)
    seen = transport(monkeypatch, model, article_wire())
    assert live.model_choice(tmp_path) == routes.default('deep', root=tmp_path) == model
    out = read_article(tmp_path)
    assert out['status'] == 'SUCCESS'
    req, = seen
    assert req['response_format'] == {'type': 'json_object'}
    assert req['max_tokens'] == 32768
    assert isinstance(req['messages'][1]['content'], str)
    if model == 'deepseek':
        assert req['thinking'] == {'type': 'enabled'}
        assert req['reasoning_effort'] == 'high'
    else:
        assert 'thinking' not in req and 'reasoning_effort' not in req
        assert req['model'] == CONFIG['model']
    assert out['model'] == req['model']
    rec = live.read_json(live.record_path(tmp_path, ARTICLE['_key']), None)
    assert rec['marker'] == 'AI_INTERPRETATION' and not rec.get('user_confirmed')
    assert rec['thesis']['title'] == '核心'
    run = receipt(tmp_path)
    assert run['status'] == 'RETURNED' and run['usage'] == USAGE
    assert run['image_count_dropped'] == 0
    assert run['wire_normalizations'] == ['removed echoed top-level type=json_object']
    assert store.today_spend(tmp_path) == USAGE['prompt_tokens'] + USAGE['completion_tokens']
    assert routes.selectable(tmp_path, 'deep', model)['status'] == 'VERIFIED'


@pytest.mark.parametrize('model', live.HTTP_MODELS)
def test_article_counts_archived_images_without_reading_pixels(tmp_path, monkeypatch, model):
    setup_model(tmp_path, monkeypatch, model, 'deep')
    seen = transport(monkeypatch, model, article_wire())
    media = [{'url': '/not-sent-a.png'}, {'url': '/not-sent-b.png'}]
    read_article(tmp_path, {**ARTICLE, '_media': media})
    run = receipt(tmp_path)
    record = live.read_json(live.record_path(tmp_path, ARTICLE['_key']), None)
    assert run['image_count_dropped'] == 2
    assert '未读取原文图片' in record['boundary']
    assert '/not-sent-' not in json.dumps(seen)


@pytest.mark.parametrize('model', live.HTTP_MODELS)
@pytest.mark.parametrize('status', (401, 429, 'length'))
def test_failure_never_retries_or_replaces_result(tmp_path, monkeypatch, model, status):
    setup_model(tmp_path, monkeypatch, model, 'deep')
    seen = transport(monkeypatch, model, article_wire(), finish='length' if status == 'length' else 'stop',
                     http_status=status if isinstance(status, int) else None)
    path = live.record_path(tmp_path, ARTICLE['_key'])
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"key": ARTICLE["_key"], "source_revision": "previous", "title": "existing"}))
    before = path.read_bytes()
    with pytest.raises((ValueError, provider.OutputLength), match={401: '授权', 429: '限流', 'length': '输出达到上限'}[status]):
        read_article(tmp_path)
    assert len(seen) == 1 and path.read_bytes() == before
    assert not list(path.parent.glob('history/*.json'))
    assert receipt(tmp_path)['status'] in ('FAILED', 'BLOCKED')
    if status == 'length':
        assert receipt(tmp_path)['finish_reason'] == 'length'
        assert store.today_spend(tmp_path) == USAGE['prompt_tokens'] + USAGE['completion_tokens']
    else:
        assert store.today_spend(tmp_path) == 0


@pytest.mark.parametrize('model', live.HTTP_MODELS)
def test_preflight_refuses_long_input_and_insufficient_daily_cap(tmp_path, monkeypatch, model):
    setup_model(tmp_path, monkeypatch, model, 'deep')
    long_article = {**ARTICLE, 'content': {'text': '超长内容' * 22000}}
    with pytest.raises(ValueError, match='这份内容太长'):
        read_article(tmp_path, long_article)
    store.save_settings(tmp_path, daily_token_cap=1)
    with pytest.raises(ValueError, match='今日 Token 额度不足'):
        read_article(tmp_path)
    assert not (tmp_path / 'model-usage.jsonl').exists()


@pytest.mark.parametrize('model', live.HTTP_MODELS)
def test_book_skeleton_uses_distinct_setting_and_diagnostics(tmp_path, monkeypatch, model):
    other = 'api' if model == 'deepseek' else 'deepseek'
    setup_model(tmp_path, monkeypatch, other, 'deep')
    setup_model(tmp_path, monkeypatch, model, 'skeleton')
    test_book = skeleton_fixture.book(tmp_path)
    monkeypatch.setattr('book_intake.maps', lambda root: [test_book])
    monkeypatch.setattr('book_intake.validate_source', lambda item, root: None)
    rows = skeleton.signposts(tmp_path, test_book)
    citation = [rows[0]['paragraphs'][0]['id']]
    answer = {'central_questions': [{'question': '作者的问题', 'evidence_ids': citation}],
              'thesis': {'statement': '作者主张', 'evidence_ids': citation},
              'chapters': [{'chapter_id': c['chapter_id'], 'declared_role': '作用', 'relation_to_thesis': '关系',
                            'evidence_ids': [c['paragraphs'][0]['id']]} for c in rows],
              'counterarguments': [], 'not_stated': []}
    seen = transport(monkeypatch, model, answer)
    auth = routes.authorization(tmp_path, only=(model,))
    cfg = settings.load(tmp_path).get('api_model')
    assert routes.cell(model, 'skeleton', auth, routes.evidence(tmp_path), cfg)['status'] == 'IMPLEMENTED_UNVERIFIED'
    rec = skeleton.run(tmp_path, test_book['edition_sha256'], user_click=True)
    assert rec['status'] == 'SUCCESS' and rec['knowledge_state'] == 'AI_EXTRACTED_AUTHOR_STRUCTURE'
    assert rec['config']['provider'] == model and rec['usage'] == USAGE
    req, = seen
    assert req['max_tokens'] == 16000
    assert routes.cell(model, 'skeleton', auth, routes.evidence(tmp_path), cfg)['status'] == 'VERIFIED'
    assert routes.cell(model, 'deep', auth, routes.evidence(tmp_path), cfg)['status'] == 'IMPLEMENTED_UNVERIFIED'


@pytest.mark.parametrize('model', live.HTTP_MODELS)
def test_chapter_calls_same_provider_for_main_and_check(tmp_path, monkeypatch, model):
    tmp_path = chapter_fixture.make(tmp_path)
    setup_model(tmp_path, monkeypatch, model, 'deep')
    raw = chapter_fixture.base.good_output()
    check = chapter_fixture.base.mock_call(raw)
    seen = transport(monkeypatch, model, lambda prompt: raw if len(seen) == 1
                     else check(tmp_path, chapter_fixture.base.ITEM_KEY, chapter.STEP_CHECK, prompt, {})[0])
    rec = chapter.generate_chapter(tmp_path, chapter_fixture.base.EDITION, chapter_fixture.base.ITEM_KEY)
    assert rec['contract'] == chapter.PRODUCT
    assert len(seen) == 2 and rec['points']['check'] == 'DONE'
    assert all(body['max_tokens'] == 32768 for body in seen)
    assert len({body['model'] for body in seen}) == 1


@pytest.mark.parametrize('model', live.HTTP_MODELS)
def test_transcript_product_path_and_no_asr(tmp_path, monkeypatch, model):
    setup_model(tmp_path, monkeypatch, model, 'deep')
    item = podcast_fixture.make_item()
    with pytest.raises(ValueError, match='先处理这一集'):
        live.generate(tmp_path, {**item, '_transcript_status': {}}, item['_revision'])
    seen = transport(monkeypatch, model, lambda prompt: podcast_fixture.good_output() if len(seen) == 1
                     else podcast_fixture.check_output(prompt))
    rec = live.generate(tmp_path, item, item['_revision'])
    assert rec['contract'] == podcast.PRODUCT and rec['quote_kind'].startswith('机器转录')
    assert len(seen) == 2 and rec['points']['check'] == 'DONE'


def test_shared_research_api_stays_source_bound_and_text_only(tmp_path, monkeypatch):
    setup_model(tmp_path, monkeypatch, 'api')
    example = shared_fixture.ContractV2()
    example.setUp()
    item = {**example.item, '_key': 'test:article', '_media': [{'url': '/no-pixels.png'}]}
    cfg = routes.config('api', 'deep', tmp_path)
    seen = transport(monkeypatch, 'api', example.wire())
    rec = shared.run(item, cfg, tmp_path, shared_fixture.OPEN)
    assert rec['status'] == 'SUCCESS' and not rec['user_confirmed']
    assert rec['execution']['image_count_dropped'] == 1
    assert '未读取原文图片' in rec['boundary']
    assert '/no-pixels.png' not in json.dumps(seen)
    assert shared.run(item, cfg, tmp_path, shared_fixture.OPEN)['_cache_hit']
    assert len(seen) == 1


def test_http_defaults_preserve_saved_choices_and_prefer_deepseek(tmp_path, monkeypatch):
    setup_model(tmp_path, monkeypatch, 'api')
    assert live.model_choice(tmp_path) == 'api'
    setup_model(tmp_path, monkeypatch, 'deepseek')
    assert live.model_choice(tmp_path) == 'deepseek'
    settings.save(tmp_path, {'action': 'model', 'deep_model': 'api'})
    assert live.model_choice(tmp_path) == 'api'
