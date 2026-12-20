"""Reversible source decisions. The live net is the atomic commit point.

Original cards, editorial publications and reading records remain intact. Only
their visible projections change. The optional note lives in the backup receipt.
"""
from contextlib import contextmanager, ExitStack
from contextvars import ContextVar
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4

import youdianyisi_store as st

_TEST_VIEW = ContextVar('retraction_test_view', default=False)
LIVE = 'net.json'
TEST = 'retract-agent-test.json'
FIELD = 'source_retractions'


@contextmanager
def test_view(enabled):
    token = _TEST_VIEW.set(enabled)
    try:
        yield
    finally:
        _TEST_VIEW.reset(token)


def _records(root, test=False):
    if not test:
        from storage.research import decisions
        mirrored = decisions(root, 'retractions')
        if mirrored is not None:
            return mirrored
    row = st.read_json(st.path(root, TEST if test else LIVE), {}) or {}
    return row.get(FIELD, {})


def test_keys(root):
    return set(_records(root, True)) if _TEST_VIEW.get() else set()


def keys(root, live=None):
    records = _records(root) if live is None else live.get(FIELD, {})
    return set(records) | test_keys(root)


def removed_pids(root):
    net = st.read_json(st.path(root, LIVE), {}) or {}
    points = {pid for row in net.get(FIELD, {}).values() for pid in row.get('pids', [])}
    test = test_keys(root)
    if test:
        points.update(pid for pid, row in net.get('pool_pids', {}).items() if row['key'] in test)
        points.update(row['pid'] for q in net.get('mechanisms', []) for row in q['members'] if row['key'] in test)
    return points


def omit(record, blocked, fields):
    """Filter published recommendations while preserving their immutable records."""
    if not record or not blocked:
        return record
    return {**record, **{f: [p for p in record.get(f, []) if p['item_key'] not in blocked] for f in fields}}


def _encode(value):
    return json.dumps(value, ensure_ascii=False, indent=1).encode()


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def without_sources(net, blocked, root=None):
    """Keep question identities and recalculate qualification for changed members."""
    from youdianyisi_net import qualify
    net['pool_pids'] = {pid: entry for pid, entry in net['pool_pids'].items() if entry['key'] not in blocked}
    for question in net['mechanisms']:
        members = [x for x in question['members'] if x['key'] not in blocked]
        if len(members) != len(question['members']):
            question['members'] = members
            question['qualified'] = qualify(question, root)
    return net


def _restore(current, original, key, root=None):
    """Reinsert only recorded material if other sources changed in the meantime."""
    from youdianyisi_net import qualify
    pool = current['pool_pids']
    for pid, point in original['pool_pids'].items():
        if point['key'] == key:
            if pid in pool and pool[pid] != point:
                raise ValueError('原来的点与现有点冲突，暂时无法撤销。')
            pool[pid] = point
    order = dict.fromkeys((*original['pool_pids'], *pool))
    current['pool_pids'] = {pid: pool[pid] for pid in order if pid in pool}

    previous = {q['mid']: q for q in original['mechanisms']}
    for question in current['mechanisms']:
        prior = previous.get(question['mid'])
        if not prior:
            continue
        members = question['members']
        restoring = {x['pid']: x for x in prior['members'] if x['key'] == key}
        if not restoring:
            continue
        merged = {x['pid']: x for x in members} | restoring
        order = dict.fromkeys(x['pid'] for x in prior['members'] + members)
        question['members'] = [merged[pid] for pid in order if pid in merged]
        question['qualified'] = qualify(question, root)
    return current


def _new_run(key):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    return f'{stamp}-{st.safe_key(key)}-{uuid4().hex[:8]}'


def _backup(root, key, name, original, after, *, agent_test, action, note=None, run=None):
    from library_retention import make_directories
    run = run or _new_run(key)
    relative = Path('backups/retract') / run
    make_directories(root, relative)
    folder = Path(root) / relative
    if original is not None:
        _write(folder / name, original)
    receipt = {'item': key, 'action': action, 'agent_test': agent_test, 'at': run.split('-', 1)[0],
               'file': f'youdianyisi/{name}', 'existed': original is not None,
               'original_bytes': len(original or b''), 'before_sha256': sha256(original or b'').hexdigest(),
               'after_sha256': sha256(after or b'').hexdigest()}
    if note is not None:
        receipt['note'] = note
    _write(folder / 'receipt.json', _encode(receipt))
    return run


