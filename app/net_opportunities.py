"""One opportunity = one completed run explicitly rejecting a point. Silence is not a verdict."""
from collections import Counter


def declined(audit):
    result = audit.get('result') or {}
    if result.get('status') != 'DONE': return set()
    offered = set(audit.get('offered_pool') or ()) | set(audit.get('new_points') or {})
    props = {(mid, x.get('pid')) for mid, xs in (audit.get('proposals') or {}).items() for x in xs}
    added = {x.get('pid') for x in result.get('added', [])}
    check = audit.get('check')
    if not isinstance(check, dict): return set()
    neg = set()
    for x in check.get('members', []):
        mid, pid = x.get('mid'), x.get('pid')
        # Don't charge rejected-by-user edges or missing / hallucinated / malformed verdicts.
        if (mid,pid) not in props or pid not in offered: continue
        if x.get('support') == '不成立' or x.get('fits') is False: neg.add((mid,pid))
    user_no = {(r.get('mid'), r.get('pid')) for r in result.get('rejected', []) if r.get('why') == '用户拿掉过这条连接'}
    return {pid for _,pid in neg-user_no} - added


def reconstruct(pool, archives, ceiling=3):
    """Only refund documented uncharged offers. Unexplained historical debt remains; no retroactive charging.
    Include positive evidence on the original new-point presentation, which the previous rule did not charge.
    """
    opportunities, old_offers = Counter(), Counter()
    for a in archives:
        res = a.get('result') or {}
        if res.get('status') != 'DONE' or a.get('test_fixture'): continue
        added = {x.get('pid') for x in res.get('added', [])}
        for pid in set(a.get('offered_pool') or []) - added: old_offers[pid] += 1
        opportunities.update(declined(a))
    changes, unknown = {}, {}
    for pid, row in pool.items():
        old = row.get('tries', 0)
        if row.get('retired') or row.get('member') or old < ceiling: continue
        unaccounted = max(0, old-old_offers[pid])
        if unaccounted: unknown[pid] = unaccounted
        new = min(old, opportunities[pid] + unaccounted)
        if new != old: changes[pid] = {'from': old, 'to': new, 'decisions':opportunities[pid], 'unexplained':unaccounted}
    return changes, unknown
