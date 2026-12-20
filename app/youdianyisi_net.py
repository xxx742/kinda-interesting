"""有点意思 Y3 连上: the mechanism question net.

attach(): one ATTACH call (docs/nov30/mechanism.py M2 prompt + N2's taste paragraph, schema unchanged) assigns today's new card points to existing
mechanisms or proposes a new one; then ONE separate CHECK call (docs/nov30/n2.py CHECK, schema unchanged) sees every proposed membership with its quote
paragraph AND support paragraphs. Only 作者证明 / 作者解释 members are added. Qualification is n3.net_report's rule: the mechanism is specific and its
verified members span >= 3 sources and >= 2 domains (12-10, user: was 3 domains, which made every new question recruit a far-domain filler). A new mechanism is added only if it qualifies. Everything is AI_INTERPRETATION.
net_view(): what the 问题 page needs; opening it never calls a model.

net.json: {marker, version, updated_at, mechanisms:[...], pool_pids:{pid:{key, sid, member, title, text, basis, quote, domain, origin, [paragraph, support]}}}.
pool_pids lists every point the net has seen (members and pending ones), so a point is offered to attach once; entries without a card sid keep their
paragraphs inline.
"""
import json
import re
from datetime import date, timedelta

import atlas_demo as ad
import youdianyisi_store as st
import youdianyisi_cards as cards
from net_works import identities
from net_opportunities import declined

MAX_NEW, MAX_PENDING, CHECK_RESERVE = 40, 120, 20000
# 12-10 E5 (user approved D3): an old pool point may be put into an existing question too, at most MAX_TRIES runs; after that it is no longer offered.
MAX_TRIES = 3
ATTACH_RULE = '12-11-subject-people'
GRADES = ('作者证明', '作者解释')
MIN_DOMAINS = 2  # 12-10 (user): was 3
FIT_RULE = '12-11-fit-subject'  # members need fits=true from the check, not only source support
NEW_DAYS = 7

RULES = """规则：
- 机制要在“跨领域”的层面说：写成一句普通读者读得懂的白话，不出现行业术语，不压缩成名词短语。
- 只有真的是同一个因果结构才归在一起，不要因为用词相近或话题相同就归。只在同一个行业里成立的，不算跨领域机制。
- 一个机制至少要有 3 个点，来自至少 3 篇不同的文章、至少 2 个不同领域；凑不够就不要成立。不要为了凑够篇数或领域去找远处的点：每个点都必须体现这个机制本身。
- 不要空泛的机制（例如“任何事都有代价”）：必须说清它让人预期会看到什么（predicts），以及成员之间结果不同取决于什么条件（distinguishing）。
- 每个成员写明它在这一篇里的角色：例证（机制在这里成立）/ 限定（这里补充了一个成立条件）/ 反例（这里机制没有出现或被抵消），以及这一篇里的具体条件（condition，一句）。
- 主体限制：一个点要成为机制的成员、或参与成立新机制，它的机制里起作用的主体必须是人、组织或制度。机制只是物理、化学、生物、工程或材料现象（例如配料、水质、机器、材料）的点，即使能类比或抽象成别的道理，也不挂、不立问题；例如“换更纯的水改变了甜品口感”，即使能抽象成“更好的投入品未必让整体更好”，也不算。
- 一个点最多进 2 个机制；大部分点不进任何机制也正常，宁缺毋滥。
- question：由这个机制长出的、值得一个做人文、社会、经济与组织研究的人去想的问题（一句问句）。
- short_name：这个问题的短名，4 到 10 个汉字，用普通的词，不要标点和字母，不是把 question 截一段；风格像“增长的隐藏成本”“生活约束被误读”“制度靠谁来解释”“证明奖励表演”，彼此不能重名。"""
# 12-10 (user): “常识” removed; verified research/dec10-changshi (15/16 flipped, 98% stable; adopted by user despite missing 2 pre-registered criteria by one point)
TASTE = """读者做人文、社会、经济、战略与组织研究，不是工程师。他最看重关于人、关系、激励的机制：表面的东西底下其实是另一套结构，而且能带到这一行之外去想（例如：“可能是 AI”让人能否认真证据；成功换来的自由要靠一直赢下去；看似满场的生意靠少数人补贴；机构扩张把风险留给别人承担）。优先找关于人、关系、激励的机制；经营类机制只要说清了结构或条件、能带到别的行业去想，也可以列；只有结论没有机制的不列。不要为了迎合偏好而硬凑。
"""
ATTACH = """这是一张按“跨领域机制”长出来的问题网。下面依次是：已有的机制（含已有成员）、还没归入任何机制的旧点（待定池），以及这一批新精选里找出的新点。

""" + TASTE + """
请：
1. 给每个新点，以及你归入已有机制的待定池旧点，标出它的案例所在的领域（domain，2 到 6 个字）；
2. 把新点和待定池里的旧点归入已有机制（assignments：mid、pid、角色、条件）——只有真的是同一个因果结构才归，每个点最多归入一个已有机制；旧点归不进去就留在池里，不要为了清空池子而硬归；
3. 用新点与待定池中的点，成立新的机制（new_mechanisms，mid 用 N1、N2……；成员可以同时包含新点和待定池中的点）。

""" + RULES + """

# 已有机制
{mechs}

# 待定池（旧点）
{pending}

# 新点
{new}
"""
MEMBER = {'type': 'object', 'additionalProperties': False, 'required': ['pid', 'role', 'condition'], 'properties': {
    'pid': {'type': 'string'}, 'role': {'type': 'string', 'enum': ['例证', '限定', '反例']}, 'condition': {'type': 'string'}}}
