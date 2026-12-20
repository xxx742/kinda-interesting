"""Book chapter 读透 v1: ONE main call over the full chapter + the v4 tier check (12-09 experiment; plan docs/dec09/BOOK_WORKFLOW_PLAN_A_2026-12-09.md section 3,
brief research/dec09-book-exp/BRIEF.md).

This is podcast_deep_v5's single reading with the speakers taken out: the model reads the whole chapter (numbered paragraphs, the book's own ids such as pg019-003, with
their PDF pages) and returns, from one reading, the reconstruction of the AUTHOR's argument (thesis with a judgement-sentence title, sections, boundary), the 解法 (inventory ->
cards), the answers to the 网's questions (up / down, candidates = the 网's mechanism questions, rule "this chapter itself gives the answer") and the points worth remembering.
A second call, v4's own tier check, grades the points; it is reused unchanged (podcast_deep_v4.check_prompt / apply_check).

Differences from v5 (all of them):
- no speakers, no exchange wording, no 10-minute windows: the coverage rule uses 10-page windows; the paragraph label is the book's paragraph id;
- the prompt carries a few hundred characters of skeleton context (the book thesis, this chapter's declared_role and relation_to_thesis; the skeleton is context, never evidence);
- quotes are verbatim in the book's English; every interpretation is Chinese. A point's quote may be a whole sentence (300 characters, v4 keeps 120 for a Chinese transcript);
  answer / solution / inventory quotes stay within 120 characters (reading_record.shape_solutions holds that limit);
- a point has no `who` / `exchange` (dropped from the schema; v4.validate fills [] / '' so v4's check prompt and card shape are unchanged);
- the local citation check understands English number words (three, 3 million) as the Chinese or Arabic numeral the interpretation uses, and ignores a paragraph id written into
  the text (pg019-003). Everything else in the check (hard tokens, repair within +-3 paragraphs, flags) is v5's own;
- the input estimate is the product's (10500 + 0.72 x characters) for Chinese and 0.26 x characters for the book's English (fitted on the 11-06 skeleton call: 119,418 characters,
  41,934 Token measured). The product's estimator counts English at the Chinese rate and would refuse a whole chapter at the 60,000 cap; the cap itself is unchanged.

Nothing is switched on in the product: the record is marked contract 'book-chapter-v1-trial', marker AI_INTERPRETATION, origin 'experiment', and is written only under the
out_dir the caller gives. Every function that sends a prompt takes an injectable `call` (root, key, step, prompt, schema, model=None) -> (output, model used); tests use mocks only.
"""
import contextlib, copy, json, math, re, unicodedata
from pathlib import Path

import atlas_demo as ad
import book_skeleton as bs
import podcast_deep_v4 as v4
import podcast_deep_v5 as v5
import podcast_reason_v4 as pr
import reading_record as rr
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_store as st

VERSION = 'book-chapter-v1-exp'
CONTRACT = 'book-chapter-v1-trial'
ORIGIN = 'experiment'
STEP_MAIN = 'book-v1-main'
STEP_CHECK = v4.STEP_CHECK
CHECK_MODEL = v4.CHECK_MODEL
MAX_POINTS = v4.MAX_POINTS
MAX_TITLE = v5.MAX_TITLE
SECTIONS = (5, 8)
PARAGRAPHS = v5.PARAGRAPHS
PARA_CHARS = v5.PARA_CHARS
NOMINAL_OUTPUT = v5.NOMINAL_OUTPUT
POINT_QUOTE = 300           # characters of a point's quote (a whole English sentence); v4's own is 120
OTHER_QUOTE = 120           # answer / solution / inventory quotes (ad.clean_quote and shape_solutions hold 120)
WINDOW_PAGES = 10
MAX_INPUT = L.MAX_INPUT

_PRODUCT_ESTIMATE = ad.estimate   # 10500 + 0.72 x characters, the product's own; kept here to report what the unchanged gate would say


# ---------- input estimate (English-aware) ----------

def _cjk(text): return sum(1 for ch in text if ord(ch) >= 0x2E80)


def estimate_text(prompt):
    """10500 + 0.72 x CJK characters + 0.26 x the rest. Fitted: the skeleton call (119,418 English characters) measured 41,934 Token input."""
    n = _cjk(prompt)
    return 10500 + int(0.72 * n + 0.26 * (len(prompt) - n))


@contextlib.contextmanager
def english_estimate():
    """For the duration of the block the product's estimator (atlas_demo.estimate, used by the cap in reading_record_live.call, the Meter, the ledger row and net.attach)
    counts English at its own rate. Restored on exit; atlas_demo is never edited."""
    old = ad.estimate
    ad.estimate = estimate_text
    try: yield
    finally: ad.estimate = old


# ---------- the chapter ----------

def map_path(root, edition): return Path(root) / 'books' / 'maps' / (edition + '.json')


def chapter_item(root, number, edition):
    """The stored chapter item whose title starts with `number` (1, 8), with the keys the call path needs. Read only."""
    book = json.loads(map_path(root, edition).read_text())
    row = next((c for c in book['chapters'] if not c.get('auxiliary') and re.match(rf'^{re.escape(str(number))}\s', c['chapter_title'])), None)
    if row is None: raise ValueError(f'no chapter {number} in the book map')
    item = json.loads((Path(root) / 'imports' / 'book' / (row['chapter_id'] + '.json')).read_text())
    item['_key'] = row['item']
    item['_revision'] = 'dec09-book-exp'
    item['_chapter'] = {'edition': edition, 'chapter_id': row['chapter_id'], 'number': str(number), 'title': row['chapter_title'], 'pages': [row['page_start'], row['page_end']],
                        'book_title': book['title']}
    return item


