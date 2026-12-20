"""Podcast reasoning call after the single-pass 读透 (12-08 experiment A; brief research/dec08-expA/BRIEF.md). Experiment code: nothing in the product imports it.

The single-pass 读透 (podcast_deep_v4) gives an overview, threads and points, but none of what the v3 读透 gave: the bigger questions the episode answers (up),
the competing explanations / determining factors it opens (down), and the 解法 (solutions). This module makes ONE more call that writes exactly those three
in the v3 shapes, without re-reading the transcript: its input is the stored v4 record and card, the transcript paragraphs those cite (capped), and the
网's current questions as the candidates for `up`.

Same call path as the v4 main call (reading_record_live.call with the Deep stage model, the same ledger and Meter), so the cost is comparable. Validation is
local (0 Token): every quote must be verbatim in its paragraph of the WHOLE episode (the model may cite any paragraph id); items that fail are dropped and
recorded. Every function that sends a prompt takes an injectable `call`; nothing here writes outside the out_dir the caller gives (the model call itself
leaves its usual run folder and ledger row under the root it is given, which for an experiment is a clone).
"""
import copy, json, re
from pathlib import Path

import atlas_demo as ad
import podcast_deep_v4 as v4
import reading_record as rr
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_net as net
import youdianyisi_net2 as net2
import youdianyisi_store as st

VERSION = 'podcast-reason-v4-exp'
STEP = 'v4-reason'
MAX_PARA_CHARS = 6500   # total transcript text sent (labels included); whole paragraphs only. 12-08: the abstraction rules and the threads part add ~600 Token to the prompt, so the cap went from 7,500 to 6,500 to stay clear of the 25k bar (7,500 gave 24.9-25.0k)
FIRST_PER_THREAD = 2    # the first cited paragraphs of each thread that are sent
NOMINAL_OUTPUT = 10000
MAX_CLAIM = 40          # Chinese characters in one thread claim
HEAD_CHARS = 6          # a claim whose first HEAD_CHARS characters hold a person / show name is flagged (not dropped)
SCHEMA_CAP = 25000      # the pre-registered input bar of the experiment (Token)

NOT_V4 = '这一集还没有播客读透记录（podcast-v4）；未调用模型。'


# ---------- schema: the v3 shapes of up / down / solutions ----------

def build_schema():
    props = copy.deepcopy(L.SCHEMA_V35['properties'])
    s = {'type': 'object', 'additionalProperties': False, 'required': ['up', 'down', 'solutions', 'threads'],
         'properties': {k: props[k] for k in ('up', 'down', 'solutions')}}
    s['properties']['up']['minItems'] = 0  # none of the 网's questions may fit
    s['properties']['threads'] = {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['id', 'claim', 'paragraph_id', 'quote'], 'properties': {
        'id': {'type': 'string'}, 'claim': {'type': 'string'}, 'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'}}}}
    return s


SCHEMA = build_schema()


# ---------- the prompt (v3 wording for the three parts; sections -> threads, article -> episode) ----------

