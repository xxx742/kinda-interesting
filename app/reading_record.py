"""Reading record v3 trial (R1 overnight run, 2026-11-16, Paris). A comparison experiment only: it does not adopt R-1.

User approval (2026-11-15 night): "试生成，最多 7 次调用、25 万输入 Token，不自动重试。试生成只是对照实验，不代表采用 R-1。"

One call per source writes, from the same reading, three layers that today come from two separate calls:
- the argument reconstruction (what Deep v2 gives: sections of plain-language prose, each paragraph pointing at the
  source paragraphs it rests on);
- the question layer (what the 11-15 atlas gives: thesis, bigger questions, opened questions, each source's answer);
- each answer names the reconstruction sections it draws on, so the Deep Dive notes column needs no guessing.
A separate merge call then checks same / narrower questions across sources (the 11-08 lesson: judgement is its own call).

Inputs are the 11-15 atlas inputs (qa/nov15-atlas/input-*.json: the numbered paragraphs and the library's questions).
Everything is written to qa/nov16-reading-v3/, marked AI_INTERPRETATION / RESEARCH_DEMO; nothing is repaired, a quote
that is not an exact span of its paragraph is dropped and counted. Every call is also appended to the unified usage
ledger private-data/model-usage.jsonl.

The gate (checked after the first source; any failure stops all further calls, no retry):
- the call returned schema-valid output;
- at most 10% of the quotes are dropped;
- every answer names at least one existing reconstruction section;
- the reconstruction is at least 70% as long as the longest existing Deep v2 for that source.
"""
from paths import DATA_ROOT
import datetime, json, os, re, time
from pathlib import Path

import atlas_demo as ad

VERSION = 'reading-record-v3-trial'
FOLDER = 'qa/nov16-reading-v3'
INPUTS = 'qa/nov15-atlas'
STRATEGY = 'nov16-reading-record-v3-trial'
MODEL = 'sol61'  # the user's current Deep Dive model (settings deep_model), not changed here
MAX_CALLS, MAX_INPUT = 7, 250000
ORDER = ('e256', 'pp', 'jobs', 'moving', 'saving')
MAX_DROP, MIN_LENGTH = 0.10, 0.70


def folder(root): return Path(root) / FOLDER


def now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


# 12-12 (user): citation lists only point at where the source supports a claim; one extra pointer must not discard a
# whole 读透 (a Gemini run cited 3 sections where 2 were allowed). Content lists (solutions, questions, quotes) keep their limits.
CITE_SECTIONS = 4
CITE_PARAGRAPHS = 8
SECTION = {'type': 'object', 'additionalProperties': False, 'required': ['id', 'heading', 'paragraphs'], 'properties': {
    'id': {'type': 'string'}, 'heading': {'type': 'string'},
    'paragraphs': {'type': 'array', 'minItems': 1, 'maxItems': 4, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['text', 'source_paragraphs'],
                   'properties': {'text': {'type': 'string'}, 'source_paragraphs': {'type': 'array', 'maxItems': CITE_PARAGRAPHS, 'items': {'type': 'string'}}}}}}}
ANSWER = {'type': 'object', 'additionalProperties': False, 'required': ['text', 'quote', 'alternative', 'reversal', 'sections'],
          'properties': {'text': {'type': 'string'}, 'quote': ad.QUOTE, 'alternative': {'type': 'string'}, 'reversal': {'type': 'string'},
                         'sections': {'type': 'array', 'minItems': 1, 'maxItems': CITE_SECTIONS, 'items': {'type': 'string'}}}}
# R1h (2026-11-17): v3.2 — 思考路径 (moves) replaces 怎么办: the thinking actions the author actually makes in this piece, in the order of the argument.
MOVE_TYPES = ['换问法', '分清因果方向', '找竞争解释', '案例对照', '拆开变量', '划定边界']
MOVE = {'type': 'object', 'additionalProperties': False, 'required': ['type', 'move', 'how', 'sections', 'quote', 'reveals', 'question', 'limit'], 'properties': {
    'type': {'type': 'string', 'enum': MOVE_TYPES}, 'move': {'type': 'string'}, 'how': {'type': 'string'},
    'sections': {'type': 'array', 'minItems': 1, 'maxItems': CITE_SECTIONS, 'items': {'type': 'string'}}, 'quote': ad.QUOTE,
    'reveals': {'type': 'string'}, 'question': {'type': 'string'}, 'limit': {'type': 'string'}}}
