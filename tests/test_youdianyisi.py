"""Tests for the 有点意思 v1 backend (youdianyisi_*). Temp roots and fake model calls only: no Token, no network."""
import json, re
from pathlib import Path

import pytest

import youdianyisi_store as st
import youdianyisi_cards as cards
import youdianyisi_import as imp
import youdianyisi_net as net
import youdianyisi_deep as deep

TODAY = st.today()


# ---------- helpers ----------

def item(key, n=4):
    return {'_key': key, 'kind': 'article', 'title': f'T-{key}', 'source': {'published_at': '2026-12-03T10:00:00+00:00'},
            'content': {'text': '\n'.join(f'{key} 第{i}段，这里有一些可供逐字引用的内容。' for i in range(1, n + 1))}}


def loader_of(keys):
    return lambda root, k: item(k) if k in keys else (_ for _ in ()).throw(ValueError('读不到'))


class Fake:
    """Records calls; answers cards generation / check by reading the prompt."""
    def __init__(self, tiers=None, fail_step=None, bad_quote=False, support=True):
        self.calls, self.tiers, self.fail_step, self.bad_quote, self.support = [], tiers or {}, fail_step, bad_quote, support

    def __call__(self, root, source, step, prompt, schema, model=None):
        self.calls.append((source, step))
        if step == self.fail_step: raise ValueError('boom')
        if step == 'points':
            paras = {(m.group(1), m.group(2)): m.group(3) for m in re.finditer(r'^(D\d+)-(P\d+) (.*)$', prompt, re.M)}
            titles = dict(re.findall(r'# (D\d+)《T-([^》]*)》', prompt))
            docs = []
            for d, key in titles.items():
                q = paras[(d, 'P002')]
                pts = [{'kind': '新机制', 'this_source': f'HINT-{self.tiers.get(key, "有意思")}-{key}', 'basis': '依据', 'basis_kind': '案例',
                        'paragraph_id': f'{d}-P002', 'quote': ('不在原文里的一句话' if self.bad_quote else q), 'support_ids': [f'{d}-P003', f'{d}-P002', 'D9-P001']}]
                docs.append({'doc_id': d, 'points': pts, 'none_reason': ''})
            return {'docs': docs}, 'fake'
        if step == 'check':
            items = []
            for m in re.finditer(r'## (S\d+-\d+)《.*?\n- 类别：.*?\n- 这一点：HINT-(\S+?)-', prompt):
                items.append({'sid': m.group(1), 'tier': m.group(2), 'supported': self.support, 'why': 'ok'})
            return {'items': items}, 'fake'
        raise AssertionError(step)


def spend_row(root, source, tokens, day=None):
    with open(Path(root) / 'model-usage.jsonl', 'a') as f:
        f.write(json.dumps({'at': (day or TODAY) + 'T09:00:00+01:00', 'source': source, 'input_tokens': tokens, 'output_tokens': 0}) + '\n')


def put_card(root, key, points, day=TODAY, origin='GENERATED'):
    sk = st.safe_key(key)
    pts = [{'sid': f'{sk}-{i}', 'kind': k, 'this_source': f'说{key}{i}', 'basis': 'b', 'basis_kind': '案例', 'paragraph_id': 'P002', 'quote': f'引文{key}{i}',
            'paragraph': f'引文{key}{i} 所在段', 'support': {}, 'tier': t, 'supported': s, 'why': ''} for i, (k, t, s) in enumerate(points, 1)]
    st.write_json(cards.card_path(root, key), {'marker': 'AI_INTERPRETATION', 'origin': origin, 'key': key, 'title': f'T-{key}', 'revision': None, 'generated_at': day,
                                               'day': day, 'published_at': day, 'checked': True, 'points': pts, 'none_reason': ''})
    return [p['sid'] for p in pts]


# ---------- store ----------

def test_settings_defaults_and_validation(tmp_path):
    assert st.settings(tmp_path) == {'cards_enabled': True, 'attach_enabled': True, 'daily_token_cap': 150000}
    st.save_settings(tmp_path, daily_token_cap=1000)
    assert st.settings(tmp_path)['daily_token_cap'] == 1000
    with pytest.raises(ValueError): st.save_settings(tmp_path, nope=1)
    with pytest.raises(ValueError): st.save_settings(tmp_path, cards_enabled='yes')


def test_today_spend_counts_all_sources_and_can_filter(tmp_path):
    spend_row(tmp_path, 'refresh:cards', 1000); spend_row(tmp_path, 'refresh:attach', 500); spend_row(tmp_path, 'question-deep:M01', 9999)
    spend_row(tmp_path, 'refresh:cards', 7777, day='2020-01-01')
    assert st.today_spend(tmp_path) == 11499
    assert st.today_spend(tmp_path, st.POINT_STAGES) == 1500


# ---------- cards ----------

def test_generate_writes_cards_checks_separately_and_skips_existing(tmp_path):
    keys = [f'k{i}' for i in range(1, 8)]
    f = Fake(tiers={'k2': '不要', 'k3': '不要'})
    s = cards.generate(tmp_path, keys, call=f, loader=loader_of(keys), min_chars=0)
    assert sorted(s['done']) == sorted(keys) and not s['pending'] and not s['skipped'] and s['reason'] == ''
    assert [c[1] for c in f.calls] == ['points', 'check', 'points', 'check']  # batches of 5, each followed by its own check call
    assert all(c[0] == 'refresh:cards' for c in f.calls)
    c2 = cards.cards_for(tmp_path, 'k1')
    assert c2['marker'] == 'AI_INTERPRETATION' and c2['origin'] == 'GENERATED' and c2['points'][0]['tier'] == '有意思'
    assert cards.cards_for(tmp_path, 'k2')['points'] == []
    p = c2['points'][0]
    assert p['support'] == {'P003': item('k1')['content']['text'].split('\n')[2]}  # own paragraph and foreign ids dropped
    assert cards.cards_for(tmp_path, 'k3')['points'] == []  # 不要 never visible
    assert cards.cards_for(tmp_path, 'k3', visible_only=False)['points'][0]['tier'] == '不要'
    idx = st.read_json(cards.index_path(tmp_path))
    assert len(idx) == 7 and {r['tier'] for r in idx} == {'有意思', '不要'}
    again = Fake()
    s2 = cards.generate(tmp_path, keys, call=again, loader=loader_of(keys), min_chars=0)
    assert again.calls == [] and all(x['why'] == 'exists' for x in s2['skipped'])


