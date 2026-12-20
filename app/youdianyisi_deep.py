"""有点意思 Y4 想深: 问题深入 for one mechanism of the net, run on an explicit click only.

run() = COUNTER (counter-instance retrieval over the whole pool, members excluded) -> DEEP -> VCHECK: three separate calls, source `question-deep:<mid>`.
Prompts and schemas are docs/nov30/r2.py (COUNTER, DEEP, VCHECK) and n3.py (DEEP_SCHEMA); only the "two mechanisms / two documents" wording is
made singular. The stored result keeps the verdicts; view() filters at display time and never calls a model.

deep/<mid>.json: {marker, mid, question, sentence, member_pids, counters:[{pid,type,why}], parts:{conditions,divergences,answered,missing},
vcheck:{items,counters}, generated_at, model}. Older results move to deep/history/.
"""
import json, os, re

import atlas_demo as ad
import youdianyisi_store as st
import youdianyisi_net as net_mod

PART = {'conditions': '条件对照', 'divergences': '分歧', 'answered': '回答到哪一步', 'missing': '还缺什么'}

COUNTER = """下面是一个跨领域机制，以及它已有的成员实例编号。再下面是一个包含 {n} 篇文章、{p} 个要点的池子（每个要点一句话和作者的依据）。

任务：为这个机制，从池中**不是它成员**的要点里，找出 0 到 3 个“反例”。反例只有三种：
- 失效：同样的结构出现了，但机制没有发生（例如证明能被独立核验，于是表演没有得到奖励）；
- 反转：同样的结构出现了，结果相反；
- 另一种解释：同一类现象，作者给出了与这个机制不同的原因。
不要找“同一个机制的又一个例子”——那不是反例。不要因为话题接近就选。宁缺毋滥：找不到就给空数组。
why 用一句话说清：它在哪一点上和机制的预期不同，依据是要点里的哪句话。

{mechs}

# 池子
{points}
"""
COUNTER_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['mechanisms'], 'properties': {'mechanisms': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['mid', 'counters'], 'properties': {'mid': {'type': 'string'}, 'counters': {
        'type': 'array', 'maxItems': 3, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['pid', 'type', 'why'], 'properties': {
            'pid': {'type': 'string'}, 'type': {'type': 'string', 'enum': ['失效', '反转', '另一种解释']}, 'why': {'type': 'string'}}}}}}}}}

DEEP = """下面是一个跨领域的机制问题、它在 {n} 篇不同文章里的实例，以及从别的文章里找到的候选反例。每个实例和反例都附有原文段落（逐字）。

机制：{sentence}
问题：{question}

读者做人文、社会、经济与组织研究，不是工程师。他已经读过每个实例的一句话摘要，也可以随时读原文。所以不要复述任何一篇讲了什么——他要的是只有把这几篇放在一起才看得到的东西。

规则（必须遵守）：
- 跨来源的句子只做对照：说清这个机制在哪些情形里成立、在哪些情形里被削弱，差别出在什么条件上。
- 句子正文里不要写实例编号、文章标题或“在某篇中”这类开头；直接写对照得出的发现（例如“证明能被独立核验时，表演就得不到奖励”），依据哪几篇只放在 pids 里。
- 不要写原文没有给出的程度关系或趋势（“越……越……”“程度越高……”“越来越……”），除非某篇原文明确写了，并在依据里标出那一篇。
- 不要把可能的对策、可能的削弱因素写成已经成立的结论。凡是推测，只能写在 missing，并以“待验证：”开头。
- 只依据给出的段落，不引入段落之外的事实。

请输出四块，每一句都写明依据哪几个实例或反例（pids，用编号）：
1. conditions：这个机制在哪些条件下成立、被削弱或反转——通过对比实例得出；
2. divergences：只从反例与成员的对照里写：反例在哪一点上与机制的预期不同，这说明机制的边界或竞争解释是什么。每句的 pids 必须包含至少一个反例编号。如果候选反例其实只是同一机制的又一个例子、或与机制无关，就不要用它；一个都用不上就写空数组；
3. answered：这几篇合起来，能回答这个问题的哪一部分；
4. missing：还回答不了的部分、需要什么类型的来源或证据（不编造具体文章），以及“待验证：”开头的推测。
每块 1 到 4 句，每句不超过 80 字，宁少勿滥。

# 成员实例
{blocks}

# 候选反例
{counters}
"""
SENT = {'type': 'array', 'maxItems': 4, 'items': {'type': 'object', 'additionalProperties': False, 'required': ['text', 'pids'], 'properties': {
    'text': {'type': 'string'}, 'pids': {'type': 'array', 'items': {'type': 'string'}}}}}
