"""Source ladder demo (2026-11-14, shown only behind ?pi_layout=ladder).

Approved by the user 2026-11-14 ("批准阶梯图 demo：三篇来源（E256、搬家改命、Power and Progress），最多 6 次调用、输入合计
20 万 Token，?pi_layout=ladder 在 4393 实现"). For one source: the 1–2 bigger questions it answers (reusing a library
question where one fits), the 3–5 questions it opens beneath, and for each of those the library items that echo it.
"展开下一层" asks for one more level under a sub-question, on the reader's click.

research/nov14-ladder-demo/build.py writes the inputs (source paragraphs, library catalogue) and runs the first call per
source; the server only reads them, records reactions and runs expansions. Everything is an AI interpretation marked
RESEARCH_DEMO in private-data/qa/nov14-ladder-demo/: nothing touches Research Focus, the mechanism graph or saved items.
A quote that is not an exact span of an offered paragraph is dropped, an invented reference is dropped, never repaired.
"""
import datetime, json, os, re, time
from pathlib import Path

FOLDER = 'qa/nov14-ladder-demo'
STRATEGY = 'nov14-ladder-demo-v1'
MAX_CALLS, MAX_INPUT = 6, 200000
REL = ['支持', '延伸', '相反']
REACT = {'interesting', 'deepen', 'later', 'pass', 'clear'}


def folder(root): return Path(root) / FOLDER


def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


# Fitted on this demo's first three calls (Chinese-heavy prompts: 44–64k characters gave 41–55k input Tokens).
def estimate(prompt): return 10500 + int(0.72 * len(prompt))


def norm(s): return re.sub(r'\s+', '', s or '')


QUOTE = {'type': 'object', 'additionalProperties': False, 'required': ['paragraph_id', 'quote'],
         'properties': {'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'}}}
RELATED = {'type': 'array', 'maxItems': 3, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'relation', 'why'],
           'properties': {'ref': {'type': 'string'}, 'relation': {'type': 'string', 'enum': REL}, 'why': {'type': 'string'}}}}
SUB = {'type': 'object', 'additionalProperties': False, 'required': ['text', 'why', 'quote', 'related'],
       'properties': {'text': {'type': 'string'}, 'why': {'type': 'string'}, 'quote': QUOTE, 'related': RELATED}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['up', 'down', 'tensions'], 'properties': {
    'up': {'type': 'array', 'minItems': 1, 'maxItems': 2, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'why', 'quote'],
           'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'why': {'type': 'string'}, 'quote': QUOTE}}},
    'down': {'type': 'array', 'minItems': 3, 'maxItems': 5, 'items': SUB},
    'tensions': {'type': 'array', 'maxItems': 2, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['a', 'b', 'why'],
                 'properties': {'a': {'type': 'integer'}, 'b': {'type': 'integer'}, 'why': {'type': 'string'}}}}}}
EXPAND_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['children'], 'properties': {
    'children': {'type': 'array', 'minItems': 2, 'maxItems': 4, 'items': SUB}}}

RULES = """写作要求：
- 读者是人文、社会学、经济学与战略背景。他会顺着兴趣点开问题，不会核对你的说法，准确性完全由你负责。
- 每个问题写成一句读得懂的白话问句，不用压缩成术语的名词短语，不写任何编号。
- 好的问题要有区分力：它要能解释为什么两个看起来相似的情形结果不同。“一切都是权力和激励”式的问题不要写。
- why：一两句白话，说清这个问题是从这篇内容的哪里引出来的。
- quote：paragraph_id 必须是下面方括号里的段落编号，quote 必须是该段落中逐字连续的一段，不超过 80 字。找不到合适的原文就把两项都填空字符串，不得编造。
- related：从资料库目录里找最多 3 条也在回答这个问题的内容。ref 原样抄目录里的编号（S 开头的来源编号或机制编号）。relation 只能是“支持”“延伸”“相反”；why 用一句话说明那条内容讲了什么、和这个问题怎样相关。只在它确实在讲同一个机制或给出了相关案例时才连；主题相近但机制不同的不要连；找不到就给空数组，不要凑数。"""

LADDER = """你在为一位读者画一张以一篇内容为中心的问题图：往上，这篇内容实际在回答什么更大的问题；往下，它打开了哪些更具体的问题；再看读者的资料库里哪里也在讲这些问题。

中心内容：《{title}》（{kind}）

任务：
1. up：1–2 个这篇内容在回答的更大问题。先看“资料库已有的问题”清单：如果某个已有问题确实就是它在回答的，ref 填那个问题的编号，text 照抄原问题；只有清单里都不合适时，ref 填空字符串并新写一个问题。
2. down：3–5 个这篇内容打开的更具体的问题。它们要彼此不同，分别指向不同的环节、条件或解释，不要几个问题其实是同一个意思。
3. tensions：如果 down 里有两个问题指向互相冲突的解释（一个成立时另一个往往不成立），写在这里，a、b 填它们在 down 里的序号（从 1 开始），why 说明冲突在哪里。没有就给空数组。

{rules}

资料库已有的问题（编号 | 问题）：
{questions}

资料库目录（编号 | 类型 | 标题 | 提要）：
{catalog}

中心内容的{quote_kind}（每段前的方括号是段落编号）：
{paragraphs}
"""

