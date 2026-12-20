"""E2 projection of JSON-owned research records and source decisions."""
from contextlib import closing, contextmanager
from contextvars import ContextVar
from functools import lru_cache, partial
import json
import os
from pathlib import Path
import sqlite3
import stat

from . import library
from .import_json import AI, AGENT, Snapshot, knowledge_state, string
from .input_files import directory, matches, secret_name
from .schema import SCHEMA_VERSION

NET = 'youdianyisi/net.json'
FAVORITES = 'workspace/favorites.json'
CARD_PATTERN = 'youdianyisi/cards/*.json'
CARD_HISTORY = 'youdianyisi/cards-history/*.json'
RECORD_PATTERN = 'reading-records/*.json'
RECORD_HISTORY = 'reading-records/history/*.json'
RETRACTION_HISTORY = 'backups/retract/*/receipt.json'
GRAPH_INPUTS = (NET, CARD_PATTERN, 'youdianyisi/short_names.json', 'youdianyisi/short_names_machine.json')
GRAPH_TABLES = ('questions', 'points', 'question_points')
FAVORITE_HISTORY = 'backups/favorites/*/favorites.json'
# This allowlist is shared by the rebuild, the read fence and the write hooks.
DOCUMENTS = {
    NET: 'source_documents',
    'youdianyisi/short_names.json': 'source_documents',
    'youdianyisi/short_names_machine.json': 'source_documents',
    RECORD_PATTERN: 'reading_records',
    RECORD_HISTORY: 'reading_records',
    'reading-records/_questions.json': 'source_documents',
    'reading-records/_standing.json': 'source_documents',
    CARD_PATTERN: 'cards',
    CARD_HISTORY: 'cards',
    'youdianyisi/attach/*.json': 'net_runs',
    'youdianyisi/integrate/*.json': 'net_runs',
}
TABLES = ('source_documents', 'cards', 'card_points', 'questions', 'points', 'question_points',
          'reading_records', 'net_runs', 'net_relations', 'favorites', 'retractions',
          'decision_history', 'research_manifest')
_current = ContextVar('research_sqlite', default=None)
encode = partial(json.dumps, ensure_ascii=False, allow_nan=False)


def _paths(root, pattern, watched=None):
    """Expand only approved patterns, with no symlink traversal."""
    parts = Path(pattern).parts

    def scan(parent, remaining):
        part, *rest = remaining
        try:
            with directory(root / parent) as fd:
                if watched is not None:
                    watched.update(root / p for p in (parent, *parent.parents))
                if '*' in part:
                    with os.scandir(fd) as entries:
                        names = [entry.name for entry in entries if not rest or entry.is_dir(follow_symlinks=False)]
                else:
                    names = [part]
                for name in names:
                    if secret_name(name) or not matches(name, part):
                        continue
                    if rest:
                        yield from scan(parent / name, rest)
                    else:
                        try:
                            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
                        except FileNotFoundError:
                            continue
                        yield str(parent / name), library.signature(info)
        except FileNotFoundError:
            if watched is not None:
                for candidate in (parent, *parent.parents):
                    if (root / candidate).is_dir():
                        watched.add(root / candidate)
            return

    prefix = []
    for part in parts[:-1]:
        if '*' in part:
            break
        prefix.append(part)
    yield from scan(Path(*prefix), parts[len(prefix):])