PROMPT = """你在为一位读者对一期播客做“第二步阅读”。第一步（另一次阅读）已经把整期转录读完，写出了概览、主线和值得记住的点；它们和它们引用的原文段落都在下面。请在这个基础上，写出第一步没有给的四样东西：这一集在回答的更大问题（up），这一集打开的更具体的问题（down，决定因素与竞争解释），这一集的说话人实际给出的解法（solutions），以及把每一条主线提炼成一句可迁移的机制判断（threads）。

下面的转录是机器转录（未经听校），同音错字、断句错误不要当成内容。{speaker_note}只给了与要点和主线相关的段落，不是全文；引用原文时只用下面出现的段落（段落编号以方括号为准）。第一步的概览、主线和要点是 AI 的解读，不是原文；写回答时以原文段落为准，不要把解读当成说话人说的话。

读者做人文、社会、经济、战略与组织方面的研究，不是工程师；不一定带着问题来，注意力有限，很愿意看到有意思的话题、思维方式和点子。

{taste}

中心内容：《{title}》（播客）

抽象要求（适用于 threads、up、down 与 solutions 的所有文字）：读者要的不是某个人做了什么，主语不重要；要的是把它抽象、提炼成可迁移的机制、条件或判断。写成“在什么条件下，什么机制起作用、会走向什么结果”，不写成“某某认为”“某某做了”，也不以人名、节目名、公司名为主语。人名和事件只出现在依据里（写作“依据：……”）和原话里。

第一部分 · 解法（solutions）
解法卡：只收说话人明确提出的“应当怎样看待或处理”：换掉一个问法、推翻一个前提、给出一种做法。通读下面的主线、要点和原文，把这些合并成卡，按在节目里出现的先后排列。只收说话人明确提出的，不要补出他们没说过的做法。
   - solution：标题，见标准 1；gist：两到三句，这条主张和它带出的做法，写成机制或条件，不以人为主语；when：见标准 2；
   - check：q 一个问题，yes / no 各一句，basis 填 author、ai 或 mixed，见标准 3；ask：2–4 个问句，见标准 4；
   - overturns：推翻的前提或问法，一句；why：一句话的诊断，不复述论证；
   - question：这张卡依赖的诊断在第二部分的哪个问题上，按你写出的顺序填编号：up 依次是 U1、U2，down 依次是 D1……D5；对不上就填空字符串；
   - sections：这张卡出自的一两条主线（S 编号，必须是下面主线里出现的编号）；quotes：1–2 段说话人提出它的原文（规则见下），优先选换掉问题或推翻前提的那一段；
   - examples：说话人的 1–2 个例子，各一句；warned：说话人自己提醒过的失败或代价，一句，没有就空字符串。

{rubric}

第二部分 · 问题（up 与 down）
2. up：0–2 个这一集在回答的更大问题。只能从下面“地图上已有的问题”里选：确实是同一个问题时（问的是同一个机制，这一集的回答可以直接和别的内容的回答放在一起比较），ref 填它的编号、text 照抄；只因主题相近不算。没有一个合适就让 up 为空数组，不要硬挂，也不要新写。
3. down：1–5 个这一集打开的更具体的问题。按下面的要求写，不要为了凑数硬套，只回答一个问题也可以。每个问题必须是下面两种之一，kind 字段注明：
   - 决定因素：什么条件决定了结果走向这边还是那边；
   - 竞争解释：同一现象有两种以上解释，这一集支持哪一种、没有排除哪一种。
   不要按人群或情境做分类式切分（例如“哪些人能……哪些人不能……”“同样是……为什么……”），几个问题不能其实是同一个意思。down 的 ref 一律填空字符串。
4. 为 up 和 down 里的每个问题写 answer，即这一集自己怎样回答这个问题：
   - text：三到五句白话，先给这一集的回答，再说它靠什么支撑；只写这一集实际给出的，不补外部知识；谁说的只写在依据里（“依据：……”），回答本身不以人为主语；
   - quote：最能支撑这个回答的一段原文（规则见下）；
   - alternative：这一集没有排除的另一种解释，一两句；没有就填空字符串；
   - reversal：出现什么情况会推翻这一集的回答，一句；说不出就填空字符串；
   - sections：这个回答依据哪几条主线（1–3 个 S 编号，必须是下面主线里出现的编号）。

第三部分 · 主线提炼（threads）
5. threads：对下面“主线”里的每一条（按编号，全部，顺序不变），写一条：
   - id：主线编号（S 编号）；
   - claim：一句话，写这条主线论证的可迁移机制或判断，不超过 40 个汉字；不以任何人、节目或公司为主语（人名只可出现在 quote 里）。反例到正例的方向：“某人为什么在某技术爆火时离开：重新判断自己的优势” 改为 “技术拐点上，离核心最远的位置最先被裁，主动换赛道比原地等待更安全”（只示意方向，必须从下面的文字里得出，不要照抄这个例子）；
   - paragraph_id、quote：quote 是这条主线的依据段落之一里的一段原文（规则见下），paragraph_id 是该段落编号。

{rules}
- 术语：Token 一律写 Token。

地图上已有的问题（编号 | 短名 | 问题 | 这个问题背后的机制）：
{net_questions}

第一步的结果
概览：{overview}

主线（编号 | 标题 | 说话人 | 内容 | 依据段落）：
{threads}

要点（第一步找出的有意思的点；“留下”是通过了核验并分到“有意思”，“未留下”是没有通过）：
{points}

原文段落（机器转录；每段前是段落编号{label_head}）：
{paragraphs}
"""
NO_NET = '（现在没有）'


