"""W1 net-reads: the 速览 and the one-sentence reason of the net's sources, read from stored records only."""
import http.client, json, sys, tempfile, threading
from pathlib import Path

import pytest

import youdianyisi_reads as reads

BRIEF = 'daily-brief-reader-v4'


def q(**kw):
    return {'status': 'SUCCESS', 'method_version': BRIEF, 'quick_insight': '这一篇讲了什么。', 'reason': '值得读的一句理由。', **kw}


def test_quick_and_reason_from_a_current_quick():
    assert reads.read_for({'_key': 'a', '_quick': q()}) == {'quick': '这一篇讲了什么。', 'reason': '值得读的一句理由。'}


def test_stale_quick_gives_no_quick_and_falls_back_to_the_screening_preview():
    item = {'_key': 'a', '_quick': q(), '_quick_source_stale': True, '_preview': q(reason='初筛写的理由。', quick_insight='预览')}
    assert reads.read_for(item) == {'quick': '', 'reason': '初筛写的理由。'}


def test_failed_or_blank_quick_is_not_a_quick():
    for rec in ({'status': 'FAILED'}, q(quick_insight='  '), {'status': 'PENDING'}):
        assert reads.read_for({'_key': 'a', '_quick': rec})['quick'] == ''


def test_preview_reason_when_there_is_no_quick():
    item = {'_key': 'a', '_quick': {'status': 'PENDING'}, '_preview': q(reason='只有初筛的理由。')}
    assert reads.read_for(item) == {'quick': '', 'reason': '只有初筛的理由。'}


def test_records_the_daily_brief_did_not_write_never_give_a_reason():
    legacy = q(method_version='legacy-quick-v1', reason='旧格式的话')
    assert reads.read_for({'_key': 'a', '_quick': legacy, '_preview': legacy})['reason'] == ''
    assert reads.read_for({'_key': 'b'}) == {'quick': '', 'reason': ''}  # a book: nothing stored, nothing invented


def test_net_reads_lists_every_requested_item_even_when_empty():
    items = [{'_key': 'a', '_quick': q()}, {'_key': 'b'}, {'_key': 'c', '_quick': q()}]
    out = reads.net_reads(items, ['a', 'b'])
    assert sorted(out) == ['a', 'b'] and out['b'] == {'quick': '', 'reason': ''}
    assert sorted(reads.net_reads(items)) == ['a', 'b', 'c']


def test_endpoint_is_get_only_stored_files_and_empty_net_is_fine():
    from server import make_server
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp); (root / 'imports/wechat').mkdir(parents=True)
        server = make_server(root, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection('127.0.0.1', server.server_port)
            c.request('GET', '/api/youdianyisi/net-reads'); r = c.getresponse(); body = json.loads(r.read()); c.close()
            assert r.status == 200 and body == {'reads': {}}
        finally:
            server.shutdown(); server.store.close()
