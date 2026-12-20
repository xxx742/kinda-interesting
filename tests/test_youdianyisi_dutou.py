"""读透 → 网 (12-07, option B): fixtures and fake model calls only; no Token, no network."""
import pytest

import json, sys
from pathlib import Path

import youdianyisi_store as st
import youdianyisi_cards as cards
import youdianyisi_dutou as yd
import reading_record_live as L
from test_youdianyisi import Fake, FakeNet, seeded_net, spend_row
from test_youdianyisi_wiring import loader, Harness


@pytest.fixture(autouse=True)
def saved_codex_routes(tmp_path):
    # These synthetic responses exercise the single-batch Codex settings.
    from reader_settings import path
    settings = path(tmp_path)
    settings.parent.mkdir(exist_ok=True)
    settings.write_text('{"sources": [], "cards_model": "sol61", "attach_model": "sol61"}')


class Dispatch:
    def __init__(self, cards_fake=None, net_fake=None):
        self.cards_fake, self.net_fake, self.calls = cards_fake or Fake(), net_fake or FakeNet([0]), []

    def __call__(self, root, source, step, prompt, schema, model=None):
        self.calls.append((source, step))
        return (self.net_fake if step in ('attach',) or 'attach' in source else self.cards_fake)(root, source, step, prompt, schema, model=model)


def episode(key='ep1', valid=True):
    return {'_key': key, 'kind': 'episode', 'title': 'E', '_transcript_status': {'valid': valid}, 'transcript': {'segments': [{'id': 's1'}]} if valid else None}


def finished(root, key='ep1', **extra):
    st.write_json(L.record_path(root, key), {'key': key, 'up': [], 'down': [], 'merge': {}, **extra})


def test_eligible_only_for_a_transcribed_episode_or_article_with_a_finished_record(tmp_path):
    finished(tmp_path, 'ep1'); finished(tmp_path, 'b1', batch='x'); finished(tmp_path, 'a1'); finished(tmp_path, 'bk1')
    assert yd.eligible(tmp_path, episode('ep1'))
    assert not yd.eligible(tmp_path, episode('ep1', valid=False))       # no valid transcript
    assert not yd.eligible(tmp_path, episode('ep2'))                    # no record yet
    assert not yd.eligible(tmp_path, episode('b1'))                     # a batch (density-test) record is not a finished 读透
    assert yd.eligible(tmp_path, {**episode('a1'), 'kind': 'article'})
    assert not yd.eligible(tmp_path, {**episode('bk1'), 'kind': 'book'})
    assert not yd.eligible(tmp_path, None)


def test_hook_makes_points_attaches_and_marks_the_calls_dutou(tmp_path):
    seeded_net(tmp_path); finished(tmp_path)
    d = Dispatch()
    assert yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True) is True
    assert {c[0] for c in d.calls} == {'dutou:cards', 'dutou:attach'}
    s = yd.public(tmp_path, 'ep1')
    assert s['state'] == 'DONE' and s['points'] == 1 and s['attached'] == 1
    assert cards.cards_for(tmp_path, 'ep1') is not None and yd.pending_keys(tmp_path) == []


def test_untranscribed_episodes_and_books_start_nothing(tmp_path):
    finished(tmp_path, 'bk1'); finished(tmp_path, 'ep1')
    d = Dispatch()
    assert not yd.maybe_start(tmp_path, {**episode('bk1'), 'kind': 'book'}, loader, call=d, wait=True)
    assert not yd.maybe_start(tmp_path, episode('ep1', valid=False), loader, call=d, wait=True)
    assert d.calls == [] and yd.statuses(tmp_path) == {}


def test_article_without_card_makes_card_and_attaches(tmp_path):
    seeded_net(tmp_path); finished(tmp_path, 'a1')
    d = Dispatch()
    art = {'_key': 'a1', 'kind': 'article', 'title': 'A1'}
    assert yd.maybe_start(tmp_path, art, loader, call=d, wait=True) is True
    assert {c[0] for c in d.calls} == {'dutou:cards', 'dutou:attach'}
    s = yd.public(tmp_path, 'a1')
    assert s['state'] == 'DONE' and s['points'] == 1 and s['attached'] == 1


def test_article_with_existing_card_does_not_remake_card_only_attaches(tmp_path):
    seeded_net(tmp_path); finished(tmp_path, 'a1')
    put_card(tmp_path, 'a1', [('已有机制', '有意思', True)])
    d = Dispatch()
    art = {'_key': 'a1', 'kind': 'article', 'title': 'A1'}
    assert yd.maybe_start(tmp_path, art, loader, call=d, wait=True) is True
    assert {c[0] for c in d.calls} == {'dutou:attach'}
    s = yd.public(tmp_path, 'a1')
    assert s['state'] == 'DONE' and s['points'] == 1 and s['attached'] == 1


