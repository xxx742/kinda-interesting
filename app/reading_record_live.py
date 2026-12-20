"""Reading record v3 for a live library item (R1c, 2026-11-16): the one-click version of the v3 trial contract.

The reader clicks 生成阅读记录; one call writes the argument reconstruction, the question layer and the 解法卡 (solutions; v3.3, replaces 思考路径, 怎么办 and methods), with the same
prompt, schema, verbatim-quote and section-reference rules as reading_record.py (trial). Paragraph ids are built exactly as
for the 11-15 atlas inputs (mechanism_graph.paragraphs: articles = non-empty lines, episodes = the product's spoken
paragraphs over an adopted transcript, numbered P001...). An episode may also give, per question, a sentence copied from the
publisher's show notes (shownotes_quote); it is kept only when it occurs verbatim there, never approximated.

Limits per click: estimated input <= 60000 Token, no retry. v3.5 (S1, 2026-11-29): the per-click merge check is gone; the question layer is
tied together by standing questions instead (private-data/reading-records/_standing.json, see "standing questions" below): record, then
verify (sol61 re-reads every reused question against the quoted paragraph), the self-revision, then compare (0-2 calls, sol61). R1k (2026-11-21): the R1j increment check that deleted
cards after the fact is gone — it judged cards without their overturned premise and removed 7 of 8. K5 (2026-11-26): between the
two, one self-revision call (always the Sol choice, 6.2 since 12-11, whose revision proved stricter than Luna's in R1l) sees only the draft cards and the
record's verbatim inventory, never the source, and keeps, rewrites or drops each card against rr.RUBRIC; a failed revision keeps the draft. Every call goes to the unified ledger
private-data/model-usage.jsonl as call 'reading-record-v3'. Output: private-data/reading-records/<safe key>.json, marked
AI_INTERPRETATION. The 11-15 atlas and the v3 trial stay untouched; served views are built on read (augment / view).
"""
import copy, hashlib, json, os, re, sqlite3, threading, time
from pathlib import Path

import atlas_demo as ad
import reading_record as rr
from candidate_provider import OutputLength

HTTP_MODELS = ('deepseek', 'api')
DEEP_SOURCE = 'dutou:deep'
MAIN_CONTRACT = {'record': 'reading-record-v3.5', 'v5-main': 'podcast-v5', 'book-v1-main': 'book-chapter-v1'}

VERSION = 'reading-record-v3'  # the ledger's call name; unchanged
RECORD_VERSION = 'reading-record-v3.5'  # S1 (2026-11-29): standing questions + verified reuse; v3-v3.4 records stay readable as they are (v3.4, K5 2026-11-26: 解法卡 written against the reader's rubric, then self-revised)
FOLDER = 'reading-records'
STRATEGY = 'reading-record-v3-click'
MAX_INPUT = 60000
NEED_TRANSCRIPT = '先处理这一集，生成转录后再生成阅读记录'
MAX_NOTES_QUOTE, MAX_NOTES_PROMPT = 400, 9000
MAX_FOCUS = 300
MAX_CANDIDATES, MAX_NEW_DOWN, MAX_COMPARE, MIN_COMPARE_SOURCES, MAX_STANCE = 20, 2, 2, 3, 420
VERIFY_MODEL = COMPARE_MODEL = 'sol61'
RUNNING, LOCK = set(), threading.Lock()


class Stale(ValueError): pass


def folder(root): return Path(root) / FOLDER


def safe_key(key): return re.sub(r'[^A-Za-z0-9._-]+', '_', key)[:60].strip('_') + '-' + hashlib.sha1(key.encode()).hexdigest()[:8]


def read_json(p, default):
    from storage.research import read
    return read(p, default, _read_json)


def _read_json(p, default):
    return json.loads(p.read_text()) if p.is_file() else default


