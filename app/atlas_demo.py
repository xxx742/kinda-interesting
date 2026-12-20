"""Question atlas demo, phase 2 (2026-11-15, 4394 only, behind ?pi_layout=ladder).

Approved by the user 2026-11-15 ("批准直接完成第一阶段和第二阶段…做到现在的 4394 的 demo 上"), on the plan in
content-intelligence/docs/nov15/PRODUCT_DIRECTION_QUESTION_ATLAS_2026-11-15.md: about 6 calls, at most 350k input Tokens.

The node is a question, shared across sources. One call per source writes, from the same reading, the 1–2 bigger
questions it answers (reusing a library or atlas question where it is the same), the 3–5 questions it opens (each a
determining factor or a competing explanation, reusing an atlas question where it is the same) and the source's own
answer to each: so the map and "这篇的回答" are one record and never need joining afterwards. One further call checks,
separately, which questions from different sources are the same and which is a narrower part of another (the 11-08
lesson: a fit check is its own call). No library catalogue is sent: sources meet through shared questions.

research/nov15-atlas/build.py writes the inputs and runs the calls; the server only reads and records reactions.
Everything is an AI interpretation marked RESEARCH_DEMO in private-data/qa/nov15-atlas/; a quote that is not an exact
span of an offered paragraph is dropped, an unknown question reference becomes a new question, nothing is repaired.
"""
import datetime, json, os, re, time
from pathlib import Path

FOLDER = 'qa/nov15-atlas'
STRATEGY = 'nov15-atlas-demo-v1'
MAX_CALLS, MAX_INPUT = 6, 350000
REACT = {'interesting', 'deepen', 'later', 'pass', 'clear'}


def folder(root): return Path(root) / FOLDER


def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def estimate(prompt): return 10500 + int(0.72 * len(prompt))  # fitted on the 11-14 calls


def norm(s): return re.sub(r'\s+', '', s or '')


QUOTE = {'type': 'object', 'additionalProperties': False, 'required': ['paragraph_id', 'quote'],
         'properties': {'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'}}}
ANSWER = {'type': 'object', 'additionalProperties': False, 'required': ['text', 'quote', 'alternative', 'reversal'],
          'properties': {'text': {'type': 'string'}, 'quote': QUOTE, 'alternative': {'type': 'string'}, 'reversal': {'type': 'string'}}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['thesis', 'up', 'down'], 'properties': {
    'thesis': {'type': 'object', 'additionalProperties': False, 'required': ['title', 'text'], 'properties': {'title': {'type': 'string'}, 'text': {'type': 'string'}}},
    'up': {'type': 'array', 'minItems': 1, 'maxItems': 2, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'why', 'answer'],
           'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'why': {'type': 'string'}, 'answer': ANSWER}}},
    'down': {'type': 'array', 'minItems': 3, 'maxItems': 5, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'kind', 'why', 'answer'],
             'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['决定因素', '竞争解释']}, 'why': {'type': 'string'}, 'answer': ANSWER}}}}}
MERGE_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['same', 'narrower'], 'properties': {
    'same': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ids', 'why'],
             'properties': {'ids': {'type': 'array', 'minItems': 2, 'maxItems': 4, 'items': {'type': 'string'}}, 'why': {'type': 'string'}}}},
    'narrower': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['child', 'parent', 'why'],
                 'properties': {'child': {'type': 'string'}, 'parent': {'type': 'string'}, 'why': {'type': 'string'}}}}}}

RULES = """写作要求：
- 读者是人文、社会学、经济学与战略背景。他顺着兴趣点开问题，不会核对你的说法，准确性完全由你负责。
- 每个问题写成一句读得懂的白话问句，不用压缩成术语的名词短语，不写编号。
- 好的问题有区分力：它能解释为什么两个看起来相似的情形结果不同。“一切都是权力和激励”式的空问题不要写。
- why：一两句白话，说清这个问题是从这篇内容的哪里引出来的。
- quote：paragraph_id 必须是下面方括号里的段落编号，quote 必须是该段落中逐字连续的一段，不超过 80 字。找不到合适的原文就把两项都填空字符串，不得编造。"""

