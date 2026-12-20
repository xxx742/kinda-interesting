"""Semantic comparison of a few local leads, started only by an explicit user action.

The configured model judges whether a relationship is meaningful; shared vocabulary is never enough. Its explanation is
an AI interpretation; quotes are kept only when they are exact spans of offered source paragraphs (structural validity,
not proof of meaning). Saving writes a stored candidate relationship, never a confirmation; rejecting only records the
decision. Every run and decision is appended.
"""
import hashlib
import json
import re
from pathlib import Path

import connection_discovery as cd
from framework_knowledge import catalog, binding, endpoint, evidence_error, digest, relation_id, source_units, TYPES, VERSION as RELATION_VERSION

VERSION = 'connection-semantic-v1.2'
REVALIDATION = 'connection-semantic-revalidation-v1'
RECEIPTS = 'connection-semantic'
MAX_PAIRS, PARAS, PARA_CHARS, QUOTE_MAX = 3, 5, 480, 120
EPISODE_CHARS = 800
VERDICTS = ['MEANINGFUL', 'NO_MEANINGFUL_RELATIONSHIP', 'UNCERTAIN']

CITE = {'type': 'object', 'additionalProperties': False, 'required': ['side', 'paragraph_id', 'quote', 'why'],
        'properties': {'side': {'type': 'string', 'enum': ['A', 'B']}, 'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'}, 'why': {'type': 'string'}}}
TEXT = ['explanation', 'shared_mechanism', 'differences', 'limits', 'uncertainties']
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['pairs'], 'properties': {'pairs': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['pair_id', 'verdict', 'relation_type', 'direction', *TEXT, 'support', 'challenge'],
    'properties': {'pair_id': {'type': 'string'}, 'verdict': {'type': 'string', 'enum': VERDICTS},
                   'relation_type': {'type': 'string', 'enum': sorted(TYPES) + ['NONE']}, 'direction': {'type': 'string', 'enum': ['A_TO_B', 'B_TO_A', 'SYMMETRIC', 'NONE']},
                   **{k: {'type': 'string'} for k in TEXT},
                   'support': {'type': 'array', 'maxItems': 4, 'items': CITE}, 'challenge': {'type': 'array', 'maxItems': 4, 'items': CITE}}}}}}

RULES = """你在判断两个知识对象之间是否存在有意义的关系，供研究者审阅。
- 共同词汇本身不构成关系。只有当两者在机制、条件或结论上确实相互说明、深化、包含、类比或对照时，才判断为 MEANINGFUL；证据不足选 UNCERTAIN；没有实质关系选 NO_MEANINGFUL_RELATIONSHIP。三者都是正常结果。
- relation_type：COMPONENT_OF（A 是 B 的组成部分）、DEEPENS（A 深化 B）、OVERLAPS_WITH、RELATED_BY_ANALOGY（跨领域类比）、CONTRASTS_WITH（结论或机制相反）；非 MEANINGFUL 时填 NONE。direction 说明 A、B 的方向；对称关系填 SYMMETRIC。
- explanation、shared_mechanism、differences、limits、uncertainties 都是你的解释，不得写成来源原话；没有内容时写“无”。
- support 与 challenge 只能引用下面给出的段落：side 为 A 或 B，paragraph_id 必须是该侧方括号中的编号（例如 p0063，不带 A/B 前缀），quote 必须是该段落中逐字连续的一段（不超过 120 字）。challenge 只放削弱这一关系或限定其适用范围的原文，不放你的评价。没有可引用的原文就留空数组。
"""


def brief(node):
    f = node['_framework']; src = node['_source']
    kind = '书籍章节' if node.get('kind') == 'BOOK_CHAPTER' else 'Saved Framework（用户保存，未确认）' if node.get('saved_framework_id') else '来源方法（AI 候选）'
    rows = [f"{node['name']}（{kind}；来源：{src.get('title', '')}）"]
    for label, key in (('问题', 'question'), ('用途', 'use')):
        if node.get(key): rows.append(f'{label}：{node[key]}')
    if isinstance(f, dict) and isinstance(f.get('limits'), str): rows.append('局限：' + f['limits'])
    if node.get('dimension_names'): rows.append('维度：' + '、'.join(node['dimension_names']))
    return '\n'.join(rows)


