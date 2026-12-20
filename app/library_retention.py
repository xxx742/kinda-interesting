"""Age out local Library text. Other evidence and user stores are read-only."""
from paths import DATA_ROOT, REPO_ROOT
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import uuid
from urllib.parse import urlsplit

from daily_brief import instant
from youdianyisi_viewlog import CLEAN_SINCE, behaviour_rows

FOREVER = 'forever'
DAYS = {'90': 90, '30': 30}
IMPORTS = ('imports/wechat', 'imports/rss', 'imports/podcast')
SOURCE_FIELDS = ('system', 'name', 'url', 'published_at', 'captured_at', 'record_id')
IMPORT_FIELDS = {'schema_version', 'id', 'kind', 'title', 'source', 'access', 'content', 'evidence',
                 'recommendation', 'processing', 'podcast', 'audio', 'transcript', 'description_source',
                 'candidates', 'retention', 'retention_quick'}
EMPTY_HASH = sha256(b'').hexdigest()
DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
QUICK_KEYS = ('item_key', 'source_id', 'record_id', 'wire_record_id')
BACKUP_DIR = 'backups/retention'
BACKUP_DAYS = 30


@dataclass(frozen=True)
class Signals:
    forever: frozenset = frozenset()
    recommended: frozenset = frozenset()
    opened: frozenset = frozenset()


def tier(item, signals, now):
    """Classify a stable item identity; age is applied separately to its capture."""
    key = item.get('_key') or item['source']['system'] + ':' + item['id']
    if key in signals.forever or item.get('kind') == 'book':
        return FOREVER
    if key in signals.recommended or key in signals.opened:
        return '90'
    return '30'


@contextmanager
def directory(root, relative=''):
    # Resolve each component without following links, including the data root.
    full = Path(os.path.abspath(root)) / relative
    with ExitStack() as stack:
        fd = os.open(full.anchor, DIRECTORY)
        stack.callback(os.close, fd)
        for part in full.parts[1:]:
            fd = os.open(part, DIRECTORY, dir_fd=fd)
            stack.callback(os.close, fd)
        yield fd


def read_file(fd, name):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=fd), 'rb') as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode):
            raise ValueError('Not a regular file')
        return f.read(), identity(info)


def identity(st):
    return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns


def rows(root, folder, pattern='*.json', *, skip_links=False):
    from fnmatch import fnmatchcase
    with ExitStack() as stack:
        try:
            fd = stack.enter_context(directory(root, folder))
        except FileNotFoundError:
            return  # The store may not have been created yet.
        for name in sorted(os.listdir(fd)):
            if not fnmatchcase(name, pattern):
                continue
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if skip_links and not stat.S_ISREG(info.st_mode):
                continue
            raw, signature = read_file(fd, name)
            row = json.loads(raw)
            if not isinstance(row, dict):
                raise ValueError('Expected JSON object')
            yield name, row, raw, signature


def optional_text(root, folder, name):
    try:
        with directory(root, folder) as fd:
            return read_file(fd, name)[0].decode('utf-8')
    except FileNotFoundError:
        return ''


def records(root, folder, pattern='*.json'):
    return (row for _, row, _, _ in rows(root, folder, pattern))


