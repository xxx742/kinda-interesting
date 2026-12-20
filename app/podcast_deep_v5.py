"""Podcast 读透 v5: ONE main call over the full transcript (12-08 experiment; plan docs/dec08/PODCAST_DUTOU_V5_PLAN_2026-12-08.md, brief research/dec08-v5/BRIEF.md).

v4 (podcast_deep_v4) reads the whole transcript once and gives an overview, threads and points, but dropped what the v3 读透 gave: a headline claim, sections that
reconstruct the argument, the boundary, 解法 cards, and the answers to questions. v5 asks for all of them in the same single reading, plus v4's points unchanged:
thesis (judgement-sentence title) / sections (judgement headings, argument paragraphs) / boundary / inventory -> solutions / up + down (candidates = the 网's
mechanism questions) / points. A second call, v4's own tier check, grades the points; it is reused unchanged.

Nothing here is switched on in the product: the record is marked contract 'podcast-v5-trial', marker AI_INTERPRETATION, origin 'experiment', and is written only under the
out_dir the caller gives (never into reading-records). Transcript preparation, the point validation, the tier check and the Meter are v4's own. Every function that sends a
prompt takes an injectable `call` (root, key, step, prompt, schema, model=None) -> (output, model used); tests use mocks only.
"""
import copy, json, re, unicodedata
from pathlib import Path

import atlas_demo as ad
import podcast_deep_v4 as v4
import podcast_reason_v4 as pr
import reading_record as rr
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_store as st

VERSION = 'podcast-deep-v5-exp'
CONTRACT = 'podcast-v5-trial'
ORIGIN = 'experiment'
PRODUCT = 'podcast-v5'              # 12-09: the contract of the product record (and the origin of the product card); CONTRACT / ORIGIN stay the experiment's
MAX_CONTEXT = 6                     # context_paragraphs of a section paragraph
STEP_MAIN = 'v5-main'
STEP_CHECK = v4.STEP_CHECK          # the v4 tier check, unchanged
CHECK_MODEL = v4.CHECK_MODEL
MAX_POINTS = v4.MAX_POINTS
MAX_SUPPORT = 5                     # v5 only (12-09 re-run): v4 keeps 3; v4.validate cuts at 3, so validate() puts the model's own support_ids back up to this cap
MAX_SOURCE = 10                     # source_paragraphs of a section paragraph (12-09: was 6)
MAX_EXTRA = 4                       # extra_paragraphs of a solution card or an answer (written by the local citation check only)
NEAR = 3                            # the citation check looks this many paragraphs either side of a cited paragraph
MAX_NEW_QUESTIONS = 2               # rule (new questions) of the v3.5 down item
MAX_TITLE = 40                      # characters of the headline title
SECTIONS = (4, 8)
PARAGRAPHS = (2, 3)                 # per section; each 150-300 characters (asked for, counted, not enforced)
PARA_CHARS = (150, 300)
NOMINAL_OUTPUT = 24000


# ---------- schema (strict, the house style) ----------

SECTION = copy.deepcopy(rr.SECTION)
SECTION['properties']['paragraphs'].update(minItems=PARAGRAPHS[0], maxItems=PARAGRAPHS[1])
SECTION['properties']['paragraphs']['items']['properties']['source_paragraphs']['maxItems'] = MAX_SOURCE
POINT = copy.deepcopy(v4.POINT)
POINT['properties']['support_ids']['maxItems'] = MAX_SUPPORT
UP = {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'why', 'answer'],
      'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'why': {'type': 'string'}, 'answer': rr.ANSWER}}
DOWN = {'type': 'object', 'additionalProperties': False, 'required': ['ref', 'text', 'kind', 'why', 'answer'],
        'properties': {'ref': {'type': 'string'}, 'text': {'type': 'string'}, 'kind': {'type': 'string', 'enum': ['决定因素', '竞争解释']}, 'why': {'type': 'string'}, 'answer': rr.ANSWER}}
SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['thesis', 'sections', 'boundary', 'up', 'down', 'inventory', 'solutions', 'points'], 'properties': {
    'thesis': ad.SCHEMA['properties']['thesis'],
    'sections': {'type': 'array', 'minItems': SECTIONS[0], 'maxItems': SECTIONS[1], 'items': SECTION},
    'boundary': {'type': 'string'},
    'up': {'type': 'array', 'minItems': 0, 'maxItems': 2, 'items': UP},
    'down': {'type': 'array', 'minItems': 1, 'maxItems': 5, 'items': DOWN},
    'inventory': {'type': 'array', 'items': rr.INVENTORY},
    'solutions': {'type': 'array', 'maxItems': 6, 'items': rr.SOLUTION},
    'points': {'type': 'array', 'maxItems': MAX_POINTS, 'items': POINT}}}


# ---------- the prompt ----------

def points_block():
    """v4's points item, copied from v4.PROMPT unchanged (item number 3 -> 8); fails loudly if v4's text moved."""
    a, b = v4.PROMPT.find('3. points：'), v4.PROMPT.find('标题：《')
    assert 0 <= a < b, 'podcast_deep_v4.PROMPT changed: the v5 prompt cannot be built'
    return v4.PROMPT[a:b].replace('3. points：', '8. points：', 1).rstrip() + '\n'