DEEP_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': list(PART), 'properties': {k: SENT for k in PART}}

VCHECK = """下面是一份“问题深入”。它有一个跨领域机制问题、成员实例的原文段落、候选反例的原文段落，以及若干句分析（每句标了依据）。这些是 AI 的分析，读者不会核对，准确性由你负责。

对每一句判断：
- single：只读其中任何一篇文章（任一个实例或反例的段落），能不能得出这一句？能 = 复述某一篇；不能 = 需要两篇以上放在一起才看得到。
- traceable：这一句是否确实由它标注的段落支撑，没有引入段落之外的事实，也没有把作者没说的说成作者的。
- overreach：这一句是否写了段落没有给出的程度关系或趋势（“越……越……”等），或把推测、可能的对策写成了已成立的结论？以“待验证：”开头、明确标为推测的句子不算 overreach。overreach 为 true 时 traceable 必须为 false。
why 一句话。宁严勿宽。

另外，对每个被分析句用到的反例（counters 列表）判断 genuine：它是否真的是这个机制的失效、反转或另一种解释，而不是同一个机制的又一个例子，也不是无关内容？

{blocks}
"""
VCHECK_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['items', 'counters'], 'properties': {
    'items': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['sid', 'single', 'traceable', 'overreach', 'why'], 'properties': {
        'sid': {'type': 'string'}, 'single': {'type': 'boolean'}, 'traceable': {'type': 'boolean'}, 'overreach': {'type': 'boolean'}, 'why': {'type': 'string'}}}},
    'counters': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['mid', 'pid', 'genuine', 'why'], 'properties': {
        'mid': {'type': 'string'}, 'pid': {'type': 'string'}, 'genuine': {'type': 'boolean'}, 'why': {'type': 'string'}}}}}}


def _source_names(item, short_names):
    source = (item.get('source') or {}).get('name')
    show = (item.get('podcast') or {}).get('show_name')
    names = [name.strip() for name in (source, show) if isinstance(name, str) and name.strip()]
    return names + [short_names[name] for name in names if isinstance(short_names.get(name), str)]


def _short_title(title, source_names=()):
    t = title.strip()
    prefix = re.match(r'^([^｜|]+)[｜|](.*)$', t, re.S)
    if prefix and prefix[1].strip() in {name.strip() for name in source_names} and prefix[2].strip():
        t = prefix[2].strip()
    parts = [x.strip() for x in re.split(r'[：:｜|，,？?！!（(]', t) if x.strip()]
    head = parts[0] if parts else t
    if len(head) <= 3 and len(parts) > 1: head = parts[1]
    return head if len(head) <= 16 else head[:15] + '…'


def deep_path(root, mid): return st.path(root, 'deep', mid + '.json')


def _full(root, net, pid):
    e = net['pool_pids'][pid]
    return {**e, **net_mod._point(root, e)}


def _inst_blocks(root, net, m):
    out = []
    for x in m['members']:
        v = _full(root, net, x['pid'])
        out.append(f"## 实例 {x['pid']}《{v['title']}》（{x['domain']}；{x['role']}；条件：{x['condition']}）\n这一点：{v['text']}\n原文段落：{v['paragraph']}"
                   + ''.join(f"\n支撑段：{t}" for t in v['support'].values()))
    return '\n\n'.join(out)


