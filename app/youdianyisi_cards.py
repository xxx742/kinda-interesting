"""有点意思 Y2 看见: 每篇精选的“有意思的点”卡片。

Prompts, schemas and the verbatim-quote rule are copied from docs/nov30/h2.py (the taste-calibrated research run); only plumbing differs:
the data root is a parameter, the model call is injectable (`call(root, source, step, prompt, schema, model=...)` -> (out, model)),
and the daily Token cap is read from settings. Generation (PROMPT) and the tier/support check (CHECK) are always two separate calls.
Everything written is AI_INTERPRETATION; imported research cards carry origin RESEARCH_IMPORT (see youdianyisi_import.py).

Public: generate, today_cards, cards_for, rebuild_index, visible_points.
"""
import hashlib, json
from datetime import date, timedelta

import atlas_demo as ad
import youdianyisi_store as st

GROUP, MAX_QUOTE, MAX_SUPPORT = 5, 120, 3
MIN_CHARS, MAX_DOC_EST = 3000, 18300  # the research runs' selection limits
CHECK_RESERVE = 15000                 # room kept for the check call that follows a generation call
KINDS = ['新机制', '思维方式', '反直觉条件', '点子']
TIERS = ('有意思', '不要')  # 12-07: two tiers. Cards stored earlier may carry the retired middle tier 常识可用.
SHOWN = ('有意思', '常识可用')  # 12-10 (user): “常识” is not a sound judgement; the retired middle tier (“usable”) reads as 有意思 everywhere (normal_tier)


def normal_tier(t): return '有意思' if t in SHOWN else '不要'

# 12-10 (user): “常识” removed; verified research/dec10-changshi (15/16 flipped, 98% stable; adopted by user despite missing 2 pre-registered criteria by one point)
PROMPT = """你在为一位读者做每日精选。他做人文、社会、经济、战略与组织方面的研究，不是工程师；不一定带着问题来，注意力有限，很愿意看到有意思的话题、思维方式和点子。

请逐篇独立找出这一篇里“有意思的地方”：一个新机制、一种可以借用的思维方式、一个反直觉的条件，或一个具体的点子；必须有这一篇自己的依据（数据、案例、亲历细节或论证）。

他的口味（来自他本人对上一批的逐条判断）：
- 他觉得有意思的：关于人、关系、激励的机制，表面的东西底下其实是另一套结构，并且能带到这一行之外去想。例如：“可能是 AI”让当事人可以否认真实证据；平台修改陪伴模型，等于单方面改造一段真实投入的关系；成功换来的自由要靠一直赢下去才能维持；看似满场的生意，其实由少数人补贴整场。
- 他不要的：只有三类：一是行业内部的运营、监管、工程细节，离开这一行就没用（例如“在建”不等于拿齐投运条件、本地化采购推高成本、补能网络算不算护城河、快充与空调争用散热）；二是只是新消息、新数字或产品功能介绍；三是只有结论、没有机制：只说“A 不等于 B”或“X 比 Y 重要”（例如只说“规模不等于利润”“长期比短期重要”），没说清是什么结构让它成立，也没说在什么条件下会反过来。不要按“他是不是早就知道”来判断：一个机制哪怕听起来合理、熟悉，只要说清了结构或条件、能带到别的行业去想，就是有意思的。

点的机制里起作用的主体应是人、组织或制度；只是物理、化学、生物、工程或材料现象（例如配料、水质、机器）的，不要列，即使能类比成别的道理。

这一次请宽一些列出：每篇最多 3 个点，按对他有意思的程度排序；行业细节或只有结论的也可以列，但要排在后面，后面另有一步按他的口味分档。只要有依据、有原文就可以列。确实没有就返回空数组，并在 none_reason 写一句原因。

每个点输出：
- kind：新机制 / 思维方式 / 反直觉条件 / 点子；
- this_source：这一点是什么（一两句白话，不用行业术语）；
- basis：凭什么（一句，写出具体的数据、案例或论证）；
- basis_kind：数据 / 案例 / 亲历细节 / 论证；
- paragraph_id 与 quote：最能体现这一点的段落编号（带篇号，如 D2-P014），以及从这一段逐字复制的一句或几句（不改字、不拼接、不超过 {limit} 字）；
- support_ids：这一点还依赖的其他段落编号（最多 3 个，没有就空数组）。

每一篇输出一项（doc_id 为篇号），各篇之间不要互相比较或借用。

{docs}
"""
DOC = """# {doc}《{title}》
正文（每段前是段落编号）：
{paras}
"""
ONE = {'type': 'object', 'additionalProperties': False, 'required': ['doc_id', 'points', 'none_reason'], 'properties': {
    'doc_id': {'type': 'string'}, 'none_reason': {'type': 'string'},
    'points': {'type': 'array', 'maxItems': 3, 'items': {'type': 'object', 'additionalProperties': False,
        'required': ['kind', 'this_source', 'basis', 'basis_kind', 'paragraph_id', 'quote', 'support_ids'], 'properties': {
            'kind': {'type': 'string', 'enum': KINDS}, 'this_source': {'type': 'string'}, 'basis': {'type': 'string'},
            'basis_kind': {'type': 'string', 'enum': ['数据', '案例', '亲历细节', '论证']},
            'paragraph_id': {'type': 'string'}, 'quote': {'type': 'string'}, 'support_ids': {'type': 'array', 'maxItems': MAX_SUPPORT, 'items': {'type': 'string'}}}}}}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['docs'], 'properties': {'docs': {'type': 'array', 'items': ONE}}}

