"""有点意思 wiring: refresh hook, service, HTTP endpoints. Temp roots and fake model calls only: no Token, no network."""
import http.client, json, sys, threading, time
from pathlib import Path

import pytest

import youdianyisi_store as st
import youdianyisi_cards as cards
import youdianyisi_net as net
import youdianyisi_service as ys
from server import make_server
from test_youdianyisi import Fake, FakeNet, FakeDeep, PARTS, verdicts, deep_net, seeded_net, put_card, spend_row, TODAY


def long_item(key):
    paras = [f'{key} 铺垫。' + '这是一段用来凑够字数的正文。' * 300, f'{key} 第二段，这里有一句可以逐字引用的话。', f'{key} 第三段，支撑的内容。']
    return {'_key': key, 'kind': 'article', 'title': f'T-{key}', 'source': {'published_at': '2026-12-03T10:00:00+00:00'}, 'content': {'text': '\n'.join(paras)}}


def loader(root, key):
    if key.startswith('bad'): raise ValueError('读不到')
    return long_item(key)


@pytest.fixture(autouse=True)
def saved_codex_routes(tmp_path):
    # These synthetic responses exercise the single-batch Codex settings.
    from reader_settings import path
    settings = path(tmp_path)
    settings.parent.mkdir(exist_ok=True)
    settings.write_text('{"sources": [], "cards_model": "sol61", "attach_model": "sol61"}')


class Dispatch:
    """cards calls and attach calls share one fake: routed by the ledger source."""
    def __init__(self, cards_fake=None, net_fake=None):
        self.cards_fake, self.net_fake, self.calls = cards_fake or Fake(), FakeNet([]) if net_fake is None else (None if net_fake == 'raise' else net_fake), []

    def __call__(self, root, source, step, prompt, schema, model=None):
        self.calls.append((source, step))
        if source == 'refresh:attach':
            if self.net_fake is None: raise ValueError('attach boom')
            return self.net_fake(root, source, step, prompt, schema, model=model)
        return self.cards_fake(root, source, step, prompt, schema, model=model)


# ---------- refresh_step (cards + attach inside the refresh job) ----------

def test_refresh_step_generates_cards_then_attaches(tmp_path):
    seeded_net(tmp_path)
    d = Dispatch(net_fake=FakeNet([0]))
    r = ys.refresh_step(tmp_path, ['k1', 'k2'], loader, call=d)
    assert r['state'] == 'DONE' and r['cards']['done'] == 2 and r['attach']['status'] == 'DONE'
    assert [c for c in d.calls if c[0] == 'refresh:cards'] == [('refresh:cards', 'points'), ('refresh:cards', 'check')]
    assert r['label'].startswith('有点意思卡片：完成 2 篇')
    assert cards.cards_for(tmp_path, 'k1') is not None


def test_refresh_step_disabled_makes_no_call(tmp_path):
    st.save_settings(tmp_path, cards_enabled=False)
    d = Dispatch()
    r = ys.refresh_step(tmp_path, ['k1'], loader, call=d)
    assert r['state'] == 'DISABLED' and r['label'] == '有点意思卡片：已关闭' and d.calls == []


def test_refresh_step_over_cap_is_pending_not_failed_and_calls_nothing(tmp_path):
    spend_row(tmp_path, 'refresh:cards', 200000)
    d = Dispatch()
    r = ys.refresh_step(tmp_path, ['k1', 'k2'], loader, call=d)
    assert r['state'] == 'PENDING' and r['reason'] == 'cap' and r['cards']['pending'] == 2 and '待办' in r['label'] and d.calls == []


def test_refresh_step_cap_reached_mid_run_stops_without_retry(tmp_path):
    st.save_settings(tmp_path, daily_token_cap=1)  # first call would already pass the cap
    d = Dispatch()
    r = ys.refresh_step(tmp_path, ['k1'], loader, call=d, cap=None)
    assert r['state'] == 'PENDING' and d.calls == []


def test_refresh_step_model_failure_is_contained_and_not_retried(tmp_path):
    d = Dispatch(cards_fake=Fake(fail_step='points'))
    r = ys.refresh_step(tmp_path, ['k1'], loader, call=d)
    assert r['state'] == 'FAILED' and 'model_error' in r['reason'] and len(d.calls) == 1  # one attempt, no retry
    assert r['label'].startswith('有点意思卡片：失败')


