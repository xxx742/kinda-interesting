"""User-initiated connection discovery over existing knowledge. Local and deterministic: no model call.

Candidates are system suggestions bound to exact source versions and exact quotes. They never become stored
relationships, Saved knowledge or User Confirmed judgments; every Find / Refresh run is appended, never rewritten.
"""
import datetime
import json
import math
import re
from pathlib import Path
from framework_knowledge import catalog, binding, endpoint, evidence_error, digest, with_context

VERSION = 'connection-candidates-v1'
METHOD = 'local-term-overlap-v2'
FOLDER = 'connection-candidates'
MIN_SHARED, MIN_SCORE, LIMIT, QUOTE = 3, 6.0, 5, 160  # LIMIT applies to each own object, so every framework of the page keeps its own leads
# Function words and discourse glue that would otherwise dominate CJK bigram overlap.
STOP = set('一个 我们 可以 这个 没有 就是 不是 他们 自己 什么 因为 所以 如果 但是 进行 通过 以及 需要 可能 这些 那些 时候 已经 还是 而是 或者 也是 并且 其中 对于 关于 这种 一种 不会 之间 问题 方式 情况 结果 能够 出现 成为 不同 是否 当前 相关 来源 框架 分析 方法 判断 条件 决策 选择 用户'.split())


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')


def strings(value):
    if isinstance(value, str): yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            if not k.startswith('_') and k not in ('id', 'evidence', 'evidence_ids', 'source_revision'): yield from strings(v)
    elif isinstance(value, list):
        for v in value: yield from strings(v)


# Characters that glue words together; a bigram containing one usually spans a word boundary.
GLUE = set('的了和与或并是在不也就都而被把对从到将可以后前其之为且若等这那有能会要让个们着过及于由向比更很最又再还只但所该每各此')


def terms(text):
    """Concept bigrams that recur at least twice in the text; boundary-spanning and function-word pairs are dropped."""
    counts = {}
    for run in re.findall(r'[\u4e00-\u9fff]+', text):
        for i in range(len(run) - 1):
            t = run[i:i + 2]
            if t[0] not in GLUE and t[1] not in GLUE and t not in STOP: counts[t] = counts.get(t, 0) + 1
    for w in re.findall(r'[A-Za-z][A-Za-z\-]{2,}', text): counts[w.lower()] = counts.get(w.lower(), 0) + 1
    return {t for t, c in counts.items() if c >= 2}


def canonical(nodes):
    """A source method the user saved is one framework with two catalog entries (saved:… and method:…). Leads always name
    the saved entry, so a lead is incident to the Saved Framework the reader selects and the same pair is never listed twice."""
    saved = {(n['analysis_id'], n['method_id']): n['id'] for n in nodes.values() if n.get('saved_framework_id')}
    return {i: i if n.get('saved_framework_id') else saved.get((n.get('analysis_id'), n.get('method_id')), i) for i, n in nodes.items()}


def eligible(nodes, item):
    """Own objects of this item, and the existing knowledge they may be compared against; a saved method's twin is left out."""
    canon = canonical(nodes)
    own = [n for n in nodes.values() if n['item'] == item and n.get('kind') != 'BOOK_CHAPTER' and canon[n['id']] == n['id']]
    others = [n for n in nodes.values() if n['item'] != item and n.get('kind') != 'BOOK_CHAPTER' and canon[n['id']] == n['id']]
    return own, others


def preliminary(nodes, item, existing=(), limit=LIMIT):
    """Cheap pre-check shown before any user action: weighted term overlap between frameworks. Nothing is written.
    Pairs that already have a stored relationship are left out: they are not new connections. Each own object keeps up to
    `limit` leads of its own; a target may be a lead for several own objects, since each pair is a different comparison."""
    canon = canonical(nodes)
    existing = {frozenset(canon.get(x, x) for x in p) for p in existing}
    own, others = eligible(nodes, item)
    bags = {n['id']: terms(' '.join(strings(n['_framework']))) for n in own + others}
    df = {}
    for b in bags.values():
        for t in b: df[t] = df.get(t, 0) + 1
    idf = {t: math.log(1 + len(bags) / c) for t, c in df.items()}
    out = []
    for a in own:
        mine = []
        for b in others:
            shared = bags[a['id']] & bags[b['id']]
            score = sum(idf[t] for t in shared)
            if len(shared) >= MIN_SHARED and score >= MIN_SCORE and frozenset((a['id'], b['id'])) not in existing:
                mine.append({'a': a['id'], 'b': b['id'], 'score': round(score, 2), 'shared_terms': sorted(shared, key=lambda t: (-idf[t], t))[:12]})
        out += sorted(mine, key=lambda p: (-p['score'], p['b']))[:limit]
    out.sort(key=lambda p: (-p['score'], p['a'], p['b']))
    return {'item': item, 'own': len(own), 'compared': len(others), 'pairs': out, 'method': METHOD, 'model_calls': 0}


