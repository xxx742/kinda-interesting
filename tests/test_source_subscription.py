"""Public subscription intake with synthetic responses and a local settings root."""
import ssl
import threading
from time import monotonic
from unittest.mock import patch

import pytest

import reader_settings as settings
import source_subscription as intake

RSS = b'<rss><channel><title>Fixture</title></channel></rss>'
ATOM = b'<feed xmlns="http://www.w3.org/2005/Atom"><title>Atom Fixture</title></feed>'
URL = 'https://example.org/program.xml'
SHOW = {'kind': 'podcast', 'collectionName': '忽左忽右', 'feedUrl': URL, 'collectionId': 123,
        'artistName': 'JustPod', 'artworkUrl100': 'https://is1-ssl.mzstatic.com/example.png'}


def check(mode, value, **extra):
    return intake.check({'mode': mode, 'value': value, **extra}, monotonic() + 10)


def response(raw, url=URL, content_type='application/rss+xml'):
    return 200, {'content-type': content_type}, raw, url


def test_search_parses_caps_and_deduplicates():
    entries = [None, {'kind': 'song'}, dict(SHOW, feedUrl='http://example.org/program.xml'),
               SHOW, dict(SHOW, feedUrl='https://127.0.0.1/feed')] + [
                   dict(SHOW, feedUrl=f'https://example.org/{i}', collectionId=i + 200) for i in range(10)]
    with patch.object(intake, 'apple_lookup', return_value=entries) as lookup:
        results = check('search', '忽左忽右')['candidates']
    assert len(results) == 8
    assert results[0] == {'name': '忽左忽右', 'url': URL, 'apple_collection_id': 123,
                          'artist': 'JustPod', 'cover': SHOW['artworkUrl100']}
    assert lookup.call_args.args[0]['term'] == '忽左忽右'
    assert lookup.call_args.kwargs['endpoint'] == 'search'


def test_apple_link_lookup_uses_exact_show():
    with patch.object(intake, 'apple_lookup', return_value=[dict(SHOW, collectionId=456), SHOW]) as lookup:
        out = check('inspect', 'https://podcasts.apple.com/cn/podcast/title/id123?ls=1')
        assert [x['url'] for x in out['candidates']] == [URL]
        assert lookup.call_args.args[0]['id'] == '123'
        with pytest.raises(ValueError, match='单集'):
            check('inspect', 'https://podcasts.apple.com/cn/podcast/title/id123?i=456')
        assert lookup.call_count == 1


def test_xiaoyuzhou_candidate_requires_confirmation():
    url = 'https://www.xiaoyuzhoufm.com/podcast/' + 'a' * 24
    html = '<meta property="og:title" content="忽左忽右 | 小宇宙">'.encode()
    with patch.object(intake, 'fetch', return_value=response(html, url, 'text/html')) as fetch, \
         patch.object(intake, 'apple_lookup', return_value=[SHOW]) as lookup:
        output = check('inspect', url + '?share=1')
        assert output['status'] == 'CANDIDATES'
        assert output['candidates'][0]['name'] == '忽左忽右'
        assert fetch.call_args.args[0] == url
        assert lookup.call_args.args[0]['term'] == '忽左忽右'


def test_website_alternate_uses_final_url_and_atom():
    html = b'<html><link rel="alternate stylesheet" type="application/atom+xml" href="atom.xml"><link rel="alternate" type="application/rss+xml" href="https://127.0.0.1/feed"></html>'
    page = 'https://example.org/news/index.html'
    target = 'https://example.org/news/atom.xml'
    with patch.object(intake, 'fetch', side_effect=[response(html, page, 'text/html'), response(ATOM, target)]) as fetch:
        out = check('inspect', 'https://example.org/')
    assert out['candidates'] == [{'name': 'Atom Fixture', 'url': target}]
    assert [call.args[0] for call in fetch.call_args_list] == ['https://example.org/', target]
    assert len({call.args[1] for call in fetch.call_args_list}) == 1


