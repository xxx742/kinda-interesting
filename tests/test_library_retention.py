from paths import DATA_ROOT
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import threading

import pytest

import library_retention as lr
import storage_cleanup
import youdianyisi_viewlog as views
from daily_brief import admission
from refresh import Refresh
from server import Store

NOW = datetime(2026, 12, 12, 12, tzinfo=timezone.utc)


def put(root, path, value):
    path = root / path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')
    return path


def item(key, age=100):
    text = 'An example paragraph with original evidence. ' * 60
    return {'schema_version': '1.0', 'id': key, 'kind': 'article', 'title': 'Searchable headline ' + key,
            'source': {'system': 'WeRSS', 'url': 'https://example.test/' + key, 'name': 'Publisher',
                       'published_at': '2020-01-01', 'captured_at': (NOW - timedelta(days=age)).isoformat(),
                       'record_id': key},
            'content': {'text': text, 'sha256': sha256(text.encode()).hexdigest()},
            'access': {'status': 'full', 'reason': ''}, 'evidence': [],
            'recommendation': {'priority': 'CANNOT_ASSESS', 'reasons': [], 'evidence_ids': [], 'method': ''},
            'processing': {'status': 'complete', 'limitations': [], 'is_fixture': False}}


def imported(root, key, age=100, suffix=''):
    return put(root, f'imports/wechat/{key}{suffix}.json', item(key, age))


def test_tiers_and_upgrades():
    row = item('story', 80)
    keys = frozenset({'WeRSS:story'})
    assert lr.tier(row, lr.Signals(), NOW) == '30'
    assert lr.tier(row, lr.Signals(recommended=keys), NOW) == '90'
    assert lr.tier(row, lr.Signals(opened=keys), NOW) == '90'
    assert lr.tier(row, lr.Signals(forever=keys, opened=keys), NOW) == 'forever'


def test_tier_signals_and_agent_view_cutoff(tmp_path):
    keys = [f'WeRSS:{name}' for name in ('deep', 'net', 'pending', 'saved', 'interested', 'pick',
                                        'focus', 'old', 'test', 'unknown', 'open')]
    deep, net, pending, saved, interested, pick, focus, old, test, unknown, opened = keys
    put(tmp_path, 'reading-records/deep.json', {'key': deep})
    put(tmp_path, 'youdianyisi/net.json',
        {'mechanisms': [{'members': [{'key': net}]}], 'pool_pids': {'x': {'key': pending}}})
    put(tmp_path, 'workspace/saved-analyses/saved.json', {'item': saved})
    put(tmp_path, 'workspace/events/1.json', {'item': interested, 'action': 'feedback', 'text': 'interested'})
    put(tmp_path, 'editorial/batches/brief-abc.json', {'status': 'PUBLISHED', 'picks': [{'item_key': pick}]})
    put(tmp_path, 'focus-brief/selections/a.json', {'origin': {'kind': 'MODEL_RUN'},
                                                     'selection': {'top': [{'item_key': focus}]}})
    views.record(tmp_path, {'surface': 'reader_tab', 'item': old}, now='2026-12-11T09:19:59Z')
    views.record(tmp_path, {'surface': 'reader_tab', 'item': test}, agent_test=True, now=views.CLEAN_SINCE)
    with views.path(tmp_path).open('a') as log:
        log.write(json.dumps({'surface': 'reader_tab', 'item': unknown, 'agent_test_unknown': True,
                              'at': views.CLEAN_SINCE}) + '\n')
    views.record(tmp_path, {'surface': 'reader_tab', 'item': opened}, now=views.CLEAN_SINCE)
    views.record(tmp_path, {'surface': 'library', 'item': pending}, now=views.CLEAN_SINCE)
    assert lr.signals_for(tmp_path) == lr.Signals(frozenset({deep, net, saved, interested}),
                                                  frozenset({pick, focus}), frozenset({opened}))