ATLAS = """你在为一位读者把一篇内容放进他的“问题地图”。地图上的节点是问题，不是文章：每篇内容都在回答一两个更大的问题，又打开几个更具体的问题；不同内容会在同一个问题上相遇，读者就能比较它们的回答。

中心内容：《{title}》（{kind}）{note}

任务：
1. thesis：这篇内容的核心判断。title 一句话；text 三到五句，说清它主张什么、靠什么支撑。
2. up：1–2 个这篇内容在回答的更大问题。优先复用“地图上已有的上层问题”：确实是同一个问题时，ref 填它的编号、text 照抄；都不合适才把 ref 填空字符串并新写一个。
3. down：3–5 个这篇内容打开的更具体的问题。每个问题必须是下面两种之一，kind 字段注明：
   - 决定因素：什么条件决定了结果走向这边还是那边；
   - 竞争解释：同一现象有两种以上解释，这篇内容支持哪一种、没有排除哪一种。
   不要按人群或情境做分类式切分（例如“哪些人能……哪些人不能……”“同样是……为什么……”），几个问题不能其实是同一个意思。
   如果“地图上已有的子问题”里有一个和它是同一个问题（问的是同一个机制，两篇内容的回答可以直接放在一起比较），ref 填那个编号、text 照抄；否则 ref 填空字符串。只因主题相近不算同一个问题。
4. 为 up 和 down 里的每个问题写 answer，即这篇内容自己怎样回答这个问题：
   - text：三到五句白话，先给这篇内容的回答，再说它靠什么支撑；只写这篇内容实际给出的，不补外部知识。
   - quote：最能支撑这个回答的一段原文（规则见下）。
   - alternative：这篇内容没有排除的另一种解释，一两句；没有就填空字符串。
   - reversal：出现什么情况会推翻这篇内容的回答，一句；说不出就填空字符串。

{rules}

地图上已有的上层问题（编号 | 问题）：
{up_questions}

地图上已有的子问题（编号 | 问题 | 最早出自哪篇）：
{sub_questions}

中心内容的{quote_kind}（每段前的方括号是段落编号）：
{paragraphs}
"""

MERGE = """下面是一位读者的问题地图里，来自几篇不同内容的问题。请检查两件事，只依据问题本身和各篇的回答，不要牵强：

1. same：哪些问题其实是同一个问题——问的是同一个机制，各篇的回答可以直接放在一起比较。只因主题相近、关键词相同不算。ids 列出 2–4 个编号，why 一句话说明它们为什么是同一个问题。
2. narrower：哪个问题是另一个问题里更具体的一部分（回答了它，就推进了另一个问题的回答）。child 是更具体的那个，parent 是更大的那个；两者必须来自不同的内容，或 parent 是资料库已有的上层问题。why 一句话。

没有就给空数组。宁缺毋滥：读者会沿着这些连接从一篇走到另一篇，错误的连接比没有连接更糟。

问题清单（编号 | 层级 | 问题 | 来自 | 该篇的回答摘要）：
{rows}
"""


def inputs(root, slug): return json.loads((folder(root) / f'input-{slug}.json').read_text())


def read(root, name, default):
    p = folder(root) / name
    return json.loads(p.read_text()) if p.is_file() else default