PROMPT = """你在为一位读者读透一期播客：先把这一集的论证重建清楚，再找出说话人给出的解法、这一集在回答的问题，以及其中值得记住的点。各部分出自同一次阅读，后面的部分要指回你重建的论证。下面是这一期的机器转录（未经听校），可能是一人主讲，也可能是多人对谈；同音错字、断句错误不要当成内容。
{speaker_note}
读者做人文、社会、经济、战略与组织方面的研究，不是工程师；不一定带着问题来，注意力有限，很愿意看到有意思的话题、思维方式和点子。

请把整期（约 {minutes} 分钟）从头读到尾再回答，前、中、后三段一样重要，不要只取开头。一次输出下面各部分：

第一部分 · 论证重建
1. thesis：核心判断。title：一句完整的判断句，不是这一集的标题，也不是名词短语，不超过 {max_title} 个字，不以任何人、节目或公司为主语；text：三到五句，说清这一集主张什么、靠什么支撑。对谈可能有几条互不相干的线：这时 title 写这几条线共同指向的那个机制；确实没有共同机制，就在 text 里直接说“这几条线没有共同的中心论点”，title 写其中最重要的一条判断，不要硬归纳。
2. sections：{sec_lo}–{sec_hi} 节，按谈话进行的顺序，宁可合并，不要凑数。每节：
   - id：依次写 R1、R2……；
   - heading：一句完整的白话判断（不是名词短语），写出这一节说明的可迁移的机制或条件；不以人名、节目名、公司名为主语，人只出现在正文里作为依据。反例到正例的方向：“付宇为什么在 ChatGPT 爆火时离开”改为“技术拐点上，离核心最远的位置最先被裁，主动换赛道比原地等待更安全”（只示意方向，必须从这一集的内容里得出，不要照抄这个例子）；
   - paragraphs：{par_lo}–{par_hi} 段，每段 {par_min}–{par_max} 字。重建论证：说话人的主张、证据、前提和推理，不只是复述；说话人没证明的地方要指出来；你自己的推论要明说是推论（例如“由此可以推论”），不得冒充说话人的观点；对谈要写清是谁说的、谁接话或反驳；source_paragraphs 必须列出这段里每一个具体事实（数字、人名、地名、机构、案例、引用的原话）所出自的全部段落编号（方括号里的编号，最多 {max_src} 个），事实在相邻的段落里，那一段也要列。
   没听过这一集的人读完这几节，应能理解整体论证、它的证据强弱和边界。
3. boundary：1–2 句，不超过 80 字。只写一条最要紧的限制：读者把这一集的主要结论用到别处时，最容易在哪里用错。不要逐条列举原文没做的事（没有数据、没有对照、没有长期跟踪之类），不重复前面各节已经说过的证据强弱，也不为了显得稳妥而加免责声明。
4a. inventory（解法盘点）：先通读全文，逐条列出说话人明确提出“应当怎样看待或处理”的每一处：换掉一个问法、推翻一个前提、给出一种做法、表明一种立场。每条写 paragraph_id、quote（转录逐字，规则见下）、kind（换掉问题 / 推翻前提 / 做法 / 立场）、note（一句话）。宁多勿漏；这一步不要合并。
4b. solutions（解法卡）：再按下面的评判标准，把盘点合并成卡，按在节目里出现的先后排列。只收说话人明确提出的，不要补出他们没说过的做法。
   - solution：标题，见标准 1；gist：两到三句，说话人的主张和它带出的做法；when：见标准 2；
   - check：q 一个问题，yes / no 各一句，basis 填 author、ai 或 mixed，见标准 3；ask：2–4 个问句，见标准 4；
   - overturns：推翻的前提或问法，一句；why：一句话的诊断，不复述论证；
   - question：这张卡依赖的诊断在第二部分的哪个问题上，按你写出的顺序填编号：up 依次是 U1、U2，down 依次是 D1……D5；对不上就填空字符串；
   - sections：论证它的一两节（R 编号）；quotes：1–2 段说话人提出它的转录原文（规则见下），优先选换掉问题或推翻前提的那一段；
   - examples：说话人的 1–2 个例子，各一句；warned：说话人自己提醒过的失败或代价，一句，没有就空字符串；
   - gist、when、examples、warned 里的具体事实，必须出自这张卡 quotes 所在的段落，或 sections 里那几节引用的段落。

{rubric}

第二部分 · 问题地图
5. up：0–2 个这一集在回答的更大问题。只能从下面“地图上已有的问题”里选：这一集自己给出了这个问题所问的答案（ref 填它的编号、text 照抄）。“回答”是指这一集自己给出了答案；只是话题或关键词相近，不算。没有合适的就让 up 为空数组，不要硬挂，也不要新写。
6. down：1–5 个这一集实际回答的更具体的问题。按下面的顺序找，不要为了凑数硬套：
   ① 地图上已有的问题：这一集确实回答了其中哪个（并且没有放进 up），就把它放进 down（ref 填它的编号、text 照抄）。“回答”是指这一集自己给出了这个问题所问的答案；话题重合不算。
   ② 新问题：只有 ① 没有覆盖这一集的重要内容时，才新写问题，最多 {max_new} 个（ref 填空字符串）。每个新问题必须是下面两种之一，kind 字段注明：
   - 决定因素：什么条件决定了结果走向这边还是那边；
   - 竞争解释：同一现象有两种以上解释，这一集支持哪一种、没有排除哪一种。
   不要按人群或情境做分类式切分（例如“哪些人能……哪些人不能……”“同样是……为什么……”），几个问题不能其实是同一个意思。
   只回答一个问题也可以；没有合适的，就不要硬套。复用的问题，kind 按它的性质填。
7. 为 up 和 down 里的每个问题写 answer，即这一集自己怎样回答这个问题：
   - text：三到五句白话，先给这一集的回答，再说它靠什么支撑；只写这一集实际给出的，不补外部知识；
   - quote：最能支撑这个回答的一段转录原文（规则见下）；
   - alternative：这一集没有排除的另一种解释，一两句；没有就填空字符串；
   - reversal：出现什么情况会推翻这一集的回答，一句；说不出就填空字符串；
   - sections：这个回答依据第一部分的哪几节（1–3 个 R 编号，必须是你上面写出的 id）；
   - text 里的具体事实，必须出自 quote 所在的段落，或 sections 里那几节引用的段落。

第三部分 · 值得记住的点
{points}
{rules}{label_rule_all}
- 点的 basis 里的具体事实（数字、人名、案例）出自哪几段，就把这几段都列进 support_ids（最多 {max_support} 个）。
- 不要添加说话人没有说过的细节；你自己的推断必须标明是推断（“由此推论”或“这是推测”），不要写成某位说话人说的。
- 术语：Token 一律写 Token。

地图上已有的问题（编号 | 问题）：
{net_questions}

标题：《{title}》
{notes}
正文（每段前是段落编号{label_head}{window_head}）：
{paragraphs}
"""
NO_NET = '（现在没有）'
LABEL_RULE_ALL = '\n- 引用转录原文时不要把〔名字〕标签抄进去。'