def test_prune_backup_stubs_title_search_and_idempotence(tmp_path):
    recent = imported(tmp_path, 'recent', 29)
    old = imported(tmp_path, 'old', 30)
    picked = imported(tmp_path, 'picked', 90)
    protected = imported(tmp_path, 'saved', 100)
    batch = imported(tmp_path, 'batch', 100)
    put(tmp_path, 'reading-records/history/batch.json', {'key': 'WeRSS:batch', 'batch': 'batch-1'})
    before = {p: p.read_bytes() for p in (recent, old, picked, protected, batch)}
    put(tmp_path, 'workspace/events/0000000001.json',
        {'version': 1, 'item': 'WeRSS:saved', 'source_revision': 'a', 'source_title': 'Saved',
         'action': 'feedback', 'text': 'saved', 'at': '2026-12-11T10:00:00Z'})
    put(tmp_path, 'editorial/batches/brief-abc.json',
        {'status': 'PUBLISHED', 'picks': [{'item_key': 'WeRSS:picked'}]})
    for key in ('old', 'picked'):
        put(tmp_path, f'insight-results/quick-{key}.json',
            {'item_key': 'WeRSS:' + key, 'content_sha256': item(key)['content']['sha256'],
             'status': 'SUCCESS', 'method_version': 'daily-brief-screen-v1', 'quick_insight': 'Existing overview'})
    untouched = {put(tmp_path, path, {'keep': 'user writing'}):
                 b'{"keep": "user writing"}' for path in
                 ('model-usage.jsonl', 'youdianyisi/cards/a.json', 'workspace/notes/a.json')}
    preview = lr.prune(tmp_path, now=NOW)
    assert preview['items'] == 2 and preview['tiers'] == {'forever': 2, '90': 1, '30': 2}
    assert not (tmp_path / lr.BACKUP_DIR).exists()
    assert all(p.read_bytes() == raw for p, raw in before.items())
    backup = tmp_path / 'backup'
    actual = lr.prune(tmp_path, now=NOW, preview=False, backup=backup, expected=preview['preview_id'])
    internal_backup = tmp_path / lr.BACKUP_DIR / actual.pop('backup_run')
    assert actual == preview
    for p, level in ((old, '30'), (picked, '90')):
        v = json.loads(p.read_bytes())
        assert v['retention'] == {'tier': level, 'pruned_at': NOW.isoformat(),
                                  'original_url': v['source']['url'], 'bytes': len(before[p])}
        assert v['content']['text'] == '' and v['retention_quick'] == 'Existing overview'
        assert (backup / p.relative_to(tmp_path)).read_bytes() == before[p]
        assert (internal_backup / p.relative_to(tmp_path)).read_bytes() == before[p]
        assert admission(v) == 'INCOMPLETE_CONTENT'
    assert json.loads(old.read_bytes())['source']['name'] == 'Publisher'
    assert json.loads(picked.read_bytes())['source']['name'] == 'Publisher'
    assert all(p.read_bytes() == raw for p, raw in
               {recent: before[recent], protected: before[protected], batch: before[batch], **untouched}.items())
    assert actual['bytes'] == sum(len(before[p]) - p.stat().st_size for p in (old, picked))
    store = Store(tmp_path)
    try:
        from content_search import search
        imports, quarantined, _ = store.imports()
        assert not quarantined
        assert search({'items': imports}, 'Searchable headline old')[0]['item_key'] == 'WeRSS:old'
    finally:
        store.close()
    assert lr.prune(tmp_path, now=NOW, preview=False)['items'] == 0


def test_open_on_day_80_upgrades_from_original_fetch_date(tmp_path):
    imported(tmp_path, 'open', 80)
    imported(tmp_path, 'open', 1, '-revision')
    assert lr.prune(tmp_path, now=NOW)['files'] == 2
    views.record(tmp_path, {'surface': 'reader_tab', 'item': 'WeRSS:open'}, now=views.CLEAN_SINCE)
    assert lr.prune(tmp_path, now=NOW)['files'] == 0
    assert lr.prune(tmp_path, now=NOW + timedelta(days=10))['files'] == 2


def test_never_follows_symlinks(tmp_path):
    root = tmp_path / 'data'
    old = imported(root, 'old')
    outside = imported(tmp_path, 'outside')
    raw = outside.read_bytes()
    old.with_name('linked.json').symlink_to(outside)
    assert lr.prune(root, now=NOW, preview=False)['items'] == 1
    assert outside.read_bytes() == raw and old.with_name('linked.json').is_symlink()
    alias = tmp_path / 'alias'
    alias.symlink_to(root, target_is_directory=True)
    assert lr.prune(alias, now=NOW, preview=False)['error']
    (root / 'workspace').symlink_to(tmp_path, target_is_directory=True)
    assert lr.prune(root, now=NOW, preview=False)['error']