def write(root, name, value):
    tmp = folder(root) / (name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    os.replace(tmp, folder(root) / name)


def usage(root):
    p = folder(root) / 'usage.jsonl'
    rows = [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []
    sent = [r for r in rows if r.get('status') in ('RETURNED', 'FAILED')]
    return {'calls': len(sent), 'input_tokens': sum(r.get('input_tokens') or r.get('estimate') or 0 for r in sent),
            'output_tokens': sum(r.get('output_tokens') or 0 for r in sent), 'max_calls': MAX_CALLS, 'max_input': MAX_INPUT}


def call(root, slug, step, prompt, schema):
    """One model call inside the approved budget: refused before sending when it would pass 6 calls or 350k input Tokens."""
    import codex_backend as cb, model_backend as mb
    if STRATEGY not in cb.MANUAL_STRATEGIES: cb.MANUAL_STRATEGIES = tuple(cb.MANUAL_STRATEGIES) + (STRATEGY,)
    u, est = usage(root), estimate(prompt)
    if u['calls'] >= MAX_CALLS or u['input_tokens'] + est > MAX_INPUT:
        raise ValueError(f"已到这次 demo 的调用上限（{u['calls']}/{MAX_CALLS} 次，约 {u['input_tokens']} 输入 Token，本次约需 {est}）")
    cfg = {**mb.config_for('sol61'), 'analysis_strategy': STRATEGY, 'user_click': True}
    run = folder(root) / 'runs' / f'{slug}-{step}-{time.strftime("%Y%m%dT%H%M%S")}'
    run.parent.mkdir(parents=True, exist_ok=True)
    t0, out, err = time.time(), None, ''
    try: out = mb.invoke(prompt, schema, cfg, run, data=str(root))
    except Exception as ex: err = str(ex)[:300]
    x = (json.loads((run / 'execution.json').read_text()).get('usage') if (run / 'execution.json').is_file() else None) or {}
    with (folder(root) / 'usage.jsonl').open('a') as f:
        f.write(json.dumps({'marker': 'RESEARCH_DEMO', 'at': now(), 'source': slug, 'step': step, 'model': cfg['model'], 'status': 'RETURNED' if out else 'FAILED', 'meter_duplicate': True,
                            'estimate': est, 'input_tokens': x.get('input_tokens'), 'output_tokens': x.get('output_tokens'), 'seconds': round(time.time() - t0), 'error': err}, ensure_ascii=False) + '\n')
    if out is None: raise ValueError(f'模型调用失败：{err}')
    return out, cfg['model']


def block(paragraphs): return '\n'.join(f'[{k}] {v}' for k, v in paragraphs.items())


def clean_quote(q, paragraphs):
    p = paragraphs.get(q.get('paragraph_id'))
    return {'paragraph_id': q['paragraph_id'], 'quote': q['quote']} if p and q.get('quote') and len(q['quote']) <= 120 and norm(q['quote']) in norm(p) else None


def ladders(root): return {r['slug']: r for r in (json.loads(p.read_text()) for p in sorted(folder(root).glob('ladder-*.json')))}


def prompt_for(root, slug):
    inp, qs, ls = inputs(root, slug), read(root, 'questions.json', {}), ladders(root)
    title = {k: l['title'] for k, l in ls.items()}
    ups = {**inp['questions'], **{k: q['text'] for k, q in qs.items() if q['level'] == 'up' and q['origin'] == 'AI'}}
    subs = [f"{k} | {q['text']} | 《{title.get(q['first_source'], q['first_source'])}》" for k, q in qs.items() if q['level'] == 'sub']
    note = '\n注意：下面不是原书文字，而是这本书各章的 AI 章节分析；回答写的是“按这些章节分析，这本书怎样回答”。' if inp['kind_label'] == '书' else ''
    return ATLAS.format(title=inp['title'], kind=inp['kind_label'], note=note, rules=RULES, up_questions='\n'.join(f'{k} | {v}' for k, v in ups.items()),
                        sub_questions='\n'.join(subs) or '（还没有）', quote_kind=inp['quote_kind'], paragraphs=block(inp['paragraphs'])), ups


def answer(a, paragraphs, counts):
    q = clean_quote(a['quote'], paragraphs)
    if a['quote'].get('quote') and not q: counts['quotes'] += 1
    return {'text': a['text'], 'quote': q, 'alternative': a['alternative'], 'reversal': a['reversal']}


def generate(root, slug):
    inp = inputs(root, slug)
    prompt, ups = prompt_for(root, slug)
    out, model = call(root, slug, 'atlas', prompt, SCHEMA)
    qs, counts = read(root, 'questions.json', {}), {'quotes': 0, 'refs': 0}
    new_id = lambda p: f"{p}{1 + sum(1 for k in qs if re.fullmatch(p + r'\d+', k))}"
    up = []
    for u in out['up']:
        if u['ref'] and u['ref'] not in ups: counts['refs'] += 1
        qid = u['ref'] if u['ref'] in ups else new_id('A')
        if qid not in qs: qs[qid] = {'id': qid, 'text': ups.get(qid, u['text']), 'level': 'up', 'origin': 'LIBRARY' if qid in inp['questions'] else 'AI', 'first_source': slug}
        up.append({'qid': qid, 'reused': qid in ups, 'why': u['why'], 'answer': answer(u['answer'], inp['paragraphs'], counts)})
    down = []
    for d in out['down']:
        ok = d['ref'] in qs and qs[d['ref']]['level'] == 'sub'
        if d['ref'] and not ok: counts['refs'] += 1
        qid = d['ref'] if ok else new_id('S')
        if qid not in qs: qs[qid] = {'id': qid, 'text': d['text'], 'level': 'sub', 'origin': 'AI', 'first_source': slug}
        down.append({'qid': qid, 'reused': ok, 'kind': d['kind'], 'why': d['why'], 'answer': answer(d['answer'], inp['paragraphs'], counts)})
    record = {'marker': 'RESEARCH_DEMO', 'kind': 'AI_INTERPRETATION', 'slug': slug, 'key': inp['key'], 'title': inp['title'], 'kind_label': inp['kind_label'],
              'quote_kind': inp['quote_kind'], 'model': model, 'generated_at': now(), 'dropped': counts, 'thesis': out['thesis'], 'up': up, 'down': down,
              'note': '问题、回答与跨来源连接都是 AI 生成；读者的反应只表示兴趣'}
    write(root, 'questions.json', qs)
    write(root, f'ladder-{slug}.json', record)
    return record


def merge(root, dry=False):
    """The separate check: which questions from different sources are the same, and which is a narrower part of another."""
    qs, ls = read(root, 'questions.json', {}), ladders(root)
    seen = {}
    for l in ls.values():
        for role in ('up', 'down'):
            for n in l[role]: seen.setdefault(n['qid'], []).append((l, n))
    rows = []
    for qid, uses in seen.items():
        q = qs[qid]
        for l, n in uses: rows.append(f"{qid} | {'上层' if q['level'] == 'up' else '子问题'} | {q['text']} | 《{l['title']}》 | {re.sub(r'\s+', ' ', n['answer']['text'])[:120]}")
    prompt = MERGE.format(rows='\n'.join(rows))
    if dry: return prompt
    out, model = call(root, 'all', 'merge', prompt, MERGE_SCHEMA)
    source_of = {qid: {l['slug'] for l, _ in uses} for qid, uses in seen.items()}
    alias, merges, narrower, dropped = {}, [], [], 0
    for g in out['same']:
        ids = [i for i in dict.fromkeys(g['ids']) if i in seen and i not in alias]
        if len(ids) < 2 or len({qs[i]['level'] for i in ids}) > 1: dropped += 1; continue
        keep = next((i for i in ids if qs[i]['origin'] == 'LIBRARY'), ids[0])
        for i in ids:
            if i != keep: alias[i] = keep
        merges.append({'keep': keep, 'ids': ids, 'why': g['why']})
    for e in out['narrower']:
        c, p = alias.get(e['child'], e['child']), alias.get(e['parent'], e['parent'])
        if c not in seen or p not in seen or c == p or (qs[p]['origin'] != 'LIBRARY' and not (source_of[p] - source_of[c])): dropped += 1; continue
        narrower.append({'child': c, 'parent': p, 'why': e['why']})
    write(root, 'merge.json', {'marker': 'RESEARCH_DEMO', 'kind': 'AI_INTERPRETATION', 'model': model, 'generated_at': now(),
                                'alias': alias, 'same': merges, 'narrower': narrower, 'dropped': dropped})
    return {'same': merges, 'narrower': narrower, 'dropped': dropped}


def reactions(root): return read(root, 'reactions.json', {'marker': 'RESEARCH_DEMO', 'nodes': {}})


def load(root):
    """Ladders with every question resolved through the merge, and per question the sources that answer it."""
    qs, ls, m = read(root, 'questions.json', {}), ladders(root), read(root, 'merge.json', {'alias': {}, 'narrower': [], 'same': []})
    alias = m['alias']
    res = lambda q: alias.get(q, q)
    out = {}
    for l in ls.values():
        inp = inputs(root, l['slug'])
        for role in ('up', 'down'):
            for n in l[role]: n['qid'] = res(n['qid'])
        l['paragraphs'] = {n['answer']['quote']['paragraph_id']: inp['paragraphs'][n['answer']['quote']['paragraph_id']] for role in ('up', 'down') for n in l[role] if n['answer']['quote']}
        out[l['key']] = l
    questions = {}
    for k, q in qs.items():
        if k in alias: continue
        questions[k] = {**q, 'sources': [], 'parents': [], 'children': [], 'merged': next((g for g in m['same'] if g['keep'] == k), None)}
    for l in out.values():
        for role in ('up', 'down'):
            for n in l[role]:
                questions[n['qid']]['sources'].append({'key': l['key'], 'slug': l['slug'], 'title': l['title'], 'kind_label': l['kind_label'], 'role': role, 'answer': n['answer']['text']})
    for e in m['narrower']:
        questions[e['child']]['parents'].append({'id': e['parent'], 'why': e['why']})
        questions[e['parent']]['children'].append({'id': e['child'], 'why': e['why']})
    return {'marker': 'RESEARCH_DEMO', 'ladders': out, 'questions': questions, 'reactions': reactions(root)['nodes'], 'budget': usage(root)}


def log(root, row):
    with (folder(root) / 'events.jsonl').open('a') as f:
        f.write(json.dumps({'marker': 'RESEARCH_DEMO', 'at': now(), **row, 'via': os.environ.get('PERSONAL_INSIGHT_PORT', '4394')}, ensure_ascii=False) + '\n')


def react(root, payload):
    """Interest in a question, wherever it appears: the key is the question, not the source."""
    node, value = payload.get('node'), payload.get('value')
    if value not in REACT or node not in load(root)['questions']: raise ValueError('Unknown question or reaction')
    log(root, {'type': 'react', 'node': node, 'value': value, 'from': payload.get('from')})
    x = reactions(root)
    if value == 'clear': x['nodes'].pop(node, None)
    else: x['nodes'][node] = {'value': value, 'at': now()}
    write(root, 'reactions.json', x)
    return {'reactions': x['nodes']}
