"""Question → mechanism → source graph (plan: content-intelligence/docs/nov08/CONNECTIONS_MIGRATION_PLAN.md).

Mechanisms are existing knowledge objects: claims, methods, alternatives and reversal conditions of book chapter
analyses, and saved Frameworks and Deep Dives. A source becomes a further support of a mechanism only through an explicit
user action (one model call with the mechanism-link prompt); every run and decision is appended, never rewritten. Links,
plain-language titles and questions are AI proposals. Accept stores a link as the user's saved relation, never as a
User Confirmed judgment; Ignore and Reset only record the decision.
"""
from paths import CONTRACTS_ROOT
import datetime
import hashlib
import json
import re
from pathlib import Path

VERSION = 'mechanism-graph-v1'
PROMPT_VERSION = 'mechanism-link-v5'
PROMPT = CONTRACTS_ROOT / 'mechanism_link_v5.txt'
# Judging fit in the same call that looks for links let the model always find something (11-08 checkpoint), so fit is a
# separate first call that sees only the material, never the catalog.
FIT_VERSION = 'mechanism-fit-v1'
FIT_PROMPT = CONTRACTS_ROOT / 'mechanism_fit_v1.txt'
FIT_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['fit', 'reason', 'main_argument'],
              'properties': {'fit': {'type': 'boolean'}, 'reason': {'type': 'string'}, 'main_argument': {'type': 'string'}}}