def test_refresh_step_attach_failure_keeps_cards(tmp_path):
    seeded_net(tmp_path)
    d = Dispatch(net_fake='raise')  # attach raises
    r = ys.refresh_step(tmp_path, ['k1'], loader, call=d)
    assert r['state'] == 'FAILED' and r['attach']['status'] == 'FAILED' and cards.cards_for(tmp_path, 'k1') is not None


def test_refresh_step_never_raises_even_on_a_broken_loader_or_settings(tmp_path):
    r = ys.refresh_step(tmp_path, ['bad1'], loader, call=Dispatch())
    assert r['state'] in ('DONE', 'SKIPPED') and r['cards']['done'] == 0  # unreadable source is skipped, not an error
    (tmp_path / 'youdianyisi').mkdir(exist_ok=True); (tmp_path / 'youdianyisi' / 'settings.json').write_text('{broken')
    assert ys.refresh_step(tmp_path, ['k1'], loader, call=Dispatch())['state'] in ('DONE', 'PENDING')  # unreadable settings fall back to defaults; nothing raises


def test_refresh_step_second_run_reuses_cards(tmp_path):
    d = Dispatch()
    ys.refresh_step(tmp_path, ['k1'], loader, call=d)
    n = len(d.calls)
    r = ys.refresh_step(tmp_path, ['k1'], loader, call=d)
    assert len(d.calls) == n and r['cards']['existing'] == 1


# ---------- the Refresh method (the hook itself) ----------

class Harness:
    def __init__(self, tmp_path, monkeypatch, mode='brief', picks=('k1',), enabled=True, call=None):
        if enabled: monkeypatch.setenv('PERSONAL_INSIGHT_YOUDIANYISI', '1')
        else: monkeypatch.delenv('PERSONAL_INSIGHT_YOUDIANYISI', raising=False)
        self.store = make_server(tmp_path, 0).store
        m = self.store.refresh
        m.active = {'mode': mode, 'failures': [{'stage': 'source', 'message': 'x'}], 'tasks': []}
        self.saved = []
        monkeypatch.setattr(m, '_save', lambda: self.saved.append(1))
        monkeypatch.setattr(m, '_stage', lambda v: self.saved.append(v))
        monkeypatch.setattr(m, '_picks', lambda: list(picks))
        self.store.youdianyisi_loader = lambda: loader
        self.store.youdianyisi_call = call
        self.m = m

    def close(self): self.store.close()


def test_hook_runs_for_a_brief_and_reports_status(tmp_path, monkeypatch):
    h = Harness(tmp_path, monkeypatch, call=Dispatch())
    try:
        h.m._youdianyisi_step()
        assert h.m.active['youdianyisi']['state'] == 'DONE' and h.m.active['youdianyisi']['label'].startswith('有点意思卡片：完成 1 篇')
        assert [f['stage'] for f in h.m.active['failures']] == ['source']  # no failure added on success
    finally: h.close()


def test_hook_failure_is_isolated_and_marks_only_its_own_stage(tmp_path, monkeypatch):
    h = Harness(tmp_path, monkeypatch, call=Dispatch(cards_fake=Fake(fail_step='points')))
    try:
        h.m._youdianyisi_step()  # must not raise
        assert h.m.active['youdianyisi']['state'] == 'FAILED'
        assert [f['stage'] for f in h.m.active['failures']] == ['source', 'youdianyisi']  # unresolved failure -> the refresh finishes PARTIAL
    finally: h.close()


def test_hook_rerun_replaces_its_own_earlier_failure(tmp_path, monkeypatch):
    h = Harness(tmp_path, monkeypatch, call=Dispatch())
    try:
        h.m.active['failures'].append({'stage': 'youdianyisi', 'message': 'old'})
        h.m._youdianyisi_step()
        assert [f['stage'] for f in h.m.active['failures']] == ['source']
    finally: h.close()


def test_hook_survives_a_broken_loader(tmp_path, monkeypatch):
    h = Harness(tmp_path, monkeypatch, call=Dispatch())
    try:
        def boom(): raise RuntimeError('no loader')
        h.store.youdianyisi_loader = boom
        h.m._youdianyisi_step()
        assert h.m.active['youdianyisi']['state'] == 'FAILED' and any(f['stage'] == 'youdianyisi' for f in h.m.active['failures'])
    finally: h.close()


