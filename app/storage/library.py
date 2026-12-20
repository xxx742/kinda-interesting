"""SQLite mirror of the immutable import revisions and the retention replacements."""

from contextlib import closing, contextmanager, ExitStack
import fcntl
import json
import logging
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import threading
import time

from .change_watch import inventory

from .input_files import directory, secret_name

SYSTEMS = ('wechat', 'rss', 'podcast', 'book')
DATABASE = 'insight.db'
MAX_IMPORT_BYTES = 20_000_000
log = logging.getLogger(__name__)


def backend(root):
    from reader_settings import load
    return 'sqlite' if load(Path(root).resolve()).get('storage_backend') == 'sqlite' else 'json'


def initialize_backend(root):
    """Choose SQLite only on first startup of an empty installation."""
    from reader_settings import load, path, set_storage_backend

    if 'storage_backend' in load(root):
        return
    # The installer and Store create these directories before the first launch.
    # Any other artifact is evidence that this data directory predates the default.
    empty_layout = {
        'private-data': {'workspace', 'imports', 'insight-results', 'local-auth'},
        'workspace': {'events', 'refresh'},
        'imports': {*SYSTEMS, 'books'},
    }
    ignored = {path(root), root / 'workspace/server.lock'}
    pending = [(root, 'private-data')]
    while pending:
        folder, layout = pending.pop()
        for entry in folder.iterdir():
            if entry in ignored:
                continue
            if (entry.name not in empty_layout.get(layout, ())
                    or entry.is_symlink() or not entry.is_dir()):
                return
            pending.append((entry, entry.name))

    set_storage_backend(root, 'sqlite')
    try:
        rebuild(root, missing_only=True)
    except (OSError, ValueError, sqlite3.Error) as ex:
        log.warning('Library SQLite initialization failed (%s)', type(ex).__name__)


def absolute_root(root):
    """Resolve a directory only after checking each path component without following links."""
    path = Path(root).absolute()
    with directory(path):
        resolved = path.resolve(strict=True)
    if resolved != Path(os.path.normpath(path)):
        raise ValueError('Symlinked Library path')
    return resolved


def signature(info):
    return json.dumps((info.st_mode, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns))


def manifest(root):
    root = absolute_root(root)
    marks = {}
    for system in SYSTEMS:
        folder = root / 'imports' / system
        try:
            with directory(folder) as fd, os.scandir(fd) as entries:
                for entry in entries:
                    if entry.name.endswith('.json') and not secret_name(entry.name):
                        marks[f'{system}/{entry.name}'] = signature(entry.stat(follow_symlinks=False))
        except (FileNotFoundError, NotADirectoryError):
            continue
    return marks


def _revision(root, name, mark):
    system, filename = name.split('/', 1)
    mode, _, size, *_ = json.loads(mark)
    if not stat.S_ISREG(mode) or size > MAX_IMPORT_BYTES:
        return None
    with directory(root / 'imports' / system) as fd:
        with os.fdopen(os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), 'rb') as stream:
            if signature(os.fstat(stream.fileno())) != mark:
                raise OSError('Library import changed before reading')
            raw = stream.read(MAX_IMPORT_BYTES + 1)
            if signature(os.fstat(stream.fileno())) != mark:
                raise OSError('Library import changed during reading')
    return raw


def database_identity(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Unsafe Library database')
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


@contextmanager
def database_lock(root, *, exclusive=False):
    with directory(root) as parent:
        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(DATABASE + '.lock', flags, 0o600, dir_fd=parent)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('Unsafe Library lock')
            fcntl.flock(stream, fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH)
            yield


def sidecars(path):
    for ending in ('-journal', '-wal', '-shm'):
        candidate = path.with_name(path.name + ending)
        if candidate.exists(follow_symlinks=False):
            yield candidate


def connect(path, mode):
    database_identity(path)
    for sidecar in sidecars(path):
        try:
            database_identity(sidecar)
        except FileNotFoundError:
            # The last SQLite connection may remove WAL files before this one opens.
            continue
    return sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True, timeout=10, factory=MirrorConnection)


