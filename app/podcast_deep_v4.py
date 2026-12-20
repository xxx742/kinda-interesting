"""Podcast 读透 + points in one full read (12-07 experiment method v4; research/dec07-fixes/PLAN-r5.md section 2, brief research/dec07-exp/BRIEF.md).

12-07 r6: this is now the product's 读透 for a podcast EPISODE (reading_record_live.generate hands episodes here; articles and books keep v3), and its
checked points are the episode's card (origin 'podcast-v4'). generate_episode / write_product are the product path; run() is the experiment path (still used by research/dec07-exp).
One call reads the whole transcript and returns an
overview, the episode's threads (sections of reading) and the points worth remembering, each point with who said it and, when two people
produced it together, the exchange between them. A second call (two tiers: 有意思 / 不要) checks the points that survived the verbatim-quote test.

Same call path as the current 读透: reading_record_live.call (model = the Deep stage model from Settings, the 60000 Token input cap, the ledger).
The tier check uses the model the product's own cards check uses (youdianyisi_cards: sol61), so the old points and the new points are checked alike.
Speaker names come from the podcast_speakers sidecar when one is bound to the transcript (read-only); the paragraph ids never change.
Output goes only to the directory given by the caller. Every function that sends a prompt takes an injectable `call`.
"""
from paths import DATA_ROOT
import hashlib, json, math, re
from pathlib import Path

import atlas_demo as ad
import podcast_speakers as ps
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_store as st

VERSION = 'podcast-deep-v4-exp'
CONTRACT = 'podcast-v4'  # the marker on the reading record and the origin of the card
STEP_MAIN, STEP_CHECK = 'v4-main', 'v4-check'
CHECK_MODEL = 'sol61'
MAX_QUOTE, MAX_SUPPORT, MAX_THREADS, MAX_POINTS = cards.MAX_QUOTE, cards.MAX_SUPPORT, 12, 20
KINDS = cards.KINDS
TIERS = ('有意思', '不要')
WINDOW_MS = 10 * 60 * 1000
LABEL = re.compile(r'〔[^〕\n]{1,24}〕')  # a speaker label in the prompt; never part of a quote

# 12-10 (user): “常识” removed; verified research/dec10-changshi (15/16 flipped, 98% stable; adopted by user despite missing 2 pre-registered criteria by one point)
FALLBACK_TASTE = """他的口味（来自他本人对上一批的逐条判断）：
- 他觉得有意思的：关于人、关系、激励的机制，表面的东西底下其实是另一套结构，并且能带到这一行之外去想。
- 他不要的：只有三类：行业内部的运营、监管、工程细节，离开这一行就没用；只是新消息、新数字或产品功能介绍；只有结论、没有机制。不要按“他是不是早就知道”来判断：说清了结构或条件、能带到别的行业去想的，就是有意思的。"""


def taste_block():
    """The reader's taste text, cut out of the cards prompt so there is one definition of 有意思."""
    p = cards.PROMPT
    a, b = p.find('他的口味'), p.find('这一次请宽一些列出')
    return p[a:b].strip() if 0 <= a < b else FALLBACK_TASTE