def build_prompt(prep, nq):
    """The v5 main prompt. `nq` = the 网's mechanism questions ([{mid, short, question, sentence}], podcast_reason_v4.net_questions): only mid and question text are shown."""
    inp, t, sp = prep['inp'], v4.targets(prep['minutes']), bool(prep['speakers'])
    notes = v4.NOTES.format(notes=inp['show_notes'][:L.MAX_NOTES_PROMPT]) if inp.get('show_notes') else ''
    points = points_block().format(coverage_rule=v4.COVERAGE_RULE, taste=v4.taste_block(), limit=v4.MAX_QUOTE, max_support=MAX_SUPPORT, max_points=MAX_POINTS,
                                   label_rule=v4.LABEL_RULE if sp else '', points_lo=t['points_lo'], points_hi=t['points_hi'])
    net = '\n'.join(f"{q['mid']} | {pr.clean(q['question'])}" for q in nq) or NO_NET
    return PROMPT.format(speaker_note=v4.SPEAKER_NOTE if sp else '', minutes=prep['minutes'], max_title=MAX_TITLE, sec_lo=SECTIONS[0], sec_hi=SECTIONS[1],
                         par_lo=PARAGRAPHS[0], par_hi=PARAGRAPHS[1], par_min=PARA_CHARS[0], par_max=PARA_CHARS[1], rubric=rr.RUBRIC, max_new=MAX_NEW_QUESTIONS, max_src=MAX_SOURCE, max_support=MAX_SUPPORT,
                         points=points, rules=ad.RULES, label_rule_all=LABEL_RULE_ALL if sp else '', net_questions=net, title=inp['title'], notes=notes,
                         label_head=v4.LABEL_HEAD if sp else '', window_head=v4.WINDOW_HEAD, paragraphs=v4.windowed_block(prep))


# ---------- local citation check (0 Token, 12-09) ----------
# Every statement unit lists the paragraphs it cites. Its "hard tokens" (numbers, Chinese numbers with a unit, Latin words, 「」 “” 《》 text of 2-12 characters, speaker names) must occur
# in at least one of them. A token missing there but present within NEAR paragraphs of a cited one is repaired (that paragraph is added, within the cap); otherwise it is flagged.
# Nothing is dropped. Numerals written as Chinese words in one place and digits in the other are not equated: such a case is flagged, which is cheap to read.

_CN = '零一二两三四五六七八九十百千万亿'
_UNIT = '个年月日号天岁人家次倍万亿元块成所名位条项代层届期种套门秒米吨%'
_UNIT_RE = '(?:小时|分钟|公里|[' + _UNIT + '])'
_RE_ARABIC = re.compile(r'\d+(?:\.\d+)?')
_RE_CN = re.compile(r'(?:百分之|[二三四五六七八九十百千万亿两]+分之)[' + _CN + r'点]+|[' + _CN + r']+(?:[多几]' + _UNIT_RE + r'?|' + _UNIT_RE + r')')
_RE_LATIN = re.compile(r'[a-z]{2,}')
_RE_QUOTED = re.compile(r'[「“《]([^」”》]{2,12})[」”》]')
_GENERIC_ONE = re.compile(r'^一(?:个|种|些|次|家|位|条|项|套|门|层|代|期|名|块|所)$')


def _norm(t):
    """Match form: full-width to half-width (NFKC), whitespace and the commas inside numbers removed, lower case."""
    t = unicodedata.normalize('NFKC', t or '')
    t = re.sub(r'(?<=\d),(?=\d{3})', '', t)
    return ''.join(t.split()).lower()


def hard_tokens(text, names=()):
    """[(kind, value)] in the order found, no repeats. kinds: num, cn, latin, quoted, name. `text` is normalised here."""
    t = re.sub(r'p\d{2,}', '', _norm(text))   # a paragraph id written into the text (P046) is a reference, not a fact
    out = []
    add = lambda k, v: out.append((k, v)) if v and (k, v) not in out else None
    for m in _RE_ARABIC.findall(t): add('num', m)
    for m in _RE_CN.findall(t):
        if not _GENERIC_ONE.match(m): add('cn', m)
    for m in _RE_LATIN.findall(t): add('latin', m)
    for m in _RE_QUOTED.findall(t): add('quoted', m)
    for n in names:
        if _norm(n) and _norm(n) in t: add('name', _norm(n))
    return out


_DIG = {c: i for i, c in enumerate('零一二三四五六七八九')}
_DIG['两'] = 2
_MULT = {'十': 10, '百': 100, '千': 1000}
_RE_CNRUN = re.compile('[' + _CN + ']+')


def cn_value(run):
    """Value of a Chinese numeral run (三千 = 3000, 一万三千 = 13000, 十 = 10, 二十六 = 26) or None. Positional forms (二零二五) are read digit by digit."""
    if not run or any(c not in _DIG and c not in _MULT and c not in '万亿' for c in run): return None
    if all(c in _DIG for c in run): return int(''.join(str(_DIG[c]) for c in run))
    total, section, num = 0, 0, None
    for c in run:
        if c in _DIG: num = _DIG[c]
        elif c in _MULT: section += (1 if num is None else num) * _MULT[c]; num = None
        else: total += (section + (num or 0) or 1) * (10 ** 4 if c == '万' else 10 ** 8); section, num = 0, None
    return total + section + (num or 0)