# R1j (2026-11-21): v3.3 — 解法卡 (solutions) replaces 思考路径: the solutions the author actually gives, each as a card that can be
# reused in a class of the reader's own decisions (borrowing cangjie-skill's future trigger and boundary, bookleme's ordered questions).
SOLUTION = {'type': 'object', 'additionalProperties': False,
            'required': ['solution', 'gist', 'when', 'check', 'ask', 'overturns', 'why', 'question', 'sections', 'quotes', 'examples', 'warned'], 'properties': {
    'solution': {'type': 'string'}, 'gist': {'type': 'string'}, 'when': {'type': 'string'},
    'check': {'type': 'object', 'additionalProperties': False, 'required': ['q', 'yes', 'no', 'basis'], 'properties': {
        'q': {'type': 'string'}, 'yes': {'type': 'string'}, 'no': {'type': 'string'}, 'basis': {'type': 'string', 'enum': ['author', 'ai', 'mixed']}}},
    'ask': {'type': 'array', 'minItems': 2, 'maxItems': 4, 'items': {'type': 'string'}}, 'overturns': {'type': 'string'}, 'why': {'type': 'string'},
    'question': {'type': 'string'}, 'sections': {'type': 'array', 'minItems': 1, 'maxItems': CITE_SECTIONS, 'items': {'type': 'string'}},
    'quotes': {'type': 'array', 'minItems': 1, 'maxItems': 2, 'items': ad.QUOTE}, 'examples': {'type': 'array', 'maxItems': 2, 'items': {'type': 'string'}},
    'warned': {'type': 'string'}}}
# R1l / K5: every place the author proposes how to see or handle something, before the cards (kept verbatim-only with the record).
INVENTORY = {'type': 'object', 'additionalProperties': False, 'required': ['paragraph_id', 'quote', 'kind', 'note'], 'properties': {
    'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['换掉问题', '推翻前提', '做法', '立场']}, 'note': {'type': 'string'}}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['thesis', 'sections', 'boundary', 'up', 'down', 'inventory', 'solutions'], 'properties': {
    'thesis': ad.SCHEMA['properties']['thesis'],
    'sections': {'type': 'array', 'minItems': 3, 'maxItems': 7, 'items': SECTION},
    'boundary': {'type': 'string'},
    'up': {'type': 'array', 'minItems': 1, 'maxItems': 2, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'why', 'answer'],
           'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'why': {'type': 'string'}, 'answer': ANSWER}}},
    'down': {'type': 'array', 'minItems': 3, 'maxItems': 5, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'kind', 'why', 'answer'],
             'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['决定因素', '竞争解释']}, 'why': {'type': 'string'}, 'answer': ANSWER}}},
    'inventory': {'type': 'array', 'items': INVENTORY}, 'solutions': {'type': 'array', 'maxItems': 6, 'items': SOLUTION}}}

# R1l / K5 (2026-11-26): the reader's own feedback on 解法卡 as a rubric; the record call writes cards against it and a separate
# self-revision call (reading_record_live.revise_solutions) checks every card against it again. Accepted by the user after R1l.
RUBRIC = """评判标准（读者本人给过的反馈，写卡和改卡都必须满足）：
1. 标题写作者换掉了什么问题或推翻了什么前提，不写做法。做法放进展开。
2. “什么时候拿出来”只写读者本人在一类决策里的时刻；不写别人在说什么，不写台词，不写读者很少会遇到的具体处境。
3. “先判断”是一个真正起决定作用的条件（例如“这个选择有多可逆？”）；“是 / 否”两种用法都要有用，不写牵强的例外。
4. “自问”是读者做决定时能直接拿来问自己的问句；尽量用作者自己的问题；不写步骤。
5. 只留不读原文就想不到的卡：常识建议不成卡；作者对人生或世界的立场总结不单独成卡，作为相关卡的原文；例子并入它说明的那张卡。
6. 卡片必须能用在读者自己的决策上；只帮助理解一个解释、不会改变任何决定的内容，不成卡（它属于 Deep Dive）。
7. 宁少勿滥：通常 2–5 张；作者没有给出解法时输出空数组。
8. 不写这张卡和其他卡的区别或关联。"""

