#!/usr/bin/env python3
"""One-time, idempotent import of the 11-30..12-03 research results into the 有点意思 data folder (0 Token, no model call).

Cards: docs/nov30 h1, h2, n3/a (with their result files for tier / supported) -> youdianyisi/cards/<safe_key>.json, supported points only,
tier kept, origin RESEARCH_IMPORT. H1 had no tier scale: its check's `interesting` + `supported` map to 有意思; `supported` alone to 不要.
Net: n3/merge.json + n3/net.json (members with ok=true only; support grade kept) -> youdianyisi/net.json, origin RESEARCH_IMPORT.
Existing GENERATED cards are never overwritten; an existing net.json is never touched (attach may have grown it).
Output carries no run-time stamps, so a second run writes identical files.
usage: python youdianyisi_import.py <data root> [--research <docs/nov30>]
"""
from paths import ARCHIVE_ROOT, REPO_ROOT
import json, sys
from pathlib import Path

import reading_record_live as L
import youdianyisi_store as st
import youdianyisi_cards as cards

_HERE = REPO_ROOT
DEFAULT_RESEARCH = next((p for p in (ARCHIVE_ROOT / 'nov30', _HERE.parents[1] / 'content-intelligence' / 'docs' / 'nov30') if (p / 'h2' / 'result.json').is_file()),
                        ARCHIVE_ROOT / 'nov30')
RUN_DAY = {'h1': '2026-12-02', 'h2': '2026-12-02', 'n3a': '2026-12-03'}
NET_DAY = '2026-12-03'


def _published(root, key):
    try: return (st.load_item(root, key).get('source') or {}).get('published_at') or ''
    except Exception: return ''


def _tier_h1(chk):
    if not chk.get('supported'): return None
    return '有意思' if chk.get('interesting') else '不要'


def _import_run(root, run, base):
    """Returns (written, kept points, sources). Rows pair 1:1 with the raw result file's points (same order, as the research scripts do)."""
    rows = json.loads((base / 'result.json').read_text())['rows']
    n_files = n_points = 0
    for r in rows:
        f = base / f"{L.safe_key(r['key'])}.json"
        if not f.is_file(): continue
        raw = json.loads(f.read_text())
        pts = []
        for x, y in zip(r['items'], raw['points']):
            if run == 'h1':
                tier, supported = _tier_h1(x.get('check') or {}), bool((x.get('check') or {}).get('supported'))
                why = (x.get('check') or {}).get('why') or ''
            else:
                tier, supported, why = x.get('tier'), bool(x.get('supported')), x.get('why') or ''
            if not supported or tier is None: continue
            pts.append({'sid': '', 'kind': y['kind'], 'this_source': y['this_source'], 'basis': y['basis'], 'basis_kind': y['basis_kind'],
                        'paragraph_id': y.get('pid') or (y['paragraph_id'].split('-', 1)[1] if '-' in y['paragraph_id'] else y['paragraph_id']),
                        'quote': y['quote'], 'paragraph': y['paragraph'], 'support': y.get('support') or {}, 'tier': tier, 'supported': True, 'why': why})
        if not pts: continue
        sk = st.safe_key(raw['key'])
        for j, p in enumerate(pts, 1): p['sid'] = f'{sk}-{j}'
        existing = st.read_json(cards.card_path(root, raw['key']))
        if existing and existing.get('origin') != 'RESEARCH_IMPORT': continue  # a generated card is never overwritten
        published = _published(root, raw['key'])
        card = {'marker': 'AI_INTERPRETATION', 'origin': 'RESEARCH_IMPORT', 'research_run': run, 'key': raw['key'], 'title': raw['title'], 'revision': None,
                'model': raw.get('model'), 'generated_at': RUN_DAY[run], 'day': published[:10] or r.get('day') or RUN_DAY[run], 'published_at': published or r.get('day') or '',
                'checked': True, 'points': pts, 'quote_dropped': len(raw.get('quote_dropped') or []), 'none_reason': ''}
        if existing and existing.get('research_run') != run:  # the same source in two runs: keep the first imported, deterministic by run order
            continue
        st.write_json(cards.card_path(root, raw['key']), card)
        n_files += 1; n_points += len(pts)
    return n_files, n_points