def quote_for(node, shared):
    """The paragraph of this node's source that carries most shared terms, as an exact, verifiable quote."""
    source = node['_source']; text = source['content']['text']; best = None
    for p in source.get('evidence', []):
        if p.get('kind') != 'text': continue
        s, e = p['locator']['start'], p['locator']['end']; para = text[s:e]
        hits = [t for t in shared if t in para]
        if hits and (best is None or len(hits) > len(best[2])): best = (s, e, hits, p['id'])
    if not best:
        # A source in another language than its method (an English book, a Chinese method) shares no terms with its own
        # text. The method's own cited span is then the quote: exact and verifiable, but not a term match.
        cited = {(x.get('source_locator') or {}).get('paragraph_id') or x.get('paragraph_id') for x in (node.get('_framework') or {}).get('evidence') or [] if isinstance(x, dict)}
        span = next((p for p in source.get('evidence', []) if p.get('kind') == 'text' and p['id'] in cited), None)
        if not span: return None
        s, e = span['locator']['start'], span['locator']['end']; hi = min(e, s + QUOTE)
        return {'node_id': node['id'], 'paragraph_id': span['id'], 'start': s, 'end': hi, 'quote': text[s:hi],
                'source_revision': node['source_revision'], 'content_sha256': source['content']['sha256'], 'matched_terms': [], 'basis': 'METHOD_CITED_SPAN'}
    s, e, hits, pid = best; para = text[s:e]
    first = min(para.find(t) for t in hits); lo = s + max(0, first - 40); hi = min(e, lo + QUOTE)
    row = {'node_id': node['id'], 'paragraph_id': pid, 'start': lo, 'end': hi, 'quote': text[lo:hi],
           'source_revision': node['source_revision'], 'content_sha256': source['content']['sha256'], 'matched_terms': hits[:8]}
    return row


def compare(nodes, item, existing=()):
    """The Find step: turn pre-check pairs into evidence-grounded candidates; pairs without a verifiable quote on both sides are dropped."""
    out = []
    for p in preliminary(nodes, item, existing)['pairs']:
        a, b = nodes[p['a']], nodes[p['b']]
        ev = [quote_for(a, p['shared_terms']), quote_for(b, p['shared_terms'])]
        if not all(ev) or any(evidence_error(e, nodes) for e in ev): continue
        out.append({'id': digest([METHOD, a['id'], b['id']]), 'a': endpoint(a), 'b': endpoint(b), 'score': p['score'], 'shared_terms': p['shared_terms'],
                    'evidence': ev, 'status': 'SYSTEM_CANDIDATE', 'basis': 'LEXICAL_OVERLAP', 'relation_type': None,
                    'user_confirmed': False, 'saved': False,
                    'note': '方法文字有重合；跨语言的一端引用该方法自己引用的原文段，不是原文术语匹配。未判断是否真的相关。' if any(x.get('basis') == 'METHOD_CITED_SPAN' for x in ev) else '两端文字有重合；未判断它们是否真的相关、以何种方式相关。'})
    return out


def path_for(root, item):
    return Path(root) / FOLDER / (digest(item)[:20] + '.jsonl')


def runs(root, item):
    p = path_for(root, item)
    if not p.exists() or p.is_symlink(): return []
    rows = [json.loads(line) for line in p.read_text().splitlines() if line.strip()]
    return [r for r in rows if r.get('schema_version') == VERSION and r.get('item') == item]


def append(root, row):
    p = path_for(root, row['item']); p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('a') as f: f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + '\n')
    return row


def pairs(knowledge):
    return [(r['a']['id'], r['b']['id']) for r in knowledge.get('relationships', [])]


def stored_check(knowledge, nodes, item):
    """Stored relationships touching this item, with their current binding state. Read-only."""
    own = {n['id'] for n in nodes.values() if n['item'] == item}
    return [{'id': r['id'], 'type': r['type'], 'a': r['a']['id'], 'b': r['b']['id'], 'binding_valid': r['binding_valid'], 'issues': r.get('issues', [])}
            for r in knowledge.get('relationships', []) if r['a']['id'] in own or r['b']['id'] in own]


def bound(candidate, nodes):
    issues = [x for x in (binding(candidate['a'], nodes), binding(candidate['b'], nodes)) if x]
    issues += [x for x in (evidence_error(e, nodes) for e in candidate['evidence'] if e['node_id'] in nodes) if x]
    return {**candidate, 'binding_valid': not issues, 'issues': list(dict.fromkeys(issues))}


LEADS = ('FIND', 'REFRESH')


def latest_leads(rows):
    leads = [r for r in rows if r['kind'] in LEADS]
    return leads[-1] if leads else None


def identity(cands):
    return sorted((c['id'], c['a']['version'], c['a']['source_revision'], c['b']['version'], c['b']['source_revision']) for c in cands)


