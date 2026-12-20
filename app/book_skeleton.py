"""Whole-book skeleton (D5, approved 2026-11-06 for Power and Progress): the author's *stated* structure, from one call.

Input is the author's own signposts, chosen by position, never by a model: the introduction in full (an unnumbered
opening plus the first numbered chapter), and the opening and closing paragraphs of every chapter (more of the closing chapter). The model returns the claimed central questions, the
thesis, each chapter's declared role and the counterarguments the author announces, each bound to the paragraph ids it
was sent. Every cited paragraph is re-extracted from the archived original before the record is shown; a claim whose
citations do not survive is kept in the record as UNSUPPORTED and hidden. The record is an AI extraction of the author's
structure: never Saved, never User Confirmed, and not a summary of the book's evidence.
"""
import datetime, hashlib, json, re, threading
from pathlib import Path

VERSION = 'book-skeleton-v1'
HEAD, TAIL, LAST_TAIL = 6, 4, 8
_running = {}


def sha(v): return hashlib.sha256((v if isinstance(v, str) else json.dumps(v, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def folder(root, edition): return Path(root) / 'books' / 'skeletons' / edition


def chapters(root, book):
    """The reading chapters of a book with their stored items, in order (auxiliary pages excluded)."""
    out = []
    for c in book['chapters']:
        # EPUB maps carry no auxiliary flag: front matter and licence pages are recognised by title, as in the reader.
        if c.get('auxiliary') or re.search(r'gutenberg.*licen[sc]e|full.*licen[sc]e|^front matter$', c['title'], re.I): continue
        p = Path(root) / 'imports' / 'book' / (c['chapter_id'] + '.json')
        if p.is_file(): out.append((c, json.loads(p.read_text())))
    return out


def paragraphs(item):
    t = item['content']['text']
    return [{'id': e['id'], 'page': e['locator'].get('page'), 'text': t[e['locator']['start']:e['locator']['end']]}
            for e in item['evidence'] if e['kind'] == 'text' and not e['locator'].get('heading')]


def signposts(root, book):
    """Positional selection only: Prologue / introduction in full, then each chapter's opening and closing paragraphs."""
    rows = chapters(root, book); picked = []
    # The introduction is read whole: an unnumbered opening (Prologue, Introduction) together with the first numbered
    # chapter, where authors usually state their questions and outline the book; otherwise the first chapter alone.
    whole = 2 if len(rows) > 2 and not re.match(r'^\d', rows[0][0]['title']) else 1
    for n, (c, item) in enumerate(rows):
        ps = paragraphs(item)
        if n < whole and len(rows) > 1: chosen = ps
        else:
            tail = LAST_TAIL if n == len(rows) - 1 else TAIL
            chosen = ps if len(ps) <= HEAD + tail else ps[:HEAD] + ps[-tail:]
        picked.append({'chapter_id': c['chapter_id'], 'title': c['title'], 'item': c['item'], 'pages': [c.get('page_start'), c.get('page_end')],
                       'total_paragraphs': len(ps), 'paragraphs': chosen})
    return picked


def prompt(book, sp):
    lines = [f"Book: {book['title']} — {', '.join(book['authors'])}.",
             'Below are the author\'s own signpost passages, chosen by position only: the introduction in full, and the opening '
             'and closing paragraphs of every later chapter. Each passage starts with its paragraph id.',
             'Task: extract the structure THE AUTHORS STATE, not your own reading of the topic.',
             '- central_questions: the questions the authors say the book answers (1–5).',
             '- thesis: the book\'s central claim as the authors state it.',
             '- chapters: one entry per chapter listed below, giving the role the authors declare for it and how it serves the thesis.',
             '- counterarguments: views the authors explicitly set out to answer, and their stated response.',
             '- not_stated: what these signposts leave open (e.g. a chapter whose role is not announced). Do not fill gaps.',
             'Rules: use only the passages below and no outside knowledge of the book or authors. Every item cites one or more of the '
             'given paragraph ids, each id exactly as given. A chapter entry cites ids from that chapter. Write the fields in '
             'Simplified Chinese; keep names and terms as the authors use them.', '']
    for c in sp:
        where = f"pages {c['pages'][0]}–{c['pages'][1]}; " if c['pages'][0] else ''
        lines.append(f"## {c['chapter_id']} · {c['title']} ({where}{len(c['paragraphs'])} of {c['total_paragraphs']} paragraphs)")
        lines += [f"[{p['id']}] {p['text']}" for p in c['paragraphs']]; lines.append('')
    return '\n'.join(lines)


def schema(sp):
    ids = sorted({p['id'] for c in sp for p in c['paragraphs']}); chs = [c['chapter_id'] for c in sp]
    ev = {'type': 'array', 'minItems': 1, 'maxItems': 6, 'items': {'type': 'string', 'enum': ids}}
    s = lambda: {'type': 'string'}
    obj = lambda props: {'type': 'object', 'additionalProperties': False, 'required': list(props), 'properties': props}
    return obj({'central_questions': {'type': 'array', 'minItems': 1, 'maxItems': 5, 'items': obj({'question': s(), 'evidence_ids': ev})},
                'thesis': obj({'statement': s(), 'evidence_ids': ev}),
                'chapters': {'type': 'array', 'minItems': len(chs), 'maxItems': len(chs), 'items': obj({'chapter_id': {'type': 'string', 'enum': chs}, 'declared_role': s(), 'relation_to_thesis': s(), 'evidence_ids': ev})},
                'counterarguments': {'type': 'array', 'maxItems': 6, 'items': obj({'view': s(), 'author_response': s(), 'evidence_ids': ev})},
                'not_stated': {'type': 'array', 'maxItems': 6, 'items': s()}})


def validate(root, book, sp, out):
    """Each claim's ids must have been sent; chapter roles must cite their own chapter; every cited paragraph must still
    re-extract identically from the archived original. Failing claims are marked, not deleted."""
    import book_intake
    sent = {p['id']: c['chapter_id'] for c in sp for p in c['paragraphs']}
    items = {c['chapter_id']: item for c, item in chapters(root, book)}
    verified = {}
    def source_ok(cid):
        if cid not in verified:
            try: book_intake.validate_source(items[cid], root); verified[cid] = True
            except (ValueError, OSError, KeyError): verified[cid] = False
        return verified[cid]
    def check(claim, own=None):
        ids = claim.get('evidence_ids') or []
        why = [] if ids else ['no citation']
        why += [f'{i} was not sent' for i in ids if i not in sent]
        if own and not any(sent.get(i) == own for i in ids): why.append('cites no paragraph of its own chapter')
        why += [f'{i}: source no longer re-extracts' for i in ids if i in sent and not source_ok(sent[i])]
        claim['support'] = 'UNSUPPORTED' if why else 'CITED'
        if why: claim['support_problems'] = why
    for q in out['central_questions']: check(q)
    check(out['thesis'])
    seen = set()
    for c in out['chapters']:
        check(c, c['chapter_id'])
        if c['chapter_id'] in seen: c['support'] = 'UNSUPPORTED'; c.setdefault('support_problems', []).append('duplicate chapter')
        seen.add(c['chapter_id'])
    for c in out['counterarguments']: check(c)
    missing = [c['chapter_id'] for c in sp if c['chapter_id'] not in seen]
    claims = out['central_questions'] + [out['thesis']] + out['chapters'] + out['counterarguments']
    return {'claims': len(claims), 'cited': sum(c['support'] == 'CITED' for c in claims), 'missing_chapters': missing,
            'sources_reextracted': sorted(k for k, v in verified.items() if v), 'sources_failed': sorted(k for k, v in verified.items() if not v)}


def deep_config(root):
    """The skeleton model shown in Settings (reader_settings.skeleton_model): local Codex or DeepSeek (11-10)."""
    import model_routes as mr, reader_settings as rs
    s = rs.load(root)
    return mr.config(rs.skeleton_model(s, root=root), 'deep', root)


def estimate(root, book):
    import model_routes as mr
    from book_chapter_v1 import estimate_text
    sp = signposts(root, book); text = prompt(book, sp); cfg = deep_config(root)
    tokens = estimate_text(text) if cfg.get('provider') in ('deepseek', 'api') else len(text) // 4
    return {'model': mr.label_for(cfg), 'provider': cfg.get('provider'), 'calls': 1, 'signpost_paragraphs': sum(len(c['paragraphs']) for c in sp),
            'book_paragraphs': sum(c['total_paragraphs'] for c in sp), 'input_characters': len(text), 'approx_input_tokens': tokens}


def attempts(root, edition):
    return [json.loads(p.read_text()) for p in sorted(folder(root, edition).glob('*.json'))]


def latest(root, edition, records=None):
    records = attempts(root, edition) if records is None else records
    return next((r for r in reversed(records) if r.get('status') == 'SUCCESS'), records[-1] if records else None)


def run(root, edition, *, user_click, trigger='CLICK'):
    """One call with the skeleton model from Settings, through the same provider route as other stages (local Codex or
    the DeepSeek API). No retry, no fallback."""
    import book_intake, candidate_provider as cp
    if user_click is not True: raise ValueError('全书骨架只在你明确点击后生成')
    book = next((b for b in book_intake.maps(root) if b['edition_sha256'] == edition), None)
    if not book: raise ValueError('Unknown book edition')
    sp = signposts(root, book); text = prompt(book, sp); sch = schema(sp)
    cfg = {**deep_config(root), 'analysis_strategy': VERSION, 'user_click': True}
    # DeepSeek's default output budget is shorter than a twelve-chapter skeleton; the provider accepts up to 16k.
    if cfg.get('provider') in ('deepseek', 'api'):
        cfg.update(max_output_tokens=16000, image_count_dropped=0)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%f')
    d = folder(root, edition); d.mkdir(parents=True, exist_ok=True, mode=0o700)
    rundir = d / 'runs' / stamp
    base = {'schema_version': VERSION, 'edition_sha256': edition, 'book_title': book['title'], 'created_at': now(),
            'knowledge_state': 'AI_EXTRACTED_AUTHOR_STRUCTURE', 'label': 'AI 提取',
            'input': {'rule': f'Introduction in full (unnumbered opening + first numbered chapter); first {HEAD} and last {TAIL} paragraphs of each chapter (last {LAST_TAIL} of the closing chapter); headings excluded',
                      'signposts': [{'chapter_id': c['chapter_id'], 'ids': [p['id'] for p in c['paragraphs']], 'of': c['total_paragraphs']} for c in sp],
                      'prompt_sha256': sha(text), 'schema_sha256': sha(sch), 'characters': len(text)},
            'config': cfg, 'run': str(rundir), 'trigger': trigger}
    try:
        if cfg.get('provider') in ('deepseek', 'api'):
            from reading_record_live import input_estimate
            from book_chapter_v1 import estimate_text
            est = input_estimate(text, estimator=estimate_text)
        out = cp.invoke(text, sch, cfg, rundir, data=str(root))
    except Exception as ex:
        if isinstance(ex, cp.ProviderError) and not isinstance(ex, cp.OutputLength):
            from reading_record_live import http_failure_message
            message = http_failure_message(ex)
        else:
            message = str(ex)[:300]
        rec = {**base, 'status': 'FAILED', 'error': message}
    else:
        rec = {**base, 'status': 'SUCCESS', 'output': out, 'validation': validate(root, book, sp, out)}
    ex = rundir / 'execution.json'
    if ex.is_file():
        rec['usage'] = json.loads(ex.read_text()).get('usage')
        if cfg.get('provider') in ('deepseek', 'api'):
            import reading_record as rr
            usage = rec['usage'] or {}
            rr.ledger(root, {'marker': 'AI_INTERPRETATION', 'at': rr.now(), 'call': VERSION, 'source': 'book:skeleton',
                             'step': 'skeleton', 'model': cfg['model'], 'status': 'RETURNED' if rec['status']=='SUCCESS' else 'FAILED',
                             'estimate': est, 'input_tokens': usage.get('prompt_tokens'), 'output_tokens': usage.get('completion_tokens'),
                             'run': str(rundir), 'meter_duplicate': True, **({'api_config_id': cfg['api_config_id']} if cfg['provider']=='api' else {})})
    (d / (stamp + '.json')).write_text(json.dumps(rec, ensure_ascii=False, indent=1))
    return rec


def start(root, edition, *, user_click, trigger='CLICK'):
    """Runs in the background so the page stays usable; the state is read back through status(). `trigger` is CLICK, or
    IMPORT when the user's import of the book is the authorization (user decision 2026-11-06)."""
    if _running.get(edition): raise ValueError('全书骨架正在生成，请等待完成')
    if user_click is not True: raise ValueError('全书骨架只在你明确点击后生成')
    _running[edition] = now()
    def work():
        try: run(root, edition, user_click=True, trigger=trigger)
        finally: _running.pop(edition, None)
    threading.Thread(target=work, daemon=True).start()
    return status(root, edition)


def on_import(root, book):
    """After an import (PDF or EPUB), the skeleton is generated once automatically: importing the book is the authorization
    (user decisions 2026-11-06 and 11-10). A book with one reading chapter has nothing to map, and an existing record is
    never regenerated by an import."""
    if len(chapters(root, book)) < 2 or latest(root, book['edition_sha256']): return None
    return start(root, book['edition_sha256'], user_click=True, trigger='IMPORT')


def status(root, edition):
    import book_intake
    book = next((b for b in book_intake.maps(root) if b['edition_sha256'] == edition), None)
    if not book: raise ValueError('Unknown book edition')
    records = attempts(root, edition)
    last = records[-1] if records else {}
    return {'running_since': _running.get(edition), 'record': latest(root, edition, records),
            'last_error': last.get('error') if last.get('status') == 'FAILED' else None, 'estimate': estimate(root, book)}