PROMPT = """你在为一位读者完成一次完整的阅读：先把这篇内容的论证重建清楚，再把它放进读者的“问题地图”。两部分出自同一次阅读，问题的回答要指回你重建的论证。

中心内容：《{title}》（{kind}）{note}

第一部分 · 论证重建
1. thesis：核心判断。title 一句话；text 三到五句，说清它主张什么、靠什么支撑。
2. sections：4–6 节，按作者论证展开的顺序。每节：
   - id：依次写 R1、R2……；
   - heading：一句完整的白话判断（不是名词短语），说出这一节的要点；
   - paragraphs：2–3 段，每段 150–300 字。写清作者的主张、证据、前提和推理，不只是复述；作者没证明的地方要指出来；你自己的推论要明说是推论（例如“由此可以推论”），不得冒充作者观点；source_paragraphs 列出这段依据的段落编号（方括号里的编号，最多 6 个）。
   没读过原文的人读完这几节，应能理解作者的整体论证、它的证据强弱和边界。
3. boundary：1–2 句，不超过 80 字。只写一条最要紧的限制：读者把这篇内容的主要结论用到别处时，最容易在哪里用错。不要逐条列举原文没做的事（没有数据、没有对照、没有长期跟踪之类），不重复前面各节已经说过的证据强弱，也不为了显得稳妥而加免责声明。
4a. inventory（解法盘点）：先通读全文，逐条列出作者明确提出“应当怎样看待或处理”的每一处：换掉一个问法、推翻一个前提、给出一种做法、表明一种立场。每条写 paragraph_id、quote（原文逐字，规则见下）、kind（换掉问题 / 推翻前提 / 做法 / 立场）、note（一句话）。宁多勿漏；这一步不要合并。
4b. solutions（解法卡）：再按下面的评判标准，把盘点合并成卡，按原文顺序。只收作者明确提出的。
   - solution：标题，见标准 1；gist：两到三句，作者的主张和它带出的做法；when：见标准 2；
   - check：q 一个问题，yes / no 各一句，basis 填 author、ai 或 mixed，见标准 3；ask：2–4 个问句，见标准 4；
   - overturns：推翻的前提或问法，一句；why：一句话的诊断，不复述论证；
   - question：这张卡依赖的诊断在第二部分的哪个问题上，按你写出的顺序填编号：up 依次是 U1、U2，down 依次是 D1……D5；对不上就填空字符串；
   - sections：论证它的一两节（R 编号）；quotes：1–2 段作者提出它的原文（规则见下），优先选换掉问题或推翻前提的那一段；
   - examples：作者的 1–2 个例子，各一句；warned：作者自己提醒过的失败或代价，一句，没有就空字符串。

{rubric}

第二部分 · 问题地图
5. up：1–2 个这篇内容在回答的更大问题。优先复用“地图上已有的上层问题”：确实是同一个问题时，ref 填它的编号、text 照抄；都不合适才把 ref 填空字符串并新写一个。
6. down：3–5 个这篇内容打开的更具体的问题。每个问题必须是下面两种之一，kind 字段注明：
   - 决定因素：什么条件决定了结果走向这边还是那边；
   - 竞争解释：同一现象有两种以上解释，这篇内容支持哪一种、没有排除哪一种。
   不要按人群或情境做分类式切分（例如“哪些人能……哪些人不能……”“同样是……为什么……”），几个问题不能其实是同一个意思。
   如果“地图上已有的子问题”里有一个和它是同一个问题（问的是同一个机制，两篇内容的回答可以直接放在一起比较），ref 填那个编号、text 照抄；否则 ref 填空字符串。只因主题相近不算同一个问题。
7. 为 up 和 down 里的每个问题写 answer，即这篇内容自己怎样回答这个问题：
   - text：三到五句白话，先给这篇内容的回答，再说它靠什么支撑；只写这篇内容实际给出的，不补外部知识；
   - quote：最能支撑这个回答的一段原文（规则见下）；
   - alternative：这篇内容没有排除的另一种解释，一两句；没有就填空字符串；
   - reversal：出现什么情况会推翻这篇内容的回答，一句；说不出就填空字符串；
   - sections：这个回答依据第一部分的哪几节（1–3 个 R 编号，必须是你上面写出的 id）。

{rules}
- 术语：写 Token，不写“词元”。

地图上已有的上层问题（编号 | 问题）：
{up_questions}

地图上已有的子问题（编号 | 问题 | 最早出自哪篇）：
{sub_questions}

中心内容的{quote_kind}（每段前的方括号是段落编号）：
{paragraphs}
"""