def _counter_blocks(root, net, counters):
    out = []
    for c in counters:
        v = _full(root, net, c['pid'])
        out.append(f"## 反例 {c['pid']}《{v['title']}》（检索时判为：{c['type']}；理由：{c['why']}）\n这一点：{v['text']}\n原文段落：{v['paragraph']}"
                   + ''.join(f"\n支撑段：{t}" for t in v['support'].values()))
    return '\n\n'.join(out) or '（没有找到反例）'


def run(root, mid, model=None, call=None, source=None):
    """COUNTER -> DEEP -> VCHECK. Returns {status: DONE|FAILED|UNKNOWN, reason, step?}; nothing is stored unless all three calls return (no retry)."""
    from model_backend import CLI_CHOICES
    from model_routes import default
    # 12-11 (user): 问题深入 uses the model chosen for it in Settings (stored under connections_model), any CLI model; Sol 6.2 when unset.
    selected = st.stage_model(root, 'connections')
    model = model or (selected if selected in CLI_CHOICES else default('connections', 'sol61'))
    call = call or st.default_call
    source = source or f'question-deep:{mid}'
    net = net_mod.load(root)
    m = next((x for x in net['mechanisms'] if x['mid'] == mid), None)
    if not m or not m['members']: return {'status': 'UNKNOWN', 'reason': '没有这个问题'}
    pool = net['pool_pids']
    members = {x['pid'] for x in m['members']}
    from net_works import identities
    srcs = lambda: len(identities(root, (x['key'] for x in m['members'])))

    def send(step, prompt, schema):
        try: return call(root, source, step, prompt, schema, model=model), None
        except Exception as ex: return None, {'status': 'FAILED', 'step': step, 'reason': str(ex)[:160]}

    md = (f"## {mid}\n- 机制：{m['sentence']}\n- 问题：{m['question']}\n- 预期：{m['predicts']}\n- 区分条件：{m['distinguishing']}\n"
          f"- 已有成员（不要选）：{', '.join(x['pid'] for x in m['members'])}")
    pts = '\n'.join(f"[{k}]《{v['title'][:28]}》{v['text']}\n  依据：{v['basis']}" for k, v in pool.items())
    r, err = send('counter', COUNTER.format(n=len(identities(root, (v['key'] for v in pool.values()))), p=len(pool), mechs=md, points=pts), COUNTER_SCHEMA)
    if err: return err
    cs = next((x['counters'] for x in r[0]['mechanisms'] if x['mid'] == mid), [])
    counters = [c for c in cs if c['pid'] in pool and c['pid'] not in members]

    r, err = send('deep', DEEP.format(n=srcs(), sentence=m['sentence'], question=m['question'], blocks=_inst_blocks(root, net, m), counters=_counter_blocks(root, net, counters)), DEEP_SCHEMA)
    if err: return err
    parts, dmodel = r[0], r[1]

    sents, sids = [], {}
    for k in PART:
        for j, s in enumerate(parts[k], 1):
            sid = f'D1-{k[:3]}{j}'; sids[sid] = (k, j - 1)
            sents.append(f"- [{sid}]（{PART[k]}；依据 {', '.join(s['pids'])}）{s['text']}")
    cp = {c['pid'] for c in counters}
    used = sorted({p for k in PART for s in parts[k] for p in s['pids'] if p in cp})
    block = (f"# 第 1 份（{mid}）：{m['question']}\n机制：{m['sentence']}\n\n## 成员实例\n{_inst_blocks(root, net, m)}\n\n## 候选反例\n{_counter_blocks(root, net, counters)}\n\n"
             f"## 分析句\n" + '\n'.join(sents) + f"\n\n## 需判断 genuine 的反例（mid={mid}）：{', '.join(used) or '无'}")
    r, err = send('vcheck', VCHECK.format(blocks=block), VCHECK_SCHEMA)
    if err: return err
    vc = r[0]
    old = st.read_json(deep_path(root, mid))
    if old: st.write_json(st.path(root, 'deep', 'history', f"{mid}-{re.sub(r'[^0-9T]', '', old.get('generated_at', ''))}.json"), old)
    st.write_json(deep_path(root, mid), {'marker': 'AI_INTERPRETATION', 'mid': mid, 'question': m['question'], 'sentence': m['sentence'], 'member_pids': sorted(members),
                                         'counters': counters, 'parts': parts, 'sids': sids, 'vcheck': vc, 'generated_at': st.stamp(), 'model': dmodel})
    return {'status': 'DONE', 'reason': ''}