def _read(root, name, mark):
    path = Path(name)
    with directory(root / path.parent) as fd:
        with os.fdopen(os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if library.signature(info) != mark or info.st_nlink != 1 or info.st_size > library.MAX_IMPORT_BYTES:
                raise ValueError('Unsafe or changed research input')
            # Validate regular files before attempting to read their contents.
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('Invalid research input type')
            raw = stream.read(library.MAX_IMPORT_BYTES + 1)
            if library.signature(os.fstat(stream.fileno())) != mark:
                raise OSError('Research input changed during reading')
    return raw


@lru_cache(maxsize=256)
def _live_receipt(root, name, mark):
    return json.loads(_read(root, name, mark)).get('agent_test') is False


def manifest(root, folders=None, files=None):
    marks = {}
    for pattern in (*DOCUMENTS, FAVORITES, FAVORITE_HISTORY, RETRACTION_HISTORY):
        for name, mark in _paths(root, pattern, folders):
            if files is not None:
                files.add(root / name)
            if (pattern in (RECORD_PATTERN, RECORD_HISTORY) and Path(name).name.startswith('_')
                    or pattern == RETRACTION_HISTORY and not _live_receipt(root, name, mark)):
                continue
            marks[name] = mark
            if pattern == RETRACTION_HISTORY:
                for backup, backup_mark in _paths(root, str(Path(name).with_name('net.json')), folders):
                    marks[backup] = backup_mark
                    if files is not None:
                        files.add(root / backup)
    return marks


class ResearchInputs:
    def __init__(self, root, marks, retained=None):
        self.root, self.marks = root, marks
        self.retained = retained or {}

    def paths(self, pattern):
        return sorted(name for name in self.marks if matches(name, pattern))

    def read(self, name):
        raw = self.retained.get(name)
        return raw.encode() if raw is not None else _read(self.root, name, self.marks[name])


class ResearchSnapshot(Snapshot):
    encode = staticmethod(encode)

    def build_rows(self):
        from source_favorites import decode as decode_favorites
        from source_retraction import FIELD

        self.read_cards_and_net()
        self.read_cards(CARD_HISTORY, active=False)
        for pattern in (RECORD_PATTERN, RECORD_HISTORY):
            for name, loc, row in self.records('reading_records', pattern):
                if Path(name).name.startswith('_'):
                    self.document(name, row, 'reading_index')
                else:
                    self.add('reading_records', name, loc, row, knowledge_state(row, AI), item_key=row['key'],
                             source_revision=string(row.get('source_revision')), contract=string(row.get('contract'), row.get('version')),
                             model=string(row.get('model')), status=string(row.get('status')), generated_at=string(row.get('generated_at')))

        # The net document preserves pool and member ordering. Retractions are also
        # indexed separately for consumers that don't need the graph.
        for name, _, row in self.records('source_documents', NET):
            for key, entry in row.get(FIELD, {}).items():
                if knowledge_state(entry, AI) != AGENT:
                    self.rows['retractions'].append(dict(item_key=key, raw_json=encode(entry)))

        for name in self.inputs.paths(FAVORITES):
            for key, row in decode_favorites(self.inputs.read(name), agent_test=False).items():
                self.rows['favorites'].append(dict(item_key=key, raw_json=encode(row)))
        for kind, pattern in (('favorite', FAVORITE_HISTORY), ('retraction', RETRACTION_HISTORY),
                              ('retraction', 'backups/retract/*/net.json')):
            for name, _, row in self.records('decision_history', pattern):
                if kind == 'favorite':
                    decode_favorites(encode(row), agent_test=False)
                if knowledge_state(row, AI) != AGENT:
                    self.rows['decision_history'].append(dict(source_path=name, kind=kind, raw_json=encode(row)))

        for kind in ('attach', 'integrate'):
            for name, _, row in self.records('net_runs', f'youdianyisi/{kind}/*.json'):
                self.rows['net_runs'].append(dict(source_path=name, kind=kind, raw_json=encode(row)))
                for index, relation in enumerate(row.get('relations') or []):
                    self.rows['net_relations'].append(dict(
                        source_path=name, ordinal=index, question_a=relation.get('a'), question_b=relation.get('b'),
                        verdict=(relation.get('check') or {}).get('verdict'), raw_json=encode(relation)))

        # Source-level parse/IO errors must not turn a partial rebuild into a current mirror.
        missing = {issue['path'] for issue in self.issues if issue['record'] == '$'}
        if missing:
            raise ValueError('Research document could not be mirrored')


def replace(db, root, marks):
    previous = dict(db.execute('SELECT path, signature FROM research_manifest'))
    changed = {name for name in previous.keys() | marks.keys() if previous.get(name) != marks.get(name)}
    count = len(changed)
    retained = {}
    graph = any(matches(name, pattern) for name in changed for pattern in GRAPH_INPUTS)
    if graph:
        # Point projections refer to other files' cards and names; replace them as a unit.
        related = {name for name in previous.keys() | marks.keys()
                   if any(matches(name, pattern) for pattern in GRAPH_INPUTS)}
        # Recompute dependent rows using the validated copies of unchanged documents.
        for table in ('cards', 'source_documents'):
            retained.update((name, raw) for name, raw in db.execute(f'SELECT source_path, raw_json FROM {table}')
                            if name in related and name not in changed)
        changed.update(related)
    if not changed:
        return 0
    selected = {name: marks[name] for name in sorted(changed & marks.keys())}
    snapshot = ResearchSnapshot(ResearchInputs(root, selected, retained))
    snapshot.build_rows()
    db.execute('PRAGMA defer_foreign_keys = ON')
    if graph:
        for table in reversed(GRAPH_TABLES):
            db.execute(f'DELETE FROM {table}')
        db.execute('DELETE FROM retractions')
    if FAVORITES in changed:
        db.execute('DELETE FROM favorites')
    params = [(name,) for name in sorted(changed)]
    for table in ('source_documents', 'cards', 'card_points', 'reading_records',
                  'net_relations', 'net_runs', 'decision_history'):
        db.executemany(f'DELETE FROM {table} WHERE source_path = ?', params)
    snapshot.insert_rows(db, TABLES)
    db.executemany('DELETE FROM research_manifest WHERE path = ?', params)
    db.executemany('INSERT INTO research_manifest VALUES (?, ?)', selected.items())
    return count


def sync(root):
    """Mirror an already committed JSON change while the caller owns its write lock."""
    verified_root, acquired = None, False
    try:
        verified_root = root = library.absolute_root(root)
        path = root / library.DATABASE
        if not path.exists(follow_symlinks=False) and not (root / (library.DATABASE + '.lock')).exists(follow_symlinks=False):
            return
        with library.database_lock(root, exclusive=True):
            acquired = True
            if not path.exists(follow_symlinks=False):
                return
            try:
                with closing(library.connect(path, 'rw')) as db:
                    if db.execute('PRAGMA user_version').fetchone() != (SCHEMA_VERSION,):
                        raise sqlite3.DatabaseError('Research schema needs rebuilding')
                    db.execute('PRAGMA foreign_keys = ON')
                    db.execute('PRAGMA secure_delete = ON')
                    for _ in range(3):
                        marks = manifest(root)
                        try:
                            with db:
                                db.execute('BEGIN IMMEDIATE')
                                replace(db, root, marks)
                                if manifest(root) != marks:
                                    raise OSError('Research files changed during mirror update')
                            break
                        except OSError:
                            if manifest(root) == marks:
                                raise
                    else:
                        raise OSError('Research files kept changing during mirror update')
            except Exception:
                library._mark_stale(root)
                raise
    except Exception as exc:
        if verified_root is not None and not acquired:
            try:
                library._mark_stale(verified_root)
            except (OSError, ValueError):
                # The read fence still rejects a changed canonical manifest.
                pass
        library.log.warning('Research SQLite update failed (%s); JSON remains authoritative', type(exc).__name__)


def sync_document(path):
    path = Path(path)
    for pattern in DOCUMENTS:
        depth = len(Path(pattern).parts)
        if len(path.parts) >= depth and matches(str(Path(*path.parts[-depth:])), pattern) and not secret_name(path.name):
            # The production registry files have exact patterns. Other _ files are not records.
            if pattern in (RECORD_PATTERN, RECORD_HISTORY) and path.name.startswith('_'):
                continue
            sync(path.parents[depth - 1])
            return


@contextmanager
def using(root, db):
    view = None
    if db is not None:
        view = (Path(root).absolute(), db, db.research_marks, {})
    token = _current.set(view)
    try:
        yield
    finally:
        _current.reset(token)


def active(root):
    current = _current.get()
    return current if current is not None and Path(root).absolute() == current[0] else None


def active_for_path(path):
    view = _current.get()
    return view if view is not None and path.is_relative_to(view[0]) else None


@lru_cache(maxsize=4096)
def _document_table(name):
    for pattern, table in DOCUMENTS.items():
        if matches(name, pattern):
            if pattern == RECORD_PATTERN and Path(name).name.startswith('_'):
                continue
            return table
    return None


def read(path, default, read_json):
    current = _current.get()
    if current is None:
        return read_json(path, default)
    root, db, marks, cache = current
    try:
        name = str(Path(path).absolute().relative_to(root))
    except ValueError:
        return read_json(path, default)
    table = _document_table(name)
    if table is None:
        return read_json(path, default)
    if name not in marks:
        return default
    if name in cache:
        return cache[name]
    row = db.execute(f'SELECT raw_json FROM {table} WHERE source_path = ?', (name,)).fetchone()
    if row is None:
        raise sqlite3.DatabaseError('Missing research mirror document')
    cache[name] = _decode(row[0])
    return cache[name]


def _decode(raw):
    try:
        return json.loads(raw)
    except (TypeError, ValueError) as exc:
        raise sqlite3.DatabaseError('Invalid research mirror document') from exc


def prefetch(root, pattern):
    """Load a net projection's documents with one range query per directory."""
    view = active(root)
    if view is None:
        return
    _, db, marks, cache = view
    prefix = pattern.removesuffix('*.json')
    table = DOCUMENTS[pattern]
    names = {name for name in marks if name.startswith(prefix)
             and '/' not in name[len(prefix):] and name not in cache and _document_table(name) == table}
    if not names:
        return
    upper = prefix[:-1] + chr(ord(prefix[-1]) + 1)
    for name, raw in db.execute(f'SELECT source_path, raw_json FROM {table} '
                                'WHERE source_path >= ? AND source_path < ?', (prefix, upper)):
        if name in names:
            cache[name] = _decode(raw)
            names.remove(name)
    if names:
        raise sqlite3.DatabaseError('Missing research mirror document')


def documents(root, pattern):
    """Ordered paths and lazy reads for a mirrored directory, or None in JSON mode."""
    current = active(root)
    if current is None:
        return None
    base, _, marks, _ = current
    return sorted(base / name for name in marks if matches(name, pattern))


def decisions(root, table):
    current = active(root)
    if current is None:
        return None
    _, db, _, _ = current
    return {key: _decode(raw) for key, raw in db.execute(f'SELECT item_key, raw_json FROM {table} ORDER BY rowid')}


def revision_db(root):
    current = active(root)
    return current[1] if current is not None else None


def retention_favorites(root):
    """Retention protects live favorites under either setting, including on failure."""
    from read_metrics import stage
    from source_favorites import load

    if active(root) is not None or library.backend(root) != 'sqlite':
        return load(root)
    with stage('storage_check'), library.checked(root) as (db, reason, _):
        if db is not None:
            try:
                with stage('storage_sqlite'), using(root, db):
                    return load(root)
            except sqlite3.Error:
                reason = 'unavailable'
    with stage('storage_fallback_' + reason):
        return load(root)
