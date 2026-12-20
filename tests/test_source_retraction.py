"""Whole-source retraction and recovery, with local fixtures and fake model hooks."""
from datetime import datetime, timedelta, timezone
import inspect
import json
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import pytest

import daily_brief
import editorial
import focus_brief
import refresh
import source_retraction as retract
import youdianyisi_cards as cards
import youdianyisi_dutou as dutou
import youdianyisi_net as net
import youdianyisi_net2 as net2
import youdianyisi_store as st
import youdianyisi_today_band as band
from test_youdianyisi_net2 import A, S, by_mid, link, mech, member, write
from test_youdianyisi_today_band import attach as attach_receipt
from server import focus_brief_state

KEY = 'WeChatRSS:fixture'
OTHER = 'WeChatRSS:other'
NOTE = '只保存的理由 QUARANTINE_7243'
DAY = '2026-12-12'


def card(root, key, sid):
    st.write_json(cards.card_path(root, key), {
        'key': key, 'title': '来源 ' + key, 'day': DAY, 'origin': 'GENERATED',
        'points': [{'sid': sid, 'tier': '有意思', 'supported': True, 'kind': '机制',
                    'this_source': '证据中的一点', 'basis': '依据', 'basis_kind': '作者解释',
                    'quote': '引文', 'paragraph_id': 'P1', 'paragraph': '引文段落'}],
    })


@pytest.fixture
def stored(tmp_path):
    one, two, three, four = (
        member('P900', KEY), member('P901', KEY), member('P002', OTHER), member('P003', 'another'),
    )
    write(tmp_path, [mech('M01', [one]), mech('M02', [two, three, four])],
          pool_extra={'P902': {**one, 'sid': KEY+'-1', 'member': False}},
          integrate={'items': {'A01': A('A01', KEY), 'S01': S('S01', OTHER)},
                     'links': [link('A01', 'M01'), link('S01', 'M02')]})
    card(tmp_path, KEY, KEY+'-1')
    st.write_json(st.path(tmp_path, 'today', DAY+'.json'), {'chosen': [{'key': KEY, 'sid': KEY+'-1'}]})
    attach_receipt(tmp_path, DAY, [('P902', KEY)], added=[('M01', 'P900')])
    return tmp_path


def candidates():
    now = datetime.now(timezone.utc)

    def source(key):
        return {'_key': key, 'kind': 'article', 'title': key, '_revision': 'rev',
                'source': {'record_id': key, 'name': '例子', 'system': 'WeChatRSS',
                           'published_at': (now-timedelta(hours=1)).isoformat(), 'captured_at': now.isoformat()},
                'content': {'sha256': 'hash', 'text': '原文' * 40}, 'access': {'status': 'full'},
                'evidence': [1], '_preview': {'text': '速览'}}

    items = list(map(source, (KEY, OTHER)))
    inputs = [{'item_key': i['_key'], 'record_id': i['_key'], 'source_revision': 'rev',
               'content_sha256': 'hash', 'quick_version': editorial.digest(i['_preview'])} for i in items]
    snapshot = {'input_key': 'fixture', 'generated_at': now.isoformat(), 'inputs': inputs,
                'picks': [{**r, 'grounding_status': 'VERIFIED'} for r in inputs]}
    return now, items, snapshot


def assert_retracted(root):
    view = net2.net2_view(root)
    assert KEY not in view['by_source']
    assert all(m['article'] != KEY for m in view['materials'])
    assert view['pool_unattached'] == 0
    assert view['pool_points'] == []
    assert len(view['questions']) == 2
    assert [(q['total'], q['status']) for q in view['questions']] == [(0, 'candidate'), (3, 'candidate')]
    assert cards.cards_for(root, KEY) is None
    assert cards.today_cards(root, DAY) == []
    assert band.band_view(root, DAY)['counts'] == {'new_points': 0, 'new_questions': 0, 'attached': 0, 'pool': 0}