EXPAND = """你在为一位读者把一个问题再往下拆一层。这个问题来自《{title}》（{kind}），读者觉得它值得深入。

要拆的问题：{text}
它从这篇内容引出的原因：{why}

任务：children：2–4 个更细的问题。每个问题指向这个问题里一个不同的环节、条件或可能的解释，让读者能看见这个问题内部的结构。

{rules}

资料库目录（编号 | 类型 | 标题 | 提要）：
{catalog}

中心内容的{quote_kind}（每段前的方括号是段落编号）：
{paragraphs}
"""


def inputs(root, slug): return json.loads((folder(root) / f'input-{slug}.json').read_text())


def usage(root):
    p = folder(root) / 'usage.jsonl'
    rows = [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []
    sent = [r for r in rows if r.get('status') in ('RETURNED', 'FAILED')]
    return {'calls': len(sent), 'input_tokens': sum(r.get('input_tokens') or r.get('estimate') or 0 for r in sent),
            'max_calls': MAX_CALLS, 'max_input': MAX_INPUT}


def call(root, slug, step, prompt, schema):
    """One model call inside the approved budget: refused before sending when it would pass 6 calls or 200k input Tokens."""
    import codex_backend as cb, model_backend as mb
    if STRATEGY not in cb.MANUAL_STRATEGIES: cb.MANUAL_STRATEGIES = tuple(cb.MANUAL_STRATEGIES) + (STRATEGY,)
    u, est = usage(root), estimate(prompt)
    if u['calls'] >= MAX_CALLS or u['input_tokens'] + est > MAX_INPUT:
        raise ValueError(f"已到这次 demo 的调用上限（{u['calls']}/{MAX_CALLS} 次，约 {u['input_tokens']} 输入 Token，本次约需 {est}）")
    model = json.loads((Path(root) / 'workspace/settings.json').read_text()).get('deep_model', 'sol61') if (Path(root) / 'workspace/settings.json').is_file() else 'sol61'
    cfg = {**mb.config_for(model), 'analysis_strategy': STRATEGY, 'user_click': True}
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


def window(paragraphs, quote, side=12):
    """An expansion only needs the passage around the sub-question's quote; the whole source when it is short or has no quote."""
    ids = list(paragraphs)
    if len(ids) <= 2 * side + 1 or not quote or quote['paragraph_id'] not in paragraphs: return paragraphs
    i = ids.index(quote['paragraph_id'])
    return {k: paragraphs[k] for k in ids[max(0, i - side): i + side + 1]}


def block(paragraphs): return '\n'.join(f'[{k}] {v}' for k, v in paragraphs.items())


def clean_quote(q, paragraphs):
    p = paragraphs.get(q.get('paragraph_id'))
    return {'paragraph_id': q['paragraph_id'], 'quote': q['quote']} if p and q.get('quote') and len(q['quote']) <= 120 and norm(q['quote']) in norm(p) else None


def clean_sub(s, inp, sid, counts):
    q = clean_quote(s['quote'], inp['paragraphs'])
    if s['quote'].get('quote') and not q: counts['quotes'] += 1
    related = []
    for r in s['related']:
        ref = inp['refs'].get(r['ref'])
        if not ref or ref['key'] in inp['exclude'] or any(x['key'] == ref['key'] for x in related): counts['refs'] += 1; continue
        related.append({'id': f'{sid}-r{len(related) + 1}', **ref, 'relation': r['relation'], 'why': r['why']})
    return {'id': sid, 'text': s['text'], 'why': s['why'], 'quote': q, 'related': related}


def generate(root, slug):
    inp = inputs(root, slug)
    prompt = LADDER.format(title=inp['title'], kind=inp['kind_label'], rules=RULES, questions=inp['questions_text'], catalog=inp['catalog'],
                           quote_kind=inp['quote_kind'], paragraphs=block(inp['paragraphs']))
    out, model = call(root, slug, 'ladder', prompt, SCHEMA)
    counts = {'quotes': 0, 'refs': 0}
    up = []
    for n, u in enumerate(out['up'], 1):
        ref = u['ref'] if u['ref'] in inp['questions'] else ''
        if u['ref'] and not ref: counts['refs'] += 1
        q = clean_quote(u['quote'], inp['paragraphs'])
        up.append({'id': f'U{n}', 'ref': ref, 'text': inp['questions'][ref] if ref else u['text'], 'why': u['why'], 'quote': q})
    down = [clean_sub(s, inp, f'D{n}', counts) for n, s in enumerate(out['down'], 1)]
    tensions = [{'a': f"D{t['a']}", 'b': f"D{t['b']}", 'why': t['why']} for t in out['tensions'] if 1 <= t['a'] <= len(down) and 1 <= t['b'] <= len(down) and t['a'] != t['b']]
    record = {'marker': 'RESEARCH_DEMO', 'kind': 'AI_INTERPRETATION', 'slug': slug, 'key': inp['key'], 'title': inp['title'], 'kind_label': inp['kind_label'],
              'quote_kind': inp['quote_kind'], 'model': model, 'generated_at': now(), 'dropped': counts,
              'note': '上级问题、子问题与库内关联都是 AI 生成；读者的反应只表示兴趣', 'up': up, 'down': down, 'tensions': tensions, 'children': {}}
    (folder(root) / f'ladder-{slug}.json').write_text(json.dumps(record, ensure_ascii=False, indent=1))
    return record


def ladders(root):
    return {r['key']: r for r in (json.loads(p.read_text()) for p in sorted(folder(root).glob('ladder-*.json')))}


def reactions(root):
    p = folder(root) / 'reactions.json'
    return json.loads(p.read_text()) if p.is_file() else {'marker': 'RESEARCH_DEMO', 'nodes': {}}


def load(root):
    ls = ladders(root)
    for r in ls.values():
        inp = inputs(root, r['slug'])
        r['paragraphs'] = {q['paragraph_id']: inp['paragraphs'][q['paragraph_id']] for n in nodes(r) if (q := n.get('quote'))}
        # 4394 reading trio: the Deep Dive section / competing explanation / method each node is tied to (links-<slug>.json).
        f = folder(root) / f"links-{r['slug']}.json"
        links = json.loads(f.read_text()) if f.exists() else {}
        r['links'], r['thesis'], r['links_extra'] = links.get('nodes', {}), links.get('thesis'), links.get('extra', [])
    return {'marker': 'RESEARCH_DEMO', 'ladders': ls, 'reactions': reactions(root)['nodes'], 'budget': usage(root)}


def nodes(r):
    out = list(r['up'])
    for d in r['down']: out += [d, *d['related']]
    for kids in r['children'].values():
        for c in kids: out += [c, *c['related']]
    return out


def log(root, row):
    with (folder(root) / 'events.jsonl').open('a') as f:
        f.write(json.dumps({'marker': 'RESEARCH_DEMO', 'at': now(), **row, 'via': os.environ.get('PERSONAL_INSIGHT_PORT', '4393')}, ensure_ascii=False) + '\n')


def find(root, slug):
    r = next((r for r in ladders(root).values() if r['slug'] == slug), None)
    if not r: raise ValueError('Unknown ladder')
    return r


def react(root, payload):
    slug, node, value = payload.get('ladder'), payload.get('node'), payload.get('value')
    r = find(root, slug)
    if value not in REACT or node not in {n['id'] for n in nodes(r)}: raise ValueError('Unknown node or reaction')
    log(root, {'type': 'react', 'ladder': slug, 'node': node, 'value': value})
    x = reactions(root)
    if value == 'clear': x['nodes'].pop(slug + '/' + node, None)
    else: x['nodes'][slug + '/' + node] = {'value': value, 'at': now()}
    tmp = folder(root) / 'reactions.json.tmp'
    tmp.write_text(json.dumps(x, ensure_ascii=False, indent=1))
    os.replace(tmp, folder(root) / 'reactions.json')
    return {'reactions': x['nodes']}


def expand(root, payload):
    """One more level under a top-level sub-question, on the reader's click; an existing level is never generated again."""
    slug, node = payload.get('ladder'), payload.get('node')
    r = find(root, slug)
    sub = next((d for d in r['down'] if d['id'] == node), None)
    if not sub: raise ValueError('Only a sub-question of this source can be expanded')
    if node in r['children']: return load(root)
    inp = inputs(root, slug)
    log(root, {'type': 'expand', 'ladder': slug, 'node': node})
    prompt = EXPAND.format(title=inp['title'], kind=inp['kind_label'], text=sub['text'], why=sub['why'], rules=RULES, catalog=inp['catalog'],
                           quote_kind=inp['quote_kind'], paragraphs=block(window(inp['paragraphs'], sub.get('quote'))))
    out, _ = call(root, slug, 'expand-' + node, prompt, EXPAND_SCHEMA)
    counts = {'quotes': 0, 'refs': 0}
    r = find(root, slug)
    r['children'][node] = [clean_sub(s, inp, f'{node}.{n}', counts) for n, s in enumerate(out['children'], 1)]
    r['dropped'] = {k: r['dropped'].get(k, 0) + v for k, v in counts.items()}
    (folder(root) / f'ladder-{slug}.json').write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return load(root)