def test_generate_drops_non_verbatim_quotes_and_unsupported_stay_hidden(tmp_path):
    s = cards.generate(tmp_path, ['a'], call=Fake(bad_quote=True), loader=loader_of(['a']), min_chars=0)
    c = cards.cards_for(tmp_path, 'a', visible_only=False)
    assert c['points'] == [] and c['quote_dropped'] == 1 and s['done'] == ['a']
    cards.generate(tmp_path, ['b'], call=Fake(support=False), loader=loader_of(['b']), min_chars=0)
    assert cards.cards_for(tmp_path, 'b')['points'] == []  # supported=False is not shown


def test_generate_cap_and_failures_never_raise(tmp_path):
    keys = [f'k{i}' for i in range(1, 8)]
    st.save_settings(tmp_path, daily_token_cap=100)
    f = Fake()
    s = cards.generate(tmp_path, keys, call=f, loader=loader_of(keys), min_chars=0)
    assert f.calls == [] and s['reason'] == 'cap' and sorted(s['pending']) == sorted(keys) and s['done'] == []
    st.save_settings(tmp_path, daily_token_cap=150000)
    spend_row(tmp_path, 'refresh:cards', 149000)
    assert cards.generate(tmp_path, ['k1'], call=Fake(), loader=loader_of(keys), min_chars=0)['reason'] == 'cap'
    # a failed generation call: reported, nothing retried, later batches pending
    other = tmp_path / 'r2'; other.mkdir()
    f = Fake(fail_step='points')
    s = cards.generate(other, keys, call=f, loader=loader_of(keys), min_chars=0)
    assert s['reason'].startswith('model_error') and sorted(s['pending']) == sorted(keys) and [c[1] for c in f.calls] == ['points']
    # a failed check: the cards were written unchecked, a later run re-checks without generating again
    third = tmp_path / 'r3'; third.mkdir()
    s = cards.generate(third, ['k1'], call=Fake(fail_step='check'), loader=loader_of(keys), min_chars=0)
    assert s['pending'] == ['k1'] and cards.cards_for(third, 'k1', visible_only=False)['checked'] is False
    assert cards.cards_for(third, 'k1')['points'] == []
    g = Fake()
    s = cards.generate(third, ['k1'], call=g, loader=loader_of(keys), min_chars=0)
    assert [c[1] for c in g.calls] == ['check'] and s['done'] == ['k1'] and cards.cards_for(third, 'k1')['points']
    off = tmp_path / 'r4'; off.mkdir(); st.save_settings(off, cards_enabled=False)
    f = Fake(); assert cards.generate(off, ['k1'], call=f, loader=loader_of(keys), min_chars=0)['reason'] == 'disabled' and f.calls == []


def test_generate_skips_short_and_unreadable(tmp_path):
    s = cards.generate(tmp_path, ['a', 'gone'], call=Fake(), loader=loader_of(['a']))
    assert s['done'] == [] and {x['key'] for x in s['skipped']} == {'a', 'gone'}


# ---------- ranking ----------

def rows_for(n_int, n_common, n_no=0, people_first=False, day=TODAY):
    rows = []
    for i in range(n_int): rows.append({'key': f'i{i}', 'sid': f'i{i}-1', 'tier': '有意思', 'kind': 'x', 'people': people_first and i == n_int - 1, 'day': day, 'published_at': f'{day}T0{i}', 'at': '', 'title': 't'})
    for i in range(n_common): rows.append({'key': f'c{i}', 'sid': f'c{i}-1', 'tier': '常识可用', 'kind': 'x', 'people': False, 'day': day, 'published_at': day, 'at': '', 'title': 't'})  # legacy stored tier
    for i in range(n_no): rows.append({'key': f'n{i}', 'sid': f'n{i}-1', 'tier': '不要', 'kind': 'x', 'people': False, 'day': day, 'published_at': day, 'at': '', 'title': 't'})
    return rows


def test_pick_bounds_and_rules():
    assert len(cards.pick(rows_for(5, 2), TODAY, set())) == 3
    assert [r['tier'] for r in cards.pick(rows_for(2, 4), TODAY, set())] == ['有意思', '有意思']  # never padded with a legacy-tier point
    assert cards.pick(rows_for(0, 4), TODAY, set()) == []  # a day with no 有意思 shows nothing; the legacy tier counts as 不要
    assert cards.pick(rows_for(0, 0, n_no=3), TODAY, set()) == []  # 不要 never shown
    assert cards.pick([], TODAY, set()) == []
    for n in range(0, 7): assert len(cards.pick(rows_for(n, 3), TODAY, set())) <= 3


def test_pick_orders_people_first_then_newest_and_is_deterministic():
    rows = rows_for(4, 0, people_first=True)
    top = cards.pick(rows, TODAY, set())
    assert top[0]['key'] == 'i3'  # the people/incentive card first although it is the oldest
    assert [r['key'] for r in top[1:]] == ['i2', 'i1']  # then newest first
    import random
    for _ in range(5):
        shuffled = rows[:]; random.shuffle(shuffled)
        assert [r['sid'] for r in cards.pick(shuffled, TODAY, set())] == [r['sid'] for r in top]


