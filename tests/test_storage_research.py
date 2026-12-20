"""E2 product write paths, projection parity and failure recovery (local fixtures)."""
import json
import sqlite3

import pytest

import library_retention
from read_metrics import capture
import reading_record_live
import source_favorites
import source_retraction
from storage import library, research
from storage.compare_research import compare
from test_source_retraction import KEY, NOTE, OTHER, card, stored
from test_youdianyisi_net2 import status_fixture
from server import Store
import youdianyisi_cards
import youdianyisi_net
import youdianyisi_net2
import youdianyisi_store as st
import youdianyisi_viewlog


@pytest.fixture
def store(stored):
    instance = Store(stored)
    try:
        assert instance.configure_storage({'action': 'rebuild'})['database_state'] == 'current'
        instance.configure_storage({'storage_backend': 'sqlite'})
        yield instance
    finally:
        instance.close()


def query(store, sql):
    with library.checked(store.root) as (db, reason, _):
        assert reason is None
        return db.execute(sql).fetchall()


def lookup(key):
    return {'title': key, 'kind': 'article'}


def test_dual_write_graph_cards_relations_and_record(store):
    root = store.root
    status_fixture(root)
    st.write_json(st.path(root, 'short_names_machine.json'), {'M02': '别名'})
    st.write_json(st.path(root, 'attach', '2026-12-13.json'), {'result': {'status': 'DONE'}})
    card(root, OTHER, 'other-point')
    old_card = st.read_json(youdianyisi_cards.card_path(root, OTHER))
    st.write_json(st.path(root, 'cards-history', 'archived.json'), old_card)
    card(root, OTHER, 'other-point-new')
    record = {'key': OTHER, 'title': '示例', 'up': [{'qid': 'M02', 'answer': {'text': '正文'}}],
              'source_revision': 'rev', 'version': 'v3.5', 'model': 'fake', 'generated_at': 'now'}
    reading_record_live.write_json(reading_record_live.record_path(root, OTHER), record)
    reading_record_live.keep_history(root, OTHER, record)
    with capture() as metrics:
        result = store.research_read(lambda: reading_record_live.records(root))
    assert 'storage_sqlite' in metrics and result[OTHER] == record
    assert query(store, "SELECT short_name FROM questions WHERE question_id='M02'") == [('别名',)]
    assert query(store, "SELECT COUNT(*) FROM points WHERE source_record LIKE '/pool_pids/%'") == [(6,)]
    assert query(store, "SELECT state FROM question_points WHERE question_id='M02'") == [('AI_INTERPRETATION',)]
    assert query(store, "SELECT verdict FROM net_relations ORDER BY ordinal") == [('成立',), ('牵强',), ('成立',)]
    assert query(store, "SELECT COUNT(*) FROM net_runs WHERE kind='attach'") == [(2,)]
    assert query(store, "SELECT tier FROM card_points WHERE card_point_id='other-point'") == [('有意思',)]
    assert query(store, "SELECT tier FROM card_points WHERE card_point_id='other-point-new'") == [('有意思',)]
    assert query(store, "SELECT DISTINCT source_revision, contract, model FROM reading_records") == [('rev', 'v3.5', 'fake')]
    counts, differences = compare(store.root)
    assert counts['card_history'] == counts['reading_history'] == 1
    assert differences == []


def test_retract_and_undo_sync_net_receipts_and_cards(store):
    root = store.root
    receipts = root / 'backups/retract'
    receipts.mkdir(parents=True)
    (receipts / 'README.txt').write_text('fixture alongside receipt directories')
    path = youdianyisi_net.net_path(root)
    original = path.read_bytes()
    with store.lock:
        entry = source_retraction.change(root, KEY, 'retract', note=NOTE)
    assert store.research_read(lambda: source_retraction.keys(root)) == {KEY}
    assert store.research_read(lambda: youdianyisi_cards.cards_for(root, KEY)) is None
    assert query(store, "SELECT json_extract(raw_json, '$.note') FROM decision_history "
                        "WHERE source_path LIKE '%/receipt.json'") == [(NOTE,)]
    assert compare(store.root)[1] == []
    with store.lock:
        source_retraction.change(root, KEY, 'undo', expected=entry['undo'])
    assert path.read_bytes() == original
    assert store.research_read(lambda: source_retraction.keys(root)) == set()
    assert query(store, "SELECT json_extract(raw_json, '$.action') FROM decision_history "
                        "WHERE source_path LIKE '%/receipt.json' ORDER BY source_path") == [('retract',), ('undo',)]
    assert compare(store.root)[1] == []


