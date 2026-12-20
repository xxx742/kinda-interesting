"""有点意思 v2 net data layer (S1): fixtures only, plus real-data assertions that skip when the data is absent. No model, no network."""
from paths import DATA_ROOT
import http.client, json, sys, threading
from pathlib import Path

import pytest

import youdianyisi_store as st
import youdianyisi_net2 as n2
from server import make_server

REAL = DATA_ROOT


def member(pid, key, origin='RESEARCH_IMPORT', role='例证'):
    return {'pid': pid, 'key': key, 'title': 'T-' + key, 'domain': 'D' + pid, 'role': role, 'condition': 'c' + pid, 'text': 'x' + pid, 'quote': 'q' + pid,
            'support_grade': '作者证明', 'added_at': None, 'origin': origin}


def mech(mid, members, qualified=True):
    return {'mid': mid, 'sentence': 's' + mid, 'question': '这是' + mid + '的一个相当长的问题句子？', 'predicts': 'p', 'distinguishing': 'd', 'kind': '人与激励', 'specific': True,
            'members': members, 'qualified': qualified, 'origin': 'RESEARCH_IMPORT'}


def qualifying_members(mid, *existing):
    rows = list(existing)
    for i in range(3 - len(rows)):
        rows.append(member(f'{mid}-fixture-{i}', f'{mid}-source-{i}'))
    return rows


def link(item, mid, role='实例', verdict='成立'):
    return {'item': item, 'mid': mid, 'role': role, 'why': 'w' + item, 'check': {'id': 'K', 'verdict': verdict, 'why': 'cw' + item}}


def A(i, key): return {'id': i, 'key': key, 'title': 'DD-' + key, 'qid': 'Q1', 'question': '问' + i, 'answer': '答' + i, 'alternative': 'alt', 'reversal': 'rev', 'quote': 'qq'}
def S(i, key): return {'id': i, 'key': key, 'title': 'DD-' + key, 'solution': '解' + i, 'gist': 'g', 'when': 'w', 'overturns': 'o', 'quotes': ['q']}
def F(i, key): return {'id': i, 'key': key, 'title': 'FW-' + key, 'framework_id': 'f' + i, 'name': '框架' + i, 'question': 'fq', 'use': 'u', 'limits': 'l'}


def write(root, mechs, pool_extra=None, integrate=None, cards=None, names=None):
    pool = {}
    for m in mechs:
        for x in m['members']: pool[x['pid']] = {'key': x['key'], 'sid': None, 'member': True, 'title': x['title'], 'text': x['text'], 'quote': x['quote'], 'origin': x['origin']}
    pool.update(pool_extra or {})
    st.write_json(st.path(root, 'net.json'), {'marker': 'AI_INTERPRETATION', 'version': 1, 'updated_at': 'u', 'mechanisms': mechs, 'pool_pids': pool})
    if integrate: st.write_json(st.path(root, 'integrate', '2026-12-04.json'), {'marker': 'AI_INTERPRETATION', 'origin': 'GENERATED', 'run': 'batch:test', 'model': 'm', 'at': 'a', **integrate})
    for key, tiers in (cards or {}).items():
        st.write_json(st.path(root, 'cards', st.safe_key(key) + '.json'), {'key': key, 'points': [{'sid': f'{key}-{i}', 'tier': t, 'supported': True} for i, t in enumerate(tiers, 1)]})
    if names: st.write_json(st.path(root, 'short_names.json'), names)


def by_mid(v): return {q['mid']: q for q in v['questions']}


# ---------- status rules ----------