def signals_for(root):
    from storage.research import retention_favorites

    forever, recommended, opened = set(retention_favorites(root)), set(), set()
    for folder in ('reading-records', 'reading-records/history'):
        for row in records(root, folder, '[!_]*.json'):
            if row.get('key'):
                forever.add(row['key'])
    for row in records(root, 'youdianyisi', 'dutou-status.json'):
        forever.update(key for key, status in row.items() if status.get('state') == 'DONE')
    for row in records(root, 'youdianyisi', 'net.json'):
        forever.update(m['key'] for mech in row['mechanisms'] for m in mech['members'])
        forever.update(row.get('source_retractions', {}))
    for row in records(root, 'youdianyisi/integrate'):
        for link in row.get('links', []):
            if (link.get('check') or {}).get('verdict') == '成立':
                source = row['items'].get(link['item'], {})
                if source.get('key'):
                    forever.add(source['key'])
    for row in records(root, 'workspace/events'):
        if row.get('agent_test') or row.get('agent_test_unknown'):
            continue
        if row.get('action') == 'feedback' and row.get('text') in ('saved', 'interested'):
            forever.add(row['item'])
        if row.get('source_candidate') or row.get('action') in ('create', 'revise', 'challenge', 'confirm'):
            forever.add(row['item'])
    for folder in ('workspace/saved-analyses', 'workspace/saved-frameworks'):
        for row in records(root, folder):
            if row.get('item'):
                forever.add(row['item'])
            for ref in (row.get('framework') or {}).get('sources', []):
                if isinstance(ref, dict) and ref.get('item'):
                    forever.add(ref['item'])
    for row in records(root, 'editorial/batches'):
        if row.get('status') == 'PUBLISHED':
            recommended.update(p['item_key'] for p in row.get('picks', []) if p.get('item_key'))
    for row in records(root, 'focus-brief/selections'):
        if (row.get('origin') or {}).get('kind') in ('MODEL_RUN', 'CARRIED_FORWARD'):
            selection = row.get('selection') or {}
            recommended.update(p['item_key'] for group in ('top', 'additional')
                               for p in selection.get(group, []) if p.get('item_key'))
    log = optional_text(root, 'youdianyisi', 'view-log.jsonl')
    for row in behaviour_rows(log.splitlines(), since=CLEAN_SINCE):
        if row.get('surface') in ('reader_tab', 'deep_open', 'card') and row.get('item'):
            opened.add(row['item'])
    return Signals(frozenset(forever), frozenset(recommended), frozenset(opened))


def quick_summaries(root):
    summaries = defaultdict(list)
    for row in records(root, 'insight-results', 'quick-*.json'):
        summary = row.get('quick_insight')
        if row.get('status') == 'SUCCESS' and isinstance(summary, str) and summary.strip():
            for key in {row[field] for field in QUICK_KEYS if row.get(field)}:
                summaries[key].append(row)
    return summaries


def kept_quick(item, history, level):
    from transcript_evidence import quick_source
    source = quick_source(item)
    content_hash = source['content']['sha256']
    # Prefer the short screening summary at 30 days and the complete Quick at 90.
    def rank(row):
        method = row.get('method_version') or ''
        screen = 'screen' in method
        return (row.get('content_sha256') == content_hash,
                screen if level == '30' else not screen, row.get('generated_at') or '')
    row = max(history, key=rank)
    summary = ' '.join(row['quick_insight'].split())
    if level == '30' and len(summary) > 160:
        summary = summary[:159].rstrip() + '…'
    return summary, row.get('content_sha256') != content_hash


def make_stub(item, level, now, original, history):
    source = {k: item['source'][k] for k in SOURCE_FIELDS}
    if level == '30':
        source['published_at'] = None
    stub = {k: item[k] for k in ('schema_version', 'id', 'kind', 'title')}
    stub.update(source=source, access={'status': 'metadata_only', 'reason': ''},
                content={'text': '', 'sha256': EMPTY_HASH}, evidence=[],
                recommendation={'priority': 'CANNOT_ASSESS', 'reasons': [], 'evidence_ids': [], 'method': ''},
                processing={'status': 'partial', 'limitations': [], 'is_fixture': bool(item['processing'].get('is_fixture'))},
                retention={'tier': level, 'pruned_at': now.isoformat(),
                           'original_url': source['url'], 'bytes': len(original)})
    # Stable podcast producer/subscription identities, without notes or media.
    podcast = {key: value for key, value in (item.get('podcast') or {}).items()
               if key in ('feed_url', 'guid', 'podcast_id', 'apple_collection_id', 'show_name')}
    if podcast:
        stub['podcast'] = podcast
    if history:
        summary, previous = kept_quick(item, history, level)
        stub['retention_quick'] = summary
        if previous:
            stub['retention']['quick_from_previous_text'] = True
    return (json.dumps(stub, ensure_ascii=False, indent=1) + '\n').encode()


@dataclass(frozen=True)
class Change:
    folder: str
    name: str
    original: bytes
    signature: tuple
    stub: bytes
    key: str
    level: str