def test_backup_failure_and_stale_preview_do_not_touch_sources(tmp_path):
    old = imported(tmp_path, 'old')
    raw = old.read_bytes()
    preview = lr.prune(tmp_path, now=NOW)
    assert lr.prune(tmp_path, now=NOW, preview=False, expected='stale')['error'] == 'PreviewChanged'
    backup = tmp_path / 'backup'
    backup.mkdir()
    result = lr.prune(tmp_path, now=NOW, preview=False, backup=backup, expected=preview['preview_id'])
    assert result['error'] == 'FileExistsError' and old.read_bytes() == raw
    with patch('library_retention.backup_changes', side_effect=OSError):
        assert lr.prune(tmp_path, now=NOW, preview=False)['error'] == 'OSError'
    assert old.read_bytes() == raw


def test_real_pass_expires_only_old_retention_runs(tmp_path):
    imported(tmp_path, 'old')
    started = lr.prune(tmp_path, now=NOW, preview=False)
    backups = tmp_path / lr.BACKUP_DIR
    old = backups / started['backup_run']
    unrelated = put(tmp_path, 'backups/migration/evidence.json', {'keep': True})
    outside = tmp_path / 'outside'
    outside.mkdir()
    link = backups / ('20200101T000000Z-' + 'a' * 32)
    link.symlink_to(outside, target_is_directory=True)
    assert not lr.prune(tmp_path, now=NOW + timedelta(days=30))['files']
    assert old.is_dir()
    lr.prune(tmp_path, now=NOW + timedelta(days=29, hours=23), preview=False)
    assert old.is_dir()
    imported(tmp_path, 'later', 120)
    later = lr.prune(tmp_path, now=NOW + timedelta(days=30), preview=False)
    assert not old.exists() and (backups / later['backup_run']).is_dir()
    assert outside.is_dir() and link.is_symlink() and unrelated.is_file()


@pytest.mark.parametrize(('module_name', 'folder'), [
    ('podcast_jobs', 'workspace/podcast-processing'),
    ('candidate_clicks', 'candidate/user-clicks'),
])
def test_running_jobs_protect_sources_even_if_started_after_preview(tmp_path, module_name, folder):
    job_module = __import__(module_name)
    src = imported(tmp_path, 'active')
    stale = imported(tmp_path, 'interrupted')
    raw = src.read_bytes()
    job_id = 'a' * 64
    put(tmp_path, f'{folder}/{job_id}.json', {'item': 'WeRSS:active', 'status': 'RUNNING'})
    put(tmp_path, f'{folder}/{"b" * 64}.json', {'item': 'WeRSS:interrupted', 'status': 'RUNNING'})
    before = lr.prune(tmp_path, now=NOW)
    with patch.object(job_module, '_ACTIVE', {job_id}):
        assert lr.prune(tmp_path, now=NOW, preview=False, expected=before['preview_id'])['error'] == 'PreviewChanged'
        out = lr.prune(tmp_path, now=NOW, preview=False)
        assert out['items'] == 1 and out['tiers']['forever'] == 1
        assert src.read_bytes() == raw and json.loads(stale.read_bytes())['retention']
    assert lr.prune(tmp_path, now=NOW)['items'] == 1


@pytest.mark.parametrize('identity_field', ['item_key', 'source_id', 'record_id', 'wire_record_id'])
def test_quick_identities_and_podcast_source_label(tmp_path, identity_field):
    episode = item('episode')
    episode.update(kind='episode', podcast={'show_name': 'The show', 'guid': 'episode'})
    src = put(tmp_path, 'imports/podcast/episode.json', episode)
    source_id = 'WeRSS:episode' if identity_field == 'item_key' else 'episode'
    put(tmp_path, 'insight-results/quick-episode.json',
        {identity_field: source_id, 'status': 'SUCCESS', 'quick_insight': 'Existing overview',
         'content_sha256': episode['content']['sha256']})
    assert lr.prune(tmp_path, preview=False, now=NOW)['items'] == 1
    stub = json.loads(src.read_bytes())
    assert stub['retention_quick'] == 'Existing overview'
    assert stub['source']['name'] == 'Publisher'
    assert stub['podcast']['show_name'] == 'The show'