MECH = {'type': 'object', 'additionalProperties': False, 'required': ['mid', 'sentence', 'question', 'short_name', 'predicts', 'distinguishing', 'members'], 'properties': {
    'mid': {'type': 'string'}, 'sentence': {'type': 'string'}, 'question': {'type': 'string'}, 'short_name': {'type': 'string'}, 'predicts': {'type': 'string'}, 'distinguishing': {'type': 'string'},
    'members': {'type': 'array', 'items': MEMBER}}}
DOMAINS = {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['pid', 'domain'], 'properties': {'pid': {'type': 'string'}, 'domain': {'type': 'string'}}}}
ASSIGN = {'type': 'object', 'additionalProperties': False, 'required': ['mid', 'pid', 'role', 'condition'], 'properties': {
    'mid': {'type': 'string'}, 'pid': {'type': 'string'}, 'role': {'type': 'string', 'enum': ['例证', '限定', '反例']}, 'condition': {'type': 'string'}}}
ATTACH_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['domains', 'assignments', 'new_mechanisms'], 'properties': {
    'domains': DOMAINS, 'assignments': {'type': 'array', 'items': ASSIGN}, 'new_mechanisms': {'type': 'array', 'items': MECH}}}

TYPES5 = ['人与关系', '组织与制度', '市场与竞争', '技术与能力', '认知与判断']  # 12-10 (user): the one theme scheme shown in the UI (12-04 integrate's five types)