# 12-10 (user): “常识” removed; verified research/dec10-changshi (15/16 flipped, 98% stable; adopted by user despite missing 2 pre-registered criteria by one point)
CHECK = """下面是从几篇内容里找出的“有意思的点”，每条附有它所依赖的原文段落（逐字）。这些是 AI 的解读，读者不会核对，准确性由你负责。

读者：做人文、社会、经济、战略与组织研究，不是工程师。他的口味（来自他本人的逐条判断）：
- 有意思：关于人、关系、激励、制度的机制，表面底下另有结构，能带到这一行之外去想（例：“可能是 AI”让人能否认真证据；平台改陪伴模型等于单方面改造关系；成功换来的自由要靠一直赢；满场的生意其实靠少数人补贴）。
- 不要，只有三类：一是行业内部的运营、监管、工程细节，离开这一行就没用（例：“在建”不等于能投运；本地化采购推高成本；补能网络是否护城河；快充与空调争用散热）；二是只是新消息、新数字或产品功能介绍；三是只有结论、没有机制：只说“A 不等于 B”或“X 比 Y 重要”（例：只说“规模不等于利润”“长期比短期重要”），没说清是什么结构让它成立，也没说在什么条件下会反过来。
- 不要按“他是不是早就知道”来判断：一个机制哪怕听起来合理、熟悉，只要说清了结构或条件、能带到别的行业去想，就放“有意思”。
- 拿不准时：能带到别的行业去想的，放“有意思”；只在这一行里才成立的，放“不要”。

请逐条判断：
1. tier：有意思 / 不要（按他的口味，不按一般读者的口味）；
2. supported：给出的原文段落合起来，是否支撑这一点的核心（AI 不能把作者没说的推论说成作者的）；
why 一句话。

{blocks}
"""
CHECK_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['items'], 'properties': {'items': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['sid', 'tier', 'supported', 'why'], 'properties': {
        'sid': {'type': 'string'}, 'tier': {'type': 'string', 'enum': list(TIERS)}, 'supported': {'type': 'boolean'}, 'why': {'type': 'string'}}}}}}


# ---------- paths and reading ----------

def card_path(root, key): return st.path(root, 'cards', st.safe_key(key) + '.json')
def index_path(root): return st.path(root, 'cards-index.json')