def plan(root, now, out, active=()):
    signals = signals_for(root)
    groups = defaultdict(list)
    for folder in IMPORTS:
        for name, item, raw, signature in rows(root, folder, skip_links=True):
            if item.get('kind') not in ('article', 'episode'):
                continue
            key = item['source']['system'] + ':' + item['id']
            groups[key].append((folder, name, item, raw, signature))
    # Legacy and publisher podcast imports can represent the same public episode.
    # This mirrors the alias rule used by insight_view while retaining each file.
    alias_signals = [set(group) for group in (signals.forever, signals.recommended, signals.opened)]
    summaries = quick_summaries(root)
    deep = {row['source_id'] for row in records(root, 'insight-results', 'deep-*.json')
            if row.get('status') == 'SUCCESS' and row.get('source_id')
            and row.get('mode') != 'DESCRIPTION_EXPLORATION'}
    alias_signals[0].update(active)
    for key, versions in groups.items():
        if any(v[2]['source']['record_id'] in deep or v[2].get('candidates')
               or v[2].keys() - IMPORT_FIELDS for v in versions):
            alias_signals[0].add(key)
    publisher = {v[2]['source']['record_id']: key for key, versions in groups.items()
                 for v in versions if v[2]['source']['system'] == 'PublisherRSS'
                 and len(v[2]['source']['record_id']) == 24}
    for key, versions in groups.items():
        for _, _, item, _, _ in versions:
            if item['kind'] != 'episode' or item['source']['system'] == 'PublisherRSS' or item.get('candidates'):
                continue
            for rid, canonical in publisher.items():
                if rid in item['source']['url']:
                    for group in alias_signals:
                        if key in group or canonical in group:
                            group.update((key, canonical))
    signals = Signals(*(frozenset(group) for group in alias_signals))
    changes = []
    eligible = defaultdict(set)
    for key, versions in groups.items():
        level = tier(versions[0][2], signals, now)
        out['tiers'][level] += 1
        if level == FOREVER:
            continue
        dates = [instant(v[2]['source']['captured_at']) for v in versions]
        if None in dates or now - min(dates) < timedelta(days=DAYS[level]):
            continue
        for folder, name, item, raw, signature in versions:
            url = urlsplit(item['source']['url'])
            if item.get('retention') or url.scheme not in ('http', 'https') or not url.netloc:
                continue
            if not any((item.get('content', {}).get('text'), item.get('transcript'),
                        (item.get('description_source') or {}).get('content', {}).get('text'))):
                continue
            stub = make_stub(item, level, now, raw, summaries[key] + summaries[item['source']['record_id']])
            if len(stub) < len(raw):
                changes.append(Change(folder, name, raw, signature, stub, key, level))
                eligible[level].add(key)
    out['eligible_tiers'] = {level: len(eligible[level]) for level in DAYS}
    return changes


@contextmanager
def active_jobs(root):
    import candidate_clicks
    import podcast_jobs
    import reading_record_live

    # Hold the registration locks through replacement. Workers can keep processing.
    with podcast_jobs._LOCK, candidate_clicks._LOCK, reading_record_live.LOCK:
        keys = set(reading_record_live.RUNNING)
        for folder, identities in (('workspace/podcast-processing', podcast_jobs._ACTIVE),
                                   ('candidate/user-clicks', candidate_clicks._ACTIVE)):
            if identities:
                with directory(root, folder) as fd:
                    for job_id in identities:
                        job = json.loads(read_file(fd, job_id + '.json')[0])
                        keys.add(job['item'])
        yield keys