def test_article_dry_run_lists_no_card_and_net_matches_without_calling_model(tmp_path):
    seeded_net(tmp_path)
    finished(tmp_path, 'a1', up=[{'qid': 'M01', 'reused': True, 'answer': {'text': '答'}}], down=[])
    finished(tmp_path, 'a2'); put_card(tmp_path, 'a2', [('点', '有意思', True)])
    lines = []
    res = yd.article_dry_run(tmp_path, loader=lambda r, k: {'_key': k, 'kind': 'article', 'title': k}, out=lines.append)
    assert [x['key'] for x in res['no_card']] == ['a1']
    assert res['no_card'][0]['matched_mids'] == ['M01']
    assert [x['key'] for x in res['with_card']] == ['a2']
    assert any('no_card    a1' in x for x in lines)


def test_dutou_ledger_rows_count_against_the_daily_cap(tmp_path):
    assert 'dutou:cards' in st.POINT_STAGES and 'dutou:attach' in st.POINT_STAGES
    spend_row(tmp_path, 'dutou:cards', 200000)
    assert st.today_spend(tmp_path) == 200000
    finished(tmp_path)
    d = Dispatch()
    yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True)
    assert d.calls == [] and yd.public(tmp_path, 'ep1')['state'] == 'PENDING' and yd.public(tmp_path, 'ep1')['reason'] == 'cap'
    assert yd.pending_keys(tmp_path) == ['ep1']


def test_failed_step_is_kept_pending_and_never_retried(tmp_path):
    finished(tmp_path)
    d = Dispatch(cards_fake=Fake(fail_step='points'))
    yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True)
    assert len(d.calls) == 1 and yd.public(tmp_path, 'ep1')['state'] == 'FAILED' and yd.pending_keys(tmp_path) == ['ep1']


def test_next_update_includes_the_pending_key_and_clears_it_once_its_card_exists(tmp_path, monkeypatch):
    seeded_net(tmp_path); finished(tmp_path)
    spend_row(tmp_path, 'dutou:cards', 200000)
    yd.maybe_start(tmp_path, episode(), loader, call=Dispatch(), wait=True)
    assert yd.pending_keys(tmp_path) == ['ep1']
    (tmp_path / 'model-usage.jsonl').unlink()  # a new day
    d = Dispatch()
    h = Harness(tmp_path, monkeypatch, picks=(), call=d)
    try:
        h.m._youdianyisi_step()
    finally: h.close()
    assert {c[0] for c in d.calls} == {'refresh:cards', 'refresh:attach'}  # the Update's own ledger names
    assert yd.pending_keys(tmp_path) == [] and yd.public(tmp_path, 'ep1')['state'] == 'DONE' and cards.cards_for(tmp_path, 'ep1') is not None


def test_pending_key_stays_if_the_update_could_not_finish_it(tmp_path, monkeypatch):
    finished(tmp_path); yd._save_pending(tmp_path, ['ep1'])
    h = Harness(tmp_path, monkeypatch, picks=(), call=Dispatch(cards_fake=Fake(fail_step='points')))
    try:
        h.m._youdianyisi_step()
    finally: h.close()
    assert yd.pending_keys(tmp_path) == ['ep1']


def test_backfill_dry_run_lists_without_any_call_and_a_run_processes_only_missing(tmp_path, monkeypatch):
    real = L.build_input  # fixtures have article-shaped bodies; the episode transcript paragraphing is covered by its own tests
    monkeypatch.setattr(L, 'build_input', lambda item: real({**item, 'kind': 'article'}))
    seeded_net(tmp_path)
    finished(tmp_path, 'ep1'); finished(tmp_path, 'ep2'); finished(tmp_path, 'art1')

    def ld(root, key):
        if key == 'art1': return {'_key': key, 'kind': 'article'}
        return episode(key) if key != 'ep2' else episode(key, valid=False)
    lines = []

    def boom(*a, **k): raise AssertionError('dry run must not call a model')
    r = yd.backfill(tmp_path, loader=ld, call=boom, dry_run=True, out=lines.append)
    assert r['todo'] == ['ep1'] and r['results'] == {} and any('DRY RUN' in x for x in lines) and any('would process  ep1' in x for x in lines)
    assert [k for k, _ in r['skipped']] == ['ep2'] and yd.statuses(tmp_path) == {}
    d = Dispatch()
    r = yd.backfill(tmp_path, loader=lambda root, k: {**episode(k), **loader(root, k), 'kind': 'episode'} if k == 'ep1' else ld(root, k), call=d, dry_run=False, out=lines.append)
    assert r['results']['ep1']['state'] == 'DONE' and {c[0] for c in d.calls} == {'dutou:cards', 'dutou:attach'}


