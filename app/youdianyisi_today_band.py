"""有点意思 v2 今日 (W1): the read-only data behind the 「网今天长了什么」 band, GET /api/youdianyisi/today-band. Never calls a model, never writes.

"Today" follows the local system date. The band describes the attach runs stored for exactly that date (youdianyisi/attach/<day>.json, <day>-2.json, ...). If no attach
run exists for today the band is still drawn with all four numbers 0 (the 没长东西 state): a run from an earlier day is never shown as "今天".

Numbers (all over today's attach runs with result.status DONE, tier 不要 points left out):
  new_points    = distinct pids in the runs' new_points
  new_questions = distinct mids in result.new_mechanisms
  attached      = distinct (mid, pid) in result.added whose mid is NOT one of today's new questions (points put into already existing questions)
  pool          = new points that are a member of no question in net.json now
新点清单 (new_list): one row per counted new point, in run order: pid, the point text and source (key, title) from the attach run, and — only when the stored card
of that source has this point (matched by sid) — 凭什么 (basis) and 原文 (quote). A missing field stays None; nothing is generated.
Small picture: the first new question is the big dot; its dots are today's members from result.added: new = pid in today's new_points (solid), otherwise a
point brought back from the pool (hollow, 原来在池里).
读透: among the core questions (net2 status 'core', most points first), the source with the most points in that question that has no Deep Dive answer
(read = any A item of the integrate result, or (12-10 E1) any stored reading record in reading-records/); ties: a point graded 作者证明 first, then role 例证, then the lowest point id. One source.

12-06 r4 additions (still read-only): each new_list row carries `dest` ∈ new | attached | pool (new = a member of a question that grew today, attached = a member of an
older question, pool = in no question) and, for new / attached, `mid` + `question_name`; `attached_groups` = [{mid, name, pids}] for the attached points; `pool_list` = the
pool rows; `waiting` = {points, articles, reason 'cap' | 'pending' | None}: points that have a card but were not attached yet, taken from the latest brief refresh's
`youdianyisi` block (attach status PENDING => points = attach.new_points, articles = cards.done). The caller passes that block; this module never reads refresh state itself.
"""
from pathlib import Path
import youdianyisi_store as st
import youdianyisi_net as net
import youdianyisi_net2 as n2
import youdianyisi_cards as cards


def _attach_files(root):
    from storage.research import documents
    files = documents(root, 'youdianyisi/attach/*.json')
    return sorted(st.path(root, 'attach').glob('*.json')) if files is None else files


def _runs(root, day):
    files = (p for p in _attach_files(root) if p.stem == day or p.stem.startswith(day + '-'))
    out = []
    for p in files:
        v = st.read_json(p, None)
        if v and (v.get('result') or {}).get('status') == 'DONE': out.append(v)
    return out


def latest_update(root):
    """Start (UTC iso) of the most recent Update my brief, from the refresh records; None when there is none. 12-11 (user): the band
    shows what the net grew since that Update, not since midnight."""
    import json
    from pathlib import Path
    d = Path(root) / 'workspace' / 'refresh'
    for f in (sorted((p for p in d.iterdir() if p.is_dir()), reverse=True) if d.is_dir() else []):
        files = [f / 'receipt.json'] if (f / 'receipt.json').is_file() else sorted(f.glob('*.json'))[-1:]
        for p in files:
            try: r = json.loads(p.read_text())
            except (OSError, ValueError): continue
            if r.get('mode') == 'brief' and r.get('started_at'): return r['started_at']
    return None


def _runs_since(root, since):
    """DONE attach runs whose time is at or after `since` (any trigger: the Update itself, or a 读透 finished after it)."""
    from datetime import datetime
    t0 = datetime.fromisoformat(since)
    out = []
    for p in _attach_files(root):
        v = st.read_json(p, None)
        if v and (v.get('result') or {}).get('status') == 'DONE' and v.get('at') and datetime.fromisoformat(v['at']) >= t0: out.append(v)
    return sorted(out, key=lambda v: v['at'])


def read_through_keys(root, keys):
    """The keys among `keys` that have a reading record in reading-records/ (file name = key with ':' -> '_', then '-<hash>.json')."""
    from storage.research import RECORD_PATTERN, documents
    files = documents(root, RECORD_PATTERN)
    if files is None:
        files = (Path(root) / 'reading-records').glob('*.json')
    names = [f.name for f in files if not f.name.startswith('_')]
    return {k for k in keys if k and any(n.startswith(k.replace(':', '_') + '-') for n in names)}


