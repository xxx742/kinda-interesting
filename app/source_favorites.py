"""Source-level reading preference, stored independently of analysis and judgments."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
from uuid import uuid4

LIVE = 'favorites.json'
TEST = 'favorites-agent-test.json'
KINDS = ('article', 'episode', 'book')


def _name(agent_test):
    return TEST if agent_test else LIVE


def load(root, *, agent_test=False):
    """Read one store. Import/export consumers should use the default live store."""
    from library_retention import directory, read_file

    if not agent_test:
        from storage.research import decisions
        mirrored = decisions(root, 'favorites')
        if mirrored is not None:
            return mirrored
    try:
        with directory(Path(root).resolve(), 'workspace') as fd:
            raw, _ = read_file(fd, _name(agent_test))
    except FileNotFoundError:
        return {}
    return decode(raw, agent_test=agent_test)


def decode(raw, *, agent_test):
    try:
        doc = json.loads(raw)
    except ValueError as error:
        raise ValueError('无法读取收藏记录。') from error
    if not isinstance(doc, dict) or doc.get('version') != 1 or not isinstance(doc.get('items'), dict):
        raise ValueError('无法读取收藏记录。')
    for key, row in doc['items'].items():
        if (not isinstance(row, dict) or row.get('item') != key or row.get('kind') not in KINDS
                or not isinstance(row.get('title'), str) or not isinstance(row.get('at'), str)
                or row.get('agent_test', False) is not agent_test):
            raise ValueError('无法读取收藏记录。')
    return doc['items']


def book_key(edition):
    return 'book-edition:' + edition


def _book_index(root):
    from book_intake import maps

    return {key: book for book in maps(root)
            for key in [book_key(book['edition_sha256']), *(c['item'] for c in book['chapters'])]}


def _book_keys(book):
    return [book_key(book['edition_sha256']), *(c['item'] for c in book['chapters'])]


def _project(rows, books):
    projected = {}
    for key, row in rows.items():
        book = books.get(key) if row['kind'] == 'book' else None
        if book:
            edition = book_key(book['edition_sha256'])
            if edition in projected and (edition in rows or projected[edition]['at'] >= row['at']):
                if key != edition:
                    continue
            key, row = edition, {**row, 'item': edition, 'title': book['title']}
        projected[key] = row
    return projected


def visible(root, *, agent_test=False):
    live = load(root)
    test = load(root, agent_test=True) if agent_test else {}
    books = _book_index(root) if any(r['kind'] == 'book' for r in (test | live).values()) else {}
    return _project(test, books) | _project(live, books)


def protected_keys(root, *, agent_test=False):
    """Source keys covered by a favorite, including the chapters of a favorited book."""
    rows = visible(root, agent_test=agent_test)
    if not any(k.startswith('book-edition:') for k in rows):
        return set(rows)
    books = _book_index(root)
    return set(rows) | {c['item'] for key in rows if key in books for c in books[key]['chapters']}


def _write(path, rows):
    content = json.dumps({'version': 1, 'items': rows}, ensure_ascii=False, indent=1) + '\n'
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


class Changes:
    """One Store owns the root. Call mutations under its lock, shared with retraction and retention."""

    def __init__(self):
        self.undo = {}

    def apply(self, root, key, action, lookup, *, agent_test=False, undo=None):
        import source_retraction
        from library_retention import make_directories

        root = Path(root).resolve()
        if action not in ('add', 'remove', 'undo'):
            raise ValueError('收藏操作无效。')
        book = _book_index(root).get(key) if key.startswith(('book:', 'book-edition:')) else None
        if book:
            key = book_key(book['edition_sha256'])
        keys = _book_keys(book) if book else [key]
        if agent_test and not set(keys).isdisjoint(load(root)):
            raise ValueError('测试模式无法更改正式收藏。')
        name = _name(agent_test)
        rows = load(root, agent_test=agent_test)
        identity = (agent_test, key)
        receipt = self.undo.get(identity)
        current = {k: rows[k] for k in keys if k in rows}
        if action == 'undo' and (not receipt or receipt[0] != undo or current):
            raise ValueError('这次取消收藏已无法撤销。')
        if action in ('add', 'undo'):
            with source_retraction.test_view(agent_test):
                if key in source_retraction.keys(root):
                    raise ValueError('已退回，先撤销退回再收藏。')
            if action == 'add' and key in current:
                return None
            if action == 'undo':
                rows.update(receipt[1])
            else:
                item = {'kind': 'book', 'title': book['title']} if book else lookup(key)
                if not item or item.get('kind') not in KINDS or item['kind'] == 'book' and not book:
                    raise ValueError('找不到这份来源。')
                rows[key] = {
                    'item': key, 'kind': item['kind'], 'title': item['title'],
                    'at': datetime.now(timezone.utc).isoformat(),
                    'agent_test': agent_test,
                }
            _write(root / 'workspace' / name, rows)
            self.undo.pop(identity, None)
            if not agent_test:
                from storage.research import sync
                sync(root)
            return None
        if not current:
            return receipt[0] if receipt else None

        ticket = uuid4().hex
        backup = Path('backups/favorites') / ticket
        make_directories(root, backup)
        _write(root / backup / name, rows)
        for k in current:
            del rows[k]
        _write(root / 'workspace' / name, rows)
        self.undo[identity] = ticket, current
        if len(self.undo) > 100:
            del self.undo[next(iter(self.undo))]
        if not agent_test:
            from storage.research import sync
            sync(root)
        return ticket