def read(root, name, default):
    p = folder(root) / name
    return json.loads(p.read_text()) if p.is_file() else default


def write(root, name, value):
    folder(root).mkdir(parents=True, exist_ok=True)
    tmp = folder(root) / (name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    os.replace(tmp, folder(root) / name)


def inputs(root, slug): return json.loads((Path(root) / INPUTS / f'input-{slug}.json').read_text())


def usage(root):
    p = folder(root) / 'usage.jsonl'
    rows = [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []
    sent = [r for r in rows if r.get('status') in ('RETURNED', 'FAILED')]
    return {'calls': len(sent), 'input_tokens': sum(r.get('input_tokens') or r.get('estimate') or 0 for r in sent),
            'output_tokens': sum(r.get('output_tokens') or 0 for r in sent), 'max_calls': MAX_CALLS, 'max_input': MAX_INPUT}


def ledger(root, row):
    """The unified usage ledger (R-7): call receipts and, where applicable, their reservations."""
    with (Path(root) / 'model-usage.jsonl').open('a') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')


def allowed(root, estimate):
    u = usage(root)
    if u['calls'] >= MAX_CALLS or u['input_tokens'] + estimate > MAX_INPUT:
        return False, f"超出批准的上限（已 {u['calls']}/{MAX_CALLS} 次、约 {u['input_tokens']} 输入 Token，本次约需 {estimate}）"
    if read(root, 'gate.json', {}).get('stopped'): return False, '闸门已停止：第一篇没有通过检查'
    return True, ''


def call(root, slug, step, prompt, schema, invoke=None):
    """One call inside the approved limits; refused before sending otherwise. No retry on failure."""
    est = ad.estimate(prompt)
    ok, why = allowed(root, est)
    if not ok: raise ValueError(why)
    import codex_backend as cb, model_backend as mb
    if STRATEGY not in cb.MANUAL_STRATEGIES: cb.MANUAL_STRATEGIES = tuple(cb.MANUAL_STRATEGIES) + (STRATEGY,)
    cfg = {**mb.config_for(MODEL), 'analysis_strategy': STRATEGY, 'user_click': True}
    run = folder(root) / 'runs' / f'{slug}-{step}-{time.strftime("%Y%m%dT%H%M%S")}'
    run.parent.mkdir(parents=True, exist_ok=True)
    t0, out, err = time.time(), None, ''
    try: out = (invoke or mb.invoke)(prompt, schema, cfg, run, data=str(root))
    except Exception as ex: err = str(ex)[:300]
    x = (json.loads((run / 'execution.json').read_text()).get('usage') if (run / 'execution.json').is_file() else None) or {}
    row = {'marker': 'RESEARCH_DEMO', 'at': now(), 'call': VERSION, 'source': slug, 'step': step, 'model': cfg['model'], 'status': 'RETURNED' if out else 'FAILED',
           'meter_duplicate': invoke is None, 'estimate': est, 'input_tokens': x.get('input_tokens'), 'cached_input_tokens': x.get('cached_input_tokens'), 'output_tokens': x.get('output_tokens'),
           'seconds': round(time.time() - t0), 'error': err}
    with (folder(root) / 'usage.jsonl').open('a') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    ledger(root, row)
    if out is None: raise ValueError(f'模型调用失败：{err}')
    return out, cfg['model']


def prompt_for(root, slug):
    inp, qs = inputs(root, slug), read(root, 'questions.json', {})
    titles = {r['slug']: r['title'] for r in records(root).values()}
    ups = {**inp['questions'], **{k: q['text'] for k, q in qs.items() if q['level'] == 'up' and q['origin'] == 'AI'}}
    subs = [f"{k} | {q['text']} | 《{titles.get(q['first_source'], q['first_source'])}》" for k, q in qs.items() if q['level'] == 'sub']
    note = '\n注意：下面不是原书文字，而是这本书各章的 AI 章节分析；论证重建与回答写的是“按这些章节分析，这本书怎样论证、怎样回答”。' if inp['kind_label'] == '书' else ''
    return PROMPT.format(title=inp['title'], kind=inp['kind_label'], note=note, rules=ad.RULES, rubric=RUBRIC, up_questions='\n'.join(f'{k} | {v}' for k, v in ups.items()),
                         sub_questions='\n'.join(subs) or '（还没有）', quote_kind=inp['quote_kind'], paragraphs=ad.block(inp['paragraphs'])), ups


def records(root): return {r['slug']: r for r in (json.loads(p.read_text()) for p in sorted(folder(root).glob('record-*.json')))}


def reconstruction_chars(sections): return sum(len(p.get('text', '')) for s in sections for p in s.get('paragraphs', []))


def shape(out, inp, qs, ups, slug, new_id=None):
    """The model output as a record: questions resolved against the registry, quotes checked verbatim, section refs checked.
    new_id(prefix) names a question the registry does not hold yet (the live record uses collision-free ids)."""
    paragraphs, ids = inp['paragraphs'], {s['id'] for s in out['sections']}
    counts = {'quotes': 0, 'quotes_offered': 0, 'refs': 0, 'section_refs': 0, 'answers_without_section': 0, 'source_paragraphs': 0}
    new_id = new_id or (lambda p: f"{p}{1 + sum(1 for k in qs if re.fullmatch(p + r'\d+', k))}")

    def answer(a):
        q = ad.clean_quote(a['quote'], paragraphs)
        if a['quote'].get('quote'): counts['quotes_offered'] += 1
        if a['quote'].get('quote') and not q: counts['quotes'] += 1
        secs = [s for s in dict.fromkeys(a.get('sections') or []) if s in ids]
        counts['section_refs'] += len(set(a.get('sections') or []) - ids)
        if not secs: counts['answers_without_section'] += 1
        return {'text': a['text'], 'quote': q, 'alternative': a['alternative'], 'reversal': a['reversal'], 'sections': secs}

    sections = []
    for s in out['sections']:
        paras = []
        for p in s['paragraphs']:
            refs = [r for r in p['source_paragraphs'] if r in paragraphs]
            counts['source_paragraphs'] += len(p['source_paragraphs']) - len(refs)
            paras.append({'text': p['text'], 'source_paragraphs': refs})
        sections.append({'id': s['id'], 'heading': s['heading'], 'paragraphs': paras})
    up = []
    for u in out['up']:
        if u['ref'] and u['ref'] not in ups: counts['refs'] += 1
        qid = u['ref'] if u['ref'] in ups else new_id('A')
        if qid not in qs: qs[qid] = {'id': qid, 'text': ups.get(qid, u['text']), 'level': 'up', 'origin': 'LIBRARY' if qid in inp['questions'] else 'AI', 'first_source': slug}
        up.append({'qid': qid, 'reused': qid in ups, 'why': u['why'], 'answer': answer(u['answer'])})
    down = []
    for d in out['down']:
        ok = d['ref'] in qs and qs[d['ref']]['level'] == 'sub'
        if d['ref'] and not ok: counts['refs'] += 1
        qid = d['ref'] if ok else new_id('S')
        if qid not in qs: qs[qid] = {'id': qid, 'text': d['text'], 'level': 'sub', 'origin': 'AI', 'first_source': slug}
        down.append({'qid': qid, 'reused': ok, 'kind': d['kind'], 'why': d['why'], 'answer': answer(d['answer'])})
    body = {'thesis': out['thesis'], 'sections': sections, 'boundary': out['boundary'], 'up': up, 'down': down}
    if 'solutions' in out: body['solutions'] = shape_solutions(out['solutions'], paragraphs, ids, up, down, counts)
    if 'inventory' in out:  # R1l: kept with the record for the self-revision; only verbatim entries
        body['inventory'] = [{'paragraph_id': i['paragraph_id'], 'quote': i['quote'], 'kind': i['kind'], 'note': i['note']} for i in out['inventory'] if ad.clean_quote(i, paragraphs)]
    elif 'moves' in out: body['moves'] = shape_moves(out['moves'], paragraphs, ids, up, down, counts)  # a v3.2 output
    else: body['methods'] = out.get('methods', [])  # a pre-v3.2 output
    return body, counts


def shape_moves(items, paragraphs, ids, up, down, counts):
    """R1h (2026-11-17): 思考路径. Each move keeps only section ids the record holds (none left: dropped), its question ref resolved to the
    final qid (U1.. / D1.. by output order; else None), its quote only when verbatim in the source (the answers' gate; else None, the move stays).
    An unknown type is dropped. Nothing is repaired."""
    counts.update({'moves_offered': len(items), 'moves_dropped': 0, 'moves_quote_dropped': 0})
    nodes = {**{f'U{i + 1}': n['qid'] for i, n in enumerate(up)}, **{f'D{i + 1}': n['qid'] for i, n in enumerate(down)}}
    out = []
    for m in items:
        secs = [x for x in dict.fromkeys(m.get('sections') or []) if x in ids]
        if m.get('type') not in MOVE_TYPES or not secs: counts['moves_dropped'] += 1; continue
        raw = m.get('quote') or {}
        quote = ad.clean_quote(raw, paragraphs)
        if raw.get('quote') and not quote: counts['moves_quote_dropped'] += 1
        out.append({'type': m['type'], 'move': m['move'], 'how': m['how'], 'sections': secs, 'quote': quote, 'reveals': m['reveals'],
                    'qid': nodes.get((m.get('question') or '').strip().upper()), 'limit': m['limit']})
    return out


STEP = re.compile(r'^\s*(先|首先|然后|再|接着|最后|第[一二三四五六七八九十\d]+步)')


def shape_solutions(items, paragraphs, ids, up, down, counts):
    """R1j (2026-11-21): 解法卡. A card keeps only section ids the record holds (none left: dropped) and only verbatim quotes (none left:
    dropped, a solution must stand on the author's words); its question ref resolves to the final qid (U1.. / D1..; else None). Each ask
    item must be a question, not a step: other items are removed, and a card left with fewer than two questions is dropped. Nothing is repaired."""
    counts.update({'solutions_offered': len(items), 'solutions_dropped': 0, 'solution_quotes_dropped': 0, 'solution_asks_dropped': 0})
    nodes = {**{f'U{i + 1}': n['qid'] for i, n in enumerate(up)}, **{f'D{i + 1}': n['qid'] for i, n in enumerate(down)}}
    out = []
    for c in items:
        secs = [x for x in dict.fromkeys(c.get('sections') or []) if x in ids]
        quotes = [q for q in (ad.clean_quote(raw, paragraphs) for raw in c.get('quotes') or []) if q]
        counts['solution_quotes_dropped'] += len([r for r in c.get('quotes') or [] if r.get('quote')]) - len(quotes)
        ask = [a.strip() for a in c.get('ask') or [] if a.strip().endswith(('？', '?')) and not STEP.match(a)]
        counts['solution_asks_dropped'] += len(c.get('ask') or []) - len(ask)
        if not secs or not quotes or len(ask) < 2: counts['solutions_dropped'] += 1; continue
        ch = c.get('check') or {}
        out.append({'solution': c['solution'], 'gist': c['gist'], 'when': c['when'],
                    'check': {'q': ch.get('q', ''), 'yes': ch.get('yes', ''), 'no': ch.get('no', ''), 'basis': ch.get('basis') if ch.get('basis') in ('author', 'ai', 'mixed') else 'ai'},
                    'ask': ask, 'overturns': c['overturns'], 'why': c['why'], 'qid': nodes.get((c.get('question') or '').strip().upper()), 'sections': secs,
                    'quotes': quotes, 'examples': [x for x in c.get('examples') or [] if x.strip()], 'warned': c.get('warned', '')})
    return out


def gate(record, counts, baseline_chars):
    """Pass/fail for the first source, with each check and its numbers."""
    offered = counts['quotes_offered'] or 1
    length = reconstruction_chars(record['sections'])
    checks = {
        'quotes_dropped_at_most_10pct': {'ok': counts['quotes'] / offered <= MAX_DROP, 'dropped': counts['quotes'], 'offered': counts['quotes_offered']},
        'every_answer_names_a_section': {'ok': counts['answers_without_section'] == 0, 'without': counts['answers_without_section'], 'unknown_refs': counts['section_refs']},
        'reconstruction_at_least_70pct_of_deep_v2': {'ok': baseline_chars is None or length >= MIN_LENGTH * baseline_chars, 'chars': length, 'baseline': baseline_chars},
    }
    return {'pass': all(c['ok'] for c in checks.values()), 'checks': checks}


def baseline(root, slug):
    b = read(root, 'deep-v2-baseline.json', {}).get('sources', {}).get(slug)
    return max(x['chars'] for x in b) if b else None


def generate(root, slug, invoke=None, first=False):
    inp = inputs(root, slug)
    prompt, ups = prompt_for(root, slug)
    out, model = call(root, slug, 'record', prompt, SCHEMA, invoke)
    qs = read(root, 'questions.json', {})
    body, counts = shape(out, inp, qs, ups, slug)
    record = {'marker': 'RESEARCH_DEMO', 'kind': 'AI_INTERPRETATION', 'version': VERSION, 'slug': slug, 'key': inp['key'], 'title': inp['title'],
              'kind_label': inp['kind_label'], 'quote_kind': inp['quote_kind'], 'model': model, 'generated_at': now(), 'dropped': counts, **body,
              'note': '论证重建、问题与回答出自同一次阅读，都是 AI 解读；这是对照试生成，不代表采用'}
    write(root, 'questions.json', qs)
    write(root, f'record-{slug}.json', record)
    if first:
        g = gate(record, counts, baseline(root, slug))
        write(root, 'gate.json', {'source': slug, 'at': now(), **g, 'stopped': not g['pass']})
    return record


def merge(root, invoke=None):
    """The separate check across the trial's records (same prompt and rules as the 11-15 atlas merge)."""
    qs, rs = read(root, 'questions.json', {}), records(root)
    rows, seen = [], {}
    for r in rs.values():
        for role in ('up', 'down'):
            for n in r[role]:
                seen.setdefault(n['qid'], set()).add(r['slug'])
                q = qs[n['qid']]
                rows.append(f"{n['qid']} | {'上层' if q['level'] == 'up' else '子问题'} | {q['text']} | 《{r['title']}》 | {re.sub(r'\s+', ' ', n['answer']['text'])[:120]}")
    out, model = call(root, 'all', 'merge', ad.MERGE.format(rows='\n'.join(rows)), ad.MERGE_SCHEMA, invoke)
    alias, same, narrower, dropped = {}, [], [], 0
    for g in out['same']:
        ids = [i for i in dict.fromkeys(g['ids']) if i in seen and i not in alias]
        if len(ids) < 2 or len({qs[i]['level'] for i in ids}) > 1: dropped += 1; continue
        keep = next((i for i in ids if qs[i]['origin'] == 'LIBRARY'), ids[0])
        for i in ids:
            if i != keep: alias[i] = keep
        same.append({'keep': keep, 'ids': ids, 'why': g['why']})
    for e in out['narrower']:
        c, p = alias.get(e['child'], e['child']), alias.get(e['parent'], e['parent'])
        if c not in seen or p not in seen or c == p or (qs[p]['origin'] != 'LIBRARY' and not (seen[p] - seen[c])): dropped += 1; continue
        narrower.append({'child': c, 'parent': p, 'why': e['why']})
    result = {'marker': 'RESEARCH_DEMO', 'kind': 'AI_INTERPRETATION', 'model': model, 'generated_at': now(), 'alias': alias, 'same': same, 'narrower': narrower, 'dropped': dropped}
    write(root, 'merge.json', result)
    return result


def load(root):
    """What the Reader shows: each record by source key, its questions' texts, and the trial's usage. Read-only."""
    qs, rs = read(root, 'questions.json', {}), records(root)
    return {'marker': 'RESEARCH_DEMO', 'version': VERSION, 'questions': qs, 'records': {r['key']: r for r in rs.values()}, 'usage': usage(root),
            'gate': read(root, 'gate.json', None), 'merge': read(root, 'merge.json', None)}


if __name__ == '__main__':
    import sys
    root = DATA_ROOT
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'prompt': print(prompt_for(root, sys.argv[2])[0])
    elif cmd == 'estimate':
        for s in ORDER: print(s, ad.estimate(prompt_for(root, s)[0]))
    elif cmd == 'run':
        for i, s in enumerate(ORDER):
            if (folder(root) / f'record-{s}.json').is_file(): print(s, 'exists'); continue
            r = generate(root, s, first=(i == 0))
            print(s, 'ok', r['dropped'])
            g = read(root, 'gate.json', {})
            if g.get('stopped'): print('gate stopped', json.dumps(g, ensure_ascii=False)); break
        else:
            if not (folder(root) / 'merge.json').is_file(): print('merge', merge(root))
        print(usage(root))
    else: print('usage: reading_record.py prompt <slug> | estimate | run')