def cards_for(root, key, visible_only=True):
    """The stored card of one source, or None. visible_only keeps only points a reader may see (supported, and tier 有意思 or in a net question)."""
    if key in __import__('source_retraction').keys(root): return None
    card = st.read_json(card_path(root, key))
    if card is None: return None
    return {**card, 'points': visible_points(card, net_sids(root))} if visible_only else card


def write_read_through_card(root, key, card, keep_history):
    """Allow explicit reading while preserving the original card for undo."""
    from reading_record_live import LOCK
    from source_retraction import keys
    with LOCK:
        if key in keys(root):
            return
        keep_history(root, key)
        st.write_json(card_path(root, key), card)
        rebuild_index(root)


def net_sids(root):
    """sids of card points that are members of a net question. 12-10 (user decision D1 = keep): such a point is shown whatever its old tier
    (the 12-07 retired 常识可用 tier was judged unstable; 23 points had already been attached and verified)."""
    from youdianyisi_net import load
    net = load(root)
    pool = net.get('pool_pids') or {}
    return {(pool.get(x['pid']) or {}).get('sid') for m in net.get('mechanisms', []) for x in m.get('members', [])} - {None}


def visible_points(card, keep=frozenset()):
    """Supported points with tier 有意思, plus supported points whose sid is in `keep` (in a net question; marked in_net)."""
    out = []
    for p in card.get('points', []):
        if not p.get('supported'): continue
        if p.get('tier') in SHOWN: out.append(p)
        elif p.get('sid') in keep: out.append({**p, 'in_net': True})
    return out


def revision_of(inp): return hashlib.sha1('\n'.join(inp['paragraphs'].values()).encode()).hexdigest()[:16]


def _people_sids(root):
    from youdianyisi_net import load
    net = load(root)
    pool = net.get('pool_pids') or {}
    out = set()
    for m in net.get('mechanisms', []):
        if m.get('kind') != '人与激励': continue
        for x in m.get('members', []):
            sid = (pool.get(x['pid']) or {}).get('sid')
            if sid: out.add(sid)
    return out


def card_files(root):
    from storage.research import CARD_PATTERN, documents

    paths = documents(root, CARD_PATTERN)
    return sorted(st.path(root, 'cards').glob('*.json')) if paths is None else paths


def rebuild_index(root, *, persist=True):
    """Derived and rebuildable: one row per supported, tiered point, with the `people` flag taken from the net's 人与激励 mechanisms."""
    people, rows = _people_sids(root), []
    for f in card_files(root):
        card = st.read_json(f)
        if not card: continue
        for p in card.get('points', []):
            if not p.get('supported') or p.get('tier') not in ('有意思', '不要', '常识可用'): continue
            rows.append({'key': card['key'], 'sid': p['sid'], 'tier': normal_tier(p['tier']), 'kind': p.get('kind'), 'people': p['sid'] in people,
                         'day': card.get('day') or '', 'published_at': card.get('published_at') or '', 'at': card.get('generated_at') or '',
                         'origin': card.get('origin'), 'title': card.get('title')})
    rows.sort(key=lambda r: (r['key'], r['sid']))
    if persist: st.write_json(index_path(root), rows)
    return rows


# ---------- generation ----------

def _doc(d, inp): return DOC.format(doc=d, title=inp['title'], paras='\n'.join(f'{d}-{p} {t}' for p, t in inp['paragraphs'].items()))
def _pid(d, ref): return ref.split('-', 1)[1] if ref.startswith(d + '-') else None


def _blocks(items):
    """items: [(sid_in_batch, card, point)] -> check blocks with the quote paragraph and the support paragraphs."""
    out = []
    for sid, card, x in items:
        paras = '\n'.join(f'  [{p}] {t}' for p, t in {x['paragraph_id']: x['paragraph'], **x['support']}.items())
        out.append(f"## {sid}《{card['title']}》\n- 类别：{x['kind']}\n- 这一点：{x['this_source']}\n- 依据（{x['basis_kind']}）：{x['basis']}\n- 原文段落：\n{paras}")
    return out