def _values(text):
    """The integer values of the Arabic numbers (decimals excluded) and Chinese numeral runs of a normalised paragraph."""
    vals = {int(m) for m in re.findall(r'(?<![\d.])\d+(?!\d|\.\d)', text)}
    vals |= {x for x in (cn_value(r) for r in _RE_CNRUN.findall(text)) if x is not None}
    return vals


def _core(v):
    """The number of a Chinese-number token, without the unit it was written with (四千多人 -> 四千多; 百分之二十 -> 二十)."""
    v = re.sub('^(?:百分之|.+分之)', '', v)
    return re.sub('(?:小时|分钟|公里|[' + re.escape(_UNIT) + '])$', '', v) or v


def _has(tok, text, vals=None):
    """Does the normalised paragraph `text` contain the token? Numbers and Latin words match whole (3 is not in 3.5 or 13; at is not in cat). A number matches the same value
    written the other way (3000 = 三千), a Chinese number also without its unit (四千多人 = 四千多, 两种 = 两个)."""
    k, v = tok
    if k == 'num':
        if re.search(r'(?<![\d.])' + re.escape(v) + r'(?!\d|\.\d)', text): return True
        return '.' not in v and int(v) in (vals if vals is not None else _values(text))
    if k == 'cn':
        c = _core(v)
        if v in text or (len(c) > 1 and c in text): return True
        n = cn_value(c.rstrip('多几')) if len(c.rstrip('多几')) > 1 else None   # a single numeral (两, 十) is too common to match without its unit
        return n is not None and n in (vals if vals is not None else _values(text))
    if k == 'latin': return re.search(r'(?<![a-z])' + re.escape(v) + r'(?![a-z])', text) is not None
    return v in text


def _order(paras):
    return sorted(paras, key=lambda p: (int(re.sub(r'\D', '', p) or 0), p))


class _Cites:
    """The paragraphs of one transcript, normalised once; finds repairs and flags."""
    def __init__(self, prep, names):
        self.text = {p: _norm(t) for p, t in prep['shown'].items()}
        self.vals = {p: _values(t) for p, t in self.text.items()}
        self.plain = {p: re.sub(r'[\W_]+', '', t) for p, t in self.text.items()}   # without punctuation, for quoted phrases
        self.order = _order(self.text)
        self.pos = {p: i for i, p in enumerate(self.order)}
        self.names = [n for n in names if n]
        self.repairs, self.flags, self.hits, self.tokens = [], [], {}, 0

    def has(self, tok, p):
        if tok[0] == 'quoted': return re.sub(r'[\W_]+', '', tok[1]) in self.plain[p] or tok[1] in self.text[p]
        return _has(tok, self.text[p], self.vals[p])

    def unit(self, label, hkey, text, lst, base, cap):
        """One statement unit. `lst` = the citation list that repairs are appended to (mutated), `base` = other paragraphs it already cites, `cap` = the most `lst` may hold.
        The tokens found in cited paragraphs are kept in self.hits[hkey] (paragraph -> tokens) for the judge's rendering."""
        toks = hard_tokens(text, self.names)
        self.tokens += len(toks)
        for tok in toks:
            cited = [p for p in dict.fromkeys([*base, *lst]) if p in self.text]
            if any(self.has(tok, p) for p in cited): continue
            near = {j for p in cited for j in range(self.pos[p] - NEAR, self.pos[p] + NEAR + 1) if 0 <= j < len(self.order)}
            cand = [(min(abs(j - self.pos[p]) for p in cited), j) for j in sorted(near) if self.order[j] not in cited and self.has(tok, self.order[j])]
            if cand and len(lst) < cap:
                pid = self.order[min(cand)[1]]
                lst.append(pid)
                self.repairs.append({'unit': label, 'token': tok[1], 'kind': tok[0], 'added': pid})
                continue
            where = [p for p in self.order if self.has(tok, p)]
            self.flags.append({'unit': label, 'token': tok[1], 'kind': tok[0], 'reason': 'cap reached' if cand else ('not near a cited paragraph' if where else 'not in transcript'),
                               'elsewhere': where[:10] if where else 'not in transcript'})
        cited = [p for p in dict.fromkeys([*base, *lst]) if p in self.text]
        h = {p: [t[1] for t in toks if self.has(t, p)] for p in cited}
        self.hits[hkey] = {p: ts for p, ts in h.items() if ts}


def citation_check(v, prep, names):
    """Run the check over the validated output `v` (mutates the citation lists, see above) and return {repairs, flags, counts, hits}. Order: sections, then points, then solutions and
    answers (which cite sections, so they see the repaired section lists)."""
    c = _Cites(prep, names)
    sec_src = {}
    for s in v['sections']:
        for k, p in enumerate(s['paragraphs'], 1):
            c.unit(f"section {s['id']} 段{k}", None, p['text'], p['source_paragraphs'], [], MAX_SOURCE)
        sec_src[s['id']] = list(dict.fromkeys(r for p in s['paragraphs'] for r in p['source_paragraphs']))
    for x in v['points']:
        c.unit(f"point {x['sid']}", f"point:{x['sid']}", f"{x['this_source']} {x['basis']}", x['support_ids'], [x['paragraph_id']], MAX_SUPPORT)
    for i, sc in enumerate(v['solutions']):
        sc.setdefault('extra_paragraphs', [])
        base = [q['paragraph_id'] for q in sc['quotes']] + [r for sid in sc.get('sections') or [] for r in sec_src.get(sid, [])]
        text = ' '.join([sc.get('gist') or '', sc.get('when') or '', *(sc.get('examples') or []), sc.get('warned') or ''])
        c.unit(f"solution {(sc.get('solution') or '')[:24]}", f'solution:{i}', text, sc['extra_paragraphs'], base, MAX_EXTRA)
    for role in ('up', 'down'):
        for i, n in enumerate(v[role]):
            a = n['answer']; a.setdefault('extra_paragraphs', [])
            base = ([a['quote']['paragraph_id']] if a.get('quote') else []) + [r for sid in a.get('sections') or [] for r in sec_src.get(sid, [])]
            c.unit(f"answer {role} {n['qid']}", f'answer:{role}:{i}', a.get('text') or '', a['extra_paragraphs'], base, MAX_EXTRA)
    return {'repairs': c.repairs, 'flags': c.flags, 'hits': c.hits, 'counts': {'tokens_checked': c.tokens, 'repairs': len(c.repairs), 'flags': len(c.flags)}}


