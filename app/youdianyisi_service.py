"""有点意思 wiring: the refresh hook (cards + attach), the 问题深入 background job, and the settings payload.

Nothing here runs on page open or on a timer. Model calls happen only (a) inside one user-initiated "Update my brief" job, after the picks are
final (`refresh_step`), and (b) after an explicit click (`start_deep`). `refresh_step` never raises and never retries.
The hook is switched on by PERSONAL_INSIGHT_YOUDIANYISI=1 (set by scripts/dev-run.sh), so other servers on the same code never call a model through it.
"""
import os, re, threading

import youdianyisi_store as st
import youdianyisi_cards as cards
import youdianyisi_net as net
import youdianyisi_deep as deep

DEEP_PREFIX = 'question-deep:'


def hook_enabled(): return os.environ.get('PERSONAL_INSIGHT_YOUDIANYISI') == '1'


def label(r):
    """One line for the refresh status UI."""
    s, c = r.get('state'), r.get('cards') or {}
    if s == 'DISABLED': return '有点意思卡片：已关闭'
    if s == 'FAILED':
        reason = (r.get('reason') or '').replace('check model_error: ', '核验：', 1).replace('model_error: ', '', 1)
        return '有点意思卡片：失败 · ' + reason[:60]
    if s == 'SKIPPED': return '有点意思卡片：没有可处理的精选'
    base = f"有点意思卡片：完成 {c.get('done', 0)} 篇" + (f"（已有 {c['existing']} 篇）" if c.get('existing') else '')
    if s == 'PENDING': base += f"；待办 {c.get('pending', 0)} 篇" if c.get('pending') else '；挂接待办'
    a = r.get('attach') or {}
    if a.get('status') == 'DONE': base += f"；挂接 +{len(a.get('added') or [])}" + (f"，新问题 {len(a['new_mechanisms'])}" if a.get('new_mechanisms') else '')
    return base


def refresh_step(root, pick_keys, loader, call=None, cap=None, sources=('refresh:cards', 'refresh:attach'), *, preset=None):
    """Cards for the final picks, then the attach. Returns {state, reason, cards, attach, label}; state DONE | PENDING (待办: cap or unfinished) |
    DISABLED | SKIPPED | FAILED. `sources` = the ledger source names of the two steps (the 读透 hook passes dutou:*). Everything is caught: the refresh result is never broken by this step."""
    r = {'state': 'DONE', 'reason': '', 'cards': {}, 'attach': None}
    try:
        s = st.settings(root)
        if not s['cards_enabled']: r['state'] = 'DISABLED'; return {**r, 'label': label(r)}
        retracted = __import__('source_retraction').keys(root)
        keys = [key for key in dict.fromkeys(pick_keys or []) if key not in retracted]
        if not keys: r['state'] = 'SKIPPED'; return {**r, 'label': label(r)}
        limit = s['daily_token_cap'] if cap is None else cap
        if st.today_spend(root) >= limit:
            r.update(state='PENDING', reason='cap', cards={'done': 0, 'pending': len(keys), 'existing': 0}); return {**r, 'label': label(r)}
        card_options = {'model': preset.effective_model(st.stage_model(root, 'cards')),
                        'input_limit': preset.card_chars, 'max_articles': preset.card_articles} if preset else {}
        g = cards.generate(root, keys, source=sources[0], loader=loader, call=call, cap=cap, **card_options)
        deferred = [row['key'] for row in g['skipped'] if row['why'] == 'article_limit']
        r['cards'] = {'done': len(g['done']), 'pending': len(g['pending']) + len(deferred),
                      'existing': sum(x['why'] == 'exists' for x in g['skipped']), 'skipped': len(g['skipped']) - len(deferred)}
        if deferred:
            r['deferred_card_keys'] = deferred
        if g['reason'].startswith('model_error'): r.update(state='FAILED', reason=g['reason'])
        elif g['reason'] == 'cap' or g['pending'] or deferred: r.update(state='PENDING', reason=g['reason'] or 'pending')
        if r['state'] != 'FAILED':
            try:
                attach_options = {'model': preset.effective_model(st.stage_model(root, 'attach')),
                                  'listing': preset.attach_listing} if preset else {}
                a = net.attach_batched(root, call=call, cap=cap, source=sources[1], **attach_options)
                r['attach'] = a
                if a['status'] == 'FAILED': r.update(state='FAILED', reason='挂接：' + a['reason'])
                elif a['status'] == 'PENDING' and r['state'] == 'DONE': r.update(state='PENDING', reason=a['reason'])
            except Exception as ex:
                r['attach'] = {'status': 'FAILED', 'reason': type(ex).__name__}; r.update(state='FAILED', reason='挂接：' + type(ex).__name__)
    except Exception as ex:
        r.update(state='FAILED', reason=type(ex).__name__ + ': ' + str(ex)[:100])
    r['label'] = label(r)
    return r


def card_public(card):
    """A card as the UI needs it: visible points without the paragraph/support text blocks. None stays None."""
    if not card: return None
    keep = ('sid', 'kind', 'this_source', 'basis', 'basis_kind', 'paragraph_id', 'quote', 'tier', 'in_net', 'who', 'exchange')  # who / exchange: podcast-v4 points only (absent elsewhere)
    return {'marker': card.get('marker'), 'origin': card.get('origin'), 'key': card['key'], 'title': card['title'], 'day': card.get('day'),
            'points': [{k: p[k] for k in keep if k in p} for p in card.get('points', [])]}


# ---------- settings ----------

def settings_view(root):
    return {**st.settings(root), 'spend_today': st.today_spend(root), 'deep_spend_today': st.today_spend(root, (DEEP_PREFIX,)), 'day': st.today()}


def save_settings(root, payload):
    if not isinstance(payload, dict) or not payload: raise ValueError('设置无效')
    st.save_settings(root, **payload)
    return settings_view(root)


# ---------- 问题深入 background job (one in flight per mid) ----------

_JOBS, _LOCK = {}, threading.Lock()


def deep_job(mid):
    with _LOCK: return dict(_JOBS.get(mid) or {'state': 'IDLE'})


def start_deep(root, mid, call=None, wait=False):
    """Start deep.run in a thread unless one is already running for this mid. Returns the job status. Unknown mechanism -> ValueError."""
    if not any(m['mid'] == mid and m['members'] for m in net.load(root)['mechanisms']): raise ValueError('没有这个问题')
    with _LOCK:
        cur = _JOBS.get(mid)
        if cur and cur['state'] == 'RUNNING': return dict(cur)
        job = _JOBS[mid] = {'state': 'RUNNING', 'step': 'counter', 'started_at': st.stamp(), 'mid': mid}
    base = call or st.default_call

    def tracked(r, source, step, *a, **k):
        with _LOCK: job['step'] = step
        return base(r, source, step, *a, **k)

    def work():
        try: out = deep.run(root, mid, call=tracked)
        except Exception as ex: out = {'status': 'FAILED', 'reason': type(ex).__name__ + ': ' + str(ex)[:120]}
        with _LOCK: job.update(state='DONE' if out['status'] == 'DONE' else 'FAILED', error=out.get('reason', ''), failed_step=out.get('step'), finished_at=st.stamp())
    t = threading.Thread(target=work, daemon=True); t.start()
    if wait: t.join()
    return deep_job(mid)


def deep_payload(root, mid, lookup=None):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,20}', mid or ''): raise ValueError('问题编号无效')
    return {'mid': mid, 'deep': deep.view(root, mid, lookup), 'job': deep_job(mid)}
