"""12-10 E1–E5 (user approved): honest states, 读透 answers in the net, unquoted AI phrases, pool points re-offered to existing questions.
Fixtures only; no model, no network."""
import json

import youdianyisi_store as st
import youdianyisi_net as net
import youdianyisi_net2 as n2
import youdianyisi_today_band as tb
import reading_record_live as L
from test_youdianyisi import seeded_net, three_new_cards, FakeNet, TODAY
from test_youdianyisi_net2 import write, mech, member


# ---------- E3: 读透 answers join the net, unverified ----------

def put_record(root, key, ups):
    d = root / 'reading-records'; d.mkdir(parents=True, exist_ok=True)
    rec = {'key': key, 'title': 'R-' + key, 'contract': 'podcast-v5',
           'up': [{'qid': q, 'reused': True, 'why': 'w', 'text': '问' + q, 'answer': {'text': '答' + q, 'quote': {'paragraph_id': 'P001', 'quote': 'qq'}, 'alternative': 'a', 'reversal': 'r'}} for q in ups],
           'down': []}
    (d / (key.replace(':', '_') + '-abcd1234.json')).write_text(json.dumps(rec, ensure_ascii=False))


def test_record_answers_join_net_as_unverified(tmp_path):
    write(tmp_path, [mech('M01', [member('P1', 'x')]), mech('M02', [member('P2', 'y')])])
    put_record(tmp_path, 'pod:e1', ['M01', 'M02', 'D1'])  # D1 is not a net question: left out
    v = n2.net2_view(tmp_path)
    got = [m for m in v['materials'] if m['article'] == 'pod:e1']
    assert {(m['mid'], m['kind'], m['verified'], m['label']) for m in got} == {('M01', 'answer', False, n2.LABEL_RECORD), ('M02', 'answer', False, n2.LABEL_RECORD)}
    assert got[0]['quote'] == 'qq' and v['by_source']['pod:e1']['mids'] == ['M01', 'M02'] and v['by_source']['pod:e1']['answers'] == 2
    assert any(a['key'] == 'pod:e1' and a['bridge'] for a in v['articles'])


def test_record_answer_not_duplicated_when_integrate_linked_it(tmp_path):
    A = {'id': 'A01', 'key': 'pod:e1', 'title': 't', 'qid': 'M01', 'question': 'q', 'answer': 'a', 'alternative': '', 'reversal': '', 'quote': 'qq'}
    write(tmp_path, [mech('M01', [member('P1', 'x')])], integrate={'items': {'A01': A}, 'links': [{'item': 'A01', 'mid': 'M01', 'role': '实例', 'why': 'w', 'check': {'id': 'K', 'verdict': '成立', 'why': 'c'}}], 'relations': []})
    put_record(tmp_path, 'pod:e1', ['M01'])
    got = [m for m in n2.net2_view(tmp_path)['materials'] if m['article'] == 'pod:e1']
    assert len(got) == 1 and got[0].get('verified') is not False


# ---------- E1: never "0 points" while a point sits in a question ----------

def test_hidden_tier_point_in_net_still_counts(tmp_path):
    write(tmp_path, [mech('M01', [member('P1', 'b')])], pool_extra={'P1': {'key': 'b', 'sid': 'b-1', 'member': True}}, cards={'b': ['常识可用']})
    b = n2.net2_view(tmp_path)['by_source']['b']
    assert b['points'] == 1 and b['in_net'] == 1 and b['answers'] == 0


def test_worth_reading_skips_sources_with_a_reading_record(tmp_path):
    keys = ['k:a', 'k:b']
    write(tmp_path, [mech('M01', [member('P1', 'k:a'), member('P2', 'k:a'), member('P3', 'k:b')])])
    v = n2.net2_view(tmp_path)
    for q in v['questions']: q['status'] = 'core'
    assert tb._worth_reading(tmp_path, v)['key'] == 'k:a'
    put_record(tmp_path, 'k:a', [])
    assert tb._worth_reading(tmp_path, v)['key'] == 'k:b'
    assert tb.read_through_keys(tmp_path, set(keys)) == {'k:a'}


# ---------- E4: AI phrases in quotation marks that the check could not find ----------

def test_unquote_unverified_keeps_verbatim_fields():
    rec = {'paragraphs': {'P1': '原话里有“出身退场”'}, 'sections': [{'paragraphs': [{'text': '他说“出身退场”和「真原话」'}]}],
           'up': [{'answer': {'text': '“出身退场”', 'quote': {'quote': '“出身退场”'}}}],
           'citation_check': {'flags': [{'kind': 'quoted', 'reason': 'not in transcript', 'token': '出身退场'}, {'kind': 'cn', 'reason': 'not in transcript', 'token': '真原话'}]}}
    out = L.unquote_unverified(rec)
    assert out['sections'][0]['paragraphs'][0]['text'] == '他说出身退场和「真原话」'
    assert out['up'][0]['answer']['text'] == '出身退场' and out['up'][0]['answer']['quote']['quote'] == '“出身退场”'
    assert out['paragraphs'] == rec['paragraphs'] and out['citation_check'] == rec['citation_check']
    assert L.unquote_unverified({'sections': []}) == {'sections': []}