def test_hook_is_inert_without_the_switch_and_for_non_brief_jobs(tmp_path, monkeypatch):
    d = Dispatch()
    h = Harness(tmp_path, monkeypatch, enabled=False, call=d)
    try:
        h.m._youdianyisi_step()
        assert 'youdianyisi' not in h.m.active and d.calls == []
    finally: h.close()
    h = Harness(tmp_path / 'b', monkeypatch, mode='quick', call=d) if (tmp_path / 'b').mkdir() is None else None
    try:
        h.m._youdianyisi_step()
        assert 'youdianyisi' not in h.m.active and d.calls == []
    finally: h.close()


def test_hook_with_no_picks_does_nothing(tmp_path, monkeypatch):
    d = Dispatch()
    h = Harness(tmp_path, monkeypatch, picks=(), call=d)
    try:
        h.m._youdianyisi_step()
        assert 'youdianyisi' not in h.m.active and d.calls == []
    finally: h.close()


# ---------- HTTP endpoints ----------

class Server:
    def __init__(self, root):
        self.server = make_server(root, 0); self.store = self.server.store
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port
        self.token = json.loads(self.req('GET', '/api/state')[2])['csrf']

    def req(self, method, path, body=None, csrf=True):
        h = {'Host': f'127.0.0.1:{self.port}'}
        if method == 'POST':
            h['Origin'] = f'http://127.0.0.1:{self.port}'; h['Content-Type'] = 'application/json'
            if csrf: h['X-Workspace-CSRF'] = self.token
        c = http.client.HTTPConnection('127.0.0.1', self.port)
        c.request(method, path, json.dumps(body) if body is not None else None, h)
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, dict(r.headers), data

    def json(self, *a, **k):
        s, _, b = self.req(*a, **k); return s, json.loads(b)

    def close(self): self.server.shutdown(); self.server.server_close(); self.store.close()


@pytest.fixture
def srv(tmp_path, monkeypatch):
    calls = []

    def boom(*a, **k): calls.append(a[2:4]); raise AssertionError('a GET must never call a model')
    monkeypatch.setattr(st, 'default_call', boom)
    s = Server(tmp_path); s.store.youdianyisi_call = boom; s.calls = calls
    yield s
    s.close()


def test_get_endpoints_never_call_a_model_and_return_stored_data(srv, tmp_path):
    seeded_net(tmp_path); deep_net(tmp_path)
    put_card(tmp_path, 'c1', [('新机制', '有意思', True), ('点子', '不要', True)]); cards.rebuild_index(tmp_path)
    s, today = srv.json('GET', '/api/youdianyisi/today')
    assert s == 200 and [c['key'] for c in today['cards']] == ['c1'] and today['cards'][0]['marker'] == 'AI_INTERPRETATION'
    s, c = srv.json('GET', '/api/youdianyisi/cards?key=c1&key=nope')
    assert s == 200 and [p['tier'] for p in c['cards']['c1']['points']] == ['有意思'] and c['cards']['nope'] is None
    assert 'paragraph' not in c['cards']['c1']['points'][0] and 'support' not in c['cards']['c1']['points'][0]
    s, n = srv.json('GET', '/api/youdianyisi/net')
    assert s == 200 and n['qualified'][0]['mid'] == 'M01' and n['counts']['mechanisms'] == 1
    s, d = srv.json('GET', '/api/youdianyisi/deep?mid=M01')
    assert s == 200 and d['deep'] is None and d['job']['state'] == 'IDLE'
    assert srv.json('GET', '/api/youdianyisi/settings')[0] == 200
    assert srv.json('GET', '/api/youdianyisi/nothing')[0] == 404
    assert srv.calls == []


def test_deep_get_rejects_a_path_like_mid(srv):
    assert srv.json('GET', '/api/youdianyisi/deep?mid=../x')[0] == 400
    assert srv.json('GET', '/api/youdianyisi/deep')[0] == 400


