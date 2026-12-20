"""Bounded PDF book adapter (4393 prototype). Original bytes are authority; text is a reading projection.

Extraction uses the locally installed Poppler tools (pdfinfo, pdftotext -layout, pdftohtml -xml for the outline,
pdftoppm for page images), run as separate processes on a private temporary copy; nothing is linked or uploaded.
Chapters come only from the PDF's own outline; without one the import is refused rather than guessing chapters.
Each paragraph keeps the page it starts on (and ends on), so a citation can always be shown next to the original page.
What could not be read is reported as coverage, never filled in.
"""
import hashlib, json, os, re, shutil, subprocess, tempfile
from xml.etree.ElementTree import fromstring

VERSION = 'pdf-structure-v1'
TOOLS = ('pdfinfo', 'pdftotext', 'pdftohtml', 'pdftoppm')
AUXILIARY = re.compile(r'^(title page|copyright|dedication|contents|photos|index|also by|about the authors?)$', re.I)
_CACHE = {}


def sha(b): return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def available():
    return all(shutil.which(t) for t in TOOLS)


def extractor():
    out = subprocess.run(['pdftotext', '-v'], capture_output=True, text=True).stderr.splitlines()
    return (out[0] if out else 'pdftotext') + ' -layout'


def _run(args, timeout=120):
    p = subprocess.run(args, capture_output=True, timeout=timeout)
    if p.returncode != 0: raise ValueError('PDF tool failed: ' + os.path.basename(args[0]))
    return p.stdout


def _info(path):
    rows = {}
    for line in _run(['pdfinfo', '-enc', 'UTF-8', path]).decode('utf-8', 'replace').splitlines():
        k, _, v = line.partition(':')
        rows[k.strip()] = v.strip()
    return rows


def _outline(path):
    xml = _run(['pdftohtml', '-xml', '-i', '-q', '-stdout', '-f', '1', '-l', '1', path]).decode('utf-8', 'replace')
    m = re.search(r'<outline>.*</outline>', xml, re.S)
    if not m: return []
    rows = []
    def walk(e, depth):
        for c in e:
            if c.tag == 'item' and c.get('page'):
                rows.append({'label': ' '.join((c.text or '').split()), 'page': int(c.get('page')), 'depth': depth})
            elif c.tag == 'outline':
                walk(c, depth + 1)
    walk(fromstring(m.group(0)), 1)
    return rows


def _paragraphs(pages):
    """Paragraphs from -layout text: an indented line starts a paragraph; a page whose first line is not indented
    continues the previous one. Hyphenated line ends are joined. Returns rows with start/end pages."""
    out, cur, prev = [], None, 0
    for n, page in enumerate(pages, 1):
        lines = [l.rstrip() for l in page.split('\n')]
        body = [l for l in lines if l.strip()]
        if not body: continue
        for l in body:
            indent = len(l) - len(l.lstrip())
            text = l.strip()
            heading = indent >= 12 and len(text) < 70
            # A deeper indent than the line before starts a paragraph; a block indented as a whole (an epigraph,
            # a quotation) continues at the same indent.
            starts = heading or cur is None or indent >= 2 and indent > prev
            prev = indent
            if starts:
                if cur: out.append(cur)
                cur = {'text': text, 'page_start': n, 'page_end': n, 'heading': heading}
                if heading: out.append(cur); cur = None
                continue
            cur['text'] = cur['text'][:-1] + text if cur['text'].endswith('-') and text[:1].islower() else cur['text'] + ' ' + text
            cur['page_end'] = n
    if cur: out.append(cur)
    return out


PLATES = re.compile(r'^(photos|photographs|illustrations|figures|plates)$', re.I)
BACK_MATTER = re.compile(r'^\s*(notes|bibliographic essay|bibliography|references|index|acknowledg(?:e)?ments)\s*$', re.I)