def import_cards(root, research=DEFAULT_RESEARCH):
    research = Path(research)
    out = {}
    for run, base in (('h1', research / 'h1'), ('h2', research / 'h2'), ('n3a', research / 'n3' / 'a')):
        out[run] = _import_run(root, run, base)
    return out


from youdianyisi_net import qualify


def import_net(root, research=DEFAULT_RESEARCH):
    """N3's net (merge.json pool + net.json verified members) -> net.json. Returns a status dict; leaves an existing net.json alone."""
    dst = st.path(root, 'net.json')
    if dst.is_file(): return {'status': 'exists'}
    research = Path(research)
    merge = json.loads((research / 'n3' / 'merge.json').read_text())
    net = json.loads((research / 'n3' / 'net.json').read_text())
    domains = {x['pid']: x['domain'] for x in merge['domains']}
    # pool pid -> card sid, by (source, normalised quote)
    sid_of = {}
    for f in sorted(st.path(root, 'cards').glob('*.json')):
        c = st.read_json(f)
        for p in c['points']: sid_of[(c['key'], ''.join(p['quote'].split()))] = p['sid']
    member_pids = {x['pid'] for r in net['rows'] for x in r['members'] if x['ok']}
    pool_pids = {}
    for pid, v in merge['pool'].items():
        sid = sid_of.get((v['key'], ''.join(v['quote'].split())))
        e = {'key': v['key'], 'sid': sid, 'member': pid in member_pids, 'title': v['title'], 'text': v['text'], 'basis': v['basis'], 'quote': v['quote'],
             'domain': domains.get(pid), 'origin': 'RESEARCH_IMPORT'}
        if not sid: e.update(paragraph=v['paragraph'], support=v.get('support') or {})
        pool_pids[pid] = e
    mechs = []
    for r in net['rows']:
        members = [{'pid': x['pid'], 'key': x['key'], 'title': x['title'], 'domain': x['domain'], 'role': x['role'], 'condition': x['condition'], 'text': x['text'],
                    'quote': x['quote'], 'support_grade': x['support'], 'added_at': None, 'origin': 'RESEARCH_IMPORT'} for x in r['members'] if x['ok']]
        m = {'mid': r['mid'], 'sentence': r['sentence'], 'question': r['question'], 'predicts': r['predicts'], 'distinguishing': r['distinguishing'],
             'kind': r['kind'], 'specific': bool(r['specific']), 'members': members, 'origin': 'RESEARCH_IMPORT'}
        m['qualified'] = qualify(m, root)
        mechs.append(m)
    st.write_json(dst, {'marker': 'AI_INTERPRETATION', 'version': 1, 'updated_at': NET_DAY, 'mechanisms': mechs, 'pool_pids': pool_pids})
    return {'status': 'imported', 'mechanisms': len(mechs), 'qualified': sum(m['qualified'] for m in mechs),
            'qualified_people': sum(m['qualified'] and m['kind'] == '人与激励' for m in mechs), 'members': sum(len(m['members']) for m in mechs),
            'pool': len(pool_pids), 'pool_without_card': sum(1 for e in pool_pids.values() if not e['sid'])}


def run(root, research=DEFAULT_RESEARCH):
    c = import_cards(root, research)
    n = import_net(root, research)  # after cards: it maps pool pids to card sids
    idx = cards.rebuild_index(root)  # after net: the people flag reads it
    return {'cards': c, 'net': n, 'index_rows': len(idx)}


if __name__ == '__main__':
    args = sys.argv[1:]
    research = DEFAULT_RESEARCH
    if '--research' in args: i = args.index('--research'); research = Path(args[i + 1]); del args[i:i + 2]
    if len(args) != 1: sys.exit(__doc__)
    print(json.dumps(run(Path(args[0]), research), ensure_ascii=False, indent=1))
