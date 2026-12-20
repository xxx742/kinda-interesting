from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, closing
import json
from pathlib import Path
import sqlite3

import pytest

from read_metrics import capture
from storage import library
from storage.compare import compare
from storage.import_json import build_library
from test_library_retention import NOW, item
from server import Store, make_server
import reader_settings
from wechat_acquisition import atomic_json
import library_retention


@pytest.fixture
def library_store(tmp_path):
    store = Store(tmp_path)
    try:
        yield store
    finally:
        store.close()


def publish(root, key):
    path = root / 'imports' / 'wechat' / (key + '.json')
    atomic_json(path, item(key), root)
    return path


@pytest.mark.parametrize('installed_skeleton', [False, True])
def test_fresh_server_persists_sqlite_at_startup(tmp_path, installed_skeleton):
    root = tmp_path / 'private-data'
    if installed_skeleton:
        for folder in ('workspace/events', 'imports/wechat', 'imports/podcast',
                       'imports/books', 'insight-results', 'local-auth'):
            (root / folder).mkdir(parents=True)
    for _ in range(2):
        with make_server(root, 0) as server:
            try:
                assert reader_settings.load(root)['storage_backend'] == 'sqlite'
                assert server.store.storage()['database_state'] == 'current'
                with capture() as metrics:
                    assert not json.loads(server.store.library_state('test')[0]['body'])['items']
                assert 'storage_sqlite' in metrics
            finally:
                server.store.close()


def test_existing_json_library_keeps_default_then_switches_with_no_differences(tmp_path):
    root = tmp_path / 'private-data'
    publish(root, 'one')
    with make_server(root, 0) as server:
        store = server.store
        try:
            assert 'storage_backend' not in reader_settings.load(root)
            assert store.storage()['storage_backend'] == 'json'
            store.configure_storage({'action': 'rebuild'})
            for mode in ('sqlite', 'json'):
                store.configure_storage({'storage_backend': mode})
                assert store.storage()['storage_backend'] == mode
                assert compare(store)['differences'] == []
        finally:
            store.close()


def test_backend_switch_and_first_use(library_store):
    store = library_store
    publish(store.root, 'one')
    with capture() as default:
        baseline = json.loads(store.library_state('test')[0]['body'])['items']
    assert 'storage_json' in default
    assert library.status(store.root)['database_state'] == 'missing'
    with pytest.raises(ValueError):
        store.configure_storage({'storage_backend': 'unknown'})
    store.configure_storage({'storage_backend': 'sqlite'})
    assert library.backend(store.root) == 'sqlite'
    with capture() as missing:
        assert json.loads(store.library_state('test')[0]['body'])['items'] == baseline
    assert 'storage_fallback_missing' in missing
    with capture() as sqlite:
        assert json.loads(store.library_state('test')[0]['body'])['items'] == baseline
    assert 'storage_sqlite' in sqlite
    store.configure_storage({'storage_backend': 'json'})
    with capture() as switched:
        store.reader({'item': 'WeRSS:one'})
    assert 'storage_json' in switched


def test_dual_write_creates_and_updates_retention_stub(library_store):
    store = library_store
    store.configure_storage({'action': 'rebuild'})
    source = publish(store.root, 'one')
    initial = store.reader({'item': 'WeRSS:one'}, backend='sqlite')['item']
    assert initial['content']['text'] == item('one')['content']['text']

    outcome = library_retention.prune(store.root, preview=False, now=NOW)
    assert outcome['items'] == 1 and outcome['bytes'] > 0
    with capture() as metrics:
        stub = store.reader({'item': 'WeRSS:one'}, backend='sqlite')['item']
    assert 'storage_sqlite' in metrics
    assert stub == store.reader({'item': 'WeRSS:one'}, backend='json')['item']
    assert stub['content']['text'] == '' and stub['retention']['tier'] == '30'
    with library.checked(store.root) as (db, reason, _):
        assert reason is None
        raw, = db.execute('SELECT raw FROM library_revisions').fetchone()
        assert raw == source.read_bytes()


