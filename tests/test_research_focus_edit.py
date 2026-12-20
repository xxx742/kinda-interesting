"""Package R: Research Focus editing, versioning, limits, agent-test isolation, CSRF/lock, and onboarded auto-set."""
import http.client
import json
import sys
import threading
from pathlib import Path

import pytest


import reader_settings
import research_focus
from server import make_server


def _seed_rf(root, num_questions=1):
    rf_dir = research_focus.folder(root)
    rf_dir.mkdir(parents=True, exist_ok=True)
    rf = {
        'schema_version': research_focus.SCHEMA,
        'rf_version': 'rf-v0.2b',
        'parent_version': 'rf-v0.2',
        'version_status': 'PILOT_BASELINE',
        'created_at': '2026-10-29T16:00:00+00:00',
        'provenance': {'author': 'test', 'user_decision': 'baseline'},
        'directions': [
            {'id': 'D1', 'name': 'AI 与组织', 'status': 'AI_INFERRED', 'evidence': ['test']},
        ],
        'questions': [
            {
                'id': f'Q{i}',
                'direction': 'D1',
                'text': f'问题 {i}',
                'status': 'AI_INFERRED',
                'evidence': ['test'],
            }
            for i in range(1, num_questions + 1)
        ],
        'leads': [],
        'rules': {'max_focus_rescues': 2},
    }
    (rf_dir / 'rf-v0.2b.json').write_text(json.dumps(rf, ensure_ascii=False))
    return rf


def test_new_version_written_and_parent_kept(tmp_path):
    orig = _seed_rf(tmp_path, num_questions=1)
    orig_bytes = (research_focus.folder(tmp_path) / 'rf-v0.2b.json').read_bytes()

    added = research_focus.save_edit(
        tmp_path,
        {'action': 'add_question', 'text': '新关注问题', 'new_direction': '新方向'},
    )
    assert added['rf_version'] == 'rf-v1'
    assert added['parent_version'] == 'rf-v0.2b'
    assert added['provenance'] == 'USER_EDIT'
    assert added['version_status'] == 'USER_CONFIRMED_VERSION'
    new_q = next(q for q in added['questions'] if q['text'] == '新关注问题')
    assert new_q['status'] == 'USER_CONFIRMED'
    new_d = next(d for d in added['directions'] if d['name'] == '新方向')
    assert new_d['status'] == 'USER_CONFIRMED'
    assert (research_focus.folder(tmp_path) / 'rf-v0.2b.json').read_bytes() == orig_bytes
    assert orig['rf_version'] == 'rf-v0.2b'

    edited = research_focus.save_edit(
        tmp_path,
        {'action': 'edit_question', 'id': 'Q1', 'text': '改写后的问题', 'direction_id': 'D1'},
    )
    assert edited['rf_version'] == 'rf-v2'
    assert edited['parent_version'] == 'rf-v1'
    q1 = next(q for q in edited['questions'] if q['id'] == 'Q1')
    assert q1['text'] == '改写后的问题'
    assert q1['status'] == 'USER_CONFIRMED'


def test_twelve_question_limit_and_archive_keeps_record(tmp_path):
    _seed_rf(tmp_path, num_questions=12)
    with pytest.raises(ValueError, match='12'):
        research_focus.save_edit(
            tmp_path,
            {'action': 'add_question', 'text': '第 13 个问题', 'direction_id': 'D1'},
        )

    archived = research_focus.save_edit(tmp_path, {'action': 'archive_question', 'id': 'Q1'})
    q1 = next(q for q in archived['questions'] if q['id'] == 'Q1')
    assert q1.get('archived') is True
    assert len([q for q in archived['questions'] if not q.get('archived')]) == 11

    added = research_focus.save_edit(
        tmp_path,
        {'action': 'add_question', 'text': '补入的新问题', 'direction_id': 'D1'},
    )
    assert len([q for q in added['questions'] if not q.get('archived')]) == 12