def status_fixture(root, *, full_members=False):
    # M01 core by relation + solution; M02 core by solution + 2 Deep Dive articles; M03 established (one criterion); M04 candidate (not qualified, even with all criteria);
    # M05 established (no criterion); M06 core via a real counterexample + relation
    ms = [mech('M01', [member('P1', 'a1')]), mech('M02', [member('P2', 'a2')]), mech('M03', [member('P3', 'a3')]), mech('M04', [member('P4', 'a4')], qualified=False),
          mech('M05', [member('P5', 'a5')]), mech('M06', [member('P6', 'a6', role='反例')])]
    for m in ms:
        if full_members and m['mid'] != 'M04': m['members'] = qualifying_members(m['mid'], *m['members'])
    items = {'A01': A('A01', 'd1'), 'A02': A('A02', 'd2'), 'A03': A('A03', 'd3'), 'A04': A('A04', 'd4'), 'A05': A('A05', 'd5'), 'S01': S('S01', 's1'), 'S02': S('S02', 's2')}
    for item, mid in [('A01','M02'),('A05','M02'),('A02','M03'),('A03','M04')]: items[item]['qid'] = mid
    links = [link('S01', 'M01', '回应'), link('S02', 'M02', '回应'), link('A01', 'M02'), link('A05', 'M02'), link('A02', 'M03'), link('A03', 'M04'), link('S01', 'M04', '回应')]
    rels = [{'a': 'M01', 'b': 'M04', 'type': '导致', 'why': 'w', 'check': {'id': 'R1', 'verdict': '成立', 'why': 'cw'}},
            {'a': 'M05', 'b': 'M03', 'type': '导致', 'why': 'w', 'check': {'id': 'R2', 'verdict': '牵强', 'why': 'cw'}},
            {'a': 'M06', 'b': 'M01', 'type': '限定', 'why': 'w', 'check': {'id': 'R3', 'verdict': '成立', 'why': 'cw'}}]
    write(root, ms, integrate={'types': [{'mid': 'M01', 'type': '人与关系'}], 'relations': rels, 'links': links, 'items': items})


def test_status_rules(tmp_path):
    status_fixture(tmp_path, full_members=True)
    q = by_mid(n2.net2_view(tmp_path))
    assert q['M01']['status'] == 'core' and q['M01']['criteria']['relation'] and q['M01']['criteria']['solution_or_counterexample']
    assert q['M02']['status'] == 'core' and q['M02']['criteria']['deep_dive'] and not q['M02']['criteria']['relation']
    assert q['M03']['status'] == 'established' and q['M03']['criteria']['deep_dive_articles'] == 1  # one Deep Dive article is not enough
    assert q['M04']['status'] == 'candidate'  # not qualified: never core
    assert q['M05']['status'] == 'established' and not q['M05']['criteria']['relation']  # its only relation was 牵强
    assert q['M06']['status'] == 'core' and q['M06']['criteria']['solution_or_counterexample']  # a 反例 member counts as a real counterexample
    assert all(x['criteria']['directions'] is None for x in q.values())
    assert q['M01']['type'] == '人与关系' and q['M02']['type'] is None


def test_question_counts_and_short_names(tmp_path):
    status_fixture(tmp_path, full_members=True)
    write(tmp_path, [mech('M01', [member('P1', 'a1'), member('P2', 'a2')]), mech('M02', [member('P3', 'a3')])], names={'M01': '短名'},
          integrate={'links': [link('A01', 'M01')], 'items': {'A01': A('A01', 'd1')}, 'types': [], 'relations': []})
    q = by_mid(n2.net2_view(tmp_path))
    assert (q['M01']['points'], q['M01']['links'], q['M01']['total']) == (2, 1, 3)
    assert q['M01']['name'] == '短名' and q['M02']['name'] == ('这是M02的一个相当长的问题句子？')[:12] and len(q['M02']['name']) == 12


def test_machine_short_names_sit_under_the_hand_written_ones(tmp_path):
    write(tmp_path, [mech('M01', [member('P1', 'a1')]), mech('M02', [member('P2', 'a2')]), mech('M03', [member('P3', 'a3')])], names={'M01': '手写名'})
    st.write_json(st.path(tmp_path, 'short_names_machine.json'), {'M01': '机器名不该盖过', 'M02': '机器给的名'})
    q = by_mid(n2.net2_view(tmp_path))
    assert q['M01']['name'] == '手写名' and q['M02']['name'] == '机器给的名' and len(q['M03']['name']) <= 12


def test_without_integrate_file_only_v1_data(tmp_path):
    write(tmp_path, [mech('M01', [member('P1', 'a1')])])
    v = n2.net2_view(tmp_path)
    assert v['relations'] == [] and v['counts']['materials'] == {'point': 1, 'answer': 0, 'solution': 0, 'framework': 0} and v['questions'][0]['status'] == 'candidate'


# ---------- bridges, shared, verdicts ----------