def write_change(root, change):
    with directory(root, change.folder) as fd:
        current = os.stat(change.name, dir_fd=fd, follow_symlinks=False)
        if identity(current) != change.signature:
            return False
        temp = '.' + secrets.token_hex(12) + '.retention'
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            with os.fdopen(os.open(temp, flags, stat.S_IMODE(current.st_mode), dir_fd=fd), 'wb') as f:
                f.write(change.stub)
                f.flush()
                os.fsync(f.fileno())
            if identity(os.stat(change.name, dir_fd=fd, follow_symlinks=False)) != change.signature:
                return False
            os.replace(temp, change.name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            try:
                os.unlink(temp, dir_fd=fd)
            except FileNotFoundError:
                pass
    from storage.library import sync_revision
    sync_revision(root, Path(root) / change.folder / change.name)
    return True


def backup_changes(backup, changes):
    with directory(backup.parent) as fd:
        os.mkdir(backup.name, mode=0o700, dir_fd=fd)
    for folder in sorted({change.folder for change in changes}):
        make_directories(backup, folder)
        with directory(backup, folder) as fd:
            for change in changes:
                if change.folder != folder:
                    continue
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                with os.fdopen(os.open(change.name, flags, 0o600, dir_fd=fd), 'wb') as f:
                    f.write(change.original)
                    f.flush()
                    os.fsync(f.fileno())
                if read_file(fd, change.name)[0] != change.original:
                    raise OSError('Backup verification failed')


def make_directories(root, relative):
    parent = Path(root)
    for part in Path(relative).parts:
        with directory(parent) as fd:
            try:
                os.mkdir(part, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass  # The next directory open refuses links and non-directories.
        parent /= part


def expire_backups(root, now):
    cutoff = now - timedelta(days=BACKUP_DAYS)
    with directory(root, BACKUP_DIR) as fd:
        for name in os.listdir(fd):
            stamp, _, suffix = name.partition('-')
            if len(suffix) != 32 or any(ch not in '0123456789abcdef' for ch in suffix):
                continue
            try:
                created = datetime.strptime(stamp, '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if created <= cutoff and stat.S_ISDIR(os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode):
                shutil.rmtree(name, dir_fd=fd)


def prune(root, *, preview=True, now=None, backup=None, expected=None):
    """Preview or replace expired imports. Return a result even on storage errors."""
    now = now or datetime.now(timezone.utc)
    out = {'items': 0, 'files': 0, 'bytes': 0, 'original_bytes': 0,
           'tiers': dict.fromkeys((FOREVER, *DAYS), 0)}
    completed = set()
    try:
        with active_jobs(root) as active:
            changes = plan(root, now, out, active)
            # Bind confirmation to the files and retained fields in the preview.
            manifest = []
            for change in changes:
                stub = json.loads(change.stub)
                del stub['retention']['pruned_at']
                manifest.append((change.folder, change.name, sha256(change.original).hexdigest(), stub))
            out['preview_id'] = sha256(json.dumps(manifest).encode()).hexdigest()
            if expected is not None and expected != out['preview_id']:
                return {**out, 'error': 'PreviewChanged'}
            if not preview:
                make_directories(root, BACKUP_DIR)
                if changes:
                    run_id = now.astimezone(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex
                    backup_changes(Path(root) / BACKUP_DIR / run_id, changes)
                    if backup is not None:
                        backup_changes(Path(backup), changes)
                    out['backup_run'] = run_id
                expire_backups(root, now)
            for change in changes:
                if not preview and not write_change(root, change):
                    out['error'] = 'SourceChanged'
                    continue
                completed.add(change.key)
                out['files'] += 1
                out['bytes'] += len(change.original) - len(change.stub)
                out['original_bytes'] += len(change.original)
    except Exception as ex:
        out['error'] = type(ex).__name__
    out['items'] = len(completed)
    return out


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Preview or back up and prune the Package D clone.')
    parser.add_argument('--apply', metavar='PREVIEW_ID')
    args = parser.parse_args()
    base = REPO_ROOT
    if (base.parent.name, base.name) != ('.worktrees', 'data-d-retention'):
        parser.error('Package D execution requires its own worktree')
    backup = None
    if args.apply:
        parent = Path(os.environ['TMPDIR']).resolve() / 'pi-d-backup'
        parent.mkdir(mode=0o700, exist_ok=True)
        backup = parent / ('run-' + secrets.token_hex(6))
    root = DATA_ROOT
    if args.apply:
        # A separate CLI process cannot see the running server's in-memory jobs.
        from server import Store
        try:
            store = Store(root)
        except ValueError as ex:
            parser.error(str(ex))
        try:
            store.ensure_writable()
            result = prune(root, preview=False, backup=backup, expected=args.apply)
        finally:
            store.close()
    else:
        result = prune(root)
    if backup is not None and backup.is_dir():
        result['backup'] = str(backup)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(bool(result.get('error')))