def clean(s): return ' '.join(str(s or '').split())


# ---------- input from the stored v4 record + card ----------

def net_questions(root):
    """The 网's current questions as candidates for `up`: [{mid, short, question, sentence}] in the net's order. Read only."""
    shorts = net2.short_names(root)
    out = []
    for m in net.load(root).get('mechanisms') or []:
        if m.get('qualified') is False or not m.get('question'): continue
        out.append({'mid': m['mid'], 'short': shorts.get(m['mid'], ''), 'question': m['question'], 'sentence': m.get('sentence', '')})
    return out


def load_v4(root, key):
    """(record, card) of the stored podcast-v4 reading of this item. Read only."""
    rec = L.read_json(L.record_path(root, key), None)
    if not rec or rec.get('contract') != v4.CONTRACT: raise ValueError(NOT_V4)
    return rec, st.read_json(cards.card_path(root, key)) or {'points': []}


def is_visible(p): return bool(p.get('supported')) and p.get('tier') == '有意思'


def select_paragraphs(prep, rec, card, cap=MAX_PARA_CHARS):
    """Which transcript paragraphs are sent: the quote paragraphs of the visible points, the first FIRST_PER_THREAD cited paragraphs of each thread, the support
    paragraphs of the visible points, then the quote and support paragraphs of the points that were not kept; in that order, whole paragraphs only, until the cap
    on their text (labels included) is reached. A paragraph that does not fit is skipped and recorded. Returns (pids sorted, {'cap', 'chars', 'cut': [...]})."""
    shown = prep['shown']
    pts = card.get('points') or []
    vis, rest = [p for p in pts if is_visible(p)], [p for p in pts if not is_visible(p)]
    tiers = [[p['paragraph_id'] for p in vis],
             [q for s in rec.get('sections') or [] for q in (next((x.get('source_paragraphs') for x in s.get('paragraphs') or [] if x.get('source_paragraphs')), []) or [])[:FIRST_PER_THREAD]],
             [q for p in vis for q in p.get('support_ids') or []],
             [q for p in rest for q in [p['paragraph_id'], *(p.get('support_ids') or [])]]]
    chosen, chars, cut = [], 0, []
    for ids in tiers:
        for pid in dict.fromkeys(ids):
            if pid in chosen or pid not in shown: continue
            n = len(shown[pid])
            if chars + n > cap: cut.append({'paragraph_id': pid, 'chars': n}); continue
            chosen.append(pid); chars += n
    return sorted(chosen), {'cap': cap, 'chars': chars, 'cut': [c for c in cut if c['paragraph_id'] not in chosen]}


def thread_refs(rec):
    """{thread id: the paragraphs it cites} for every thread of the v4 record, in order."""
    return {s['id']: list(next((x.get('source_paragraphs') for x in s.get('paragraphs') or [] if x.get('source_paragraphs')), []) or []) for s in rec.get('sections') or []}


def points_text(card):
    rows = []
    for n, p in enumerate(card.get('points') or [], 1):
        who = f"；说话人：{'、'.join(p['who'])}" if p.get('who') else ''
        ex = f"；一来一回：{p['exchange']}" if p.get('exchange') else ''
        sup = f"；另依赖段落：{'、'.join(p['support_ids'])}" if p.get('support_ids') else ''
        state = '留下' if is_visible(p) else '未留下'
        rows.append(f"{n}. （{state}）[{p['kind']}] {clean(p['this_source'])} 依据（{p['basis_kind']}）：{clean(p['basis'])}{who}{ex} 原话「{clean(p['quote'])}」[{p['paragraph_id']}]{sup}")
    return '\n'.join(rows) or '（没有）'