def test_pick_window_shown_before_and_one_per_source():
    old = rows_for(1, 0, day='2020-01-01')
    assert cards.pick(old, TODAY, set()) == []
    rows = rows_for(2, 0)
    assert [r['sid'] for r in cards.pick(rows, TODAY, {'i0-1'})] == ['i1-1']
    twin = rows_for(1, 0) + [{**rows_for(1, 0)[0], 'sid': 'i0-2'}]
    assert len(cards.pick(twin, TODAY, set())) == 1


def test_today_cards_stable_per_day_and_not_repeated_next_day(tmp_path):
    for i in range(5): put_card(tmp_path, f'k{i}', [('新机制', '有意思', True)])
    cards.rebuild_index(tmp_path)
    first = cards.today_cards(tmp_path, TODAY)
    assert 1 <= len(first) <= 3
    put_card(tmp_path, 'late', [('新机制', '有意思', True)])  # arrives after the day's set was chosen
    cards.rebuild_index(tmp_path)
    assert [c['sid'] for c in cards.today_cards(tmp_path, TODAY)] == [c['sid'] for c in first]
    assert (tmp_path / 'youdianyisi' / 'today' / f'{TODAY}.json').is_file()
    from datetime import date, timedelta
    tomorrow = (date.fromisoformat(TODAY) + timedelta(days=1)).isoformat()
    nxt = cards.today_cards(tmp_path, tomorrow)
    assert not ({c['sid'] for c in nxt} & {c['sid'] for c in first})  # never shown twice
    assert all(c['marker'] == 'AI_INTERPRETATION' for c in first + nxt)


def test_empty_day_is_recomputed_later(tmp_path):
    assert cards.today_cards(tmp_path, TODAY) == []
    put_card(tmp_path, 'k', [('新机制', '有意思', True)]); cards.rebuild_index(tmp_path)
    assert len(cards.today_cards(tmp_path, TODAY)) == 1


def test_unsupported_cards_never_ranked(tmp_path):
    put_card(tmp_path, 'k', [('新机制', '有意思', False)]); cards.rebuild_index(tmp_path)
    assert cards.today_cards(tmp_path, TODAY) == []


# ---------- import ----------

def research_tree(base):
    """A miniature docs/nov30: one H1 source, one H2 source, one N3a source, and an N3 net of two mechanisms."""
    def raw_point(q, extra=None): return {'kind': '新机制', 'this_source': 'ts ' + q, 'basis': 'b', 'basis_kind': '案例', 'paragraph_id': 'D1-P002', 'quote': q, 'support_ids': [],
                                         'pid': 'P002', 'paragraph': q + ' 段', 'support': {}, **(extra or {})}
    def write(dirname, key, pts, rows_items, day=None):
        d = base / dirname; d.mkdir(parents=True, exist_ok=True)
        (d / f'{st.safe_key(key)}.json').write_text(json.dumps({'marker': 'AI_INTERPRETATION', 'key': key, 'title': 'T-' + key, 'model': 'm', 'missing': False, 'points': pts, 'quote_dropped': [], 'none_reason': ''}))
        rf = d / 'result.json'
        rows = json.loads(rf.read_text())['rows'] if rf.is_file() else []
        rows.append({'key': key, 'title': 'T-' + key, 'day': day, 'items': rows_items}); rf.write_text(json.dumps({'rows': rows}))
    write('h1', 'h1a', [raw_point('q1'), raw_point('q2'), raw_point('q3')],
          [{'check': {'interesting': True, 'supported': True, 'why': 'w'}}, {'check': {'interesting': False, 'supported': True, 'why': 'w'}}, {'check': {'interesting': True, 'supported': False, 'why': 'w'}}])
    write('h2', 'h2a', [raw_point('q4'), raw_point('q5')], [{'tier': '有意思', 'supported': True, 'why': 'w'}, {'tier': '不要', 'supported': False, 'why': 'w'}], day='2026-12-01')
    write('n3/a', 'n3a', [raw_point('q6')], [{'tier': '常识可用', 'supported': True, 'why': 'w'}], day='2026-12-02')
    pool = {'P001': {'title': 'T-h1a', 'key': 'h1a', 'run': 'H1', 'text': 't1', 'basis': 'b', 'quote': 'q1', 'paragraph': 'q1 段', 'support': {}},
            'P002': {'title': 'T-h2a', 'key': 'h2a', 'run': 'H2', 'text': 't2', 'basis': 'b', 'quote': 'q4', 'paragraph': 'q4 段', 'support': {}},
            'P003': {'title': 'T-n3a', 'key': 'n3a', 'run': 'N3a', 'text': 't3', 'basis': 'b', 'quote': 'q6', 'paragraph': 'q6 段', 'support': {}},
            'P004': {'title': 'T-x', 'key': 'x', 'run': 'S', 'text': 't4', 'basis': 'b', 'quote': 'qx', 'paragraph': 'qx 段', 'support': {}}}
    (base / 'n3').mkdir(exist_ok=True)
    (base / 'n3' / 'merge.json').write_text(json.dumps({'pool': pool, 'domains': [{'pid': 'P001', 'domain': '甲'}, {'pid': 'P002', 'domain': '乙'}, {'pid': 'P003', 'domain': '丙'}, {'pid': 'P004', 'domain': '丁'}]}))
    mem = lambda pid, ok: {'pid': pid, 'key': pool[pid]['key'], 'title': pool[pid]['title'], 'domain': {'P001': '甲', 'P002': '乙', 'P003': '丙', 'P004': '丁'}[pid], 'role': '例证', 'condition': 'c',
                           'text': pool[pid]['text'], 'quote': pool[pid]['quote'], 'support': '作者解释' if ok else '不成立', 'ok': ok, 'run': pool[pid]['run']}
    rows = [{'mid': 'M01', 'sentence': 's1', 'question': 'q?', 'predicts': 'p', 'distinguishing': 'd', 'kind': '人与激励', 'specific': True, 'members': [mem('P001', True), mem('P002', True), mem('P003', True), mem('P004', False)]},
            {'mid': 'M02', 'sentence': 's2', 'question': 'q2?', 'predicts': 'p', 'distinguishing': 'd', 'kind': '其他', 'specific': True, 'members': [mem('P001', True), mem('P002', True)]}]
    (base / 'n3' / 'net.json').write_text(json.dumps({'rows': rows}))