def paragraphs(node, shared, context=True):
    """Paragraphs of this node's source most related to the shared terms, in source order; each is an exact source span.
    A transcript offers whole paragraphs, since its lines are only a few characters; `context=False` rebuilds the prompt of an older run."""
    src = node['_source']; text = src['content']['text']; ranked = []
    if context and src.get('kind') == 'episode' and (src.get('transcript') or {}).get('segments'):
        spans = sorted((p['locator']['start'], p['id']) for p in src.get('evidence', []) if p.get('kind') == 'text')
        for i, u in enumerate(source_units(src)):
            body = text[u['start']:u['end']]; pid = next((x for s, x in spans if s >= u['start']), None)
            if pid: ranked.append((-sum(t in body for t in shared), i, pid, u['start'], body[:EPISODE_CHARS]))
        top = sorted(ranked)[:PARAS]
        return [{'id': pid, 'start': s, 'text': body, 'passage': True} for _, _, pid, s, body in sorted(top, key=lambda r: r[1]) if body.strip()]
    for i, p in enumerate(src.get('evidence', [])):
        if p.get('kind') != 'text': continue
        s, e = p['locator']['start'], p['locator']['end']; body = text[s:e]
        ranked.append((-sum(t in body for t in shared), i, p['id'], s, body[:PARA_CHARS]))
    top = sorted(ranked)[:PARAS]
    return [{'id': pid, 'start': s, 'text': body} for _, _, pid, s, body in sorted(top, key=lambda r: r[1]) if body.strip()]


def schema_for(pairs):
    """SCHEMA with paragraph_id restricted to the paragraphs actually offered, so an id the validator cannot match is refused at the wire."""
    ids = sorted({x['id'] for p in pairs for k in 'AB' for x in p['paragraphs'][k]}) or ['']
    cite = {**CITE, 'properties': {**CITE['properties'], 'paragraph_id': {'type': 'string', 'enum': ids}}}
    item = SCHEMA['properties']['pairs']['items']
    return {**SCHEMA, 'properties': {'pairs': {'type': 'array', 'items': {**item, 'properties': {**item['properties'],
            'support': {**item['properties']['support'], 'items': cite}, 'challenge': {**item['properties']['challenge'], 'items': cite}}}}}}


def request(nodes, candidates, legacy=False, context=True):
    """`legacy` rebuilds the v1 prompt (paragraphs labelled `[A:p…]`) so a stored run can be re-checked against its exact prompt."""
    pairs = []
    for i, c in enumerate(candidates[:MAX_PAIRS]):
        a, b = nodes[c['a']['id']], nodes[c['b']['id']]
        pairs.append({'pair_id': f'P{i + 1}', 'candidate_id': c['id'], 'a': a['id'], 'b': b['id'],
                      'paragraphs': {'A': paragraphs(a, c['shared_terms'], context and not legacy), 'B': paragraphs(b, c['shared_terms'], context and not legacy)}})
    blocks = []
    for p in pairs:
        side = lambda k, n: f"{k}：{brief(nodes[n])}\n{k} 的可引用段落：\n" + '\n'.join(f"[{k}:{x['id']}] {x['text']}" if legacy else f"[{x['id']}] {' '.join(x['text'].split()) if x.get('passage') else x['text']}" for x in p['paragraphs'][k])
        blocks.append(f"## {p['pair_id']}\n{side('A', p['a'])}\n\n{side('B', p['b'])}")
    rules = RULES.replace('该侧方括号中的编号（例如 p0063，不带 A/B 前缀）', '该侧给出的编号') if legacy else RULES
    prompt = rules + '\n' + '\n\n'.join(blocks) + '\n\n对每个 pair_id 返回一项判断。'
    return {'pairs': pairs, 'prompt': prompt, 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest()}