def skeleton_context(root, chapter_id, edition):
    """thesis.statement, this chapter's declared_role and relation_to_thesis from the newest stored skeleton (2026*.json), plus its file name. Read only."""
    files = sorted(f for f in (Path(root) / 'books' / 'skeletons' / edition).glob('2026*.json'))
    if not files: raise ValueError('no skeleton stored for this book')
    sk = json.loads(files[-1].read_text())['output']
    ch = next((c for c in sk['chapters'] if c['chapter_id'] == chapter_id), None)
    if ch is None: raise ValueError('the skeleton has no entry for this chapter')
    return {'thesis': ' '.join(sk['thesis']['statement'].split()), 'role': ' '.join(ch['declared_role'].split()), 'relation': ' '.join(ch['relation_to_thesis'].split()), 'file': files[-1].name,
            'support': {'thesis': sk['thesis'].get('support'), 'chapter': ch.get('support')}}


def prepare(root, item, skeleton=None):
    """Everything the method reads from a chapter (no model call): input (paragraphs in the book's own ids), pages, skeleton context. Same keys as podcast_deep_v4.prepare."""
    rows = bs.paragraphs(item)
    if not rows: raise ValueError('这一章没有可读的正文段落；未调用模型。')
    ch = item['_chapter']
    paragraphs = {r['id']: r['text'].strip() for r in rows}
    inp = {'key': item['_key'], 'title': item.get('title') or ch['title'], 'kind_label': '书籍章节', 'quote_kind': '原文（英文）', 'paragraphs': paragraphs, 'episode': False, 'show_notes': ''}
    paged = all(isinstance(r.get('page'), int) for r in rows)
    if paged: page_of = {r['id']: r['page'] for r in rows}
    else:  # 12-19: an EPUB has no fixed pages; the coverage windows and the point targets use pages counted from length (EPUB_PAGE_CHARS per page), never shown as page numbers
        page_of, used = {}, 0
        for r in rows: page_of[r['id']] = used // EPUB_PAGE_CHARS + 1; used += len(r['text'].strip())
    meta = {r['id']: {'page': page_of[r['id']], 'start_ms': 0, 'end_ms': 0, 'start_index': 0, 'end_index': 0} for r in rows}
    pages = [min(m['page'] for m in meta.values()), max(m['page'] for m in meta.values())]
    return {'inp': inp, 'meta': meta, 'speakers': None, 'shown': paragraphs, 'minutes': None, 'pages': pages, 'paged': paged, 'chapter': ch,
            'skeleton': skeleton or skeleton_context(root, ch['chapter_id'], ch['edition'])}


def targets(prep):
    """Points the prompt asks for, scaled to length: about one per 5 pages up to two per 5 pages (max 20)."""
    n = prep['pages'][1] - prep['pages'][0] + 1
    return {'points_lo': max(4, min(MAX_POINTS, round(n / 5))), 'points_hi': min(MAX_POINTS, max(8, round(n / 2.5)))}


def page_window(page, first): return (page - first) // WINDOW_PAGES


EPUB_PAGE_CHARS = 2000


def window_label(first, i, paged=True): return f'{"" if paged else "按字数折算的"}第 {first + i * WINDOW_PAGES}–{first + i * WINDOW_PAGES + WINDOW_PAGES - 1} 页'


def windowed_block(prep):
    """The paragraphs as [id] text, with a 【第 19–28 页】 line before the first paragraph on a page of each 10-page window."""
    first, out, last = prep['pages'][0], [], None
    for pid, text in prep['shown'].items():
        w = page_window(prep['meta'][pid]['page'], first)
        if w != last: out.append(f'【{window_label(first, w, prep.get("paged", True))}】'); last = w
        out.append(f'[{pid}] {text}')
    return '\n'.join(out)


def uncovered_pages(validated, prep):
    """The 10-page windows (that hold a paragraph) with no kept point in them. No model call."""
    first, meta = prep['pages'][0], prep['meta']
    have = {page_window(m['page'], first) for m in meta.values()}
    hit = {page_window(meta[x['paragraph_id']]['page'], first) for x in validated['points'] if x['paragraph_id'] in meta}
    return [window_label(first, i, prep.get('paged', True)) for i in sorted(have - hit)]


# ---------- schema ----------

BOOK_POINT = copy.deepcopy(v5.POINT)
for _k in ('who', 'exchange'):
    BOOK_POINT['properties'].pop(_k, None)
    BOOK_POINT['required'].remove(_k)
SCHEMA = copy.deepcopy(v5.SCHEMA)
SCHEMA['properties']['sections'].update(minItems=SECTIONS[0], maxItems=SECTIONS[1])
SCHEMA['properties']['points'] = {'type': 'array', 'maxItems': MAX_POINTS, 'items': BOOK_POINT}


# ---------- the prompt ----------