def _shape(d, inp, o, model, day, item, rev, *, original=None):
    kept, dropped = [], 0
    sk = st.safe_key(inp['key'])
    original = inp['paragraphs'] if original is None else original
    for x in (o or {}).get('points', []):
        pid = _pid(d, x['paragraph_id']); para = inp['paragraphs'].get(pid, '') if pid else ''
        ok = x['quote'].strip() and len(x['quote']) <= MAX_QUOTE + 20 and ad.norm(x['quote']) in ad.norm(para)
        if not ok: dropped += 1; continue
        sup = [p for p in (_pid(d, r) for r in x['support_ids']) if p and p != pid and p in inp['paragraphs']][:MAX_SUPPORT]
        kept.append({'sid': f'{sk}-{len(kept) + 1}', 'kind': x['kind'], 'this_source': x['this_source'], 'basis': x['basis'], 'basis_kind': x['basis_kind'],
                     'paragraph_id': pid, 'quote': x['quote'], 'paragraph': original[pid], 'support': {p: original[p] for p in sup},
                     'tier': None, 'supported': False, 'why': ''})
    return {'marker': 'AI_INTERPRETATION', 'origin': 'GENERATED', 'key': inp['key'], 'title': inp['title'], 'revision': rev, 'model': model,
            'generated_at': st.stamp(), 'day': day, 'published_at': ((item.get('source') or {}).get('published_at') or ''),
            'checked': not kept, 'points': kept, 'quote_dropped': dropped,
            'none_reason': (o or {}).get('none_reason') or ('' if kept else '（模型未返回这一篇）' if o is None else '')}


def _apply_check(cards, sids, out):
    by = {it['sid']: it for it in out.get('items', [])}
    for sid, (card, x) in sids.items():
        v = by.get(sid)
        if v: x.update(tier=v['tier'], supported=bool(v['supported']), why=v['why'])
        else: x.update(tier='不要', supported=False, why='（核验未返回这一条）')
    for c in cards: c['checked'] = True