def write_json(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    os.replace(tmp, p)
    from storage.research import sync_document
    sync_document(p)


def record_path(root, key): return folder(root) / (safe_key(key) + '.json')


def record_files(root):
    from storage.research import RECORD_PATTERN, documents

    paths = documents(root, RECORD_PATTERN)
    files = sorted(folder(root).glob('*.json')) if paths is None else paths
    return (p for p in files if not p.name.startswith('_'))


def records(root):
    """Production records by item key. Registries, history and runs are excluded."""
    out = {}
    for p in record_files(root):
        r = read_json(p, None)
        out[r['key']] = r
    return out


# ---------- input: the same paragraphs the atlas inputs used ----------

def show_notes(item):
    """The publisher's show notes, as the Reader shows them (PublisherDescription)."""
    return ((item.get('description_source') or {}).get('content', {}).get('text') or (item.get('podcast') or {}).get('description')
            or ('' if item.get('transcript') else (item.get('content') or {}).get('text', '')) or '')


def build_input(item):
    kind = item.get('kind')
    if kind == 'book': raise ValueError('书籍暂不支持一键生成阅读记录')
    episode = kind == 'episode'
    if episode and not (item.get('_transcript_status', {}).get('valid') and (item.get('transcript') or {}).get('segments')):
        raise ValueError(NEED_TRANSCRIPT)
    import mechanism_graph as mg
    rows, _ = mg.paragraphs(item)
    if not rows: raise ValueError('这份内容没有可读的正文段落；未调用模型。')
    paragraphs = {f'P{n + 1:03d}': r['text'].strip() for n, r in enumerate(rows)}
    return {'key': item['_key'], 'title': item.get('title') or item['_key'], 'kind_label': '播客' if episode else '文章',
            'quote_kind': '机器转录（未经听校）' if episode else '原文', 'paragraphs': paragraphs, 'episode': episode,
            'show_notes': show_notes(item).strip() if episode else ''}


# ---------- prompt and schema ----------

NOTES_BLOCK = """

发布方简介（节目的介绍文字，不是节目内容；每行是发布方的原话）：
{notes}

shownotes_quote：对 up 和 down 里的每个问题，如果发布方简介里有一句话直接对应这个问题，把它逐字复制出来（不改字、不拼接、不超过 {limit} 字）；简介里没有对应的句子就填空字符串。不要为了填满而选相近的句子。
"""


def schema_for(episode):
    s = copy.deepcopy(SCHEMA_V35)
    if episode:
        for role in ('up', 'down'):
            it = s['properties'][role]['items']
            it['required'] = [*it['required'], 'shownotes_quote']
            it['properties']['shownotes_quote'] = {'type': 'string'}
    return s


def registry(root, exclude_key=None):
    """Every question the library knows: the 11-15 atlas plus earlier production records (a regenerated item's own are left out)."""
    qs = dict(ad.read(root, 'questions.json', {}))
    for k, q in read_json(folder(root) / '_questions.json', {}).items():
        if q.get('first_source') is None or q.get('first_source') != exclude_key: qs[k] = q  # standing N-questions have no first source: never left out (S2 fix, 2026-11-30)
    return qs


def library_up(root):
    for p in sorted(ad.folder(root).glob('input-*.json')): return json.loads(p.read_text()).get('questions', {})
    return {}


def titles(root, exclude_key=None):
    t = {l['slug']: l['title'] for l in ad.ladders(root).values()}
    t.update({k: r['title'] for k, r in records(root).items() if k != exclude_key})
    return t


# ---------- S1 (2026-11-29): standing questions ----------

STANDING_FILE = '_standing.json'
DEFAULT_ANCHORS = ['Q5', 'Q6']
DEFAULT_STANDING = [  # approved defaults; N1 / N2 are the G3 / G2 wordings, written into _questions.json by seed_standing
    {'id': 'R88b0a2', 'text': 'AI 生成得更多，能否变成完整工作交付得更快、更便宜，取决于什么？', 'members': []},
    {'id': 'N1', 'text': '企业减少岗位，主要是AI接手了工作，还是企业在压缩原有业务和用工、重新分配资金？', 'members': ['R88b0a1', 'S11']},
    {'id': 'N2', 'text': 'AI真正进入业务并发挥作用，取决于任务能力，还是还需要配套系统、流程和权责安排？', 'members': ['R01b1f2', 'R88b0a4', 'Rae0332']}]


def standing_read(root):
    return read_json(folder(root) / STANDING_FILE, {'marker': 'STANDING_QUESTIONS', 'anchors': list(DEFAULT_ANCHORS), 'questions': []})


def owner_map(st):
    """qid -> the standing question it counts for: the standing id itself and each of its members."""
    return {m: q['id'] for q in st['questions'] for m in [q['id'], *q.get('members', [])]}


def counted(n):
    """How a node counts for a standing question: 'yes' (v3.5, verified true), 'own' (v3.5, the source wrote the question), 'legacy' (11-15 atlas
    ladders and v3-v3.4 records, never verified), or None (v3.5 verified false, or not verified: never counted)."""
    v = n.get('verified')
    if v is None: return 'legacy'
    return 'own' if v.get('own') else 'yes' if v.get('answers') is True else None


def collect(rows, ids):
    """({source key: [(source, node, how)]}, keys whose answers on ids were all excluded) over (source, role, node) rows."""
    got, bad = {}, set()
    for l, role, n in rows:
        if n['qid'] not in ids: continue
        how = counted(n)
        if how: got.setdefault(l['key'], []).append((l, n, how))
        else: bad.add(l['key'])
    return got, bad - set(got)


def rows_of(root, exclude_key=None, extra=None):
    """nodes() plus, optionally, a record held in memory (not yet on disk), its qids resolved through its own merge."""
    out = nodes(root, exclude_key)
    if extra:
        alias = (extra.get('merge') or {}).get('alias', {})
        out += [(extra, role, {**n, 'qid': alias.get(n['qid'], n['qid'])}) for role in ('up', 'down') for n in extra[role]]
    return out


def derive_anchors(rows, st, ids):
    """The anchors (upper questions) of the sources that answer ids."""
    got, _ = collect(rows, ids)
    ups = {n['qid'] for l, role, n in rows if role == 'up' and l['key'] in got}
    return [a for a in st['anchors'] if a in ups]


def seed_standing(root):
    """Idempotent: write the approved defaults into _standing.json (anchors derived from the sources that already answer them) and
    N1 / N2 into _questions.json as sub-questions of origin STANDING, so rr.shape accepts them as refs. Nothing existing is changed."""
    st, qs, at, rows = standing_read(root), read_json(folder(root) / '_questions.json', {}), rr.now(), nodes(root)
    for d in DEFAULT_STANDING:
        if d['id'] in owner_map(st): continue
        ids = {d['id'], *d['members']}
        st['questions'].append({'id': d['id'], 'text': d['text'], 'level': 'sub', 'origin': 'APPROVED_DEFAULT', 'members': list(d['members']),
                                'anchors': derive_anchors(rows, st, ids), 'added_at': at})
        qs.setdefault(d['id'], {'id': d['id'], 'text': d['text'], 'level': 'sub', 'origin': 'STANDING', 'first_source': None})
    write_json(folder(root) / '_questions.json', qs)
    write_json(folder(root) / STANDING_FILE, st)
    return st


def candidates(root, key, qs, st):
    """Registry sub-questions that are not standing or members and have exactly one counted source (this item's own left out); newest source
    first, at most MAX_CANDIDATES. The prompt offers them for reuse; a second verified answer promotes one to standing."""
    skip, seen = owner_map(st), {}
    for l, role, n in nodes(root, key):
        q = qs.get(n['qid'])
        if q and q['level'] == 'sub' and n['qid'] not in skip and counted(n): seen.setdefault(n['qid'], {})[l['key']] = l
    one = sorted(((qid, next(iter(s.values()))) for qid, s in seen.items() if len(s) == 1), key=lambda x: x[1].get('generated_at') or '', reverse=True)
    return [{'id': qid, 'text': qs[qid]['text'], 'key': l['key'], 'title': l['title']} for qid, l in one[:MAX_CANDIDATES]]


def build_prompt():
    """rr.PROMPT with items 5 (up) and 6 (down) and the question lists replaced (reading_record.py is not edited); fails loudly if its text moved.
    12-17 (user): an article 读透 offers the 网's questions only, worded as podcast v5 does; the 11-29 standing / candidate lists are no longer offered."""
    a, b = rr.PROMPT.find('5. up：'), rr.PROMPT.find('7. 为 up 和 down')
    old_list = '地图上已有的上层问题（编号 | 问题）：\n{up_questions}\n\n地图上已有的子问题（编号 | 问题 | 最早出自哪篇）：\n{sub_questions}'
    assert 0 <= a < b and old_list in rr.PROMPT, 'reading_record.PROMPT changed: article prompt cannot be built'
    items = """5. up：0–2 个这篇内容在回答的更大问题。只能从下面“地图上已有的问题”里选：这篇内容自己给出了这个问题所问的答案（ref 填它的编号、text 照抄）。“回答”是指这篇内容自己给出了答案；只是话题或关键词相近，不算。没有合适的就让 up 为空数组，不要硬挂，也不要新写。
6. down：1–5 个这篇内容实际回答的更具体的问题。按下面的顺序找，不要为了凑数硬套：
   ① 地图上已有的问题：这篇内容确实回答了其中哪个（并且没有放进 up），就把它放进 down（ref 填它的编号、text 照抄）。“回答”是指这篇内容自己给出了这个问题所问的答案；话题重合不算。
   ② 新问题：只有 ① 没有覆盖这篇内容的重要内容时，才新写问题，最多 2 个（ref 填空字符串）。每个新问题必须是下面两种之一，kind 字段注明：
   - 决定因素：什么条件决定了结果走向这边还是那边；
   - 竞争解释：同一现象有两种以上解释，这篇内容支持哪一种、没有排除哪一种。
   不要按人群或情境做分类式切分（例如“哪些人能……哪些人不能……”“同样是……为什么……”），几个问题不能其实是同一个意思。
   只回答一个问题也可以；没有合适的，就不要硬套。复用的问题，kind 按它的性质填。
"""
    p = rr.PROMPT[:a] + items + rr.PROMPT[b:]
    return p.replace(old_list, '地图上已有的问题（编号 | 问题）：\n{net_questions}')


PROMPT = build_prompt()
SCHEMA_V35 = copy.deepcopy(rr.SCHEMA)
SCHEMA_V35['properties']['up']['minItems'] = 0  # 12-17: up only from the 网; none fits → empty
SCHEMA_V35['properties']['down']['minItems'] = 1


FOCUS_BLOCK = """

读者这次特别想弄清的问题（可选的关注点，不是对论证的要求）：{focus}
照常忠实重建原文的论证；只在原文确实讨论到它的地方，让相关的节、问题和回答把它交代清楚。原文没有涉及时，不要为了回应它而编造或硬拉关联。
"""


# ---------- B (2026-11-27): the research questions 为何推荐 tied an item to, as a hint for its reading record ----------

HINT_BLOCK = """

推荐时，这篇被关联到下列研究问题（来自推荐理由，是 AI 判断，不是原文）：
{rows}
只有原文确实在回答其中某个问题时，才把它作为 up 里的一个问题（ref 填它的编号、text 照抄）并写出这篇的回答；原文没有涉及就忽略，不要为了对上它而硬挂或改写原文的论证。
"""
RELATION = {'ADVANCES': '推进', 'CHALLENGES': '挑战', 'OPENS': '开启'}


def focus_hint(root, key, ups):
    """The focus links of the newest Focus selection that holds this item, kept only for questions the map already has as upper questions."""
    best = None
    for p in (Path(root) / 'focus-brief' / 'selections').glob('*.json'):
        sel = json.loads(p.read_text())
        for row in (sel.get('selection') or {}).get('top', []) + (sel.get('selection') or {}).get('additional', []):
            if row.get('item_key') == key and (best is None or sel.get('generated_at', '') > best[0]): best = (sel.get('generated_at', ''), row)
    if not best: return []
    out = []
    for l in best[1].get('focus_links') or []:
        if l.get('target') in ups and l['target'] not in [h['qid'] for h in out]:
            out.append({'qid': l['target'], 'relation': l.get('relation', ''), 'text': ups[l['target']]})
    return out


def clean_focus(value):
    """The optional research question as one short line; empty means the prompt is left exactly as it was."""
    return re.sub(r'\s+', ' ', value).strip()[:MAX_FOCUS] if isinstance(value, str) else ''


def model_choice(root):
    """Use the saved choice or the default for this data root."""
    import model_backend as mb, model_routes as mr
    from reader_settings import load
    try: saved = mr.canon(load(root).get('deep_model'))
    except (ValueError, OSError): saved = None
    if saved in (*mb.CLI_CHOICES, *HTTP_MODELS): return saved
    return mr.canon(mr.default('deep', root=root)) if not saved else rr.MODEL


def verification_model(root, codex_choice):
    from agy_backend import MODELS
    choice = model_choice(root)
    return choice if choice in (*MODELS, *HTTP_MODELS) else codex_choice


def net_offer(root):
    """12-17 (user): the questions an article 读透 may reuse = the 网's questions only (as podcast v5). (qs, ups): every 网 question is a valid
    up ref and a valid down ref. The 11-29 standing / candidate / library-up lists are not offered any more."""
    import podcast_reason_v4 as pr
    nq = pr.net_questions(root)
    qs = {q['mid']: {'id': q['mid'], 'text': q['question'], 'level': 'sub', 'origin': 'NET', 'first_source': None} for q in nq}
    return qs, {q['mid']: q['question'] for q in nq}, nq


def prompt_for(root, inp, focus='', hint=None):
    import podcast_reason_v4 as pr
    qs, ups, nq = net_offer(root)
    lib, cands = {}, []
    net_text = '\n'.join(f"{q['mid']} | {pr.clean(q['question'])}" for q in nq) or '（现在没有）'
    prompt = PROMPT.format(title=inp['title'], kind=inp['kind_label'], note='', rules=ad.RULES, rubric=rr.RUBRIC, net_questions=net_text,
                           quote_kind=inp['quote_kind'], paragraphs=ad.block(inp['paragraphs']))
    if inp['episode'] and inp['show_notes']:
        prompt += NOTES_BLOCK.format(notes=inp['show_notes'][:MAX_NOTES_PROMPT], limit=MAX_NOTES_QUOTE)
    if clean_focus(focus): prompt += FOCUS_BLOCK.format(focus=clean_focus(focus))
    if hint: prompt += HINT_BLOCK.format(rows='\n'.join(f"- {h['qid']}（{RELATION.get(h['relation'], h['relation'])}）：{h['text']}" for h in hint))
    return prompt, ups, qs, lib, cands


# ---------- one call inside the caps ----------

def input_estimate(prompt, *, limit=None, estimator=None):
    limit = MAX_INPUT if limit is None else limit
    est = (estimator or ad.estimate)(prompt)
    if est > limit:
        raise ValueError(f'这份内容太长：预计输入约 {est} Token，超过单次 {limit} 的上限；未调用模型。')
    return est


def image_count(root, item):
    media = item.get('_media')
    if media is not None: return len(media)
    sys_name = (item.get('source') or {}).get('system')
    if sys_name == 'WeChatRSS':
        from wechat_media import media_for
        return len(media_for(item, root))
    if sys_name == 'ArticleRSS':
        from article_rss_media import media_for as rss_media_for
        return len(rss_media_for(item, root))
    return 0


def disclose_images(record, count):
    if count:
        record['boundary'] = (record.get('boundary') or '').rstrip() + (' ' if record.get('boundary') else '') + '本次只读取了文字，未读取原文图片。'


def check_http_budget(root, est):
    from youdianyisi_store import over_cap
    if over_cap(root, est):
        raise ValueError('今日 Token 额度不足，未调用模型。')


def http_failure_message(ex):
    from candidate_provider import error_class
    return {'HTTP_401': '模型服务拒绝授权，请检查 Key。', 'HTTP_429': '模型服务暂时限流，请稍后再试。',
            'TRANSPORT_PRE_SEND': '无法连接模型服务，请检查设置。',
            'TIMEOUT_AFTER_SEND': '模型响应超时，请查看运行记录。'}.get(error_class(ex), '模型返回未通过校验，请查看运行记录。')


def http_cap_charge(failure):
    from candidate_provider import error_class, PRE_SEND
    return failure is None or error_class(failure) not in (PRE_SEND, 'HTTP_401', 'HTTP_429')


def call(root, key, step, prompt, schema, invoke=None, model=None, image_count_dropped=0, *, effort=None):
    """One model call; refused before sending when the estimate passes the cap. No retry, whatever happens."""
    est = input_estimate(prompt)
    choice = model or model_choice(root)
    from youdianyisi_store import POINT_STAGES, TokenCapReached, metered
    http_deep = False
    if choice in HTTP_MODELS:
        from model_routes import config
        from candidate_provider import ProviderError, invoke as provider_call
        http_deep = key not in POINT_STAGES and not key.startswith('speakers:')
        stage = key.split(':', 1)[1] if key in POINT_STAGES else 'deep'
        cfg = config(choice, stage, root) if choice == 'api' else config(choice, stage)
        if http_deep:
            check_http_budget(root, est)
            cfg = {**cfg, 'image_count_dropped': image_count_dropped}
    else:
        import codex_backend as cb, model_backend as mb
        if STRATEGY not in cb.MANUAL_STRATEGIES: cb.MANUAL_STRATEGIES = tuple(cb.MANUAL_STRATEGIES) + (STRATEGY,)
        cfg = {**mb.config_for(choice), 'analysis_strategy': STRATEGY, 'user_click': True}
        provider_call = mb.invoke
    if effort is not None:
        cfg = {**cfg, 'effort': effort}
    run = folder(root) / 'runs' / f'{safe_key(key)}-{step}-{time.strftime("%Y%m%dT%H%M%S")}'
    run.parent.mkdir(parents=True, exist_ok=True)
    while run.exists(): run = run.with_name(run.name + 'x')  # two calls of one step in one second (compare) never share a folder
    t0, out, err, message, failure = time.time(), None, '', '', None
    try:
        out = metered(root, DEEP_SOURCE if http_deep else key, prompt, schema, run,
                      lambda: (invoke or provider_call)(prompt, schema, cfg, run, data=str(root)),
                      model=cfg['model'], estimate=est)
    except TokenCapReached:
        raise
    except Exception as ex:
        failure = ex
        err = str(ex)[:300]
        if http_deep and isinstance(ex, ProviderError):
            message = http_failure_message(ex)
        else:
            message = 'DeepSeek 调用未完成，请查看运行记录' if choice == 'deepseek' and isinstance(ex, ProviderError) else err
    x = (json.loads((run / 'execution.json').read_text()).get('usage') if (run / 'execution.json').is_file() else None) or {}
    if choice in ('deepseek', 'api'):
        # Completion tokens already include reasoning. Keep the provider's raw usage in the receipt.
        x = {'input_tokens': x.get('prompt_tokens'), 'cached_input_tokens': x.get('prompt_cache_hit_tokens'),
             'output_tokens': x.get('completion_tokens'),
             'reasoning_output_tokens': (x.get('completion_tokens_details') or {}).get('reasoning_tokens')}
    point_contract = {}
    if (key, step) in (('refresh:cards', 'points'), ('dutou:cards', 'points'),
                        ('refresh:attach', 'attach'), ('dutou:attach', 'attach')):
        from model_routes import CONTRACT
        point_contract = {'contract': CONTRACT[key.split(':')[1]][0]}
    rr.ledger(root, {'marker': 'AI_INTERPRETATION', 'at': rr.now(), 'call': VERSION, **point_contract, 'source': DEEP_SOURCE if http_deep else key, 'step': step, 'model': cfg['model'],
                     **({'item': key, 'provider': choice, 'contract': MAIN_CONTRACT.get(step),
                         'cap_charge': http_cap_charge(failure), 'run': str(run)} if http_deep else {}),
                     'status': 'RETURNED' if out is not None else 'FAILED', 'meter_duplicate': True, 'estimate': est, 'input_tokens': x.get('input_tokens'),
                     'cached_input_tokens': x.get('cached_input_tokens'), 'output_tokens': x.get('output_tokens'),
                     **({'api_config_id': cfg['api_config_id'], 'estimated_cost_usd': None} if choice == 'api' else {}),
                     **({'reasoning_output_tokens': x.get('reasoning_output_tokens')} if cfg['provider'] in ('agy-cli', 'deepseek') else {}), 'seconds': round(time.time() - t0), 'error': err})
    if http_deep and isinstance(failure, OutputLength): raise failure
    if out is None: raise ValueError(f'模型调用失败：{message or "没有返回内容"}')
    return out, cfg['model']


# ---------- shaping ----------

def clean_notes_quote(q, notes):
    """Verbatim (whitespace-insensitive) from the show notes, or dropped: never approximated."""
    q = (q or '').strip()
    return q if q and len(q) <= MAX_NOTES_QUOTE and ad.norm(q) in ad.norm(notes) else ''


def shape(out, inp, qs, ups, lib, key, taken=()):
    """taken: ids a new question must never reuse (standing ids and members: a regenerated item hashes to the same R<base><n> ids)."""
    base = hashlib.sha1(key.encode()).hexdigest()[:5]
    seq = iter(range(1, 100))
    def new_id(p):
        while (qid := f'R{base}{next(seq)}') in taken: pass
        return qid
    body, counts = rr.shape(out, {'paragraphs': inp['paragraphs'], 'questions': lib}, qs, ups, key, new_id=new_id)
    counts['notes_offered'] = counts['notes_dropped'] = 0
    for role in ('up', 'down'):
        for raw, node in zip(out[role], body[role]):
            if not inp['episode']: continue
            offered = (raw.get('shownotes_quote') or '').strip()
            kept = clean_notes_quote(offered, inp['show_notes'])
            counts['notes_offered'] += bool(offered); counts['notes_dropped'] += bool(offered and not kept)
            node['shownotes_quote'] = kept
    return body, counts


# ---------- K5: the self-revision of 解法卡 ----------

REVISE_MODEL = 'sol61'
REVISE = """下面是从《{title}》整理出的解法卡初稿，以及整理时做的原文盘点（都是 AI 解读）。请逐张按评判标准检查，然后输出修订后的卡片。

{rubric}

对每张初稿：
- 满足标准就保留（action 填 keep）；
- 方向对但写得不够（例如标题是做法、时刻是别人的处境、先判断牵强）就改写（rewrite）；
- 违反标准 5 或 6（常识、只是立场、只帮助理解解释）就删去（drop），并在 reason 里说明。
改写时只能使用盘点里出现过的原文（quotes 的 paragraph_id 和 quote 必须从盘点里逐字照抄），不得新增作者没说过的主张。几张说的是同一件事的合成一张。
review 里按初稿顺序给出每张的 action 和 reason；solutions 是修订后的全部卡片，字段和初稿相同，另加 from：这张卡来自初稿的哪几张（编号从 1 开始；合成的卡列出全部来源）。review 里保留或改写的每一张，都必须出现在某张卡的 from 里。question 沿用初稿的编号（U1、D2……）。

初稿卡片（JSON）：
{cards}

原文盘点（编号 | 类型 | 原文 | 说明）：
{inventory}
"""
REVISE_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['review', 'solutions'], 'properties': {
    'review': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['card', 'action', 'reason'], 'properties': {
        'card': {'type': 'integer'}, 'action': {'type': 'string', 'enum': ['keep', 'rewrite', 'drop']}, 'reason': {'type': 'string'}}}},
    'solutions': {'type': 'array', 'maxItems': 6, 'items': {**copy.deepcopy(rr.SOLUTION),
                  'required': [*rr.SOLUTION['required'], 'from'], 'properties': {**copy.deepcopy(rr.SOLUTION['properties']), 'from': {'type': 'array', 'items': {'type': 'integer'}}}}}}}