def test_the_reading_record_view_carries_the_outcome_read_only(tmp_path):
    rec = {'key': 'ep1', 'up': [], 'down': [], 'merge': {}}
    assert L.view(tmp_path, rec, {})['net_points'] is None
    yd._set_status(tmp_path, 'ep1', state='PENDING', reason='cap', points=0, attached=0)
    assert L.view(tmp_path, rec, {})['net_points']['state'] == 'PENDING'


# ---------- 12-07 r6: a podcast-v4 episode already has its card; the hook only attaches ----------

from test_youdianyisi import put_card


def v4_episode(root, key='ep1', checked=True, tiers=(('新机制', '有意思', True),), contract='podcast-v4'):
    finished(root, key, contract=contract)
    put_card(root, key, list(tiers), origin=contract)
    if not checked:
        c = st.read_json(cards.card_path(root, key)); c['checked'] = False; st.write_json(cards.card_path(root, key), c)


def test_v4_hook_runs_attach_only_no_cards_call(tmp_path):
    seeded_net(tmp_path); v4_episode(tmp_path)
    d = Dispatch()
    assert yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True) is True
    assert d.calls and {c[0] for c in d.calls} == {'dutou:attach'}  # the attach step's own calls; no cards call
    s = yd.public(tmp_path, 'ep1')
    assert s['state'] == 'DONE' and s['points'] == 1 and s['attached'] == 1 and yd.pending_keys(tmp_path) == []


def test_v5_hook_runs_attach_only_like_v4_and_backfill_treats_it_the_same(tmp_path):
    seeded_net(tmp_path); v4_episode(tmp_path, contract='podcast-v5')   # 12-09: a single-pass contract; the card exists, only attach runs
    assert yd.is_single_pass(tmp_path, 'ep1') and yd.is_v4(tmp_path, 'ep1')
    d = Dispatch()
    assert yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True) is True
    assert d.calls and {c[0] for c in d.calls} == {'dutou:attach'}
    s = yd.public(tmp_path, 'ep1')
    assert s['state'] == 'DONE' and s['points'] == 1 and s['attached'] == 1
    finished(tmp_path, 'ep9', contract='podcast-v5x'); assert not yd.is_single_pass(tmp_path, 'ep9')


def test_v4_hook_respects_the_daily_cap_and_keeps_the_key_pending(tmp_path):
    seeded_net(tmp_path); v4_episode(tmp_path)
    spend_row(tmp_path, 'dutou:attach', 200000)
    d = Dispatch()
    yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True)
    assert d.calls == [] and yd.public(tmp_path, 'ep1')['state'] == 'PENDING' and yd.public(tmp_path, 'ep1')['reason'] == 'cap'
    assert yd.pending_keys(tmp_path) == ['ep1']


def test_v4_attach_failure_is_failed_and_pending_not_retried(tmp_path):
    seeded_net(tmp_path); v4_episode(tmp_path)
    d = Dispatch(net_fake=FakeNet([0], fail='attach'))
    yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True)
    assert len(d.calls) == 1 and yd.public(tmp_path, 'ep1')['state'] == 'FAILED' and yd.pending_keys(tmp_path) == ['ep1']


def test_v4_with_an_unchecked_card_goes_the_cards_way_so_the_check_is_finished(tmp_path):
    seeded_net(tmp_path); v4_episode(tmp_path, checked=False)
    d = Dispatch()
    yd.maybe_start(tmp_path, episode(), loader, call=d, wait=True)
    assert ('dutou:cards', 'check') in d.calls


def test_a_v4_episode_with_points_and_no_attach_is_backfilled_but_a_v3_one_with_a_card_is_not(tmp_path):
    seeded_net(tmp_path); v4_episode(tmp_path, 'ep1'); finished(tmp_path, 'ep3'); put_card(tmp_path, 'ep3', [('新机制', '有意思', True)])
    lines = []
    r = yd.backfill(tmp_path, loader=lambda root, k: episode(k), call=lambda *a, **k: (_ for _ in ()).throw(AssertionError('dry')), dry_run=True, out=lines.append)
    assert r['todo'] == ['ep1'] and [k for k, _ in r['skipped']] == ['ep3']
    d = Dispatch()
    r = yd.backfill(tmp_path, loader=lambda root, k: episode(k), call=d, dry_run=False, out=lines.append)
    assert r['results']['ep1']['state'] == 'DONE' and {c[0] for c in d.calls} == {'dutou:attach'}
    assert yd.backfill(tmp_path, loader=lambda root, k: episode(k), dry_run=True, out=lines.append)['todo'] == []  # attached now: nothing left to do