def test_website_tries_common_paths_and_explains_no_feed():
    html = response(b'<html><title>Fixture</title></html>', 'https://example.org/', 'text/html')
    with patch.object(intake, 'fetch', side_effect=[html, html, response(RSS), html, html, html]) as fetch:
        assert check('inspect', 'https://example.org/')['candidates'][0]['url'] == 'https://example.org/rss'
        assert [call.args[0] for call in fetch.call_args_list][1:3] == ['https://example.org/feed', 'https://example.org/rss']
    with patch.object(intake, 'fetch', return_value=html):
        with pytest.raises(ValueError, match=intake.NO_FEED):
            check('inspect', 'https://example.org/')


def test_rss_and_total_deadline_allow_no_late_save():
    with patch.object(intake, 'fetch', return_value=response(RSS)):
        assert check('inspect', URL)['source']['name'] == 'Fixture'
    release = threading.Event()
    entered = threading.Event()
    done = threading.Event()

    def stalled(payload, deadline):
        assert deadline <= monotonic() + .05
        entered.set()
        release.wait(2)
        done.set()
        return {'status': 'VALID'}

    assert intake.CHECK_SECONDS == 10
    start = monotonic()
    try:
        with patch.object(intake, 'CHECK_SECONDS', .03), patch.object(intake, 'check', side_effect=stalled):
            with pytest.raises(ValueError, match='检查超时'):
                intake.bounded({'mode': 'inspect', 'value': URL})
    finally:
        release.set()
    assert entered.is_set() and done.wait(1)
    assert monotonic() - start < 1


@pytest.mark.parametrize('error,message', [
    (ssl.SSLCertVerificationError('raw certificate detail'), '安全证书有问题'),
    (intake.ProcessingError('HTTP 401 from publisher'), '需要登录'),
    (intake.ProcessingError('HTTP 404 from publisher'), '找不到'),
])
def test_failure_messages_and_explicit_directory_option(error, message):
    with patch.object(intake, 'fetch', side_effect=error):
        with pytest.raises(ValueError, match=message):
            check('feed', URL)
        out = check('feed', URL, name='忽左忽右', apple_collection_id=123)
        assert out['status'] == 'APPLE_AVAILABLE'
        assert message in out['message']
    with patch.object(intake, 'apple_lookup', return_value=[SHOW]), patch.object(intake, 'fetch') as fetch:
        assert check('apple', URL, apple_collection_id=123)['source']['apple_collection_id'] == 123
        with pytest.raises(ValueError, match='无法确认'):
            check('apple', 'https://example.org/other', apple_collection_id=123)
    fetch.assert_not_called()


def test_addition_persists_only_settings_and_preserves_existing_row(tmp_path):
    with patch.object(intake, 'fetch', return_value=response(RSS)), \
         patch('publisher_sync.capture') as capture, patch.object(settings, 'view') as full_view:
        row = check('inspect', URL)['source']
        assert settings.save(tmp_path, row, source_only=True)['source']['name'] == 'Fixture'
        with pytest.raises(ValueError, match='已经订阅'):
            settings.save(tmp_path, dict(row, name='Other'), source_only=True)
        assert [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob('*.json')] == ['workspace/settings.json']
        assert settings.load(tmp_path)['sources'][0]['name'] == 'Fixture'
        capture.assert_not_called()
        full_view.assert_not_called()


def test_http_add_uses_csrf_and_never_queues_acquisition(tmp_path, monkeypatch):
    from contextlib import closing
    from http.client import HTTPConnection
    import json
    from server import make_server

    monkeypatch.setenv('PERSONAL_INSIGHT_MAIN', '1')
    server = make_server(tmp_path, 0)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()

    def post(csrf):
        with closing(HTTPConnection('127.0.0.1', server.server_port, timeout=3)) as client:
            client.request('POST', '/api/source-subscription',
                           json.dumps({'mode': 'inspect', 'value': URL}),
                           {'Content-Type': 'application/json',
                            'Origin': f'http://127.0.0.1:{server.server_port}',
                            'X-Workspace-CSRF': csrf})
            reply = client.getresponse()
            return reply.status, json.loads(reply.read())

    try:
        with patch.object(intake, 'fetch', return_value=response(RSS)) as network, \
             patch('publisher_sync.capture') as capture:
            assert post('invalid')[0] == 403
            network.assert_not_called()
            status, out = post(server.token)
            assert status == 200 and out['status'] == 'SAVED'
            network.assert_called_once()
            capture.assert_not_called()
            assert not server.store.refresh.active
            assert not (tmp_path / 'imports').exists()
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        server.store.close()