def tree_hash(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted((root / 'youdianyisi').rglob('*.json'))}


def test_import_cards_and_net_idempotent(tmp_path):
    research = tmp_path / 'nov30'; research.mkdir(); research_tree(research)
    root = tmp_path / 'data'; root.mkdir()
    r1 = imp.run(root, research)
    snap = tree_hash(root)
    r2 = imp.run(root, research)
    assert tree_hash(root) == snap and r1['cards'] == r2['cards']
    h1 = cards.cards_for(root, 'h1a', visible_only=False)
    assert h1['origin'] == 'RESEARCH_IMPORT' and [p['tier'] for p in h1['points']] == ['有意思', '不要']  # the unsupported point is not imported
    assert [p['tier'] for p in cards.cards_for(root, 'h2a', visible_only=False)['points']] == ['有意思']
    # stored tier kept; 12-10 (user): the retired 常识可用 tier is shown
    assert len(cards.cards_for(root, 'n3a')['points']) == 1
    assert cards.cards_for(root, 'n3a', visible_only=False)['points'][0]['tier'] == '常识可用'
    n = st.read_json(root / 'youdianyisi' / 'net.json')
    m1 = next(m for m in n['mechanisms'] if m['mid'] == 'M01')
    assert [x['pid'] for x in m1['members']] == ['P001', 'P002', 'P003'] and all(x['origin'] == 'RESEARCH_IMPORT' and x['added_at'] is None for x in m1['members'])
    assert m1['qualified'] is True and next(m for m in n['mechanisms'] if m['mid'] == 'M02')['qualified'] is False  # 2 sources only
    assert n['pool_pids']['P001']['sid'] and n['pool_pids']['P004']['sid'] is None and n['pool_pids']['P004']['paragraph'] == 'qx 段'
    idx = st.read_json(cards.index_path(root))
    assert any(r['people'] for r in idx) and len(idx) == 4


def test_import_never_overwrites_generated_card_or_grown_net(tmp_path):
    research = tmp_path / 'nov30'; research.mkdir(); research_tree(research)
    root = tmp_path / 'data'; root.mkdir()
    put_card(root, 'h1a', [('新机制', '有意思', True)])
    imp.run(root, research)
    assert cards.cards_for(root, 'h1a', visible_only=False)['origin'] == 'GENERATED'
    n = st.read_json(root / 'youdianyisi' / 'net.json'); n['updated_at'] = 'later'; st.write_json(root / 'youdianyisi' / 'net.json', n)
    assert imp.run(root, research)['net'] == {'status': 'exists'}
    assert st.read_json(root / 'youdianyisi' / 'net.json')['updated_at'] == 'later'


# ---------- attach ----------

def seeded_net(root):
    def m(pid, key, dom): return {'pid': pid, 'key': key, 'title': 'T-' + key, 'domain': dom, 'role': '例证', 'condition': 'c', 'text': 'old ' + pid, 'quote': 'q' + pid,
                                  'support_grade': '作者证明', 'added_at': None, 'origin': 'RESEARCH_IMPORT'}
    members = [m('P001', 'o1', 'A'), m('P002', 'o2', 'B'), m('P003', 'o3', 'C')]
    pool = {x['pid']: {'key': x['key'], 'sid': None, 'member': True, 'title': x['title'], 'text': x['text'], 'basis': 'b', 'quote': x['quote'], 'domain': x['domain'],
                       'origin': 'RESEARCH_IMPORT', 'paragraph': x['quote'], 'support': {}} for x in members}
    for i in (4, 5, 6):  # pending old points
        pool[f'P00{i}'] = {'key': f'p{i}', 'sid': None, 'member': False, 'title': f'T-p{i}', 'text': f'pending {i}', 'basis': 'b', 'quote': f'qp{i}', 'domain': f'D{i}',
                           'origin': 'RESEARCH_IMPORT', 'paragraph': f'qp{i}', 'support': {}}
    st.write_json(st.path(root, 'net.json'), {'marker': 'AI_INTERPRETATION', 'version': 1, 'updated_at': 'x', 'pool_pids': pool,
                  'mechanisms': [{'mid': 'M01', 'sentence': '机制一', 'question': '问？', 'predicts': 'p', 'distinguishing': 'd', 'kind': '人与激励', 'specific': True,
                                  'members': members, 'qualified': True, 'origin': 'RESEARCH_IMPORT'}]})


