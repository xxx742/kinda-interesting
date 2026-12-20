"""有点意思 · 读透 → 网 (decision 12-07, option B): an episode enters the net when the user's 读透 of its transcript finishes.

12-09: the single-pass contracts are 'podcast-v4' and 'podcast-v5' (v5 = the 12-09 读透 that also answers the 网's questions).
12-07 r6: an episode read with the single-pass method (record contract 'podcast-v4' / 'podcast-v5') already has its card, made by that same read. For it the hook runs the
attach step only (net.attach, ledger source dutou:attach, counted by the daily cap): no cards call. A v4 card whose tier check did not finish goes the old way
(cards.generate re-checks it, then attach). Everything else below is unchanged.

Points (cards) used to be made only for the day's picks, and an episode has no transcript until the user asks for one, so no episode ever reached the net.
Now: when a reading record of a transcribed EPISODE is finished (also a regenerate; an error is not), the same card + attach step runs for that one key,
in a background thread, after the reply. Articles are untouched. No other path transcribes or calls a model.

- ledger sources `dutou:cards` / `dutou:attach` (both in youdianyisi_store.CAP_PREFIXES, so the daily cap counts them);
- a step that ends PENDING (cap / unfinished) or FAILED keeps its key in private-data/youdianyisi/dutou-pending.json; the next Update my brief
  (refresh.py _youdianyisi_step) adds those keys to the picks and `settle` removes them once their cards exist. Nothing retries outside that;
- the outcome is a sidecar youdianyisi/dutou-status.json {key: {state, reason, points, attached, at}}, state RUNNING | DONE | PENDING | FAILED,
  served read-only (reading-record view, /api/youdianyisi/cards).

CLI (not run by the app): python youdianyisi_dutou.py --data-root private-data [--dry-run]  backfills episodes that already have a finished 读透 record.
"""
from paths import DATA_ROOT
import sys, threading
from pathlib import Path

import youdianyisi_store as st
import youdianyisi_cards as cards
import youdianyisi_net as net
import youdianyisi_service as ys
import reading_record_live as L

SOURCES = ('dutou:cards', 'dutou:attach')
_LOCK, _FLIGHT = threading.Lock(), set()  # one step at a time; one in flight per key


def pending_path(root): return st.path(root, 'dutou-pending.json')
def status_path(root): return st.path(root, 'dutou-status.json')


def pending_keys(root):
    v = st.read_json(pending_path(root), {}) or {}
    return [k for k in dict.fromkeys(v.get('keys') or []) if isinstance(k, str)]


def _save_pending(root, keys):
    keys = list(dict.fromkeys(keys))
    if keys: st.write_json(pending_path(root), {'keys': keys, 'updated_at': st.stamp()})
    elif pending_path(root).is_file(): pending_path(root).unlink()


def statuses(root): return st.read_json(status_path(root), {}) or {}
def status_for(root, key): return statuses(root).get(key)


def _set_status(root, key, **v):
    s = statuses(root)
    s[key] = {**v, 'at': st.stamp()}
    st.write_json(status_path(root), s)


def snapshot(root, key, *, include_hidden=False):
    """Current points and effective edges. A before-image also remembers hidden old points, to avoid claiming their reappearance as new."""
    n = net.load(root)
    pool = n.get('pool_pids', {})
    edges = {(m['mid'], x['pid']) for m in n['mechanisms'] for x in m['members'] if x['key'] == key}
    keep = {pool.get(pid, {}).get('sid') for _, pid in edges} - {None}
    card = st.read_json(cards.card_path(root, key)) or {}
    points = {(p.get('sid'), p.get('paragraph_id'), p.get('quote'), p.get('this_source'))
              for p in (card.get('points', []) if include_hidden else cards.visible_points(card, keep))}
    return points, edges


def counts(root, key):
    points, edges = snapshot(root, key)
    return {'points': len(points), 'attached': len(edges)}


def receipt(root, key, before, event, result=None):
    points, edges = snapshot(root, key)
    out = {'points': len(points), 'attached': len(edges), 'event': event,
           'record_at': (st.read_json(L.record_path(root, key)) or {}).get('generated_at')}
    if before is not None:
        old_points, old_edges = before
        # Only credit new edges that this specific hook/update actually reported adding.
        added = {(a.get('mid'), a.get('pid')) for a in ((result or {}).get('attach') or {}).get('added') or []}
        new_edges = (edges - old_edges) & added
        out.update(new_points=len(points - old_points), reused_points=len(points & old_points),
                   new_attached=len(new_edges), reused_attached=len(edges & old_edges))
    return out


def eligible(root, item):
    """An episode with a valid adopted transcript, or an article (not a book), with a finished (non-batch) reading record of this key."""
    if not item: return False
    kind = item.get('kind')
    if kind == 'book': return False
    if kind == 'episode' and not ((item.get('_transcript_status') or {}).get('valid') and (item.get('transcript') or {}).get('segments')):
        return False
    r = st.read_json(L.record_path(root, item['_key']))
    return bool(r) and r.get('key') == item['_key'] and not r.get('batch')