def test_settings_roundtrip_and_validation(srv, tmp_path):
    s, v = srv.json('GET', '/api/youdianyisi/settings')
    assert v['cards_enabled'] is True and v['daily_token_cap'] == 150000 and v['spend_today'] == 0 and v['deep_spend_today'] == 0
    spend_row(tmp_path, 'refresh:cards', 1200); spend_row(tmp_path, 'question-deep:M01', 30000)
    s, v = srv.json('POST', '/api/youdianyisi/settings', {'cards_enabled': False, 'daily_token_cap': 5000})
    assert s == 200 and v['cards_enabled'] is False and v['daily_token_cap'] == 5000 and v['spend_today'] == 31200 and v['deep_spend_today'] == 30000
    assert st.settings(tmp_path)['cards_enabled'] is False
    for bad in ({'daily_token_cap': -1}, {'daily_token_cap': '5'}, {'cards_enabled': 'yes'}, {'nope': 1}, {}, {'attach_enabled': 1}):
        assert srv.json('POST', '/api/youdianyisi/settings', bad)[0] == 400, bad
    assert st.settings(tmp_path)['daily_token_cap'] == 5000  # failed posts changed nothing
    assert srv.json('POST', '/api/youdianyisi/settings', {'cards_enabled': True}, csrf=False)[0] == 403


def test_deep_post_needs_csrf_and_a_known_mechanism(srv, tmp_path):
    seeded_net(tmp_path)
    assert srv.json('POST', '/api/youdianyisi/deep', {'mid': 'M01'}, csrf=False)[0] == 403
    assert srv.json('POST', '/api/youdianyisi/deep', {'mid': 'M99'})[0] == 400
    assert srv.json('POST', '/api/youdianyisi/deep', {'mid': 5})[0] == 400
    assert srv.calls == []


def test_deep_post_is_single_flight_per_mid_and_stores_the_result(srv, tmp_path):
    deep_net(tmp_path)
    ys._JOBS.clear()
    gate, started = threading.Event(), threading.Event()
    inner = FakeDeep(PARTS, verdicts(), {'P004': True})

    def slow(root, source, step, prompt, schema, model=None):
        started.set(); gate.wait(5); return inner(root, source, step, prompt, schema, model=model)
    srv.store.youdianyisi_call = slow
    s, a = srv.json('POST', '/api/youdianyisi/deep', {'mid': 'M01'})
    assert s == 200 and a['job']['state'] == 'RUNNING'
    started.wait(5)
    s, b = srv.json('POST', '/api/youdianyisi/deep', {'mid': 'M01'})
    assert b['job']['state'] == 'RUNNING' and b['job']['started_at'] == a['job']['started_at']
    s, g = srv.json('GET', '/api/youdianyisi/deep?mid=M01')
    assert g['job']['state'] == 'RUNNING' and g['job']['step'] == 'counter' and g['deep'] is None
    gate.set()
    for _ in range(100):
        s, g = srv.json('GET', '/api/youdianyisi/deep?mid=M01')
        if g['job']['state'] != 'RUNNING': break
        time.sleep(0.05)
    assert g['job']['state'] == 'DONE' and g['deep']['label'] == 'AI 解读 · 跨来源' and g['deep']['footer'] == '另有 2 句未通过核验，未显示'
    assert [c[1] for c in inner.calls] == ['counter', 'deep', 'vcheck']  # one run, three calls
    ys._JOBS.clear()


def test_deep_failure_is_reported_and_not_retried(srv, tmp_path):
    deep_net(tmp_path)
    ys._JOBS.clear()
    inner = FakeDeep(PARTS, verdicts(), {}, fail='deep')
    srv.store.youdianyisi_call = inner
    srv.json('POST', '/api/youdianyisi/deep', {'mid': 'M01'})
    for _ in range(100):
        s, g = srv.json('GET', '/api/youdianyisi/deep?mid=M01')
        if g['job']['state'] != 'RUNNING': break
        time.sleep(0.05)
    assert g['job']['state'] == 'FAILED' and g['job']['failed_step'] == 'deep' and g['deep'] is None
    assert [c[1] for c in inner.calls] == ['counter', 'deep']
    ys._JOBS.clear()


