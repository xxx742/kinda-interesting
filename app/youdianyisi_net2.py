"""有点意思 v2 网 (S1): the read-only data layer behind GET /api/youdianyisi/net2. Never calls a model, never writes, never touches the network.

Reads stored files only:
- youdianyisi/net.json (v1 mechanisms + members + pool), via youdianyisi_net.load;
- youdianyisi/cards/*.json (point tiers, for the unattached pool);
- youdianyisi/integrate/<day>.json (the merged attach result; only check.verdict == '成立' links and relations count);
- youdianyisi/short_names.json (hand-written mid -> short name) over youdianyisi/short_names_machine.json (names the growing step produced with the question; hand-written wins); fallback = first 12 characters of the question;
- imports/*/<id>*.json (article title / publisher, read per needed key and cached by file mtime).

Core deep-dive evidence = distinct sources with a non-rejected, nonempty answer directly to this question
(exact question id, or an explicitly checked 回应 link from the older integrate format). Sources merely read are a separate observation.
Status (docs/dec04/NET_INTEGRATION_FRAMEWORK §2.1): a question is `candidate` when not qualified; otherwise `core` when at least 2 of the criteria
{verified relation, solution or real counterexample, >= 2 instances read through by Deep Dive} hold, else `established`. The fourth criterion (spans >= 2
research directions) cannot be computed yet (sources carry no direction labels): it is reported as null in `criteria`.
Everything here is AI interpretation; imports stay distinguishable through `label` and `origin`.
"""
import json
import time
from itertools import combinations
from pathlib import Path

import youdianyisi_net as net
import youdianyisi_store as st
import youdianyisi_cards as cards
from net_works import work_key, identities

VERIFIED = '成立'
SHORT_NAME_FALLBACK = 12
MIN_ANSWERS = 2
LABEL_VERIFIED = 'AI 解读 · 已核验'
POINT_LABELS = {'RESEARCH_IMPORT': '研究导入', 'GENERATED': 'AI 解读'}
KIND_BY_PREFIX = {'A': 'answer', 'S': 'solution', 'F': 'framework'}

_FILE_CACHE = {}  # path -> (mtime_ns, size, value)


def _cached(path, build, tag=''):
    p = Path(path)
    try: s = p.stat()
    except OSError: return None
    sig = (s.st_ino, s.st_mtime_ns, s.st_ctime_ns, s.st_size)
    key = (str(p), tag)
    hit = _FILE_CACHE.get(key)
    if hit and hit[0] == sig: return hit[1]
    value = build(p)
    _FILE_CACHE[key] = (sig, value)
    return value


def _read(p):
    try: return json.loads(Path(p).read_text())
    except ValueError: return None


# ---------- stored inputs ----------

MACHINE_NAMES = 'short_names_machine.json'


def hand_names(root): return st.read_json(st.path(root, 'short_names.json'), {}) or {}


def machine_names(root): return st.read_json(st.path(root, MACHINE_NAMES), {}) or {}


def short_names(root):
    """mid -> short name. Names the growing step wrote itself (short_names_machine.json) sit under the hand-written ones: hand-written wins."""
    return {**machine_names(root), **hand_names(root)}


# 12-10 E3 (user approved D2 = a): answers to net questions written by the user's own 读透 (podcast v5, book chapter) join the net as
# answer materials. They are NOT checked by a second model call: label LABEL_RECORD, verified False, kept apart from the 12-04 verified ones.
LABEL_RECORD = 'AI 解读 · 未核验'
RECORD_ORIGIN = 'READING_RECORD'