def reconcile(draft, out, gate):
    """K5 consistency check (2026-11-27). Each revised card names the draft cards it came from; a draft card the review keeps or
    rewrites that no surviving revised card names (or that the review never mentions) is LOST and recorded as such. It is not put
    back: the user read a restored draft and judged it worse than having no card (2026-11-27), so only revised cards are shown.
    A revision without 'from' (written before this check) is read in order. Dropped cards stay dropped. No model call.
    gate(card) returns the card after the usual gates, or None. Returns (revised cards in draft order, lost draft numbers)."""
    n = len(draft)
    actions = {r['card']: r['action'] for r in out.get('review', []) if isinstance(r.get('card'), int)}
    alive = [k for k in range(1, n + 1) if actions.get(k) != 'drop']
    revised = out.get('solutions') or []
    if revised and all('from' in c for c in revised):
        sources = [[k for k in c['from'] if 1 <= k <= n] for c in revised]
    else:
        sources = [[alive[i]] if i < len(alive) else [] for i in range(len(revised))]
    placed, covered = [], set()
    for c, src in zip(revised, sources):
        g = gate({k: v for k, v in c.items() if k != 'from'})
        if g is None: continue
        placed.append((min(src) if src else n + len(placed) + 1, g)); covered |= set(src)
    return [c for _, c in sorted(placed, key=lambda x: x[0])], [k for k in alive if k not in covered]