def _figures(pages, bounds):
    """Numbered captions in a photo section named by the outline. One figure per caption, keyed to its page; the image
    itself stays on the original page (nothing is cropped or stored)."""
    out = []
    for i, b in enumerate(bounds):
        if not PLATES.match(b['label']): continue
        last = bounds[i + 1]['page'] - 1 if i + 1 < len(bounds) else len(pages)
        for n in range(b['page'], last + 1):
            lines = [l.strip() for l in pages[n - 1].split('\n') if l.strip()]
            for k, l in enumerate(lines):
                m = re.match(r'^(\d{1,3})\.\s+(.*)$', l)
                if not m: continue
                caption = [m.group(2)] + [x for x in lines[k + 1:] if not re.match(r'^\d{1,3}\.\s', x)]
                out.append({'id': 'fig%03d' % int(m.group(1)), 'number': int(m.group(1)), 'page': n, 'caption': re.sub(r'-\s(?=[a-z])', '', ' '.join(caption))})
                break
    return out


def _back_matter(pages, outline):
    """Back-matter sections the printed contents list but the PDF outline does not include (e.g. notes cut from a copy)."""
    have = {r['label'].lower() for r in outline}
    listed = {' '.join(x.split()) for p in pages[:15] for x in p.split('\n') if BACK_MATTER.match(x)}
    return sorted(x for x in listed if x.lower() not in have)


def _note_markers(pages):
    """Superscript-style note numbers in running text (a word or punctuation followed directly by digits)."""
    return sum(len(re.findall(r'[a-z][.,;”’)]\d{1,3}(?=\s)', p)) for p in pages)


