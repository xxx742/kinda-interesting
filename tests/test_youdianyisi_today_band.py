"""有点意思 v2 W1: the 「网今天长了什么」 band data. Fixtures only, plus a real-data hand count that skips when the data is absent. No model, no network."""
from paths import DATA_ROOT
import json, sys
from pathlib import Path

import pytest

import youdianyisi_store as st
import youdianyisi_today_band as tb
from test_youdianyisi_net2 import write, mech, member, link, A, S

REAL = DATA_ROOT
DAY = '2026-12-04'


def attach(root, name, new_points, added=(), new_mechs=(), status='DONE', proposals=None):
    st.write_json(st.path(root, 'attach', name + '.json'), {
        'marker': 'AI_INTERPRETATION', 'day': name[:10], 'new_points': {pid: {'key': k, 'sid': k + '-1', 'title': 't', 'text': 'x'} for pid, k in new_points},
        'new_mechanism_proposals': proposals or {}, 'check': None,
        'result': {'status': status, 'reason': '', 'new_points': len(new_points), 'added': [{'mid': m, 'pid': p} for m, p in added], 'new_mechanisms': list(new_mechs), 'rejected': []}})


def fixture(root):
    # net: M01 (old, core by 3 points), M02 (new today, members: P9 new + P1 old brought back + P2 old brought back)
    ms = [mech('M01', [member('P3', 'a3'), member('P4', 'a4'), member('P5', 'a5')]), mech('M02', [member('P9', 'k9'), member('P1', 'a1'), member('P2', 'a2')])]
    pool = {pid: {'key': k, 'sid': k + '-1', 'member': False, 'title': 't', 'text': 'x', 'quote': 'q', 'origin': 'GENERATED'} for pid, k in (('P7', 'k7'), ('P8', 'k8'), ('P10', 'k10'))}
    write(root, ms, pool_extra=pool, names={'M01': '一号', 'M02': '二号'},
          integrate={'types': [], 'relations': [{'a': 'M01', 'b': 'M02', 'type': '导致', 'why': 'w', 'check': {'verdict': '成立', 'why': 'c'}}], 'links': [link('A01', 'M01'), link('S01', 'M01', '回应')], 'items': {'A01': A('A01', 'a3'), 'S01': S('S01', 's1')}})
    attach(root, DAY, [('P7', 'k7'), ('P8', 'k8')])
    attach(root, DAY + '-2', [('P9', 'k9'), ('P10', 'k10')], added=[('M02', 'P9'), ('M02', 'P1'), ('M02', 'P2')], new_mechs=['M02'], proposals={'N1': {'mid': 'N1', 'question': 'Q?'}})


def test_counts_are_derived_from_the_days_runs(tmp_path):
    fixture(tmp_path)
    v = tb.band_view(tmp_path, DAY)
    assert v['available'] and v['runs'] == 2
    # 4 new points; 1 new question; 0 attached into old questions; pool = new points in no question: P7 P8 P10 (P9 is in M02)
    assert v['counts'] == {'new_points': 4, 'new_questions': 1, 'attached': 0, 'pool': 3}
    q = v['new_question']
    assert q['mid'] == 'M02' and q['name'] == '二号' and q['question'].startswith('这是M02')
    assert q['dots'] == [{'pid': 'P9', 'new': True}, {'pid': 'P1', 'new': False}, {'pid': 'P2', 'new': False}]  # solid = today's new point, hollow = brought back


def test_attached_counts_only_points_put_into_existing_questions(tmp_path):
    fixture(tmp_path)
    attach(tmp_path, DAY, [('P7', 'k7')], added=[('M01', 'P7'), ('M01', 'P7')])  # duplicate pair counted once
    v = tb.band_view(tmp_path, DAY)
    assert v['counts']['attached'] == 1 and v['counts']['new_points'] == 3


def test_no_new_question_day(tmp_path):
    fixture(tmp_path)
    (tmp_path / 'youdianyisi' / 'attach' / (DAY + '-2.json')).unlink()
    v = tb.band_view(tmp_path, DAY)
    assert v['counts'] == {'new_points': 2, 'new_questions': 0, 'attached': 0, 'pool': 2} and v['new_question'] is None


def test_a_day_without_a_run_shows_zeros_and_never_borrows_old_runs(tmp_path):
    fixture(tmp_path)
    v = tb.band_view(tmp_path, '2026-12-05')
    assert v['available'] and v['runs'] == 0 and v['new_question'] is None
    assert v['counts'] == {'new_points': 0, 'new_questions': 0, 'attached': 0, 'pool': 0}
    assert v['worth_reading'] is not None  # 值得读透 does not depend on today's run
    assert tb.band_view(tmp_path, '2026-12-0')['counts']['new_points'] == 0  # a date prefix never matches another day's file