PROMPT = """你在为一位读者读透一期播客，并同时找出其中值得记住的点。下面是这一期的机器转录（未经听校），可能是一人主讲，也可能是多人对谈；同音错字、断句错误不要当成内容。
{speaker_note}
读者做人文、社会、经济、战略与组织方面的研究，不是工程师；不一定带着问题来，注意力有限，很愿意看到有意思的话题、思维方式和点子。

请把整期（约 {minutes} 分钟）从头读到尾再回答，前、中、后三段一样重要，不要只取开头。一次输出三部分：

1. overview：两到四句，这一集在讲什么。对谈可能有几条互不相干的线，不要硬归纳成一个中心论点，也不要补出说话人没说过的结论。
2. threads：这一集实际走过的主线或段落，按时间顺序，约 {threads} 条（最多 {max_threads} 条；宁可合并，不要凑数）。每条写：title（一句话）；reading（1 到 4 段，每段两三句白话，还原说话人实际说了什么、凭什么、怎么转折；多人时写清是谁说的、谁接话或反驳；不加转录里没有的内容）；source_paragraphs（这一条依据的段落编号，如 P012）。
3. points：这一集里有意思的地方：一个新机制、一种可以借用的思维方式、一个反直觉的条件，或一个具体的点子；必须有这一集自己的依据（数据、案例、亲历细节或论证）。数量随内容而定，大约一到两个 / 每十分钟，这一集约 {points_lo} 到 {points_hi} 个，最多 {max_points} 个；没有就不列，绝不为了数量凑数；同一个想法只列一次，按它在节目里出现的先后排列。

{taste}

不要列的只有三类：一是只在这一行内部有用的运营、监管、工程细节；二是只是新消息、新数字或产品功能介绍；三是只有结论、没有机制。一种可以借用的思考方式、一个反直觉的条件、一个关于人、激励或制度的机制，哪怕听起来合理，也要列（后面另有一步按他的口味分档，只留“有意思”）。
{coverage_rule}
每个点输出：
- kind：新机制 / 思维方式 / 反直觉条件 / 点子；
- this_source：这一点是什么（一两句白话，不用行业术语）；
- basis：凭什么（一句，写出具体的数据、案例或论证）；
- basis_kind：数据 / 案例 / 亲历细节 / 论证；
- who：这个点涉及的说话人名字（数组；单人主讲就写那一位；转录没有说话人标签时写空数组）；
- exchange：如果这个点是两个人之间的追问、反驳、改写问题或接话产生的，用一句话写出这一来一回；不是就填空字符串；
- paragraph_id 与 quote：最能体现这一点的段落编号（如 P014），以及从这一段逐字复制的一句或几句（不改字、不拼接、不超过 {limit} 字{label_rule}）；
- support_ids：这一点还依赖的其他段落编号（最多 {max_support} 个，没有就空数组）。

标题：《{title}》
{notes}
正文（每段前是段落编号{label_head}{window_head}）：
{paragraphs}
"""
NOTES = """
发布方简介（节目的介绍文字，不是节目内容）：
{notes}
"""
COVERAGE_RULE = """
覆盖：正文里每十分钟前有一行【起止时间】的标记。请把每个时间窗口都过一遍：这个窗口里有值得留的点就列出来；只有窗口里确实没有值得留的东西（开场寒暄、广告、结尾致谢）才可以跳过，不要因为前面已经列了几个就不再往后找。
"""
WINDOW_HEAD = '；【起止时间】是这一段所在的十分钟窗口，不是内容'
LABEL_RULE, LABEL_HEAD = '；不要把〔名字〕标签抄进去', '；〔名字〕是这一句的说话人'
SPEAKER_NOTE = "转录里每句前的〔名字〕是机器分出的说话人，可能偶有错分；段落编号不变。\n"

POINT = {'type': 'object', 'additionalProperties': False,
         'required': ['kind', 'this_source', 'basis', 'basis_kind', 'who', 'exchange', 'paragraph_id', 'quote', 'support_ids'], 'properties': {
             'kind': {'type': 'string', 'enum': KINDS}, 'this_source': {'type': 'string'}, 'basis': {'type': 'string'},
             'basis_kind': {'type': 'string', 'enum': ['数据', '案例', '亲历细节', '论证']},
             'who': {'type': 'array', 'items': {'type': 'string'}}, 'exchange': {'type': 'string'},
             'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'},
             'support_ids': {'type': 'array', 'maxItems': MAX_SUPPORT, 'items': {'type': 'string'}}}}
THREAD = {'type': 'object', 'additionalProperties': False, 'required': ['title', 'reading', 'source_paragraphs'], 'properties': {
    'title': {'type': 'string'}, 'reading': {'type': 'array', 'minItems': 1, 'maxItems': 4, 'items': {'type': 'string'}},
    'source_paragraphs': {'type': 'array', 'items': {'type': 'string'}}}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['overview', 'threads', 'points'], 'properties': {
    'overview': {'type': 'string'}, 'threads': {'type': 'array', 'maxItems': MAX_THREADS, 'items': THREAD},
    'points': {'type': 'array', 'maxItems': MAX_POINTS, 'items': POINT}}}
CHECK_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['items'], 'properties': {'items': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['sid', 'tier', 'supported', 'why'], 'properties': {
        'sid': {'type': 'string'}, 'tier': {'type': 'string', 'enum': list(TIERS)}, 'supported': {'type': 'boolean'}, 'why': {'type': 'string'}}}}}}


# ---------- input ----------

def duration_ms(item):
    d = (item.get('audio') or {}).get('duration_ms')
    segs = (item.get('transcript') or {}).get('segments') or []
    return int(d) if isinstance(d, (int, float)) and d > 0 else (segs[-1]['end_ms'] if segs else 0)