def revise_solutions(root, key, title, body, paragraphs, invoke=None, model=None):
    """One call that sees the draft cards and the verbatim inventory, never the source. Returns (cards, revision); the revised cards
    pass the same gates as the draft (sections, verbatim quotes, questions not steps). Any failure keeps the draft."""
    draft = body.get('solutions') or []
    if not draft: return draft, {'status': 'SKIPPED'}
    codes = {**{n['qid']: f'U{i + 1}' for i, n in enumerate(body['up'])}, **{n['qid']: f'D{i + 1}' for i, n in enumerate(body['down'])}}
    cards = [{**{k: v for k, v in c.items() if k != 'qid'}, 'question': codes.get(c.get('qid'), '')} for c in draft]
    inventory = '\n'.join(f"{i['paragraph_id']} | {i['kind']} | {i['quote']} | {i['note']}" for i in body.get('inventory') or [])
    prompt = REVISE.format(title=title, rubric=rr.RUBRIC, cards=json.dumps(cards, ensure_ascii=False, separators=(',', ':')), inventory=inventory)
    try: out, model = call(root, key, 'revise', prompt, REVISE_SCHEMA, invoke, model=model or verification_model(root, REVISE_MODEL))
    except OutputLength: raise
    except Exception as ex: return draft, {'status': 'FAILED', 'error': str(ex)[:300], 'draft': len(draft)}
    counts, ids = {}, {s['id'] for s in body['sections']}
    def gate(c):
        one = rr.shape_solutions([c], paragraphs, ids, body['up'], body['down'], counts)
        for k in ('solutions_offered', 'solutions_dropped', 'solution_quotes_dropped', 'solution_asks_dropped'): counts[k + '_sum'] = counts.get(k + '_sum', 0) + counts.get(k, 0)
        return one[0] if one else None
    final, lost = reconcile(draft, out, gate)
    dropped = {k[:-4]: v for k, v in counts.items() if k.endswith('_sum')}
    return final, {'status': 'DONE', 'model': model, 'draft': len(draft), 'final': len(final), 'lost': lost, 'review': out['review'], 'dropped': dropped, 'at': rr.now()}