COVERAGE_RULE = """
覆盖：正文里每十页前有一行【页码范围】的标记。请把每个页码窗口都过一遍：这个窗口里有值得留的点就列出来；只有窗口里确实没有值得留的东西（过渡、小结、致谢）才可以跳过，不要因为前面已经列了几个就不再往后找。
"""
WINDOW_HEAD = '；【页码范围】是这一段所在的十页窗口，不是内容'

# 12-10 (user): “常识” removed; verified research/dec10-changshi (15/16 flipped, 98% stable; adopted by user despite missing 2 pre-registered criteria by one point)
POINTS = """8. points：这一章里有意思的地方：一个新机制、一种可以借用的思维方式、一个反直觉的条件，或一个具体的点子；必须有这一章自己的依据（数据、历史案例或论证）。数量随内容而定，这一章约 {points_lo} 到 {points_hi} 个，最多 {max_points} 个；没有就不列，绝不为了数量凑数；同一个想法只列一次，按它在这一章里出现的先后排列。

{taste}

不要列的只有三类：一是只在这一行内部有用的运营、监管、工程细节；二是只是新消息、新数字或产品功能介绍；三是只有结论、没有机制。一种可以借用的思考方式、一个反直觉的条件、一个关于人、激励或制度的机制，哪怕听起来合理，也要列（后面另有一步按他的口味分档，只留“有意思”）。
{coverage_rule}
每个点输出：
- kind：新机制 / 思维方式 / 反直觉条件 / 点子；
- this_source：这一点是什么（一两句中文白话，不用行业术语）；
- basis：凭什么（一句中文，写出具体的数据、案例或论证）；
- basis_kind：数据 / 案例 / 亲历细节 / 论证；
- paragraph_id 与 quote：最能体现这一点的段落编号（如 pg019-014），以及从这一段逐字复制的一句英文原文（不改字、不拼接、不翻译、不超过 {limit} 个字符）；
- support_ids：这一点还依赖的其他段落编号（最多 {max_support} 个，没有就空数组）。"""

RULES = ad.RULES.replace('不超过 80 字', f'不超过 {OTHER_QUOTE} 个字符，用英文原文，不翻译')
assert RULES != ad.RULES, 'atlas_demo.RULES changed: the book prompt cannot be built'