def _worth_reading(root, view):
    integ, _ = n2.integrate_result(root)
    dd = {it.get('key') for k, it in ((integ or {}).get('items') or {}).items() if k[:1] == 'A' and it.get('key')}
    dd |= read_through_keys(root, {m['article'] for m in view['materials']})  # 12-10 E1: any source with a stored 读透 record, not only the 12-04 snapshot
    arts = {a['key']: a for a in view['articles']}
    names = {q['mid']: q for q in view['questions']}
    core = sorted((q for q in view['questions'] if q['status'] == 'core'), key=lambda q: (-q['points'], q['mid']))
    for q in core:
        per, best = {}, {}
        for m in view['materials']:
            if m['mid'] == q['mid'] and m['kind'] == 'point' and m['article'] not in dd:
                k = m['article']; per[k] = per.get(k, 0) + 1
                rank = (m.get('grade') != '作者证明', m.get('role') != '例证', m['id'])
                if k not in best or rank < best[k]: best[k] = rank
        if not per: continue
        key = sorted(per, key=lambda k: (-per[k], best[k]))[0]
        a = arts.get(key) or {}
        return {'key': key, 'title': a.get('title'), 'publisher': a.get('publisher'), 'mid': q['mid'], 'question_name': names[q['mid']]['name']}
    return None


def _new_list(root, new_pts):
    out, loaded = [], {}
    for pid, p in new_pts.items():
        key = p.get('key')
        if key not in loaded: loaded[key] = cards.cards_for(root, key, visible_only=False) if key else None
        cp = next((x for x in ((loaded[key] or {}).get('points') or []) if x.get('sid') == p.get('sid')), None) or {}
        out.append({'pid': pid, 'text': p.get('text'), 'key': key, 'title': p.get('title') or (loaded[key] or {}).get('title'),
                    'basis': cp.get('basis') or None, 'quote': cp.get('quote') or None})
    return out


def waiting_view(yd, exhausted=False):
    """{points, articles, reason} from a refresh's `youdianyisi` block (refresh_step result). Zero / None when nothing is waiting.
    articles = distinct source articles the waiting points come from (attach.new_articles); 0 when the run did not record it (the screen then
    drops the 来自 N 篇 part). reason: 'cap' = not enough quota left for the next call, 'cap_exhausted' = today's cap truly spent, else 'pending'."""
    none = {'points': 0, 'articles': 0, 'reason': None}
    a = (yd or {}).get('attach') or {}
    if a.get('status') != 'PENDING': return none
    points = int(a.get('new_points') or 0)
    if points <= 0: return none
    why = str(a.get('reason') or '') + ' ' + str((yd or {}).get('reason') or '')
    reason = ('cap_exhausted' if exhausted else 'cap') if 'cap' in why else 'pending'
    return {'points': points, 'articles': int(a.get('new_articles') or 0), 'reason': reason}


def _latest(root, view):
    """The most recent update run, whatever day it was: its new questions (for the 今天新 halo, which must not depend on the calendar day having a run)
    and the number of questions at the end of each day that has a run (the 问题数 growth chart; counts come from the stored runs, nothing invented)."""
    runs = []
    for p in _attach_files(root):
        v = st.read_json(p, None)
        if v and (v.get('result') or {}).get('status') == 'DONE' and v.get('at'): runs.append(v)
    runs.sort(key=lambda r: r['at'])
    if not runs: return {'at': None, 'day': None, 'new_questions': [], 'growth': []}
    live = {q['mid'] for q in view['questions']}
    per_day = {}
    for r in runs:
        per_day.setdefault(r.get('day') or r['at'][:10], []).extend(m for m in (r['result'].get('new_mechanisms') or []) if m in live)
    total, growth = len(live), []
    for day in sorted(per_day, reverse=True):
        growth.append({'day': day, 'questions': total}); total -= len(set(per_day[day]))
    last = runs[-1]
    return {'at': last['at'], 'day': last.get('day') or last['at'][:10],
            'new_questions': [m for m in (last['result'].get('new_mechanisms') or []) if m in live], 'growth': sorted(growth, key=lambda g: g['day'])}