def _record_evidence(root):
    """Current records only: source read, eligible answers, and precisely locatable single-record solutions."""
    from reading_record_live import record_files

    keys, answers, solutions = set(), [], []
    for f in record_files(root):
        def build(r):
            key, title = r.get('key'), r.get('title')
            ans, sols = [], []
            if not key or r.get('batch'): return None
            for u in (r.get('up') or []) + (r.get('down') or []):
                if not (isinstance(u, dict) and u.get('qid') and isinstance(u.get('answer'), dict) and (u['answer'].get('text') or '').strip()):
                    continue
                verdict = u.get('verified')
                if isinstance(verdict, dict) and verdict.get('answers') is not True: continue
                ans.append((key, title, u['qid'], u['answer'], u))
            # Validate the citation *as text*, not the AI interpretation. No second verdict is implied.
            if (r.get('revision') or {}).get('status') not in ('DEFERRED_BATCH', 'DEFERRED_TRIAL'):
                paras = r.get('paragraphs') or {}
                for idx, row in enumerate(r.get('solutions') or []):
                    if not isinstance(row, dict) or not row.get('qid') or not (row.get('solution') or '').strip(): continue
                    quotes = []
                    for q in row.get('quotes') or []:
                        if not isinstance(q, dict): continue
                        pid, raw = q.get('paragraph_id'), q.get('quote')
                        para = paras.get(pid)
                        if isinstance(para, str) and isinstance(raw, str) and raw.strip() and ''.join(raw.split()) in ''.join(para.split()):
                            quotes.append({'paragraph_id': pid, 'quote': raw})
                    if quotes:
                        sols.append({'article': key, 'title': title, 'qid': row['qid'], 'text': row['solution'],
                                     'index': idx, 'record_at': r.get('generated_at'), 'quotes': quotes, 'origin': RECORD_ORIGIN, 'verified': False})
            return key, ans, sols
        row = _stored(f, build, 'direct_evidence')
        if row:
            keys.add(row[0]); answers.extend(row[1]); solutions.extend(row[2])
    return keys, answers, solutions


def record_answers(root):
    return _record_evidence(root)[1]


def _stored(path, project, tag):
    from storage.research import active_for_path

    if active_for_path(Path(path).absolute()) is not None:
        return project(st.read_json(path) or {})
    return _cached(path, lambda p: project(_read(p) or {}), tag)


def integrate_result(root):
    """The newest merged attach result, or None."""
    from storage.research import documents

    paths = documents(root, 'youdianyisi/integrate/*.json')
    files = sorted(st.path(root, 'integrate').glob('*.json')) if paths is None else paths
    return (_stored(files[-1], lambda doc: doc, 'integrate'), files[-1].name) if files else (None, None)


def _all_cards(root):
    from storage.research import CARD_PATTERN, prefetch

    prefetch(root, CARD_PATTERN)
    return [_stored(p, lambda doc: doc, 'card_sources') or {} for p in cards.card_files(root)]


def _tiers(root, stored_cards=None):
    """sid -> tier over all stored cards. Unsupported points are hidden."""
    rows = _all_cards(root) if stored_cards is None else stored_cards
    return {x['sid']: cards.normal_tier(x.get('tier')) if x.get('supported') else '不要'
            for card in rows for x in card.get('points', []) if x.get('sid')}


def _card_points(rows):
    """sid -> {paragraph_id, quote} over all stored cards. Lets the Reader locate a point's paragraph."""
    return {x['sid']: {'paragraph_id': x.get('paragraph_id'), 'quote': x.get('quote')}
            for card in rows for x in card.get('points', []) if x.get('sid')}


def _library_meta(root, key):
    """{title, publisher, kind} from the newest capture for one source."""
    sys_, _, iid = key.partition(':')
    best = None
    for sub in ('wechat', 'rss', 'podcast', 'book'):
        d = Path(root) / 'imports' / sub
        if not d.is_dir() or not iid: continue
        for path in sorted(d.glob(iid + '*.json')):
            row = _cached(path, _read)
            source = (row.get('source') or {}) if isinstance(row, dict) else {}
            if not source or source.get('system') != sys_ or row.get('id') != iid: continue
            if best is None or (source.get('captured_at') or '') > _capture_time(best): best = row
    return _source_meta(best)


def _capture_time(row):
    return row['source'].get('captured_at') or ''


def _source_meta(row):
    if row is not None:
        return {'title': row.get('title'), 'publisher': (row.get('source') or {}).get('name'), 'kind': row.get('kind')}