PROMPT = """你在为一位读者读透一本书的一章：先把作者在这一章里的论证重建清楚，再找出作者给出的解法、这一章在回答的问题，以及其中值得记住的点。各部分出自同一次阅读，后面的部分要指回你重建的论证。下面是这一章的正文（英文原书，PDF 文本提取，可能有断行、页眉或图注残留；这些不要当成内容）。

读者做人文、社会、经济、战略与组织方面的研究，不是工程师；不一定带着问题来，注意力有限，很愿意看到有意思的话题、思维方式和点子。读者读中文：你写的所有解读、标题、问题和回答都用中文；引用原文时一律保留书中的英文，逐字，不翻译。

全书骨架（只用来定位这一章在全书里做什么；它不是这一章的内容，不得把它当作这一章的论据，不得引用它，也不得因为骨架这样说就写进解读）：
- 全书中心论点：{sk_thesis}
- 这一章在全书里的角色：{sk_role}
- 这一章与中心论点的关系：{sk_relation}

请把整章（第 {p0}–{p1} 页，{n_par} 段）从头读到尾再回答，前、中、后三段一样重要，不要只取开头。一次输出下面各部分：

第一部分 · 论证重建
1. thesis：这一章的核心判断。title：一句完整的判断句，不是章节标题，也不是名词短语，不超过 {max_title} 个字，不以任何人、公司、国家或具体事件为主语；text：三到五句，说清这一章主张什么、靠什么支撑。
2. sections：{sec_lo}–{sec_hi} 节，按作者论证展开的顺序，宁可合并，不要凑数。每节：
   - id：依次写 R1、R2……；
   - heading：一句完整的白话判断（不是名词短语），写出这一节说明的可迁移的机制或条件；不以人名、公司名、国家名或具体事件为主语，人和事件只出现在正文里作为依据。反例到正例的方向：“英国工业革命早期工资停滞”（国家和事件作主语，只是叙述）改为“一种做法能否推广，取决于先采用的人能否独占它带来的好处”（只示意方向，必须从这一章的内容里得出，不要照抄这个例子）；
   - paragraphs：{par_lo}–{par_hi} 段，每段 {par_min}–{par_max} 字（中文）。重建论证：作者的主张、证据、前提和推理，不只是复述；作者没证明的地方要指出来；你自己的推论要明说是推论（例如“由此可以推论”），不得冒充作者的观点；写清作者引用了谁的研究或哪段历史时，要让读者看出这是作者的取材，而不是你的；source_paragraphs 必须列出这段里每一个具体事实（数字、人名、地名、机构、案例、引用的原话）所出自的全部段落编号（方括号里的编号，最多 {max_src} 个），事实在相邻的段落里，那一段也要列。
   没读过这一章的人读完这几节，应能理解作者的整体论证、它的证据强弱和边界。
3. boundary：1–2 句，不超过 80 字。只写一条最要紧的限制：读者把这一章的主要结论用到别处时，最容易在哪里用错。不要逐条列举原文没做的事（没有数据、没有对照、没有长期跟踪之类），不重复前面各节已经说过的证据强弱，也不为了显得稳妥而加免责声明。
4a. inventory（解法盘点）：先通读全文，逐条列出作者明确提出“应当怎样看待或处理”的每一处：换掉一个问法、推翻一个前提、给出一种做法、表明一种立场。每条写 paragraph_id、quote（原文逐字英文，规则见下）、kind（换掉问题 / 推翻前提 / 做法 / 立场）、note（一句中文）。宁多勿漏；这一步不要合并。
4b. solutions（解法卡）：再按下面的评判标准，把盘点合并成卡，按在这一章里出现的先后排列。只收作者明确提出的，不要补出作者没说过的做法。
   - solution：标题，见标准 1；gist：两到三句，作者的主张和它带出的做法；when：见标准 2；
   - check：q 一个问题，yes / no 各一句，basis 填 author、ai 或 mixed，见标准 3；ask：2–4 个问句，见标准 4；
   - overturns：推翻的前提或问法，一句；why：一句话的诊断，不复述论证；
   - question：这张卡依赖的诊断在第二部分的哪个问题上，按你写出的顺序填编号：up 依次是 U1、U2，down 依次是 D1……D5；对不上就填空字符串；
   - sections：论证它的一两节（R 编号）；quotes：1–2 段作者提出它的原文（英文逐字，规则见下），优先选换掉问题或推翻前提的那一段；
   - examples：作者的 1–2 个例子，各一句；warned：作者自己提醒过的失败或代价，一句，没有就空字符串；
   - gist、when、examples、warned 里的具体事实，必须出自这张卡 quotes 所在的段落，或 sections 里那几节引用的段落。

{rubric}

第二部分 · 问题地图
5. up：0–2 个这一章在回答的更大问题。只能从下面“地图上已有的问题”里选：这一章自己给出了这个问题所问的答案（ref 填它的编号、text 照抄）。“回答”是指这一章自己给出了答案；只是话题或关键词相近，不算。没有合适的就让 up 为空数组，不要硬挂，也不要新写。
6. down：1–5 个这一章实际回答的更具体的问题。按下面的顺序找，不要为了凑数硬套：
   ① 地图上已有的问题：这一章确实回答了其中哪个（并且没有放进 up），就把它放进 down（ref 填它的编号、text 照抄）。“回答”是指这一章自己给出了这个问题所问的答案；话题重合不算。
   ② 新问题：只有 ① 没有覆盖这一章的重要内容时，才新写问题，最多 {max_new} 个（ref 填空字符串）。每个新问题必须是下面两种之一，kind 字段注明：
   - 决定因素：什么条件决定了结果走向这边还是那边；
   - 竞争解释：同一现象有两种以上解释，这一章支持哪一种、没有排除哪一种。
   不要按人群或情境做分类式切分（例如“哪些人能……哪些人不能……”“同样是……为什么……”），几个问题不能其实是同一个意思。
   只回答一个问题也可以；没有合适的，就不要硬套。复用的问题，kind 按它的性质填。
7. 为 up 和 down 里的每个问题写 answer，即这一章自己怎样回答这个问题：
   - text：三到五句中文白话，先给这一章的回答，再说它靠什么支撑；只写这一章实际给出的，不补外部知识，也不用骨架里的话；
   - quote：最能支撑这个回答的一段原文（英文逐字，规则见下）；
   - alternative：这一章没有排除的另一种解释，一两句；没有就填空字符串；
   - reversal：出现什么情况会推翻这一章的回答，一句；说不出就填空字符串；
   - sections：这个回答依据第一部分的哪几节（1–3 个 R 编号，必须是你上面写出的 id）；
   - text 里的具体事实，必须出自 quote 所在的段落，或 sections 里那几节引用的段落。

第三部分 · 值得记住的点
{points}
{rules}
- 点的 basis 里的具体事实（数字、人名、案例）出自哪几段，就把这几段都列进 support_ids（最多 {max_support} 个）。
- 不要添加作者没有写过的细节；你自己的推断必须标明是推断（“由此推论”或“这是推测”），不要写成作者说的。
- 术语：Token 一律写 Token。

地图上已有的问题（编号 | 问题）：
{net_questions}

书名与章节：《{title}》
正文（每段前是段落编号{window_head}）：
{paragraphs}
"""


def build_prompt(prep, nq):
    """The book main prompt. `nq` = the 网's mechanism questions ([{mid, short, question, sentence}], podcast_reason_v4.net_questions): only mid and question text are shown."""
    inp, sk, t = prep['inp'], prep['skeleton'], targets(prep)
    points = POINTS.format(coverage_rule=COVERAGE_RULE, taste=v4.taste_block(), limit=POINT_QUOTE, max_support=v5.MAX_SUPPORT, max_points=MAX_POINTS, **t)
    net = '\n'.join(f"{q['mid']} | {pr.clean(q['question'])}" for q in nq) or v5.NO_NET
    text = PROMPT.format(sk_thesis=sk['thesis'], sk_role=sk['role'], sk_relation=sk['relation'], p0=prep['pages'][0], p1=prep['pages'][1], n_par=len(inp['paragraphs']), max_title=MAX_TITLE,
                         sec_lo=SECTIONS[0], sec_hi=SECTIONS[1], par_lo=PARAGRAPHS[0], par_hi=PARAGRAPHS[1], par_min=PARA_CHARS[0], par_max=PARA_CHARS[1], rubric=rr.RUBRIC,
                         max_new=v5.MAX_NEW_QUESTIONS, max_src=v5.MAX_SOURCE, max_support=v5.MAX_SUPPORT, points=points, rules=RULES, net_questions=net, title=inp['title'],
                         window_head=WINDOW_HEAD, paragraphs=windowed_block(prep))
    if not prep.get('paged', True):  # EPUB: say the page range is counted from length, not printed pages
        text = text.replace(f"第 {prep['pages'][0]}–{prep['pages'][1]} 页，", f"EPUB 无固定页码，按字数折算约 {prep['pages'][1] - prep['pages'][0] + 1} 页，", 1)
    return text