CHECK = """下面是一张问题网里的“跨领域机制”和它们的成员。每个成员附有这一点的白话描述、一句逐字原文，以及原文所在的整段。这些都是 AI 的解读，读者不会核对，准确性由你负责。

请判断：
- 每个机制：specific——是否说出了具体、可预期的东西，而不是空泛的道理（如“任何事都有代价”）；kind——人与激励（关于人、关系、身份、激励、权力与风险分配）/ 经营与经济（成本、产能、需求、规模等算账逻辑）/ 其他；type——这个问题的主题，只能从这 5 类里选一个：人与关系、组织与制度、市场与竞争、技术与能力、认知与判断。
- 每个成员：support——
  · 作者证明：原文给出了数据、案例或细节，直接支撑这一点是这个机制的一个实例；
  · 作者解释：原文明确提出或论证了这种解释，但没有证明完整的因果链（例如受访者或作者的判断、基于案例的推论）；这在社会类内容里很常见，可以算，但要如实标出；
  · 不成立：不是同一个因果结构、只是话题相近、牵强类比，或把作者没说的推论说成作者的。
- 每个成员：fits——这一点是否体现了这个机制的核心结构，也就是“问题”问的那件事本身（true / false）。原文支持这一点本身还不够：如果这一点只沾到机制的一个词或一半（例如只说“参与能培养人”，没有“成本在这里、收益在别处”），或者你在 why 里需要写“未涉及……”“没有说明……”机制的核心，就是 false。拿不准时填 false。
- 每个成员：主体——这一点的机制里起作用的主体必须是人、组织或制度。机制只是物理、化学、生物、工程或材料现象（例如配料、水质、机器、材料）的点，即使能类比或抽象成这个机制，也一律 support 填不成立、fits 填 false；例如“换更纯的水改变了甜品口感”，即使能抽象成“更好的投入品未必让整体更好”，也不挂。
why 一句话。

{blocks}
"""
CHECK_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['mechanisms', 'members'], 'properties': {
    'mechanisms': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['mid', 'specific', 'kind', 'type', 'why'], 'properties': {
        'mid': {'type': 'string'}, 'specific': {'type': 'boolean'}, 'kind': {'type': 'string', 'enum': ['人与激励', '经营与经济', '其他']}, 'type': {'type': 'string', 'enum': TYPES5}, 'why': {'type': 'string'}}}},
    'members': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['mid', 'pid', 'support', 'fits', 'why'], 'properties': {
        'mid': {'type': 'string'}, 'pid': {'type': 'string'}, 'support': {'type': 'string', 'enum': ['作者证明', '作者解释', '不成立']}, 'fits': {'type': 'boolean'}, 'why': {'type': 'string'}}}}}}


# ---------- storage ----------

def net_path(root): return st.path(root, 'net.json')


def load(root):
    from source_retraction import test_keys, without_sources
    net = st.read_json(net_path(root)) or {'marker': 'AI_INTERPRETATION', 'version': 1, 'updated_at': None, 'mechanisms': [], 'pool_pids': {}}
    hidden = test_keys(root)
    if hidden:
        from copy import deepcopy
        net = without_sources(deepcopy(net), hidden, root)
    return current_membership(net, root)


def current_membership(net, root=None):
    """Project the live edges; legacy flags are output only. Do not mutate cached storage on a read.
    An explicit rejection applies to the (point, question) pair, not the point itself.
    """
    pool = net.get('pool_pids') or {}
    # Some earlier exports mark only the edge. Save that veto through a read/project/write cycle.
    # An orphaned veto reserves its old point ID without inventing a matchable point.
    veto = {pid:set(mids) for pid,mids in (net.get('old_edge_veto') or {}).items()}
    for q in net.get('mechanisms') or []:
        for edge in q.get('members', []):
            if edge.get('removed_by_user') is True: veto.setdefault(edge['pid'],set()).add(q['mid'])
    if veto:
        pool = {pid:({**v,'blocked':sorted(set(v.get('blocked') or []) | veto[pid])} if pid in veto else v)
                for pid,v in pool.items()}
        net = {**net, 'old_edge_veto':{pid:sorted(mids) for pid,mids in veto.items()}}
    active, questions = set(), []
    for m in net.get('mechanisms') or []:
        members, seen = [], set()
        for edge in m.get('members', []):
            pid = edge['pid']
            if pid in seen or m['mid'] in veto.get(pid, ()) or m['mid'] in (pool.get(pid, {}).get('blocked') or []):
                continue
            seen.add(pid)
            members.append(edge)
        active.update(x['pid'] for x in members)
        q = {**m, 'members': members}
        questions.append({**q, 'qualified': qualify(q, root)})
    return {**net, 'mechanisms': questions, 'pool_pids': {pid: {**v, 'member': pid in active} for pid, v in pool.items()}}