def paragraph_id(cite):
    """The bare paragraph id. `A:p0063` (the prompt's label echoed back) is accepted only when its prefix names the cited side."""
    pid = cite['paragraph_id'].strip(); side, sep, rest = pid.partition(':')
    return (rest if side == cite['side'] else None) if sep else pid


def ground(cite, pair, nodes, role):
    """Map a model citation to an exact source span; None when it does not match an offered paragraph verbatim."""
    pid = paragraph_id(cite)
    para = next((x for x in pair['paragraphs'][cite['side']] if x['id'] == pid), None)
    quote = cite['quote'].strip()
    if not para or not quote or len(quote) > QUOTE_MAX: return None
    node = nodes[pair['a'] if cite['side'] == 'A' else pair['b']]; span = para['id']
    if para.get('passage'):
        # The model reads a passage with its line breaks collapsed; the kept quote is the exact span of the source.
        hit = re.search(r'\s*'.join(map(re.escape, re.sub(r'\s+', '', quote))), para['text'])
        if not hit: return None
        start = para['start'] + hit.start(); quote = hit.group(0)
        span = next((p['id'] for p in node['_source'].get('evidence', []) if p.get('kind') == 'text' and p['locator']['start'] <= start < p['locator']['end']), para['id'])
    else:
        if quote not in para['text']: return None
        start = para['start'] + para['text'].index(quote)
    ev = {'node_id': node['id'], 'paragraph_id': span, 'start': start, 'end': start + len(quote), 'quote': quote,
          'source_revision': node['source_revision'], 'content_sha256': node['_source']['content']['sha256'], 'role': role, 'note': cite['why']}
    return None if evidence_error(ev, nodes) else ev


def validate(result, req, nodes):
    out, by_id = [], {p['pair_id']: p for p in req['pairs']}
    for x in result.get('pairs', []):
        pair = by_id.get(x['pair_id'])
        if not pair: continue
        support = [g for g in (ground(c, pair, nodes, 'support') for c in x['support']) if g]
        challenge = [g for g in (ground(c, pair, nodes, 'challenge') for c in x['challenge']) if g]
        dropped = len(x['support']) + len(x['challenge']) - len(support) - len(challenge)
        sides = {e['node_id'] for e in support}
        meaningful = x['verdict'] == 'MEANINGFUL' and x['relation_type'] != 'NONE'
        status = ('VALID' if sides == {pair['a'], pair['b']} else 'UNSUPPORTED') if meaningful else x['verdict']
        out.append({'pair_id': x['pair_id'], 'candidate_id': pair['candidate_id'], 'a': endpoint(nodes[pair['a']]), 'b': endpoint(nodes[pair['b']]),
                    'verdict': x['verdict'], 'relation_type': None if x['relation_type'] == 'NONE' else x['relation_type'], 'direction': x['direction'],
                    **{k: x[k] for k in TEXT}, 'support': support, 'challenge': challenge, 'dropped_citations': dropped, 'status': status,
                    'epistemic_status': 'AI_INFERRED', 'user_confirmed': False})
    missing = [p['pair_id'] for p in req['pairs'] if p['pair_id'] not in {r['pair_id'] for r in out}]
    return out, missing


def compare(root, items, saved, item, candidate_ids, invoke, model):
    """Run one bounded semantic comparison. `invoke(prompt, schema, req)` is the configured model route or a test fixture."""
    nodes = catalog(items, saved); history = cd.runs(root, item); leads = cd.latest_leads(history)
    chosen = [c for c in (leads or {}).get('candidates', []) if c['id'] in candidate_ids and cd.bound(c, nodes)['binding_valid']]
    if not chosen: raise ValueError('请先“寻找关联”，并选择仍然有效的线索。')
    if len(chosen) > MAX_PAIRS: raise ValueError(f'一次最多比较 {MAX_PAIRS} 对。')
    req = request(nodes, chosen)
    raw = invoke(req['prompt'], schema_for(req['pairs']), req)
    results, missing = validate(raw, req, nodes)
    return {'schema_version': cd.VERSION, 'run_id': digest([item, 'SEMANTIC', cd.now(), len(history)])[:16], 'kind': 'SEMANTIC', 'item': item,
            'created_at': cd.now(), 'initiated_by': 'USER_ACTION', 'method': VERSION, 'model': model, 'model_calls': 0 if model.get('provider') == 'fixture' else 1,
            'prompt_sha256': req['prompt_sha256'], 'leads_run': leads['run_id'], 'results': results, 'missing_pairs': missing,
            'receipt': getattr(invoke, 'receipt', {}).get('run')}