# ---------- the local citation check, English-aware ----------

_EN_UNITS = {w: i for i, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split())}
_EN_TENS = {w: 10 * i for i, w in enumerate('zero ten twenty thirty forty fifty sixty seventy eighty ninety'.split()) if i >= 2}
_EN_SCALE = {'hundred': 100, 'thousand': 1000, 'million': 10 ** 6, 'billion': 10 ** 9, 'trillion': 10 ** 12}
_RE_EN_NUM = re.compile(r'\b(?:(' + '|'.join(sorted({**_EN_UNITS, **_EN_TENS}, key=len, reverse=True)) + r')(?:[- ](one|two|three|four|five|six|seven|eight|nine))?)\b(?:\s+(hundred|thousand|million|billion|trillion))?')
_RE_DIGIT_SCALE = re.compile(r'(\d+(?:\.\d+)?)\s*(hundred|thousand|million|billion|trillion)')


def english_values(text):
    """The integer values written as English words (three, twenty-five, three million) or as digits with a scale word (3 million) in a lower-cased paragraph."""
    out = set()
    for a, b, s in _RE_EN_NUM.findall(text):
        v = _EN_UNITS.get(a, _EN_TENS.get(a, 0)) + (_EN_UNITS.get(b, 0) if b else 0)
        out.add(v * _EN_SCALE[s] if s else v)
    for n, s in _RE_DIGIT_SCALE.findall(text):
        out.add(int(round(float(n) * _EN_SCALE[s])))
    return out


class BookCites(v5._Cites):
    """v5's check over the chapter's paragraphs, with two changes for an English source: (1) a Latin word is matched as a whole word in the paragraph with its spaces kept (v5 strips
    all whitespace first, which glues English words into one run); (2) a number the interpretation writes as 3 or 三个 also matches the same value written in English words."""
    def __init__(self, prep, names):
        super().__init__(prep, names)
        self.en = {p: english_values(t) for p, t in self.text.items()}
        self.spaced = {p: ' '.join(unicodedata.normalize('NFKC', t or '').lower().split()) for p, t in prep['shown'].items()}

    def has(self, tok, p):
        k, v = tok
        if k == 'latin': return re.search(r'(?<![a-z])' + re.escape(v) + r'(?![a-z])', self.spaced[p]) is not None
        if super().has(tok, p): return True
        if k == 'num' and '.' not in v: return int(v) in self.en[p]
        if k == 'cn':
            c = v5._core(v).rstrip('多几')
            n = v5.cn_value(c) if c else None
            return n is not None and n >= 2 and n in self.en[p]
        return False


_hard_tokens = v5.hard_tokens
_ID = re.compile(r'pg\d{3}-\d{3}')


def hard_tokens(text, names=()):
    """v5.hard_tokens with a book paragraph id written into the text (pg019-003) taken out first (it is a reference, not a fact), and every Latin word its own token
    (v5 glues the words of an English phrase together because it strips whitespace before looking)."""
    text = _ID.sub(' ', text or '')
    out = [t for t in _hard_tokens(text, names) if t[0] != 'latin']
    for w in re.findall(r'[a-z]{2,}', re.sub(r'\bp\d{2,}\b', ' ', unicodedata.normalize('NFKC', text).lower())):
        if ('latin', w) not in out: out.append(('latin', w))
    return out


@contextlib.contextmanager
def book_rules():
    """The book's differences inside podcast_deep_v4 / v5, for the duration of the block only: a point's quote may be a whole sentence (v4.MAX_QUOTE 120 -> POINT_QUOTE),
    the citation check uses BookCites and ignores paragraph ids. Restored on exit."""
    old = (v4.MAX_QUOTE, v5._Cites, v5.hard_tokens)
    v4.MAX_QUOTE, v5._Cites, v5.hard_tokens = POINT_QUOTE, BookCites, hard_tokens
    try: yield
    finally: v4.MAX_QUOTE, v5._Cites, v5.hard_tokens = old


# ---------- validation (0 Token) ----------

def validate(out, prep, item=None, net_qs=()):
    """v5.validate (quotes verbatim, citation check with repairs and flags, v4's own point validation, person-subject flags) under the book's rules, plus the page of every paragraph
    a unit cites and the 10-page windows without a point. `prep` = prepare()."""
    with book_rules():
        v = v5.validate(out, prep, item, net_qs)
    v['uncovered_windows'] = uncovered_pages(v, prep)
    v['pages'] = pages_of(v, prep)
    return v


