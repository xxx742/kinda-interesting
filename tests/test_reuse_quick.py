"""Unit tests for reusing quick/screening records, reader overview selection, incremental Focus, and lean-10 screening."""
import copy
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

APP_ROOT = Path(__file__).resolve().parents[1] / 'app'
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))

import insight_runtime as ir
import insight_view as iv
import refresh
from paths import FIXTURES_ROOT
from server import Store
from wechat_acquisition import atomic_json, export_items


def _wechat_item(suffix='1', text='正文内容。' * 120):
    item = json.loads((FIXTURES_ROOT / 'wechat_item_synthetic.json').read_text())
    item['id'] = f"{item['id']}-{suffix}"
    item['source'] = {
        **item['source'],
        'record_id': f"{item['source']['record_id']}-{suffix}",
        'published_at': refresh.now(),
        'captured_at': refresh.now(),
    }
    sha = hashlib.sha256(text.encode()).hexdigest()
    item['content'] = {'text': text, 'sha256': sha}
    item['evidence'] = [{'id': 'p0001', 'kind': 'text', 'content_sha256': sha, 'locator': {'start': 0, 'end': len(text)}}]
    return item


def _screen_record(item, *, model='gemini-4-hydrogen-medium', effort='medium', generated_at='2026-12-16T10:00:00+00:00', text='旧模型初筛摘要。'):
    from source_locations import revision
    return {
        'record_id': item['source']['record_id'],
        'item_key': f"{item['source']['system']}:{item['id']}",
        'content_sha256': item['content']['sha256'],
        'source_revision': revision(item),
        'quick_insight': text,
        'priority': 'READ',
        'reason': '有具体论证与一手案例',
        'attention_value': '有具体论证与一手案例',
        'editorial_priority': 'HIGH',
        'reading_depth': 'QUICK',
        'boundary': 'RSS文字，媒体及外部事实未核',
        'evidence_ids': [],
        'evidence': [],
        'evidence_basis': 'SCREENING_EXCERPT_NO_CITATIONS',
        'status': 'SUCCESS',
        'model': model,
        'effort': effort,
        'method_version': ir.SCREEN_VERSION,
        'stage': 'QUICK',
        'generated_at': generated_at,
    }


def _reader_record(item, *, model='gemini-4-hydrogen-medium', effort='medium', generated_at='2026-12-16T11:00:00+00:00', text=None, method=ir.READER_VERSION):
    from source_locations import revision
    ev = item['evidence'][0]
    body = text or ('精选完整速览：核心观点与具体论据完整展开。' + '补充细节。' * 12)
    return {
        'record_id': item['source']['record_id'],
        'item_key': f"{item['source']['system']}:{item['id']}",
        'content_sha256': item['content']['sha256'],
        'source_revision': revision(item),
        'quick_insight': body,
        'priority': 'READ',
        'reason': '提供了可对照的一手实验证据与反例',
        'attention_value': '提供了可对照的一手实验证据与反例',
        'learn': '作者用798人现场实验证明AI如何改变组织内的跨职能协作半径与分工边界。',
        'editorial_priority': 'HIGH',
        'reading_depth': 'QUICK',
        'boundary': 'RSS文字，媒体及外部事实未核',
        'evidence_ids': [ev['id']],
        'evidence': [ev],
        'status': 'SUCCESS',
        'model': model,
        'effort': effort,
        'method_version': method,
        'stage': 'QUICK',
        'generated_at': generated_at,
    }


def test_brief_plan_reuses_screening_across_models_and_rebuilds_on_content_change(tmp_path):
    item = _wechat_item('reuse1')
    export_items([item], tmp_path)
    other_cfg = {'provider': 'agy-cli', 'model': 'other-custom-model', 'effort': 'high', 'method': ir.SCREEN_VERSION}
    rec = _screen_record(item, model='other-custom-model', effort='high')
    atomic_json(ir.record_path(item, other_cfg, tmp_path), rec, tmp_path)

    store = Store(tmp_path)
    try:
        items, _, _ = store.imports()
        store.refresh.active = {'id': 'plan-reuse', 'status': 'RUNNING', 'started_at': refresh.now()}
        with patch('daily_brief.admission', return_value=None):
            store.refresh._brief_plan(items)
        tasks = store.refresh.active['tasks']
        assert len(tasks) == 1
        assert tasks[0]['status'] == 'DONE'
        assert tasks[0]['reused'] is True

        # Content version changes -> new screening task is planned.
        updated = _wechat_item('reuse1', text='改版后的全新正文内容。' * 120)
        export_items([updated], tmp_path)
        items2, _, _ = store.imports()
        store.refresh.active = {'id': 'plan-changed', 'status': 'RUNNING', 'started_at': refresh.now()}
        with patch('daily_brief.admission', return_value=None):
            store.refresh._brief_plan(items2)
        tasks2 = store.refresh.active['tasks']
        assert len(tasks2) == 1
        assert tasks2[0]['status'] == 'PENDING'
        assert 'reused' not in tasks2[0]
    finally:
        store.close()