# ---------- E5: pool points re-offered to existing questions, at most MAX_TRIES runs ----------

class PoolFake(FakeNet):
    """Assigns the given old pool pids to M01 as well as the new points by index."""
    def __init__(self, new_idx, pool_pids, verdicts=None):
        super().__init__(new_idx, verdicts=verdicts); self.pool_pids = pool_pids

    def __call__(self, root, source, step, prompt, schema, model=None):
        out, m = super().__call__(root, source, step, prompt, schema, model)
        if step == 'attach':
            pend = prompt.split('# 待定池（旧点）')[1].split('# 新点')[0]
            out['assignments'] += [{'mid': 'M01', 'pid': p, 'role': '例证', 'condition': 'c'} for p in self.pool_pids if f'[{p}]' in pend]
        return out, m


def test_pool_point_can_join_existing_question(tmp_path):
    seeded_net(tmp_path); three_new_cards(tmp_path)
    f = PoolFake([], ['P004'], verdicts={'P004': '作者解释'})
    r = net.attach(tmp_path, call=f, day=TODAY)
    assert ('M01', 'P004') in {(a['mid'], a['pid']) for a in r['added']}
    n = net.load(tmp_path)
    assert n['pool_pids']['P004']['member'] is True and 'tries' not in n['pool_pids']['P004']
    assert n['pool_pids']['P005'].get('tries',0) == 0 and n['pool_pids']['P006'].get('tries',0) == 0  # merely offered, never proposed
    audit = st.read_json(st.path(tmp_path, 'attach', TODAY + '.json'))
    assert audit['rule'] == net.ATTACH_RULE and 'P005' in audit['offered_pool']
    assert '待定池里的旧点归入已有机制' in f.calls[0][2]


def test_pool_point_stops_after_max_tries(tmp_path):
    seeded_net(tmp_path)
    n = net.load(tmp_path); n['pool_pids']['P004']['tries'] = net.MAX_TRIES; n['pool_pids']['P005']['retired'] = True
    st.write_json(net.net_path(tmp_path), n)
    three_new_cards(tmp_path)
    f = PoolFake([], ['P004', 'P005', 'P006'])
    r = net.attach(tmp_path, call=f, day=TODAY)
    assert {a['pid'] for a in r['added']} == {'P006'}
    pend = f.calls[0][2].split('# 待定池（旧点）')[1].split('# 新点')[0]
    assert '[P004]' not in pend and '[P005]' not in pend and '[P006]' in pend


# ---------- D1 = keep (user, 12-10): a point in a net question is shown whatever its old tier ----------

def test_net_member_with_retired_tier_is_visible(tmp_path):
    import youdianyisi_cards as cards
    st.write_json(cards.card_path(tmp_path, 'b'), {'key': 'b', 'title': 't', 'points': [
        {'sid': 'b-1', 'tier': '常识可用', 'supported': True}, {'sid': 'b-2', 'tier': '常识可用', 'supported': True}, {'sid': 'b-3', 'tier': '不要', 'supported': True}]})
    st.write_json(net.net_path(tmp_path), {'mechanisms': [{'mid': 'M01', 'members': [{'pid': 'P1', 'key': 'b'}]}], 'pool_pids': {'P1': {'key': 'b', 'sid': 'b-1', 'member': True}}})
    pts = cards.cards_for(tmp_path, 'b')['points']
    assert [p['sid'] for p in pts] == ['b-1', 'b-2']  # 12-10 (user, plan a): the retired 常识可用 tier is shown, in the net or not; 不要 (b-3) stays hidden
    assert cards.normal_tier('常识可用') == '有意思' and cards.normal_tier('不要') == '不要'


def test_prompts_no_changshi_criterion():
    """12-10 (user): “常识” is not a reason to drop; the three 不要 kinds are content-based."""
    import youdianyisi_cards as cards
    import podcast_deep_v4 as v4
    import book_chapter_v1 as book
    texts = [cards.PROMPT, cards.CHECK, net.TASTE, v4.V4_CHECK, book.POINTS]
    for t in texts:
        for bad in ('老生常谈', '推得出来', '他觉得是常识'):
            assert bad not in t
    assert '只有结论、没有机制' in cards.CHECK and '只有结论、没有机制' in v4.V4_CHECK


# ---------- 12-10 link fit (user approved): fits verdict, removed pairs stay out, 2 domains qualify ----------