# ---------- the merge check against the library ----------

def net_record(r):
    """12-09: a podcast-v5 (or book-chapter-v1) record answers the 网's questions (qids are net mids M03.. or its own D1..), which the 11-15 atlas, the registry and the standing questions do not know.
    The article machinery (nodes, merge, standing, atlas ladders) leaves it alone."""
    return (r or {}).get('contract') in ('podcast-v5', 'book-chapter-v1')   # 12-09: a book chapter 读透 (book_chapter_v1) answers the 网's questions the same way


def nodes(root, exclude_key=None):
    """(ladder, role, node) for every answered question in the atlas and in production records, qids resolved through each merge."""
    out = []
    atlas = ad.read(root, 'merge.json', {'alias': {}})['alias']
    for l in ad.ladders(root).values():
        for role in ('up', 'down'):
            for n in l[role]: out.append((l, role, {**n, 'qid': atlas.get(n['qid'], n['qid'])}))
    for k, r in records(root).items():
        if k == exclude_key or net_record(r): continue
        alias = (r.get('merge') or {}).get('alias', {})
        for role in ('up', 'down'):
            for n in r[role]: out.append((r, role, {**n, 'qid': alias.get(n['qid'], n['qid'])}))
    return out


def merge_check(root, record, qs, invoke=None):
    """One call: are the new item's questions the same as, or narrower than, ones already on the map. Never blocks the record."""
    key = record['key']
    own = {n['qid'] for role in ('up', 'down') for n in record[role] if not n['reused']}
    rows, seen, source_of = [], {}, {}
    for l, role, n in nodes(root, key):
        q = qs.get(n['qid'])
        if not q: continue
        seen.setdefault(n['qid'], True); source_of.setdefault(n['qid'], set()).add(l['key'])
        rows.append(f"{n['qid']} | {'上层' if q['level'] == 'up' else '子问题'} | {q['text']} | 《{l['title']}》 | {re.sub(r'\s+', ' ', n['answer']['text'])[:120]}")
    for role in ('up', 'down'):
        for n in record[role]:
            q = qs[n['qid']]
            seen.setdefault(n['qid'], True); source_of.setdefault(n['qid'], set()).add(key)
            rows.append(f"{n['qid']} | {'上层' if q['level'] == 'up' else '子问题'} | {q['text']} | 《{record['title']}》 | {re.sub(r'\s+', ' ', n['answer']['text'])[:120]}")
    out, model = call(root, key, 'merge', ad.MERGE.format(rows='\n'.join(rows)), ad.MERGE_SCHEMA, invoke)
    alias, same, narrower, dropped = {}, [], [], 0
    for g in out['same']:
        ids = [i for i in dict.fromkeys(g['ids']) if i in seen]
        news = [i for i in ids if i in own]
        olds = [i for i in ids if i not in own]
        if not news or not olds or len({qs[i]['level'] for i in ids}) > 1: dropped += 1; continue
        keep = next((i for i in olds if qs[i]['origin'] == 'LIBRARY'), olds[0])
        for i in news: alias[i] = keep
        same.append({'keep': keep, 'ids': ids, 'why': g['why']})
    for e in out['narrower']:
        c, p = alias.get(e['child'], e['child']), alias.get(e['parent'], e['parent'])
        if c not in seen or p not in seen or c == p or not ({c, p} & (own | set(alias.values()))) or (qs[p]['origin'] != 'LIBRARY' and not (source_of[p] - source_of[c])): dropped += 1; continue
        narrower.append({'child': c, 'parent': p, 'why': e['why']})
    return {'status': 'DONE', 'model': model, 'generated_at': rr.now(), 'alias': alias, 'same': same, 'narrower': narrower, 'dropped': dropped}


def batch_merge(root, batch, invoke=None):
    """B (2026-11-27): one merge check for a whole density-test batch, instead of one per item. The same prompt and rules as the
    per-item check (atlas_demo.MERGE). Unlike merge_check, a "same" group may hold only batch questions: two new sources meeting on one
    new question is exactly what P4 asks about. Each batch record gets the part of the result that touches its own questions; the full
    result is written to reading-records/batches/<batch>.json. One call; refused before sending above MAX_INPUT; no retry."""
    recs = {k: r for k, r in records(root).items() if r.get('batch') == batch}
    if not recs: raise ValueError('这一批没有阅读记录')
    qs = registry(root)
    own = {n['qid'] for r in recs.values() for role in ('up', 'down') for n in r[role] if not n['reused']}
    rows, seen, source_of = [], set(), {}
    def add(src, role, n):
        q = qs.get(n['qid'])
        if not q: return
        seen.add(n['qid']); source_of.setdefault(n['qid'], set()).add(src['key'])
        rows.append(f"{n['qid']} | {'上层' if q['level'] == 'up' else '子问题'} | {q['text']} | 《{src['title']}》 | {re.sub(r'\s+', ' ', n['answer']['text'])[:120]}")
    for l, role, n in nodes(root):
        if l['key'] not in recs: add(l, role, n)
    for r in recs.values():
        for role in ('up', 'down'):
            for n in r[role]: add(r, role, n)
    out, model = call(root, 'batch:' + batch, 'merge', ad.MERGE.format(rows='\n'.join(rows)), ad.MERGE_SCHEMA, invoke)
    alias, same, narrower, dropped = {}, [], [], 0
    for g in out['same']:
        ids = [i for i in dict.fromkeys(g['ids']) if i in seen]
        if len(ids) < 2 or not (set(ids) & own) or len({qs[i]['level'] for i in ids}) > 1: dropped += 1; continue
        olds = [i for i in ids if i not in own]
        keep = next((i for i in olds if qs[i]['origin'] == 'LIBRARY'), olds[0] if olds else ids[0])
        for i in ids:
            if i != keep and i in own: alias[i] = keep
        same.append({'keep': keep, 'ids': ids, 'why': g['why']})
    for e in out['narrower']:
        c, p = alias.get(e['child'], e['child']), alias.get(e['parent'], e['parent'])
        if c not in seen or p not in seen or c == p or not ({e['child'], e['parent']} & own): dropped += 1; continue
        narrower.append({'child': c, 'parent': p, 'why': e['why']})
    at = rr.now()
    write_json(folder(root) / 'batches' / f'{batch}.json', {'marker': 'AI_INTERPRETATION', 'batch': batch, 'model': model, 'generated_at': at, 'sources': sorted(recs),
                                                           'rows': len(rows), 'alias': alias, 'same': same, 'narrower': narrower, 'dropped': dropped})
    for key, r in recs.items():
        mine = {n['qid'] for role in ('up', 'down') for n in r[role]}
        r['merge'] = {'status': 'DONE', 'batch': batch, 'model': model, 'generated_at': at, 'alias': {k: v for k, v in alias.items() if k in mine},
                      'same': [g for g in same if set(g['ids']) & mine], 'narrower': [e for e in narrower if {e['child'], e['parent']} & (mine | {alias.get(m, m) for m in mine})], 'dropped': 0}
        write_json(record_path(root, key), r)
    return {'batch': batch, 'sources': len(recs), 'rows': len(rows), 'same': len(same), 'narrower': len(narrower), 'dropped': dropped, 'model': model}


# ---------- S1: verify (does the answer answer the question), promotion, compare ----------