def test_failed_run_is_ignored_and_tier_buyao_left_out(tmp_path):
    fixture(tmp_path)
    attach(tmp_path, DAY + '-3', [('P11', 'k11')], status='FAILED')
    st.write_json(st.path(tmp_path, 'cards', st.safe_key('k7') + '.json'), {'key': 'k7', 'points': [{'sid': 'k7-1', 'tier': '不要'}]})
    v = tb.band_view(tmp_path, DAY)
    assert v['runs'] == 2 and v['counts']['new_points'] == 3 and v['counts']['pool'] == 2


def test_worth_reading_is_a_core_question_source_without_deep_dive(tmp_path):
    fixture(tmp_path)  # M01 is core (verified relation + a solution); a3 has a Deep Dive answer, a4 / a5 do not
    w = tb.band_view(tmp_path, DAY)['worth_reading']
    assert w['mid'] == 'M01' and w['question_name'] == '一号' and w['key'] in ('a4', 'a5') and w['key'] != 'a3'
    assert w['title'] and 'publisher' in w


def test_new_list_carries_stored_basis_and_quote_only(tmp_path):
    fixture(tmp_path)
    st.write_json(st.path(tmp_path, 'cards', st.safe_key('k9') + '.json'), {'key': 'k9', 'title': 'T9', 'points': [{'sid': 'k9-1', 'tier': '有意思', 'supported': True, 'basis': '凭这一段', 'quote': '原文一句'}, {'sid': 'k9-2', 'basis': 'other', 'quote': 'other'}]})
    rows = {r['pid']: r for r in tb.band_view(tmp_path, DAY)['new_list']}
    assert set(rows) == {'P7', 'P8', 'P9', 'P10'}  # same points the counts use, in run order
    assert rows['P9']['basis'] == '凭这一段' and rows['P9']['quote'] == '原文一句' and rows['P9']['text'] == 'x' and rows['P9']['key'] == 'k9'
    assert rows['P7']['basis'] is None and rows['P7']['quote'] is None  # no stored card: nothing invented
    st.write_json(st.path(tmp_path, 'cards', st.safe_key('k7') + '.json'), {'key': 'k7', 'points': [{'sid': 'k7-1', 'tier': '不要'}]})
    assert 'P7' not in {r['pid'] for r in tb.band_view(tmp_path, DAY)['new_list']}  # tier 不要 left out


def test_settings_both_off_marks_band_disabled(tmp_path):
    fixture(tmp_path)
    st.save_settings(tmp_path, cards_enabled=False, attach_enabled=False)
    assert tb.band_view(tmp_path, DAY)['enabled'] is False


def p_sid(root, pid):
    import youdianyisi_net as net
    return ((net.load(root).get('pool_pids') or {}).get(pid) or {}).get('sid')


def test_real_data_hand_count():
    if not (REAL / 'youdianyisi' / 'attach' / (DAY + '-2.json')).exists(): pytest.skip('real data absent')
    v = tb.band_view(REAL, DAY)
    # hand count over attach/2026-12-04.json (P155-P159) + 2026-12-04-2.json (P160-P165): 11 new points; M11 is the one new question; added pairs are all M11's
    # (P162 P140 P142) so 0 go into old questions
    # The 12-04 run files are history and do not change; the live net does (later runs attach 12-04 points to questions), so the pool is
    # checked as an invariant against the live net instead of a pinned number: pool = 12-04 new points that are in no question right now.
    import youdianyisi_net as net
    new_pids = {p for n in (DAY, DAY + '-2') for p in json.loads((REAL / 'youdianyisi' / 'attach' / (n + '.json')).read_text())['new_points']}
    members = {x['pid'] for m in net.load(REAL)['mechanisms'] for x in m['members']}
    assert len(new_pids) == 11
    # 12-07: a stored 常识可用 point counts like 不要 (not shown, not counted), so the counts are checked against the live card tiers
    import youdianyisi_net2 as n2
    tiers = n2._tiers(REAL)
    counted = {p for p in new_pids if tiers.get(p_sid(REAL, p)) != '不要'}
    assert v['counts'] == {'new_points': len(counted), 'new_questions': 1, 'attached': 0, 'pool': len(counted - members)}
    assert 0 <= v['counts']['pool'] <= 10, 'P162 is a member from 12-04 on'
    assert [(d['pid'], d['new']) for d in v['new_question']['dots']] == [('P162', True), ('P140', False), ('P142', False)]
    assert v['new_question']['name'] == '公益投入留下的本领'
    assert len(v['new_list']) == len(counted) and all(r['text'] and r['title'] for r in v['new_list'])