def threads_text(rec):
    rows = []
    for s in rec.get('sections') or []:
        refs = next((x.get('source_paragraphs') for x in s.get('paragraphs') or [] if x.get('source_paragraphs')), []) or []
        body = ' '.join(clean(x.get('text')) for x in s.get('paragraphs') or [])
        sp = '、'.join(s.get('speakers') or []) or '—'
        rows.append(f"{s['id']} | {clean(s.get('heading'))} | {sp} | {body} | {'、'.join(refs) or '—'}")
    return '\n'.join(rows) or '（没有）'


def net_text(nq):
    return '\n'.join(f"{q['mid']} | {q['short'] or '—'} | {clean(q['question'])} | {clean(q['sentence'])}" for q in nq) or NO_NET


def build_prompt(prep, rec, card, nq, pids):
    sp = bool(prep.get('speakers'))
    return PROMPT.format(speaker_note='转录里每句前的〔名字〕是机器分出的说话人，可能偶有错分。' if sp else '', taste=v4.taste_block(), title=prep['inp']['title'],
                         rubric=rr.RUBRIC, rules=ad.RULES, net_questions=net_text(nq), overview=clean((rec.get('thesis') or {}).get('text')),
                         threads=threads_text(rec), points=points_text(card), label_head='；〔名字〕是这一句的说话人' if sp else '',
                         paragraphs='\n'.join(f"[{p}] {prep['shown'][p]}" for p in pids))


def plan(root, item, out_dir, para_cap=None):
    """Dry run: read the stored v4 record and card, build the prompt, write it under out_dir/reason/, return the estimate. No model call, nothing under root."""
    key = item['_key']
    prep = v4.prepare(root, item)
    rec, card = load_v4(root, key)
    nq = net_questions(root)
    pids, sel = select_paragraphs(prep, rec, card, para_cap or MAX_PARA_CHARS)
    prompt = build_prompt(prep, rec, card, nq, pids)
    model = L.model_choice(root)
    est = ad.estimate(prompt)
    d = Path(out_dir) / 'reason'
    v4._save(d / 'input.json', {'key': key, 'title': prep['inp']['title'], 'record_generated_at': rec.get('generated_at'), 'source_revision': rec.get('source_revision'),
                                'net_questions': nq, 'paragraph_ids': pids, 'paragraph_selection': sel, 'points': len(card.get('points') or []),
                                'points_visible': sum(1 for p in card.get('points') or [] if is_visible(p)), 'threads': len(rec.get('sections') or []), 'prompt_chars': len(prompt)})
    v4._save(d / 'prompt-reason.txt', prompt)
    return {'prep': prep, 'rec': rec, 'card': card, 'net': nq, 'pids': pids, 'selection': sel, 'prompt': prompt,
            'calls': [{'step': STEP, 'model': model, 'estimate': est, 'exact': True, 'output_nominal': NOMINAL_OUTPUT}]}


# ---------- validation (0 Token) ----------

def _quote(q, paras, drops, where):
    """A {paragraph_id, quote} object whose quote is verbatim in that paragraph of the whole episode, else None (and the reason is recorded)."""
    q = q or {}
    pid, text = (q.get('paragraph_id') or '').strip(), q.get('quote') or ''
    if not text.strip(): drops.append({'where': where, 'why': 'no quote'}); return None
    if pid not in paras: drops.append({'where': where, 'why': 'paragraph not found', 'paragraph_id': pid}); return None
    c = v4.clean_quote(text, paras[pid])
    if not c: drops.append({'where': where, 'why': 'quote not verbatim in the cited paragraph', 'paragraph_id': pid, 'quote': text}); return None
    return {'paragraph_id': pid, 'quote': c}


def _answer(a, paras, thread_ids, drops, where, counts):
    q = _quote(a.get('quote'), paras, drops, where)
    if q is None: return None
    secs = [s for s in dict.fromkeys(a.get('sections') or []) if s in thread_ids]
    counts['section_refs_dropped'] += len(set(a.get('sections') or []) - thread_ids)
    if not secs: counts['answers_without_thread'] += 1
    return {'text': a.get('text', ''), 'quote': q, 'alternative': a.get('alternative', ''), 'reversal': a.get('reversal', ''), 'sections': secs}