SINGLE_PASS = ('podcast-v4', 'podcast-v5', 'book-chapter-v1')   # records whose own read made the card; the hook only attaches for them


def is_single_pass(root, key):
    r = st.read_json(L.record_path(root, key))
    return bool(r) and r.get('contract') in SINGLE_PASS


is_v4 = is_single_pass   # the old name (12-07 r6)


def attach_only(root, key, call=None, cap=None):
    """The step for a single-pass (podcast-v4 / v5) episode whose card exists and is checked: net.attach for the cards that are not in the net yet. Same result shape as
    ys.refresh_step. Never raises."""
    r = {'state': 'DONE', 'reason': '', 'cards': {'done': 0, 'pending': 0, 'existing': 1, 'skipped': 1}, 'attach': None}
    try:
        s = st.settings(root)
        if not s['cards_enabled']: return {**r, 'state': 'DISABLED', 'label': ys.label({**r, 'state': 'DISABLED'})}
        limit = s['daily_token_cap'] if cap is None else cap
        if st.today_spend(root) >= limit: r.update(state='PENDING', reason='cap')
        else:
            a = net.attach_batched(root, call=call, cap=cap, source=SOURCES[1])
            r['attach'] = a
            if a['status'] == 'FAILED': r.update(state='FAILED', reason='挂接：' + a['reason'])
            elif a['status'] == 'PENDING': r.update(state='PENDING', reason=a['reason'])
    except Exception as ex:
        r.update(state='FAILED', reason=type(ex).__name__ + ': ' + str(ex)[:100])
    r['label'] = ys.label(r)
    return r


def dutou_step(root, key, loader, call=None, cap=None, *, before_single_pass_points=None):
    """Cards + attach for one 读透 episode (a single-pass podcast episode with a checked card: attach only). Never raises. Returns the step result plus the stored outcome."""
    with _LOCK:
        before = snapshot(root, key, include_hidden=True)
        if before_single_pass_points is not None and is_single_pass(root, key):
            before = (before_single_pass_points, before[1])  # the episode read wrote its card before this hook
        card = st.read_json(cards.card_path(root, key))
        if is_single_pass(root, key) and card and card.get('checked', True): r = attach_only(root, key, call=call, cap=cap)
        else: r = ys.refresh_step(root, [key], loader, call=call, cap=cap, sources=SOURCES)
        try: return {**r, 'outcome': _record(root, key, r, before)}
        except Exception as ex:
            return {**r, 'outcome': {'state': 'FAILED', 'reason': type(ex).__name__}}


def _record(root, key, r, before):
    state = r['state']
    have = cards.cards_for(root, key) is not None
    if state == 'DONE' and have: out = {'state': 'DONE', 'reason': ''}
    elif state == 'DONE' or state == 'SKIPPED': out = {'state': 'FAILED', 'reason': 'no_card', 'points': 0, 'attached': 0}  # no card made (too short / unreadable): a retry cannot help, so it is not kept pending
    elif state == 'DISABLED': out = {'state': 'PENDING', 'reason': 'disabled', 'points': 0, 'attached': 0}
    else: out = {'state': state, 'reason': r.get('reason') or ''}
    out.update(receipt(root, key, before, 'reading', r))
    if out['state'] == 'DONE': _save_pending(root, [k for k in pending_keys(root) if k != key])
    elif out['state'] in ('PENDING', 'FAILED') and out['reason'] not in ('disabled', 'no_card'): _save_pending(root, pending_keys(root) + [key])
    _set_status(root, key, **out)
    return out


def maybe_start(root, item, loader, call=None, wait=False, *, before_single_pass_points=None):
    """The hook after a finished 读透. Returns False (nothing started) unless the item is eligible and not already in flight.
    The status is RUNNING before the thread starts, so the Reader can say so at once."""
    try:
        if not eligible(root, item): return False
        key = item['_key']
        with _LOCK:
            if key in _FLIGHT or key in __import__('source_retraction').keys(root): return False
            _FLIGHT.add(key)
        _set_status(root, key, state='RUNNING', reason='', points=0, attached=0)
    except Exception: return False

    def work():
        try: dutou_step(root, key, loader, call=call, before_single_pass_points=before_single_pass_points)
        except Exception as ex: _set_status(root, key, state='FAILED', reason=type(ex).__name__, points=0, attached=0)
        finally:
            with _LOCK: _FLIGHT.discard(key)
    t = threading.Thread(target=work, daemon=True)
    t.start()
    if wait: t.join()
    return True


def settle(root, keys=None, *, before=None, result=None):
    """After an Update my brief step: keys whose cards now exist leave the pending list and read DONE."""
    keys = pending_keys(root) if keys is None else keys
    left = pending_keys(root)
    for k in keys:
        if k in left and cards.cards_for(root, k) is not None:
            left.remove(k)
            _set_status(root, k, state='DONE', reason='', **receipt(root, k, (before or {}).get(k), 'followup_refresh', result))
    _save_pending(root, left)
    return left