def test_pick_quick_skips_when_reader_quick_exists_under_other_model(tmp_path):
    item = _wechat_item('pick1')
    export_items([item], tmp_path)
    other_cfg = {'provider': 'agy-cli', 'model': 'other-custom-model', 'effort': 'high', 'method': ir.READER_VERSION}
    rec = _reader_record(item, model='other-custom-model', effort='high')
    atomic_json(ir.record_path(item, other_cfg, tmp_path), rec, tmp_path)

    store = Store(tmp_path)
    try:
        items, _, _ = store.imports()
        live = {i['_key']: i for i in items}
        store.refresh.active = {'id': 'pick-reuse', 'mode': 'brief', 'status': 'RUNNING', 'tasks': []}
        with patch.object(store.refresh, '_picks', return_value=[items[0]['_key']]), \
             patch('daily_brief.admission', return_value=None), \
             patch.object(store.refresh, '_brief_execute', side_effect=AssertionError('should not call model')):
            store.refresh._pick_quick(items, live)
        assert store.refresh.active['tasks'] == []
    finally:
        store.close()


def test_add_context_prefers_reader_quick_and_newest_screening_and_preserves_full_previous(tmp_path):
    item = _wechat_item('view1')
    export_items([item], tmp_path)
    old_screen_cfg = {'provider': 'agy-cli', 'model': 'model-a', 'effort': 'medium', 'method': ir.SCREEN_VERSION}
    new_screen_cfg = {'provider': 'agy-cli', 'model': 'model-b', 'effort': 'low', 'method': ir.SCREEN_VERSION}
    reader_cfg = {'provider': 'agy-cli', 'model': 'model-a', 'effort': 'medium', 'method': ir.READER_VERSION}

    atomic_json(ir.record_path(item, old_screen_cfg, tmp_path), _screen_record(item, model='model-a', generated_at='2026-12-16T09:00:00+00:00', text='较早初筛。'), tmp_path)
    atomic_json(ir.record_path(item, new_screen_cfg, tmp_path), _screen_record(item, model='model-b', effort='low', generated_at='2026-12-17T09:00:00+00:00', text='最新初筛。'), tmp_path)
    atomic_json(ir.record_path(item, reader_cfg, tmp_path), _reader_record(item, model='model-a', generated_at='2026-12-16T11:00:00+00:00', text='完整精选速览内容，包含核心观点与具体论据。' + '细节。' * 10), tmp_path)

    store = Store(tmp_path)
    try:
        items, _, _ = store.imports()
        enriched = iv.add_context(items, tmp_path)
        assert len(enriched) == 1
        got = enriched[0]
        # Same content: reader-v4 wins for _quick/_reader_quick; _preview takes the newest screen-v1.
        assert got['_preview']['quick_insight'] == '最新初筛。'
        assert got['_reader_quick']['quick_insight'].startswith('完整精选速览内容')
        assert got['_quick']['quick_insight'] == got['_reader_quick']['quick_insight']

        # When content is re-captured with a newer short screening, earlier-revision reader-v4 stays in _previous_preview.
        updated = _wechat_item('view1', text='正文内容。' * 120 + '\n阅读 100 · 数据采集于 2026-12-17')
        export_items([updated], tmp_path)
        atomic_json(ir.record_path(updated, new_screen_cfg, tmp_path), _screen_record(updated, model='model-b', effort='low', generated_at='2026-12-17T10:00:00+00:00', text='新版一句话初筛。'), tmp_path)
        items2, _, _ = store.imports()
        got2 = iv.add_context(items2, tmp_path)[0]
        assert got2['_preview']['quick_insight'] == '新版一句话初筛。'
        assert got2.get('_reader_quick') is None
        assert got2['_previous_preview']['method_version'] == ir.READER_VERSION
        assert got2['_previous_preview']['quick_insight'].startswith('完整精选速览内容')
    finally:
        store.close()