def person_names(prep, item=None):
    """Names a thread claim must not start with: the speakers of the sidecar (a generic 说话人N is not a name) and the show / host names in the title (its pieces
    split at the usual separators, 2-8 characters) plus any show / host name the item carries. Local, 0 Token."""
    names = set()
    sp = prep.get('speakers')
    if sp:
        for n in v4.speaker_names(sp).values():
            if n and not n.startswith('说话人'): names.add(n.strip())
    names.update(x for x in re.split(r'[\s|｜:：\-—–、,，/《》()（）【】·]+', prep['inp'].get('title') or '') if 2 <= len(x) <= 8)
    pod = (item or {}).get('podcast') or {}
    for k in ('show', 'show_name', 'name', 'author', 'host', 'hosts'):
        v = pod.get(k) if isinstance(pod, dict) else None
        for x in ([v] if isinstance(v, str) else v if isinstance(v, list) else []):
            if isinstance(x, str) and 2 <= len(x.strip()) <= 12: names.add(x.strip())
    return sorted(names)


def person_subject(claim, names):
    """The name found in the first HEAD_CHARS characters of the claim, else ''."""
    head = (claim or '').strip()[:HEAD_CHARS]
    return next((n for n in sorted(names, key=len, reverse=True) if n and n in head), '')


def _threads(out, paras, thread_refs, names, drops):
    """One claim per thread of the v4 record, by id, in the record's order. A claim is kept when its quote is verbatim in a paragraph the thread cites and it is at
    most MAX_CLAIM characters; a failing one is dropped and recorded (so the thread has no claim). A claim whose first characters hold a person / show name is kept
    but flagged. Returns (kept, flags, counts)."""
    by_id, kept, flags = {}, [], []
    for x in out.get('threads') or []:
        if isinstance(x, dict) and x.get('id') in thread_refs and x['id'] not in by_id: by_id[x['id']] = x
    for tid, refs in thread_refs.items():
        x, where = by_id.get(tid), f'thread {tid}'
        if x is None: drops.append({'where': where, 'why': 'no claim for this thread'}); continue
        claim = ' '.join(str(x.get('claim') or '').split())
        if not claim: drops.append({'where': where, 'why': 'empty claim'}); continue
        if len(claim) > MAX_CLAIM: drops.append({'where': where, 'why': f'claim longer than {MAX_CLAIM} characters', 'length': len(claim), 'claim': claim}); continue
        pid = (x.get('paragraph_id') or '').strip()
        if pid not in refs: drops.append({'where': where, 'why': 'paragraph is not one of the thread\'s paragraphs', 'paragraph_id': pid}); continue
        q = _quote({'paragraph_id': pid, 'quote': x.get('quote')}, paras, drops, where)
        if q is None: continue
        who = person_subject(claim, names)
        row = {'id': tid, 'claim': claim, 'quote': q, 'person_subject': who or None}
        kept.append(row)
        if who: flags.append({'id': tid, 'claim': claim, 'name': who})
    return kept, flags, {'threads_expected': len(thread_refs), 'threads_offered': len(out.get('threads') or []), 'threads_kept': len(kept), 'thread_person_flags': len(flags)}