def row(item, kind, previous, **fields):
    return {'schema_version': VERSION, 'run_id': digest([item, kind, now(), len(previous)])[:16], 'kind': kind, 'item': item, 'created_at': now(),
            'initiated_by': 'USER_ACTION', **fields}


def find(root, items, saved, knowledge, item):
    """Find: look for potentially new related objects. Nothing is appended when the leads are identical to the last run."""
    nodes = catalog(items, saved)
    if not eligible(nodes, item)[0]: raise ValueError('这条内容还没有可比较的知识对象（需要先有 Deep Dive）。')
    found = compare(nodes, item, pairs(knowledge)); history = runs(root, item); prev = latest_leads(history)
    if prev and identity(found) == identity(prev['candidates']):
        return {'kind': 'FIND', 'changed': False, 'message': '没有新的或变化的线索；没有新增记录。'}
    prior = {c['id']: bound(c, nodes) for c in (prev['candidates'] if prev else [])}; ids = {c['id'] for c in found}
    diff = {'added': [c['id'] for c in found if c['id'] not in prior],
            'unchanged': [c['id'] for c in found if c['id'] in prior and prior[c['id']]['binding_valid']],
            'rebound': [c['id'] for c in found if c['id'] in prior and not prior[c['id']]['binding_valid']],
            'stale': [i for i, c in prior.items() if not c['binding_valid'] and i not in ids],
            'dropped': [i for i, c in prior.items() if c['binding_valid'] and i not in ids]}
    r = append(root, row(item, 'FIND', history, method=METHOD, model_calls=0, candidates=found, previous_run=prev['run_id'] if prev else None,
                         diff=diff if prev else None, stored_relations=stored_check(knowledge, nodes, item)))
    return {'kind': 'FIND', 'changed': True, 'run_id': r['run_id'], 'diff': r['diff']}


def refresh(root, items, saved, knowledge, item):
    """Refresh: revalidate the last leads and the stored relationships against current sources. It does not look for new
    objects (that is Find). A run is appended only when something actually changed."""
    nodes = catalog(items, saved); history = runs(root, item); prev = latest_leads(history)
    stored = stored_check(knowledge, nodes, item)
    before = {r['id']: r['binding_valid'] for r in (prev or {}).get('stored_relations', [])}
    stored_changed = [r['id'] for r in stored if prev and before.get(r['id']) != r['binding_valid']] + [i for i in before if i not in {r['id'] for r in stored}]
    current = {c['id']: c for c in compare(nodes, item, pairs(knowledge))} if prev else {}
    kept, rebound, stale = [], [], []
    for c in (prev['candidates'] if prev else []):
        if bound(c, nodes)['binding_valid']: kept.append(c)
        elif c['id'] in current: rebound.append(current[c['id']])
        else: stale.append(c['id'])
    if not (rebound or stale or stored_changed):
        return {'kind': 'REFRESH', 'changed': False, 'message': '来源与知识没有变化：线索和已存关系都仍然有效，没有新增记录。'}
    r = append(root, row(item, 'REFRESH', history, method=METHOD, model_calls=0, candidates=kept + rebound, previous_run=prev['run_id'] if prev else None,
                         diff={'added': [], 'unchanged': [c['id'] for c in kept], 'rebound': [c['id'] for c in rebound], 'stale': stale, 'dropped': [], 'stored_changed': stored_changed},
                         stored_relations=stored))
    return {'kind': 'REFRESH', 'changed': True, 'run_id': r['run_id'], 'diff': r['diff']}


def view(root, items, saved, knowledge, item, outcome=None, model=None):
    """What the Connections tab shows: pre-check, the latest leads with live binding state, semantic results with their
    review decisions, and run history summaries."""
    nodes = catalog(items, saved); history = runs(root, item); latest = latest_leads(history)
    if latest: latest = {**latest, 'candidates': [{**bound(c, nodes), 'evidence': with_context(c['evidence'], nodes)} for c in latest['candidates']]}
    reviews = {(r['semantic_run'], r['pair_id']): r for r in history if r['kind'] == 'REVIEW'}
    semantic = [{**r, 'results': [{**x, 'support': with_context(x['support'], nodes), 'challenge': with_context(x['challenge'], nodes), 'review': reviews.get((r['run_id'], x['pair_id'])), 'binding_valid': not [b for b in (binding(x['a'], nodes), binding(x['b'], nodes)) if b]}
                                  for x in r['results']]} for r in history if r['kind'] == 'SEMANTIC']
    return {'item': item, 'preliminary': preliminary(nodes, item, pairs(knowledge)) if eligible(nodes, item)[0] else None, 'latest': latest,
            'semantic': semantic, 'model': model, 'outcome': outcome,
            'history': [{'run_id': r['run_id'], 'kind': r['kind'], 'created_at': r['created_at'], 'count': len(r.get('candidates') or r.get('results') or []),
                         'diff': r.get('diff'), 'decision': r.get('decision'), 'provider': (r.get('model') or {}).get('provider')} for r in history],
            'stored_relations': stored_check(knowledge, nodes, item)}