def test_sqlite_write_failure_leaves_json_and_persists_stale(library_store, monkeypatch, caplog):
    store = library_store
    store.configure_storage({'action': 'rebuild'})
    store.configure_storage({'storage_backend': 'sqlite'})
    connect = library.connect

    def fail_write(path, mode):
        if mode == 'rw' and path.name == library.DATABASE:
            raise sqlite3.OperationalError('injected write failure')
        return connect(path, mode)

    monkeypatch.setattr(library, 'connect', fail_write)
    source = publish(store.root, 'one')
    assert json.loads(source.read_text()) == item('one')
    assert 'Library SQLite update failed' in caplog.text
    assert library.status(store.root)['database_state'] == 'stale'
    with capture() as metrics:
        assert store.search('Searchable headline')[0]['item_key'] == 'WeRSS:one'
    assert 'storage_fallback_stale' in metrics
    store.configure_storage({'action': 'rebuild'})
    assert library.status(store.root)['database_state'] == 'current'


def test_external_edit_and_corrupt_database_fall_back(library_store):
    store = library_store
    source = publish(store.root, 'one')
    store.configure_storage({'action': 'rebuild'})
    updated = {**item('one'), 'title': 'Externally changed'}
    source.write_text(json.dumps(updated))
    with capture() as metrics:
        assert store.reader({'item': 'WeRSS:one'}, backend='sqlite')['item']['title'] == updated['title']
    assert 'storage_fallback_stale' in metrics
    (store.root / library.DATABASE).write_bytes(b'Broken database')
    with capture() as metrics:
        assert store.search('Externally changed', backend='sqlite')
    assert 'storage_fallback_unavailable' in metrics


def test_shadow_compare_detects_injected_difference(library_store):
    store = library_store
    publish(store.root, 'one')
    store.configure_storage({'action': 'rebuild'})
    assert compare(store)['differences'] == []
    raw = json.dumps({**item('one'), 'title': 'Different title'}).encode()
    with sqlite3.connect(store.root / library.DATABASE) as db:
        db.execute('UPDATE library_revisions SET raw=?', (raw,))
    result = compare(store)
    assert result['queries'] == 20
    assert 'list:items' in result['differences']
    assert 'reader:WeRSS:one' in result['differences']


def test_secret_named_import_is_never_mirrored(library_store):
    root = library_store.root
    regular = publish(root, 'one')
    # A fake import with a reserved filename, containing only ordinary test data.
    reserved = publish(root, 'rss-credential')
    key = 'wechat/rss-credential.json'
    marks = library.manifest(root)
    assert key not in marks
    with closing(sqlite3.connect(':memory:')) as db:
        db.deserialize(build_library(root, {**marks, key: library.signature(reserved.stat())}))
        assert db.execute('SELECT path FROM library_revisions').fetchall() == [('wechat/one.json',)]

    library.rebuild(root)
    library.sync_revision(root, reserved)
    with library.checked(root) as (db, reason, _):
        assert reason is None
        assert db.execute('SELECT path, raw FROM library_revisions').fetchall() == [
            ('wechat/one.json', regular.read_bytes())]


@pytest.mark.parametrize('bad_path', ['outside', 'unmatched', 'symlink', 'symlink-parent', 'invalid'])
def test_unmatched_sync_path_marks_database_stale(library_store, bad_path, caplog):
    root = library_store.root
    revision = publish(root, 'one')
    library.rebuild(root)
    if bad_path == 'outside':
        path = root.parent / 'outside.json'
    elif bad_path == 'unmatched':
        path = root / 'imports' / 'unknown.json'
    elif bad_path == 'symlink':
        path = revision.with_name('linked.json')
        path.symlink_to(revision)
    elif bad_path == 'symlink-parent':
        alias = root / 'alias'
        alias.symlink_to(root / 'imports')
        path = alias / 'wechat' / revision.name
    else:
        path = None

    library.sync_revision(root, path)
    assert library.status(root)['database_state'] == 'stale'
    assert 'Library SQLite update failed' in caplog.text


