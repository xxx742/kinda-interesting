"""Source decisions and their boundaries, using temporary data and no model calls."""
from paths import APP_ROOT
import json
from pathlib import Path
import re

import pytest

from content_search import search
import library_retention
import source_favorites as favorites
import source_retraction as retract
from test_library_retention import NOW, imported, item, put


def lookup(key):
    return {'kind': 'article', 'title': '来源 ' + key}


def test_add_remove_undo_keeps_time_and_backs_up(tmp_path):
    changes = favorites.Changes()
    key = 'WeRSS:one'
    assert changes.apply(tmp_path, key, 'add', lookup) is None
    original = favorites.load(tmp_path)[key]
    assert original['item'] == key and original['title'] == '来源 ' + key
    assert changes.apply(tmp_path, key, 'add', lookup) is None
    assert favorites.load(tmp_path)[key] == original
    ticket = changes.apply(tmp_path, key, 'remove', lookup)
    backup = tmp_path / 'backups/favorites' / ticket / favorites.LIVE
    assert json.loads(backup.read_bytes())['items'][key] == original
    assert key not in favorites.load(tmp_path)
    assert changes.apply(tmp_path, key, 'remove', lookup) == ticket
    changes.apply(tmp_path, key, 'undo', lookup, undo=ticket)
    assert favorites.load(tmp_path)[key] == original

    newer = changes.apply(tmp_path, key, 'remove', lookup)
    with pytest.raises(ValueError, match='无法撤销'):
        changes.apply(tmp_path, key, 'undo', lookup, undo=ticket)
    changes.apply(tmp_path, key, 'undo', lookup, undo=newer)
    assert favorites.load(tmp_path)[key] == original


def test_search_partitions_without_changing_rank_within_each_group():
    def doc(id_, title, publisher):
        row = item(id_)
        return {**row, '_key': id_, 'title': title, 'source': {**row['source'], 'name': publisher}}

    corpus = {'items': [doc('a', 'Needle in title', 'News'), doc('b', 'Needle', 'Other'),
                        doc('c', 'Ordinary heading', 'Needle'), doc('d', 'Ordinary heading', 'Needle')]}
    original = [row['item_key'] for row in search(corpus, 'Needle')]
    preferred = {'a', 'd'}
    ranked = search(corpus, 'Needle', favorite_keys=preferred)
    assert [row['item_key'] for row in ranked] == (
        [key for key in original if key in preferred]+[key for key in original if key not in preferred])
    assert [row['favorite'] for row in ranked] == [True, True, False, False]
    assert search(corpus, 'Needle', {'favorites': '1'}, favorite_keys=preferred) == ranked[:2]


def test_favorite_is_keep_forever_and_retains_source_quick_deep(tmp_path):
    favorite = imported(tmp_path, 'favorite', 900)
    control = imported(tmp_path, 'control', 900)
    quick = put(tmp_path, 'insight-results/quick-favorite.json',
                {'item_key': 'WeRSS:favorite', 'quick_insight': '既有速览'})
    key = 'WeRSS:favorite'
    changes = favorites.Changes()
    changes.apply(tmp_path, key, 'add', lookup)
    assert library_retention.tier(item('favorite'), library_retention.signals_for(tmp_path), NOW) == 'forever'
    before = {path: path.read_bytes() for path in (favorite, quick)}
    out = library_retention.prune(tmp_path, preview=False, now=NOW)
    assert out['items'] == 1
    assert json.loads(control.read_bytes()).get('retention')
    assert all(path.read_bytes() == raw for path, raw in before.items())

    deep = put(tmp_path, 'reading-records/favorite.json', {'key': key, 'text': '既有读透'})
    original = deep.read_bytes()
    assert library_retention.prune(tmp_path, preview=False, now=NOW)['items'] == 0
    assert deep.read_bytes() == original


def test_retraction_and_favorite_refuse_each_other(tmp_path):
    key = 'WeRSS:one'
    changes = favorites.Changes()
    changes.apply(tmp_path, key, 'add', lookup)
    with pytest.raises(ValueError, match='已收藏，先取消收藏再退回'):
        retract.change(tmp_path, key, 'retract')
    ticket = changes.apply(tmp_path, key, 'remove', lookup)
    result = retract.change(tmp_path, key, 'retract')
    for action in ('add', 'undo'):
        with pytest.raises(ValueError, match='已退回，先撤销退回再收藏'):
            changes.apply(tmp_path, key, action, lookup, undo=ticket)
    retract.change(tmp_path, key, 'undo', expected=result['undo'])
    changes.apply(tmp_path, key, 'undo', lookup, undo=ticket)
    assert key in favorites.load(tmp_path)