def paragraph_meta(item, inp):
    """pid -> {start_ms, end_ms, start_index, end_index}: the product's spoken paragraphs, numbered exactly as build_input numbers them."""
    import podcast_reading as pr
    view = pr.paragraph_view(item)
    pids = list(inp['paragraphs'])
    if len(view) != len(pids): raise ValueError('paragraph count differs from build_input')
    return {pid: {k: v[k] for k in ('start_ms', 'end_ms', 'start_index', 'end_index')} for pid, v in zip(pids, view)}


def speaker_names(sp):
    out = {}
    for s in sp['speakers']:
        k = str(s['key'])
        out[k] = s.get('name') or (f'说话人{int(k) + 1}' if k.isdigit() else f'说话人{k}')
    return out


def labelled(item, meta, sp):
    """pid -> the paragraph with 〔name〕 in front of every run of one speaker (labels only for the prompt; quotes are checked against the plain text).
    A line with no speaker joins the run before it."""
    names = speaker_names(sp)
    segs = item['transcript']['segments']
    out = {}
    for pid, m in meta.items():
        runs, cur = [], None
        for s, c in zip(segs[m['start_index']:m['end_index']], sp['codes'][m['start_index']:m['end_index']]):
            if not runs or (c is not None and c != cur): runs.append([names.get(c) if c is not None else None, []])
            if c is not None: cur = c
            runs[-1][1].append(s['text'])
        out[pid] = '\n'.join((f'〔{n}〕' if n else '') + '\n'.join(t) for n, t in runs).strip()
    return out


def targets(minutes):
    """Counts the prompt asks for, scaled to length: one thread per 10-15 minutes (max 12); 1-2 points per 10 minutes (max 20)."""
    tens = max(1, round(minutes / 10))
    return {'threads': max(3, min(MAX_THREADS, round(minutes / 12.5))), 'points_lo': min(MAX_POINTS, tens), 'points_hi': min(MAX_POINTS, 2 * tens)}


def prepare(root, item):
    """Everything the method reads from an item (no model call): input, paragraph meta, speakers (or None), minutes."""
    inp = L.build_input(item)
    meta = paragraph_meta(item, inp)
    sp = ps.load(root, item)
    texts = labelled(item, meta, sp) if sp else inp['paragraphs']
    return {'inp': inp, 'meta': meta, 'speakers': sp, 'shown': texts, 'minutes': round(duration_ms(item) / 60000)}


