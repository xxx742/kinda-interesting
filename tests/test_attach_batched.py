import youdianyisi_net as net

SKIP_NEW = {'status': 'SKIPPED', 'reason': 'no_new_points', 'new_points': 0, 'added': [], 'new_mechanisms': [], 'rejected': []}
SKIP_POOL = {**SKIP_NEW, 'reason': 'no_pool_points'}


def fake(results, calls):
    def attach(root, **k):
        calls.append(k)
        return results.pop(0)
    return attach


def done(n, added=()):
    return {'status': 'DONE', 'reason': '', 'new_points': n, 'new_articles': 1 if n else 0, 'added': list(added), 'new_mechanisms': [], 'rejected': []}


def test_other_models_keep_one_call(monkeypatch):
    calls = []
    monkeypatch.setattr(net, 'attach', fake([done(6)], calls))
    r = net.attach_batched('root', model='hydrogen')
    assert r['new_points'] == 6 and len(calls) == 1 and 'max_points' not in calls[0] and 'pool_only' not in calls[0]


def test_deepseek_new_in_threes_without_pool_then_one_pool_batch(monkeypatch):
    calls = []
    monkeypatch.setattr(net, 'attach', fake([done(3, [{'mid': 'M1', 'pid': 'P1'}]), done(3), SKIP_NEW, done(0, [{'mid': 'M2', 'pid': 'P9'}])], calls))
    r = net.attach_batched('root', model='deepseek')
    assert [c.get('max_points') for c in calls[:3]] == [3, 3, 3] and all(c['offer_pool'] is False for c in calls[:3])
    assert calls[3]['pool_only'] is True and calls[3]['pool_limit'] == net.POOL_BATCH
    assert r['status'] == 'DONE' and r['new_points'] == 6 and r['batches'] == 3 and len(r['added']) == 2


def test_deepseek_failure_stops_before_pool(monkeypatch):
    calls = []
    fail = {**SKIP_NEW, 'status': 'FAILED', 'reason': 'model_error: x'}
    monkeypatch.setattr(net, 'attach', fake([done(3, [{'mid': 'M1', 'pid': 'P1'}]), fail], calls))
    r = net.attach_batched('root', model='deepseek')
    assert len(calls) == 2 and r['status'] == 'FAILED' and len(r['added']) == 1


def test_deepseek_only_pool(monkeypatch):
    calls = []
    monkeypatch.setattr(net, 'attach', fake([SKIP_NEW, done(0, [{'mid': 'M3', 'pid': 'P5'}])], calls))
    r = net.attach_batched('root', model='deepseek')
    assert r['status'] == 'DONE' and len(r['added']) == 1 and calls[1]['pool_only']


def test_deepseek_nothing_at_all(monkeypatch):
    calls = []
    monkeypatch.setattr(net, 'attach', fake([SKIP_NEW, SKIP_POOL], calls))
    assert net.attach_batched('root', model='deepseek')['status'] == 'SKIPPED'