VERIFY = """下面是《{title}》对若干问题的回答。请逐条判断：这个回答是不是真的在回答这个问题。只依据给出的回答和原文段落，不用外部知识。
- answers 填 true：回答直接给出了这个问题所问的答案（同一个机制、同一个取舍），并且原文段落支持这个回答；
- answers 填 false：回答只是话题或关键词相近，或回答的其实是另一个问题，或原文段落并不支持这个回答。
宁严勿松，拿不准就填 false。why 用一句话说明依据。每个问题给一条，qid 照抄。

{rows}
"""
VERIFY_ROW = """qid：{qid}
问题：{question}
这篇的回答：{answer}
引用：{quote}
引用所在的整段原文：{paragraph}
"""
VERIFY_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['items'], 'properties': {'items': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['qid', 'answers', 'why'],
    'properties': {'qid': {'type': 'string'}, 'answers': {'type': 'boolean'}, 'why': {'type': 'string'}}}}}}


def verify(root, key, body, inp, texts, invoke=None, model=None, qs=None):
    """One call that checks every reused question (up and down) of the fresh record: does this source's answer answer it? Every node gets
    node['verified'] = {answers: true|false|null, why}; questions the source wrote itself (or reused whose first_source is this item) are
    {answers: true, own: true} without a call. A failed call leaves null on the reused nodes (never counted), recorded in the returned status. Never raises."""
    full_qs = qs if qs is not None else registry(root)
    def is_own(n):
        return (not n['reused']) or (full_qs.get(n['qid'], {}).get('first_source') == key)
    reused = [n for role in ('up', 'down') for n in body[role] if not is_own(n)]
    for role in ('up', 'down'):
        for n in body[role]:
            if is_own(n): n['verified'] = {'answers': True, 'why': '这篇写出的问题', 'own': True}
    if not reused: return {'status': 'SKIPPED', 'checked': 0, 'rejected': 0, 'at': rr.now()}
    rows = []
    for n in reused:
        a, q = n['answer'], n['answer']['quote']
        rows.append(VERIFY_ROW.format(qid=n['qid'], question=texts.get(n['qid'], ''), answer=a['text'], quote=q['quote'] if q else '（没有可核对的引用）',
                                      paragraph=inp['paragraphs'].get(q['paragraph_id'], '') if q else '（没有）'))
    status = {'status': 'DONE', 'model': VERIFY_MODEL, 'at': rr.now(), 'checked': 0, 'rejected': 0}
    try:
        out, status['model'] = call(root, key, 'verify', VERIFY.format(title=inp['title'], rows='\n'.join(rows)), VERIFY_SCHEMA, invoke, model=model or verification_model(root, VERIFY_MODEL))
        got = {i['qid']: i for i in out['items']}
    except OutputLength: raise
    except Exception as ex:
        got, status = {}, {**status, 'status': 'FAILED', 'error': str(ex)[:300]}
    for n in reused:
        i = got.get(n['qid'])
        n['verified'] = {'answers': bool(i['answers']) if i else None, 'why': i['why'] if i else '没有得到核验结果，未计入'}
    status['checked'] = sum(n['verified']['answers'] is not None for n in reused); status['rejected'] = sum(n['verified']['answers'] is False for n in reused)
    return status


def promote(root, record, cands):
    """A reused down question that was a single-source candidate and is now answered, verified, by this record too is promoted to standing
    (origin PROMOTED). Returns the promoted qids. The first source counts as the first answer (legacy answers count as they do everywhere)."""
    st, rows, out = standing_read(root), rows_of(root, record['key'], record), []
    ups = [n['qid'] for n in record['up']]
    for n in record['down']:
        qid = n['qid']
        if not (n['reused'] and qid in cands and counted(n) == 'yes' and qid not in owner_map(st)): continue
        got, _ = collect(rows, {qid})
        if len(got) < 2: continue
        st['questions'].append({'id': qid, 'text': cands[qid], 'level': 'sub', 'origin': 'PROMOTED', 'members': [], 'anchors': [a for a in st['anchors'] if a in ups],
                                'added_at': rr.now(), 'promoted_from': {'sources': list(got), 'record': record['key']}})
        out.append(qid)
    if out: write_json(folder(root) / STANDING_FILE, st)
    return out


COMPARE = """下面是 {n} 篇内容对同一个问题的回答。问题：{question}
请判断它们彼此是什么关系，只依据各篇的回答，不要牵强：
- 分歧：它们对这个问题给出了互相冲突的答案；
- 条件差异：答案并不冲突，各自成立于不同的条件、对象或范围；
- 重复：说的基本是同一件事，没有新增区别。
why：两三句白话，说清判断的依据。stances：每一篇各一条，key 照抄方括号里的编号，line 用一句话概括这一篇在这个问题上的立场。

{rows}
"""
COMPARE_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['verdict', 'why', 'stances'], 'properties': {
    'verdict': {'type': 'string', 'enum': ['分歧', '条件差异', '重复']}, 'why': {'type': 'string'},
    'stances': {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['key', 'line'], 'properties': {'key': {'type': 'string'}, 'line': {'type': 'string'}}}}}}


def compare(root, record, invoke=None, model=None):
    """For each standing question this record answers (verified), once its counted sources reach 3 and are not the set last compared, one call
    (sol61) judges 分歧 / 条件差异 / 重复 and stores compare = {sources, verdict, why, stances, model, at} on the standing question. At most
    MAX_COMPARE calls per click; a failure is recorded in the returned list and never blocks."""
    st, key = standing_read(root), record['key']
    rows, owner, qs, results = rows_of(root, key, record), owner_map(st), registry(root), []
    mine = [owner[n['qid']] for n in record['down'] if n['qid'] in owner and counted(n) in ('yes', 'own')]
    for sid in dict.fromkeys(mine):
        q = next(x for x in st['questions'] if x['id'] == sid)
        got, _ = collect(rows, {sid, *q.get('members', [])})
        if len(got) < MIN_COMPARE_SOURCES or sorted(got) == sorted((q.get('compare') or {}).get('sources') or []): continue
        if len(results) >= MAX_COMPARE: break
        text = '\n'.join(f"[{k}] 《{v[0][0]['title']}》（回答的问题：{qs.get(v[0][1]['qid'], {}).get('text', '')}）\n{v[0][1]['answer']['text'][:MAX_STANCE]}" for k, v in got.items())
        try:
            out, used_model = call(root, key, 'compare', COMPARE.format(n=len(got), question=q['text'], rows=text), COMPARE_SCHEMA, invoke, model=model or verification_model(root, COMPARE_MODEL))
            q['compare'] = {'sources': sorted(got), 'verdict': out['verdict'], 'why': out['why'], 'stances': {s['key']: s['line'] for s in out['stances'] if s['key'] in got},
                            'model': used_model, 'at': rr.now()}
            write_json(folder(root) / STANDING_FILE, st)
            results.append({'id': sid, 'status': 'DONE', 'sources': len(got), 'verdict': out['verdict']})
        except Exception as ex: results.append({'id': sid, 'status': 'FAILED', 'sources': len(got), 'error': str(ex)[:300]})
    return results


# ---------- generate ----------

def keep_history(root, key, old):
    """R1f (2026-11-17): before a regenerated record replaces the file, the previous one is copied to history/<slug>-<its generated_at>.json. Nothing is deleted."""
    if not old: return None
    stamp = re.sub(r'[^0-9A-Za-z]+', '-', str(old.get('generated_at') or 'unknown')).strip('-')
    dest = folder(root) / 'history' / f'{safe_key(key)}-{stamp}.json'
    if not dest.exists(): write_json(dest, old)
    return dest