class FakeNet:
    def __init__(self, assignments, new_mechs=(), verdicts=None, specific=True, fail=None, unfit=()):
        self.assignments, self.new_mechs, self.verdicts, self.specific, self.fail, self.calls = assignments, list(new_mechs), verdicts or {}, specific, fail, []
        self.unfit = set(unfit)  # 12-10: pids the check marks fits=false

    def __call__(self, root, source, step, prompt, schema, model=None):
        self.calls.append((source, step, prompt))
        if step == self.fail: raise ValueError('boom')
        if step == 'attach':
            pids = re.findall(r'^\[(P\d+)\]《', prompt.split('# 新点')[1], re.M)
            return {'domains': [{'pid': p, 'domain': f'新域{i}'} for i, p in enumerate(pids)],
                    'assignments': [{'mid': 'M01', 'pid': pids[i], 'role': '例证', 'condition': 'cond'} for i in self.assignments],
                    'new_mechanisms': [{**m, 'members': [{'pid': (pids[x] if isinstance(x, int) else x), 'role': '例证', 'condition': 'c'} for x in m['members']]} for m in self.new_mechs]}, 'fake'
        mids = re.findall(r'^## (\S+)：', prompt, re.M)
        mem = re.findall(r'^  - \[(P\d+)\].*', prompt, re.M)
        cur, out = None, []
        for line in prompt.splitlines():
            m = re.match(r'^## (\S+)：', line)
            if m: cur = m.group(1)
            m = re.match(r'^  - \[(P\d+)\]', line)
            if m: out.append({'mid': cur, 'pid': m.group(1), 'support': self.verdicts.get(m.group(1), '作者证明'), 'fits': m.group(1) not in self.unfit, 'why': 'w'})
        return {'mechanisms': [{'mid': m, 'specific': self.specific, 'kind': '人与激励', 'type': '组织与制度', 'why': 'w'} for m in mids], 'members': out}, 'fake'


def three_new_cards(root, tiers=('有意思', '有意思', '有意思')):
    for i, t in enumerate(tiers, 1): put_card(root, f'n{i}', [('新机制', t, True)])
    put_card(root, 'skip', [('新机制', '不要', True)]); put_card(root, 'legacy', [('新机制', '常识可用', True)]); put_card(root, 'unsup', [('新机制', '有意思', False)])
    cards.rebuild_index(root)


def test_attach_adds_only_proved_or_explained_and_stamps_added_at(tmp_path):
    seeded_net(tmp_path); three_new_cards(tmp_path)
    f = FakeNet([0, 1, 2], verdicts={})
    # verdict per pid is decided after the call: pids are P007.. (6 old + new)
    f.verdicts = {'P007': '作者解释', 'P008': '不成立', 'P009': '作者证明'}
    r = net.attach(tmp_path, call=f, day=TODAY)
    assert r['status'] == 'DONE' and r['new_points'] == 4  # 不要 and unsupported points are never offered; 12-10 (user): the retired 常识可用 tier is shown, so it is offered
    assert [c[1] for c in f.calls] == ['attach', 'check'] and all(c[0] == 'refresh:attach' for c in f.calls)
    assert {(a['mid'], a['pid']) for a in r['added']} == {('M01', 'P007'), ('M01', 'P009')} and [x['pid'] for x in r['rejected']] == ['P008']
    n = net.load(tmp_path)
    added = [x for x in n['mechanisms'][0]['members'] if x['origin'] == 'GENERATED']
    assert {x['support_grade'] for x in added} == {'作者证明', '作者解释'} and all(x['added_at'] == TODAY for x in added)
    assert n['pool_pids']['P008']['member'] is False and n['pool_pids']['P007']['member'] is True  # seen once, never re-offered
    assert (tmp_path / 'youdianyisi' / 'attach' / f'{TODAY}.json').is_file()
    v = net.net_view(tmp_path)
    assert v['counts']['new_week'] == 2 and v['qualified'][0]['new_week'] == 2
    again = FakeNet([])
    assert net.attach(tmp_path, call=again)['reason'] == 'no_new_points' and again.calls == []


def test_attach_check_sees_quote_and_support_paragraphs(tmp_path):
    seeded_net(tmp_path)
    c = put_card(tmp_path, 'n1', [('新机制', '有意思', True)])
    d = st.read_json(cards.card_path(tmp_path, 'n1')); d['points'][0]['support'] = {'P009': '支撑段落的内容'}; st.write_json(cards.card_path(tmp_path, 'n1'), d)
    cards.rebuild_index(tmp_path)
    f = FakeNet([0])
    net.attach(tmp_path, call=f)
    check_prompt = f.calls[1][2]
    assert '原文：引文n11' in check_prompt and '所在整段：引文n11 所在段' in check_prompt and '支撑段：支撑段落的内容' in check_prompt


def test_new_mechanism_needs_three_sources_and_three_domains(tmp_path):
    seeded_net(tmp_path); three_new_cards(tmp_path)
    prop = {'mid': 'N1', 'sentence': '新机制句', 'question': '新问？', 'predicts': 'p', 'distinguishing': 'd'}
    # members: three new points (3 sources, 3 distinct domains given by the fake) -> qualifies
    f = FakeNet([], new_mechs=[{**prop, 'members': [0, 1, 2]}])
    r = net.attach(tmp_path, call=f)
    assert r['new_mechanisms'] == ['M02']
    m = next(x for x in net.load(tmp_path)['mechanisms'] if x['mid'] == 'M02')
    assert m['qualified'] and len(m['members']) == 3 and m['kind'] == '人与激励'
    # only two verified members -> not added
    other = tmp_path / 'b'; other.mkdir(); seeded_net(other); three_new_cards(other)
    f = FakeNet([], new_mechs=[{**prop, 'members': [0, 1, 2]}], verdicts={'P009': '不成立'})
    r = net.attach(other, call=f)
    assert r['new_mechanisms'] == [] and len(net.load(other)['mechanisms']) == 1 and any(x['pid'] is None for x in r['rejected'])
    # not specific -> not added
    third = tmp_path / 'c'; third.mkdir(); seeded_net(third); three_new_cards(third)
    assert net.attach(third, call=FakeNet([], new_mechs=[{**prop, 'members': [0, 1, 2]}], specific=False))['new_mechanisms'] == []
    # a new mechanism may take pending old points too (3 sources / 3 domains incl. the pool)
    fourth = tmp_path / 'd'; fourth.mkdir(); seeded_net(fourth); put_card(fourth, 'n1', [('新机制', '有意思', True)]); cards.rebuild_index(fourth)
    r = net.attach(fourth, call=FakeNet([], new_mechs=[{**prop, 'members': [0, 'P004', 'P005']}]))
    assert r['new_mechanisms'] == ['M02'] and net.load(fourth)['pool_pids']['P004']['member'] is True