def window_of(start_ms, duration):
    n = max(1, math.ceil(duration / WINDOW_MS))
    return min(n - 1, int(start_ms) // WINDOW_MS)


def window_label(i): return f'{i * 10}-{i * 10 + 10} 分钟'
def window_mark(i): return f'【{i * 10}:00–{i * 10 + 10}:00】'


def windowed_block(prep):
    """The paragraphs as ad.block writes them, with a 【10:00–20:00】 line before the first paragraph that starts in each 10-minute window."""
    dur, out, last = prep['minutes'] * 60000 or 1, [], None
    for pid, text in prep['shown'].items():
        w = window_of(prep['meta'][pid]['start_ms'], max(dur, prep['meta'][pid]['start_ms'] + 1))
        if w != last: out.append(window_mark(w)); last = w
        out.append(f'[{pid}] {text}')
    return '\n'.join(out)


def uncovered_windows(validated, prep):
    """The 10-minute windows (that hold at least one paragraph) with no validated point in them. No model call."""
    meta, dur = prep['meta'], max(prep['minutes'] * 60000, 1)
    dur = max(dur, max((m['start_ms'] for m in meta.values()), default=0) + 1)
    have = {window_of(m['start_ms'], dur) for m in meta.values()}
    hit = {window_of(meta[x['paragraph_id']]['start_ms'], dur) for x in validated['points'] if x['paragraph_id'] in meta}
    return [window_label(i) for i in sorted(have - hit)]


def build_prompt(prep):
    inp, t = prep['inp'], targets(prep['minutes'])
    notes = NOTES.format(notes=inp['show_notes'][:L.MAX_NOTES_PROMPT]) if inp.get('show_notes') else ''
    return PROMPT.format(coverage_rule=COVERAGE_RULE, window_head=WINDOW_HEAD, speaker_note=SPEAKER_NOTE if prep['speakers'] else '', label_rule=LABEL_RULE if prep['speakers'] else '', label_head=LABEL_HEAD if prep['speakers'] else '', minutes=prep['minutes'], max_threads=MAX_THREADS, max_points=MAX_POINTS,
                         taste=taste_block(), limit=MAX_QUOTE, max_support=MAX_SUPPORT, title=inp['title'], notes=notes,
                         paragraphs=windowed_block(prep), **t)


# ---------- validation ----------

def clean_quote(quote, paragraph):
    """The quote as it stands in the paragraph, or None. Verbatim (whitespace-insensitive, the product's own comparison); a speaker label the model
    copied in front of it is removed, but a bracket that really occurs in the transcript is kept."""
    for q in ((quote or '').strip(), LABEL.sub('', quote or '').strip()):
        if q and len(q) <= MAX_QUOTE + 20 and ad.norm(q) in ad.norm(paragraph or ''): return q
    return None


def quote_ok(quote, paragraph): return clean_quote(quote, paragraph) is not None


def validate(out, inp):
    """Structural gate. Returns {overview, threads, points, dropped}. A point whose quote is not verbatim in its paragraph is dropped and recorded."""
    paras, kept, dropped = inp['paragraphs'], [], []
    for x in (out or {}).get('points') or []:
        pid = (x.get('paragraph_id') or '').strip()
        q = clean_quote(x.get('quote'), paras.get(pid))
        why = 'paragraph not found' if pid not in paras else '' if q else 'quote not verbatim in the cited paragraph'
        if why: dropped.append({'why': why, 'point': x}); continue
        sup = [p for p in dict.fromkeys(s for s in x.get('support_ids') or [] if isinstance(s, str)) if p in paras and p != pid][:MAX_SUPPORT]
        kept.append({'sid': f'V{len(kept) + 1}', 'kind': x['kind'], 'this_source': x['this_source'], 'basis': x['basis'], 'basis_kind': x['basis_kind'],
                     'who': [w.strip() for w in x.get('who') or [] if isinstance(w, str) and w.strip()], 'exchange': (x.get('exchange') or '').strip(),
                     'paragraph_id': pid, 'quote': q, 'support_ids': sup, 'tier': None, 'supported': False, 'why': ''})
    threads, bad_refs = [], 0
    for t in (out or {}).get('threads') or []:
        refs = [p for p in dict.fromkeys(t.get('source_paragraphs') or []) if p in paras]
        bad_refs += len(t.get('source_paragraphs') or []) - len(refs)
        threads.append({'title': t.get('title', ''), 'reading': [r for r in t.get('reading') or [] if isinstance(r, str)], 'source_paragraphs': refs})
    return {'overview': ((out or {}).get('overview') or '').strip(), 'threads': threads, 'points': kept, 'dropped': dropped,
            'offered': len((out or {}).get('points') or []), 'thread_refs_dropped': bad_refs}


# ---------- tier check (two tiers) ----------

def check_blocks(validated, prep):
    shown, out = prep['shown'], []
    for x in validated['points']:
        ids = [x['paragraph_id'], *x['support_ids']]
        paras = '\n'.join(f'  [{p}] {shown[p]}' for p in ids)
        who = f"\n- 说话人：{'、'.join(x['who'])}" if x['who'] else ''
        ex = f"\n- 一来一回：{x['exchange']}" if x['exchange'] else ''
        out.append(f"## {x['sid']}《{prep['inp']['title']}》\n- 类别：{x['kind']}\n- 这一点：{x['this_source']}\n- 依据（{x['basis_kind']}）：{x['basis']}{who}{ex}\n- 原文段落：\n{paras}")
    return out


# 12-10 (user): “常识” removed; verified research/dec10-changshi (15/16 flipped, 98% stable; adopted by user despite missing 2 pre-registered criteria by one point)
V4_CHECK = """下面是从一期播客的机器转录里找出的“有意思的点”，每条附有它所依赖的原文段落（逐字）。这些是 AI 的解读，读者不会核对，准确性由你负责。

读者：做人文、社会、经济、战略与组织研究，不是工程师。他的口味（来自他本人的逐条判断）：
- 有意思：关于人、关系、激励、制度的机制，表面底下另有结构，能带到这一行之外去想（例：“可能是 AI”让人能否认真证据；平台改陪伴模型等于单方面改造关系；成功换来的自由要靠一直赢；满场的生意其实靠少数人补贴）。一种可以借用的思考方式、一个反直觉的条件，哪怕听起来合理，也算有意思（例：个案是否值得报道，与它在现实中是否普遍，可能方向相反）。
- 不要，只有三类：一是行业内部的运营、监管、工程细节，离开这一行就没用（例：“在建”不等于能投运；本地化采购推高成本；补能网络是否护城河；快充与空调争用散热）；二是只是新消息、新数字或产品功能介绍；三是只有结论、没有机制：只说“A 不等于 B”或“X 比 Y 重要”（例：只说“规模不等于利润”“长期比短期重要”），没说清是什么结构让它成立，也没说在什么条件下会反过来。
- 不要按“他是不是早就知道”来判断：一个机制哪怕听起来合理、熟悉，只要说清了结构或条件、能带到别的行业去想，就放“有意思”。
- 拿不准时：能带到别的行业去想的，放“有意思”；只在这一行里才成立的，放“不要”。

请逐条判断：
1. tier：有意思 / 不要；
2. supported：给出的原文段落合起来，是否支撑这一点的核心（AI 不能把说话人没说的推论说成说话人的）；
why 一句话。

{blocks}
"""


def check_prompt(validated, prep): return V4_CHECK.format(blocks='\n\n'.join(check_blocks(validated, prep)))


def apply_check(validated, out):
    by = {it['sid']: it for it in (out or {}).get('items', []) if isinstance(it, dict)}
    tiered = []
    for x in validated['points']:
        v = by.get(x['sid'])
        if v: x.update(tier=v['tier'] if v['tier'] in TIERS else '不要', supported=bool(v['supported']), why=v.get('why', ''))
        else: x.update(tier='不要', supported=False, why='（核验未返回这一条）')
        tiered.append(x)
    validated['visible'] = [x['sid'] for x in tiered if x['supported'] and x['tier'] == '有意思']
    return validated


# ---------- the run ----------

def default_call(invoke=None):
    def call(root, key, step, prompt, schema, model=None, **options):
        return L.call(root, key, step, prompt, schema, invoke=invoke, model=model, **options)
    return call


def ledger_rows(root):
    f = Path(root) / 'model-usage.jsonl'
    out = []
    for line in (f.read_text().splitlines() if f.is_file() else []):
        try: out.append(json.loads(line))
        except ValueError: pass
    return out


class Meter:
    """Wraps a call function: one usage record per call (estimate always; real Token read from the ledger row the call appended, when there is one)."""
    def __init__(self, root, call, version):
        self.root, self.call, self.version, self.usage = root, call, version, []

    def __call__(self, key, step, prompt, schema, model, **options):
        n0, est = len(ledger_rows(self.root)), ad.estimate(prompt)
        rec = {'version': self.version, 'step': step, 'model': model, 'estimate': est, 'input_tokens': None, 'output_tokens': None, 'status': 'FAILED'}
        self.usage.append(rec)
        try: out, used = self.call(self.root, key, step, prompt, schema, model=model, **options)
        except Exception:
            rec.update(self._tokens(n0, step)); raise
        rec.update(status='RETURNED', model_used=used, **self._tokens(n0, step))
        return out

    def _tokens(self, n0, step):
        rows = [r for r in ledger_rows(self.root)[n0:] if r.get('step') == step]
        return {'input_tokens': rows[-1].get('input_tokens'), 'output_tokens': rows[-1].get('output_tokens')} if rows else {}


def _save(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1))


