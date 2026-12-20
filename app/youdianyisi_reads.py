"""有点意思 · 网: the read-only 速览 / 为何值得读 text behind GET /api/youdianyisi/net-reads (12-11 W1, "在问题里看一篇").

Never calls a model, never writes. It only re-reads what the library already stored for each source of the net:
- quick  = the source's current 速览 (`_quick`, which is the Reader quick when one exists): only when it is SUCCESS, has text and is not stale
           (`_quick_source_stale`: it was written for an older capture of the article). Otherwise ''. Nothing is generated to fill a gap.
- reason = the one-sentence reason the screening step wrote for this source: the current quick's `reason`, else the screening preview's `reason`.
           Only records the daily brief itself wrote count (`method_version` starts with 'daily-brief-'); the generic wording `lean_editorial.assess`
           falls back to for items nobody screened ("现有证据不足……", "常规工具发布……") is NOT a reason and is never returned. '' when there is none (books).
The library view (`/api/state?view=library`) already carries `_quick`, `_preview`, `_reader_quick` and `_quick_source_stale`, but drops `_screening`
(computed only for the full state), so this small endpoint exists instead of enlarging every library row.
"""


def _text(value):
    return value.strip() if isinstance(value, str) and value.strip() else ''


def _written_by_brief(rec):
    return isinstance(rec, dict) and rec.get('status') == 'SUCCESS' and str(rec.get('method_version') or '').startswith('daily-brief-')


def read_for(item):
    """{'quick': str, 'reason': str} for one item as add_context produced it."""
    q = item.get('_quick') if isinstance(item.get('_quick'), dict) else {}
    stale = bool(item.get('_quick_source_stale'))
    quick = _text(q.get('quick_insight')) if q.get('status') == 'SUCCESS' and not stale else ''
    reason = ''
    if not stale and _written_by_brief(q):
        reason = _text(q.get('reason'))
    if not reason and _written_by_brief(item.get('_preview')):
        reason = _text(item['_preview'].get('reason'))
    return {'quick': quick, 'reason': reason}


def net_reads(items, keys=None):
    """{key: {'quick','reason'}} for every item (restricted to `keys` when given). An item with neither is still listed so the page can tell
    "nothing stored" from "not loaded yet"."""
    wanted = None if keys is None else set(keys)
    return {i['_key']: read_for(i) for i in items if wanted is None or i['_key'] in wanted}