def view(root, mid, lookup=None):
    """Display-ready 问题深入 from existing analysis and source metadata, with no model call."""
    d = st.read_json(deep_path(root, mid))
    if not d: return None
    net = net_mod.load(root)
    pool = net['pool_pids']
    pids = {p for rows in d['parts'].values() for row in rows
            for p in (*row['pids'], *re.findall(r'P\d{3,}', row['text'])) if p in pool}
    keys = {pool[p]['key'] for p in pids if re.search(r'[｜|]', pool[p]['title'])}
    try:
        short_names = json.loads(os.environ.get('PERSONAL_INSIGHT_SOURCE_SHORT_NAMES', '{}'))
    except ValueError:
        short_names = {}
    if not isinstance(short_names, dict):
        short_names = {}
    if lookup:
        sources = {i['_key']: _source_names(i, short_names) for i in lookup(keys)} if keys else {}
    else:
        sources = {}
        for key in keys:
            try: sources[key] = _source_names(st.load_item(root, key), short_names)
            except ValueError: continue

    def short(p):
        return _short_title(pool[p]['title'], sources.get(pool[p]['key'], ())) if p in pool else p

    items = {x['sid']: x for x in d['vcheck']['items']}
    genuine = {c['pid'] for c in d['vcheck']['counters'] if c['genuine']}
    counter_pids = {c['pid'] for c in d['counters']}
    sid_of = {(k, j): sid for sid, (k, j) in d['sids'].items()}
    names = lambda t: re.sub(r'P\d{3,}', lambda mm: f'《{short(mm.group())}》', t)
    parts, hidden = [], 0
    for k, label in PART.items():
        shown = []
        for j, s in enumerate(d['parts'][k]):
            v = items.get(sid_of.get((k, j)), {})
            if any(p not in net['pool_pids'] for p in s['pids']): continue
            if not v.get('traceable') or v.get('overreach'): hidden += 1; continue
            if k == 'divergences' and not (set(s['pids']) & genuine): continue  # no genuine counter: omitted silently, not a failed check
            shown.append({'text': names(s['text']), 'cross_source': not v.get('single', True), 'pids': s['pids'],
                          'sources': [{'pid': p, 'key': net['pool_pids'][p]['key'], 'title': net['pool_pids'][p]['title'], 'short_title': short(p), 'counter': p in counter_pids}
                                      for p in s['pids'] if p in net['pool_pids']]})
        if shown: parts.append({'part': k, 'label': label, 'sentences': shown})
    m = next((x for x in net['mechanisms'] if x['mid'] == mid), None)
    now_members = {x['pid'] for x in (m or {}).get('members', [])}
    return {'marker': 'AI_INTERPRETATION', 'label': 'AI 解读 · 跨来源', 'mid': mid, 'question': d['question'], 'sentence': d['sentence'], 'parts': parts, 'hidden': hidden,
            'footer': f'另有 {hidden} 句未通过核验，未显示' if hidden else '', 'generated_at': d['generated_at'], 'model': d['model'],
            'stale': bool(now_members - set(d['member_pids'])), 'n_members': len(d['member_pids'])}