# ---------- citation context (0 Token, 12-09) ----------

def context_ids(cited, order, cap=MAX_CONTEXT):
    """The paragraphs right before and right after what a section paragraph cites (+-1 inside the transcript, not cited themselves), in transcript order, at most `cap`.
    `order` = every paragraph id of the transcript in order. source_paragraphs is never touched: this list only feeds the Reader's 在原文里看 context."""
    pos = {p: i for i, p in enumerate(order)}
    have = {p for p in cited if p in pos}
    near = {order[j] for p in have for j in (pos[p] - 1, pos[p] + 1) if 0 <= j < len(order)} - have
    return sorted(near, key=pos.get)[:cap]


def add_context(sections, order):
    """Give every section paragraph its context_paragraphs (sections are shaped as validate() / the record has them). Returns how many ids were added in all."""
    n = 0
    for s in sections:
        for p in s['paragraphs']:
            p['context_paragraphs'] = context_ids(p.get('source_paragraphs') or [], order)
            n += len(p['context_paragraphs'])
    return n


# ---------- validation (0 Token) ----------

def _section_ids(sections):
    """The ids the model gave, kept when unique and non-empty, else R<n>. Returns (ids, renamed)."""
    ids, seen, renamed = [], set(), 0
    for n, s in enumerate(sections, 1):
        i = (s.get('id') or '').strip()
        if not i or i in seen: i, renamed = f'R{n}', renamed + 1
        while i in seen: i += 'x'
        seen.add(i); ids.append(i)
    return ids, renamed


def _sections(out, paras, prep, drops, counts):
    ids, counts['section_ids_renamed'] = _section_ids(out.get('sections') or [])
    secs = []
    for sid, s in zip(ids, out.get('sections') or []):
        ps_ = []
        for p in s.get('paragraphs') or []:
            refs = [r for r in dict.fromkeys(p.get('source_paragraphs') or []) if r in paras]
            counts['source_paragraphs_dropped'] += len(p.get('source_paragraphs') or []) - len(refs)
            ps_.append({'text': (p.get('text') or '').strip(), 'source_paragraphs': refs})
        cited = [r for p in ps_ for r in p['source_paragraphs']]
        secs.append({'id': sid, 'heading': ' '.join(str(s.get('heading') or '').split()), 'speakers': v4.thread_speakers(prep, cited), 'paragraphs': ps_})
        for p in ps_:
            n = len(p['text'])
            if n < PARA_CHARS[0] or n > PARA_CHARS[1]: counts['paragraphs_outside_length'] += 1
        if not any(p['source_paragraphs'] for p in ps_): drops.append({'where': f'section {sid}', 'why': 'no valid source paragraph (kept)'})
    return secs


def _questions(out, paras, section_ids, net_by_mid, drops, counts):
    """up / down against the 网's questions. up: ref must be a net mid (its text is the net's own). down: a net mid (reused) or an empty ref (new, at most MAX_NEW_QUESTIONS);
    any other ref, a repeat of a question already used, an extra new question, or an answer whose quote is not verbatim is dropped and recorded. The nodes list keeps a
    {qid: None} for a dropped item so the card's U1.. / D1.. numbers stay as the model wrote them."""
    up, down, up_nodes, down_nodes, used, news = [], [], [], [], set(), 0
    for i, u in enumerate(out.get('up') or [], 1):
        where, ref = f'up U{i}', (u.get('ref') or '').strip()
        a = None
        if ref not in net_by_mid: drops.append({'where': where, 'why': 'ref is not one of the 网 questions', 'ref': ref, 'text': u.get('text', '')})
        elif ref in used: drops.append({'where': where, 'why': 'question already used', 'ref': ref})
        else: a = pr._answer(u.get('answer') or {}, paras, section_ids, drops, where, counts)
        if a is None: up_nodes.append({'qid': None}); continue
        used.add(ref); q = net_by_mid[ref]
        up.append({'qid': ref, 'reused': True, 'text': q['question'], 'short': q.get('short', ''), 'why': u.get('why', ''), 'answer': a}); up_nodes.append({'qid': ref})
    for i, d in enumerate(out.get('down') or [], 1):
        where, ref = f'down D{i}', (d.get('ref') or '').strip()
        a = None
        if ref and ref not in net_by_mid: drops.append({'where': where, 'why': 'ref is not one of the 网 questions', 'ref': ref, 'text': d.get('text', '')})
        elif ref in used: drops.append({'where': where, 'why': 'question already used', 'ref': ref})
        elif not ref and news >= MAX_NEW_QUESTIONS: drops.append({'where': where, 'why': f'more than {MAX_NEW_QUESTIONS} new questions', 'text': d.get('text', '')})
        elif not ref and d.get('kind') not in ('决定因素', '竞争解释'): drops.append({'where': where, 'why': 'new question without a valid kind', 'text': d.get('text', '')})
        else: a = pr._answer(d.get('answer') or {}, paras, section_ids, drops, where, counts)
        if a is None: down_nodes.append({'qid': None}); continue
        if ref: used.add(ref); q = net_by_mid[ref]; qid, text, short = ref, q['question'], q.get('short', '')
        else: news += 1; qid, text, short = f'D{news}', d.get('text', ''), ''
        down.append({'qid': qid, 'reused': bool(ref), 'text': text, 'short': short, 'kind': d.get('kind'), 'why': d.get('why', ''), 'answer': a}); down_nodes.append({'qid': qid})
    return up, down, up_nodes, down_nodes