def test_bridge_and_shared_counting(tmp_path):
    ms = [mech('M01', [member('P1', 'x'), member('P2', 'only1')]), mech('M02', [member('P3', 'x'), member('P4', 'y')]), mech('M03', [member('P5', 'y'), member('P6', 'z')])]
    write(tmp_path, ms, integrate={'types': [], 'relations': [], 'links': [link('A01', 'M03')], 'items': {'A01': A('A01', 'x')}})  # a link adds M03 to article x
    v = n2.net2_view(tmp_path)
    art = {a['key']: a for a in v['articles']}
    assert art['x']['mids'] == ['M01', 'M02', 'M03'] and art['x']['bridge']
    assert art['y']['mids'] == ['M02', 'M03'] and art['y']['bridge']
    assert not art['only1']['bridge'] and not art['z']['bridge']
    assert {(s['a'], s['b']): s['count'] for s in v['shared']} == {('M01', 'M02'): 1, ('M01', 'M03'): 1, ('M02', 'M03'): 2}


def test_only_verdict_chengli_counts(tmp_path):
    ms = [mech('M01', [member('P1', 'a1')])]
    items = {'A01': A('A01', 'd1'), 'A02': A('A02', 'd2'), 'F01': F('F01', 'f1')}
    links = [link('A01', 'M01'), link('A02', 'M01', verdict='牵强'), link('F01', 'M01', '回应', verdict='不成立'), link('Z99', 'M01'), link('A01', 'M01', verdict='成立')]
    rels = [{'a': 'M01', 'b': 'M02', 'type': '导致', 'why': 'w', 'check': {'verdict': '牵强', 'why': 'x'}}]
    write(tmp_path, ms, integrate={'types': [], 'relations': rels, 'links': links, 'items': items})
    v = n2.net2_view(tmp_path)
    assert [m['id'] for m in v['materials'] if m['kind'] != 'point'] == ['A01', 'A01']  # unknown item and non-成立 verdicts dropped
    assert v['relations'] == [] and v['questions'][0]['links'] == 2
    assert 'DD-d2' not in {a['title'] for a in v['articles']} and 'd2' not in {a['key'] for a in v['articles']}  # an unverified link never creates an article


# ---------- pool ----------

def test_pool_excludes_tier_buyao_and_members(tmp_path):
    ms = [mech('M01', [member('P1', 'a1')])]
    extra = {'P2': {'key': 'k2', 'sid': 'k2-1', 'member': False, 'title': '来源2', 'text': 't2', 'quote': 'q2', 'origin': 'RESEARCH_IMPORT'},
             'P2_dup': {'key': 'k2', 'sid': 'k2-1', 'member': False, 'title': '来源2', 'text': 't2', 'quote': 'q2', 'origin': 'RESEARCH_IMPORT', 'tries': 3},
             'P3': {'key': 'k2', 'sid': 'k2-2', 'member': False, 'title': '来源2', 'text': 't3', 'quote': 'q3', 'origin': 'RESEARCH_IMPORT'},
             'P4': {'key': 'k3', 'sid': None, 'member': False, 'title': '来源3', 'text': '旧点文本', 'quote': 'q4', 'origin': 'GENERATED'}}  # no card: counts
    write(tmp_path, ms, pool_extra=extra, cards={'k2': ['有意思', '不要']})
    st.write_json(st.path(tmp_path, 'cards', st.safe_key('k2') + '.json'),
                  {'key': 'k2', 'title': '卡标题2', 'points': [
                      {'sid': 'k2-1', 'tier': '有意思', 'supported': True, 'this_source': '卡上的点', 'quote': '原文引句', 'paragraph_id': 'P002'},
                      {'sid': 'k2-2', 'tier': '不要', 'supported': True, 'this_source': '不要的点'},
                  ]})
    v = n2.net2_view(tmp_path)
    assert v['pool_unattached'] == 2  # P2 (有意思, deduped) and P4; P3 is 不要, P1 is a member
    assert len(v['pool_points']) == v['pool_unattached']
    by_key = {row['key']: row for row in v['pool_points']}
    assert by_key['k2']['sid'] == 'k2-1'
    assert by_key['k2']['text'] == '卡上的点'
    assert by_key['k2']['title'] == '卡标题2'
    assert by_key['k2']['retry_state'] == 'eligible'
    assert by_key['k2']['paragraph_id'] == 'P002'
    assert by_key['k3']['sid'] is None and by_key['k3']['text'] == '旧点文本' and by_key['k3']['title'] == '来源3'