def qualify(m, root=None):
    """n3.net_report's rule over the (already verified) members."""
    return bool(m.get('specific')) and len(identities(root, (x['key'] for x in m['members']))) >= 3 and len({x.get('domain') for x in m['members']} - {None, '', '?'}) >= MIN_DOMAINS


def retry_state(entry):
    """Only meaningful for a loose pool point; this is eligibility, not a promise of selection."""
    if entry.get('retired'): return 'retired'
    if (entry.get('tries') or 0) >= MAX_TRIES: return 'exhausted'
    return 'eligible'


def _pid_no(pid):
    try: return int(pid[1:])
    except ValueError: return 0


def _point(root, entry):
    """Full text of a pool point: from its card when it has a sid, else the inline copy."""
    if entry.get('sid'):
        c = st.read_json(cards.card_path(root, entry['key']))
        p = next((x for x in (c or {}).get('points', []) if x['sid'] == entry['sid']), None)
        if p: return {'text': p['this_source'], 'basis': p['basis'], 'quote': p['quote'], 'paragraph': p['paragraph'], 'support': p.get('support') or {}}
    return {'text': entry['text'], 'basis': entry.get('basis', ''), 'quote': entry['quote'], 'paragraph': entry.get('paragraph', entry['quote']), 'support': entry.get('support') or {}}


def _new_points(root, net, limit):
    from source_retraction import keys
    retracted = keys(root, net)
    seen = {e['sid'] for e in net['pool_pids'].values() if e.get('sid')}
    out = []
    d = st.path(root, 'cards')
    for f in sorted(d.glob('*.json')) if d.is_dir() else []:
        c = st.read_json(f)
        if not c or c['key'] in retracted: continue
        for p in c['points']:
            if p.get('supported') and cards.normal_tier(p.get('tier')) == '有意思' and p['sid'] not in seen:
                out.append((c.get('day') or '', c['key'], p['sid'], c, p))
    out.sort(key=lambda t: (t[0], t[1], t[2]))
    return out[:limit]


def _check_blocks(proposals, mechs, pool):
    bl = []
    for mid, mem in proposals.items():
        m = mechs[mid]
        lines = []
        for x in mem:
            v = pool[x['pid']]
            lines.append(f"  - [{x['pid']}] 角色：{x['role']}；条件：{x['condition']}\n    这一点：{v['text']}\n    原文：{v['quote']}\n    所在整段：{v['paragraph']}"
                         + ''.join(f"\n    支撑段：{t}" for t in v['support'].values()))
        bl.append(f"## {mid}：{m['sentence']}\n- 问题：{m['question']}\n- 预期：{m['predicts']}\n- 区分条件：{m['distinguishing']}\n- 成员：\n" + '\n'.join(lines))
    return bl


NAME_RE = re.compile(r'^[\u4e00-\u9fff]{4,10}$')


def valid_short_name(name, question, taken):
    """A short name for a new question: 4-10 Chinese characters, not a cut of the question's own text, not already used. Returns the name or None."""
    name = (name or '').strip()
    if not NAME_RE.match(name): return None
    if name in (question or '') or name in taken: return None
    return name


def _save_machine_name(root, mid, name):
    import youdianyisi_net2 as n2
    d = n2.machine_names(root); d[mid] = name
    st.write_json(st.path(root, n2.MACHINE_NAMES), d)