def person_flags(thesis, sections, names):
    """Local check (expA's): a thesis title or section heading whose first characters hold a speaker / show / host name. Flagged, not dropped."""
    rows = [('thesis title', thesis.get('title', ''))] + [(f"heading {s['id']}", s['heading']) for s in sections]
    return [{'where': w, 'text': t, 'name': n} for w, t in rows for n in [pr.person_subject(t, names)] if n]


def speaker_names(prep):
    """Speaker names of the sidecar (a generic 说话人N is not a name); local."""
    sp = prep.get('speakers')
    return sorted({n.strip() for n in v4.speaker_names(sp).values() if n and not n.startswith('说话人')}) if sp else []


def validate(out, prep, item=None, net_qs=()):
    """The whole v5 output, shaped: {thesis, sections, boundary, up, down, inventory, solutions, points (v4's validation), dropped, counts, flags}. `prep` = podcast_deep_v4.prepare."""
    out = out or {}
    inp = prep['inp']; paras = inp['paragraphs']
    counts = {'section_refs_dropped': 0, 'answers_without_thread': 0, 'source_paragraphs_dropped': 0, 'paragraphs_outside_length': 0, 'section_ids_renamed': 0}
    drops = []
    th = out.get('thesis') or {}
    thesis = {'title': ' '.join(str(th.get('title') or '').split()), 'text': (th.get('text') or '').strip()}
    secs = _sections(out, paras, prep, drops, counts)
    sec_ids = {s['id'] for s in secs}
    by_mid = {q['mid']: q for q in net_qs}
    up, down, up_nodes, down_nodes = _questions(out, paras, sec_ids, by_mid, drops, counts)
    inventory = []
    for x in out.get('inventory') or []:
        q = pr._quote({'paragraph_id': x.get('paragraph_id'), 'quote': x.get('quote')}, paras, drops, 'inventory')
        if q: inventory.append({**q, 'kind': x.get('kind'), 'note': x.get('note', '')})
    sol_in = copy.deepcopy(out.get('solutions') or [])
    for c in sol_in:   # the episode's own quote rule first (a copied speaker label is removed), then reading_record.shape_solutions decides
        c['quotes'] = [r for r in (pr._quote(q, paras, drops, 'solution quote') for q in c.get('quotes') or []) if r]
    sc = {}
    sols = rr.shape_solutions(sol_in, paras, sec_ids, up_nodes, down_nodes, sc)
    counts.update(sc)
    kept = {c['solution'] for c in sols}
    for c in out.get('solutions') or []:
        if c.get('solution') not in kept: drops.append({'where': 'solution', 'why': 'dropped by shape_solutions (no valid section, no verbatim quote, or fewer than two questions in ask)', 'solution': c.get('solution', '')})
    pv = v4.validate({'points': out.get('points') or []}, inp)   # v4's own point validation: verbatim quote in its paragraph, else dropped
    kept_in = [x for x in out.get('points') or [] if not any(d['point'] is x for d in pv['dropped'])]
    for x, k in zip(kept_in, pv['points']):   # v4.validate cuts support_ids at its own 3; v5 allows MAX_SUPPORT
        k['support_ids'] = [p for p in dict.fromkeys(s for s in x.get('support_ids') or [] if isinstance(s, str)) if p in paras and p != k['paragraph_id']][:MAX_SUPPORT]
    names = pr.person_names(prep, item)
    flags = person_flags(thesis, secs, names)
    v = {'thesis': thesis, 'sections': secs, 'boundary': (out.get('boundary') or '').strip(), 'up': up, 'down': down, 'inventory': inventory, 'solutions': sols,
         'points': pv['points']}
    cc = citation_check(v, prep, [n for n in speaker_names(prep)])
    ctx = add_context(v['sections'], list(paras))   # after the check, which may have added source paragraphs
    title_flags = {'title_chars': len(thesis['title']), 'title_too_long': len(thesis['title']) > MAX_TITLE, 'title_empty': not thesis['title']}
    counts.update(sections=len(secs), up_offered=len(out.get('up') or []), down_offered=len(out.get('down') or []), up_kept=len(up), down_kept=len(down),
                  solutions_offered=len(out.get('solutions') or []), solutions_kept=len(sols), inventory_offered=len(out.get('inventory') or []), inventory_kept=len(inventory),
                  points_offered=pv['offered'], points_kept=len(pv['points']), new_questions=sum(1 for d in down if not d['reused']),
                  sections_in_range=SECTIONS[0] <= len(secs) <= SECTIONS[1], person_subject_flags=len(flags), context_paragraphs=ctx, **{'citation_' + k: n for k, n in cc['counts'].items()})
    return {**v, 'offered': pv['offered'], 'citation_check': cc, 'dropped': drops, 'dropped_points': pv['dropped'], 'counts': counts, 'person_flags': flags, 'title_flags': title_flags,
            'questions': {q['qid']: {'text': q['text']} for q in up + down}, 'thread_refs_dropped': 0}


# ---------- the record (the shape the Reader reads for v3.x records) and the card ----------