def cited_ids(v):
    ids = {p for s in v['sections'] for q in s['paragraphs'] for p in q['source_paragraphs'] + q.get('context_paragraphs', [])} | {x['paragraph_id'] for x in v['points']}
    for x in v['points']: ids |= set(x['support_ids'])
    for n in v['up'] + v['down']: ids |= {n['answer']['quote']['paragraph_id'], *n['answer'].get('extra_paragraphs', [])}
    for c in v['solutions']: ids |= {q['paragraph_id'] for q in c['quotes']} | set(c.get('extra_paragraphs', []))
    ids |= {x['paragraph_id'] for x in v.get('inventory') or [] if x.get('paragraph_id')}  # 12-10 E4: the inventory quotes too (pg267-032 was cited there only)
    return ids


def pages_of(v, prep):
    """{paragraph id: PDF page} for every paragraph the output cites."""
    if not prep.get('paged', True): return {}
    return {p: prep['meta'][p]['page'] for p in sorted(cited_ids(v)) if p in prep['meta']}


# ---------- the record and the card ----------

def build_record(prep, item, source_revision, v, usage, model, check):
    rec = v5.build_record(prep, item, source_revision, v, usage, model, check)
    ch = prep['chapter']
    rec.update(contract=CONTRACT, version=CONTRACT, origin=ORIGIN, pages=pages_of(v, prep), chapter={k: ch[k] for k in ('edition', 'chapter_id', 'number', 'title', 'pages')},
               skeleton={k: prep['skeleton'][k] for k in ('file', 'support')},
               note='作者论证的重建、解法、问题与要点出自同一次阅读（书的英文原文），都是 AI 解读；未经你确认。书章 v1 实验记录，没有接入产品。')
    return rec


def build_card(prep, item, source_revision, v, model, check):
    card = v5.build_card(prep, item, source_revision, v, model, check)
    card.update(origin=ORIGIN, contract=CONTRACT)
    for x in card['points']: x['page'] = prep['meta'][x['paragraph_id']]['page'] if prep.get('paged', True) else None
    return card


# ---------- the run ----------

def plan(root, item, out_dir):
    """Dry run: build the input and the prompt, write them under out_dir/new/, return the per-call estimates. No model call; nothing is written under root."""
    prep = prepare(root, item)
    nq = pr.net_questions(root)
    with english_estimate():
        prompt = build_prompt(prep, nq)
        model = L.model_choice(root)
        main = ad.estimate(prompt)
        t = targets(prep)
        mean = sum(len(x) for x in prep['shown'].values()) // max(1, len(prep['shown']))
        n_exp = math.ceil((t['points_lo'] + t['points_hi']) / 2)
        head = len(v4.V4_CHECK)   # the check prompt is built from the real points after the main call
        check_exp = 10500 + int(0.72 * (head + n_exp * 400) + 0.26 * n_exp * 2.5 * mean)    # an expected point: ~400 CJK characters of text, its quote paragraph and ~1.5 support paragraphs
        check_worst = 10500 + int(0.72 * (head + MAX_POINTS * 400) + 0.26 * MAX_POINTS * (1 + v5.MAX_SUPPORT) * mean)
    calls = [{'step': STEP_MAIN, 'model': model, 'estimate': main, 'estimate_product_formula': _PRODUCT_ESTIMATE(prompt), 'exact': True, 'output_nominal': NOMINAL_OUTPUT},
             {'step': STEP_CHECK, 'model': CHECK_MODEL, 'estimate': check_exp, 'estimate_worst': check_worst, 'exact': False, 'output_nominal': 3000}]
    d = Path(out_dir) / 'new'
    v4._save(d / 'input.json', {'key': prep['inp']['key'], 'title': prep['inp']['title'], 'chapter': prep['chapter'], 'pages': prep['pages'], 'paragraphs': prep['inp']['paragraphs'],
                                'paragraph_pages': {p: m['page'] for p, m in prep['meta'].items()}, 'skeleton': prep['skeleton'], 'targets': t, 'net_questions': nq})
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
    with english_estimate():
        p = p or plan(root, item, out_dir)
        d = Path(out_dir) / 'new'
        est = p['calls'][0]['estimate']
        if est > MAX_INPUT: raise ValueError(f'预计输入约 {est} Token，超过单次 {MAX_INPUT} 的上限；未调用模型。')
        meter = v4.Meter(root, call or v4.default_call(), 'book-v1')
        prior = v4._load(d / 'usage.json') or []
        try:
            raw = None if force else v4._load(d / 'raw-main.json')
            if raw is None:
                raw = meter(item['_key'], STEP_MAIN, p['prompt'], SCHEMA, p['calls'][0]['model'])
                v4._save(d / 'raw-main.json', raw)
        finally:
            v4._save(d / 'usage.json', v4.merge_usage(prior, meter.usage))
        v = validate(raw, p['prep'], item, p['net'])
        v['visible'] = []
        if force and (d / 'raw-check.json').is_file(): (d / 'raw-check.json').unlink()   # a check of an earlier main output does not belong to a new one
        usage = _finish(out_dir, p, item, v, meter.usage, prior, p['calls'][0]['model'], 'PENDING')
    return {'validated': v, 'usage': usage, 'plan': p}