def band_view(root, day=None, youdianyisi=None):
    historical = bool(day and day < st.today())  # a dated past run reports its events, not today's inventory
    since = None if day else latest_update(root)
    day = day or st.today()
    s = st.settings(root)
    enabled = bool(s.get('cards_enabled') or s.get('attach_enabled'))
    runs = _runs_since(root, since) if since else _runs(root, day)
    n = net.load(root)
    import source_retraction
    retracted = source_retraction.keys(root, n)
    removed_pids = source_retraction.removed_pids(root)
    tiers = n2._tiers(root)
    mechs = {m['mid']: m for m in n['mechanisms']}
    pool = n.get('pool_pids') or {}
    live_edges = {(m['mid'], x['pid']) for m in n['mechanisms'] for x in m['members']}
    member_pids = {pid for _, pid in live_edges}
    new_pts = {}
    for r in runs:
        for pid, p in (r.get('new_points') or {}).items():
            if p.get('key') not in retracted and tiers.get(p.get('sid')) != '不要': new_pts[pid] = p
    new_q = []
    for r in runs:
        for mid in r['result'].get('new_mechanisms') or []:
            # a question born today only from a retracted source has no members left: it is not shown as new (cross-review P2)
            if mid not in new_q and (historical or (mid in mechs and mechs[mid].get('members'))): new_q.append(mid)
    added = []
    for r in runs:
        for a in r['result'].get('added') or []:
            pair = (a['mid'], a['pid'])
            if a['pid'] not in removed_pids and (historical or pair in live_edges) and pair not in added: added.append(pair)
    attached = [a for a in added if a[0] not in new_q]
    in_pool = [pid for pid in new_pts if pid not in member_pids]
    names = n2.short_names(root)
    nq = None
    if new_q:
        mid = new_q[0]
        m = mechs.get(mid) or {}
        props = {}
        for r in runs: props.update({v.get('mid'): v for v in (r.get('new_mechanism_proposals') or {}).values()})
        question = m.get('question') or (props.get(mid) or {}).get('question')
        dots = [{'pid': pid, 'new': pid in new_pts} for (qm, pid) in added if qm == mid]
        nq = {'mid': mid, 'name': names.get(mid) or (question or '')[:n2.SHORT_NAME_FALLBACK], 'question': question, 'dots': dots}
    net2v = n2.net2_view(root)
    new_list = _new_list(root, new_pts)
    home = {}  # pid -> mid: a question that grew today wins over an older one
    for m in n['mechanisms']:
        for x in m['members']:
            if x['pid'] not in home or (m['mid'] in new_q and home[x['pid']] not in new_q): home[x['pid']] = m['mid']
    qname = lambda mid: names.get(mid) or ((mechs.get(mid) or {}).get('question') or '')[:n2.SHORT_NAME_FALLBACK]
    groups, pool_list = {}, []
    for r in new_list:
        mid = home.get(r['pid'])
        if mid is None:
            entry = pool.get(r['pid'])
            r.update(dest='pool', retry_state=net.retry_state(entry) if entry is not None else 'unknown')
            pool_list.append(r); continue
        r['dest'] = 'new' if mid in new_q else 'attached'
        r['mid'], r['question_name'] = mid, qname(mid)
        if r['dest'] == 'attached': groups.setdefault(mid, []).append(r['pid'])
    attached_groups = [{'mid': mid, 'name': qname(mid), 'pids': pids} for mid, pids in groups.items()]
    return {'day': day, 'since': since, 'latest': _latest(root, net2v), 'available': True, 'enabled': enabled, 'marker': 'AI_INTERPRETATION',
            'counts': {'new_points': len(new_pts), 'new_questions': len(new_q), 'attached': len(attached), 'pool': len(in_pool)},
            'new_question': nq, 'new_list': new_list, 'attached_groups': attached_groups, 'pool_list': pool_list, 'waiting': waiting_view(youdianyisi, st.today_spend(root) >= s['daily_token_cap']), 'worth_reading': _worth_reading(root, net2v), 'runs': len(runs),
            'growing': ((youdianyisi or {}).get('state') == 'RUNNING')}  # 12-17 (user): cards/attach still running in the background -> the band says 正在长 instead of 0 个点