def test_pool_points_exclude_retracted_sources(tmp_path):
    ms = [mech('M01', [member('P1', 'a1')])]
    extra = {
        'P2': {'key': 'k2', 'sid': 'k2-1', 'member': False, 'title': '来源2', 'text': '保留点', 'quote': 'q2'},
        'P3': {'key': 'k_ret', 'sid': 'k_ret-1', 'member': False, 'title': '已退回', 'text': '退回点', 'quote': 'q3'},
    }
    write(tmp_path, ms, pool_extra=extra, cards={'k2': ['有意思'], 'k_ret': ['有意思']})
    net_doc = st.read_json(st.path(tmp_path, 'net.json'))
    net_doc['source_retractions'] = {'k_ret': {'retracted_at': '2026-12-19T00:00:00Z'}}
    st.write_json(st.path(tmp_path, 'net.json'), net_doc)
    v = n2.net2_view(tmp_path)
    assert v['pool_unattached'] == 1
    assert len(v['pool_points']) == 1
    assert [row['key'] for row in v['pool_points']] == ['k2']


# ---------- S3: what the Reader needs to locate a card ----------

def test_points_carry_sid_and_paragraph_id_and_answers_their_qid(tmp_path):
    ms = [mech('M01', [member('P1', 'a1'), member('P2', 'a2')])]
    write(tmp_path, ms, integrate={'types': [], 'relations': [], 'links': [link('A01', 'M01')], 'items': {'A01': {**A('A01', 'd1'), 'qid': 'Rbd77'}}})
    net = st.read_json(st.path(tmp_path, 'net.json'))
    net['pool_pids']['P1']['sid'] = 'a1-1'  # P2 has no card sid: no paragraph id, never invented
    st.write_json(st.path(tmp_path, 'net.json'), net)
    st.write_json(st.path(tmp_path, 'cards', st.safe_key('a1') + '.json'), {'key': 'a1', 'points': [{'sid': 'a1-1', 'tier': '有意思', 'paragraph_id': 'P037', 'quote': 'qq'}]})
    m = {x['id']: x for x in n2.net2_view(tmp_path)['materials']}
    assert (m['P1']['sid'], m['P1']['paragraph_id']) == ('a1-1', 'P037') and (m['P2']['sid'], m['P2']['paragraph_id']) == (None, None)
    assert m['A01']['qid'] == 'Rbd77'


# ---------- labels ----------

def test_labels_keep_imports_distinguishable(tmp_path):
    ms = [mech('M01', [member('P1', 'a1'), member('P2', 'a2', origin='GENERATED')])]
    items = {'A01': A('A01', 'd1'), 'S01': S('S01', 's1'), 'F01': F('F01', 'f1')}
    write(tmp_path, ms, integrate={'types': [], 'relations': [{'a': 'M01', 'b': 'M02', 'type': '导致', 'why': 'w', 'check': {'verdict': '成立', 'why': 'x'}}],
                                   'links': [link('A01', 'M01'), link('S01', 'M01', '回应'), link('F01', 'M01', '回应')], 'items': items})
    v = n2.net2_view(tmp_path)
    mats = {(m['kind'], m['id']): m for m in v['materials']}
    assert mats[('point', 'P1')]['label'] == '研究导入' and mats[('point', 'P2')]['label'] == 'AI 解读' and mats[('point', 'P1')]['origin'] == 'RESEARCH_IMPORT'
    for k in (('answer', 'A01'), ('solution', 'S01'), ('framework', 'F01')):
        assert mats[k]['label'] == 'AI 解读 · 已核验' and mats[k]['run'] == 'batch:test' and mats[k]['marker'] == 'AI_INTERPRETATION'
    assert v['relations'][0]['label'] == 'AI 解读 · 已核验' and all(m['label'] for m in v['materials'])
    assert mats[('answer', 'A01')]['question'] == '问A01' and mats[('solution', 'S01')]['when'] == 'w' and mats[('framework', 'F01')]['use'] == 'u'