def step_check(root, item, out_dir, call=None, force=False, p=None):
    """v4's tier check on the kept points (stored raw output reused unless force). Needs the stored main output; no point left means no call."""
    with english_estimate():
        p = p or plan(root, item, out_dir)
        d = Path(out_dir) / 'new'
        raw = v4._load(d / 'raw-main.json')
        if raw is None: raise ValueError('没有主调用的结果；先运行 main 步骤。未调用模型。')
        v = validate(raw, p['prep'], item, p['net'])
        meter = v4.Meter(root, call or v4.default_call(), 'book-v1')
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


# ---------- the product path (12-09): 开始读透这一章 ----------
# One explicit click per chapter. The record is the experiment's (same prompt, schema, validation, tier check, English-aware estimate gate, ledger, daily cap and run folders under
# reading-records/runs/), marked contract 'book-chapter-v1' / marker AI_INTERPRETATION and written where every reading record lives (reading-records/<slug>.json, an earlier one first
# copied to reading-records/history/). The chapter's card is written to youdianyisi/cards. The key is added to youdianyisi/dutou-pending.json, so the NEXT Update my brief attaches the
# chapter's points to the net (net.attach); Update itself never reads a book and never calls generate_chapter.

PRODUCT = 'book-chapter-v1'
NEED_RECORD = '这一章已经读透；要重新读透请明确选择重新生成。未调用模型。'
NO_SKELETON = {'thesis': '（这本书没有全书骨架，没有全书上下文可给）', 'role': '（未知）', 'relation': '（未知）', 'file': None, 'support': {'thesis': None, 'chapter': None}}
SKELETON_ESTIMATE = 42000   # Token, the measured whole-book skeleton call (41,934)


def is_body(row):
    """A chapter row of the book map that is reading matter (not title page, copyright, dedication, photos, licence, front matter)."""
    t = str(row.get('chapter_title') or row.get('title') or '')
    return not row.get('auxiliary') and not re.match(r'^(front matter|the full project gutenberg)', t, re.I) or bool(re.match(r'^\d', t))


def _load_map(root, book):
    if isinstance(book, dict): return book
    p = map_path(root, book)
    if not p.is_file(): raise ValueError('这本书不在资料库里；未调用模型。')
    return json.loads(p.read_text())


def chapter_row(bmap, chapter):
    """The map row of a chapter given by its item key ('book:book-…') or its chapter id."""
    row = next((c for c in bmap['chapters'] if chapter in (c.get('item'), c.get('chapter_id'))), None)
    if row is None: raise ValueError('这一章不在这本书里；未调用模型。')
    return row


def chapter_item_for(root, book, chapter):
    """The stored chapter item with the keys the call path needs; _revision is the chapter's own source_revision from the book map. Read only."""
    bmap = _load_map(root, book)
    row = chapter_row(bmap, chapter)
    if not is_body(row): raise ValueError('这一部分不是正文，不读透；未调用模型。')
    item = json.loads((Path(root) / 'imports' / 'book' / (row['chapter_id'] + '.json')).read_text())
    title = str(row.get('chapter_title') or '')
    m = re.match(r'^(\d+)\s', title)
    pages = [row.get('page_start'), row.get('page_end')]
    item['_key'] = row['item']
    from source_locations import revision   # the same value the Reader and /api/books give the chapter (its stored import, without underscore keys)
    item['_revision'] = row.get('source_revision') or revision(item)
    item['_chapter'] = {'edition': bmap['edition_sha256'], 'chapter_id': row['chapter_id'], 'number': m.group(1) if m else '', 'title': title, 'pages': pages, 'book_title': bmap['title']}
    return item


def has_skeleton(root, edition):
    d = Path(root) / 'books' / 'skeletons' / edition
    return d.is_dir() and any(d.glob('2026*.json'))


def prepare_product(root, item):
    """prepare() for a chapter of any book: a book without a stored skeleton reads with NO_SKELETON (the prompt says so; no invented context)."""
    ch = item['_chapter']
    sk = None
    if has_skeleton(root, ch['edition']):
        try: sk = skeleton_context(root, ch['chapter_id'], ch['edition'])
        except ValueError: sk = None
    return prepare(root, item, skeleton=sk or NO_SKELETON)


def chapter_chars(root, row):
    p = Path(root) / 'imports' / 'book' / (row['chapter_id'] + '.json')
    try: return len(json.loads(p.read_text())['content']['text'])
    except Exception: return (row.get('paragraphs') or 0) * 400


def chapter_estimate(chars):
    """The number the start card shows (研读 button, 约 N 万 Token): main 15,000 + characters / 4, check 22,000. The real gate (generate_chapter) uses the built prompt."""
    main = 15000 + chars // 4
    return {'main': main, 'check': 22000, 'total': main + 22000}