def test_favorite_undo_and_retention_both_backends(store):
    root = store.root
    key = "favorite-only"
    assert key not in library_retention.signals_for(root).forever
    with store.lock:
        store.favorite_changes.apply(root, key, 'add', lookup)
        original = source_favorites.load(root)
        ticket = store.favorite_changes.apply(root, key, 'remove', lookup)
    assert store.research_read(lambda: source_favorites.load(root)) == {}
    assert query(store, "SELECT count(*) FROM decision_history WHERE kind='favorite'") == [(1,)]
    with store.lock:
        store.favorite_changes.apply(root, key, 'undo', lookup, undo=ticket)
    assert store.research_read(lambda: source_favorites.load(root)) == original
    for backend in ('json', 'sqlite'):
        store.configure_storage({'storage_backend': backend})
        with capture() as metrics:
            signals = library_retention.signals_for(root)
        assert ('storage_sqlite' in metrics) == (backend == 'sqlite')
        assert library_retention.tier({"_key": key}, signals, None) == library_retention.FOREVER
    assert compare(store.root)[1] == []


def test_net_snapshot_rollback_and_external_edit_recovery(store):
    root = store.root
    path = youdianyisi_net.net_path(root)
    snapshot = st.read_json(path)
    changed = {**snapshot, 'mechanisms': [], 'pool_pids': {}}
    st.write_json(path, changed)
    assert query(store, 'SELECT count(*) FROM questions') == [(0,)]
    st.write_json(path, snapshot)
    assert compare(store.root)[1] == []
    assert query(store, 'SELECT count(*) FROM questions') == [(2,)]
    path.write_text(json.dumps(changed))
    with capture() as metrics:
        assert store.research_read(lambda: youdianyisi_net2.net2_view(root))['questions'] == []
    assert 'storage_fallback_stale' in metrics
    assert store.configure_storage({'action': 'rebuild'})['database_state'] == 'current'
    assert compare(store.root)[1] == []


def test_mirror_failure_is_atomic_and_uses_json_until_rebuild(store, monkeypatch):
    root = store.root
    replace = research.replace

    def fail(db, *args):
        replace(db, *args)
        raise sqlite3.OperationalError('injected after writing all rows')

    with monkeypatch.context() as patch:
        patch.setattr(research, 'replace', fail)
        card(root, OTHER, 'after-failure')
    assert (root / 'insight.db.stale').exists()
    with sqlite3.connect(root / library.DATABASE) as db:
        assert not db.execute("SELECT item_key FROM cards WHERE item_key=?", (OTHER,)).fetchall()
    with capture() as metrics:
        assert store.research_read(lambda: youdianyisi_cards.cards_for(root, OTHER))['key'] == OTHER
    assert 'storage_fallback_stale' in metrics
    assert store.configure_storage({'action': 'rebuild'})['database_state'] == 'current'
    assert compare(store.root)[1] == []


def test_broken_projection_falls_back(store):
    root = store.root
    with sqlite3.connect(root / library.DATABASE) as db:
        db.execute('DROP TABLE cards')
    with capture() as metrics:
        assert store.research_read(lambda: youdianyisi_cards.cards_for(root, KEY))['key'] == KEY
    assert 'storage_fallback_unavailable' in metrics


def test_test_activity_never_entered_live_tables_even_on_rebuild(store):
    root = store.root
    with store.lock:
        store.favorite_changes.apply(root, OTHER, 'add', lookup, agent_test=True)
        store.favorite_changes.apply(root, OTHER, 'remove', lookup, agent_test=True)
        store.favorite_changes.apply(root, 'alternate', 'add', lookup, agent_test=True)
        source_retraction.change(root, KEY, 'retract', agent_test=True, note=NOTE)
    youdianyisi_viewlog.record(root, {'surface': 'card', 'item': KEY}, agent_test=True)
    for rebuild in (False, True):
        if rebuild:
            store.configure_storage({'action': 'rebuild'})
        for table in ('favorites', 'retractions', 'decision_history', 'view_log'):
            assert query(store, f'SELECT count(*) FROM {table}') == [(0,)]
        with source_retraction.test_view(True), capture() as metrics:
            assert store.research_read(lambda: source_retraction.keys(root)) == {KEY}
            assert store.research_read(lambda: youdianyisi_cards.cards_for(root, KEY)) is None
            assert set(store.research_read(lambda: source_favorites.visible(root, agent_test=True))) == {'alternate'}
        assert 'storage_sqlite' in metrics
        assert compare(store.root)[1] == []