def _focus_setup(tmp_path, items):
    import focus_brief as fb
    import research_focus
    export_items(items, tmp_path)
    rf = {
        'rf_version': 'rf-test-1',
        '_sha256': 'rf-sha-1',
        'created_at': '2026-12-01T00:00:00+00:00',
        'directions': [{'id': 'D1', 'name': '方向一'}],
        'questions': [{'id': 'Q1', 'direction': 'D1', 'text': '核心问题是什么？', 'archived': False, 'status': 'USER_CONFIRMED'}],
        'leads': [],
        'rules': {
            'min_quality': 3, 'target_min': 2, 'target_max': 8, 'top_n': 4,
            'max_focus_rescues': 2, 'source_cap': 4, 'transcribe_first_max': 1,
            'exploration_max': 2, 'background_max': 2, 'max_per_question': 3,
            'cap_exception_quality': 5, 'direction_caps': {'D1': 4},
        },
    }
    snap_inputs = [
        {
            'item_key': f"{i['source']['system']}:{i['id']}",
            'record_id': i['source']['record_id'],
            'source_revision': __import__('source_locations').revision(i),
            'content_sha256': i['content']['sha256'],
            'quick_version': __import__('editorial').digest(i.get('_preview') or {}),
        }
        for i in items
    ]
    snap = {'input_key': 'snap-1', 'generated_at': refresh.now(), 'inputs': snap_inputs}
    (tmp_path / 'editorial/batches').mkdir(parents=True, exist_ok=True)
    (tmp_path / 'editorial/batches/brief-snap-1.json').write_text(json.dumps(snap))
    return fb, research_focus, rf, snap


def test_focus_brief_judges_only_new_candidates_and_keeps_baseline_prompt_when_no_prior(tmp_path, monkeypatch):
    items = [_wechat_item(f'f{n}', text=f'第{n}篇文章正文。' * 120) for n in range(3)]
    for it in items:
        it['_key'] = f"{it['source']['system']}:{it['id']}"
        it['_preview'] = {'priority': 'READ', 'quick_insight': f"摘要 {it['id']}", 'reason': '有具体研究数据'}
    fb, rf_mod, rf, snap = _focus_setup(tmp_path, items)
    monkeypatch.setattr(rf_mod, 'load', lambda *a, **kw: rf)
    monkeypatch.setattr(fb, 'focus_model', lambda *a, **kw: 'hydrogen')
    monkeypatch.setattr(fb, 'available_sources', lambda data, its: its)
    monkeypatch.setattr('daily_brief.build', lambda *a, **kw: {'picks': []})

    captured_prompts = []

    def fake_invoke(prompt_text, sch, cfg, run_dir, **kw):
        captured_prompts.append(prompt_text)
        Path(run_dir).mkdir(parents=True, exist_ok=True)
        (Path(run_dir) / 'execution.json').write_text(json.dumps({'status': 'RETURNED', 'usage': {'input_tokens': 10}}))
        cards_in_schema = sch['properties']['generic_ranking']['items']['enum']
        return {
            'generic_ranking': list(cards_in_schema),
            'assessments': [
                {
                    'card': c, 'quality': 4, 'learn': '作者用现场实验证明了协作边界的变化。',
                    'focus_links': [{'target': 'Q1', 'relation': 'ADVANCES', 'justification': '给出实验依据'}],
                    'new_lead': '', 'suggested_role': 'PRIORITY', 'deep_ready': 'NO',
                    'deep_ready_reason': '', 'limitation_note': '',
                }
                for c in cards_in_schema
            ],
            'rescue_requests': [],
            'risks': '',
        }

    monkeypatch.setattr('candidate_provider.invoke', fake_invoke)
    monkeypatch.setattr('model_backend.invoke', fake_invoke)

    as_of = fb.instant(snap['generated_at'])
    _, _, expected_full_prompt = fb.update_material(items, snap, [], as_of, rf)
    state1 = {'items': items, 'events': [], 'daily_brief': {'publication_key': 'snap-1'}}
    rec1, _ = fb.generate(state=state1, data=tmp_path)
    assert captured_prompts[0] == expected_full_prompt
    assert rec1['pool']['reused_candidates'] == 0
    assert rec1['pool']['new_candidates'] == 3

    # Add 1 new candidate and a new snapshot; only the 1 new candidate should be sent to the model.
    new_item = _wechat_item('f3', text='新增文章正文内容。' * 120)
    export_items([new_item], tmp_path)
    new_item['_key'] = f"{new_item['source']['system']}:{new_item['id']}"
    new_item['_preview'] = {'priority': 'READ', 'quick_insight': '新增摘要', 'reason': '有新证据'}
    all_items = items + [new_item]
    snap2 = {
        'input_key': 'snap-2',
        'generated_at': (dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=5)).isoformat(),
        'inputs': snap['inputs'] + [{
            'item_key': new_item['_key'],
            'record_id': new_item['source']['record_id'],
            'source_revision': __import__('source_locations').revision(new_item),
            'content_sha256': new_item['content']['sha256'],
            'quick_version': __import__('editorial').digest(new_item['_preview']),
        }],
    }
    (tmp_path / 'editorial/batches/brief-snap-2.json').write_text(json.dumps(snap2))
    state2 = {'items': all_items, 'events': [], 'daily_brief': {'publication_key': 'snap-2'}}
    rec2, _ = fb.generate(state=state2, data=tmp_path)

    assert len(captured_prompts) == 2
    assert '新增摘要' in captured_prompts[1]
    assert '摘要 wechat-synthetic-001-f0' not in captured_prompts[1]
    assert rec2['pool']['count'] == 4
    assert rec2['pool']['reused_candidates'] == 3
    assert rec2['pool']['new_candidates'] == 1
    assert rec2['selection']['count'] == 4