def validate(out, paras, thread_ids, net_qs, thread_refs=None, names=()):
    """Shape the reasoning output. `paras` = every paragraph of the episode (pid -> plain text); `thread_ids` = the v4 record's thread ids; `net_qs` = the candidate
    questions offered for up. An up item needs a ref that is one of them (its text is then the net's own); a down item and every answer needs a verbatim quote;
    a solution is shaped by reading_record.shape_solutions (verbatim quotes, valid thread ids, at least two questions in ask). Failing items are dropped and
    recorded. `thread_refs` ({thread id: [paragraph ids it cites]}, in the record's order) switches on the threads check; `names` are the person / show names for the
    subject flag. Returns {up, down, solutions, threads, thread_flags, dropped: [{where, why, ...}], counts}."""
    out = out or {}
    thread_ids, by_mid = set(thread_ids), {q['mid']: q for q in net_qs}
    counts = {'up_offered': len(out.get('up') or []), 'down_offered': len(out.get('down') or []), 'section_refs_dropped': 0, 'answers_without_thread': 0}
    drops, up, down, up_nodes, down_nodes = [], [], [], [], []
    for i, u in enumerate(out.get('up') or [], 1):
        where, ref = f'up U{i}', (u.get('ref') or '').strip()
        a = _answer(u.get('answer') or {}, paras, thread_ids, drops, where, counts) if ref in by_mid else None
        if ref not in by_mid: drops.append({'where': where, 'why': 'ref is not one of the 网 questions', 'ref': ref, 'text': u.get('text', '')})
        if a is None: up_nodes.append({'qid': None}); continue
        q = by_mid[ref]
        up.append({'qid': ref, 'reused': True, 'text': q['question'], 'short': q['short'], 'why': u.get('why', ''), 'answer': a}); up_nodes.append({'qid': ref})
    for i, d in enumerate(out.get('down') or [], 1):
        where = f'down D{i}'
        a = _answer(d.get('answer') or {}, paras, thread_ids, drops, where, counts)
        if a is None: down_nodes.append({'qid': None}); continue
        qid = f'D{len(down) + 1}'
        down.append({'qid': qid, 'reused': False, 'text': d.get('text', ''), 'kind': d.get('kind'), 'why': d.get('why', ''), 'answer': a}); down_nodes.append({'qid': qid})
    # solutions: quotes are first cleaned with the episode's own rule (a speaker label the model copied is removed), then rr.shape_solutions decides
    sol_in = copy.deepcopy(out.get('solutions') or [])
    for c in sol_in:
        kept = []
        for q in c.get('quotes') or []:
            r = _quote(q, paras, drops, 'solution quote')
            if r: kept.append(r)
        c['quotes'] = kept
    sc = {}
    sols = rr.shape_solutions(sol_in, paras, thread_ids, up_nodes, down_nodes, sc)
    counts.update(sc)
    kept_titles = {c['solution'] for c in sols}
    for c in out.get('solutions') or []:
        if c.get('solution') not in kept_titles: drops.append({'where': 'solution', 'why': 'dropped by shape_solutions (no valid thread, no verbatim quote, or fewer than two questions in ask)', 'solution': c.get('solution', '')})
    counts.update(up_kept=len(up), down_kept=len(down), solutions_kept=len(sols), solutions_offered=len(out.get('solutions') or []))
    threads, flags = [], []
    if thread_refs is not None:
        threads, flags, tc = _threads(out, paras, thread_refs, list(names), drops); counts.update(tc)
    return {'up': up, 'down': down, 'solutions': sols, 'threads': threads, 'thread_flags': flags, 'dropped': drops, 'counts': counts}


# ---------- the run ----------

def run(root, item, out_dir, call=None, force=False, para_cap=None):
    """The reasoning call on one item: prompt from the stored v4 reading, one call, local validation. Writes under out_dir/reason/; a stored raw output is
    reused (no second call) unless force. Returns {validated, usage, plan}."""
    key = item['_key']
    p = plan(root, item, out_dir, para_cap)
    d = Path(out_dir) / 'reason'
    est = p['calls'][0]['estimate']
    if est > L.MAX_INPUT: raise ValueError(f'预计输入约 {est} Token，超过单次 {L.MAX_INPUT} 的上限；未调用模型。')
    meter = v4.Meter(root, call or v4.default_call(), 'new')
    prior = v4._load(d / 'usage.json') or []
    try:
        raw = None if force else v4._load(d / 'raw.json')
        if raw is None:
            raw = meter(key, STEP, p['prompt'], SCHEMA, p['calls'][0]['model'])
            v4._save(d / 'raw.json', raw)
    finally:
        v4._save(d / 'usage.json', v4.merge_usage(prior, meter.usage))
    validated = validate(raw, p['prep']['inp']['paragraphs'], [s['id'] for s in p['rec'].get('sections') or []], p['net'], thread_refs(p['rec']), person_names(p['prep'], item))
    v4._save(d / 'validated.json', validated)
    return {'validated': validated, 'usage': v4.merge_usage(prior, meter.usage), 'plan': p}