def test_reader_profile_length_limit(tmp_path):
    _seed_rf(tmp_path, num_questions=1)
    with pytest.raises(ValueError, match='120'):
        research_focus.save_edit(tmp_path, {'action': 'profile', 'reader_profile': '字' * 121})

    ok = research_focus.save_edit(tmp_path, {'action': 'profile', 'reader_profile': '字' * 120})
    assert ok['reader_profile'] == '字' * 120

    bad = dict(ok)
    bad.pop('_sha256', None)
    bad['reader_profile'] = '字' * 121
    with pytest.raises(ValueError, match='120'):
        research_focus.validate(bad)


def test_agent_test_isolation(tmp_path):
    _seed_rf(tmp_path, num_questions=1)
    live_before = sorted(p.name for p in research_focus.folder(tmp_path).glob('rf-*.json'))

    test_rf = research_focus.save_edit(
        tmp_path,
        {'action': 'profile', 'reader_profile': '测试模式画像'},
        agent_test=True,
    )
    assert test_rf['reader_profile'] == '测试模式画像'
    assert sorted(p.name for p in research_focus.folder(tmp_path).glob('rf-*.json')) == live_before
    assert not research_focus.load(tmp_path, agent_test=False).get('reader_profile')
    assert research_focus.load(tmp_path, agent_test=True)['reader_profile'] == '测试模式画像'


@pytest.fixture
def rf_server(tmp_path, monkeypatch):
    monkeypatch.setenv('PERSONAL_INSIGHT_MAIN', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_DEEP_V2', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_FOCUS_BRIEF', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_YOUDIANYISI', '1')
    _seed_rf(tmp_path, num_questions=1)
    srv = make_server(tmp_path, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv, tmp_path
    finally:
        srv.shutdown()
        srv.server_close()
        srv.store.close()


def _post_rf(port, payload, csrf=None, agent_test=False):
    headers = {
        'Host': f'127.0.0.1:{port}',
        'Origin': f'http://127.0.0.1:{port}',
        'Content-Type': 'application/json',
    }
    if csrf is not None:
        headers['X-Workspace-CSRF'] = csrf
    if agent_test:
        headers['X-Agent-Test'] = '1'
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    conn.request('POST', '/api/research-focus', body=json.dumps(payload).encode('utf-8'), headers=headers)
    resp = conn.getresponse()
    body = json.loads(resp.read().decode('utf-8'))
    conn.close()
    return resp.status, body


def test_post_research_focus_csrf_and_lock(rf_server):
    srv, tmp_path = rf_server
    port = srv.server_port

    # Missing CSRF -> 403
    status, _ = _post_rf(port, {'action': 'profile', 'reader_profile': '无 CSRF'})
    assert status == 403

    # Refresh active -> 409
    srv.store.refresh.active = True
    try:
        status, body = _post_rf(port, {'action': 'profile', 'reader_profile': '刷新中'}, csrf=srv.token)
        assert status == 409
        assert '刷新' in body['error']
    finally:
        srv.store.refresh.active = False

    # Valid CSRF in agent-test mode -> 200, writes only to agent-test folder
    status, body = _post_rf(
        port,
        {'action': 'profile', 'reader_profile': '通过接口保存'},
        csrf=srv.token,
        agent_test=True,
    )
    assert status == 200
    assert body['status'] == 'SAVED'
    assert body['research_focus']['reader_profile'] == '通过接口保存'
    assert not research_focus.load(tmp_path, agent_test=False).get('reader_profile')


def test_onboarded_auto_set_when_nonempty(tmp_path):
    assert not reader_settings.view(tmp_path)['onboarded']
    assert reader_settings.ensure_onboarded_if_nonempty(tmp_path, False) is False
    assert not reader_settings.view(tmp_path)['onboarded']
    assert reader_settings.ensure_onboarded_if_nonempty(tmp_path, True) is True
    assert reader_settings.view(tmp_path)['onboarded'] is True