def generate(root, keys, source='refresh:cards', model=None, call=None, loader=None, cap=None, min_chars=MIN_CHARS, group=GROUP, day=None, *, input_limit=None, max_articles=None, effort=None):
    """Cards for the given item keys. Never raises for model failures: returns {done, skipped, pending, reason} where
    done = keys with a finished card, skipped = [{key, why}], pending = keys left for a later refresh (cap, or a failed call; nothing is retried).
    Keys that already have a card of the same revision are skipped; a card whose check did not finish is re-checked (check call only)."""
    from model_routes import CONTRACT

    model = model or st.stage_model(root, 'cards')
    test_call = call is not None and call is not st.default_call
    if call is None:
        from functools import partial
        call = st.default_call if effort is None else partial(st.default_call, effort=effort)
    loader = loader or st.load_item
    day = day or st.today()
    status = {'done': [], 'skipped': [], 'pending': [], 'reason': ''}
    keys = list(dict.fromkeys(keys))
    if not st.settings(root)['cards_enabled']:
        status['reason'] = 'disabled'; return status
    import reading_record_live as L
    retracted = __import__('source_retraction').keys(root)
    todo, unchecked = [], []
    original_paragraphs, sent_paragraphs = {}, {}
    for k in keys:
        if k in retracted:
            status['skipped'].append({'key': k, 'why': 'retracted'})
            continue
        try:
            item = loader(root, k)
            inp = L.build_input(item)
        except Exception as ex:
            status['skipped'].append({'key': k, 'why': str(ex)[:80]}); continue
        have = st.read_json(card_path(root, k))
        rev = revision_of(inp)
        if have and have.get('revision') in (None, rev):
            if have.get('checked', True): status['skipped'].append({'key': k, 'why': 'exists'}); continue
            unchecked.append(k); continue
        chars = sum(len(t) for t in inp['paragraphs'].values())
        if chars < min_chars: status['skipped'].append({'key': k, 'why': f'正文 {chars} 字'}); continue
        if max_articles is not None and len(todo) >= max_articles:
            status['skipped'].append({'key': k, 'why': 'article_limit'}); continue
        if input_limit is not None:
            from insight_runtime import bounded_paragraphs
            sampled = bounded_paragraphs([{'id': p, 'text': t} for p, t in inp['paragraphs'].items()], input_limit)
            original_paragraphs[k] = inp['paragraphs']
            sent_paragraphs[k] = {p['id']: p['text'] for p in sampled}
            inp = {**inp, 'paragraphs': sent_paragraphs[k]}
        # The per-document guard applies to the rendered card input, not unsent source text.
        if ad.estimate(PROMPT.format(limit=MAX_QUOTE, docs=_doc('D1', inp))) > MAX_DOC_EST:
            status['skipped'].append({'key': k, 'why': '制卡输入过长'}); continue
        todo.append((k, inp, item, rev))

    def send(step, prompt, schema, reserve=0):
        if st.over_cap(root, ad.estimate(prompt), reserve, cap): status['reason'] = 'cap'; return None
        try: return call(root, source, step, prompt, schema, model=model)
        except Exception as ex: status['reason'] = 'model_error: ' + str(ex)[:120]; return None

    def finish(cards_with_points):
        """One check call over the points of a set of cards; the cards were already written unchecked."""
        sids, evidence = {}, []
        for i, card in enumerate(cards_with_points, 1):
            for j, x in enumerate(card['points'], 1):
                sid = f'S{i}-{j}'
                sids[sid] = (card, x)
                sent = sent_paragraphs.get(card['key'])
                if sent is not None:
                    # Check the model's sampled evidence, retaining full source paragraphs for attach.
                    x = {**x, 'paragraph': sent[x['paragraph_id']], 'support': {p: sent[p] for p in x['support']}}
                evidence.append((sid, card, x))
        if not sids: return True
        blocks = _blocks(evidence)
        out = send('check', CHECK.format(blocks='\n\n'.join(blocks)), CHECK_SCHEMA)
        if out is None: return False
        _apply_check(cards_with_points, sids, out[0])
        for c in cards_with_points: st.write_json(card_path(root, c['key']), c)
        status['done'] += [c['key'] for c in cards_with_points]
        rebuild_index(root)
        return True

    if unchecked:
        cs = [st.read_json(card_path(root, k)) for k in unchecked]
        if not finish(cs): status['pending'] += unchecked

    for g0 in range(0, len(todo), group):
        grp = todo[g0:g0 + group]
        if status['reason']:
            status['pending'] += [k for k, *_ in grp]; continue
        inps = {f'D{i}': t for i, t in enumerate(grp, 1)}
        prompt = PROMPT.format(limit=MAX_QUOTE, docs='\n'.join(_doc(d, t[1]) for d, t in inps.items()))
        out = send('points', prompt, SCHEMA, reserve=CHECK_RESERVE)
        if out is None:
            status['pending'] += [k for k, *_ in grp]; continue
        result, used_model = out
        got = {o['doc_id']: o for o in result['docs']}
        cards = []
        for d, (k, inp, item, rev) in inps.items():
            # Preserve the stored display identity; keep the exact provider ID for diagnostic evidence.
            card = _shape(d, inp, got.get(d), 'gpt-6.2-sol' if model == 'sol61' else model, day, item, rev, original=original_paragraphs.get(k))
            card.update(contract=CONTRACT['cards'][0], model_id=used_model, model_choice=model)
            if test_call:
                card['test_fixture'] = True
            st.write_json(card_path(root, k), card)  # written unchecked first: the generation Token are never lost
            cards.append(card)
        if not finish(cards): status['pending'] += [c['key'] for c in cards if not c['checked']]
    # sources with no points (checked from the start) count as done too
    status['done'] = list(dict.fromkeys(status['done'] + [k for k, *_ in todo if k not in status['pending'] and (st.read_json(card_path(root, k)) or {}).get('checked')]))
    rebuild_index(root)
    return status