def test_clone_pruned_versions_with_successful_quick_keep_it():
    base = Path(__file__).resolve().parent
    root = DATA_ROOT
    if (base.parent.name, base.name) != ('.worktrees', 'data-d-retention') or not (root / 'imports/wechat').is_dir():
        pytest.skip('Requires the Package D clone')
    keys = set()
    for row in lr.records(root, 'insight-results', 'quick-*.json'):
        if row.get('status') == 'SUCCESS':
            keys.update(row[field] for field in ('item_key', 'source_id', 'record_id', 'wire_record_id') if row.get(field))
    result = {'tiers': dict.fromkeys(('forever', '90', '30'), 0)}
    planned = [json.loads(c.stub) for c in lr.plan(root, NOW, result)]
    stored = [row for folder in lr.IMPORTS for row in lr.records(root, folder) if row.get('retention')]
    eligible = [row for row in planned + stored if keys.intersection(
        (row['source']['system'] + ':' + row['id'], row['source']['record_id']))]
    assert eligible
    assert all(row.get('retention_quick') for row in eligible)


def test_refresh_cleanup_failure_is_contained_and_switch_is_respected(tmp_path):
    refresh = object.__new__(Refresh)
    refresh.active = {}
    refresh.root = tmp_path
    refresh.store = SimpleNamespace(lock=threading.Lock(), ensure_writable=lambda: None)
    with patch('library_retention.prune') as clean:
        refresh._prune_library()
        clean.assert_not_called()
    from reader_settings import enable_library_retention
    enable_library_retention(tmp_path)
    with patch('library_retention.prune', side_effect=OSError) as clean:
        refresh._prune_library()
        clean.assert_called_once_with(tmp_path, preview=False)
        assert refresh.active['library_retention'] == {'error': 'OSError'}
    with patch('storage_cleanup.storage_rules', return_value={'auto_prune_library_text': False}):
        with patch('library_retention.prune') as clean:
            refresh._prune_library()
            clean.assert_not_called()


def test_manual_cleanup_requires_preview(tmp_path):
    from reader_settings import save

    imported(tmp_path, 'old', 180)
    put(tmp_path, 'workspace/settings.json', {'sources': [], 'storage_rules': {'auto_prune_library_text': True}})
    assert not storage_cleanup.storage_rules(tmp_path)['auto_prune_library_text']
    with pytest.raises(ValueError, match='先预览'):
        save(tmp_path, {'action': 'storage_rules', 'auto_prune_library_text': True,
                        'library_retention_confirmed': True})
    with pytest.raises(ValueError, match='先预览'):
        storage_cleanup.clean_category(tmp_path, 'library_text', confirm=True)
    preview = storage_cleanup.clean_category(tmp_path, 'library_text')
    assert '备份保留 30 天' in preview['preview_text']
    assert not storage_cleanup.storage_rules(tmp_path)['auto_prune_library_text']
    with pytest.raises(ValueError, match='重新预览'):
        storage_cleanup.clean_category(tmp_path, 'library_text', confirm=True, preview_id='stale')
    assert not storage_cleanup.storage_rules(tmp_path)['auto_prune_library_text']
    assert storage_cleanup.clean_category(tmp_path, 'library_text', confirm=True,
                                          preview_id=preview['preview_id'])['files'] == 1
    assert storage_cleanup.storage_summary(tmp_path)['library_retention_confirmed']
    assert storage_cleanup.storage_rules(tmp_path)['auto_prune_library_text']
    with patch('reader_settings.view'):
        save(tmp_path, {'action': 'storage_rules', 'auto_prune_library_text': False})
    imported(tmp_path, 'again', 180)
    preview = storage_cleanup.clean_category(tmp_path, 'library_text')
    storage_cleanup.clean_category(tmp_path, 'library_text', confirm=True, preview_id=preview['preview_id'])
    assert not storage_cleanup.storage_rules(tmp_path)['auto_prune_library_text']