def _metadata(root, keys):
    from storage.library import SYSTEMS, revisions
    from storage.research import revision_db

    db = revision_db(root)
    if db is None:
        return {key: _library_meta(root, key) for key in keys}
    requested = set(keys)
    best = {}
    for system in SYSTEMS:
        folder = Path(root) / 'imports' / system
        for path, raw in revisions(db, folder, system, requested):
            if raw is None: continue
            try: row = json.loads(raw)
            except ValueError: continue
            if not isinstance(row, dict): continue
            source, iid = row.get('source') or {}, row.get('id')
            key = f"{source.get('system')}:{iid}"
            if not isinstance(iid, str) or key not in requested or not path.name.startswith(iid): continue
            if key not in best or _capture_time(row) > _capture_time(best[key]): best[key] = row
    return {key: _source_meta(row) for key, row in best.items()}


def _account_prefix(key):
    return key.split(':', 1)[1].rsplit('-', 2)[0] if key.startswith('WeChatRSS:') and key.count('-') >= 2 else None


# ---------- derivation ----------

def question_status(qualified, criteria):
    met = sum(bool(criteria[k]) for k in ('relation', 'solution_or_counterexample', 'deep_dive'))
    if not qualified: return 'candidate'
    return 'core' if met >= 2 else 'established'


_sqlite_projection = None


def net2_view(root):
    global _sqlite_projection
    from source_retraction import test_keys
    from storage.research import active, RECORD_PATTERN, prefetch

    view = active(root)
    if view is None:
        return _net2_view(root)
    key = (view[0], view[1].read_identity, frozenset(test_keys(root)))
    hit = _sqlite_projection
    if hit is None or hit[0] != key:
        prefetch(root, RECORD_PATTERN)
        hit = (key, _net2_view(root))
        _sqlite_projection = hit
    result = hit[1]
    return {**result, 'meta': {**result['meta'], 'generated_at': st.stamp()}}