def public(root, key, *, record_at=None):
    """Legacy records have no baseline; do not invent a zero delta or reuse a different reading's result."""
    if key in __import__('source_retraction').keys(root): return None
    v = status_for(root, key)
    if not v or (record_at and v.get('record_at') and record_at != v['record_at']): return None
    fields = ('state', 'reason', 'points', 'attached', 'at', 'record_at', 'event',
              'new_points', 'new_attached', 'reused_points', 'reused_attached')
    out = {k: v[k] for k in fields if k in v}
    if v.get('state') == 'DONE' and 'new_points' not in v:
        # Legacy totals might themselves refer to a since-removed edge; label the *current* inventory.
        out.update(counts(root, key), delta_known=False)
    else:
        out['delta_known'] = 'new_points' in v
    return out


# ---------- one-shot backfill ----------

def standalone_loader(root, key):
    """Library item without a Store (a running server holds the data-root lock): the import file plus the transcript status the Reader would show."""
    from transcript_evidence import has_full_transcript
    item = st.load_item(root, key)
    item['_transcript_status'] = {'valid': bool(has_full_transcript(item))}
    return item


def backfill(root, loader=None, call=None, dry_run=True, out=print):
    """Episodes with a finished 读透 record and a valid transcript but no card yet. dry_run lists them and makes no model call."""
    loader = loader or standalone_loader
    todo, skipped = [], []
    for key in sorted(L.records(root)):
        if L.records(root)[key].get('batch'): continue
        try: item = loader(root, key)
        except Exception as ex: skipped.append((key, str(ex)[:60])); continue
        if item.get('kind') != 'episode': continue
        if not eligible(root, item): skipped.append((key, 'no valid transcript')); continue
        have = cards.cards_for(root, key, visible_only=False)
        if have is not None and not (is_single_pass(root, key) and counts(root, key)['points'] and not counts(root, key)['attached'] and (status_for(root, key) or {}).get('state') != 'DONE'):
            skipped.append((key, 'has card')); continue  # a single-pass (v4 / v5) episode with visible points and nothing attached yet is still to do
        todo.append((key, item.get('title') or key))
    out(f"{'DRY RUN (no model call)' if dry_run else 'RUN'}: {len(todo)} episode(s) to process, {len(skipped)} skipped")
    for k, t in todo: out(f'  would process  {k}  {t}')
    for k, why in skipped: out(f'  skip           {k}  ({why})')
    res = {}
    if not dry_run:
        for k, _ in todo:
            res[k] = dutou_step(root, k, loader, call=call)['outcome']
            out(f"  {k}: {res[k]['state']} points={res[k]['points']} attached={res[k]['attached']}")
    return {'todo': [k for k, _ in todo], 'skipped': skipped, 'results': res}


def article_dry_run(root, loader=None, out=print):
    """Read-only summary of finished (non-batch) article reading records: which have no card yet, and which answers match net questions."""
    loader = loader or standalone_loader
    n = net.load(root)
    mechs = {m['mid']: m for m in n.get('mechanisms') or []}
    no_card, with_card = [], []
    recs = L.records(root)
    for key in sorted(recs):
        rec = recs[key]
        if rec.get('batch'): continue
        try: item = loader(root, key)
        except Exception: continue
        if item.get('kind') in ('episode', 'book'): continue
        have = cards.cards_for(root, key, visible_only=False)
        nodes = [u for u in (rec.get('up') or []) + (rec.get('down') or []) if isinstance(u, dict)]
        matched = [u['qid'] for u in nodes if u.get('qid') in mechs and not (isinstance(u.get('verified'), dict) and u['verified'].get('answers') is not True)]
        rejected = [u['qid'] for u in nodes if u.get('qid') in mechs and isinstance(u.get('verified'), dict) and u['verified'].get('answers') is False]
        info = {'key': key, 'title': item.get('title') or rec.get('title') or key,
                'questions': len(nodes), 'matched_mids': matched, 'rejected_mids': rejected}
        if have is None: no_card.append(info)
        else: with_card.append({**info, **counts(root, key)})
    out(f"DRY RUN (articles, no model call): {len(no_card)} article(s) without card, {len(with_card)} with card")
    for a in no_card:
        out(f"  no_card    {a['key']}  {a['title']}  (questions={a['questions']}, net_matched={a['matched_mids'] or []})")
    for a in with_card:
        out(f"  with_card  {a['key']}  {a['title']}  (points={a['points']}, attached={a['attached']}, questions={a['questions']}, net_matched={a['matched_mids'] or []})")
    return {'no_card': no_card, 'with_card': with_card}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='Backfill points + net attach for episodes (and dry-run articles) with a finished 读透 record.')
    ap.add_argument('--data-root', default=str(DATA_ROOT))
    ap.add_argument('--dry-run', action='store_true', help='list the keys only; no model call')
    a = ap.parse_args(argv)
    backfill(a.data_root, dry_run=a.dry_run)
    if a.dry_run:
        article_dry_run(a.data_root)


if __name__ == '__main__': main(sys.argv[1:])