def test_retract_and_undo_restore_bytes_and_projections(stored, monkeypatch):
    net_file, card_file = net.net_path(stored), cards.card_path(stored, KEY)
    original, card_original = net_file.read_bytes(), card_file.read_bytes()
    before = net2.net2_view(stored)
    assert before['pool_unattached'] == 1
    assert len(before['pool_points']) == 1 and before['pool_points'][0]['key'] == KEY
    assert len(cards.today_cards(stored, DAY)) == 1

    now, items, snapshot = candidates()
    record = {'selection': {'top': [{'item_key': KEY}], 'additional': [{'item_key': OTHER}], 'count': 2},
              'rf_sha256': 'fixture', 'origin': {'kind': 'MODEL_RUN'}}
    monkeypatch.setattr(focus_brief.research_focus, 'load', lambda root: {'_sha256': 'fixture'})
    monkeypatch.setattr(focus_brief.research_focus, 'public', lambda *args: {})
    monkeypatch.setattr(focus_brief, 'records', lambda *args: [record])
    monkeypatch.setattr(focus_brief, 'served', lambda root, selected, *args: selected)
    monkeypatch.setattr(focus_brief, 'availability', lambda *args, **kwargs: {})
    assert daily_brief.build(items, snapshot, now=now)['picks'][0]['item_key'] == KEY

    result = retract.change(stored, KEY, 'retract', note=NOTE)
    backup = stored / 'backups/retract' / result['undo']
    receipt = json.loads((backup / 'receipt.json').read_bytes())
    assert receipt['note'] == NOTE and not receipt['agent_test']
    assert (backup / net_file.name).read_bytes() == original
    assert KEY not in {e['key'] for e in net.load(stored)['pool_pids'].values()}
    assert_retracted(stored)
    blocked = retract.keys(stored)
    daily = daily_brief.build(items, snapshot, now=now, retracted=blocked)
    assert [p['item_key'] for p in daily['picks']] == [OTHER] and KEY in daily['item_keys']
    focus = focus_brief_state(stored, snapshot, items=items, retracted=blocked)
    assert focus['record']['selection']['top'] == []
    assert focus['records'][0]['selection']['count'] == 1
    assert record['selection']['top'] == [{'item_key': KEY}]

    retract.change(stored, KEY, 'undo', expected=result['undo'])
    assert net_file.read_bytes() == original and card_file.read_bytes() == card_original
    assert before['counts'] == net2.net2_view(stored)['counts']
    assert len(cards.today_cards(stored, DAY)) == 1


