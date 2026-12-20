"""Package L: empty-data first start and no-sources Update guard."""
from paths import WEB_DIST
import http.client
import json
import sys
import threading
from pathlib import Path

import pytest


import editorial
import reader_settings
import refresh
from server import make_server


@pytest.fixture
def empty_server(tmp_path, monkeypatch):
    monkeypatch.setenv('PERSONAL_INSIGHT_MAIN', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_DEEP_V2', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_FOCUS_BRIEF', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_YOUDIANYISI', '1')
    srv = make_server(tmp_path, port=0)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    try:
        yield srv, tmp_path
    finally:
        srv.shutdown()
        srv.server_close()
        srv.store.close()


def _get(port, path):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    conn.request('GET', path, headers={'Host': f'127.0.0.1:{port}'})
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp.status, body


def _post(port, path, payload, csrf):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    conn.request(
        'POST',
        path,
        body=json.dumps(payload).encode('utf-8'),
        headers={
            'Host': f'127.0.0.1:{port}',
            'Origin': f'http://127.0.0.1:{port}',
            'Content-Type': 'application/json',
            'X-Workspace-CSRF': csrf,
        },
    )
    resp = conn.getresponse()
    body = resp.read()
    conn.close()
    return resp.status, json.loads(body.decode('utf-8'))


def test_all_first_load_get_endpoints_return_200_on_empty_root(empty_server):
    srv, _ = empty_server
    port = srv.server_port

    if (WEB_DIST / 'index.html').is_file():
        status, html = _get(port, '/')
        assert status == 200
        assert b'<div id="root">' in html

    json_endpoints = [
        '/api/state?view=library',
        '/api/state',
        '/api/settings',
        '/api/books',
        '/api/storage',
        '/api/storage?refresh=1',
        '/api/research-focus',
        '/api/framework-knowledge',
        '/api/mechanism-graph',
        '/api/ladder',
        '/api/atlas',
        '/api/reading-v3',
        '/api/youdianyisi/today',
        '/api/youdianyisi/today-band',
        '/api/youdianyisi/cards',
        '/api/youdianyisi/net',
        '/api/youdianyisi/net2',
        '/api/youdianyisi/net-reads',
        '/api/youdianyisi/settings',
        '/api/search?q=',
        '/api/search?q=missing',
    ]

    payloads = {}
    for ep in json_endpoints:
        status, body = _get(port, ep)
        assert status == 200, f'{ep} returned {status}: {body[:200]}'
        payloads[ep] = json.loads(body.decode('utf-8'))

    assert payloads['/api/state?view=library']['items'] == []
    assert payloads['/api/books']['books'] == []
    assert payloads['/api/youdianyisi/today']['cards'] == []
    assert payloads['/api/youdianyisi/net2']['questions'] == []
    assert payloads['/api/youdianyisi/net-reads']['reads'] == {}
    assert payloads['/api/search?q=missing']['results'] == []


def test_update_with_no_sources_stops_without_model_calls(empty_server, monkeypatch):
    srv, root = empty_server
    port = srv.server_port

    def forbid_model(*args, **kwargs):
        raise AssertionError('Model call must not be invoked when no sources are enabled')

    monkeypatch.setattr(refresh, 'quick_batch', forbid_model)
    monkeypatch.setattr(editorial, 'generate', forbid_model)
    monkeypatch.setattr(refresh.Refresh, '_acquire', lambda self, token=None: forbid_model())

    # Disable all default sources
    for src in reader_settings.sources(root):
        reader_settings.save(root, {**src, 'enabled': False})

    status, state = _get(port, '/api/state?view=library')
    assert status == 200
    csrf = json.loads(state.decode('utf-8'))['csrf']

    status, out = _post(port, '/api/refresh', {'mode': 'brief'}, csrf)
    assert status == 400
    assert '来源' in out['error']
    assert srv.store.refresh.records() == []

    # Also verify when sources() returns an empty list directly
    monkeypatch.setattr(reader_settings, 'sources', lambda r, include_removed=False: [])
    with pytest.raises(ValueError, match='来源'):
        srv.store.refresh.start(mode='brief')
    assert srv.store.refresh.records() == []