def chapters_view(root, edition):
    """GET /api/book-chapters/<edition>: per chapter of the map, whether it is reading matter, its size, the start-card estimate and the state of its 读透 (record + visible points).
    Read only; no model."""
    bmap = _load_map(root, edition)
    out = []
    for row in sorted(bmap['chapters'], key=lambda c: c.get('order', 0)):
        rec = L.read_json(L.record_path(root, row['item']), None)
        card = st.read_json(cards.card_path(root, row['item']))
        body = is_body(row)
        chars = chapter_chars(root, row)
        read = bool(rec) and rec.get('contract') == PRODUCT
        out.append({'item': row['item'], 'chapter_id': row['chapter_id'], 'title': row.get('chapter_title'), 'order': row.get('order', 0), 'body': body, 'chars': chars,
                    'pages': [row.get('page_start'), row.get('page_end')], 'paragraphs': row.get('paragraphs') or 0, 'estimate': chapter_estimate(chars) if body else None,
                    'read': read, 'running': row['item'] in L.RUNNING, 'generated_at': rec.get('generated_at') if read else None,
                    'points': len(cards.visible_points(card)) if read and card else 0})
    return {'edition': edition if isinstance(edition, str) else bmap['edition_sha256'], 'has_skeleton': has_skeleton(root, bmap['edition_sha256']), 'skeleton_estimate': SKELETON_ESTIMATE, 'chapters': out}


def build_record_product(prep, item, source_revision, v, usage, model, check):
    rec = v5.build_record(prep, item, source_revision, v, usage, model, check, production=True)
    ch = prep['chapter']
    rec.update(contract=PRODUCT, version=PRODUCT, pages=pages_of(v, prep), chapter={k: ch[k] for k in ('edition', 'chapter_id', 'number', 'title', 'pages')},
               skeleton={k: prep['skeleton'][k] for k in ('file', 'support')},
               note='作者论证的重建、解法、问题与要点出自同一次阅读（书的英文原文），都是 AI 解读；未经你确认。')
    return rec


def build_card_product(prep, item, source_revision, v, model, check):
    card = v5.build_card(prep, item, source_revision, v, model, check, production=True)
    card.update(origin=PRODUCT, contract=PRODUCT)
    for x in card['points']:
        x['page'] = prep['meta'][x['paragraph_id']]['page'] if prep.get('paged', True) else None
        x['sid'] = re.sub(r'-v5([0-9a-f]{4})-(\d+)$', r'-b1\1-\2', x['sid'])   # the card's point ids say book chapter, not podcast
    return card


def keep_pending(root, key):
    """The next Update my brief attaches this chapter's points (youdianyisi_dutou: pending keys ride along with the picks)."""
    import youdianyisi_dutou as yd
    yd._save_pending(root, yd.pending_keys(root) + [key])


def write_product(root, prep, item, source_revision, v, usage, model, check, imported=None):
    """Record (an earlier one first to reading-records/history/), card (an earlier one first to youdianyisi/cards-history/), card index. Nothing is deleted. Returns (record, card)."""
    key = prep['inp']['key']
    rec = build_record_product(prep, item, source_revision, v, usage, model, check)
    card = build_card_product(prep, item, source_revision, v, model, check)
    if imported: rec.update(imported)
    L.keep_history(root, key, L.read_json(L.record_path(root, key), None))
    v5.keep_card_history(root, key)
    L.write_json(L.record_path(root, key), rec)
    st.write_json(cards.card_path(root, key), card)
    cards.rebuild_index(root)
    return rec, card


def generate_chapter(root, book, chapter, regenerate=False, invoke=None, source_revision=None):
    """开始读透这一章: main call, validation, v4 tier check = 2 calls, only on the user's click. Refusals (no model call): a non-body part, a changed revision, a chapter already read
    without an explicit regenerate, a chapter already running, an input above the cap. A failed main call writes nothing; a failed tier check keeps the record and an unchecked card
    (nothing visible). On success the key joins dutou-pending.json. Returns the record."""
    item = chapter_item_for(root, book, chapter)
    key = item['_key']
    if source_revision and item['_revision'] != source_revision: raise L.Stale('这一章的版本已变化，请刷新后重试；未调用模型。')
    prep = prepare_product(root, item)
    old = L.read_json(L.record_path(root, key), None)
    if old and old.get('contract') == PRODUCT and old.get('source_revision') == item['_revision'] and not regenerate: raise ValueError(NEED_RECORD)
    with L.LOCK:
        if key in L.RUNNING: raise ValueError('这一章正在读透。')
        L.RUNNING.add(key)
    try:
        with english_estimate():
            model = L.model_choice(root)
            nq = pr.net_questions(root)
            prompt = build_prompt(prep, nq)
            L.input_estimate(prompt, limit=MAX_INPUT)
            meter = v4.Meter(root, v4.default_call(invoke), PRODUCT)
            dropped_images = L.image_count(root, item) if model in L.HTTP_MODELS else 0
            media = {'image_count_dropped': dropped_images} if model in L.HTTP_MODELS else {}
            raw = meter(key, STEP_MAIN, prompt, SCHEMA, model, **media)
            v = validate(raw, prep, item, nq)
            L.disclose_images(v, dropped_images)
            check = 'DONE'
            if v['points']:
                try: v4.apply_check(v, meter(key, STEP_CHECK, v4.check_prompt(v, prep), v4.CHECK_SCHEMA, model if model in L.HTTP_MODELS else CHECK_MODEL))
                except L.OutputLength: raise
                except Exception as ex:
                    check = 'FAILED: ' + str(ex)[:120]; v['visible'] = []
            else: v['visible'] = []
            rec, _ = write_product(root, prep, item, item['_revision'], v, meter.usage, model, check)
        keep_pending(root, key)
        return rec
    finally:
        with L.LOCK: L.RUNNING.discard(key)