def test_publisher_from_library_and_account_inference(tmp_path):
    key1, key2, key3 = 'WeChatRSS:wechat-acc1-100-1', 'WeChatRSS:wechat-acc1-200-1', 'WeChatRSS:wechat-acc2-300-1'
    d = tmp_path / 'imports' / 'wechat'; d.mkdir(parents=True)
    (d / 'wechat-acc1-100-1--aa.json').write_text(json.dumps({'id': 'wechat-acc1-100-1', 'kind': 'article', 'title': '库里的标题', 'source': {'system': 'WeChatRSS', 'name': '某号', 'captured_at': '1'}}))
    write(tmp_path, [mech('M01', [member('P1', key1), member('P2', key2), member('P3', key3)])])
    art = {a['key']: a for a in n2.net2_view(tmp_path)['articles']}
    assert (art[key1]['title'], art[key1]['publisher'], art[key1]['publisher_basis']) == ('库里的标题', '某号', 'library')
    assert (art[key2]['publisher'], art[key2]['publisher_basis'], art[key2]['title']) == ('某号', 'same account id', 'T-' + key2)
    assert art[key3]['publisher'] is None and art[key3]['kind'] == 'article'


# ---------- route ----------

class Server:
    def __init__(self, root):
        self.server = make_server(root, 0); self.store = self.server.store
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_port

    def get(self, path):
        c = http.client.HTTPConnection('127.0.0.1', self.port)
        c.request('GET', path, headers={'Host': f'127.0.0.1:{self.port}'})
        r = c.getresponse(); data = r.read(); c.close()
        return r.status, json.loads(data)

    def close(self): self.server.shutdown(); self.server.server_close(); self.store.close()


def test_route_returns_200_and_never_calls_a_model(tmp_path, monkeypatch):
    import reading_record_live as L
    calls = []

    def boom(*a, **k): calls.append(a); raise AssertionError('GET net2 must never call a model')
    status_fixture(tmp_path, full_members=True)
    monkeypatch.setattr(st, 'default_call', boom); monkeypatch.setattr(L, 'call', boom)
    s = Server(tmp_path); s.store.youdianyisi_call = boom
    try:
        code, body = s.get('/api/youdianyisi/net2')
        assert code == 200 and not calls
        assert {q['mid']: q['status'] for q in body['questions']}['M01'] == 'core' and body['counts']['questions'] == 6 and 'pool_unattached' in body and 'meta' in body
        assert s.get('/api/youdianyisi/net')[0] == 200  # the v1 route is untouched
    finally: s.close()


# ---------- by_source (Library filter + card badge) ----------

def test_by_source_positions(tmp_path):
    # x: bridge (2 questions); y: one question + 1 pool point (a 不要 point is not counted); p: only pool points; z: card with 0 points; u: never processed
    ms = [mech('M01', [member('P1', 'x'), member('P2', 'y')]), mech('M02', [member('P3', 'x')])]
    pool = {'P2': {'key': 'y', 'sid': 'y-1', 'member': True}, 'P4': {'key': 'y', 'sid': 'y-2', 'member': False}, 'P5': {'key': 'y', 'sid': 'y-3', 'member': False}, 'P6': {'key': 'p', 'sid': 'p-1', 'member': False},
            'P7': {'key': 'p', 'sid': 'p-2', 'member': False}}
    write(tmp_path, ms, pool_extra=pool, cards={'y': ['有意思', '有意思', '不要'], 'p': ['有意思', '有意思'], 'z': [], 'w': ['有意思', '有意思', '有意思']})
    bs = n2.net2_view(tmp_path)['by_source']
    assert bs['x']['bridge'] and bs['x']['mids'] == ['M01', 'M02']
    assert bs['y'] == {'points': 2, 'pool': 1, 'in_net': 1, 'waiting': 0, 'pool_sids': ['y-2'], 'mids': ['M01'], 'bridge': False, 'answers': 0}
    assert bs['p'] == {'points': 2, 'pool': 2, 'in_net': 0, 'waiting': 0, 'pool_sids': ['p-1', 'p-2'], 'mids': [], 'bridge': False, 'answers': 0}
    assert bs['z'] == {'points': 0, 'pool': 0, 'in_net': 0, 'waiting': 0, 'pool_sids': [], 'mids': [], 'bridge': False, 'answers': 0}
    # r4: a source whose points have a card but were never attached (attach PENDING) is neither in the net nor in the pool: they are waiting
    assert bs['w'] == {'points': 3, 'pool': 0, 'in_net': 0, 'waiting': 3, 'pool_sids': [], 'mids': [], 'bridge': False, 'answers': 0}
    assert bs['x']['points'] == bs['x']['in_net'] == bs['x']['waiting'] == 0
    assert 'u' not in bs