def build_record(prep, item, source_revision, v, usage, model, check, production=False, imported=None):
    """production=False: the experiment's record (contract podcast-v5-trial, origin experiment, not wired). production=True (12-09): the product record, contract podcast-v5."""
    inp = prep['inp']
    cited = {p for s in v['sections'] for q in s['paragraphs'] for p in q['source_paragraphs'] + q.get('context_paragraphs', [])} | {x['paragraph_id'] for x in v['points']}
    for x in v['points']: cited |= set(x['support_ids'])
    for n in v['up'] + v['down']: cited |= {n['answer']['quote']['paragraph_id'], *n['answer'].get('extra_paragraphs', [])}
    for c in v['solutions']: cited |= {q['paragraph_id'] for q in c['quotes']} | set(c.get('extra_paragraphs', []))
    keys = ('qid', 'reused', 'why', 'answer', 'kind') + (('text',) if production else ())
    node = lambda n: {k: n[k] for k in keys if k in n}
    rec = {'marker': 'AI_INTERPRETATION', 'kind': 'AI_INTERPRETATION', 'contract': PRODUCT if production else CONTRACT, 'version': PRODUCT if production else CONTRACT, 'key': inp['key'], 'slug': L.safe_key(inp['key']),
           'title': inp['title'], 'kind_label': inp['kind_label'], 'quote_kind': inp['quote_kind'], 'model': model, 'check_model': next((u['model'] for u in (usage or []) if u.get('step') == STEP_CHECK), model if model in L.HTTP_MODELS else CHECK_MODEL), 'generated_at': L.rr.now(),
           'source_revision': source_revision, 'thesis': v['thesis'], 'boundary': v['boundary'], 'sections': v['sections'], 'up': [node(n) for n in v['up']], 'down': [node(n) for n in v['down']],
           'moves': [], 'solutions': v['solutions'], 'inventory': v['inventory'], 'questions': v['questions'],
           'paragraphs': {p: inp['paragraphs'][p] for p in sorted(cited) if p in inp['paragraphs']},
           'points': {'offered': v.get('offered', 0), 'kept': len(v['points']), 'visible': len(v.get('visible') or []), 'check': check},
           'uncovered_windows': v.get('uncovered_windows', []), 'dropped_points': v['dropped_points'], 'dropped': {'points': len(v['dropped_points']), 'items': len(v['dropped'])},
           'counts': v['counts'], 'person_flags': v['person_flags'], 'citation_check': {k: v['citation_check'][k] for k in ('repairs', 'flags', 'counts')}, 'usage': v4.usage_rows(usage), 'verify': {'status': 'NOT_USED'}, 'merge': {'status': 'NOT_USED', 'alias': {}, 'same': [], 'narrower': []},
           'note': '论证重建、解法、问题与要点出自同一次阅读（机器转录，未经听校），都是 AI 解读；未经你确认。' + ('' if production else 'v5 实验记录，没有接入产品。')}
    if not production: rec['origin'] = ORIGIN
    if imported: rec.update(imported)
    return rec


def product_sid(sid):
    """The card's point ids are made by v4.build_card as <key>-v4<tag>-<n>; a v5 card says v5."""
    return re.sub(r'-v4([0-9a-f]{4})-(\d+)$', r'-v5\1-\2', sid)


def build_card(prep, item, source_revision, v, model, check, production=False):
    card = v4.build_card(prep, item, source_revision, {**v, 'dropped': v['dropped_points']}, model, check)
    if production:
        for x in card['points']: x['sid'] = product_sid(x['sid'])
        card.update(origin=PRODUCT)
    else: card.update(origin=ORIGIN, contract=CONTRACT)
    return card


# ---------- the run ----------

def plan(root, item, out_dir):
    """Dry run: build the input and the prompt, write them under out_dir/new/, return the per-call estimates. No model call; nothing is written under root."""
    prep = v4.prepare(root, item)
    nq = pr.net_questions(root)
    prompt = build_prompt(prep, nq)
    model = L.model_choice(root)
    mean = sum(len(t) for t in prep['shown'].values()) // max(1, len(prep['shown']))
    worst = len(cards.CHECK) + MAX_POINTS * (300 + (1 + MAX_SUPPORT) * mean)   # worst case: every allowed point with its quote paragraph and every allowed support paragraph (v4: 3 x mean)
    calls = [{'step': STEP_MAIN, 'model': model, 'estimate': ad.estimate(prompt), 'exact': True, 'output_nominal': NOMINAL_OUTPUT},
             {'step': STEP_CHECK, 'model': CHECK_MODEL, 'estimate': 10500 + int(0.72 * worst), 'exact': False, 'output_nominal': 3000}]
    d = Path(out_dir) / 'new'
    v4._save(d / 'input.json', {'key': prep['inp']['key'], 'title': prep['inp']['title'], 'minutes': prep['minutes'], 'paragraphs': prep['inp']['paragraphs'], 'shown': prep['shown'],
                                'show_notes': prep['inp']['show_notes'], 'speakers': prep['speakers'], 'targets': v4.targets(prep['minutes']), 'net_questions': nq})
    v4._save(d / 'prompt-main.txt', prompt)
    return {'calls': calls, 'prep': prep, 'net': nq, 'prompt': prompt}


def _finish(out_dir, p, item, v, meter_usage, prior, model, check):
    """Write validated.json, record.json and card.json (always under out_dir/new/)."""
    d = Path(out_dir) / 'new'
    usage = v4.merge_usage(prior, meter_usage)
    v4._save(d / 'usage.json', usage)
    v4._save(d / 'validated.json', v)
    rev = item.get('_revision') or ''
    v4._save(d / 'record.json', build_record(p['prep'], item, rev, v, usage, model, check))
    v4._save(d / 'card.json', build_card(p['prep'], item, rev, v, model, check))
    return usage