def test_defer_then_background_writes_the_outcome_into_the_finished_record(tmp_path, monkeypatch):
    """12-10 (user): the brief is ready before the cards; the cards + attach run afterwards and land in the finished record."""
    import json as _j
    h = Harness(tmp_path, monkeypatch, call=Dispatch())
    try:
        h.m.active['id'] = 'R1'
        h.m._youdianyisi_defer()
        assert h.m.active['youdianyisi']['state'] == 'RUNNING' and h.m._yd_job == ('R1', ['k1'], [])
        d = h.m.folder / 'R1'; d.mkdir(parents=True, exist_ok=True)
        (d / 'receipt.json').write_text(_j.dumps({**h.m.active, 'status': 'SUCCESS', 'started_at': '2026-12-10T00:00:00', 'updated_at': '2026-12-10T00:00:01'}))
        h.m._youdianyisi_background(*h.m._yd_job)
        rec = next(r for r in h.m.records() if r['id'] == 'R1')
        assert rec['youdianyisi']['state'] == 'DONE' and rec['status'] == 'SUCCESS' and rec['metrics']['youdianyisi_finished_at']
        assert len(list(d.glob('*.json'))) == 2  # receipt + one new checkpoint, so records() sees the newest state
    finally: h.close()


def test_background_failure_marks_the_record_partial(tmp_path, monkeypatch):
    import json as _j
    h = Harness(tmp_path, monkeypatch, call=Dispatch(cards_fake=Fake(fail_step='points')))
    try:
        d = h.m.folder / 'R2'; d.mkdir(parents=True, exist_ok=True)
        (d / 'receipt.json').write_text(_j.dumps({'id': 'R2', 'status': 'SUCCESS', 'failures': [], 'started_at': '2026-12-10T00:00:00', 'updated_at': '2026-12-10T00:00:01'}))
        h.m._youdianyisi_background('R2', ['k1'], [])
        rec = next(r for r in h.m.records() if r['id'] == 'R2')
        assert rec['youdianyisi']['state'] == 'FAILED' and rec['status'] == 'PARTIAL' and rec['failures'][-1]['stage'] == 'youdianyisi'
    finally: h.close()


def test_restart_defers_interrupted_picks_until_next_update(tmp_path, monkeypatch):
    from refresh import Refresh, now
    from wechat_acquisition import atomic_json
    from unittest.mock import Mock

    h = Harness(tmp_path, monkeypatch, call=Dispatch())
    try:
        # A pre-fix receipt contains no explicit keys. Recover them from the saved recommendation.
        atomic_json(tmp_path / 'editorial/batches/brief-previous.json',
                    {'picks': [{'item_key': 'k1'}, {'item_key': 'k2'}]}, tmp_path)
        receipt = h.m.folder / 'old' / 'receipt.json'
        atomic_json(receipt, {'id': 'old', 'mode': 'brief', 'status': 'SUCCESS',
            'started_at': now(), 'recommendation_key': 'previous',
            'youdianyisi': {'state': 'RUNNING'}}, tmp_path)
        before = receipt.read_bytes()
        step = Mock(return_value={'state': 'DONE'})
        monkeypatch.setattr(ys, 'refresh_step', step)
        recovered = Refresh(h.store)
        recovered.recover_youdianyisi()
        recovered.recover_youdianyisi()
        assert recovered.records()[0]['youdianyisi']['state'] == 'INTERRUPTED'
        assert recovered.records()[0]['youdianyisi']['label'] == '有点意思卡片：上次被中断，下次更新时补做'
        assert receipt.read_bytes() == before
        assert recovered._yd_pending() == ['k1', 'k2']
        assert len(list(receipt.parent.glob('*.json'))) == 2
        step.assert_not_called()

        recovered.active = {**h.m.active, 'id': 'new', 'started_at': now()}
        monkeypatch.setattr(recovered, '_picks', lambda: ['k2', 'k3'])
        recovered._youdianyisi_defer()
        job = recovered._yd_job
        assert job == ('new', ['k2', 'k3', 'k1'], [])
        recovered.active = None
        recovered.recover_youdianyisi()
        assert recovered.records()[0]['youdianyisi']['state'] == 'RUNNING'
        recovered._youdianyisi_background(*job)
        assert step.call_args.args[1] == ['k2', 'k3', 'k1']
        assert recovered.records()[0]['youdianyisi']['state'] == 'DONE'
        assert recovered._yd_pending() == []
    finally:
        h.close()