def test_lean10_screening_reads_1000_chars_and_requests_longer_gist_while_non_lean_unchanged(tmp_path, monkeypatch):
    import update_preset
    preset = update_preset.PRESETS['lean-10']
    assert preset.screening_chars == 1000

    long_text = '第一段核心观点与实验数据，样本量为 798 人。' * 40
    item = _wechat_item('len1', text=long_text)
    captured = {}

    def fake_call(prompt_text, sch, cfg, run_dir, **kw):
        captured['lean_prompt'] = prompt_text
        captured['lean_schema'] = sch
        return {'results': [{'id': '1', 'gist': '核心观点与实验数据。' * 5, 'reason': '有现场实验', 'priority': 'READ'}]}

    monkeypatch.setattr('model_routes.stored_model', lambda *a, **kw: 'hydrogen')
    cfg = ir.stage_config('screening', tmp_path)
    ir.quick_batch([item], cfg, tmp_path / 'run-lean', data=tmp_path, call=fake_call)

    assert '2–3句话、约80–150字' in captured['lean_prompt']
    assert '核心观点及至少一个具体论据或案例' in captured['lean_prompt']
    assert captured['lean_schema']['properties']['results']['items']['properties']['gist']['maxLength'] == 220
    body_lines = captured['lean_prompt'].splitlines()[3:]
    assert 400 < len('\n'.join(body_lines)) <= 1000

    # Old non-lean path stays unchanged (60 char gist limit).
    source = {'record_id': 'r1', 'publisher_record_id': 'r1', 'content_sha256': 'h1',
              'title': 'T', 'show': 'S', 'kind': 'article', 'scope': 'scope',
              'duration': None, 'input_characters': 4, 'total_source_characters': 4,
              'paragraphs': [{'id': 'p0001', 'text': 'body'}]}
    old_prompt, old_schema, _ = ir.slim_screen_request([source], lean_screening=False)
    assert '一句话说在讲什么，最多60字' in old_prompt
    assert old_schema['properties']['results']['items']['properties']['gist']['maxLength'] == 60