def _load(path):
    path = Path(path)
    return json.loads(path.read_text()) if path.is_file() else None


def merge_usage(prior, new):
    """Records of calls made now replace the stored record of the same step; steps reused from disk keep theirs."""
    steps = {r['step'] for r in new}
    return [r for r in prior or [] if r['step'] not in steps] + list(new)


def plan(root, item, out_dir):
    """Dry run: build the input and both prompts, write them under out_dir, return the per-call estimates. No model call."""
    prep = prepare(root, item)
    prompt = build_prompt(prep)
    model = L.model_choice(root)
    # the check prompt is built from a worst case: every allowed point, each with its quote paragraph and two support paragraphs of average length
    mean = sum(len(t) for t in prep['shown'].values()) // max(1, len(prep['shown']))
    worst = len(cards.CHECK) + MAX_POINTS * (300 + 3 * mean)
    calls = [{'step': STEP_MAIN, 'model': model, 'estimate': ad.estimate(prompt), 'exact': True, 'output_nominal': 20000},
             {'step': STEP_CHECK, 'model': L.verification_model(root, CHECK_MODEL), 'estimate': 10500 + int(0.72 * worst), 'exact': False, 'output_nominal': 3000}]
    d = Path(out_dir) / 'new'
    _save(d / 'input.json', {'key': prep['inp']['key'], 'title': prep['inp']['title'], 'minutes': prep['minutes'], 'paragraphs': prep['inp']['paragraphs'],
                             'shown': prep['shown'], 'show_notes': prep['inp']['show_notes'], 'speakers': prep['speakers'], 'targets': targets(prep['minutes'])})
    _save(d / 'prompt-main.txt', prompt)
    return {'calls': calls, 'prep': prep}