def test_attach_one_assignment_per_point_unknown_ids_dropped(tmp_path):
    seeded_net(tmp_path); put_card(tmp_path, 'n1', [('新机制', '有意思', True)]); cards.rebuild_index(tmp_path)
    f = FakeNet([0, 0])
    r = net.attach(tmp_path, call=f)
    assert len(r['added']) == 1


def test_attach_cap_disabled_failure(tmp_path):
    seeded_net(tmp_path); three_new_cards(tmp_path)
    st.save_settings(tmp_path, daily_token_cap=100)
    f = FakeNet([0]); r = net.attach(tmp_path, call=f)
    assert r['status'] == 'PENDING' and r['reason'] == 'cap' and f.calls == []
    assert r['new_points'] == 4 and 1 <= r['new_articles'] <= 4  # distinct source articles of the waiting points, not a card count
    st.save_settings(tmp_path, daily_token_cap=150000, attach_enabled=False)
    assert net.attach(tmp_path, call=f)['status'] == 'SKIPPED' and f.calls == []
    st.save_settings(tmp_path, attach_enabled=True)
    before = net.load(tmp_path)
    r = net.attach(tmp_path, call=FakeNet([0], fail='check'))
    assert r['status'] == 'FAILED' and net.load(tmp_path) == before  # nothing changed, nothing retried
    r = net.attach(tmp_path, call=FakeNet([0], fail='attach'))
    assert r['status'] == 'FAILED'


def test_net_view_ordering_groups_and_new_marks(tmp_path):
    def mem(pid, key, dom, origin='RESEARCH_IMPORT', added=None):
        return {'pid': pid, 'key': key, 'title': key, 'domain': dom, 'role': '例证', 'condition': 'c', 'text': pid, 'quote': 'q', 'support_grade': '作者证明', 'added_at': added, 'origin': origin}
    def mech(mid, kind, members, specific=True):
        m = {'mid': mid, 'sentence': mid, 'question': '?', 'predicts': 'p', 'distinguishing': 'd', 'kind': kind, 'specific': specific, 'members': members}
        m['qualified'] = net.qualify(m); return m
    three = lambda p: [mem(p + '1', 'a', 'X'), mem(p + '2', 'b', 'Y'), mem(p + '3', 'c', 'Z')]
    ms = [mech('B', '经营与经济', three('b') + [mem('b4', 'd', 'X')]), mech('A', '人与激励', three('a')), mech('C', '人与激励', three('c') + [mem('c4', 'e', 'X', 'GENERATED', TODAY)]),
          mech('D', '人与激励', [mem('d1', 'a', 'X'), mem('d2', 'b', 'Y')])]
    st.write_json(st.path(tmp_path, 'net.json'), {'version': 1, 'updated_at': 'u', 'mechanisms': ms, 'pool_pids': {}})
    v = net.net_view(tmp_path)
    assert [m['mid'] for m in v['qualified']] == ['C', 'A', 'B'] and [m['mid'] for m in v['growing']] == ['D']  # 人与激励 first, then member count; unqualified last
    c = v['qualified'][0]
    assert c['new_week'] == 1 and v['counts'] == {'mechanisms': 4, 'qualified': 3, 'people': 2, 'sources': 5, 'members': 13, 'new_week': 1}
    assert [g['domain'] for g in c['domains']][0] == 'X' and c['domains'][0]['members'][0]['is_new'] is True  # grouped by domain, new first
    old = net.net_view(tmp_path, today='2099-01-01')
    assert old['counts']['new_week'] == 0  # "new" expires after 7 days; imports are never new


# ---------- deep ----------

def test_short_title_strips_only_its_own_show_or_source():
    assert deep._short_title('ZPedia｜为什么会这样：一个长故事', ['ZPedia']) == '为什么会这样'
    assert deep._short_title('电台 | 原标题', ['电台']) == '原标题'
    assert deep._short_title('其他｜原标题', ['电台']) == '原标题'  # short column name is skipped, as before
    assert deep._short_title('电台｜原标题') == '原标题'
    old = {'source': {'name': 'Z Finance'}}
    assert deep._short_title('ZPedia｜为什么会这样', deep._source_names(old, {'Z Finance': 'ZPedia'})) == '为什么会这样'
    assert deep._short_title('ZPedia｜为什么会这样', deep._source_names(old, {})) == 'ZPedia'  # unmatched long prefix: first segment, as before


def deep_net(root):
    seeded_net(root)
    n = net.load(root)
    n['pool_pids']['P004']['title'] = 'ZPedia｜反例文章标题很长很长很长很长很长'
    st.write_json(st.path(root, 'net.json'), n)


class FakeDeep:
    def __init__(self, parts, vitems, genuine, counters=(('P004', '失效'),), fail=None):
        self.parts, self.vitems, self.genuine, self.counters, self.fail, self.calls = parts, vitems, genuine, counters, fail, []

    def __call__(self, root, source, step, prompt, schema, model=None):
        self.calls.append((source, step))
        if step == self.fail: raise ValueError('boom')
        if step == 'counter': return {'mechanisms': [{'mid': 'M01', 'counters': [{'pid': p, 'type': t, 'why': 'w'} for p, t in self.counters] + [{'pid': 'P001', 'type': '失效', 'why': 'member, must be dropped'}]}]}, 'fake'
        if step == 'deep': return self.parts, 'fake'
        return {'items': self.vitems, 'counters': [{'mid': 'M01', 'pid': p, 'genuine': g, 'why': 'w'} for p, g in self.genuine.items()]}, 'fake'