def test_future_update_and_attach_use_only_available_sources(stored, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    retract.change(stored, KEY, 'retract', note=NOTE)
    now, items, snapshot = candidates()
    worker = refresh.Refresh(SimpleNamespace(root=stored))
    worker.active = {'id': 'fixture'}
    monkeypatch.setattr(worker, '_save', lambda: None)
    monkeypatch.setattr('insight_view.add_context', lambda rows, root: rows)
    monkeypatch.setattr('reader_settings.sources', lambda *args, **kwargs: [])
    monkeypatch.setattr(daily_brief, 'admission', lambda *a, **k: None)

    def rank(rows, *args):
        return [{'item_key': i['_key']} for i in rows]

    monkeypatch.setattr('lean_editorial.picks', rank)
    inputs, picks = worker._brief_publish(items)
    assert [i['_key'] for i in inputs] == [OTHER]
    assert [p['item_key'] for p in picks] == [OTHER]

    observed = []

    def fake_focus(prompt, *args, **kwargs):
        observed.append(prompt)
        return {}

    monkeypatch.delenv('PERSONAL_INSIGHT_FOCUS_FIXTURE', raising=False)
    monkeypatch.setattr(focus_brief, 'focus_model', lambda data: 'deepseek-v4-pro')
    monkeypatch.setattr('model_routes.config', lambda *args: {'model': 'fake', 'provider': 'deepseek'})
    monkeypatch.setattr('candidate_provider.invoke', fake_focus)
    focus_brief.run_model(items=items, snapshot=snapshot, events=[], rf={
        'questions': [], 'leads': [], 'directions': [], '_sha256': 'fixture', 'rf_version': 'fixture', 'rules': {'target_min': 1, 'target_max': 2},
    }, as_of=now, data=stored, ledger=stored / 'fake-ledger.jsonl')
    assert OTHER in observed[0] and KEY not in observed[0]

    def no_call(*args, **kwargs):
        pytest.fail('A retracted source must never reach card generation or attach.')

    original_card = cards.card_path(stored, KEY).read_bytes()
    cards.write_read_through_card(stored, KEY, {'key': KEY}, no_call)
    assert cards.card_path(stored, KEY).read_bytes() == original_card
    assert cards.generate(stored, [KEY], loader=no_call, call=no_call)['skipped'] == [{'key': KEY, 'why': 'retracted'}]
    assert net.attach(stored, call=no_call)['reason'] == 'no_new_points'
    card(stored, OTHER, OTHER+'-new')

    def fake_attach(root, source, step, prompt, schema, **kwargs):
        observed.append(prompt)
        return {}, 'fixture'

    assert net.attach(stored, call=fake_attach, cap=999999)['status'] == 'DONE'
    assert 'P903' in net.load(stored)['pool_pids'], 'Reserve retracted IDs until undo'
    assert all(NOTE not in p and 'QUARANTINE_7243' not in p for p in observed)
    for build in (focus_brief.prompt, focus_brief.cards, cards._doc, cards._blocks, net.attach, net._check_blocks):
        source = inspect.getsource(build)
        assert not any(token in source for token in ('receipt.json', 'backups/retract', 'QUARANTINE_7243'))
    retract.change(stored, KEY, 'undo')
    assert net.load(stored)['pool_pids']['P903']['key'] == OTHER
    assert net.load(stored)['pool_pids']['P902']['key'] == KEY
    # Undo restores the one live source of this fixture, not its stale 'qualified' bit.
    q = by_mid(net2.net2_view(stored))['M01']
    assert q['points'] == 1 and not q['qualified'] and q['status'] == 'candidate'


def test_agent_test_overlay_and_stale_toast(stored):
    baseline = net.net_path(stored).read_bytes()
    first = retract.change(stored, KEY, 'retract', agent_test=True)['undo']
    receipt = stored / 'backups/retract' / first / 'receipt.json'
    assert json.loads(receipt.read_bytes())['agent_test'] is True
    assert net.net_path(stored).read_bytes() == baseline
    assert retract.keys(stored) == set()
    assert cards.cards_for(stored, KEY)
    with retract.test_view(True):
        assert_retracted(stored)
    retract.change(stored, KEY, 'undo', agent_test=True)
    second = retract.change(stored, KEY, 'retract', agent_test=True)['undo']
    assert second != first
    assert retract.change(stored, KEY, 'undo', agent_test=True, expected=first)['retracted']
    retract.change(stored, KEY, 'undo', agent_test=True, expected=second)
    assert net.net_path(stored).read_bytes() == baseline
    assert not st.path(stored, retract.TEST).exists()


@pytest.mark.parametrize('which', ['update', 'attach', 'queued'])
def test_running_jobs_refuse_before_changes(stored, which):
    store = SimpleNamespace(refresh=SimpleNamespace(guard=Lock(), active=None, _yd_job=None), focus_guard=Lock())
    if which == 'queued':
        store.refresh._yd_job = ('fixture', [KEY], [])
        lock = None
    else:
        lock = store.refresh.guard if which == 'update' else dutou._LOCK
        lock.acquire()
    try:
        with pytest.raises(refresh.RefreshBusy, match='正在更新或挂接'):
            with retract.idle(store):
                pytest.fail('No retraction can start while a job is active')
    finally:
        if lock:
            lock.release()
    assert not (Path(stored) / 'backups/retract').exists()


def test_backup_failure_leaves_net_and_cards_intact(stored, monkeypatch):
    net_file, card_file = net.net_path(stored), cards.card_path(stored, KEY)
    original, card_original = net_file.read_bytes(), card_file.read_bytes()
    write_bytes = retract._write

    def fail_receipt(path, content):
        if path.name == 'receipt.json':
            raise OSError('fixture: disk write failed')
        write_bytes(path, content)

    monkeypatch.setattr(retract, '_write', fail_receipt)
    with pytest.raises(OSError):
        retract.change(stored, KEY, 'retract')
    assert net_file.read_bytes() == original
    assert card_file.read_bytes() == card_original
    assert retract.keys(stored) == set()