def test_latest_run_is_independent_of_the_calendar_day(tmp_path):
    fixture(tmp_path)
    for name, at in ((DAY, DAY + 'T00:31:00+01:00'), (DAY + '-2', DAY + 'T00:51:00+01:00')):
        p = tmp_path / 'youdianyisi' / 'attach' / (name + '.json'); v = json.loads(p.read_text()); v['at'] = at; p.write_text(json.dumps(v))
    v = tb.band_view(tmp_path, '2026-12-09')  # a day without a run
    assert v['runs'] == 0
    assert v['latest']['new_questions'] == ['M02'] and v['latest']['day'] == DAY
    assert v['latest']['growth'] == [{'day': DAY, 'questions': 2}]  # both questions exist at the end of the only run day


# ---------- 12-06 r4: destinations and waiting ----------

def test_r4_each_new_point_has_a_destination_and_waiting_comes_from_the_refresh_block(tmp_path):
    fixture(tmp_path)
    # P7 now sits in the old question M01 (attached); P9 in the question that grew today (new); P8 / P10 are in no question (pool)
    ms = [mech('M01', [member('P3', 'a3'), member('P4', 'a4'), member('P5', 'a5'), member('P7', 'k7')]), mech('M02', [member('P9', 'k9'), member('P1', 'a1'), member('P2', 'a2')])]
    pool = {pid: {'key': k, 'sid': k + '-1', 'member': False, 'title': 't', 'text': 'x', 'quote': 'q', 'origin': 'GENERATED'} for pid, k in (('P8', 'k8'), ('P10', 'k10'))}
    write(tmp_path, ms, pool_extra=pool, names={'M01': '一号', 'M02': '二号'})
    yd = {'state': 'PENDING', 'reason': 'cap', 'cards': {'done': 2, 'pending': 0}, 'attach': {'status': 'PENDING', 'reason': 'cap', 'new_points': 5, 'new_articles': 2}}
    v = tb.band_view(tmp_path, DAY, youdianyisi=yd)
    rows = {r['pid']: r for r in v['new_list']}
    assert {p: r['dest'] for p, r in rows.items()} == {'P7': 'attached', 'P8': 'pool', 'P9': 'new', 'P10': 'pool'}
    assert rows['P9']['mid'] == 'M02' and rows['P9']['question_name'] == '二号' and rows['P7']['mid'] == 'M01' and 'mid' not in rows['P8']
    assert v['attached_groups'] == [{'mid': 'M01', 'name': '一号', 'pids': ['P7']}]
    assert sorted(r['pid'] for r in v['pool_list']) == ['P10', 'P8']
    assert v['waiting'] == {'points': 5, 'articles': 2, 'reason': 'cap'}


def test_r4_waiting_reason_and_none(tmp_path):
    fixture(tmp_path)
    assert tb.band_view(tmp_path, DAY)['waiting'] == {'points': 0, 'articles': 0, 'reason': None}
    assert tb.waiting_view({'attach': {'status': 'DONE', 'new_points': 4}}) == {'points': 0, 'articles': 0, 'reason': None}
    assert tb.waiting_view({'state': 'PENDING', 'reason': 'pending', 'cards': {'done': 3}, 'attach': {'status': 'PENDING', 'reason': 'pending', 'new_points': 2, 'new_articles': 3}}) == {'points': 2, 'articles': 3, 'reason': 'pending'}
    # the article count is the attach run's own distinct-article count, never the cards count; unknown stays 0 (screen drops it)
    assert tb.waiting_view({'cards': {'done': 9}, 'attach': {'status': 'PENDING', 'reason': 'cap', 'new_points': 5}})['articles'] == 0
    assert tb.waiting_view({'attach': {'status': 'PENDING', 'reason': 'cap', 'new_points': 5}}, exhausted=True)['reason'] == 'cap_exhausted'
    assert tb.waiting_view({'attach': {'status': 'PENDING', 'reason': 'cap_after_attach', 'new_points': 1}})['reason'] == 'cap'


def test_growing_only_while_the_refresh_cards_block_runs(tmp_path):
    # 12-17 (user): while cards/attach still run in the background the band says 正在长, never 0 个点 / 没长出新东西
    fixture(tmp_path)
    assert tb.band_view(tmp_path, DAY, youdianyisi={'state': 'RUNNING'})['growing'] is True
    assert tb.band_view(tmp_path, DAY, youdianyisi={'state': 'PENDING'})['growing'] is False
    assert tb.band_view(tmp_path, DAY)['growing'] is False