class MirrorConnection(sqlite3.Connection):
    """The transaction also carries the validated research inventory."""


def _scan(root):
    from . import research

    marks = manifest(root)
    folders = {root}
    for path in (root / 'imports', *(root / 'imports' / system for system in SYSTEMS)):
        if path.is_dir():
            folders.add(path)
    files = {root / 'imports' / name for name in marks}
    research_marks = research.manifest(root, folders, files)
    return (marks, research_marks), folders, files


def _disk_identity(path, main):
    # A WAL commit can publish a new image while the main file is unchanged.
    try:
        wal = database_identity(path.with_name(path.name + '-wal'))
    except FileNotFoundError:
        wal = None
    return main, wal


_db_manifest = None


def _validated_manifests(db, path, identity, root):
    from . import research
    from .schema import SCHEMA_VERSION

    global _db_manifest
    canonical = inventory.get(root, _scan)
    disk = _disk_identity(path, identity)
    hit = _db_manifest
    if hit is not None and hit[0] == (root, disk) and hit[1] is canonical:
        return hit[2], hit[3]

    version, = db.execute('PRAGMA user_version').fetchone()
    if version != SCHEMA_VERSION:
        return 'stale' if version == 1 else 'unavailable', None
    tables = {name for name, in db.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
    if not {'library_revisions', *research.TABLES} <= tables:
        raise sqlite3.DatabaseError('Incomplete Library schema')
    marks = dict(db.execute('SELECT path, signature FROM library_revisions'))
    research_marks = dict(db.execute('SELECT path, signature FROM research_manifest'))
    if (marks, research_marks) != canonical or disk != _disk_identity(path, database_identity(path)):
        reason, details = 'stale', None
    else:
        reason, details = None, (research_marks, disk)
    if reason is None:
        _db_manifest = (root, disk), canonical, reason, details
    return reason, details


def _mark_stale(root):
    with directory(root) as parent:
        fd = os.open(DATABASE + '.stale', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o600, dir_fd=parent)
        os.close(fd)
        os.fsync(parent)


def rebuild(root, *, missing_only=False):
    from .import_json import build_library
    from . import research
    root = absolute_root(root)
    path = root / DATABASE
    stale = root / (DATABASE + '.stale')
    with database_lock(root, exclusive=True):
        try:
            database_identity(path)
        except FileNotFoundError:
            pass
        else:
            if missing_only:
                return
        leftovers = list(sidecars(path))
        for sidecar in leftovers:
            database_identity(sidecar)
        marks = manifest(root)
        research_marks = research.manifest(root)
        image = build_library(root, marks, research_marks)
        fd, name = tempfile.mkstemp(prefix='.insight-', suffix='.db', dir=root)
        scratch = Path(name)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(image)
            del image
            with closing(connect(scratch, 'rw')) as db:
                if db.execute('PRAGMA journal_mode=WAL').fetchone() != ('wal',):
                    raise sqlite3.OperationalError('Could not enable Library WAL mode')
            with scratch.open('rb') as stream:
                os.fsync(stream.fileno())
            if manifest(root) != marks or research.manifest(root) != research_marks:
                raise OSError('Library imports changed during rebuild')
            # Readers and syncs share this lock. The old sidecars must be gone before
            # the new inode is published, even when SQLite cannot open the old database.
            if leftovers:
                _mark_stale(root)
                for sidecar in leftovers:
                    sidecar.unlink()
            os.replace(scratch, path)
            stale.unlink(missing_ok=True)
            with directory(root) as parent:
                os.fsync(parent)
        finally:
            scratch.unlink(missing_ok=True)
            for sidecar in sidecars(scratch):
                sidecar.unlink()


def sync_revision(root, path):
    """Call after a canonical write. Never turn a SQLite failure into a JSON failure."""
    try:
        root = absolute_root(root)
        database = root / DATABASE
        if not database.exists(follow_symlinks=False) and not (root / (DATABASE + '.lock')).exists(follow_symlinks=False):
            return
        with database_lock(root):
            try:
                if not database.exists(follow_symlinks=False):
                    return
                path = Path(path).absolute()
                if secret_name(path.name):
                    return
                path = absolute_root(path.parent) / path.name
                name = path.relative_to(root).parts
                if len(name) != 3 or name[0] != 'imports' or name[1] not in SYSTEMS or not path.name.endswith('.json'):
                    raise ValueError('Unmatched Library revision')
                key = '/'.join(name[1:])
                with closing(connect(database, 'rw')) as db:
                    # Reclaimed pages must not keep text that retention removed.
                    db.execute('PRAGMA secure_delete = ON')
                    with db:
                        db.execute('BEGIN IMMEDIATE')
                        info = path.lstat()
                        if stat.S_ISLNK(info.st_mode):
                            raise ValueError('Symlinked Library revision')
                        mark = signature(info)
                        raw = _revision(root, key, mark)
                        db.execute('INSERT INTO library_revisions VALUES (?, ?, ?) '
                                   'ON CONFLICT(path) DO UPDATE SET signature=excluded.signature, raw=excluded.raw',
                                   (key, mark, raw))
            except Exception:
                # The manifest also detects the committed JSON change if the disk is
                # too full or inaccessible to create the persistent marker.
                _mark_stale(root)
                raise
    except Exception as exc:
        log.warning('Library SQLite update failed (%s); JSON remains authoritative', type(exc).__name__)


@contextmanager
def checked(root):
    """Yield a consistent SQLite read transaction and the reason it can or cannot serve."""
    with ExitStack() as stack:
        try:
            root = Path(root).absolute()
            path = root / DATABASE
            database_identity(path)
            stack.enter_context(database_lock(root))
            identity = database_identity(path)
        except FileNotFoundError:
            yield None, 'missing', None
            return
        except (OSError, ValueError):
            yield None, 'unavailable', None
            return
        if (root / (DATABASE + '.stale')).exists(follow_symlinks=False):
            yield None, 'stale', identity
            return
        try:
            db = stack.enter_context(closing(connect(path, 'ro')))
            db.execute('BEGIN')
            db.execute('SELECT name FROM sqlite_schema LIMIT 1').fetchone()
            reason, details = _validated_manifests(db, path, identity, root)
            if reason is None:
                db.research_marks, db.read_identity = details
        except (OSError, ValueError, sqlite3.Error):
            yield None, 'unavailable', identity
        else:
            yield (db, None, db.read_identity) if reason is None else (None, reason, identity)


def repair(root):
    """Upgrade E1 if needed and reconcile only changed canonical inputs, atomically."""
    from . import research
    from .schema import SCHEMA_VERSION, create_research_schema

    root = absolute_root(root)
    path = root / DATABASE
    with database_lock(root, exclusive=True), closing(connect(path, 'rw')) as db:
        db.execute('PRAGMA foreign_keys = ON')
        db.execute('PRAGMA secure_delete = ON')
        marks, research_marks = _scan(root)[0]
        counts = dict(import_signatures=0, import_contents=0, research_files=0)
        with db:
            db.execute('BEGIN IMMEDIATE')
            version, = db.execute('PRAGMA user_version').fetchone()
            if version == 1:
                create_research_schema(db)
                db.execute(f'PRAGMA user_version = {SCHEMA_VERSION}')
            elif version != SCHEMA_VERSION:
                raise sqlite3.DatabaseError('Unsupported mirror schema')
            previous = dict(db.execute('SELECT path, signature FROM library_revisions'))
            for name in sorted(previous.keys() - marks.keys()):
                db.execute('DELETE FROM library_revisions WHERE path = ?', (name,))
                counts['import_contents'] += 1
            for name, mark in marks.items():
                if previous.get(name) == mark:
                    continue
                raw = _revision(root, name, mark)
                old = db.execute('SELECT raw FROM library_revisions WHERE path = ?', (name,)).fetchone()
                if old == (raw,):
                    db.execute('UPDATE library_revisions SET signature = ? WHERE path = ?', (mark, name))
                    counts['import_signatures'] += 1
                else:
                    db.execute('INSERT INTO library_revisions VALUES (?, ?, ?) '
                               'ON CONFLICT(path) DO UPDATE SET signature=excluded.signature, raw=excluded.raw',
                               (name, mark, raw))
                    counts['import_contents'] += 1
            counts['research_files'] = research.replace(db, root, research_marks)
            if _scan(root)[0] != (marks, research_marks):
                raise OSError('Canonical files changed during recovery')
        (root / (DATABASE + '.stale')).unlink(missing_ok=True)
        with directory(root) as parent:
            os.fsync(parent)
    log.info('SQLite mirror recovered: %s', counts)
    return counts


class Recovery:
    """One bounded background repair at a time for the running workspace."""

    def __init__(self, root):
        self.root = root
        self.lock = threading.Lock()
        self.thread = None
        self.retry_after = 0
        self.failed_identity = None

    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def schedule(self):
        with self.lock:
            if self.running() or time.monotonic() < self.retry_after:
                return
            self.thread = threading.Thread(target=self._run, name='sqlite-recovery', daemon=True)
            self.thread.start()

    def _run(self):
        try:
            repair(self.root)
        except Exception as exc:
            with self.lock:
                self.retry_after = time.monotonic() + 30
            log.warning('SQLite recovery failed (%s); using JSON', type(exc).__name__)

    def close(self):
        if self.thread is not None:
            self.thread.join()


def current_identity(root):
    path = Path(root) / DATABASE
    try:
        return _disk_identity(path, database_identity(path))
    except (OSError, ValueError):
        return None


def status(root):
    with checked(root) as (db, reason, identity):
        size = db.read_identity[0][2] if db is not None else identity[2] if identity else 0
        return {'storage_backend': backend(root), 'database_state': reason or 'current', 'database_bytes': size}


def revisions(db, folder, system, keys):
    """Match the JSON reader's filename prefix rules and sort before selecting versions."""
    from fnmatch import fnmatchcase
    lower, upper = system + '/', system + '0'
    patterns = None if keys is None else [key.split(':', 1)[-1] + '*.json' for key in keys]
    if patterns and len(patterns) == 1:
        prefix = patterns[0].removesuffix('*.json')
        # Net publishers and the Reader look up individual sources. Keep glob
        # semantics for other callers, but seek directly to a literal prefix.
        if prefix and prefix.isascii() and not any(c in prefix for c in '*?['):
            lower = system + '/' + prefix
            upper = lower[:-1] + chr(ord(lower[-1]) + 1)
    if patterns is None or (patterns and len(patterns) == 1):
        for name, raw in db.execute('SELECT path, raw FROM library_revisions '
                                    'WHERE path >= ? AND path < ? ORDER BY path', (lower, upper)):
            filename = name.split('/', 1)[1]
            if patterns is None or fnmatchcase(filename, patterns[0]):
                yield folder / filename, raw
        return
    paths = db.execute('SELECT path FROM library_revisions WHERE path >= ? AND path < ? ORDER BY path',
                       (lower, upper))
    names = [name for (name,) in paths if any(fnmatchcase(name.split('/', 1)[1], p) for p in patterns)]
    for start in range(0, len(names), 200):
        batch = names[start:start + 200]
        placeholders = ','.join('?' for _ in batch)
        for name, raw in db.execute(f'SELECT path, raw FROM library_revisions WHERE path IN ({placeholders}) ORDER BY path', batch):
            yield folder / name.split('/', 1)[1], raw