def step_main(root, item, out_dir, call=None, force=False, p=None):
    """The one main call (stored raw output reused unless force), local validation. Returns {validated, usage, plan}."""
    p = p or plan(root, item, out_dir)
    d = Path(out_dir) / 'new'
    est = p['calls'][0]['estimate']
    if est > L.MAX_INPUT: raise ValueError(f'预计输入约 {est} Token，超过单次 {L.MAX_INPUT} 的上限；未调用模型。')
    meter = v4.Meter(root, call or v4.default_call(), 'v5')
    prior = v4._load(d / 'usage.json') or []
    try:
        raw = None if force else v4._load(d / 'raw-main.json')
        if raw is None:
            raw = meter(item['_key'], STEP_MAIN, p['prompt'], SCHEMA, p['calls'][0]['model'])
            v4._save(d / 'raw-main.json', raw)
    finally:
        v4._save(d / 'usage.json', v4.merge_usage(prior, meter.usage))
    v = validate(raw, p['prep'], item, p['net'])
    v['uncovered_windows'] = v4.uncovered_windows(v, p['prep'])
    v['visible'] = []
    if force and (d / 'raw-check.json').is_file(): (d / 'raw-check.json').unlink()   # a check of an earlier main output does not belong to a new one
    usage = _finish(out_dir, p, item, v, meter.usage, prior, p['calls'][0]['model'], 'PENDING')
    return {'validated': v, 'usage': usage, 'plan': p}


def step_check(root, item, out_dir, call=None, force=False, p=None):
    """v4's tier check on v5's kept points (stored raw output reused unless force). Needs the stored main output; no point left means no call."""
    p = p or plan(root, item, out_dir)
    d = Path(out_dir) / 'new'
    raw = v4._load(d / 'raw-main.json')
    if raw is None: raise ValueError('没有主调用的结果；先运行 main 步骤。未调用模型。')
    v = validate(raw, p['prep'], item, p['net'])
    v['uncovered_windows'] = v4.uncovered_windows(v, p['prep'])
    meter = v4.Meter(root, call or v4.default_call(), 'v5')
    prior = v4._load(d / 'usage.json') or []
    check = 'DONE'
    try:
        if v['points']:
            cp = v4.check_prompt(v, p['prep'])
            v4._save(d / 'prompt-check.txt', cp)
            chk = None if force else v4._load(d / 'raw-check.json')
            if chk is None:
                chk = meter(item['_key'], STEP_CHECK, cp, v4.CHECK_SCHEMA, CHECK_MODEL)
                v4._save(d / 'raw-check.json', chk)
            v4.apply_check(v, chk)
        else: v['visible'] = []
    except Exception as ex:
        check = 'FAILED: ' + str(ex)[:120]; v['visible'] = []
        raise
    finally:
        usage = _finish(out_dir, p, item, v, meter.usage, prior, p['calls'][0]['model'], check)
    return {'validated': v, 'usage': usage, 'plan': p}


def run(root, item, out_dir, call=None, force=False):
    """Main call, validation, tier check. Writes under out_dir/new/ only. Returns the check step's result."""
    p = plan(root, item, out_dir)
    step_main(root, item, out_dir, call, force, p)
    return step_check(root, item, out_dir, call, force, p)


# ---------- the product path (12-09): 开始读透 on an episode ----------

def write_product(root, prep, item, source_revision, v, usage, model, check, imported=None):
    """The reading record (an earlier one of the key is first copied to reading-records/history/) and the episode's card (an earlier card first to
    youdianyisi/cards-history/), then the derived card index. Nothing is deleted. Returns (record, card)."""
    key = prep['inp']['key']
    rec = build_record(prep, item, source_revision, v, usage, model, check, production=True, imported=imported)
    card = build_card(prep, item, source_revision, v, model, check, production=True)
    L.keep_history(root, key, L.read_json(L.record_path(root, key), None))
    L.write_json(L.record_path(root, key), rec)
    cards.write_read_through_card(root, key, card, keep_card_history)
    return rec, card


def keep_card_history(root, key):
    old = st.read_json(cards.card_path(root, key))
    if not old: return None
    dest = st.path(root, 'cards-history', st.safe_key(key) + '-' + re.sub(r'[^0-9A-Za-z]+', '-', str(old.get('generated_at') or 'unknown')).strip('-') + '.json')
    if not dest.exists(): st.write_json(dest, old)
    return dest


def generate_episode(root, item, source_revision, regenerate=False, invoke=None):
    """Podcast 读透 v5 (called by reading_record_live.generate for an episode): main call, validation (quotes, citation check, citation context), v4 tier check = 2 calls.
    Same refusals as v4: a changed revision, an existing record of this revision without an explicit regenerate, a record already running. A failed main call writes
    nothing; a failed tier check keeps the record and an unchecked card (nothing visible; the next card step re-checks it)."""
    key = item['_key']
    if item.get('_revision') != source_revision: raise L.Stale('这份内容的版本已变化，请刷新后重试；未调用模型。')
    prep = v4.prepare(root, item)
    old = L.read_json(L.record_path(root, key), None)
    if old and old.get('source_revision') == source_revision and not regenerate: raise ValueError(v4.NEED_RECORD)
    with L.LOCK:
        if key in L.RUNNING: raise ValueError('这份内容的阅读记录正在生成。')
        L.RUNNING.add(key)
    try:
        model = L.model_choice(root)
        nq = pr.net_questions(root)
        meter = v4.Meter(root, v4.default_call(invoke), PRODUCT)
        dropped_images = L.image_count(root, item) if model in L.HTTP_MODELS else 0
        media = {'image_count_dropped': dropped_images} if model in L.HTTP_MODELS else {}
        raw = meter(key, STEP_MAIN, build_prompt(prep, nq), SCHEMA, model, **media)
        v = validate(raw, prep, item, nq)
        L.disclose_images(v, dropped_images)
        v['uncovered_windows'] = v4.uncovered_windows(v, prep)
        check = 'DONE'
        if v['points']:
            try: v4.apply_check(v, meter(key, STEP_CHECK, v4.check_prompt(v, prep), v4.CHECK_SCHEMA, model if model in L.HTTP_MODELS else CHECK_MODEL))
            except L.OutputLength: raise
            except Exception as ex:
                check = 'FAILED: ' + str(ex)[:120]; v['visible'] = []
        else: v['visible'] = []
        rec, _ = write_product(root, prep, item, source_revision, v, meter.usage, model, check)
        return rec
    finally:
        with L.LOCK: L.RUNNING.discard(key)