def test_reuse_screening_quick_and_focus_across_wechat_footer_stats(tmp_path):
    import focus_brief as fb
    import research_focus
    body = '第一段核心观点与实验数据，样本量为 798 人。' * 20
    old_text = body + '\n\n查看原文 →'
    new_text = body + '\n\n赞 523 · 未标原创 · 图文 · 组内第 1 篇 · 数据采集于 2026-12-17 14:10\n\n查看原文 →'
    def _with_para_ev(it):
        h = it['content']['sha256']
        ev = []; start = 0
        for i, p in enumerate(it['content']['text'].split('\n\n')):
            end = start + len(p)
            if p.strip(): ev.append({'id': f'p{i:04}', 'kind': 'text', 'content_sha256': h, 'locator': {'start': start, 'end': end}})
            start = end + 2
        it['evidence'] = ev
        return it
    old_item = _with_para_ev(_wechat_item('footer1', text=old_text))
    old_item['source']['captured_at'] = '2026-12-16T10:00:00+00:00'
    export_items([old_item], tmp_path)

    cfg = ir.stage_config('screening', tmp_path)
    screen_rec = _screen_record(old_item, text='旧版本初筛摘要。')
    atomic_json(ir.record_path(old_item, cfg, tmp_path), screen_rec, tmp_path)
    reader_cfg = {'provider': 'agy-cli', 'model': 'gemini-4-hydrogen-medium', 'effort': 'medium', 'method': ir.READER_VERSION}
    reader_rec = _reader_record(old_item, text='旧版本完整速览：核心观点与具体论据完整展开。' + '补充细节。' * 12)
    atomic_json(ir.record_path(old_item, reader_cfg, tmp_path), reader_rec, tmp_path)

    # Save a Focus selection record from the old_item (12-16 version).
    as_of = dt.datetime.now(dt.timezone.utc)
    _, _, rf, _ = _focus_setup(tmp_path, [old_item])
    store = Store(tmp_path)
    try:
        items_old, _, _ = store.imports()
        ctx_old = iv.add_context(items_old, tmp_path)
        snap_old = {
            'input_key': 'snap-1216',
            'generated_at': as_of.isoformat(),
            'inputs': [{'item_key': ctx_old[0]['_key'], 'record_id': ctx_old[0]['source']['record_id'],
                        'source_revision': ctx_old[0]['_revision'],
                        'content_sha256': ctx_old[0]['content']['sha256'],
                        'quick_version': fb.digest(ctx_old[0].get('_preview') or ctx_old[0].get('_quick', {}))}],
        }
        crd_old = fb.cards(ctx_old, as_of)
        model_out = {
            'generic_ranking': ['C01'],
            'assessments': [{'card': 'C01', 'quality': 4, 'learn': '机制说明。', 'focus_links': [], 'new_lead': '',
                             'suggested_role': 'PRIORITY', 'deep_ready': 'YES', 'deep_ready_reason': 'ok', 'limitation_note': ''}],
            'rescue_requests': [],
            'risks': '',
        }
        rec_old = fb.build_record(items=ctx_old, snapshot=snap_old, events=[], rf=rf, model=model_out, as_of=as_of,
                                  origin={'kind': 'MODEL_RUN', 'model': 'test', 'effort': 'low'})
        fb.save_selection(tmp_path, rec_old)

        # Now add the 12-17 revision that only differs by the trailing capture stats line.
        new_item = _with_para_ev(_wechat_item('footer1', text=new_text))
        new_item['source']['published_at'] = old_item['source']['published_at']
        new_item['source']['captured_at'] = '2026-12-17T10:00:00+00:00'
        export_items([new_item], tmp_path)

        items_new, _, _ = store.imports()
        store.refresh.active = {'id': 'plan-footer-reuse', 'status': 'RUNNING', 'started_at': refresh.now()}
        with patch('daily_brief.admission', return_value=None):
            store.refresh._brief_plan(items_new)
        tasks = store.refresh.active['tasks']
        assert len(tasks) == 1
        assert tasks[0]['status'] == 'DONE'
        assert tasks[0]['reused'] is True

        ctx_new = iv.add_context(items_new, tmp_path)
        assert ctx_new[0]['_preview']['quick_insight'] == '旧版本初筛摘要。'
        assert ctx_new[0]['_reader_quick']['quick_insight'].startswith('旧版本完整速览')

        snap_new = {
            'input_key': 'snap-1217',
            'generated_at': as_of.isoformat(),
            'inputs': [{'item_key': ctx_new[0]['_key'], 'source_revision': ctx_new[0]['_revision'],
                        'content_sha256': ctx_new[0]['content']['sha256'],
                        'quick_version': fb.digest(ctx_new[0].get('_preview') or ctx_new[0].get('_quick', {}))}],
        }
        _, crd_new, _ = fb.update_material(ctx_new, snap_new, [], as_of, rf)
        new_cards, _, reused_count = fb.prior_judgments(tmp_path, crd_new, rf)
        assert reused_count == 1
        assert new_cards == []
    finally:
        store.close()