def test_explicit_apple_subscription_reuses_capture_on_next_refresh(tmp_path):
    import publisher_sync

    settings.save(tmp_path, {'kind': 'podcast', 'name': 'Fixture', 'url': URL,
                             'apple_collection_id': 123}, source_only=True)
    with patch.object(publisher_sync, 'fetch_feed') as fetch, \
         patch.object(publisher_sync, 'apple_capture', return_value={'status': 'SUCCESS'}) as capture:
        out = publisher_sync.capture(root=tmp_path, feeds=[('Fixture', URL)])
    assert out[0]['status'] == 'SUCCESS'
    fetch.assert_not_called()
    assert capture.call_args.args[3] == {'collection_id': 123}
    assert capture.call_args.kwargs['allow_https_upgrade']


def test_sample_podcasts_read_through_apple_directory_on_a_fresh_install(tmp_path):
    import publisher_sync

    rows = {r['name']: r for r in settings.sources(tmp_path) if r['kind'] == 'podcast'}
    assert {n: rows[n]['apple_collection_id'] for n in ('乱翻书', '知行小酒馆', '面基')} == {
        '乱翻书': 1591595410, '知行小酒馆': 1559695855, '面基': 1686741064}
    with patch.object(publisher_sync, 'fetch_feed') as fetch, \
         patch.object(publisher_sync, 'apple_capture', return_value={'status': 'SUCCESS'}) as capture:
        out = publisher_sync.capture(root=tmp_path)
    fetch.assert_not_called()
    assert [r['status'] for r in out] == ['SUCCESS'] * 3
    assert capture.call_args_list[0].args[3] == {'collection_id': 1591595410}


def test_refused_feed_without_cache_finds_exact_show_in_apple_directory_once(tmp_path):
    import json
    import publisher_sync

    other = dict(SHOW, collectionId=999, feedUrl='https://example.org/other.xml')
    with patch.object(publisher_sync, 'apple_lookup', return_value=[other, SHOW]) as lookup:
        show = publisher_sync.apple_show(tmp_path, URL, '忽左忽右')
    assert show['collection_id'] == 123
    assert lookup.call_args.kwargs['endpoint'] == 'search'
    cached = json.loads((tmp_path / 'publisher/apple-directory.json').read_text())
    assert cached[URL]['collection_id'] == 123
    with patch.object(publisher_sync, 'apple_lookup') as again:
        assert publisher_sync.apple_show(tmp_path, URL, '忽左忽右')['collection_id'] == 123
    again.assert_not_called()


def test_apple_directory_search_without_exact_feed_match_is_not_used(tmp_path):
    import publisher_sync

    near = dict(SHOW, feedUrl='https://example.org/program.xml?x=1')
    with patch.object(publisher_sync, 'apple_lookup', return_value=[near]):
        assert publisher_sync.apple_show(tmp_path, URL, '忽左忽右') is None
    with patch.object(publisher_sync, 'apple_lookup', side_effect=OSError('offline')):
        assert publisher_sync.apple_show(tmp_path, URL, '忽左忽右') is None
    assert not (tmp_path / 'publisher/apple-directory.json').exists()


def test_refused_subscription_falls_back_to_online_directory_lookup(tmp_path):
    import publisher_sync

    settings.save(tmp_path, {'kind': 'podcast', 'name': '忽左忽右', 'url': URL}, source_only=True)
    with patch.object(publisher_sync, 'fetch_feed', return_value=b'refused'), \
         patch.object(publisher_sync, 'parse_channel', side_effect=publisher_sync.SourceRefused('closed')), \
         patch.object(publisher_sync, 'apple_lookup', return_value=[SHOW]), \
         patch.object(publisher_sync, 'apple_capture', return_value={'status': 'SUCCESS'}) as capture:
        out = publisher_sync.capture(root=tmp_path, feeds=[('忽左忽右', URL)])
    assert out[0]['status'] == 'SUCCESS'
    assert capture.call_args.args[3]['collection_id'] == 123
