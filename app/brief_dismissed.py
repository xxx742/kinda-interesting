"""「不再提示」: failed brief tasks the reader has dismissed (12-07).

A small persisted list keyed by task id + content sha (the task's source revision). Dismissing never calls a model and never
deletes anything: the item stays in 最近发布, only the 「上次更新：N 条未完成」 line and the failed block stop counting it. The same
item failing again on a different content sha is a different key, so it shows again.

A FAILED task whose Quick record now exists and is valid also stops counting (the item succeeded by another path).
"""
import json
import os
import threading
from pathlib import Path

NAME = 'brief-dismissed.json'
_LOCK = threading.Lock()


def _path(root):
    return Path(root) / NAME


def load(root):
    try:
        rows = json.loads(_path(root).read_text()).get('dismissed', [])
    except (OSError, ValueError, AttributeError):
        return []
    return [r for r in rows if isinstance(r, dict) and isinstance(r.get('id'), str) and isinstance(r.get('sha'), str)]


def _keys(root):
    return {(r['id'], r['sha']) for r in load(root)}


def dismiss(root, brief, ids=None, now=''):
    """Record the currently FAILED tasks of `brief` (all of them, or only `ids`) as dismissed. Returns the number newly recorded."""
    failed = [t for t in (brief or {}).get('tasks', []) if t.get('status') == 'FAILED' and (ids is None or t.get('id') in ids)]
    with _LOCK:
        rows = load(root)
        have = {(r['id'], r['sha']) for r in rows}
        added = 0
        for t in failed:
            key = (t['id'], t.get('source_revision') or '')
            if key in have:
                continue
            rows.append({'id': key[0], 'sha': key[1], 'item': t.get('item'), 'title': t.get('title'), 'at': now})
            have.add(key)
            added += 1
        if added:
            path = _path(root)
            tmp = path.with_suffix('.tmp')
            tmp.write_text(json.dumps({'dismissed': rows}, ensure_ascii=False, indent=1))
            os.replace(tmp, path)
    return added


def is_dismissed(root, task):
    return (task.get('id'), task.get('source_revision') or '') in _keys(root)


def _record_valid(root, task):
    p = task.get('quick_path')
    if not p or '..' in str(p) or str(p).startswith('/'):
        return False
    try:
        r = json.loads((Path(root) / p).read_text())
    except (OSError, ValueError):
        return False
    return (isinstance(r, dict) and r.get('status') == 'SUCCESS' and bool(r.get('quick_insight'))
            and bool(task.get('source_revision')) and r.get('source_revision') == task.get('source_revision'))


def apply(brief, root):
    """A copy of the brief where dismissed FAILED tasks, and FAILED tasks whose valid record now exists, no longer count."""
    if not brief or not brief.get('tasks'):
        return brief
    keys = _keys(root)
    out = dict(brief)
    counts = dict(brief.get('counts') or {})
    tasks, hidden, healed = [], 0, 0
    for t in brief['tasks']:
        if t.get('status') == 'FAILED':
            if (t.get('id'), t.get('source_revision') or '') in keys:
                t = {**t, 'status': 'DISMISSED'}; hidden += 1
            elif _record_valid(root, t):
                t = {**t, 'status': 'DONE', 'reason': ''}; healed += 1
        tasks.append(t)
    if hidden or healed:
        counts['failed'] = max(0, counts.get('failed', 0) - hidden - healed)
        counts['done'] = counts.get('done', 0) + healed
        counts['dismissed'] = hidden
        out.update(tasks=tasks, counts=counts)
    return out