FOLDER = 'mechanism-links'
IMPORTS = 'imports'
RELS = ['INSTANCE', 'EXTENDS', 'CHALLENGES', 'ANALOGY_ONLY']
DECISIONS = {'ACCEPT', 'IGNORE', 'RESET'}
TITLE_MAX, MAX_LINKS, MAX_PARAS = 22, 4, 4
EPISODE_NOTE = '与起始时间（秒）。这是播客的机器转录（ASR）：没有说话人标注，可能有同音错字和断句错误；请按语义理解，不要把转录错误当作作者的观点。'
TYPE_LABEL = {'PP_CLAIM': '书 · 核心判断', 'PP_METHOD': '书 · 方法', 'PP_ALTERNATIVE': '书 · 竞争解释', 'PP_REVERSAL': '书 · 反转条件',
              'SAVED_FRAMEWORK': '已存 Framework', 'SAVED_DEEP_DIVE': '已存 Deep Dive'}


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def sha(value):
    return hashlib.sha256((value if isinstance(value, str) else json.dumps(value, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


def norm(text):
    return re.sub(r'\s+', '', text or '')


# ---------- catalog: the mechanisms a source can be linked to ----------

def _real(a):
    return a.get('status') == 'SUCCESS' and a.get('model') != 'test-fixture' and not a.get('test_fixture') and a.get('schema_version') == 'shared-intelligence-v2'


def _strip_ev(o):
    """Evidence bodies become ids; everything else verbatim (same view the C1–C3 experiments used)."""
    if isinstance(o, dict):
        return {k: ([e.get('id') for e in v if isinstance(e, dict)] if k == 'evidence' and isinstance(v, list) else _strip_ev(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [_strip_ev(x) for x in o]
    return o


def _book_prefix(title):
    words = [w for w in re.findall(r'[A-Za-z]+', title) if w.lower() not in ('the', 'of', 'and', 'a', 'an', 'in', 'on')]
    return ''.join(w[0].upper() for w in words)[:4] or 'BK'


def _chapter_no(title):
    m = re.match(r'\s*(\d+)\b', title or '')
    return int(m.group(1)) if m else 0


def catalog(items, saved_frameworks, saved_analyses):
    """Mechanism nodes with the experiment ids (PP-ch01-claim-2, FW-…, DD-…), so research outputs stay addressable."""
    nodes = []
    for it in sorted((i for i in items if i.get('kind') == 'book'), key=lambda i: i['_key']):
        an = sorted((a for a in it.get('_analyses') or [] if _real(a)), key=lambda a: a.get('generated_at', ''))
        if not an:
            continue
        a, b = an[-1], it.get('book') or {}
        book = it['title'].split(' — ')[0]
        cid = f"{_book_prefix(book)}-ch{_chapter_no(b.get('chapter_title')):02d}"
        src = {'item': it['_key'], 'book': book, 'chapter_title': b.get('chapter_title'), 'analysis_id': a.get('analysis_id')}
        para = {p['id']: p['text'] for s in a.get('sections') or [] for p in s.get('paragraphs') or []}
        for k, x in enumerate(a.get('anchors') or [], 1):
            nodes.append({'id': f'{cid}-claim-{k}', 'type': 'PP_CLAIM', 'source': src, 'title': x['label'],
                          'mechanism': {'analysis_paragraphs': [{'id': pid, 'text': para.get(pid)} for pid in x.get('paragraph_ids') or []]}})
        for k, m in enumerate(a.get('methods') or [], 1):
            mm = _strip_ev(m)
            nodes.append({'id': f'{cid}-method-{k}', 'type': 'PP_METHOD', 'source': src, 'title': m['name'],
                          'mechanism': {x: mm[x] for x in mm if x not in ('id', 'name', 'origin_type', 'adaptation', 'evidence')}})
        for k, x in enumerate(a.get('alternatives') or [], 1):
            nodes.append({'id': f'{cid}-alt-{k}', 'type': 'PP_ALTERNATIVE', 'source': src, 'title': x['heading'],
                          'mechanism': {'text': x['text'], 'distinguishing_evidence': x.get('distinguishing_evidence')}})
        for k, c in enumerate(a.get('reversal_conditions') or [], 1):
            nodes.append({'id': f'{cid}-rev-{k}', 'type': 'PP_REVERSAL', 'source': src, 'title': c['condition'][:60], 'mechanism': dict(c)})
    for r in saved_frameworks:
        if '_archived' in r or r['parent_analysis'].get('model') == 'test-fixture' or '测试夹具' in r['framework'].get('name', ''):
            continue
        fw = r['framework']
        body = _strip_ev({k: v for k, v in fw.items() if k not in ('evidence', 'status', 'origin_type', 'method_contract', 'adaptation', 'name')})
        nodes.append({'id': 'FW-' + r['framework_id'][:12], 'type': 'SAVED_FRAMEWORK', 'title': fw.get('name'), 'mechanism': body,
                      'source': {'item': r['item'], 'item_title': r['source_snapshot']['title'], 'framework_id': r['framework_id']}})
    for r in saved_analyses:
        if '_archived' in r:
            continue
        a = r['analysis']
        keep = ('text', 'core_question', 'source_thesis', 'understanding_gains', 'alternatives', 'reversal_conditions')
        title = a.get('title') or (a.get('core_question') or a['text'].split('\n')[0].lstrip('# '))[:90]
        nodes.append({'id': 'DD-' + a['analysis_id'][:12], 'type': 'SAVED_DEEP_DIVE', 'title': title, 'mechanism': _strip_ev({k: a[k] for k in keep if a.get(k)}),
                      'source': {'item': r['item'], 'item_title': r['source_snapshot']['title'], 'analysis_id': a['analysis_id']}})
    return nodes


def prompt_view(nodes):
    return '\n'.join(json.dumps({k: n[k] for k in ('id', 'type', 'title', 'mechanism')}, ensure_ascii=False) for n in nodes)


# ---------- source paragraphs (ids exactly as the experiments) ----------

def paragraphs(item):
    """Articles: non-empty lines p001…; episodes: the product's spoken paragraphs, only over an adopted transcript; book
    chapters: their archived body paragraphs with the book's own ids (pg012-003 / EPUB anchors), headings left out."""
    text = item['content']['text']
    if item.get('kind') == 'book':
        return [{'id': e['id'], 'text': text[e['locator']['start']:e['locator']['end']]}
                for e in item['evidence'] if e['kind'] == 'text' and not e['locator'].get('heading')], '。'
    if item.get('kind') == 'episode':
        import podcast_reading as pr
        if not (item.get('transcript') or {}).get('segments'):
            raise ValueError('这期播客还没有完整转录，不能做机制连接。')
        view = pr.paragraph_view(item)
        return [{'id': p['id'], 'start_ms': p['start_ms'], 'text': text[p['start']:p['end']]} for p in view], EPISODE_NOTE
    return [{'id': f'p{n + 1:03d}', 'text': line.strip()} for n, line in enumerate(x for x in text.split('\n') if x.strip())], '。'


def material(P):
    return '\n'.join((f"[{p['id']} @{p['start_ms'] // 1000}s] " if 'start_ms' in p else f"[{p['id']}] ") + p['text'].replace('\n', '') for p in P)


def schema(node_ids, pids):
    s = {'type': 'string'}
    link = {'type': 'object', 'additionalProperties': False,
            'required': ['node_id', 'relation', 'title', 'abstract_mechanism', 'material_instance', 'evidence_paragraph_ids', 'quote', 'difference', 'question_raised'],
            'properties': {'node_id': {'type': 'string', 'enum': node_ids}, 'relation': {'type': 'string', 'enum': RELS}, 'title': s, 'abstract_mechanism': s,
                           'material_instance': s, 'evidence_paragraph_ids': {'type': 'array', 'minItems': 1, 'maxItems': MAX_PARAS, 'items': {'type': 'string', 'enum': pids}},
                           'quote': s, 'difference': s, 'question_raised': s}}
    return {'type': 'object', 'additionalProperties': False, 'required': ['material_fit', 'connections', 'empty_reason'],
            'properties': {'material_fit': {'type': 'object', 'additionalProperties': False, 'required': ['fit', 'reason'],
                                            'properties': {'fit': {'type': 'boolean'}, 'reason': s}},
                           'connections': {'type': 'array', 'minItems': 0, 'maxItems': MAX_LINKS, 'items': link}, 'empty_reason': s}}


def render(item, nodes, P, note, code='本篇'):
    return (PROMPT.read_text().replace('{{MATERIAL_CODE}}', code).replace('{{MATERIAL_NOTE}}', note).replace('{{NODE_COUNT}}', str(len(nodes)))
            .replace('{{TITLE}}', item['title']).replace('{{MATERIAL}}', material(P)).replace('{{CATALOG}}', prompt_view(nodes)))


# ---------- validation: structural only, never a judgment of meaning ----------

def validate(out, P):
    """Keeps every structurally valid link; records issues. A quote found in a paragraph next to the cited span extends
    the evidence to that paragraph (the model may cite only a few); a quote not in the source drops the link."""
    order = [p['id'] for p in P]
    pos, body = {pid: i for i, pid in enumerate(order)}, {p['id']: p['text'] for p in P}
    fit = out.get('material_fit') or {'fit': bool(out.get('connections')), 'reason': ''}
    links, seen, dropped = [], set(), []
    for n, c in enumerate(out.get('connections') or []):
        issues = []
        if not fit.get('fit'):
            dropped.append({'node_id': c['node_id'], 'why': 'MATERIAL_NOT_FIT'})
            continue
        if c['node_id'] in seen:
            dropped.append({'node_id': c['node_id'], 'why': 'DUPLICATE_NODE'})
            continue
        ids = sorted({i for i in c['evidence_paragraph_ids'] if i in pos}, key=pos.get)
        if [pos[i] for i in ids] != list(range(pos[ids[0]], pos[ids[0]] + len(ids))):
            issues.append('EVIDENCE_NOT_CONTIGUOUS')
        hits = quote_paragraphs(c['quote'], P)
        if not hits:
            dropped.append({'node_id': c['node_id'], 'why': 'QUOTE_NOT_IN_SOURCE'})
            continue
        shown = list(ids)
        if not set(hits) <= set(ids):
            lo, hi = min(pos[i] for i in ids), max(pos[i] for i in ids)
            if all(lo - 1 <= pos[h] <= hi + 1 for h in hits):
                ids = shown = sorted(set(ids) | set(hits), key=pos.get)
                issues.append('EVIDENCE_EXTENDED_TO_QUOTE')
            else:  # cited evidence stays as the model gave it; the quote's own paragraphs are shown beside it
                shown = sorted(set(ids) | set(hits), key=pos.get)
                issues.append('QUOTE_OUTSIDE_EVIDENCE')
        if len(c['title']) > TITLE_MAX:
            issues.append('TITLE_TOO_LONG')
        if any('词元' in (c.get(k) or '') for k in ('title', 'abstract_mechanism', 'material_instance', 'difference', 'question_raised')):
            issues.append('TERM_CIYUAN')
        seen.add(c['node_id'])
        links.append({**c, 'link_id': f'L{n + 1}', 'evidence_paragraph_ids': ids, 'quote_paragraphs': hits, 'issues': issues,
                      'context': [{'id': i, 'text': body[i], 'quote': i in hits, 'cited': i in ids,
                                   **({'start_ms': next(p['start_ms'] for p in P if p['id'] == i)} if 'start_ms' in P[0] else {})} for i in shown]})
    return fit, links, dropped


def quote_paragraphs(quote, P):
    """Paragraph ids holding a verbatim quote (whitespace-insensitive); a quote may run across consecutive paragraphs."""
    q, flat, owner = norm(quote), '', []
    for p in P:
        t = norm(p['text'])
        flat += t
        owner += [p['id']] * len(t)
    k = flat.find(q) if q else -1
    return list(dict.fromkeys(owner[k:k + len(q)])) if k >= 0 else []


# ---------- append-only records ----------

def path_for(root, item):
    return Path(root) / FOLDER / (sha(item)[:20] + '.jsonl')


def append(root, row):
    p = path_for(root, row['item'])
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('a', encoding='utf-8') as f:
        f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def rows(root, item):
    p = path_for(root, item)
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def generate(root, items, saved_frameworks, saved_analyses, item_key, invoke, model, fit_only=False, initiated_by='USER_ACTION'):
    """Two calls at most: fit (material only), then links (material + catalog) only when the material fits.
    fit_only records a FIT_CHECK row instead of a RUN, so a check never replaces the links the Reader shows."""
    item = next((i for i in items if i['_key'] == item_key), None)
    if not item or item.get('kind') not in ('article', 'episode', 'book'):
        raise ValueError('只有文章、播客或书的章节可以做机制连接。')
    P, note = paragraphs(item)
    usage = []
    fit_prompt = FIT_PROMPT.read_text().replace('{{TITLE}}', item['title']).replace('{{MATERIAL_NOTE}}', note).replace('{{MATERIAL}}', material(P))
    fit = invoke(fit_prompt, FIT_SCHEMA, {'prompt_sha256': sha(fit_prompt), 'item': item_key, 'stage': 'fit'})
    usage.append({'stage': 'fit', **dict(getattr(invoke, 'usage', {}) or {})})
    row = {'kind': 'RUN', 'version': VERSION, 'run_id': sha([item_key, now(), sha(fit_prompt)])[:16], 'item': item_key, 'source_revision': item['_revision'],
           'at': now(), 'origin': 'USER_ACTION', 'model': model, 'fit_version': FIT_VERSION, 'fit_template_sha256': sha(FIT_PROMPT.read_text()),
           'fit': {'fit': bool(fit['fit']), 'reason': fit['reason'], 'main_argument': fit.get('main_argument', ''), 'stage': 'fit'},
           'links': [], 'dropped': [], 'empty_reason': '', 'knowledge_state': 'AI_PROPOSED', 'initiated_by': initiated_by}
    if fit_only:
        return append(root, {**row, 'kind': 'FIT_CHECK', 'usage': usage})
    if fit['fit']:
        # A chapter is never linked to its own book: the catalog leaves out every chapter of the same edition (11-10).
        edition = (item.get('book') or {}).get('edition_sha256')
        own = {i['_key'] for i in items if edition and i.get('kind') == 'book' and (i.get('book') or {}).get('edition_sha256') == edition} | {item_key}
        nodes = [n for n in catalog(items, saved_frameworks, saved_analyses) if n['source'].get('item') not in own]
        prompt = render(item, nodes, P, note)
        out = invoke(prompt, schema([n['id'] for n in nodes], [p['id'] for p in P]), {'prompt_sha256': sha(prompt), 'item': item_key, 'stage': 'links'})
        usage.append({'stage': 'links', **dict(getattr(invoke, 'usage', {}) or {})})
        link_fit, links, dropped = validate(out, P)
        row.update({'prompt_version': PROMPT_VERSION, 'prompt_sha256': sha(prompt), 'template_sha256': sha(PROMPT.read_text()), 'catalog_sha256': sha(prompt_view(nodes)),
                    'node_count': len(nodes), 'links': links, 'dropped': dropped, 'link_fit': link_fit, 'empty_reason': out.get('empty_reason', '')})
    row['usage'] = usage
    return append(root, row)


def review(root, item, run_id, link_id, decision, initiated_by='USER_ACTION'):
    if decision not in DECISIONS:
        raise ValueError('Invalid decision')
    run = next((r for r in rows(root, item) if r['kind'] == 'RUN' and r['run_id'] == run_id), None)
    if not run or not any(l['link_id'] == link_id for l in run['links']):
        raise ValueError('Unknown link')
    return append(root, {'kind': 'DECISION', 'version': VERSION, 'item': item, 'run_id': run_id, 'link_id': link_id, 'decision': decision, 'at': now(), 'initiated_by': initiated_by,
                         'meaning': 'saved relation, not User Confirmed' if decision == 'ACCEPT' else 'recorded decision'})


# ---------- projection for the reader ----------

def _imports(root):
    d = Path(root) / FOLDER / IMPORTS
    load = lambda n: json.loads((d / n).read_text()) if (d / n).is_file() else {}
    return load('signatures.json'), load('questions.json')


def graph(root, items, saved_frameworks, saved_analyses, research_questions):
    nodes = catalog(items, saved_frameworks, saved_analyses)
    by_key = {i['_key']: i for i in items}
    sig, qimp = _imports(root)
    sigs = sig.get('signatures', {})
    mechanisms = {}
    for n in nodes:
        s = sigs.get(n['id']) or {}
        mechanisms[n['id']] = {'id': n['id'], 'type': n['type'], 'type_label': TYPE_LABEL[n['type']], 'title': s.get('title') or n['title'],
                               'plain_title': bool(s.get('title')), 'original_title': n['title'], 'abstract': s.get('abstract_mechanism', ''),
                               'question_ids': s.get('question_ids', []), 'source_item': n['source'].get('item'),
                               'book': n['source'].get('book'), 'chapter_title': n['source'].get('chapter_title'), 'saved': n['type'].startswith('SAVED_')}
    links, runs = [], {}
    folder = Path(root) / FOLDER
    for p in sorted(folder.glob('*.jsonl')) if folder.is_dir() else []:
        rs = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
        run = max((r for r in rs if r['kind'] == 'RUN'), key=lambda r: r['at'], default=None)
        if not run:
            continue
        decided = {}
        for r in rs:
            if r['kind'] == 'DECISION' and r['run_id'] == run['run_id']:
                decided[r['link_id']] = {'ACCEPT': 'ACCEPTED', 'IGNORE': 'IGNORED'}.get(r['decision'])
        stale = run['item'] in by_key and by_key[run['item']]['_revision'] != run['source_revision']
        runs[run['item']] = {'run_id': run['run_id'], 'at': run['at'], 'origin': run['origin'], 'prompt_version': run.get('prompt_version'),
                             'model': (run.get('model') or {}).get('label') or (run.get('model') or {}).get('model'), 'fit': run.get('fit'),
                             'empty_reason': run.get('empty_reason'), 'stale': stale, 'count': len(run['links'])}
        for l in run['links']:
            if l['node_id'] not in mechanisms:
                continue
            links.append({**{k: l[k] for k in ('link_id', 'node_id', 'relation', 'title', 'abstract_mechanism', 'material_instance', 'evidence_paragraph_ids',
                                                'quote', 'difference', 'question_raised', 'issues', 'context') if k in l},
                          'id': run['run_id'] + ':' + l['link_id'], 'run_id': run['run_id'], 'item': run['item'], 'origin': run['origin'],
                          'prompt_version': run.get('prompt_version'), 'status': decided.get(l['link_id']) or 'PROPOSED',
                          'experiment_review': l.get('experiment_review')})
    questions = {q['id']: {'id': q['id'], 'text': q['text'], 'origin': 'RESEARCH_FOCUS', 'status': q.get('status', 'AI_INFERRED'), 'evidence': '', 'mechanisms': []}
                 for q in research_questions or []}
    for q in qimp.get('questions', []):
        questions[q['id']] = {'id': q['id'], 'text': q['text'], 'origin': q['origin'], 'status': 'AI_PROPOSED', 'evidence': q.get('evidence', ''), 'mechanisms': []}
        for item, node in q.get('supports', []):
            if node in mechanisms and node not in questions[q['id']]['mechanisms']:
                questions[q['id']]['mechanisms'].append(node)
    for m in mechanisms.values():
        for qid in m['question_ids']:
            if qid in questions and not qid.startswith('CQ') and m['id'] not in questions[qid]['mechanisms']:
                questions[qid]['mechanisms'].append(m['id'])
    linked = {l['node_id'] for l in links}
    keep = linked | {m for q in questions.values() for m in q['mechanisms']}
    srcs = {l['item'] for l in links} | {mechanisms[m]['source_item'] for m in keep}
    sources = {}
    for k in srcs:
        it = by_key.get(k)
        if not it:
            continue
        sources[k] = {'id': k, 'title': it['title'].split(' — ')[1] if it.get('kind') == 'book' and ' — ' in it['title'] else it['title'],
                      'kind': it.get('kind'), 'source_name': (it.get('source') or {}).get('name'), 'book': it['title'].split(' — ')[0] if it.get('kind') == 'book' else None}
    return {'version': VERSION, 'mechanisms': {k: v for k, v in mechanisms.items() if k in keep}, 'mechanism_count': len(mechanisms),
            'links': links, 'runs': runs, 'questions': questions, 'sources': sources, 'signature_origin': sig.get('origin'), 'prompt_version': PROMPT_VERSION}