def run(root, item, out_dir, call=None, force=False):
    """The new method on one item: main call, quote validation, tier check. Writes under out_dir/new/; a stored raw output is reused (no second call)
    unless force. Returns {validated, usage}."""
    key = item['_key']
    p = plan(root, item, out_dir)
    prep, d = p['prep'], Path(out_dir) / 'new'
    meter = Meter(root, call or default_call(), 'new')
    prior = _load(d / 'usage.json') or []
    est = p['calls'][0]['estimate']
    if est > L.MAX_INPUT: raise ValueError(f'预计输入约 {est} Token，超过单次 {L.MAX_INPUT} 的上限；未调用模型。')
    try:
        raw = None if force else _load(d / 'raw-main.json')
        if raw is None:
            raw = meter(key, STEP_MAIN, (d / 'prompt-main.txt').read_text(), SCHEMA, p['calls'][0]['model'])
            _save(d / 'raw-main.json', raw)
        validated = validate(raw, prep['inp'])
        validated['uncovered_windows'] = uncovered_windows(validated, prep)
        if validated['points']:
            cp = check_prompt(validated, prep)
            _save(d / 'prompt-check.txt', cp)
            chk = None if force else _load(d / 'raw-check.json')
            if chk is None:
                chk = meter(key, STEP_CHECK, cp, CHECK_SCHEMA, p['calls'][1]['model'])
                _save(d / 'raw-check.json', chk)
            apply_check(validated, chk)
        else: validated['visible'] = []
    finally:
        _save(d / 'usage.json', merge_usage(prior, meter.usage))
    _save(d / 'validated.json', validated)
    return {'validated': validated, 'usage': merge_usage(prior, meter.usage), 'prep': prep}


# ---------- the product path (12-07 r6) ----------

NEED_RECORD = '这一版内容已经有阅读记录；要重新生成，请明确选择重新生成。未调用模型。'


def thread_speakers(prep, pids):
    """Names of the people speaking in the cited paragraphs, most frequent first (from the speaker sidecar; [] without one). No model."""
    sp = prep.get('speakers')
    if not sp: return []
    names, count = speaker_names(sp), {}
    for pid in pids:
        m = prep['meta'].get(pid)
        if not m: continue
        for c in sp['codes'][m['start_index']:m['end_index']]:
            if c is not None: count[c] = count.get(c, 0) + 1
    return [names[c] for c, _ in sorted(count.items(), key=lambda kv: -kv[1]) if c in names]


def sections_of(validated, prep):
    """Threads as the sections the 读透 tab already renders. A thread has one list of source paragraphs, so the first reading paragraph carries it."""
    out = []
    for t in validated['threads']:
        if not t['title'] and not t['reading']: continue
        refs = t['source_paragraphs']
        out.append({'id': f'S{len(out) + 1}', 'heading': t['title'], 'speakers': thread_speakers(prep, refs),
                    'paragraphs': [{'text': r, 'source_paragraphs': refs if j == 0 else []} for j, r in enumerate(t['reading'])]})
    return out


def usage_rows(usage): return [{k: u.get(k) for k in ('step', 'model', 'model_used', 'estimate', 'input_tokens', 'output_tokens', 'status')} for u in usage or []]


def build_record(prep, item, source_revision, validated, usage, model, check, imported=None):
    inp = prep['inp']
    cited = {p for t in validated['threads'] for p in t['source_paragraphs']} | {x['paragraph_id'] for x in validated['points']}
    rec = {'marker': 'AI_INTERPRETATION', 'kind': 'AI_INTERPRETATION', 'contract': CONTRACT, 'version': CONTRACT, 'key': inp['key'], 'slug': L.safe_key(inp['key']),
           'title': inp['title'], 'kind_label': inp['kind_label'], 'quote_kind': inp['quote_kind'], 'model': model, 'check_model': next((u['model'] for u in (usage or []) if u.get('step') == STEP_CHECK), CHECK_MODEL), 'generated_at': L.rr.now(),
           'source_revision': source_revision, 'thesis': {'title': inp['title'], 'text': validated['overview']}, 'boundary': '',
           'sections': sections_of(validated, prep), 'up': [], 'down': [], 'moves': [], 'solutions': [], 'questions': {},
           'paragraphs': {p: inp['paragraphs'][p] for p in sorted(cited) if p in inp['paragraphs']},
           'points': {'offered': validated.get('offered', 0), 'kept': len(validated['points']), 'visible': len(validated.get('visible') or []), 'check': check},
           'uncovered_windows': validated.get('uncovered_windows', []), 'dropped_points': validated['dropped'], 'dropped': {'points': len(validated['dropped']), 'thread_refs': validated.get('thread_refs_dropped', 0)},
           'usage': usage_rows(usage), 'verify': {'status': 'NOT_USED'}, 'merge': {'status': 'NOT_USED', 'alias': {}, 'same': [], 'narrower': []},
           'note': '主线与要点出自同一次阅读（机器转录，未经听校），都是 AI 解读；未经你确认'}
    if imported: rec.update(imported)
    return rec