# ---------- real data (skipped when absent) ----------

real = pytest.mark.skipif(not (REAL / 'youdianyisi' / 'net.json').is_file() or not (REAL / 'youdianyisi' / 'integrate' / '2026-12-04.json').is_file(),
                          reason='real v2 data not present')


@real
def test_real_data_statuses_and_counts():
    v = n2.net2_view(REAL)
    # A Dec 4 label no longer substitutes for a question-local direct answer today.
    for q in v['questions']:
        criteria = q['criteria']
        assert criteria['deep_dive'] == (criteria['deep_dive_articles'] >= n2.MIN_ANSWERS)
        assert criteria['deep_dive_articles'] <= criteria['read_source_articles']
        assert q['status'] == n2.question_status(q['qualified'], criteria)
    if 'M18' in by_mid(v):
        m18 = by_mid(v)['M18']
        direct = {m['article'] for m in v['materials'] if m['mid']=='M18' and m['kind']=='answer' and (m['qid']=='M18' or m['role']=='回应')}
        assert m18['criteria']['deep_dive_articles'] >= len(direct)
    assert len(v['questions']) >= 11 and len(v['articles']) >= 49 and sum(a['bridge'] for a in v['articles']) >= 17
    assert any((r['a'], r['b'], r['type']) == ('M04', 'M09', '导致') for r in v['relations'])
    assert v['counts']['materials']['solution'] == 5  # 12-09: one old 弃本读专 solution link retired (user approved)
    assert v['counts']['materials']['solution'] == 5 and v['counts']['materials']['framework'] == 2
    assert all(m['label'] for m in v['materials'])
    names = n2.short_names(REAL)
    assert all(q['mid'] in names for q in v['questions']), 'every question needs a short name, hand-written or produced when it grew (no truncated fallback in the UI)'
    assert all(q['name'] for q in v['questions'])


def test_current_card_count_excludes_a_stale_pool_entry(tmp_path):
    extra = {f'P{i}': {'key': 'compute', 'sid': f'compute-{i}', 'member': False}
             for i in range(1, 4)}
    write(tmp_path, [], pool_extra=extra, cards={'compute': ['有意思', '有意思']})
    n2._tiers(tmp_path)  # Reading the net through another view must not poison the card cache.
    view = n2.net2_view(tmp_path)
    assert view['pool_unattached'] == 2
    assert view['by_source']['compute']['points'] == view['by_source']['compute']['pool'] == 2


def test_source_count_matches_reader_visibility_with_old_and_hidden_tiers(tmp_path):
    import youdianyisi_cards as cards

    key = 'fixture-source'
    attached = member('attached', key)
    write(tmp_path, [mech('M01', [attached, member('other', 'fixture-other')])],
          pool_extra={
              'attached': {**attached, 'sid': 'old', 'member': True},
              'loose': {'key': key, 'sid': 'pool', 'member': False},
              'hidden': {'key': key, 'sid': 'discard', 'member': False},
          })
    points = [
        {'sid': 'old', 'tier': '常识可用', 'supported': True},
        {'sid': 'pool', 'tier': '有意思', 'supported': True},
        {'sid': 'waiting', 'tier': '有意思', 'supported': True},
        {'sid': 'discard', 'tier': '不要', 'supported': True},
        {'sid': 'unsupported', 'tier': '有意思', 'supported': False},
    ]
    st.write_json(cards.card_path(tmp_path, key), {'key': key, 'points': points})

    shown = cards.cards_for(tmp_path, key)['points']
    assert [point['sid'] for point in shown] == ['old', 'pool', 'waiting']
    view = n2.net2_view(tmp_path)
    stats = view['by_source'][key]
    assert stats['points'] == len(shown)
    assert (stats['in_net'], stats['pool'], stats['waiting'], stats['pool_sids']) == (1, 1, 1, ['pool'])
    assert view['pool_unattached'] == 1