def _net2_view(root):
    n = net.load(root)
    retracted = __import__('source_retraction').keys(root, n)
    integ, integ_name = integrate_result(root)
    integ = integ or {}
    items = integ.get('items') or {}
    types = {t['mid']: t.get('type') for t in integ.get('types') or []}
    links = [l for l in integ.get('links') or [] if (l.get('check') or {}).get('verdict') == VERIFIED and l.get('item') in items]
    rels = [r for r in integ.get('relations') or [] if (r.get('check') or {}).get('verdict') == VERIFIED]
    run = integ.get('run')
    names = short_names(root)
    dd_keys = {it.get('key') for k, it in items.items() if k[:1] == 'A' and it.get('key')}
    read_keys, record_rows, record_solutions = _record_evidence(root)
    dd_keys.update(read_keys - retracted)
    mechs = {m['mid']: m for m in n['mechanisms']}
    direct = {mid: set() for mid in mechs}
    for link in links:
        item = items[link['item']]
        mid = link['mid']
        if (link['item'].startswith('A') and mid in direct and item.get('key') and item['key'] not in retracted
                and (item.get('answer') or '').strip() and (item.get('qid') == mid or link.get('role') == '回应')):
            direct[mid].add(item['key'])

    materials, art = [], {}
    stored_cards = _all_cards(root)
    pool, card_pts = n.get('pool_pids') or {}, _card_points(stored_cards)

    def A(key, title=None):
        a = art.setdefault(key, {'title': None, 'mids': set()})
        if title and not a['title']: a['title'] = title
        return a

    for mid, m in mechs.items():
        for x in m['members']:
            A(x['key'], x.get('title'))['mids'].add(mid)
            origin = x.get('origin')
            sid = (pool.get(x['pid']) or {}).get('sid')
            materials.append({'uid': f"point:{x['pid']}:{mid}", 'id': x['pid'], 'kind': 'point', 'mid': mid, 'article': x['key'], 'title': x.get('title'),
                              'text': x.get('text'), 'condition': x.get('condition'), 'quote': x.get('quote'), 'domain': x.get('domain'), 'role': x.get('role'),
                              'grade': x.get('support_grade'), 'added_at': x.get('added_at'), 'origin': origin, 'sid': sid, 'paragraph_id': (card_pts.get(sid) or {}).get('paragraph_id'),
                              'label': POINT_LABELS.get(origin) or 'AI 解读', 'marker': 'AI_INTERPRETATION'})
    for l in links:
        it = items[l['item']]
        kind = KIND_BY_PREFIX.get(l['item'][:1])
        if not kind or not it.get('key') or it['key'] in retracted: continue
        A(it['key'], it.get('title'))['mids'].add(l['mid'])
        d = {'uid': f"{kind}:{l['item']}:{l['mid']}", 'id': l['item'], 'kind': kind, 'mid': l['mid'], 'article': it['key'], 'title': it.get('title'), 'role': l['role'],
             'why': l.get('why'), 'check_why': l['check'].get('why'), 'label': LABEL_VERIFIED, 'origin': integ.get('origin') or 'GENERATED', 'run': run,
             'marker': integ.get('marker') or 'AI_INTERPRETATION'}
        if kind == 'answer':
            d.update(qid=it.get('qid'), question=it.get('question'), text=it.get('answer'), alternative=it.get('alternative'), reversal=it.get('reversal'), quote=it.get('quote'))
        elif kind == 'solution':
            d.update(text=it.get('solution'), gist=it.get('gist'), when=it.get('when'), overturns=it.get('overturns'), quotes=it.get('quotes') or [])
        else:
            d.update(text=it.get('name'), question=it.get('question'), use=it.get('use'), limits=it.get('limits'), framework_id=it.get('framework_id'))
        materials.append(d)
    # E3: 读透 answers whose question id is a net question; one per (source, question), skipped when 12-04 already linked that pair as an answer.
    linked = {(d['article'], d['mid']) for d in materials if d['kind'] == 'answer' and d.get('qid') == d['mid']}
    for key, title, qid, ans, u in record_rows:
        if key in retracted or qid not in mechs: continue
        direct[qid].add(key)
        if (key, qid) in linked: continue
        linked.add((key, qid)); dd_keys.add(key)
        A(key, title)['mids'].add(qid)
        q = ans.get('quote')
        materials.append({'uid': f"answer:R-{key}-{qid}:{qid}", 'id': f"R-{key}-{qid}", 'kind': 'answer', 'mid': qid, 'article': key, 'title': title, 'role': '实例',
                          'why': u.get('why'), 'qid': qid, 'question': u.get('text') or mechs[qid].get('question'), 'text': ans.get('text'),
                          'alternative': ans.get('alternative'), 'reversal': ans.get('reversal'), 'quote': (q or {}).get('quote') if isinstance(q, dict) else q,
                          'label': LABEL_RECORD, 'verified': False, 'origin': RECORD_ORIGIN, 'marker': 'AI_INTERPRETATION'})
    materials.sort(key=lambda d: (d['mid'], d['kind'], d['id']))

    relations = [{'a': r['a'], 'b': r['b'], 'type': r['type'], 'why': r.get('why'), 'check_why': r['check'].get('why'), 'verdict': r['check']['verdict'],
                  'label': LABEL_VERIFIED, 'run': run} for r in rels]

    # questions
    questions = []
    for mid in sorted(mechs):
        m = mechs[mid]
        mats = [d for d in materials if d['mid'] == mid]
        answers = sum(d['kind'] == 'answer' and d['role'] == '实例' for d in mats)
        dd_arts = len(identities(root, direct[mid]))
        read_arts = len(identities(root, (d['article'] for d in mats if d['article'] in dd_keys)))
        counter = any(d['role'] == '反例' for d in mats)
        crit = {'relation': any(mid in (r['a'], r['b']) for r in relations),
                'solution_or_counterexample': counter or any(d['kind'] in ('solution', 'framework') for d in mats),
                'deep_dive': dd_arts >= MIN_ANSWERS, 'deep_dive_articles': dd_arts, 'read_source_articles': read_arts, 'answers_count': answers, 'directions': None}
        npts = sum(d['kind'] == 'point' for d in mats); nlinks = len(mats) - npts
        # A pointer to the original reading, not an integrated graph link or a qualification vote.
        verified_solutions = {(d['article'], d.get('text')) for d in mats if d['kind'] == 'solution'}
        previews = [r for r in record_solutions if r['qid'] == mid and r['article'] not in retracted
                    and (r['article'], r['text']) not in verified_solutions]
        questions.append({'mid': mid, 'record_solutions': previews, 'name': names.get(mid) or (m.get('question') or '')[:SHORT_NAME_FALLBACK], 'question': m.get('question'), 'sentence': m.get('sentence'),
                          'predicts': m.get('predicts'), 'distinguishing': m.get('distinguishing'), 'type': m.get('type') or types.get(mid), 'kind': m.get('kind'),
                          'qualification_works': len(identities(root, (x['key'] for x in m['members']))),
                          'qualified': bool(m.get('qualified')), 'status': question_status(bool(m.get('qualified')), crit), 'criteria': crit,
                          'points': npts, 'links': nlinks, 'total': npts + nlinks, 'marker': 'AI_INTERPRETATION'})

    # articles
    meta = _metadata(root, art)
    known = {}
    for k, v in meta.items():
        p = _account_prefix(k)
        if v and v['publisher'] and p: known.setdefault(p, set()).add(v['publisher'])
    by_prefix = {p: next(iter(s)) for p, s in known.items() if len(s) == 1}
    articles = []
    for k, a in art.items():
        v, pub, basis = meta.get(k), None, None
        if v and v['publisher']: pub, basis = v['publisher'], 'library'
        elif _account_prefix(k) in by_prefix: pub, basis = by_prefix[_account_prefix(k)], 'same account id'
        kind = (v or {}).get('kind') or ('podcast' if k.startswith('Xiaoyuzhou') else 'article')
        mids = sorted(a['mids'])
        articles.append({'key': k, 'work_key':work_key(root,k), 'title': (v or {}).get('title') or a['title'] or '（标题未记录）', 'publisher': pub, 'publisher_basis': basis, 'kind': kind,
                         'mids': mids, 'bridge': len(mids) >= 2})
    articles.sort(key=lambda a: (a['title'], a['key']))

    shared = []
    pair = {}
    works = {}
    for a in articles:
        if a['work_key']:
            w = works.setdefault(a['work_key'], {'keys':[], 'mids':set(), 'kind':a['kind']})
            w['keys'].append(a['key']); w['mids'].update(a['mids'])
    # Chapter/capture nodes stay distinct navigation targets, but a bridge is one work.
    for a in articles:
        a['bridge'] = bool(a['work_key'] and len(works[a['work_key']]['mids']) >= 2)
    for w in works.values():
        for x, y in combinations(sorted(w['mids']),2): pair.setdefault((x,y),[]).append(w['keys'][0])
    for (x, y), ks in sorted(pair.items()): shared.append({'a': x, 'b': y, 'count': len(ks), 'articles': ks})

    # Keep historical question material, but count source points only when the current card displays them.
    member_pids = {x['pid'] for m in n['mechanisms'] for x in m['members']}
    keep = cards.net_sids(root)
    visible = {key: cards.visible_points(card, keep) for card in stored_cards
               if (key := card.get('key')) and key not in retracted}
    in_net = {(m['article'], m.get('sid')) for m in materials if m['kind'] == 'point'}
    pool_entries = {(e.get('key'), e.get('sid')) for pid, e in n['pool_pids'].items()
                    if pid not in member_pids and e.get('key') not in retracted}
    shown = {(key, pt.get('sid')) for key, points in visible.items() for pt in points}
    pooled = (pool_entries & shown) - in_net
    # The directory also retains legacy loose points that have no source card at all.
    tiers = _tiers(root, stored_cards)
    legacy = [(pid, e) for pid, e in n['pool_pids'].items() if pid not in member_pids and e.get('key') not in visible
              and e.get('key') not in retracted and tiers.get(e.get('sid')) != '不要']
    pool = len(pooled) + len(legacy)
    # Collapse repeated pool rows exactly as the directory does; if one is still eligible, the point is too.
    state_priority = {'eligible': 0, 'exhausted': 1, 'retired': 2}
    pool_states = {}
    pool_reps = {}
    for pid, entry in n['pool_pids'].items():
        pair = (entry.get('key'), entry.get('sid'))
        if pid not in member_pids and pair in pooled:
            state = net.retry_state(entry)
            if pair not in pool_states or state_priority[state] < state_priority[pool_states[pair]]:
                pool_states[pair] = state
                pool_reps[pair] = entry
    states = list(pool_states.values()) + [net.retry_state(e) for _, e in legacy]
    pool_retry = {state: states.count(state) for state in state_priority}

    pool_keys = {k for k, _ in pooled if k} | {e.get('key') for _, e in legacy if e.get('key')}
    pool_meta = _metadata(root, pool_keys - set(meta)) if pool_keys - set(meta) else {}
    all_meta = {**meta, **pool_meta}
    card_titles = {card.get('key'): card.get('title') for card in stored_cards if card.get('key') and card.get('title')}
    card_pts_by_pair = {(key, pt.get('sid')): pt for key, pts in visible.items() for pt in pts if pt.get('sid')}
    pool_points = []
    for key, sid in sorted(pooled, key=lambda x: (x[0] or '', x[1] or '')):
        pt = card_pts_by_pair.get((key, sid)) or {}
        entry = pool_reps.get((key, sid)) or {}
        m = all_meta.get(key) or {}
        pool_points.append({
            'key': key,
            'sid': sid,
            'text': (pt.get('this_source') or pt.get('text') or entry.get('text') or '').strip(),
            'title': m.get('title') or card_titles.get(key) or entry.get('title') or '（标题未记录）',
            'publisher': m.get('publisher'),
            'retry_state': pool_states[(key, sid)],
            'quote': pt.get('quote') or entry.get('quote') or None,
            'paragraph_id': pt.get('paragraph_id') or None,
        })
    for pid, entry in sorted(legacy, key=lambda item: (item[1].get('key') or '', item[0])):
        key = entry.get('key')
        m = all_meta.get(key) or {}
        pool_points.append({
            'key': key,
            'sid': entry.get('sid'),
            'text': (entry.get('text') or '').strip(),
            'title': m.get('title') or card_titles.get(key) or entry.get('title') or '（标题未记录）',
            'publisher': m.get('publisher'),
            'retry_state': net.retry_state(entry),
            'quote': entry.get('quote') or None,
            'paragraph_id': None,
        })

    by_source = {}
    def S(key):
        return by_source.setdefault(key, {'points': 0, 'pool': 0, 'in_net': 0, 'waiting': 0,
                                         'pool_sids': [], 'mids': [], 'bridge': False, 'answers': 0})
    for key, points in visible.items():
        b = S(key)
        b['points'] = len(points)
        b['pool_sids'] = [pt['sid'] for pt in points if (key, pt.get('sid')) in pooled and pt.get('sid')]
        stopped = {sid: pool_states[(key, sid)] for sid in b['pool_sids'] if pool_states[(key, sid)] != 'eligible'}
        if stopped: b['pool_stopped'] = stopped
        b['pool'] = sum((key, pt.get('sid')) in pooled for pt in points)
        b['in_net'] = sum((key, pt.get('sid')) in in_net for pt in points)
        b['waiting'] = b['points'] - b['in_net'] - b['pool']
    for a in articles:
        b = S(a['key'])
        b.update(mids=a['mids'], bridge=a['bridge'])
    for material in materials:
        if material['kind'] != 'point':
            S(material['article'])['answers'] += 1

    by_kind = {k: sum(d['kind'] == k for d in materials) for k in ('point', 'answer', 'solution', 'framework')}
    return {'marker': 'AI_INTERPRETATION', 'questions': questions, 'articles': articles, 'materials': materials, 'relations': relations, 'shared': shared,
            'pool_unattached': pool, 'pool_points': pool_points, 'pool_retry': pool_retry, 'by_source': by_source,
            'counts': {'questions': len(questions), 'status': {s: sum(q['status'] == s for q in questions) for s in ('core', 'established', 'candidate')},
                       'articles': len(works), 'articles_by_kind': {k: sum(w['kind'] == k for w in works.values()) for k in sorted({w['kind'] for w in works.values()})},
                       'bridges': sum(len(w['mids']) >= 2 for w in works.values()), 'materials': by_kind, 'relations': len(relations)},
            'meta': {'retracted_sources': sorted(retracted), 'net_updated_at': n.get('updated_at'), 'integrate': {'file': integ_name, 'run': run, 'model': integ.get('model'), 'at': integ.get('at')},
                     'sources': ['youdianyisi/net.json', 'youdianyisi/cards', 'youdianyisi/integrate/' + (integ_name or '(none)'), 'youdianyisi/short_names.json', 'imports'],
                     'verified_only': False, 'unverified': 'answers from reading-records (label ' + LABEL_RECORD + ')', 'direction_criterion': 'not computed: sources carry no research-direction labels', 'generated_at': st.stamp()}}