def test_unfit_member_is_rejected_even_when_supported(tmp_path):
    seeded_net(tmp_path); three_new_cards(tmp_path)
    f = FakeNet([0, 1], unfit={'P008'})
    r = net.attach(tmp_path, call=f, day=TODAY)
    assert {a['pid'] for a in r['added']} == {'P007'}
    assert any(x['pid'] == 'P008' and x['why'].startswith('不切题') for x in r['rejected'])
    assert 'fits' in f.calls[1][2] and st.read_json(st.path(tmp_path, 'attach', TODAY + '.json'))['fit_rule'] == net.FIT_RULE


def test_user_removed_pair_is_never_readded(tmp_path):
    seeded_net(tmp_path)
    n = net.load(tmp_path); n['pool_pids']['P004']['blocked'] = ['M01']; st.write_json(net.net_path(tmp_path), n)
    three_new_cards(tmp_path)
    r = net.attach(tmp_path, call=PoolFake([], ['P004']), day=TODAY)
    assert ('M01', 'P004') not in {(a['mid'], a['pid']) for a in r['added']}
    assert any(x['pid'] == 'P004' and x['why'] == '用户拿掉过这条连接' for x in r['rejected'])


def test_two_domains_qualify():
    mk = lambda doms: {'specific': True, 'members': [{'key': f'k{i}', 'domain': d} for i, d in enumerate(doms)]}
    assert net.qualify(mk(['a', 'a', 'b'])) and not net.qualify(mk(['a', 'a', 'a'])) and not net.qualify({'specific': True, 'members': mk(['a', 'b'])['members']})


# ---------- 12-10 (user): one theme scheme; the check gives every question one of the 5 types ----------

def test_check_schema_requires_one_of_five_types_and_attach_stores_it(tmp_path):
    ms = net.CHECK_SCHEMA['properties']['mechanisms']['items']
    assert 'type' in ms['required'] and ms['properties']['type']['enum'] == net.TYPES5
    seeded_net(tmp_path); three_new_cards(tmp_path)
    net.attach(tmp_path, call=FakeNet([0, 1]), day=TODAY)
    n = net.load(tmp_path)
    touched = [m for m in n['mechanisms'] if any(x.get('added_at') for x in m['members'])]
    assert touched and all(m.get('type') == '组织与制度' for m in touched)
    v = net.net_view(tmp_path)
    shown = {q['mid']: q['type'] for k in ('qualified', 'growing') for q in v.get(k) or []}
    assert shown and all(shown[m['mid']] == (m.get('type') or '') for m in n['mechanisms'] if m['mid'] in shown)


def test_dutou_boundary_is_one_limit_not_a_list():
    """12-11 (user): 读透 boundary = 1–2 sentences, the one limit that matters; no list of what the source did not do."""
    import reading_record as rr, podcast_deep_v5 as v5, book_chapter_v1 as book
    for mod in (rr, v5, book):
        src = open(mod.__file__).read()
        assert '不超过 80 字' in src and '没有证明什么、不能推广到哪里' not in src


def test_band_follows_the_latest_update_not_the_calendar_day(tmp_path):
    """12-11 (user): runs after the latest Update count, whatever the day; earlier ones do not."""
    d = tmp_path / 'workspace' / 'refresh'
    (d / '20261210T225350-a').mkdir(parents=True); (d / '20261210T225350-a' / 'receipt.json').write_text(json.dumps({'mode': 'brief', 'started_at': '2026-12-10T22:53:50+00:00'}))
    (d / '20261209T100000-b').mkdir(); (d / '20261209T100000-b' / 'receipt.json').write_text(json.dumps({'mode': 'brief', 'started_at': '2026-12-09T10:00:00+00:00'}))
    assert tb.latest_update(tmp_path) == '2026-12-10T22:53:50+00:00'
    st.write_json(st.path(tmp_path, 'attach', '2026-12-10-3.json'), {'at': '2026-12-10T23:58:27+01:00', 'result': {'status': 'DONE'}})
    st.write_json(st.path(tmp_path, 'attach', '2026-12-10.json'), {'at': '2026-12-10T00:35:24+01:00', 'result': {'status': 'DONE'}})
    assert [r['at'] for r in tb._runs_since(tmp_path, tb.latest_update(tmp_path))] == ['2026-12-10T23:58:27+01:00']


# ---------- 12-11 (user): only people / organizations / institutions may found or join a question ----------

def test_subject_rule_is_in_attach_and_check_prompts(tmp_path):
    seeded_net(tmp_path); three_new_cards(tmp_path)
    f = FakeNet([0, 1])
    net.attach(tmp_path, call=f, day=TODAY)
    for prompt in (f.calls[0][2], f.calls[1][2]):
        assert '人、组织或制度' in prompt and '换更纯的水改变了甜品口感' in prompt
    assert '参与成立新机制' in f.calls[0][2] and 'fits 填 false' in f.calls[1][2]
    assert net.ATTACH_RULE == '12-11-subject-people' and net.FIT_RULE == '12-11-fit-subject'