def generate(root, item, source_revision, regenerate=False, invoke=None, focus='', batch=None, single_call=False, model_choice_override=None):
    """12-09: an episode (not a batch run) is read by podcast_deep_v5.generate_episode (12-07 r6 used podcast_deep_v4.generate_episode) instead of the v3 steps below.
    batch (B, 2026-11-27): a density-test run. The record call gets the 为何推荐 hint; the self-revision and the per-item merge are
    deferred (batch_merge checks the whole batch at once); unrevised cards are kept but never served. A batch record is not verified either:
    its reused answers carry verified.answers = null, so they are never counted for a standing question (S1, 2026-11-29).
    Per click (v3.5): record, verify, self-revision, then promotion and compare; no merge check (record.merge is NOT_USED)."""
    key = item['_key']
    if item.get('_revision') != source_revision: raise Stale('这份内容的版本已变化，请刷新后重试；未调用模型。')
    if item.get('kind') == 'episode' and not batch:  # 12-09: an episode's 读透 is the single-pass method v5 (podcast_deep_v5: main + v4 tier check; 12-07 r6 had v4); articles and batch runs keep v3
        import podcast_deep_v5
        return podcast_deep_v5.generate_episode(root, item, source_revision, regenerate=regenerate, invoke=invoke)
    inp = build_input(item)
    path, old = record_path(root, key), read_json(record_path(root, key), None)
    if old and old.get('source_revision') == source_revision and not regenerate: raise ValueError('这一版内容已经有阅读记录；要重新生成，请明确选择重新生成。未调用模型。')
    with LOCK:
        if key in RUNNING: raise ValueError('这份内容的阅读记录正在生成。')
        RUNNING.add(key)
    try:
        hint = focus_hint(root, key, net_offer(root)[1]) if batch else []
        prompt, ups, qs, lib, cands = prompt_for(root, inp, focus, hint)
        choice = model_choice_override or model_choice(root)
        dropped_images = image_count(root, item) if choice in HTTP_MODELS else 0
        http_model = {'model': choice} if choice in HTTP_MODELS else {}
        media = {'image_count_dropped': dropped_images} if http_model else {}
        out, model = call(root, key, 'record', prompt, schema_for(inp['episode']), invoke, **http_model, **media)
        qs_for_shape, net_by_mid = dict(qs), dict(ups)
        known, st = set(qs_for_shape), standing_read(root)
        owners = owner_map(st)
        body, counts = shape(out, inp, qs_for_shape, ups, lib, key, taken=set(owners))
        unmatched_up = {n['qid'] for n in body['up'] if not n['reused']}  # 12-17: up comes from the 网 only; a new up is not kept
        body['up'] = [n for n in body['up'] if n['qid'] not in unmatched_up]
        counts['new_up_dropped'] = len(unmatched_up)
        for c in body.get('solutions') or []:
            if c.get('qid') in unmatched_up: c['qid'] = None
        disclose_images(body, dropped_images)
        fresh = [n for n in body['down'] if not n['reused']]  # S1: at most MAX_NEW_DOWN new questions; the first ones stay
        gone = {n['qid'] for n in fresh[MAX_NEW_DOWN:]}
        body['down'] = [n for n in body['down'] if n['qid'] not in gone]
        counts['new_questions_dropped'] = len(gone)
        for c in body.get('solutions') or []:
            if c.get('qid') in gone: c['qid'] = None
        reg = {k: q for k, q in read_json(folder(root) / '_questions.json', {}).items() if q.get('first_source') != key or k in owners}
        reg.update({k: q for k, q in qs_for_shape.items() if k not in known and k not in gone and k not in unmatched_up})
        cited = {n['answer']['quote']['paragraph_id'] for role in ('up', 'down') for n in body[role] if n['answer']['quote']}
        cited |= {m['quote']['paragraph_id'] for m in body.get('moves', []) if m['quote']}
        texts = {**ups, **{k: q['text'] for k, q in qs.items()}, **net_by_mid}
        if batch or single_call:
            verification = {'status': 'DEFERRED_BATCH' if batch else 'DEFERRED_TRIAL'}
            deferred = '批量模式未核验，未计入' if batch else '单次试跑未核验，未计入'
            for n in (m for role in ('up', 'down') for m in body[role]): n['verified'] = {'answers': None, 'why': deferred} if n['reused'] else {'answers': True, 'why': '这篇写出的问题', 'own': True}
        else: verification = verify(root, key, body, inp, texts, invoke, **http_model)
        if 'solutions' in body:
            body['solutions_draft'] = body['solutions']
            if batch or single_call: body['solutions'], body['revision'] = [], {'status': verification['status'], 'draft': len(body['solutions_draft'])}
            else: body['solutions'], body['revision'] = revise_solutions(root, key, inp['title'], body, inp['paragraphs'], invoke, **http_model)
        hinted = {h['qid'] for h in hint}
        for n in body['up']: n['from_hint'] = n['qid'] in hinted and n.get('reused', False)
        cited |= {q['paragraph_id'] for c in body.get('solutions', []) + body.get('solutions_draft', []) for q in c['quotes']}
        record = {'marker': 'AI_INTERPRETATION', 'kind': 'AI_INTERPRETATION', 'version': RECORD_VERSION, 'key': key, 'slug': safe_key(key), 'title': inp['title'],
                  'kind_label': inp['kind_label'], 'quote_kind': inp['quote_kind'], 'model': model, 'generated_at': rr.now(), 'source_revision': source_revision,
                  'dropped': counts, 'paragraphs': {p: inp['paragraphs'][p] for p in sorted(cited)}, **body, 'verify': verification, 'merge': {'status': 'NOT_USED', 'alias': {}, 'same': [], 'narrower': []},
                  'note': '论证重建、问题与回答出自同一次阅读，都是 AI 解读；未经你确认'}
        if single_call: record['origin'] = 'OWNER_SINGLE_CALL_TRIAL'
        if batch: record.update({'batch': batch, 'hint': [{'qid': h['qid'], 'relation': h['relation']} for h in hint], 'merge': {'status': 'PENDING_BATCH', 'batch': batch}})
        write_json(folder(root) / '_questions.json', reg)
        keep_history(root, key, old)
        write_json(path, record)
        if batch or single_call: return record
        record['promoted'], record['compare'] = [], []  # 12-17: the 11-29 standing questions (promote / compare calls) are not fed any more
        write_json(path, record)
        return record
    finally:
        with LOCK: RUNNING.discard(key)


def handle(root, items, payload, invoke=None):
    """What POST /api/reading-record does after the Origin/CSRF/mode checks: find the item, refuse, generate."""
    item = next((i for i in items if i['_key'] == payload.get('item')), None)
    if not item: raise ValueError('找不到这份内容；未调用模型。')
    batch = payload.get('batch') if isinstance(payload.get('batch'), str) and re.fullmatch(r'[a-z0-9-]{3,40}', payload.get('batch')) else None
    r = generate(root, item, payload.get('source_revision'), regenerate=payload.get('regenerate') is True, invoke=invoke, focus=payload.get('focus'), batch=batch)
    return {'status': 'SUCCESS', 'key': item['_key'], 'merge': r['merge']['status'], 'dropped': r['dropped'], 'model': r['model'], 'generated_at': r['generated_at']}


# ---------- served views ----------

def resolved(r):
    alias = (r.get('merge') or {}).get('alias', {})
    out = copy.deepcopy(r)
    for k in ('increment_r1j', 'inventory', 'solutions_draft', 'revision'): out.pop(k, None)  # the system's own working; the Reader shows the cards
    out.pop('solutions_common', None)  # R1j records may hold cards the removed increment check deleted (R1k restored them); never served
    for role in ('up', 'down'):
        for n in out[role]: n['qid'] = alias.get(n['qid'], n['qid'])
    for m in out.get('moves') or []: m['qid'] = alias.get(m['qid'], m['qid']) if m.get('qid') else None
    for c in out.get('solutions') or []: c['qid'] = alias.get(c['qid'], c['qid']) if c.get('qid') else None
    return out