def change(root, key, action, *, note='', agent_test=False, expected=None):
    """Called under the Store and attach locks. Backup first, one atomic commit."""
    from library_retention import directory, make_directories
    from youdianyisi_net import load
    if action not in ('retract', 'undo') or not isinstance(note, str):
        raise ValueError('操作无效。')
    if action == 'retract':
        from source_favorites import protected_keys
        if key in protected_keys(root, agent_test=agent_test):
            raise ValueError('已收藏，先取消收藏再退回')
    note = note.strip()
    if len(note) > 160 or len(note.splitlines()) > 1:
        raise ValueError('请填写一行，最多 160 个字。')
    name = TEST if agent_test else LIVE
    path = st.path(root, name)
    try:
        with directory(root, 'youdianyisi'):
            if path.is_symlink():
                raise ValueError('暂时无法保存退回记录。')
            original = path.read_bytes() if path.exists() else None
    except FileNotFoundError:
        original = None
    data = json.loads(original) if original is not None else ({} if agent_test else load(root))
    active = data.setdefault(FIELD, {})
    entry = active.get(key)

    if action == 'undo':
        if entry is None or (expected is not None and entry['backup'] != expected):
            return {'retracted': key in active, 'agent_test': agent_test}
        backup = Path(root) / 'backups/retract' / entry['backup']
        receipt = json.loads((backup / 'receipt.json').read_bytes())
        before = (backup / name).read_bytes() if receipt['existed'] else None
        if receipt['item'] != key or receipt['agent_test'] != agent_test or sha256(before or b'').hexdigest() != receipt['before_sha256']:
            raise ValueError('退回备份无法核对，暂时无法撤销。')
        if sha256(original).hexdigest() == receipt['after_sha256']:
            after = before
        else:
            del active[key]
            if not active:
                del data[FIELD]
            if not agent_test and before is not None:
                _restore(data, json.loads(before), key, root)
            after = _encode(data)
        _backup(root, key, name, original, after, agent_test=agent_test, action=action)
        if after is None:
            path.unlink()
        else:
            _write(path, after)
        if not agent_test:
            from storage.research import sync
            sync(root)
        return {'retracted': False, 'agent_test': agent_test}

    if entry is not None:
        return {'retracted': True, 'agent_test': agent_test, 'undo': entry['backup']}
    # A test action can only overlay the live state, including live retractions.
    if agent_test and key in _records(root):
        return {'retracted': True, 'agent_test': True}
    run = _new_run(key)
    entry = active[key] = {'backup': run}
    if not agent_test:
        pids = {pid for pid, point in data['pool_pids'].items() if point['key'] == key}
        pids.update(x['pid'] for q in data['mechanisms'] for x in q['members'] if x['key'] == key)
        entry['pids'] = sorted(pids)
        without_sources(data, {key}, root)
    after = _encode(data)
    _backup(root, key, name, original, after, agent_test=agent_test, action=action, note=note, run=run)
    make_directories(root, 'youdianyisi')
    _write(path, after)
    if not agent_test:
        from storage.research import sync
        sync(root)
    return {'retracted': True, 'agent_test': agent_test, 'undo': run}


@contextmanager
def idle(store):
    """Use the registration locks shared by Update, Focus and background attach."""
    import youdianyisi_dutou as dutou
    import reading_record_live
    from refresh import RefreshBusy
    with ExitStack() as stack:
        for lock in (store.refresh.guard, store.focus_guard, dutou._LOCK):
            if not lock.acquire(False):
                raise RefreshBusy('正在更新或挂接，请稍后再试。')
            stack.callback(lock.release)
        if store.refresh.active or dutou._FLIGHT or getattr(store.refresh, '_yd_running', None) or getattr(store.refresh, '_yd_job', None):
            raise RefreshBusy('正在更新或挂接，请稍后再试。')
        with reading_record_live.LOCK:
            yield