# 12-12/13 (user approved, plan A, tried on a clone): DeepSeek wrote no result when the old pool came with the new points (it spent the
# whole 16000-Token output on reasoning; 3 new points + 120 pool points failed, 3 new points alone worked, 30 pool points alone failed,
# 10 worked). With DeepSeek: new points in batches of ATTACH_BATCH without the pool, then one pool batch of POOL_BATCH (least-tried
# first), so the old pool still gets its tries, over more Updates. Other models keep the single call.
ATTACH_BATCH, POOL_BATCH = 3, 10
def mechanism_listing(mechanisms, listing='full', root=None):
    if listing not in ('full', 'short', 'name-one'):
        raise ValueError('Unknown mechanism listing')
    names = {}
    if listing == 'name-one' and root is not None:
        from youdianyisi_net2 import short_names
        names = short_names(root)
    lines = []
    for m in mechanisms:
        if listing == 'name-one':
            name = names.get(m['mid']) or m.get('short_name') or m['sentence']
            header = f"## {m['mid']}：{name}\n  成员："
            members = m['members'][:1]
        else:
            header = f"## {m['mid']}：{m['sentence']}\n  问题：{m['question']}\n  区分条件：{m['distinguishing']}\n  成员："
            members = m['members']
        limit = 40 if listing == 'full' else 24
        lines.append(header + '；'.join(f"[{x['pid']}]{x['text'][:limit]}（{x['domain']}）" for x in members))
    return '\n'.join(lines)