# ---------- today's 1-3 ----------

def _desc(s): return [-ord(c) for c in (s or '')]


def pick(rows, day, shown_before):
    """Pure ranking. rows = cards-index rows. Window: card day within the last 3 days (day-2..day), never shown on an earlier day, one point
    per source. Order: tier (有意思 first), refresh-generated before research imports, people/incentive first, newest (day, published, generated), then key/sid so ties never flip.
    Show up to 3 有意思; a day with none shows nothing. 不要 (and the retired middle tier) never shown."""
    d = date.fromisoformat(day)
    lo = (d - timedelta(days=2)).isoformat()
    cand = [r for r in rows if r['tier'] == '有意思' and lo <= (r.get('day') or '') <= day and r['sid'] not in shown_before]
    # Cards generated by a refresh come before research imports of the same tier: the band is about today's reading, imports only fill gaps.
    cand.sort(key=lambda r: (0 if r['tier'] == '有意思' else 1, 0 if r.get('origin') == 'GENERATED' else 1, 0 if r['people'] else 1,
                             _desc(r.get('day')), _desc(r.get('published_at')), _desc(r.get('at')), r['key'], r['sid']))
    seen, ordered = set(), []
    for r in cand:
        if r['key'] in seen: continue
        seen.add(r['key']); ordered.append(r)
    return ordered[:3]


def _card_view(root, row):
    card = cards_for(root, row['key'], visible_only=False)
    p = next((x for x in (card or {}).get('points', []) if x['sid'] == row['sid']), None)
    if not p: return None
    return {'key': card['key'], 'sid': p['sid'], 'title': card['title'], 'kind': p['kind'], 'this_source': p['this_source'], 'basis': p['basis'], 'basis_kind': p['basis_kind'],
            'quote': p['quote'], 'paragraph_id': p['paragraph_id'], 'tier': p['tier'], 'people': row.get('people', False), 'day': card.get('day'), 'origin': card.get('origin'),
            'marker': 'AI_INTERPRETATION'}


def today_cards(root, day=None, persist=True):
    """The day's 1-3 cards (0 Token). Once a non-empty set exists for the day it is frozen in youdianyisi/today/<day>.json, so reloads and later
    refreshes never reshuffle it; an empty day is recomputed (cards may still arrive). Returns display-ready dicts."""
    day = day or st.today()
    f = st.path(root, 'today', day + '.json')
    saved = st.read_json(f)
    if saved and saved.get('chosen'):
        out = [_card_view(root, {**r, 'people': r.get('people', False)}) for r in saved['chosen']]
        return [c for c in out if c]
    shown = set()
    d = st.path(root, 'today')
    for g in sorted(d.glob('*.json')) if d.is_dir() else []:
        if g.stem < day: shown |= {r['sid'] for r in (st.read_json(g, {}) or {}).get('chosen', [])}
    index = st.read_json(index_path(root))
    if index is None: index = rebuild_index(root, persist=persist)
    chosen = pick(index, day, shown)
    # Freeze only once the set holds a card generated by a refresh: research imports alone are recomputed, so the first real refresh of the day can still replace them.
    if chosen and persist and any(r.get('origin') == 'GENERATED' for r in chosen): st.write_json(f, {'day': day, 'chosen': [{'key': r['key'], 'sid': r['sid'], 'people': r['people']} for r in chosen], 'decided_at': st.stamp()})
    return [c for c in (_card_view(root, r) for r in chosen) if c]
