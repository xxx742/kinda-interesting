"""Read-only publication-window view; never generates or rewrites editorial records."""
from datetime import datetime, timedelta, timezone
from editorial import revision,digest
from podcast_policy import automatic,eligibility,effective_at

WINDOW = timedelta(hours=48)
INTEREST = ('interested', 'not_interested', 'interest_reset')

def instant(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else None
    except ValueError:
        return None

def recent(value, now):
    published = instant(value)
    return published is not None and timedelta(0) <= now - published <= WINDOW

def screen_window(item, now):
    """Screening admission for articles (12-06 D1): published in the last 48 hours, or a late arrival -- a valid, past
    publication date and captured in the last 48 hours. Capture time is the latest capture, so an article whose text was
    re-captured is screened again for its new revision. Recently Published (build) still uses the publication time only."""
    s = item['source']
    effective = effective_at(s)
    if recent(effective, now): return True
    published = instant(effective)
    return published is not None and published <= now and recent(s.get('captured_at'), now)

def deep_completed(item):
    """Research already done: a successful, content-bound Deep record (insight-results).
    Quick summaries, failed drafts, frozen examples, read-only previews, opening or saving
    an item do not count. For a podcast, a description-only exploration is not a completed
    episode analysis, so it stays a research opportunity."""
    return any(a.get('origin')=='model-cache' and a.get('status')=='SUCCESS' and a.get('mode')!='DESCRIPTION_EXPLORATION' for a in item.get('_analyses') or [])

def build(items, snapshot, events=(), now=None, *, retracted=()):
    now = now or datetime.now(timezone.utc)
    eligible = [i for i in items if i.get('kind')!='book' and not i.get('_discovery_hidden') and automatic(i,now) and (i.get('kind')=='episode' or recent(effective_at(i['source']), now))]
    eligible.sort(key=lambda i: (instant(effective_at(i['source'])) or instant(i['source'].get('published_at')), i['_key']), reverse=True)
    feedback = {}
    for event in events:
        if event['action'] == 'feedback' and event.get('text') in INTEREST:
            feedback[event['item']] = event['text']
    ranked = [i for i in eligible if i['_key'] not in retracted]
    by_id = {i['source']['record_id']: i for i in ranked}
    inputs = {i['record_id']: i for i in (snapshot or {}).get('inputs', [])}
    inputs_by_key={i.get('item_key'):i for i in (snapshot or {}).get('inputs',[])}
    items_by_key={i['_key']:i for i in ranked}
    # Editor's Picks prioritises new research. Completed Deep work stays in Recently
    # Published and Library; ranking backfills from the remaining eligible inputs.
    completed={i['_key'] for i in eligible if deep_completed(i)}
    snapshot_current = recent((snapshot or {}).get('generated_at'), now)
    picks = []
    pipeline=(snapshot or {}).get('schema_version')=='daily-brief-v1'
    for pick in (snapshot or {}).get('picks', []) if snapshot_current else []:
        item = items_by_key.get(pick.get('item_key')) if pipeline else by_id.get(pick['record_id'])
        original = inputs_by_key.get(pick.get('item_key')) if pipeline else inputs.get(pick['record_id'])
        if item and original and (not pipeline or not item.get('_quick_source_stale')) and (pipeline or pick.get('grounding_status')=='VERIFIED') and pick.get('item_key')==item['_key'] and original.get('source_revision')==revision(item) and original.get('quick_version')==digest(item.get('_preview') or item.get('_quick',{})) and all(pick.get(k)==original.get(k) for k in ('item_key','source_revision','content_sha256','quick_version')) and original.get('content_sha256') == item['content']['sha256'] and feedback.get(item['_key']) != 'not_interested' and item['_key'] not in completed:
            picks.append(pick)
    if pipeline and snapshot_current:
        # Reuse only the immutable published input set and the same source/version gates.
        # Preference is a read-only ranking projection, never a new screening/model result.
        candidates=[];bindings={}
        for item in ranked:
            original=inputs_by_key.get(item['_key'])
            if original and item['_key'] not in completed and not item.get('_quick_source_stale') and not item.get('_discovery_hidden') and feedback.get(item['_key'])!='not_interested' and original.get('source_revision')==revision(item) and original.get('content_sha256')==item['content']['sha256'] and original.get('quick_version')==digest(item.get('_preview') or item.get('_quick',{})):
                candidates.append(item);bindings[item['_key']]=original
        from lean_editorial import picks as ranked_picks
        picks=[{**pick,**bindings[pick['item_key']]} for pick in ranked_picks(candidates,now)]
    if not picks and not pipeline:
        from lean_editorial import picks as local_picks
        picks=local_picks([i for i in ranked if feedback.get(i['_key'])!='not_interested' and i['_key'] not in completed],now)
    # Explicit item feedback adjusts only this item's order. It does not infer sector preferences.
    picks.sort(key=lambda p: feedback.get(p.get('item_key') or by_id[p['record_id']]['_key']) != 'interested')
    excluded = {'missing_or_invalid': 0, 'future': 0, 'expired': 0}
    for item in items:
        if item.get('kind')=='book':continue
        value = instant(effective_at(item['source']))
        if item.get('kind')=='episode':
            key={'DATE_REQUIRED':'missing_or_invalid','FUTURE':'future','ARCHIVE':'expired'}.get(eligibility(effective_at(item['source']),now))
        else:key = 'missing_or_invalid' if value is None else 'future' if value > now else 'expired' if now-value > WINDOW else None
        if key:
            excluded[key] += 1
    return {'as_of': now.isoformat(), 'window_hours': 48, 'podcast_window_days':21, 'item_keys': [i['_key'] for i in eligible],
            'picks': picks[:4], 'mode': ('published_brief' if pipeline else ('local_rules' if picks[0].get('method')=='local-reading-hints-v1' else 'editorial') if picks else 'recent_fallback'),
            'recommendations_updated_at':(snapshot or {}).get('generated_at') if pipeline else None,'publication_job_id':(snapshot or {}).get('job_id') if pipeline else None,'publication_key':(snapshot or {}).get('input_key') if pipeline else None,'grounding_issues':(snapshot or {}).get('grounding_issues',[]),'snapshot_current': snapshot_current, 'excluded': excluded, 'interest': feedback,
            'deep_completed_keys': sorted(completed)}


def admission(item,failed_sources=None,now=None,window=True):
    """Automatic work eligibility. Partial RSS text is usable, missing content is not. window=False only for an explicit
    single-item Quick a person asked for (12-06 D2): the 48-hour article window is skipped, every other gate stays."""
    if not item:return 'SOURCE_MISSING'
    if item.get('retention'):return 'INCOMPLETE_CONTENT'
    if item.get('_discovery_hidden'):return 'SOURCE_ARCHIVED'
    if item.get('processing',{}).get('is_fixture'):return 'FIXTURE'
    if item['kind']=='episode':
        state=eligibility(effective_at(item['source']),now)
        if state!='ACTIVE':return 'PODCAST_'+state
        if item.get('transcript') and not item.get('description_source'):return 'METADATA_MISSING_NO_ASR_INPUT'
    elif window and not screen_window(item,now or datetime.now(timezone.utc)):return 'ARTICLE_OUTSIDE_48H'
    state=(failed_sources or {}).get(item['source']['name'])
    if state:return state
    markers=json_markers(item)
    if 'AUTH_REQUIRED' in markers:return 'AUTH_REQUIRED'
    # A podcast episode imported from its directory listing is metadata_only by access, but its show notes
    # are the contract's Quick source; the quick_source evidence/text check below still guards it.
    status=item['access']['status']
    if 'INCOMPLETE_CONTENT' in markers or status=='unavailable' or (status=='metadata_only' and item.get('kind')!='episode'):return 'INCOMPLETE_CONTENT'
    from transcript_evidence import quick_source
    source=quick_source(item)
    if not source.get('evidence') or not source.get('content',{}).get('text','').strip():return 'INCOMPLETE_CONTENT'
    # Reuse the producer's SHORT_TEXT_POSSIBLE_SUMMARY boundary for article intake.
    # Length is not analytical value; retain short arguments and bound model input instead.
    if len(source['content']['text'].strip())<40:return 'INSUFFICIENT_SOURCE'
    return None

def json_markers(item):
    import json
    return json.dumps({'access':item.get('access'),'processing':item.get('processing')},ensure_ascii=False)

def published(data,brief):
    import json,re
    from pathlib import Path
    key=(brief or {}).get('recommendation_key','')
    if not re.fullmatch('[0-9a-f]{64}',key):return None
    path=Path(data)/'editorial/batches'/('brief-'+key+'.json')
    if path.is_symlink() or not path.is_file():return None
    try:
        row=json.loads(path.read_text())
        return row if row.get('schema_version')=='daily-brief-v1' and row.get('input_key')==key else None
    except (OSError,ValueError):return None