def receipt(root, run):
    """The stored model receipt of a semantic run, located by name or by prompt hash and checked against it."""
    from storage_cleanup import iter_run_entries, read_run_file
    folder = Path(root) / RECEIPTS
    if run.get('receipt'):
        candidates = [(run['receipt'], folder / run['receipt'])]
    else:
        candidates = [(name, p) for name, p, _ in iter_run_entries(folder, '*-' + run['prompt_sha256'][:8])]
    for _name, d in candidates:
        raw_exec = read_run_file(d, 'execution.json')
        raw_resp = read_run_file(d, 'response.json')
        if raw_exec and raw_resp:
            try:
                if json.loads(raw_exec.decode('utf-8')).get('prompt_sha256') == run['prompt_sha256']:
                    return d
            except ValueError:
                continue
    return None


def revalidate(root, items, saved, item, run_id, initiated_by='USER_ACTION'):
    """Re-check a stored model response with the current citation validator. No model call: the response is read from the
    run's receipt, and the offered paragraphs are rebuilt and proven identical through the prompt hash. Appends a new
    SEMANTIC row linked to the original; the original row is never rewritten. `initiated_by` keeps an agent run on the
    user's approval distinguishable from the user's own click."""
    if initiated_by not in ('USER_ACTION', 'AGENT_ON_USER_APPROVAL'): raise ValueError('Invalid initiator')
    nodes = catalog(items, saved); history = cd.runs(root, item)
    run = next((r for r in history if r['kind'] == 'SEMANTIC' and r['run_id'] == run_id), None)
    if not run or run.get('model', {}).get('provider') == 'fixture': raise ValueError('没有可重新核对的模型比较记录。')
    if any(r['kind'] == 'SEMANTIC' and r.get('revalidation_of') == run_id for r in history): raise ValueError('这次比较已经重新核对过。')
    if any(r['kind'] == 'REVIEW' and r['semantic_run'] == run_id for r in history): raise ValueError('这次比较已有审阅决定，不能重新核对。')
    leads = next((r for r in history if r['run_id'] == run['leads_run']), None)
    by_id = {c['id']: c for c in (leads or {}).get('candidates', [])}
    chosen = [by_id.get(x['candidate_id']) for x in run['results']]
    if not chosen or None in chosen: raise ValueError('找不到这次比较所用的线索记录。')
    req = next((r for r in (request(nodes, chosen, legacy=True), request(nodes, chosen, context=False), request(nodes, chosen)) if r['prompt_sha256'] == run['prompt_sha256']), None)
    if not req: raise ValueError('来源或框架已变化，无法证明段落与原比较一致；请刷新后重新比较。')
    d = receipt(root, run)
    if not d: raise ValueError('找不到这次比较的模型返回记录。')
    from storage_cleanup import read_run_file
    raw_resp = read_run_file(d, 'response.json')
    if not raw_resp: raise ValueError('找不到这次比较的模型返回记录。')
    results, missing = validate(json.loads(raw_resp.decode('utf-8')), req, nodes)
    return {'schema_version': cd.VERSION, 'run_id': digest([item, 'REVALIDATE', run_id])[:16], 'kind': 'SEMANTIC', 'item': item,
            'created_at': cd.now(), 'initiated_by': initiated_by, 'method': REVALIDATION, 'revalidation_of': run_id, 'model': run['model'],
            'model_calls': 0, 'prompt_sha256': run['prompt_sha256'], 'leads_run': run['leads_run'], 'results': results, 'missing_pairs': missing,
            'receipt': d.name}


