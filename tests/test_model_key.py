from paths import APP_ROOT
import http.client
import json
import os
import re
import stat
import threading
from pathlib import Path
from unittest.mock import patch

import pytest

from server import make_server

FAKE_KEY = 'fixture-test-0000000000000000000000000000'


@pytest.fixture
def server_ctx(tmp_path, monkeypatch):
    monkeypatch.setenv('PERSONAL_INSIGHT_MAIN', '1')
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    (tmp_path / 'imports').mkdir()
    server = make_server(tmp_path, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_port

    def req(method, path, body=None, *, origin=True, csrf=True, agent_test=False):
        conn = http.client.HTTPConnection('127.0.0.1', port)
        headers = {'Content-Type': 'application/json'}
        if origin:
            headers['Origin'] = f'http://127.0.0.1:{port}'
        if csrf:
            headers['X-Workspace-CSRF'] = server.token
        if agent_test:
            headers['X-Agent-Test'] = '1'
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        res = conn.getresponse()
        raw = res.read().decode('utf-8')
        conn.close()
        return res.status, json.loads(raw), raw

    try:
        yield tmp_path, req
    finally:
        server.shutdown()
        server.server_close()
        server.store.close()


def test_save_and_remove_key_file_mode_600_and_env(server_ctx):
    root, req = server_ctx
    status, data, raw = req('POST', '/api/model-key', {'provider': 'deepseek', 'key': FAKE_KEY})
    assert status == 200
    assert data['status'] == 'SAVED'
    assert data['model_keys']['deepseek'] == {'set': True, 'last4': '0000'}
    assert os.environ.get('DEEPSEEK_API_KEY') == FAKE_KEY
    assert FAKE_KEY not in raw

    key_file = root / 'local-auth' / 'deepseek.key'
    assert key_file.is_file()
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    assert key_file.read_text() == FAKE_KEY

    # /api/settings and /api/state never contain the key, and DeepSeek is now usable without restart
    s_code, s_data, s_raw = req('GET', '/api/settings')
    assert s_code == 200
    assert FAKE_KEY not in s_raw
    assert s_data['model_keys']['deepseek'] == {'set': True, 'last4': '0000'}
    ds_cells = [c for c in s_data['model_matrix']['cells'] if c['model'] == 'deepseek']
    assert all(c['status'] in ('IMPLEMENTED_UNVERIFIED', 'VERIFIED') for c in ds_cells)

    st_code, _, st_raw = req('GET', '/api/state')
    assert st_code == 200
    assert FAKE_KEY not in st_raw

    # Remove key -> file gone and env unset, DeepSeek immediately unavailable
    r_code, r_data, r_raw = req('POST', '/api/model-key', {'provider': 'deepseek', 'remove': True})
    assert r_code == 200
    assert r_data['status'] == 'REMOVED'
    assert r_data['model_keys']['deepseek'] == {'set': False, 'last4': ''}
    assert FAKE_KEY not in r_raw
    assert not key_file.exists()
    assert 'DEEPSEEK_API_KEY' not in os.environ

    _, s2_data, _ = req('GET', '/api/settings')
    ds_cells2 = [c for c in s2_data['model_matrix']['cells'] if c['model'] == 'deepseek']
    assert all(c['status'] == 'MISSING_AUTHORIZATION' for c in ds_cells2)


@pytest.mark.parametrize('bad_payload', [
    {'provider': 'deepseek', 'key': ''},
    {'provider': 'deepseek', 'key': '   '},
    {'provider': 'deepseek', 'key': 'sk test with spaces'},
    {'provider': 'deepseek', 'key': 'sk\nnewline'},
    {'provider': 'deepseek', 'key': 'x' * 4097},
    {'provider': 'deepseek'},
    {'provider': 'openai', 'key': FAKE_KEY},
])
def test_bad_key_values_refused(server_ctx, bad_payload):
    root, req = server_ctx
    status, data, _ = req('POST', '/api/model-key', bad_payload)
    assert status == 400
    assert 'error' in data
    assert not (root / 'local-auth' / 'deepseek.key').exists()
    assert 'DEEPSEEK_API_KEY' not in os.environ


def test_csrf_and_origin_required(server_ctx):
    root, req = server_ctx
    s1, _, _ = req('POST', '/api/model-key', {'provider': 'deepseek', 'key': FAKE_KEY}, origin=False, csrf=True)
    assert s1 == 403
    s2, _, _ = req('POST', '/api/model-key', {'provider': 'deepseek', 'key': FAKE_KEY}, origin=True, csrf=False)
    assert s2 == 403
    assert not (root / 'local-auth' / 'deepseek.key').exists()


def test_agent_test_writes_only_to_test_location(server_ctx):
    root, req = server_ctx
    status, data, raw = req('POST', '/api/model-key', {'provider': 'deepseek', 'key': FAKE_KEY}, agent_test=True)
    assert status == 200
    assert FAKE_KEY not in raw
    assert data['model_keys']['deepseek'] == {'set': True, 'last4': '0000'}

    normal_file = root / 'local-auth' / 'deepseek.key'
    test_file = root / 'local-auth-agent-test' / 'deepseek.key'
    assert not normal_file.exists()
    assert test_file.is_file()
    assert stat.S_IMODE(test_file.stat().st_mode) == 0o600

    # Normal GET /api/settings still sees DeepSeek env, while agent_test GET sees the test key status
    _, s_agent, _ = req('GET', '/api/settings', agent_test=True)
    assert s_agent['model_keys']['deepseek'] == {'set': True, 'last4': '0000'}

    r_code, r_data, _ = req('POST', '/api/model-key', {'provider': 'deepseek', 'remove': True}, agent_test=True)
    assert r_code == 200
    assert r_data['model_keys']['deepseek'] == {'set': False, 'last4': ''}
    assert not test_file.exists()
    assert not normal_file.exists()
    assert 'DEEPSEEK_API_KEY' not in os.environ


def test_no_print_or_log_takes_key():
    root = APP_ROOT
    for rel in ('candidate_key.py', 'reader_settings.py', 'server.py'):
        src = (root / rel).read_text()
        for lineno, line in enumerate(src.splitlines(), 1):
            if re.search(r'\b(print|logging\.\w+|logger\.\w+)\s*\(', line):
                assert 'DEEPSEEK_API_KEY' not in line, f'{rel}:{lineno} logs env key'
                assert 'save_model_key' not in line, f'{rel}:{lineno} logs save_model_key'
                assert 'payload' not in line, f'{rel}:{lineno} logs payload'


def test_agent_test_never_touches_the_live_key(tmp_path, monkeypatch):
    import reader_settings as rs
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture-live-1111111111111111111111111111')
    rs.save_model_key(tmp_path, {'provider': 'deepseek', 'key': 'fixture-test-0000000000000000000000000000'}, agent_test=True)
    assert __import__('os').environ['DEEPSEEK_API_KEY'] == 'fixture-live-1111111111111111111111111111'
    rs.save_model_key(tmp_path, {'provider': 'deepseek', 'remove': True}, agent_test=True)
    assert __import__('os').environ['DEEPSEEK_API_KEY'] == 'fixture-live-1111111111111111111111111111'
    assert not (tmp_path / 'local-auth' / 'deepseek.key').exists()