def test_repair_updates_only_changed_import(store, monkeypatch):
    from test_storage_library import publish

    root = store.root
    unchanged = publish(root, 'one')
    edited = publish(root, 'two')
    revision = library._revision
    reads = []

    def track(root, name, mark):
        reads.append(name)
        return revision(root, name, mark)

    with library.checked(root) as (db, reason, _):
        assert reason is None
        assert db is not None
    data = json.loads(edited.read_text())
    data['title'] = 'Externally edited title'
    edited.write_text(json.dumps(data))
    with library.checked(root) as (db, reason, _):
        assert db is None and reason == 'stale'
    monkeypatch.setattr(library, '_revision', track)
    inode = (root / library.DATABASE).stat().st_ino
    assert library.repair(root) == {'import_signatures': 0, 'import_contents': 1, 'research_files': 0}
    assert reads == ['wechat/' + edited.name]
    assert (root / library.DATABASE).stat().st_ino == inode
    assert unchanged.exists()
    assert store.reader({'item': 'WeRSS:two'}, backend='sqlite')['item']['title'] == data['title']


@pytest.mark.parametrize('operation', ['favorite', 'retraction', 'record', 'net'])
def test_e2_json_commit_falls_back_when_mirror_write_fails(store, monkeypatch, operation):
    root = store.root
    connect = library.connect

    def fail_write(path, mode):
        if mode == 'rw':
            raise sqlite3.OperationalError('injected')
        return connect(path, mode)

    with monkeypatch.context() as patch:
        patch.setattr(library, 'connect', fail_write)
        if operation == 'favorite':
            store.favorite_changes.apply(root, KEY, 'add', lookup)
            read = lambda: source_favorites.load(root)
            assert KEY in read()
        elif operation == 'retraction':
            source_retraction.change(root, KEY, 'retract', note=NOTE)
            read = lambda: source_retraction.keys(root)
            assert KEY in read()
        elif operation == 'record':
            path = reading_record_live.record_path(root, KEY)
            reading_record_live.write_json(path, {'key': KEY, 'up': [], 'down': []})
            read = lambda: reading_record_live.read_json(path, None)
            assert read()['key'] == KEY
        else:
            path = st.path(root, 'short_names_machine.json')
            st.write_json(path, {'M01': '新名称'})
            read = lambda: youdianyisi_net2.machine_names(root)
            assert read()['M01'] == '新名称'
        expected = read()
        with capture() as metrics:
            assert store.research_read(read, 'sqlite') == expected
        assert 'storage_fallback_stale' in metrics
        assert (root / 'insight.db.stale').exists()
    library.repair(root)
    with capture() as metrics:
        assert store.research_read(read, 'sqlite') == expected
    assert 'storage_sqlite' in metrics


def test_short_names_sqlite_failure_retries_entire_read(store, monkeypatch):
    original = youdianyisi_net2.short_names
    calls = []

    def short_names(root):
        active = research.active(root) is not None
        calls.append(active)
        if active:
            raise sqlite3.DatabaseError('injected')
        return original(root)

    monkeypatch.setattr(youdianyisi_net2, 'short_names', short_names)
    out = {'up': [{'qid': 'M01', 'reused': True}], 'down': []}
    store.research_read(lambda: reading_record_live.net_questions_view(store.root, out, {}), 'sqlite')
    assert calls == [True, False]


def test_warm_mac_fence_detects_in_place_and_atomic_edits(store, monkeypatch):
    import select

    if not hasattr(select, 'kqueue'):
        pytest.skip('Mac vnode watcher')
    root = store.root
    path = st.path(root, 'short_names_machine.json')
    st.write_json(path, {'M01': '初始'})
    assert library.status(root)['database_state'] == 'current'
    original = library._scan
    scans = []

    def scan(root):
        scans.append(root)
        return original(root)

    monkeypatch.setattr(library, '_scan', scan)
    for _ in range(3):
        assert library.status(root)['database_state'] == 'current'
    assert not scans
    path.write_text('{"M01": "就地编辑"}')
    assert library.status(root)['database_state'] == 'stale'
    library.repair(root)
    assert library.status(root)['database_state'] == 'current'
    replacement = path.with_suffix('.tmp')
    replacement.write_text('{"M01": "替换文件"}')
    replacement.replace(path)
    assert library.status(root)['database_state'] == 'stale'


def test_research_prefetch_keeps_registries_separate(store):
    path = store.root / 'reading-records' / '_questions.json'
    reading_record_live.write_json(path, {'questions': []})
    with library.checked(store.root) as (db, reason, _):
        assert reason is None
        with research.using(store.root, db):
            research.prefetch(store.root, research.RECORD_PATTERN)
            assert reading_record_live.read_json(path, None) == {'questions': []}


def test_library_freshness_ignores_sqlite_shared_memory(store):
    import state_freshness

    root = store.root
    before, _ = state_freshness.fingerprint(root, (), [str(root)])
    shm = root / 'insight.db-shm'
    shm.touch()
    after, _ = state_freshness.fingerprint(root, (), [str(root)])
    assert before == after
    (root / 'ordinary.json').write_text('{}')
    assert state_freshness.fingerprint(root, (), [str(root)])[0] != before