def review(root, items, saved, knowledge, item, run_id, pair_id, decision):
    """One decision per result. SAVE stores a candidate relationship (user_confirmed stays False); REJECT only records it."""
    if decision not in ('SAVE', 'REJECT'): raise ValueError('Invalid decision')
    nodes = catalog(items, saved); history = cd.runs(root, item)
    run = next((r for r in history if r['kind'] == 'SEMANTIC' and r['run_id'] == run_id), None)
    result = next((x for x in (run or {}).get('results', []) if x['pair_id'] == pair_id), None)
    if not result: raise ValueError('Semantic result unavailable')
    if any(r['kind'] == 'REVIEW' and r['semantic_run'] == run_id and r['pair_id'] == pair_id for r in history): raise ValueError('这一结果已经处理过。')
    relation = None
    if decision == 'SAVE':
        if result['status'] != 'VALID': raise ValueError('只有有效、两端都有原文支持的“有意义关系”可以保存。')
        if binding(result['a'], nodes) or binding(result['b'], nodes): raise ValueError('来源或框架版本已变化；请刷新后重新比较。')
        a, b = (result['b'], result['a']) if result['direction'] == 'B_TO_A' else (result['a'], result['b'])
        kind = result['relation_type']; rid = relation_id(a['id'], b['id'], kind)
        if any(r['id'] == rid for r in knowledge.get('relationships', [])): raise ValueError('已有同一关系的已存记录。')
        evidence = [{k: v for k, v in e.items()} for e in result['support'] + result['challenge']]
        relation = {'id': rid, 'a': a, 'b': b, 'type': kind, 'candidate': True, 'user_confirmed': False, 'epistemic_status': 'AI_INFERRED',
                    'reason': result['explanation'], 'limits': result['limits'], 'differences': result['differences'], 'shared_mechanism': result['shared_mechanism'],
                    'uncertainties': result['uncertainties'], 'evidence': evidence, 'origin': 'USER_SAVED_SEMANTIC_CANDIDATE',
                    'provenance': {'semantic_run': run_id, 'pair_id': pair_id, 'model': run['model'], 'saved_at': cd.now()}}
        folder = Path(root) / 'framework-relations'; folder.mkdir(parents=True, exist_ok=True)
        path = folder / f'user-saved-{rid[:16]}.json'
        if path.exists(): raise ValueError('已有同一关系的已存记录。')
        path.write_text(json.dumps({'schema_version': RELATION_VERSION, 'relationships': [relation]}, ensure_ascii=False, indent=1))
    return cd.append(root, {'schema_version': cd.VERSION, 'run_id': digest([item, 'REVIEW', run_id, pair_id])[:16], 'kind': 'REVIEW', 'item': item,
                            'created_at': cd.now(), 'initiated_by': 'USER_ACTION', 'semantic_run': run_id, 'pair_id': pair_id, 'decision': decision,
                            'relation_id': relation['id'] if relation else None, 'user_confirmed': False})


def fixture(prompt, schema, req):
    """DETERMINISTIC TEST FIXTURE, not a model: cycles verdicts so every review path can be exercised offline."""
    out = []
    for i, p in enumerate(req['pairs']):
        verdict = VERDICTS[i % 3]; first = lambda k: p['paragraphs'][k][0] if p['paragraphs'][k] else None
        cites = [{'side': k, 'paragraph_id': first(k)['id'], 'quote': first(k)['text'][:30].strip(), 'why': '【测试夹具】'} for k in 'AB' if first(k)] if verdict == 'MEANINGFUL' else []
        out.append({'pair_id': p['pair_id'], 'verdict': verdict, 'relation_type': 'RELATED_BY_ANALOGY' if verdict == 'MEANINGFUL' else 'NONE',
                    'direction': 'SYMMETRIC' if verdict == 'MEANINGFUL' else 'NONE', 'explanation': '【测试夹具，非模型判断】' + ('两者可以相互类比。' if verdict == 'MEANINGFUL' else '没有可确立的关系。'),
                    'shared_mechanism': '【测试夹具】无', 'differences': '【测试夹具】无', 'limits': '【测试夹具】仅用于检验流程。', 'uncertainties': '【测试夹具】无',
                    'support': cites, 'challenge': []})
    return {'pairs': out}