def test_agent_writes_only_in_test_file_and_never_steer_retention(tmp_path):
    changes = favorites.Changes()
    live, test = 'WeRSS:live', 'WeRSS:test'
    changes.apply(tmp_path, live, 'add', lookup)
    original = (tmp_path / 'workspace' / favorites.LIVE).read_bytes()
    changes.apply(tmp_path, test, 'add', lookup, agent_test=True)
    assert (tmp_path / 'workspace' / favorites.LIVE).read_bytes() == original
    assert set(favorites.visible(tmp_path)) == {live}
    assert favorites.visible(tmp_path, agent_test=True)[test]['agent_test'] is True
    assert library_retention.signals_for(tmp_path).forever == {live}
    with pytest.raises(ValueError, match='无法更改正式收藏'):
        changes.apply(tmp_path, live, 'remove', lookup, agent_test=True)
    with pytest.raises(ValueError, match='已收藏'):
        retract.change(tmp_path, test, 'retract', agent_test=True)
    ticket = changes.apply(tmp_path, test, 'remove', lookup, agent_test=True)
    with pytest.raises(ValueError, match='无法撤销'):
        changes.apply(tmp_path, test, 'undo', lookup, undo=ticket)
    changes.apply(tmp_path, test, 'undo', lookup, undo=ticket, agent_test=True)
    assert not (tmp_path / 'backups/favorites' / ticket / favorites.LIVE).exists()


def test_no_prompt_builder_reads_favorites():
    root = APP_ROOT
    marker = re.compile(r'\b(?:favorites?|source_favorites|favorite_keys)\b|收藏', re.I)
    builders = re.compile(r'^\s*(?:def\s+\w*prompt\w*\(|\w*prompt\w*\s*=)', re.M|re.I)
    code = [p for p in root.glob('*.py') if not p.name.startswith('test_')]
    prompt_modules = {p.name for p in code if builders.search(p.read_text())}
    assert {'focus_brief.py', 'insight_runtime.py', 'reading_record_live.py', 'youdianyisi_net.py'} <= prompt_modules
    assert not [p.name for p in code if p.name in prompt_modules and marker.search(p.read_text())]

    # Focus receives Store.snapshot(); favorites are added only at the API boundary.
    import inspect
    from server import Store
    for func in (Store.snapshot, Store.focus_auto, Store.focus_generate):
        assert not marker.search(inspect.getsource(func))


def test_book_favorite_is_edition_level_and_search_covers_every_chapter(tmp_path):
    chapters = []
    for n in range(20):
        row = item(str(n))
        chapters.append({**row, '_key': f'book:{n}', 'kind': 'book', 'title': f'书名 — chapter {n}',
                         'book': {'edition_sha256': 'edition', 'chapter_title': f'chapter {n}'}})
    put(tmp_path, 'books/maps/edition.json', {
        'edition_sha256': 'edition', 'title': '书名', 'chapters': [{'item': c['_key']} for c in chapters],
    })
    key = favorites.book_key('edition')
    changes = favorites.Changes()
    changes.apply(tmp_path, key, 'add', lambda _: None)
    changes.apply(tmp_path, chapters[-1]['_key'], 'add', lambda _: None)
    stored = favorites.load(tmp_path)
    assert list(stored) == [key]
    assert stored[key]['title'] == '书名'
    only = search({'items': chapters}, 'chapter 19', {'favorites': '1'}, favorite_keys=stored)
    assert only[0]['favorite']
    assert only[0]['hits'][0]['chapter_item'] == chapters[-1]['_key']


def test_legacy_chapter_favorites_group_on_read_and_remove_with_the_edition(tmp_path):
    edition = favorites.book_key('edition')
    chapters = ('book:one', 'book:two')
    put(tmp_path, 'books/maps/edition.json', {
        'edition_sha256': 'edition', 'title': '整本书', 'chapters': [{'item': k} for k in chapters],
    })
    old = {k: {'kind': 'book', 'item': k, 'title': k, 'at': f'2026-12-0{i}'} for i, k in enumerate(chapters, 1)}
    old['WeRSS:other'] = {'kind': 'article', 'item': 'WeRSS:other', 'title': '别的文章', 'at': '2026-12-03'}
    path = put(tmp_path, 'workspace/favorites.json', {'version': 1, 'items': old})
    before = path.read_bytes()
    visible = favorites.visible(tmp_path)
    assert set(visible) == {edition, 'WeRSS:other'}
    assert visible[edition]['title'] == '整本书'
    assert visible[edition]['at'] == old[chapters[-1]]['at']
    assert path.read_bytes() == before
    assert set(chapters) <= favorites.protected_keys(tmp_path)

    changes = favorites.Changes()
    with pytest.raises(ValueError, match='无法更改正式收藏'):
        changes.apply(tmp_path, edition, 'remove', lookup, agent_test=True)
    ticket = changes.apply(tmp_path, edition, 'remove', lookup)
    assert set(favorites.load(tmp_path)) == {'WeRSS:other'}
    changes.apply(tmp_path, edition, 'undo', lookup, undo=ticket)
    assert favorites.load(tmp_path) == old

    changes.apply(tmp_path, edition, 'add', lookup)
    assert len(favorites.visible(tmp_path)) == 2
    changes.apply(tmp_path, edition, 'remove', lookup)
    assert set(favorites.load(tmp_path)) == {'WeRSS:other'}