_SKIP_UNQUOTE = {'quote', 'quotes'}  # verbatim fields at any depth
_SKIP_UNQUOTE_TOP = {'paragraphs', 'citation_check', 'inventory'}  # the source paragraphs and the check itself (section text also lives under 'paragraphs', one level down)


def unquote_unverified(record):
    """12-10 E4 (user approved): a phrase the AI wrote inside 「」 or “” that the record's own citation check could not find in the source
    (citation_check.flags kind 'quoted', reason 'not in transcript') is shown without the quotation marks, so AI wording never looks like the
    author's words. Verbatim quote fields and paragraphs are left untouched; 《》 (titles) are kept. Returns a new dict; the stored file is not changed."""
    import re
    flags = ((record.get('citation_check') or {}).get('flags') or []) if isinstance(record.get('citation_check'), dict) else []
    toks = sorted({f['token'] for f in flags if f.get('kind') == 'quoted' and f.get('reason') == 'not in transcript' and f.get('token')}, key=len, reverse=True)
    if not toks: return record
    pat = re.compile('|'.join(f'[「“]{re.escape(t)}[」”]' for t in toks))
    strip = lambda m: m.group(0)[1:-1]
    def walk(v, key=None):
        if key in _SKIP_UNQUOTE: return v
        if isinstance(v, str): return pat.sub(strip, v)
        if isinstance(v, list): return [walk(x) for x in v]
        if isinstance(v, dict): return {k: walk(x, k) for k, x in v.items()}
        return v
    return {k: (v if k in _SKIP_UNQUOTE_TOP else walk(v, k)) for k, v in record.items()}


def view(root, r, qs):
    """The record as the Reader reads it: ids resolved through the merge, flagged production, with its question texts."""
    out = unquote_unverified(resolved(r))
    if (r.get('revision') or {}).get('status') in ('DEFERRED_BATCH', 'DEFERRED_TRIAL'): out['solutions_note'] = '这一篇的解法卡还没有经过自我修订，暂不显示。'
    out['production'] = True
    try:
        import youdianyisi_dutou as yd
        out['net_points'] = yd.public(root, r['key'], record_at=r.get('generated_at'))  # 读透 → 网 outcome (state, counts); None when never started. Read only.
    except sqlite3.Error:
        raise  # The request must fall back as a whole if the SQLite view fails.
    except Exception: out['net_points'] = None
    missing = {n['qid'] for role in ('up', 'down') for n in out[role] if n['qid'] not in qs}
    net_texts = {}
    if missing:
        try:
            import youdianyisi_net as net
            net_texts = {m['mid']: m.get('question', '') for m in net.load(root).get('mechanisms') or []}
        except Exception:
            net_texts = {}
    out['questions'] = {n['qid']: {'text': qs.get(n['qid'], {}).get('text') or net_texts.get(n['qid'], '')} for role in ('up', 'down') for n in out[role]}
    if net_record(r): out['questions'] = net_questions_view(root, out, r.get('questions') or {})
    return out


def net_questions_view(root, out, own):
    """A podcast-v5 record's questions as the Reader reads them: {qid: {text, short, new}}. The text is the one stored on the node (the net's own wording at reading time);
    short = the net's short name (youdianyisi_net2.short_names, read now); new = a question the episode wrote itself (not in the net). Read only."""
    try:
        import youdianyisi_net2 as net2
        shorts = net2.short_names(root)
    except sqlite3.Error:
        raise  # Same as net_points: a failed SQLite view makes the whole request fall back to JSON.
    except Exception: shorts = {}
    res = {}
    for role in ('up', 'down'):
        for n in out[role]:
            q = own.get(n['qid']) or {}
            res[n['qid']] = {'text': n.get('text') or q.get('text', ''), 'short': shorts.get(n['qid'], '') if n.get('reused') else '', 'new': not n.get('reused', False)}
    return res


def v3_payload(root, trial):
    """GET /api/reading-v3: the trial's payload plus production records (they replace a trial record of the same item)."""
    recs = records(root)
    if not recs: return trial
    qs = registry(root)
    return {**trial, 'records': {**trial['records'], **{k: view(root, r, qs) for k, r in recs.items()}}}


def standing_payload(root, qs):
    """S1 (2026-11-29): the standing questions as the panorama reads them. Per question, one entry per source, newest first, holding every
    counted answer on the question or its members ('yes' = verified in v3.5, 'own' = the source wrote it, 'legacy' = 11-15 atlas and v3-v3.4,
    never verified); `excluded` is the number of sources whose only answers failed or lacked verification. Read-only: no model call."""
    st, rows, out = standing_read(root), nodes(root), []
    for q in st['questions']:
        ids = {q['id'], *q.get('members', [])}
        got, bad = collect(rows, ids)
        sources = []
        for k, hits in got.items():
            l = hits[0][0]
            answers = [{'qid': n['qid'], 'question': qs.get(n['qid'], {}).get('text', ''), 'answer': n['answer']['text'], 'quote': n['answer'].get('quote'),
                        'alternative': n['answer'].get('alternative', ''), 'reversal': n['answer'].get('reversal', ''), 'sections': n['answer'].get('sections') or [], 'verified': how}
                       for _, n, how in sorted(hits, key=lambda h: h[1]['qid'] != q['id'])]
            sources.append({'key': k, 'title': l['title'], 'kind_label': l.get('kind_label', ''), 'quote_kind': l.get('quote_kind', ''), 'generated_at': l.get('generated_at'), **answers[0], 'answers': answers})
        sources.sort(key=lambda x: x['generated_at'] or '', reverse=True)
        out.append({'id': q['id'], 'text': q['text'], 'origin': q['origin'], 'anchors': q.get('anchors', []), 'members': q.get('members', []), 'added_at': q.get('added_at'),
                    'promoted_from': q.get('promoted_from'), 'compare': q.get('compare'), 'sources': sources, 'excluded': len(bad)})
    return out


def augment(root, atlas):
    """GET /api/atlas: add a ladder and question nodes for each production record, the shape the map already reads; v3.5 adds `standing`
    (standing_payload) and questions[q].standing = true for standing ids and their members."""
    recs = records(root)
    qs = registry(root)
    standing = standing_payload(root, qs)
    if not recs and not standing: return {**atlas, 'standing': []}
    ladders, questions = dict(atlas['ladders']), {k: {**q, 'sources': list(q['sources']), 'parents': list(q['parents']), 'children': list(q['children'])} for k, q in atlas['questions'].items()}
    for key, r in recs.items():
        if net_record(r): continue
        for q in questions.values(): q['sources'] = [s for s in q['sources'] if s['key'] != key]
        lad = resolved(r)
        ladders[key] = lad
        for role in ('up', 'down'):
            for n in lad[role]:
                if n['qid'] not in questions:
                    base = qs.get(n['qid'])
                    if not base: continue
                    questions[n['qid']] = {**base, 'sources': [], 'parents': [], 'children': [], 'merged': None}
                questions[n['qid']]['sources'].append({'key': key, 'slug': lad['slug'], 'title': lad['title'], 'kind_label': lad['kind_label'], 'role': role, 'answer': n['answer']['text']})
        for e in (r.get('merge') or {}).get('narrower', []):
            if e['child'] in questions and e['parent'] in questions:
                questions[e['child']]['parents'].append({'id': e['parent'], 'why': e['why']})
                questions[e['parent']]['children'].append({'id': e['child'], 'why': e['why']})
    for s in standing:
        for qid in (s['id'], *s['members']):
            if qid in questions: questions[qid]['standing'] = True
    return {**atlas, 'ladders': ladders, 'questions': questions, 'standing': standing}