PARTS = {'conditions': [{'text': '在 P001、P002 里成立，P003 里被削弱', 'pids': ['P001', 'P002', 'P003']}, {'text': '越……越……', 'pids': ['P001']}],
         'divergences': [{'text': 'P004 说明另一种解释', 'pids': ['P004', 'P001']}, {'text': '没有反例的分歧', 'pids': ['P001', 'P002']}],
         'answered': [{'text': '回答了一部分', 'pids': ['P001', 'P002']}],
         'missing': [{'text': '待验证：某种条件', 'pids': ['P003']}, {'text': '不可追溯', 'pids': ['P003']}]}


def verdicts(**over):
    base = {'D1-con1': (False, True, False), 'D1-con2': (False, False, True), 'D1-div1': (False, True, False), 'D1-div2': (False, True, False), 'D1-ans1': (True, True, False),
            'D1-mis1': (False, True, False), 'D1-mis2': (False, False, False)}
    base.update(over)
    return [{'sid': s, 'single': a, 'traceable': b, 'overreach': c, 'why': 'w'} for s, (a, b, c) in base.items()]


def test_deep_run_three_separate_calls_and_view_filtering(tmp_path):
    deep_net(tmp_path)
    f = FakeDeep(PARTS, verdicts(), {'P004': True})
    r = deep.run(tmp_path, 'M01', call=f)
    assert r['status'] == 'DONE' and [c[1] for c in f.calls] == ['counter', 'deep', 'vcheck'] and all(c[0] == 'question-deep:M01' for c in f.calls)
    stored = st.read_json(st.path(tmp_path, 'deep', 'M01.json'))
    assert [c['pid'] for c in stored['counters']] == ['P004']  # members are never counters
    v = deep.view(tmp_path, 'M01', lambda keys: [{'_key': key, 'source': {'name': '小宇宙'}, 'podcast': {'show_name': 'ZPedia'}} for key in keys])
    texts = {p['part']: [s['text'] for s in p['sentences']] for p in v['parts']}
    assert texts['conditions'] == ['在 《T-o1》、《T-o2》 里成立，《T-o3》 里被削弱']  # Pxxx -> 《short title》; overreach sentence hidden
    assert texts['divergences'] == ['《反例文章标题很长很长很长很长很长》 说明另一种解释']  # ZPedia prefix trimmed, cut at the first separator, ≤16 chars; the sentence without a counter is omitted
    assert texts['answered'] == ['回答了一部分'] and texts['missing'] == ['待验证：某种条件']  # untraceable hidden
    assert v['hidden'] == 2 and v['footer'] == '另有 2 句未通过核验，未显示' and v['label'] == 'AI 解读 · 跨来源' and v['stale'] is False
    div = next(p for p in v['parts'] if p['part'] == 'divergences')['sentences'][0]
    assert {s['pid']: s['counter'] for s in div['sources']} == {'P004': True, 'P001': False} and div['pids'] == ['P004', 'P001']


def test_deep_divergence_section_needs_a_genuine_counter(tmp_path):
    deep_net(tmp_path)
    deep.run(tmp_path, 'M01', call=FakeDeep(PARTS, verdicts(), {'P004': False}))
    v = deep.view(tmp_path, 'M01')
    assert 'divergences' not in {p['part'] for p in v['parts']}  # omitted silently
    assert v['hidden'] == 2  # the gate hides without counting it as a failed check


def test_deep_stale_history_and_failure(tmp_path):
    deep_net(tmp_path)
    assert deep.view(tmp_path, 'M01') is None
    f = FakeDeep(PARTS, verdicts(), {'P004': True}, fail='deep')
    r = deep.run(tmp_path, 'M01', call=f)
    assert r['status'] == 'FAILED' and r['step'] == 'deep' and [c[1] for c in f.calls] == ['counter', 'deep'] and deep.view(tmp_path, 'M01') is None  # nothing stored, no retry
    assert deep.run(tmp_path, 'nope', call=f)['status'] == 'UNKNOWN'
    deep.run(tmp_path, 'M01', call=FakeDeep(PARTS, verdicts(), {'P004': True}))
    n = net.load(tmp_path)
    n['mechanisms'][0]['members'].append({**n['mechanisms'][0]['members'][0], 'pid': 'P005', 'key': 'p5'}); st.write_json(st.path(tmp_path, 'net.json'), n)
    assert deep.view(tmp_path, 'M01')['stale'] is True  # the mechanism gained members after generation
    deep.run(tmp_path, 'M01', call=FakeDeep(PARTS, verdicts(), {'P004': True}))
    assert len(list((tmp_path / 'youdianyisi' / 'deep' / 'history').glob('M01-*.json'))) == 1 and deep.view(tmp_path, 'M01')['stale'] is False


def test_missing_verdict_hides_the_sentence(tmp_path):
    deep_net(tmp_path)
    items = [x for x in verdicts() if x['sid'] != 'D1-ans1']
    deep.run(tmp_path, 'M01', call=FakeDeep(PARTS, items, {'P004': True}))
    assert 'answered' not in {p['part'] for p in deep.view(tmp_path, 'M01')['parts']}


