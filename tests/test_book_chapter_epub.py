"""12-19: a chapter of an EPUB (no fixed pages) can be prepared for 读透: length-counted pages drive windows and targets, and no page number is reported."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import book_chapter_v1 as bc


def _prep(monkeypatch, pages):
    rows = [{'id': f'b-{i}', 'text': 'x' * 900, 'page': pg} for i, pg in enumerate(pages)]
    monkeypatch.setattr(bc.bs, 'paragraphs', lambda item: rows)
    item = {'_key': 'book:k', 'title': 'T', '_chapter': {'title': 'C', 'chapter_id': 'c', 'edition': 'e'}}
    return bc.prepare('/nonexistent', item, skeleton={'thesis': 't', 'role': 'r', 'relation': 'l'})


def test_epub_chapter_prepares_with_counted_pages(monkeypatch):
    prep = _prep(monkeypatch, [None] * 30)
    assert prep['paged'] is False and prep['pages'][0] == 1 and prep['pages'][1] >= 13
    assert '按字数折算的第 1–10 页' in bc.windowed_block(prep)
    assert bc.pages_of({'points': [{'paragraph_id': 'b-1'}]}, prep) == {}
    assert bc.targets(prep)['points_lo'] >= 4


def test_pdf_chapter_unchanged(monkeypatch):
    prep = _prep(monkeypatch, [5, 5, 6, 7])
    assert prep['paged'] is True and prep['pages'] == [5, 7]
    assert '【第 5–14 页】' in bc.windowed_block(prep)