def parse(raw):
    edition = sha(raw)
    if edition in _CACHE: return json.loads(_CACHE[edition])
    if not raw.startswith(b'%PDF'): raise ValueError('Not a PDF')
    if not available(): raise ValueError('Poppler tools (pdftotext, pdfinfo, pdftohtml, pdftoppm) are not installed')
    with tempfile.TemporaryDirectory(prefix='pi-pdf-') as work:
        path = os.path.join(work, 'book.pdf')
        with open(path, 'wb') as f: f.write(raw)
        info = _info(path)
        if info.get('Encrypted', 'no').startswith('yes'): raise ValueError('Encrypted PDF unsupported; use a DRM-free copy')
        pages = _run(['pdftotext', '-layout', '-enc', 'UTF-8', path, '-']).decode('utf-8', 'replace').split('\f')
        outline = _outline(path)
    total = int(info.get('Pages', '0') or 0)
    pages = pages[:total] if total else pages
    if not outline: raise ValueError('This PDF has no outline (bookmarks); import refused rather than inventing chapters')
    top = min(r['depth'] for r in outline)
    bounds = sorted({r['page']: r for r in outline if r['depth'] == top}.values(), key=lambda r: r['page'])
    title = info.get('Title') or 'Untitled PDF'
    authors = [a.strip() for a in re.split(r'[;&]', info.get('Author', '')) if a.strip()]
    paragraphs = _paragraphs(pages)
    # Creator and Producer stay in `provenance` as facts; a conversion tool is not a warning (user decision 2026-11-06).
    issues = []
    empty = [n for n, p in enumerate(pages, 1) if not p.strip()]
    chapters, items = [], []
    for i, b in enumerate(bounds):
        last = bounds[i + 1]['page'] - 1 if i + 1 < len(bounds) else len(pages)
        chunk = [p for p in paragraphs if b['page'] <= p['page_start'] <= last]
        if not chunk: continue
        cid = 'book-' + sha(edition + '|page:' + str(b['page']))[:48]
        body = '\n\n'.join(p['text'] for p in chunk); bodysha = sha(body); ev = []; offset = 0
        for k, p in enumerate(chunk, 1):
            loc = {'page': p['page_start'], 'page_end': p['page_end'], 'ordinal': k, 'text_sha256': sha(p['text']),
                   'start': offset, 'end': offset + len(p['text']), 'edition_sha256': edition, 'heading': p['heading']}
            ev.append({'id': 'pg%03d-%03d' % (p['page_start'], k), 'kind': 'text', 'content_sha256': bodysha, 'locator': loc})
            offset += len(p['text']) + 2
        label = b['label']
        item = {'schema_version': '1.0', 'id': cid, 'kind': 'book', 'title': title + ' — ' + label,
                'source': {'system': 'book', 'name': ', '.join(authors) or title, 'url': '', 'published_at': None, 'captured_at': 'edition:' + edition, 'record_id': 'book:' + cid},
                'access': {'status': 'full', 'reason': 'Local PDF; text projection with page anchors, original PDF retained'},
                'content': {'text': body, 'sha256': bodysha}, 'evidence': ev,
                'recommendation': {'priority': 'CANNOT_ASSESS', 'reasons': [], 'evidence_ids': [], 'method': 'explicit-book-import'},
                'processing': {'status': 'complete', 'limitations': ['PDF text projection; paragraph breaks inferred from indentation; figures, tables and notes may be incomplete'], 'is_fixture': False},
                'book': {'parser_version': VERSION, 'format': 'pdf', 'work_id': sha(json.dumps([title, authors], ensure_ascii=False)), 'edition_sha256': edition,
                         'chapter_id': cid, 'chapter_title': label, 'order': i, 'page_start': b['page'], 'page_end': last,
                         'original_href': 'page:' + str(b['page']), 'original_fragment': '', 'archive_path': 'books/originals/' + edition + '.pdf'}}
        items.append(item)
        chapters.append({**item['book'], 'item': 'book:' + cid, 'title': label, 'paragraphs': len(ev), 'auxiliary': bool(AUXILIARY.match(label))})
    figures = _figures(pages, bounds)
    covered = {n for c in chapters for n in range(c['page_start'], c['page_end'] + 1)}
    toc = [{'label': r['label'], 'href': 'page:' + str(r['page']), 'fragment': '', 'depth': r['depth'], 'position': r['page'],
            'chapter_id': next((c['chapter_id'] for c in reversed(chapters) if c['page_start'] <= r['page']), None)} for r in outline]
    coverage = {'pages_total': len(pages), 'pages_with_text': len(pages) - len(empty), 'pages_without_text': empty[:50],
                'pages_before_first_chapter': bounds[0]['page'] - 1 if bounds else len(pages),
                'pages_outside_chapters': sorted(set(range(1, len(pages) + 1)) - covered)[:50],
                'chapters': len(chapters), 'paragraphs': sum(c['paragraphs'] for c in chapters), 'characters': sum(len(i['content']['text']) for i in items),
                'paragraph_rule': 'indent starts a paragraph; unindented first line of a page continues it',
                'figures': len(figures), 'note_markers': _note_markers(pages), 'back_matter_not_in_pdf': _back_matter(pages, outline)}
    book = {'schema_version': VERSION, 'format': 'pdf', 'work_id': sha(json.dumps([title, authors], ensure_ascii=False)), 'identifier': '', 'edition_sha256': edition,
            'title': title, 'authors': authors, 'rights': [], 'spine': [], 'toc': toc, 'chapters': chapters, 'issues': issues, 'figures': figures,
            'provenance': {'creator': info.get('Creator', ''), 'producer': info.get('Producer', ''), 'pages': total, 'pdf_version': info.get('PDF version', ''), 'extractor': extractor()},
            'coverage': coverage}
    _CACHE[edition] = json.dumps([book, items], ensure_ascii=False)
    return book, items


def page_image(raw, page, width=900):
    """PNG of one original page, rendered from the archived PDF; nothing is stored."""
    with tempfile.TemporaryDirectory(prefix='pi-pdf-') as work:
        path = os.path.join(work, 'book.pdf')
        with open(path, 'wb') as f: f.write(raw)
        _run(['pdftoppm', '-png', '-singlefile', '-scale-to-x', str(width), '-scale-to-y', '-1', '-f', str(page), '-l', str(page), path, os.path.join(work, 'page')], timeout=60)
        with open(os.path.join(work, 'page.png'), 'rb') as f: return f.read()