def build_card(prep, item, source_revision, validated, model, check, day=None):
    inp, gen = prep['inp'], st.stamp()
    sk, tag = st.safe_key(inp['key']), hashlib.sha1(gen.encode()).hexdigest()[:4]
    pts = []
    for n, x in enumerate(validated['points'], 1):
        pts.append({'sid': f'{sk}-v4{tag}-{n}', 'kind': x['kind'], 'this_source': x['this_source'], 'basis': x['basis'], 'basis_kind': x['basis_kind'],
                    'paragraph_id': x['paragraph_id'], 'quote': x['quote'], 'paragraph': inp['paragraphs'][x['paragraph_id']], 'support_ids': x['support_ids'],
                    'support': {p: inp['paragraphs'][p] for p in x['support_ids']}, 'who': x['who'], 'exchange': x['exchange'],
                    'tier': x['tier'], 'supported': bool(x['supported']), 'why': x.get('why', '')})
    return {'marker': 'AI_INTERPRETATION', 'origin': CONTRACT, 'key': inp['key'], 'title': inp['title'], 'revision': cards.revision_of(inp), 'source_revision': source_revision,
            'model': model, 'generated_at': gen, 'day': day or st.today(), 'published_at': ((item.get('source') or {}).get('published_at') or ''),
            'checked': check == 'DONE' or not pts, 'points': pts, 'quote_dropped': len(validated['dropped']),
            'none_reason': '' if pts else '（这一集没有留下带原文依据的点）'}


def write_product(root, prep, item, source_revision, validated, usage, model, check, imported=None):
    """The reading record (replaces an earlier one of the key; that one is first copied to history/) and the episode's card (an earlier card is first copied to
    youdianyisi/cards-history/), then the derived card index. Returns (record, card). Nothing is deleted."""
    key = prep['inp']['key']
    rec = build_record(prep, item, source_revision, validated, usage, model, check, imported)
    card = build_card(prep, item, source_revision, validated, model, check)
    L.keep_history(root, key, L.read_json(L.record_path(root, key), None))
    L.write_json(L.record_path(root, key), rec)
    cards.write_read_through_card(root, key, card, keep_card_history)
    return rec, card


def keep_card_history(root, key):
    old = st.read_json(cards.card_path(root, key))
    if old:
        dest = st.path(root, 'cards-history', st.safe_key(key) + '-' + re.sub(r'[^0-9A-Za-z]+', '-', str(old.get('generated_at') or 'unknown')).strip('-') + '.json')
        if not dest.exists(): st.write_json(dest, old)


def generate_episode(root, item, source_revision, regenerate=False, invoke=None):
    """Podcast 读透 (called by reading_record_live.generate for an episode): main call, quote check, tier check = 2 calls. Same refusals as the v3 path:
    a changed revision, an existing record of this revision without an explicit regenerate, a record already running. A failed main call writes nothing;
    a failed tier check keeps the record and an unchecked card (nothing visible; the next card step re-checks it)."""
    key = item['_key']
    if item.get('_revision') != source_revision: raise L.Stale('这份内容的版本已变化，请刷新后重试；未调用模型。')
    prep = prepare(root, item)
    old = L.read_json(L.record_path(root, key), None)
    if old and old.get('source_revision') == source_revision and not regenerate: raise ValueError(NEED_RECORD)
    with L.LOCK:
        if key in L.RUNNING: raise ValueError('这份内容的阅读记录正在生成。')
        L.RUNNING.add(key)
    try:
        model = L.model_choice(root)
        meter = Meter(root, default_call(invoke), CONTRACT)
        raw = meter(key, STEP_MAIN, build_prompt(prep), SCHEMA, model)
        validated = validate(raw, prep['inp'])
        validated['uncovered_windows'] = uncovered_windows(validated, prep)
        check = 'DONE'
        if validated['points']:
            try: apply_check(validated, meter(key, STEP_CHECK, check_prompt(validated, prep), CHECK_SCHEMA, L.verification_model(root, CHECK_MODEL)))
            except Exception as ex:
                check = 'FAILED: ' + str(ex)[:120]; validated['visible'] = []
        else: validated['visible'] = []
        rec, _ = write_product(root, prep, item, source_revision, validated, meter.usage, model, check)
        return rec
    finally:
        with L.LOCK: L.RUNNING.discard(key)