# ---------- 12-07 r4: a new question brings its own short name in the same call ----------
def _grow(tmp, name, question='新问？'):
    seeded_net(tmp); three_new_cards(tmp)
    prop = {'mid': 'N1', 'sentence': '新机制句', 'question': question, 'short_name': name, 'predicts': 'p', 'distinguishing': 'd'}
    f = FakeNet([], new_mechs=[{**prop, 'members': [0, 1, 2]}])
    return net.attach(tmp, call=f), f


def test_new_question_short_name_is_in_the_schema_and_saved_apart_from_hand_written(tmp_path):
    import youdianyisi_net2 as n2
    assert 'short_name' in net.MECH['required'] and 'short_name' in net.MECH['properties'] and 'short_name' in net.ATTACH
    # hand-written names stay in their own file; the machine name goes to its own file; hand-written wins on a clash
    seeded_net(tmp_path); st.write_json(st.path(tmp_path, 'short_names.json'), {'M01': '手写的名字'})
    three_new_cards(tmp_path)
    prop = {'mid': 'N1', 'sentence': '句', 'question': '一个很长的新问题是什么？', 'short_name': '新问题的短名', 'predicts': 'p', 'distinguishing': 'd'}
    r = net.attach(tmp_path, call=FakeNet([], new_mechs=[{**prop, 'members': [0, 1, 2]}]))
    assert r['new_mechanisms'] == ['M02'] and 'short_name_rejected' not in r
    assert n2.machine_names(tmp_path) == {'M02': '新问题的短名'} and n2.hand_names(tmp_path) == {'M01': '手写的名字'}
    assert n2.short_names(tmp_path) == {'M01': '手写的名字', 'M02': '新问题的短名'}
    st.write_json(st.path(tmp_path, 'short_names.json'), {'M01': '手写的名字', 'M02': '手写覆盖'})
    assert n2.short_names(tmp_path)['M02'] == '手写覆盖'


def test_short_name_validation_rejects_bad_names_and_leaves_the_fallback(tmp_path):
    import youdianyisi_net2 as n2
    v = net.valid_short_name
    assert v('培养新人谁买单', '当培养新人的成本由眼前的家庭承担时，谁有动力？', set()) == '培养新人谁买单'
    assert v('短名', 'q', set()) is None and v('这是一个超过十个汉字的名字啊', 'q', set()) is None  # length
    assert v('Short name', 'q', set()) is None and v('有标点，不行', 'q', set()) is None and v('', 'q', set()) is None and v(None, 'q', set()) is None
    assert v('培养新人的成本', '当培养新人的成本由眼前的家庭承担时，谁有动力？', set()) is None  # a cut of the question
    assert v('增长的隐藏成本', 'q', {'增长的隐藏成本'}) is None  # not unique
    bad = tmp_path / 'x'; bad.mkdir()
    r, _ = _grow(bad, '太短')
    assert r['new_mechanisms'] == ['M02'] and r['short_name_rejected'][0]['mid'] == 'M02'  # the question still grows; it keeps the truncated fallback
    assert n2.machine_names(bad) == {}


def test_short_title_skips_short_column_name_after_bar():
    import youdianyisi_deep as yd
    assert yd._short_title('早报｜巴菲特去世，享年96岁', ('虎嗅APP',)) == '巴菲特去世'
    assert yd._short_title('ZPedia｜某个访谈标题', ('ZPedia',)) == '某个访谈标题'


def test_daily_cap_covers_refresh_stages_and_reserves_concurrent_input(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    import candidate_provider as cp
    from unittest.mock import patch

    st.save_settings(tmp_path, daily_token_cap=120)
    entered, finish = Event(), Event()
    def fake(prompt, schema, config, run, *args):
        path = Path(run)
        path.mkdir()
        (path / 'execution.json').write_text(json.dumps({'usage': {'prompt_tokens': 50, 'completion_tokens': 10}}))
        entered.set()
        assert finish.wait(3)
        return {'ok': True}

    stages = [('method', 'daily-brief-screen-v1'), ('analysis_strategy', 'focus-brief-v1'),
              ('method', 'daily-brief-reader-v4')]
    with patch.object(cp, '_invoke_http', side_effect=fake) as sent, ThreadPoolExecutor() as pool:
        def dispatch(i):
            field, variant = stages[i]
            return cp.invoke('汉' * 100, {}, {field: variant, 'provider': 'deepseek'}, tmp_path / str(i), data=tmp_path)
        job = pool.submit(dispatch, 0)
        try:
            assert entered.wait(3)
            with pytest.raises(st.TokenCapReached):
                dispatch(1)
        finally:
            finish.set()
        assert job.result() == {'ok': True}
        assert st.today_spend(tmp_path, ('refresh:screening',)) == 60
        st.save_settings(tmp_path, daily_token_cap=300)
        assert dispatch(1) == dispatch(2) == {'ok': True}
        assert st.today_spend(tmp_path) == 180
        assert st.today_spend(tmp_path, ('refresh:focus', 'refresh:quick')) == 120
        assert sent.call_count == 3


def test_today_includes_prior_refresh_receipts_without_double_counting(tmp_path):
    run = str(tmp_path / 'old-run')
    at = st.stamp()
    receipt = tmp_path / 'workspace' / 'refresh' / (st.today().replace('-', '') + 'T000000') / 'receipt.json'
    st.write_json(receipt, {'started_at': at, 'model_calls': [{'run': run, 'requested': {'method': 'daily-brief-screen-v1'},
                  'execution': {'started_at': at, 'usage': {'input_tokens': 90, 'output_tokens': 15}}}]})
    assert st.today_spend(tmp_path) == 105
    (tmp_path / 'model-usage.jsonl').write_text(json.dumps({'at': at, 'source': 'refresh:screening',
        'run': run, 'budget_id': 'same-call', 'input_tokens': 90, 'output_tokens': 15}) + '\n')
    assert st.today_spend(tmp_path) == 105