@pytest.mark.parametrize('corrupt', [False, True])
def test_rebuild_recovers_with_orphaned_sidecars(library_store, corrupt):
    store = library_store
    publish(store.root, 'one')
    database = store.root / library.DATABASE
    if corrupt:
        database.write_bytes(b'Broken database')
    leftovers = [database.with_name(database.name + suffix) for suffix in ('-journal', '-wal', '-shm')]
    for path in leftovers:
        path.write_bytes(b'Orphaned sidecar')

    assert store.configure_storage({'action': 'rebuild'})['database_state'] == 'current'
    assert not list(store.root.glob('.insight-*.db*'))
    assert not leftovers[0].exists()
    with library.checked(store.root) as (db, reason, _):
        assert reason is None
        assert db.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert db.execute('SELECT path FROM library_revisions').fetchall() == [('wechat/one.json',)]
    for path in leftovers[1:]:
        assert not path.exists() or path.read_bytes() != b'Orphaned sidecar'


def test_sync_commits_while_library_read_holds_its_snapshot(library_store):
    root = library_store.root
    publish(root, 'one')
    library.rebuild(root)
    with ThreadPoolExecutor(max_workers=1) as executor:
        with library.checked(root) as (db, reason, _):
            assert reason is None
            assert db.execute('PRAGMA journal_mode').fetchone() == ('wal',)
            assert db.execute('PRAGMA busy_timeout').fetchone() == (10_000,)
            executor.submit(publish, root, 'two').result(timeout=5)
            assert db.execute('SELECT path FROM library_revisions').fetchall() == [('wechat/one.json',)]
        with closing(library.connect(root / library.DATABASE, 'rw')) as db:
            assert db.execute('PRAGMA busy_timeout').fetchone() == (10_000,)
        with library.checked(root) as (db, reason, _):
            assert reason is None
            assert db.execute('SELECT path FROM library_revisions ORDER BY path').fetchall() == [
                ('wechat/one.json',), ('wechat/two.json',)]
    assert not (root / (library.DATABASE + '.stale')).exists()


def test_sync_tolerates_sidecar_disappearing_during_connection(library_store, monkeypatch):
    root = library_store.root
    library.rebuild(root)
    wal = root / (library.DATABASE + '-wal')
    wal.touch(mode=0o600)
    identity = library.database_identity

    def remove_empty_wal(path):
        if path == wal:
            path.unlink()
        return identity(path)

    with monkeypatch.context() as patch:
        patch.setattr(library, 'database_identity', remove_empty_wal)
        publish(root, 'one')
    assert library.status(root)['database_state'] == 'current'


def test_relative_root_and_revision_paths_stay_under_data_root(library_store, monkeypatch):
    root = library_store.root
    monkeypatch.chdir(root.parent)
    guarded_directory = library.directory

    @contextmanager
    def scoped_directory(path):
        assert path.is_absolute()
        assert path.resolve().is_relative_to(root)
        with guarded_directory(path) as fd:
            yield fd

    monkeypatch.setattr(library, 'directory', scoped_directory)
    relative = Path(root.name)
    publish(relative, 'one')
    assert set(library.manifest(relative)) == {'wechat/one.json'}
    library.rebuild(relative)
    revision = publish(relative, 'two')
    library.sync_revision(relative, revision.absolute())
    with library.checked(relative) as (db, reason, _):
        assert reason is None
        assert db.execute('SELECT count(*) FROM library_revisions').fetchone() == (2,)
    assert library.backend(relative) == 'json'
    assert library.status(relative)['database_state'] == 'current'


def test_shadow_compare_detects_editorial_and_focus_record_differences(library_store, monkeypatch):
    store = library_store
    publish(store.root, 'one')
    library.rebuild(store.root)
    original = store.library_state

    def changed_state(token, *, backend):
        entry, cache = original(token, backend=backend)
        state = json.loads(entry['body'])
        state['editorial'] = {'picks': [backend]}
        state['focus_brief'] = {'record': {'selection': [backend]}}
        return {**entry, 'body': json.dumps(state)}, cache

    monkeypatch.setattr(store, 'library_state', changed_state)
    assert compare(store)['differences'] == ['list:editorial', 'list:focus_brief.record']