# ---------- one-shot import of an experiment's result ----------

def current_item(root, key):
    """The episode as the server would present it, read from the import files only (the server's data-root lock may be held): the same revision
    (sha256 of the import file's JSON, sorted keys), the same pick among revisions, transcript status as the Reader computes it."""
    from transcript_evidence import has_full_transcript, select_revision
    system, _, iid = key.partition(':')
    rows = []
    for sub in ('wechat', 'rss', 'podcast'):
        for p in sorted((Path(root) / 'imports' / sub).glob(iid + '*.json')):
            try: v = json.loads(p.read_bytes())
            except ValueError: continue
            if (v.get('source') or {}).get('system') != system or v.get('id') != iid: continue
            v['_revision'] = hashlib.sha256(json.dumps(v, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            v['_key'] = key
            rows.append(v)
    if not rows: raise ValueError('读不到这份内容：' + key)
    item = select_revision(rows)
    item['_transcript_status'] = {'valid': bool(has_full_transcript(item))}
    return item


def import_exp(root, exp_dir, key, force=False, item=None):
    """The product record and card made from an experiment's new/validated.json (its tiers are the experiment's check), bound to the item's current revision.
    Refused when the experiment read other paragraphs than the item has now, when the quotes no longer hold, or when a podcast-v4 record of this revision
    exists already. No model call. The record says it was imported and made with the pre-fix prompt."""
    exp = Path(exp_dir) / 'new'
    inp, validated, usage = _load(exp / 'input.json'), _load(exp / 'validated.json'), _load(exp / 'usage.json') or []
    if not inp or not validated: raise ValueError('实验目录里没有 new/input.json 或 new/validated.json：' + str(exp_dir))
    if inp.get('key') != key: raise ValueError(f'实验读的是另一份内容（{inp.get("key")}），与 {key} 不符；未写入。')
    item = item or current_item(root, key)
    prep = prepare(root, item)
    if prep['inp']['paragraphs'] != inp['paragraphs']: raise ValueError('这份内容的版本已变化（段落与实验时不同）；未写入。')
    for x in validated['points']:
        if not quote_ok(x['quote'], prep['inp']['paragraphs'].get(x['paragraph_id'])): raise ValueError('实验里有一条引文在当前转录中找不到；未写入。')
    old = L.read_json(L.record_path(root, key), None)
    if old and old.get('contract') == CONTRACT and old.get('source_revision') == item['_revision'] and not force: raise ValueError('这一版已经有播客读透记录；未写入。')
    validated = {**validated, 'uncovered_windows': uncovered_windows(validated, prep)}
    used = next((u.get('model_used') for u in usage if u.get('step') == STEP_MAIN), None) or (usage[0].get('model') if usage else '')
    check = 'DONE' if any(u.get('step') == STEP_CHECK for u in usage) or not validated['points'] else 'FAILED: 实验没有核验记录'
    note = {'imported_from': 'dec07-exp', 'import_note': '由 12-07 实验的结果导入（0 Token）；实验用的是修改前的提示（没有时间窗口标记，分档更严）'}
    return write_product(root, prep, item, item['_revision'], validated, usage, used, check, imported=note)


def main(argv=None):
    import argparse, sys
    ap = argparse.ArgumentParser(description='One-shot import of a 12-07 experiment result as the episode\'s 读透 record and card (no model call).')
    ap.add_argument('--import-exp', required=True, help='experiment folder, e.g. research/dec07-exp/E1')
    ap.add_argument('--item', required=True, help='library key of the episode')
    ap.add_argument('--root', default=str(DATA_ROOT))
    ap.add_argument('--force', action='store_true', help='replace an existing podcast-v4 record of this revision (the old one goes to history/)')
    a = ap.parse_args(argv)
    rec, card = import_exp(a.root, a.import_exp, a.item, force=a.force)
    print(f"{rec['key']}: record written ({len(rec['sections'])} threads, {len(card['points'])} points, {rec['points']['visible']} visible); card checked={card['checked']}")


if __name__ == '__main__':
    import sys; main(sys.argv[1:])