def attach_batched(root, model=None, call=None, source='refresh:attach', day=None, cap=None, *, listing='full', effort=None):
    model = model or st.stage_model(root, 'attach')
    kw = dict(model=model, call=call, source=source, day=day, cap=cap, listing=listing, effort=effort)
    if model not in ('deepseek', 'api'): return attach(root, **kw)
    res = None
    def merge(a):
        nonlocal res
        if res is None: res = {**a, 'added': list(a['added']), 'new_mechanisms': list(a['new_mechanisms']), 'rejected': list(a['rejected']), 'batches': 0}
        else:
            for k in ('new_points', 'new_articles'): res[k] = res.get(k, 0) + a.get(k, 0)
            for k in ('added', 'new_mechanisms', 'rejected'): res[k] += a[k]
            if a['status'] in ('FAILED', 'PENDING'): res.update(status=a['status'], reason=a['reason'])
            elif a['status'] == 'DONE' and res['status'] == 'SKIPPED': res.update(status='DONE', reason='')
        if a['status'] != 'SKIPPED': res['batches'] += 1
    for _ in range(MAX_NEW // ATTACH_BATCH + 1):
        a = attach(root, max_points=ATTACH_BATCH, offer_pool=False, **kw)
        merge(a)
        if a['status'] != 'DONE': break
    if res['status'] in ('DONE', 'SKIPPED'): merge(attach(root, pool_only=True, pool_limit=POOL_BATCH, **kw))
    return res


def attach(root, model=None, call=None, source='refresh:attach', day=None, cap=None, max_points=MAX_NEW, offer_pool=True, pool_limit=MAX_PENDING, pool_only=False, *, listing='full', effort=None):
    """Daily attach. Never raises for model failures; returns {status, reason, new_points, added, new_mechanisms, rejected}.
    status: DONE | SKIPPED (disabled / nothing new) | PENDING (cap) | FAILED (model error; nothing changed, nothing retried)."""
    model = model or st.stage_model(root, 'attach')
    test_call = call is not None and call is not st.default_call
    if call is None:
        from functools import partial
        call = st.default_call if effort is None else partial(st.default_call, effort=effort)
    day = day or st.today()
    res = {'status': 'DONE', 'reason': '', 'new_points': 0, 'added': [], 'new_mechanisms': [], 'rejected': []}
    if not st.settings(root)['attach_enabled']: return {**res, 'status': 'SKIPPED', 'reason': 'disabled'}
    net = load(root)
    new = _new_points(root, net, max_points)
    if pool_only: new = []
    elif not new: return {**res, 'status': 'SKIPPED', 'reason': 'no_new_points'}
    reserved = (_pid_no(pid) for row in net.get('source_retractions', {}).values() for pid in row.get('pids', []))
    nxt = max([0, *map(_pid_no, net['pool_pids']), *map(_pid_no,net.get('old_edge_veto',{})), *reserved])
    newpool = {}
    for _, key, sid, c, p in new:
        nxt += 1
        newpool[f'P{nxt:03d}'] = {'key': key, 'sid': sid, 'member': False, 'title': c['title'], 'text': p['this_source'], 'basis': p['basis'], 'quote': p['quote'],
                                  'domain': None, 'origin': 'GENERATED', 'day': c.get('day')}
    res['new_points'] = len(newpool)
    res['new_articles'] = len(identities(root, (e['key'] for e in newpool.values())))
    pool = {**net['pool_pids'], **newpool}
    import youdianyisi_net2 as n2
    tiers = n2._tiers(root)
    # E5: pool points still shown as 有意思 (a point whose card tier is now hidden is not offered), not retired, tried fewer than MAX_TRIES times
    pending = [(pid, e) for pid, e in net['pool_pids'].items() if not e.get('member') and retry_state(e) == 'eligible'
               and (not e.get('sid') or tiers.get(e['sid'], '有意思') == '有意思')]
    # Silence no longer consumes tries. Rotate previously offered points separately or the same
    # zero-try tail can monopolise the capped pool forever. Among unseen equals preserve newest first.
    indexed = sorted(enumerate(pending), key=lambda x: (x[1][1].get('last_offer_seq', 0),
                     x[1][1].get('tries', 0) if pool_limit < MAX_PENDING else 0, -x[0]))[:pool_limit]
    pending = [row for _, row in sorted(indexed)]  # preserve narrative order within full batches
    if not offer_pool: pending = []
    if pool_only and not pending: return {**res, 'status': 'SKIPPED', 'reason': 'no_pool_points'}  # later DeepSeek batches: the old pool was offered once already this run (silent points are not charged)
    pend_ids = {pid for pid, _ in pending}
    mechs = {m['mid']: m for m in net['mechanisms']}
    dom = {pid: e.get('domain') or '?' for pid, e in pool.items()}
    mtext = mechanism_listing(net['mechanisms'], listing, root)
    prompt = ATTACH.format(mechs=mtext or '（暂无）', pending='\n'.join(f"[{pid}]《{e['title'][:24]}》{e['text']}" for pid, e in pending) or '（空）',
                           new='\n'.join(f"[{pid}]《{e['title'][:24]}》{e['text']}\n  依据：{e['basis']}" for pid, e in newpool.items()) or '（空）')
    if st.over_cap(root, ad.estimate(prompt), CHECK_RESERVE, cap): return {**res, 'status': 'PENDING', 'reason': 'cap'}
    try: out, used_model = call(root, source, 'attach', prompt, ATTACH_SCHEMA, model=model)
    except Exception as ex: return {**res, 'status': 'FAILED', 'reason': 'model_error: ' + str(ex)[:120]}

    # ---- validate the proposal (unknown ids dropped, one assignment per point) ----
    for x in out.get('domains', []):
        if x['pid'] in newpool or (x['pid'] in pend_ids and dom.get(x['pid']) in (None, '?')): dom[x['pid']] = x['domain']
    props, taken = {}, set()
    for a in out.get('assignments', []):
        if a['mid'] in mechs and (a['pid'] in newpool or a['pid'] in pend_ids) and a['pid'] not in taken:
            taken.add(a['pid']); props.setdefault(a['mid'], []).append({'pid': a['pid'], 'role': a['role'], 'condition': a['condition']})
    cand = {}
    for m in out.get('new_mechanisms', []):
        mem = [x for x in m['members'] if (x['pid'] in newpool or x['pid'] in pend_ids) and x['pid'] not in taken]
        if mem and m['mid'] not in mechs: cand[m['mid']] = {**m, 'members': mem}
    allm = {**mechs, **cand}
    proposals = {**props, **{mid: m['members'] for mid, m in cand.items()}}
    audit = {'marker': 'AI_INTERPRETATION', 'rule': ATTACH_RULE, 'fit_rule': FIT_RULE, 'offered_pool': sorted(pend_ids), 'day': day, 'model': used_model, 'model_choice': model, 'at': st.stamp(), 'new_points': {pid: {k: e[k] for k in ('key', 'sid', 'title', 'text')} for pid, e in newpool.items()},
             'domains': {pid: dom[pid] for pid in newpool}, 'proposals': proposals, 'new_mechanism_proposals': cand, 'check': None}
    verdict, specific = {}, {}
    if proposals:
        full = {pid: {**pool[pid], **_point(root, pool[pid])} for mem in proposals.values() for pid in (x['pid'] for x in mem)}
        prompt2 = CHECK.format(blocks='\n\n'.join(_check_blocks(proposals, allm, full)))
        if st.over_cap(root, ad.estimate(prompt2), 0, cap):
            audit['check'] = 'cap'; _write_audit(root, day, audit); return {**res, 'status': 'PENDING', 'reason': 'cap_after_attach'}
        try: ck, _ = call(root, source, 'check', prompt2, CHECK_SCHEMA, model=model)
        except Exception as ex:
            audit['check'] = 'model_error'; _write_audit(root, day, audit); return {**res, 'status': 'FAILED', 'reason': 'check model_error: ' + str(ex)[:120]}
        audit['check'] = ck
        verdict = {(x['mid'], x['pid']): x for x in ck['members']}
        specific = {x['mid']: x for x in ck['mechanisms']}

    # ---- apply: only 作者证明 / 作者解释, new mechanisms only if they qualify ----
    def member(pid, x, grade):
        e = pool[pid]
        return {'pid': pid, 'key': e['key'], 'title': e['title'], 'domain': dom[pid], 'role': x['role'], 'condition': x['condition'], 'text': e['text'],
                'quote': e['quote'], 'support_grade': grade, 'added_at': day, 'origin': 'GENERATED'}
    for mid, mem in proposals.items():
        ok = []
        for x in mem:
            v = verdict.get((mid, x['pid']), {})
            if mid in (pool[x['pid']].get('blocked') or []):  # 12-10: a pair the user removed is never re-added
                res['rejected'].append({'mid': mid, 'pid': x['pid'], 'why': '用户拿掉过这条连接'}); continue
            if v.get('support') in GRADES and v.get('fits') is True: ok.append(member(x['pid'], x, v['support']))
            else: res['rejected'].append({'mid': mid, 'pid': x['pid'], 'why': v.get('why', '（核验未返回）') if v.get('fits') is not False else '不切题：' + v.get('why', '')})
        if mid in mechs:
            mechs[mid]['members'] += ok
            mechs[mid]['qualified'] = qualify(mechs[mid], root)
            if not mechs[mid].get('type') and specific.get(mid, {}).get('type') in TYPES5: mechs[mid]['type'] = specific[mid]['type']
            res['added'] += [{'mid': mid, 'pid': x['pid']} for x in ok]
            for x in ok: pool[x['pid']]['member'] = True
        else:
            sp = specific.get(mid, {})
            m = {'mid': '', 'sentence': cand[mid]['sentence'], 'question': cand[mid]['question'], 'predicts': cand[mid]['predicts'], 'distinguishing': cand[mid]['distinguishing'],
                 'kind': sp.get('kind') or '其他', 'specific': bool(sp.get('specific')), 'members': ok, 'origin': 'GENERATED'}
            if sp.get('type') in TYPES5: m['type'] = sp['type']
            if qualify(m, root):
                m['mid'] = f"M{max([int(k[1:]) for k in mechs if k[1:].isdigit()] or [0]) + 1:02d}"
                m['qualified'] = True; mechs[m['mid']] = m
                import youdianyisi_net2 as n2
                name = valid_short_name(cand[mid].get('short_name'), m['question'], set(n2.short_names(root).values()))
                if name: _save_machine_name(root, m['mid'], name); m['short_name'] = name
                else: res.setdefault('short_name_rejected', []).append({'mid': m['mid'], 'name': (cand[mid].get('short_name') or '')[:20]})
                res['new_mechanisms'].append(m['mid']); res['added'] += [{'mid': m['mid'], 'pid': x['pid']} for x in ok]
                for x in ok: pool[x['pid']]['member'] = True
            else: res['rejected'].append({'mid': mid, 'pid': None, 'why': '新机制未通过资格（具体、≥3 篇、≥2 个领域）'})
    for pid, e in newpool.items():
        e['domain'] = dom[pid]
    rejected_points = declined({**audit, 'result': res})
    for pid in rejected_points:
        if not pool[pid].get('member') and not pool[pid].get('retired'):
            pool[pid]['tries'] = pool[pid].get('tries', 0) + 1
    audit['opportunity_policy'] = 'explicit-rejection-v1'
    audit['charged_points'] = sorted(pid for pid in rejected_points if not pool[pid].get('member') and not pool[pid].get('retired'))
    if pend_ids:
        seq = net.get('pool_offer_seq', 0) + 1
        net['pool_offer_seq'] = seq
        for pid in pend_ids: pool[pid]['last_offer_seq'] = seq
    for pid in pend_ids:
        if pool[pid].get('member') and dom.get(pid) not in (None, '?'):
            pool[pid]['domain'] = pool[pid].get('domain') or dom[pid]
    net['mechanisms'] = list(mechs.values())
    net['pool_pids'] = pool
    net['updated_at'] = st.stamp()
    st.write_json(net_path(root), net)
    audit['result'] = res
    if test_call:
        audit['test_fixture'] = True
    _write_audit(root, day, audit)
    cards.rebuild_index(root)  # the people flag follows the net
    return res


def _write_audit(root, day, audit):
    f = st.path(root, 'attach', day + '.json'); n = 1
    while f.exists(): n += 1; f = st.path(root, 'attach', f'{day}-{n}.json')
    st.write_json(f, audit)


# ---------- the 问题 page ----------

def net_view(root, today=None):
    """Data for the 问题 page (0 Token). Qualified mechanisms first (人与激励 first, then by verified member count), the rest under 'growing'.
    A member is new when it was added by attach (not imported) within the last 7 days."""
    today = today or st.today()
    lo = (date.fromisoformat(today) - timedelta(days=NEW_DAYS - 1)).isoformat()
    net = load(root)
    views = []
    for m in net['mechanisms']:
        groups = {}
        new_n = 0
        for x in m['members']:
            is_new = x.get('origin') != 'RESEARCH_IMPORT' and bool(x.get('added_at')) and lo <= x['added_at'][:10] <= today
            new_n += is_new
            groups.setdefault(x['domain'] or '?', []).append({**x, 'is_new': is_new})
        views.append({'mid': m['mid'], 'sentence': m['sentence'], 'question': m['question'], 'predicts': m['predicts'], 'distinguishing': m['distinguishing'],
                      'kind': m['kind'], 'type': m.get('type') or '', 'specific': m['specific'], 'qualified': bool(m.get('qualified')), 'n_members': len(m['members']),
                      'n_sources': len(identities(root, (x['key'] for x in m['members']))), 'new_week': new_n, 'marker': 'AI_INTERPRETATION',
                      'domains': [{'domain': d, 'members': sorted(g, key=lambda x: (not x['is_new'], x['title'], x['pid']))} for d, g in sorted(groups.items(), key=lambda kv: (-len(kv[1]), kv[0]))]})
    order = lambda v: (v['kind'] != '人与激励', -v['n_members'], v['mid'])
    qualified = sorted((v for v in views if v['qualified']), key=order)
    growing = sorted((v for v in views if not v['qualified']), key=order)
    return {'updated_at': net.get('updated_at'), 'qualified': qualified, 'growing': growing,
            'counts': {'mechanisms': len(views), 'qualified': len(qualified), 'people': sum(v['kind'] == '人与激励' for v in qualified),
                       'sources': len(identities(root, (x['key'] for m in net['mechanisms'] for x in m['members']))), 'members': sum(v['n_members'] for v in views),
                       'new_week': sum(v['new_week'] for v in views)}}
