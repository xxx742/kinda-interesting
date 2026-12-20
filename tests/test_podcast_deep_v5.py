"""12-08 podcast 读透 v5 (one main call over the full transcript) and its runner. Mocks only; no model is ever called."""
from paths import DATA_ROOT, RESEARCH_ROOT
import importlib.util, json, random, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
import podcast_deep_v4 as v4
import podcast_deep_v5 as v5
import podcast_reason_v4 as pr
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_store as st

_spec = importlib.util.spec_from_file_location('v5_run', RESEARCH_ROOT / 'dec08-v5' / 'run.py')
HAS_RESEARCH_RUNNER = Path(_spec.origin).is_file()
if HAS_RESEARCH_RUNNER:
    sys.path.insert(0, str(RESEARCH_ROOT / 'dec07-exp'))
    import harness as h
    runner = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(runner)

N = 40
NET_Q = '为什么越是被看重的东西，人们越怀疑它？'


def sentence(i): return f'第{i}段的内容是这样的，说话人在这里讲了一个很长的例子，用来说明机制{i}如何起作用，数据是{i * 7}个。'


def make_item():
    segs = [{'id': 'seg-%05d' % (i + 1), 'start_ms': i * 60000, 'end_ms': i * 60000 + 50000, 'text': sentence(i + 1)} for i in range(N)]
    return {'_key': 'Xiaoyuzhou:synthetic', 'kind': 'episode', 'title': '合成的一期', '_transcript_status': {'valid': True}, '_revision': 'dec08-v5', 'transcript': {'text_sha256': 'c' * 64, 'segments': segs},
            'content': {'text': '\n'.join(s['text'] for s in segs)}, 'audio': {'duration_ms': N * 60000}, 'podcast': {'description': '节目简介'}}


def tree(root): return sorted((str(p.relative_to(root)), p.stat().st_size) for p in Path(root).rglob('*') if p.is_file())


def q(pid, n=20): return {'paragraph_id': pid, 'quote': sentence(int(pid[1:]))[:n]}


def ans(pid, secs=('R1',)): return {'text': '回答的白话', 'quote': q(pid), 'alternative': '另一种解释', 'reversal': '反转条件', 'sections': list(secs)}


def sol(title, pid, asks=('甲问？', '乙问？'), secs=('R1',)):
    return {'solution': title, 'gist': '要点', 'when': '什么时候', 'check': {'q': '先判断什么？', 'yes': '是', 'no': '否', 'basis': 'author'}, 'ask': list(asks), 'overturns': '推翻的前提', 'why': '诊断',
            'question': 'D1', 'sections': list(secs), 'quotes': [q(pid)], 'examples': ['例子'], 'warned': ''}


def point(pid, **kw):
    return {'kind': '新机制', 'this_source': f'{pid}是一个机制', 'basis': '一个例子', 'basis_kind': '案例', 'who': ['甲'], 'exchange': '', 'paragraph_id': pid, 'quote': q(pid, 24)['quote'], 'support_ids': [], **kw}


def section(i, pid, heading='被看重的东西越稀缺，旁人越倾向怀疑它的来路'):
    text = '说话人先给出判断，再用例子说明依据；这是论证的重建。' * 5
    return {'id': f'R{i}', 'heading': heading, 'paragraphs': [{'text': text, 'source_paragraphs': [pid, 'P099']}, {'text': text, 'source_paragraphs': [pid]}]}


def good_output():
    return {'thesis': {'title': '约束条件而不是个人意愿决定了走向', 'text': '这一集的核心判断。'},
            'sections': [section(1, 'P001'), section(2, 'P010'), section(3, 'P020'), section(4, 'P030')], 'boundary': '没有证明什么。',
            'up': [{'ref': 'M01', 'text': 'x', 'why': '因为', 'answer': ans('P003')}],
            'down': [{'ref': '', 'text': '是甲还是乙？', 'kind': '竞争解释', 'why': '因为', 'answer': ans('P010', ('R2',))}],
            'inventory': [{'paragraph_id': 'P003', 'quote': q('P003')['quote'], 'kind': '做法', 'note': '一句'}, {'paragraph_id': 'P003', 'quote': '编造的原文', 'kind': '做法', 'note': '一句'}],
            'solutions': [sol('换掉一个问法', 'P003'), sol('没有原话的卡', 'P010')],
            'points': [point('P003'), point('P010'), point('P030'), point('P035', quote='不是逐字的引文')]}


def check_output(prompt):
    sids = [l.split('《')[0].replace('## ', '') for l in prompt.splitlines() if l.startswith('## V')]
    return {'items': [{'sid': s, 'tier': '有意思' if i < 2 else '不要', 'supported': True, 'why': '因为'} for i, s in enumerate(sids)]}


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.tmp = Path(t.name); self.root = self.tmp / 'v5-root'; self.out = self.tmp / 'out'
        self.root.mkdir(); self.item = make_item()
        from test_youdianyisi_net2 import qualifying_members
        st.write_json(st.path(self.root, 'net.json'), {'marker': 'AI_INTERPRETATION', 'mechanisms': [
            {'mid': 'M01', 'sentence': '一个机制的一句话', 'question': NET_Q, 'specific': True, 'members': qualifying_members('M01'), 'qualified': True}, {'mid': 'M02', 'sentence': '另一个机制', 'question': '另一个问题？', 'specific': True, 'members': qualifying_members('M02'), 'qualified': True},
            {'mid': 'M03', 'sentence': '不合格', 'question': '不合格的问题？', 'qualified': False}]})
        st.write_json(st.path(self.root, 'short_names.json'), {'M01': '看重与怀疑'})
        self.calls = []

    def call(self, out=None, chk=None):
        def call(root, key, step, prompt, schema, model=None):
            self.calls.append({'step': step, 'prompt': prompt, 'schema': schema, 'model': model})
            return (out if step == v5.STEP_MAIN else chk or check_output(prompt)), 'sol61'
        return call

    def plan(self):
        with patch.object(L, 'model_choice', return_value='sol61'): return v5.plan(self.root, self.item, self.out)

    def run_v5(self, out=None, **kw):
        with patch.object(L, 'model_choice', return_value='sol61'): return v5.run(self.root, self.item, self.out, call=self.call(out or good_output()), **kw)


class Prompt(Base):
    def test_prompt_has_thesis_headings_boundary_solutions_questions_points_in_that_order(self):
        pt = self.plan()['prompt']
        order = [pt.index(x) for x in ('1. thesis', '2. sections', '3. boundary', '4a. inventory', '4b. solutions', '5. up', '6. down', '7. 为 up 和 down', '8. points', '地图上已有的问题（编号 | 问题）：', '正文（每段前是段落编号')]
        self.assertEqual(order, sorted(order))
        for s in ('一句完整的判断句', '不超过 40 个字', '没有共同的中心论点', '共同指向的那个机制', '付宇为什么在 ChatGPT 爆火时离开', '不以人名、节目名、公司名为主语', '150–300 字', '对谈要写清是谁说的、谁接话或反驳'):
            self.assertIn(s, pt, s)
        self.assertIn(v5.rr.RUBRIC, pt)
        self.assertNotIn('{', pt); self.assertNotIn('词元', pt)

    def test_candidate_questions_are_the_nets_mechanism_questions_by_mid_and_text_only(self):
        pt = self.plan()['prompt']
        self.assertIn(f'M01 | {NET_Q}', pt); self.assertIn('M02 | 另一个问题？', pt)
        self.assertNotIn('M03', pt); self.assertNotIn('不合格的问题', pt)   # an unqualified mechanism is not offered
        self.assertNotIn('一个机制的一句话', pt)                                # the sentence behind the question is not sent
        for old in ('常驻问题', '候选问题', '地图上已有的上层问题', '地图上已有的子问题'): self.assertNotIn(old, pt)
        self.assertIn('话题重合不算', pt); self.assertIn('最多 2 个', pt)

    def test_the_points_block_is_v4s_own_text(self):
        pt = self.plan()['prompt']
        t = v4.targets(40)
        want = v5.points_block().format(coverage_rule=v4.COVERAGE_RULE, taste=v4.taste_block(), limit=v4.MAX_QUOTE, max_support=v5.MAX_SUPPORT, max_points=v4.MAX_POINTS, label_rule='', **{k: t[k] for k in ('points_lo', 'points_hi')})
        self.assertIn(want, pt)
        a, b = v4.PROMPT.find('3. points：'), v4.PROMPT.find('标题：《')
        self.assertEqual(v4.PROMPT[a:b].replace('3. points：', '', 1).strip().split('\n')[1:], v5.points_block().replace('8. points：', '', 1).strip().split('\n')[1:])

    def test_citation_rules_of_the_12_09_rerun_are_in_the_prompt(self):
        pt = self.plan()['prompt']
        for x in ('必须列出这段里每一个具体事实（数字、人名、地名、机构、案例、引用的原话）所出自的全部段落编号', '最多 10 个', '相邻的段落里，那一段也要列',
                  'gist、when、examples、warned 里的具体事实，必须出自这张卡 quotes 所在的段落，或 sections 里那几节引用的段落',
                  'text 里的具体事实，必须出自 quote 所在的段落，或 sections 里那几节引用的段落',
                  '点的 basis 里的具体事实（数字、人名、案例）出自哪几段，就把这几段都列进 support_ids（最多 5 个）',
                  '不要添加说话人没有说过的细节；你自己的推断必须标明是推断（“由此推论”或“这是推测”），不要写成某位说话人说的'):
            self.assertIn(x, pt, x)
        self.assertIn('support_ids：这一点还依赖的其他段落编号（最多 5 个', pt)   # v4's own line, with v5's cap
        self.assertNotIn('最多 6 个', pt); self.assertNotIn('词元', pt)

    def test_the_transcript_preparation_is_v4s(self):
        p = self.plan(); pt = p['prompt']
        self.assertIn(v4.windowed_block(p['prep']), pt)
        self.assertIn('【0:00–10:00】', pt); self.assertIn('发布方简介', pt) if p['prep']['inp'].get('show_notes') else None
        self.assertEqual((self.out / 'new' / 'prompt-main.txt').read_text(), pt)

    def test_plan_writes_nothing_under_root_and_estimates_both_calls(self):
        before = tree(self.root); p = self.plan()
        self.assertEqual(tree(self.root), before)
        self.assertEqual([c['step'] for c in p['calls']], [v5.STEP_MAIN, v5.STEP_CHECK]); self.assertEqual(p['calls'][1]['model'], v4.CHECK_MODEL)
        self.assertEqual(p['calls'][0]['estimate'], v5.ad.estimate(p['prompt']))


class Schema(unittest.TestCase):
    def walk(self, s, path='$'):
        if s.get('type') == 'object':
            self.assertIs(s.get('additionalProperties'), False, path)
            self.assertEqual(sorted(s.get('required', [])), sorted(s['properties']), path)
            for k, v in s['properties'].items(): self.walk(v, f'{path}.{k}')
        if s.get('type') == 'array': self.walk(s['items'], path + '[]')

    def test_strict_json_schema_everywhere(self):
        self.walk(v5.SCHEMA)
        self.assertEqual(sorted(v5.SCHEMA['required']), ['boundary', 'down', 'inventory', 'points', 'sections', 'solutions', 'thesis', 'up'])

    def test_counts_in_the_schema_follow_the_brief(self):
        p = v5.SCHEMA['properties']
        self.assertEqual((p['sections']['minItems'], p['sections']['maxItems']), (4, 8))
        self.assertEqual((p['sections']['items']['properties']['paragraphs']['minItems'], p['sections']['items']['properties']['paragraphs']['maxItems']), (2, 3))
        self.assertEqual((p['up']['minItems'], p['up']['maxItems']), (0, 2))
        self.assertEqual(p['points']['items'], v5.POINT)
        # 12-09: complete citations, more room. Section paragraphs 10 (was 6), point support 5 (v4 keeps 3); v4's own schema is untouched
        self.assertEqual(p['sections']['items']['properties']['paragraphs']['items']['properties']['source_paragraphs']['maxItems'], 10)
        self.assertEqual(v5.POINT['properties']['support_ids']['maxItems'], 5); self.assertEqual(v4.POINT['properties']['support_ids']['maxItems'], 3)
        a = json.loads(json.dumps(v5.POINT)); a['properties']['support_ids']['maxItems'] = 3; self.assertEqual(a, v4.POINT)


class Validate(Base):
    def val(self, out):
        p = self.plan(); return v5.validate(out, p['prep'], self.item, p['net']), p

    def test_good_output_is_kept_and_shaped_like_a_v3_record(self):
        v, _ = self.val(good_output())
        self.assertEqual([s['id'] for s in v['sections']], ['R1', 'R2', 'R3', 'R4'])
        self.assertEqual(v['sections'][0]['paragraphs'][0]['source_paragraphs'], ['P001'])   # P099 does not exist
        self.assertEqual(v['counts']['source_paragraphs_dropped'], 4)
        self.assertEqual([(n['qid'], n['reused'], n['text']) for n in v['up']], [('M01', True, NET_Q)])   # the net's own text, not the model's
        self.assertEqual([(n['qid'], n['reused']) for n in v['down']], [('D1', False)])
        self.assertEqual(len(v['inventory']), 1)                                   # the invented quote is out
        self.assertEqual([c['solution'] for c in v['solutions']], ['换掉一个问法', '没有原话的卡'])
        self.assertEqual(v['solutions'][0]['qid'], 'D1')
        self.assertEqual(len(v['points']), 3); self.assertEqual(v['offered'], 4); self.assertEqual(len(v['dropped_points']), 1)

    def test_an_answer_with_a_quote_that_is_not_verbatim_is_dropped_and_recorded(self):
        o = good_output(); o['down'][0]['answer']['quote'] = {'paragraph_id': 'P010', 'quote': '不是原文里的一句话'}
        v, _ = self.val(o)
        self.assertEqual(v['down'], []); self.assertTrue(any(d['why'].startswith('quote not verbatim') and d['where'] == 'down D1' for d in v['dropped']))

    def test_section_refs_in_an_answer_must_exist(self):
        o = good_output(); o['up'][0]['answer']['sections'] = ['R9']
        v, _ = self.val(o)
        self.assertEqual(v['up'][0]['answer']['sections'], []); self.assertEqual(v['counts']['section_refs_dropped'], 1); self.assertEqual(v['counts']['answers_without_thread'], 1)

    def test_up_ref_must_be_a_net_question_and_a_question_is_used_once(self):
        o = good_output(); o['up'].append({'ref': 'M99', 'text': '凭空', 'why': 'x', 'answer': ans('P003')}); o['up'].append({'ref': 'M01', 'text': 'x', 'why': 'x', 'answer': ans('P004')})
        o['down'].append({'ref': 'M01', 'text': 'x', 'kind': '决定因素', 'why': 'x', 'answer': ans('P005')})
        o['down'].append({'ref': 'M02', 'text': 'x', 'kind': '决定因素', 'why': 'x', 'answer': ans('P006')})
        v, _ = self.val(o)
        self.assertEqual([n['qid'] for n in v['up']], ['M01']); self.assertEqual([n['qid'] for n in v['down']], ['D1', 'M02'])
        whys = [d['why'] for d in v['dropped']]
        self.assertIn('ref is not one of the 网 questions', whys); self.assertEqual(whys.count('question already used'), 2)

    def test_at_most_two_new_questions(self):
        o = good_output()
        for i in range(3): o['down'].append({'ref': '', 'text': f'新问题{i}？', 'kind': '决定因素', 'why': 'x', 'answer': ans('P011')})
        v, _ = self.val(o)
        self.assertEqual(v['counts']['new_questions'], 2); self.assertEqual(len(v['down']), 2)
        self.assertTrue(any('more than 2 new questions' in d['why'] for d in v['dropped']))

    def test_solution_ask_and_section_rules_come_from_reading_record(self):
        o = good_output(); o['solutions'] = [sol('只有一个问句', 'P003', asks=('甲问？', '先做这件事')), sol('节不存在', 'P003', secs=('R9',))]
        v, _ = self.val(o)
        self.assertEqual(v['solutions'], []); self.assertEqual(v['counts']['solutions_dropped'], 2)

    def test_person_subject_flag_covers_the_thesis_title_and_the_headings(self):
        names = pr.person_names(self.plan()['prep'], self.item)
        self.assertEqual(pr.person_subject('合成的一期里的判断', names), '合成的一期')
        o = good_output(); o['thesis']['title'] = '合成的一期证明了什么'; o['sections'][1]['heading'] = '合成的一期的第二节'
        v, _ = self.val(o)
        self.assertEqual([f['where'] for f in v['person_flags']], ['thesis title', 'heading R2']); self.assertEqual(v['counts']['person_subject_flags'], 2)
        v, _ = self.val(good_output()); self.assertEqual(v['person_flags'], [])

    def test_title_length_is_recorded_not_enforced(self):
        o = good_output(); o['thesis']['title'] = '长' * 41
        v, _ = self.val(o)
        self.assertTrue(v['title_flags']['title_too_long']); self.assertEqual(v['thesis']['title'], '长' * 41)

    def test_duplicate_or_empty_section_ids_are_renumbered(self):
        o = good_output(); o['sections'][1]['id'] = 'R1'; o['sections'][2]['id'] = ''
        v, _ = self.val(o)
        self.assertEqual([s['id'] for s in v['sections']], ['R1', 'R2', 'R3', 'R4']); self.assertEqual(v['counts']['section_ids_renamed'], 2)


class Run(Base):
    def test_one_main_call_then_the_v4_check_and_everything_is_written_under_out_only(self):
        before = tree(self.root)
        r = self.run_v5()
        self.assertEqual([c['step'] for c in self.calls], [v5.STEP_MAIN, v4.STEP_CHECK])
        self.assertEqual(self.calls[0]['schema'], v5.SCHEMA); self.assertEqual(self.calls[1]['schema'], v4.CHECK_SCHEMA); self.assertEqual(self.calls[1]['model'], v4.CHECK_MODEL)
        self.assertEqual(self.calls[0]['model'], 'sol61')
        self.assertIn('V1《合成的一期》', self.calls[1]['prompt']); self.assertEqual(self.calls[1]['prompt'], v4.check_prompt(r['validated'], r['plan']['prep']))
        self.assertEqual(tree(self.root), before)   # nothing under the root (no reading-records, no cards)
        names = {p.name for p in (self.out / 'new').iterdir()}
        self.assertTrue({'input.json', 'prompt-main.txt', 'raw-main.json', 'prompt-check.txt', 'raw-check.json', 'validated.json', 'usage.json', 'record.json', 'card.json'} <= names)
        self.assertEqual(r['validated']['visible'], ['V1', 'V2'])

    def test_the_record_is_marked_and_has_the_shape_the_reader_reads(self):
        self.run_v5()
        rec = json.loads((self.out / 'new' / 'record.json').read_text())
        self.assertEqual((rec['contract'], rec['marker'], rec['origin'], rec['kind']), ('podcast-v5-trial', 'AI_INTERPRETATION', 'experiment', 'AI_INTERPRETATION'))
        for k in ('thesis', 'sections', 'boundary', 'up', 'down', 'inventory', 'solutions', 'points', 'questions'): self.assertIn(k, rec)
        self.assertEqual(rec['thesis']['title'], '约束条件而不是个人意愿决定了走向')   # a judgement sentence, not the episode title
        self.assertEqual(rec['points'], {'offered': 4, 'kept': 3, 'visible': 2, 'check': 'DONE'})
        self.assertEqual(rec['questions']['M01']['text'], NET_Q)
        self.assertEqual(set(rec['up'][0]), {'qid', 'reused', 'why', 'answer'}); self.assertIn('kind', rec['down'][0])
        self.assertEqual(rec['sections'][0]['speakers'], [])
        card = json.loads((self.out / 'new' / 'card.json').read_text())
        self.assertEqual((card['origin'], card['contract'], card['marker']), ('experiment', 'podcast-v5-trial', 'AI_INTERPRETATION')); self.assertEqual(len(card['points']), 3)

    def test_a_second_run_reuses_the_stored_outputs_and_pays_nothing(self):
        self.run_v5(); n = len(self.calls)
        self.run_v5(); self.assertEqual(len(self.calls), n)
        self.run_v5(force=True); self.assertEqual(len(self.calls), n + 2)

    def test_steps_are_separable_and_check_needs_the_main_output(self):
        p = self.plan()
        with self.assertRaises(ValueError): v5.step_check(self.root, self.item, self.out, call=self.call(), p=p)
        self.assertEqual(self.calls, [])
        v5.step_main(self.root, self.item, self.out, call=self.call(good_output()), p=p)
        self.assertEqual([c['step'] for c in self.calls], [v5.STEP_MAIN])
        self.assertEqual(json.loads((self.out / 'new' / 'record.json').read_text())['points']['check'], 'PENDING')
        v5.step_check(self.root, self.item, self.out, call=self.call(), p=p)
        self.assertEqual([c['step'] for c in self.calls], [v5.STEP_MAIN, v4.STEP_CHECK])
        self.assertEqual(json.loads((self.out / 'new' / 'record.json').read_text())['points']['check'], 'DONE')

    def test_no_kept_point_means_no_check_call(self):
        o = good_output(); o['points'] = [point('P035', quote='不是逐字的引文')]
        r = self.run_v5(o)
        self.assertEqual([c['step'] for c in self.calls], [v5.STEP_MAIN]); self.assertEqual(r['validated']['visible'], [])

    def test_a_prompt_over_the_input_cap_is_refused_before_any_call(self):
        with patch.object(L, 'MAX_INPUT', 1000), self.assertRaises(ValueError): self.run_v5()
        self.assertEqual(self.calls, [])

    def test_usage_has_one_row_per_call(self):
        r = self.run_v5()
        self.assertEqual([u['step'] for u in r['usage']], [v5.STEP_MAIN, v4.STEP_CHECK]); self.assertTrue(all(u['estimate'] for u in r['usage']))


# ---------- the runner ----------

def norm(**kw):
    base = {'title': None, 'overview': '概述', 'headings': ['一个判断'], 'up': [], 'down': [], 'solutions': [], 'points': [], 'source': 's'}
    return {**base, **kw}


def idea(i, version, covered, cat='S'): return {'id': f'{version}{cat}{i}', 'version': version, 'idea': f'想法{i}', 'covered': covered, 'note': ''}


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class Runner(unittest.TestCase):
    MAP = {'A': 'v5', 'B': 'old', 'C': 'v4'}

    def verdict(self):
        cov = lambda a, b, c: {'A': a, 'B': b, 'C': c}
        return {'ideas_solutions': [idea(1, 'B', cov('same', 'self', 'no')), idea(2, 'B', cov('equally_useful', 'self', 'no')), idea(3, 'B', cov('no', 'self', 'no')), idea(1, 'A', cov('self', 'same', 'no'))],
                'ideas_reasoning': [idea(1, 'B', cov('same', 'self', 'same'), 'R'), idea(2, 'B', cov('no', 'self', 'no'), 'R'), idea(1, 'C', cov('no', 'no', 'self'), 'R')],
                'unsupported_A': [{'statement': 's', 'why': 'w'}], 'unsupported_B': [{'statement': 's', 'why': 'w'}, {'statement': 't', 'why': 'w'}], 'unsupported_C': [],
                'statements': [{'version': 'A', 'kind': 'title', 'text': 't', 'subject': 'mechanism'}, {'version': 'A', 'kind': 'heading', 'text': 'h', 'subject': 'person_event'},
                               {'version': 'B', 'kind': 'heading', 'text': 'h', 'subject': 'person_event'}, {'version': 'C', 'kind': 'heading', 'text': 'h', 'subject': 'mechanism'}],
                'headline_verdicts': [{'version': 'A', 'judgement_sentence': True, 'why': ''}, {'version': 'B', 'judgement_sentence': True, 'why': ''}, {'version': 'C', 'judgement_sentence': False, 'why': '没有标题'}]}

    def test_assign_abc_is_a_permutation_and_random(self):
        seen = {tuple(runner.assign_abc(random.Random(i)).values()) for i in range(60)}
        self.assertEqual(len(seen), 6); self.assertTrue(all(sorted(s) == ['old', 'v4', 'v5'] for s in seen))
        self.assertEqual(sorted(runner.assign_abc()), ['A', 'B', 'C'])

    def test_score_maps_labels_to_versions_and_counts_old_coverage(self):
        s = runner.score_judge(self.verdict(), self.MAP)
        self.assertEqual((s['old']['solutions_ideas'], s['v5']['solutions_ideas'], s['v4']['solutions_ideas']), (3, 1, 0))
        self.assertEqual((s['v5']['solutions_old_covered'], s['v5']['solutions_old_total']), (2, 3)); self.assertAlmostEqual(s['v5']['solutions_share'], 2 / 3)
        self.assertEqual(s['v4']['solutions_old_covered'], 0)
        self.assertEqual((s['v5']['reasoning_old_covered'], s['v4']['reasoning_old_covered'], s['v5']['reasoning_old_total']), (1, 1, 2))
        self.assertEqual((s['v5']['unsupported'], s['old']['unsupported'], s['v4']['unsupported']), (1, 2, 0))
        self.assertEqual((s['v5']['person_event'], s['v5']['statements'], s['old']['person_event'], s['v4']['person_event']), (1, 2, 1, 0))
        self.assertEqual((s['v5']['headline_judgement'], s['v4']['headline_judgement']), (True, False))

    def test_the_prompt_is_blind_and_the_mapping_is_a_key_file(self):
        with tempfile.TemporaryDirectory() as t:
            prep = {'shown': {'P001': '一段原文' * 10}, 'meta': {'P001': {'start_ms': 0}}}
            norms = {'old': norm(title='旧的标题', points=[]), 'v4': norm(), 'v5': norm(title='新的判断', points=[{'this_source': '一个点', 'basis': '依据', 'paragraph_id': 'P001', 'quote': '一段原文'}])}
            calls = []
            def jcall(step, prompt, schema): calls.append((step, prompt, schema)); return self.verdict(), {'step': step, 'model': 'deepseek-flash', 'estimate': 1, 'input_tokens': 5, 'output_tokens': 2}
            r = runner.step_judge(prep, norms, t, jcall, rng=random.Random(1))
            self.assertEqual(len(calls), 1); self.assertIs(calls[0][2], runner.JUDGE_SCHEMA)
            d = Path(t) / 'judge'
            mapping = json.loads((d / 'mapping.json').read_text()); self.assertEqual(sorted(mapping.values()), ['old', 'v4', 'v5'])
            for word in ('旧版', 'v3', 'v4', 'v5', 'old', 'new'): self.assertNotIn(word, calls[0][1], word)
            for lab in 'ABC': self.assertEqual((d / f'text-{lab}.txt').read_text(), runner.render(norms[mapping[lab]]))
            self.assertIn('【A】\n' + runner.render(norms[mapping['A']]), calls[0][1])
            runner.step_judge(prep, norms, t, jcall, rng=random.Random(2)); self.assertEqual(len(calls), 1)   # the stored verdict is reused; the key does not change
            self.assertEqual(json.loads((d / 'mapping.json').read_text()), mapping)
            self.assertEqual(r['usage'][0]['step'], 'judge')

    def test_render_is_the_same_for_every_version(self):
        n = norm(title='一个判断', solutions=[{'solution': '解法', 'gist': '要点', 'when': '何时', 'quotes': [{'paragraph_id': 'P001', 'quote': 'q'}]}],
                 up=[{'text': '问', 'answer': {'text': '答', 'quote': {'paragraph_id': 'P001', 'quote': 'q'}, 'alternative': '另一种', 'reversal': '反转'}}],
                 points=[{'this_source': '点', 'basis': '据', 'paragraph_id': 'P001', 'quote': 'q'}])
        t = runner.render(n)
        for s in ('【标题】一个判断', '【各节标题】', '解法：解法', '要点：要点', '什么时候用：何时', '另一种解释：另一种', '反转条件：反转', '1. 点 依据：据'): self.assertIn(s, t, s)
        t4 = runner.render(norm())
        self.assertIn('【标题】（没有标题）', t4); self.assertEqual(t4.count('（没有）'), 3)   # solutions, answers, points
        heads = lambda x: [l.split('】')[0] for l in x.splitlines() if l.startswith('【')]
        self.assertEqual(heads(t4), heads(t))

    def test_bars(self):
        s = runner.score_judge(self.verdict(), self.MAP)
        paras = {'inp': {'paragraphs': {'P001': '逐字的一句话在这里'}}}
        pts = [{'this_source': 'a', 'basis': 'b', 'paragraph_id': 'P001', 'quote': '逐字的一句话'}] * 6
        norms = {'old': norm(solutions=[{}] * 3), 'v5': norm(solutions=[{}, {}], points=pts), 'v4': norm()}
        usage = [{'step': 'v5-main', 'estimate': 1, 'input_tokens': 30000}, {'step': 'v4-check', 'estimate': 1, 'input_tokens': 20000}]
        b = runner.bars('E1', norms, s, usage, paras)
        self.assertEqual({k: v for k, v in b.items() if k not in ('all', 'detail')},
                         {'1_headline_and_headings': True, '2_solutions': True, '3_reasoning': False, '4_points': True, '5_unsupported': True, '6_input_tokens': True})
        self.assertFalse(b['all']); self.assertTrue(b['detail']['tokens_measured']); self.assertEqual(b['detail']['tokens'], 50000)
        # E1 needs 5.6 -> 6 points; five do not pass; 77,006 is the Token limit; a non-verbatim quote fails criterion 4
        self.assertFalse(runner.bars('E1', {**norms, 'v5': norm(solutions=[{}, {}], points=pts[:5])}, s, usage, paras)['4_points'])
        self.assertFalse(runner.bars('E1', {**norms, 'v5': norm(solutions=[{}, {}], points=[{**pts[0], 'quote': '编造'}] * 6)}, s, usage, paras)['4_points'])
        self.assertFalse(runner.bars('E1', norms, s, [{'step': 'v5-main', 'input_tokens': 78000}], paras)['6_input_tokens'])
        self.assertTrue(runner.bars('E2', norms, s, [{'step': 'v5-main', 'input_tokens': 100000}, {'step': 'v4-check', 'input_tokens': 17000}], paras)['6_input_tokens'])
        self.assertFalse(runner.bars('E1', {**norms, 'v5': norm(solutions=[{}], points=pts)}, s, usage, paras)['2_solutions'])   # 1 < 2/3 x 3
        v = json.loads(json.dumps(self.verdict())); v['headline_verdicts'][0]['judgement_sentence'] = False
        self.assertFalse(runner.bars('E1', norms, runner.score_judge(v, self.MAP), usage, paras)['1_headline_and_headings'])

    def test_input_tokens_fall_back_to_the_estimate_and_say_so(self):
        self.assertEqual(runner.input_tokens([{'step': 'v5-main', 'estimate': 10, 'input_tokens': None}, {'step': 'v4-check', 'input_tokens': 5}, {'step': 'judge', 'input_tokens': 999}]), (15, False))

    def test_the_runner_refuses_the_products_own_data_and_runs_nothing_without_the_registered_bar(self):
        with self.assertRaises(ValueError): h.check_root(DATA_ROOT)
        self.assertIn(runner.PREREG_MARK, (RESEARCH_ROOT / 'dec08-v5' / 'RESULTS.md').read_text())
        with patch.object(runner, 'HERE', Path(tempfile.gettempdir()) / 'no-such-dir'), self.assertRaises(SystemExit): runner.require_prereg()

    def test_top_results_block_is_rewritten_and_the_registered_text_is_not(self):
        with tempfile.TemporaryDirectory() as t:
            top = Path(t) / 'RESULTS.md'; top.write_text(f'登记 registered 12-08 before any run\n{runner.MARK_A}\n（尚未运行。）\n{runner.MARK_B}\n结尾\n')
            (Path(t) / 'E1').mkdir(); v4._save(Path(t) / 'E1' / 'metrics.json', {'bars': {'1_headline_and_headings': True, '2_solutions': False, '3_reasoning': True, '4_points': True, '5_unsupported': True, '6_input_tokens': True, 'all': False, 'detail': {'visible_points': 6}}})
            self.assertTrue(runner.update_top(Path(t) / 'E1'))
            s = top.read_text()
            self.assertTrue(s.startswith('登记 registered 12-08 before any run\n')); self.assertTrue(s.endswith('结尾\n')); self.assertIn('不满足', s); self.assertNotIn('尚未运行', s)
            self.assertFalse(runner.update_top(Path(t) / 'nested' / 'E1'))   # no RESULTS.md next to it: nothing is written


# ---------- 12-09: the local citation check ----------

class Tokens(unittest.TestCase):
    def kinds(self, t, names=()): return [(k, v) for k, v in v5.hard_tokens(t, names)]

    def test_hard_tokens_of_each_kind(self):
        t = '三千多人，百分之二十，十几年；2015年的１０．９%，GPT-4 与 OECD；「文凭通胀」“第一学历”《黑天鹅》和「他」。付宇说'
        got = self.kinds(t, ['付宇', '不在其中'])
        for want in (('cn', '三千多人'), ('cn', '百分之二十'), ('cn', '十几年'), ('num', '2015'), ('num', '10.9'), ('num', '4'), ('latin', 'gpt'), ('latin', 'oecd'),
                     ('quoted', '文凭通胀'), ('quoted', '第一学历'), ('quoted', '黑天鹅'), ('name', '付宇')):
            self.assertIn(want, got, want)
        self.assertNotIn(('quoted', '他'), got)                      # shorter than 2 characters
        self.assertNotIn(('name', '不在其中'), got)                   # a name not in the text
        self.assertEqual(self.kinds('一个人，一种做法，一些人'), [])   # the generic 一 + classifier is not a fact
        self.assertEqual(len(set(self.kinds('2015 2015 2015'))), 1)

    def test_numbers_and_words_match_whole_and_across_writings(self):
        n = v5._norm
        self.assertTrue(v5._has(('num', '3'), n('共3个')));  self.assertFalse(v5._has(('num', '3'), n('共3.5个'))); self.assertFalse(v5._has(('num', '3'), n('共13个')))
        self.assertTrue(v5._has(('num', '1000'), n('一千多个人'))); self.assertTrue(v5._has(('num', '1000'), n('1,000')))   # full-width / commas / Chinese writing
        self.assertTrue(v5._has(('cn', '三千多人'), n('有3000多个'))); self.assertTrue(v5._has(('cn', '四千多人'), n('四千多，')))
        self.assertFalse(v5._has(('cn', '两种'), n('他们俩'))); self.assertFalse(v5._has(('latin', 'at'), n('the cat')))
        self.assertEqual((v5.cn_value('二十六'), v5.cn_value('一万三千'), v5.cn_value('十'), v5.cn_value('二零二五')), (26, 13000, 10, 2025))


class CitationCheck(Base):
    def unit_v(self, **kw):
        """A validated-shaped dict with one section paragraph, one point, one solution and one answer; kw overrides the pieces."""
        v = {'sections': [{'id': 'R1', 'paragraphs': [{'text': 'x', 'source_paragraphs': ['P019']}]}], 'points': [], 'solutions': [], 'up': [], 'down': []}
        v.update(kw); return v

    def run_check(self, v, names=()):
        prep = self.plan()['prep']
        return v5.citation_check(v, prep, list(names))

    def test_a_token_in_a_neighbouring_paragraph_is_repaired_by_adding_that_paragraph(self):
        v = self.unit_v(); v['sections'][0]['paragraphs'][0]['text'] = '这里说的数据是147个'   # 147 = P021 (within 3 of P019), not in P019
        cc = self.run_check(v)
        self.assertEqual(v['sections'][0]['paragraphs'][0]['source_paragraphs'], ['P019', 'P021'])
        self.assertEqual([(r['unit'], r['token'], r['added']) for r in cc['repairs'] if r['token'] == '147'], [('section R1 段1', '147', 'P021')]); self.assertEqual(cc['flags'], [])

    def test_a_token_found_only_far_away_or_nowhere_is_flagged_not_dropped(self):
        v = self.unit_v(); v['sections'][0]['paragraphs'][0]['text'] = '数据是28个，也有GPT，「说不出的话」'
        cc = self.run_check(v)
        self.assertEqual(v['sections'][0]['paragraphs'][0]['source_paragraphs'], ['P019']); self.assertEqual(v['sections'][0]['paragraphs'][0]['text'], '数据是28个，也有GPT，「说不出的话」')
        f = {x['token']: x for x in cc['flags']}
        self.assertEqual(set(f), {'28', 'gpt', '说不出的话'})
        self.assertEqual(f['28']['reason'], 'not near a cited paragraph'); self.assertIn('P004', f['28']['elsewhere'])   # P004: 数据是28个
        self.assertEqual((f['gpt']['reason'], f['gpt']['elsewhere']), ('not in transcript', 'not in transcript'))
        self.assertEqual(cc['repairs'], [])

    def test_the_cap_stops_a_repair_and_the_token_is_flagged_with_the_reason(self):
        v = self.unit_v(); v['sections'][0]['paragraphs'][0].update(text='数据是147个', source_paragraphs=['P019'] + [f'P0{n}' for n in range(31, 40)])   # 10 already
        far = v['sections'][0]['paragraphs'][0]['source_paragraphs']
        cc = self.run_check(v)
        self.assertEqual(len(v['sections'][0]['paragraphs'][0]['source_paragraphs']), 10)
        self.assertEqual([(x['token'], x['reason']) for x in cc['flags'] if x['token'] == '147'], [('147', 'cap reached')]); self.assertEqual(v5.MAX_SOURCE, 10)

    def test_a_point_repairs_support_ids_up_to_five_and_judges_this_source_and_basis(self):
        pt = {'sid': 'V1', 'this_source': '一个机制', 'basis': '数据是147个，第22段', 'paragraph_id': 'P019', 'support_ids': [], 'quote': 'q'}
        cc = self.run_check(self.unit_v(points=[pt]))
        self.assertEqual(pt['support_ids'], ['P021', 'P022']); self.assertEqual(len(cc['repairs']), 2)
        pt2 = {**pt, 'support_ids': ['P015', 'P016', 'P017', 'P018', 'P020']}   # five already: 147 is in P021, within 3 of P018, but there is no room
        cc = self.run_check(self.unit_v(points=[pt2]))
        self.assertEqual(len(pt2['support_ids']), 5); self.assertEqual([(x['token'], x['reason']) for x in cc['flags']], [('147', 'cap reached'), ('22', 'cap reached')])
        pt3 = {**pt, 'basis': '一个例子，见P046', 'support_ids': []}
        self.assertEqual(self.run_check(self.unit_v(points=[pt3]))['flags'], [])   # a paragraph id in the text is not a fact

    def test_a_solution_and_an_answer_cite_their_quotes_and_their_sections_and_repair_into_extra_paragraphs(self):
        v = self.unit_v()
        v['sections'] = [{'id': 'R1', 'paragraphs': [{'text': 'x', 'source_paragraphs': ['P019']}, {'text': 'x', 'source_paragraphs': ['P020']}]}]
        sc = {'solution': '换问法', 'gist': '看数据是147个，也看第23段', 'when': '', 'examples': [], 'warned': '', 'quotes': [{'paragraph_id': 'P012', 'quote': 'q'}], 'sections': ['R1']}
        a = {'qid': 'M01', 'text': '回答里有数据是154个', 'quote': {'paragraph_id': 'P012', 'quote': 'q'}, 'sections': ['R1']}
        v['solutions'] = [sc]; v['up'] = [{'qid': 'M01', 'answer': a}]
        cc = self.run_check(v)
        self.assertEqual(sc['extra_paragraphs'], ['P021', 'P023'])        # P012 / P019 / P020 are cited; 147 -> P021, 23 -> P023
        self.assertEqual(a['extra_paragraphs'], ['P022'])                 # 154 = 22 x 7
        self.assertEqual(v5.MAX_EXTRA, 4)
        for k in ('solution:0', 'answer:up:0'): self.assertIn(k, cc['hits'])
        self.assertIn('P021', cc['hits']['solution:0'])                   # the paragraph and the tokens found in it, for the judge's window
        sc2 = {**sc, 'extra_paragraphs': ['P018', 'P017', 'P016', 'P015'], 'gist': '数据是147个'}
        cc = self.run_check(self.unit_v(solutions=[sc2]))
        self.assertEqual(len(sc2['extra_paragraphs']), 4)

    def test_a_speaker_name_must_be_in_a_cited_paragraph_and_a_unit_without_tokens_is_left_alone(self):
        v = self.unit_v(); v['sections'][0]['paragraphs'][0]['text'] = '甲在这里说得很清楚，并没有数字'
        cc = self.run_check(v, ['甲'])
        self.assertEqual(cc['counts']['tokens_checked'], 1)   # 甲 is not in the synthetic transcript (shown text has no labels): flagged
        self.assertEqual([x['token'] for x in cc['flags']], ['甲'])
        cc = self.run_check(self.unit_v(sections=[{'id': 'R1', 'paragraphs': [{'text': '没有数字也没有名字', 'source_paragraphs': ['P019']}]}]))
        self.assertEqual((cc['repairs'], cc['flags']), ([], []))

    def test_validate_restores_five_support_ids_and_reports_the_check(self):
        o = good_output(); o['points'][0]['support_ids'] = ['P004', 'P005', 'P006', 'P007', 'P008', 'P009']
        o['points'][0]['basis'] = '一个例子'
        p = self.plan(); v = v5.validate(o, p['prep'], self.item, p['net'])
        self.assertEqual(v['points'][0]['support_ids'], ['P004', 'P005', 'P006', 'P007', 'P008'])   # v4.validate alone would cut at 3
        cc = v['citation_check']
        self.assertEqual(set(cc), {'repairs', 'flags', 'hits', 'counts'}); self.assertEqual(v['counts']['citation_flags'], len(cc['flags']))
        self.assertEqual(len(v['points']), 3)   # nothing is dropped by the check

    def test_the_run_writes_the_check_to_validated_and_the_record_and_check_sees_the_repaired_support(self):
        o = good_output(); o['points'][1]['basis'] = '数据是84个'     # 84 = P012; the point cites P010 only
        r = self.run_v5(o)
        self.assertEqual(r['validated']['points'][1]['support_ids'], ['P012'])
        self.assertIn('[P012]', self.calls[1]['prompt'])               # the tier check was shown the repaired paragraph
        vd = json.loads((self.out / 'new' / 'validated.json').read_text()); rec = json.loads((self.out / 'new' / 'record.json').read_text())
        self.assertIn(('point V2', '84', 'P012'), [(x['unit'], x['token'], x['added']) for x in vd['citation_check']['repairs']])
        self.assertEqual(set(rec['citation_check']), {'repairs', 'flags', 'counts'}); self.assertIn('P012', rec['paragraphs'])


# ---------- 12-09: judge cap 600, the echoed "type" key, the re-run's own block ----------

@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class RerunJudge(unittest.TestCase):
    def prep(self, text):
        return {'shown': {'P001': text}, 'meta': {'P001': {'start_ms': 61000}}}

    def test_the_cap_is_600_and_the_window_holds_the_quote_and_the_tokens(self):
        self.assertEqual(runner.PARA_CAP, 600)
        text = '甲' * 300 + '这是被引用的一句话在这里' + '乙' * 300 + '数据是26.5%的调查' + '丙' * 300
        line = runner.capped_line(self.prep(text), 'P001', ['这是被引用的一句话在这里', '26.5'])
        body = line.split('] ', 1)[1]
        self.assertIn('这是被引用的一句话在这里', body); self.assertIn('26.5', body); self.assertLessEqual(len(body.strip('…')), 600); self.assertTrue(line.startswith('[P001 @1:01] …'))
        short = runner.capped_line(self.prep('短段落' * 50), 'P001', ['短段'])
        self.assertNotIn('…', short)                                     # within the cap: whole
        self.assertIn('每段最多给出 600 个字', runner.judge_prompt({'old': 'a', 'v4': 'b', 'v5': 'c'}, {'A': 'old', 'B': 'v4', 'C': 'v5'}, 'p'))
        self.assertNotIn('300', runner.JUDGE)

    def test_v5_units_add_the_paragraphs_the_check_found_to_what_the_judge_sees(self):
        n = norm(points=[{'this_source': '点', 'basis': 'b', 'paragraph_id': 'P003', 'quote': 'q3', 'cite_hits': {'P003': ['q'], 'P021': ['147']}}],
                 solutions=[{'solution': 's', 'gist': 'g', 'when': 'w', 'quotes': [{'paragraph_id': 'P005', 'quote': 'q5'}], 'cite_hits': {'P023': ['23']}}])
        qm = runner.quote_map(n)
        self.assertEqual(set(qm), {'P003', 'P021', 'P005', 'P023'}); self.assertIn('147', qm['P021'])
        t = runner.render(n)
        self.assertIn('（段落 P003；另依据 P021）', t); self.assertIn('依据段落：P005、P023', t)
        self.assertEqual(runner.quote_map(norm(points=[{'this_source': 'a', 'basis': 'b', 'paragraph_id': 'P003', 'quote': 'q3'}])), {'P003': ['q3']})   # old / v4: quotes only

    def test_every_version_shows_the_paragraphs_its_units_cite_the_same_way(self):
        shown = {f'P00{i}': f'第{i}段，数据是{i * 11}个。' for i in range(1, 8)}
        prep = {'shown': shown, 'meta': {p: {'start_ms': 0} for p in shown}}
        pt = {'this_source': '点', 'basis': '数据是33个', 'paragraph_id': 'P001', 'quote': 'q', 'support_ids': ['P003']}
        sol = {'solution': 's', 'gist': '数据是55个', 'when': '', 'quotes': [{'paragraph_id': 'P001', 'quote': 'q'}], 'sections': ['R1']}
        up = {'text': '问', 'answer': {'text': '数据是66个', 'quote': {'paragraph_id': 'P001', 'quote': 'q'}}, 'sections': ['R1']}
        mk = lambda: norm(headings=['数据是77个'], heading_src=[['P007']], sec_src={'R1': ['P005', 'P006']}, points=[dict(pt)], solutions=[dict(sol)], up=[dict(up)])
        for name in ('old', 'v4', 'v5'):
            n = runner.add_hits(mk(), prep)
            self.assertEqual(n['points'][0]['cite_hits'], {'P003': ['33']}, name)       # support_ids
            self.assertEqual(n['solutions'][0]['cite_hits'], {'P005': ['55']}, name)    # its section's source paragraphs
            self.assertEqual(n['up'][0]['cite_hits'], {'P006': ['66']}, name)
            self.assertEqual(n['heading_hits'], [{'P007': ['77']}], name)               # the heading's own section paragraphs
            self.assertEqual(set(runner.quote_map(n)), {'P001', 'P003', 'P005', 'P006', 'P007'}, name)
        n = runner.add_hits(mk(), prep); n['solutions'][0]['extra_paragraphs'] = ['P002']; n['solutions'][0]['gist'] = '数据是22个'
        self.assertEqual(runner.add_hits(n, prep)['solutions'][0]['cite_hits'], {'P002': ['22']})   # v5's repairs are cited paragraphs too

    def fake_run(self, out, step, resp, usage=None):
        run = Path(out) / 'judge' / 'runs' / f'{step}-20261209T000001'
        run.mkdir(parents=True)
        (run / 'response.json').write_text(json.dumps(resp)); (run / 'execution.json').write_text(json.dumps({'requested': {'model': 'deepseek-x'}, 'usage': usage or {'prompt_tokens': 11, 'completion_tokens': 3}}))
        return run

    def good_verdict(self):
        return {'ideas_solutions': [], 'ideas_reasoning': [], 'unsupported_A': [], 'unsupported_B': [], 'unsupported_C': [], 'statements': [], 'headline_verdicts': []}

    def test_an_echoed_type_key_is_dropped_locally_and_no_second_call_is_made(self):
        with tempfile.TemporaryDirectory() as t:
            calls = []
            def jcall(step, prompt, schema):
                calls.append(step); self.fake_run(t, step, {'type': 'object', **self.good_verdict()})
                raise ProviderErrorLike('Wire schema rejected at []: additionalProperties', 'VALIDATION')
            out, u = runner.recovering(jcall, t)('judge', 'p', runner.JUDGE_SCHEMA)
            self.assertEqual(calls, ['judge']); self.assertNotIn('type', out); self.assertEqual(out, self.good_verdict())
            self.assertTrue(u['recovered']); self.assertEqual((u['input_tokens'], u['output_tokens'], u['step'], u['model']), (11, 3, 'judge', 'deepseek-x'))

    def test_anything_else_is_re_raised(self):
        for resp, cls in (({'type': 'object', 'ideas_solutions': 'not a list'}, 'VALIDATION'),            # still invalid without the key
                          ({'ideas_solutions': [], **{k: [] for k in ('ideas_reasoning', 'unsupported_A', 'unsupported_B', 'unsupported_C', 'statements', 'headline_verdicts')}, 'extra': 1}, 'VALIDATION'),   # another extra key
                          ({'type': 'object', **{k: [] for k in ('ideas_solutions', 'ideas_reasoning', 'unsupported_A', 'unsupported_B', 'unsupported_C', 'statements', 'headline_verdicts')}}, 'HTTP_500')):
            with tempfile.TemporaryDirectory() as t:
                def jcall(step, prompt, schema, resp=resp, cls=cls, t=t):
                    self.fake_run(t, step, resp); raise ProviderErrorLike('x', cls)
                with self.assertRaises(ProviderErrorLike): runner.recovering(jcall, t)('judge', 'p', runner.JUDGE_SCHEMA)

    def test_step_judge_stores_a_recovered_usage_row(self):
        with tempfile.TemporaryDirectory() as t:
            prep = {'shown': {'P001': '一段原文' * 10}, 'meta': {'P001': {'start_ms': 0}}}
            norms = {'old': norm(), 'v4': norm(), 'v5': norm()}
            def jcall(step, prompt, schema):
                self.fake_run(t, step, {'type': 'object', **self.good_verdict()}); raise ProviderErrorLike('x', 'VALIDATION')
            r = runner.step_judge(prep, norms, t, runner.recovering(jcall, t), rng=random.Random(1))
            self.assertTrue(r['usage'][0]['recovered']); self.assertTrue(json.loads((Path(t) / 'judge' / 'usage.json').read_text())[0]['recovered'])

    def test_rerun_registration_and_its_own_results_block(self):
        self.assertIn(runner.RERUN_MARK, (RESEARCH_ROOT / 'dec08-v5' / 'RESULTS.md').read_text())
        self.assertTrue(runner.is_rerun('research/dec08-v5/E1r')); self.assertFalse(runner.is_rerun('research/dec08-v5/E1'))
        runner.require_prereg(True)
        with patch.object(runner, 'RERUN_MARK', 'not written anywhere'), self.assertRaises(SystemExit): runner.require_prereg(True)
        runner.require_prereg(False)
        with tempfile.TemporaryDirectory() as t:
            top = Path(t) / 'RESULTS.md'; top.write_text(f'登记\n{runner.MARK_A}\n第一次\n{runner.MARK_B}\n{runner.MARK_RA}\n（尚未运行。）\n{runner.MARK_RB}\n结尾\n')
            bars = {'1_headline_and_headings': True, '2_solutions': True, '3_reasoning': True, '4_points': True, '5_unsupported': False, '6_input_tokens': True, 'all': False, 'detail': {'visible_points': 6}}
            (Path(t) / 'E1r').mkdir(); v4._save(Path(t) / 'E1r' / 'metrics.json', {'bars': bars, 'citation_check': {'counts': {'tokens_checked': 70, 'repairs': 3, 'flags': 9}}})
            self.assertTrue(runner.update_top(Path(t) / 'E1r'))
            s = top.read_text()
            self.assertIn('第一次', s); self.assertNotIn('尚未运行', s); self.assertIn('E1r', s); self.assertIn('核对 70 项，补引 3 处，标出 9 处', s)
            self.assertEqual(s[:s.index(runner.MARK_RA)], f'登记\n{runner.MARK_A}\n第一次\n{runner.MARK_B}\n')   # the first run's block is untouched


class ProviderErrorLike(RuntimeError):
    def __init__(self, m, error_class): super().__init__(m); self.error_class = error_class


if __name__ == '__main__':
    unittest.main()


# ---------- 12-09: the product path (开始读透 on an episode uses v5) and the import of the re-run results ----------

def invoke_v5(calls, out=None, fail_check=False):
    """The model behind reading_record_live.call, routed by the schema (v5's main schema has `sections`)."""
    def invoke(prompt, schema, cfg, run, data=None):
        main = 'sections' in schema['properties']
        calls.append(('main' if main else 'check', prompt))
        if main: return out or good_output()
        if fail_check: raise ValueError('check boom')
        return check_output(prompt)
    return invoke


class Context(Base):
    def test_context_ids_are_the_immediate_neighbours_not_already_cited_in_transcript_order_capped(self):
        order = [f'P{i:03d}' for i in range(1, 21)]
        self.assertEqual(v5.context_ids(['P005'], order), ['P004', 'P006'])
        self.assertEqual(v5.context_ids(['P005', 'P006'], order), ['P004', 'P007'])           # a run: only its two ends
        self.assertEqual(v5.context_ids(['P001'], order), ['P002']); self.assertEqual(v5.context_ids(['P020'], order), ['P019'])
        self.assertEqual(v5.context_ids(['P003', 'P005'], order), ['P002', 'P004', 'P006'])  # P004 is a neighbour of both, once
        self.assertEqual(v5.context_ids(['P002', 'P005', 'P008', 'P011', 'P014'], order), ['P001', 'P003', 'P004', 'P006', 'P007', 'P009'])   # cap 6, document order
        self.assertEqual(v5.context_ids(['P999'], order), []); self.assertEqual(v5.context_ids([], order), [])

    def test_validate_gives_every_section_paragraph_context_and_leaves_source_paragraphs_alone(self):
        pt = self.plan(); prep = pt['prep']
        v = v5.validate(good_output(), prep, self.item, pt['net'])
        s1 = v['sections'][0]['paragraphs']
        self.assertEqual(s1[0]['source_paragraphs'], ['P001', 'P099'][:1] if 'P099' not in prep['inp']['paragraphs'] else ['P001', 'P099'])
        self.assertEqual(s1[0]['context_paragraphs'], ['P002']); self.assertEqual(s1[1]['context_paragraphs'], ['P002'])
        for s in v['sections']:
            for p in s['paragraphs']: self.assertFalse(set(p['context_paragraphs']) & set(p['source_paragraphs']))
        self.assertEqual(v['counts']['context_paragraphs'], sum(len(p['context_paragraphs']) for s in v['sections'] for p in s['paragraphs']))
        before = tree(self.root); self.assertEqual(tree(self.root), before)


class Product(Base):
    def setUp(self):
        super().setUp(); self.calls = []

    def gen(self, **kw):
        with patch.object(L, 'model_choice', return_value='sol61'):
            return L.generate(self.root, self.item, 'dec08-v5', invoke=invoke_v5(self.calls, **{k: v for k, v in kw.items() if k in ('out', 'fail_check')}), **{k: v for k, v in kw.items() if k == 'regenerate'})

    def test_an_episode_goes_to_v5_with_two_calls_and_the_record_is_a_product_record(self):
        rec = self.gen()
        self.assertEqual([c[0] for c in self.calls], ['main', 'check'])
        self.assertIn('第一部分 · 论证重建', self.calls[0][1]); self.assertIn(f'M01 | {NET_Q}', self.calls[0][1])
        self.assertEqual((rec['contract'], rec['version'], rec['marker'], rec['source_revision'], rec['key']), ('podcast-v5', 'podcast-v5', 'AI_INTERPRETATION', 'dec08-v5', self.item['_key']))
        self.assertNotIn('origin', rec); self.assertNotIn('没有接入产品', rec['note'])
        self.assertEqual(L.read_json(L.record_path(self.root, self.item['_key']), {})['contract'], 'podcast-v5')
        self.assertEqual([u['step'] for u in rec['usage']], [v5.STEP_MAIN, v5.STEP_CHECK])
        ledger = v4.ledger_rows(self.root)
        self.assertEqual([(r['call'], r['step'], r['source']) for r in ledger if r.get('meter_duplicate')], [(L.VERSION, 'v5-main', self.item['_key']), (L.VERSION, 'v4-check', self.item['_key'])])
        self.assertEqual(rec['points'], {'offered': 4, 'kept': 3, 'visible': 2, 'check': 'DONE'})
        self.assertEqual(rec['thesis']['title'], '约束条件而不是个人意愿决定了走向')
        self.assertEqual([n['text'] for n in rec['up'] + rec['down']], [NET_Q, '是甲还是乙？'])          # each question node carries its text (the Reader needs no registry)
        self.assertEqual(rec['sections'][0]['paragraphs'][0]['context_paragraphs'], ['P002'])
        self.assertIn('P002', rec['paragraphs'])                                                            # the context paragraphs' text travels with the record
        self.assertIn('tokens_checked', rec['citation_check']['counts'])

    def test_the_card_is_v5s_points_with_v5_ids_and_only_interesting_points_are_visible(self):
        self.gen()
        card = st.read_json(cards.card_path(self.root, self.item['_key']))
        self.assertEqual((card['origin'], card['marker'], card['checked'], card['source_revision']), ('podcast-v5', 'AI_INTERPRETATION', True, 'dec08-v5'))
        self.assertEqual(card['revision'], cards.revision_of(L.build_input(self.item)))
        self.assertTrue(all('-v5' in p['sid'] and '-v4' not in p['sid'] for p in card['points']))
        self.assertEqual(len(card['points']), 3); self.assertEqual(len(cards.cards_for(self.root, self.item['_key'])['points']), 2)
        self.assertEqual({r['origin'] for r in st.read_json(cards.index_path(self.root))}, {'podcast-v5'})

    def test_refusals_regenerate_keeps_history_and_a_failed_call_writes_nothing(self):
        with self.assertRaises(L.Stale): L.generate(self.root, self.item, 'old', invoke=invoke_v5(self.calls))
        self.assertEqual(self.calls, [])
        self.gen(); n = len(self.calls)
        with self.assertRaisesRegex(ValueError, '重新生成'): self.gen()
        self.assertEqual(len(self.calls), n)
        self.gen(regenerate=True); self.assertEqual(len(self.calls), 2 * n)
        self.assertEqual(len(list((L.folder(self.root) / 'history').glob('*.json'))), 1); self.assertEqual(len(list(st.path(self.root, 'cards-history').glob('*.json'))), 1)
        self.assertEqual(L.RUNNING, set())

    def test_a_failed_main_call_writes_nothing_and_a_failed_check_keeps_an_unchecked_card(self):
        def boom(prompt, schema, cfg, run, data=None): raise RuntimeError('x')
        with patch.object(L, 'model_choice', return_value='sol61'), self.assertRaises(ValueError): L.generate(self.root, self.item, 'dec08-v5', invoke=boom)
        self.assertFalse(L.record_path(self.root, self.item['_key']).exists()); self.assertEqual(L.RUNNING, set())
        rec = self.gen(fail_check=True)
        self.assertTrue(rec['points']['check'].startswith('FAILED')); self.assertEqual(rec['points']['visible'], 0)
        card = st.read_json(cards.card_path(self.root, self.item['_key']))
        self.assertFalse(card['checked']); self.assertEqual(cards.cards_for(self.root, self.item['_key'])['points'], [])

    def test_a_prompt_over_the_cap_is_refused_before_any_call_and_articles_and_batches_stay_on_v3(self):
        with patch.object(L, 'MAX_INPUT', 100), self.assertRaisesRegex(ValueError, '上限'): self.gen()
        self.assertEqual(self.calls, [])
        art = {'_key': 'wechat:a1', '_revision': 'r', 'kind': 'article', 'title': 'A', 'content': {'text': '第一段。\n第二段。'}}
        with patch.object(L, 'prompt_for', side_effect=RuntimeError('v3 reached')), self.assertRaises(RuntimeError): L.generate(self.root, art, 'r', invoke=invoke_v5(self.calls))
        with patch.object(L, 'prompt_for', side_effect=RuntimeError('v3 reached')), self.assertRaises(RuntimeError): L.generate(self.root, self.item, 'dec08-v5', invoke=invoke_v5(self.calls), batch='notes-1')
        self.assertEqual(self.calls, [])

    def test_opening_the_reading_view_never_calls_a_model_and_the_article_machinery_leaves_a_v5_record_alone(self):
        self.gen()
        key = self.item['_key']
        with patch.object(L, 'call', side_effect=AssertionError('model called')):
            payload = L.v3_payload(self.root, {'records': {}})
            r = payload['records'][key]
            self.assertEqual(r['contract'], 'podcast-v5'); self.assertTrue(r['production'])
            self.assertEqual(r['questions']['M01'], {'text': NET_Q, 'short': '看重与怀疑', 'new': False})
            self.assertEqual(r['questions']['D1'], {'text': '是甲还是乙？', 'short': '', 'new': True})
            at = L.augment(self.root, {'ladders': {}, 'questions': {}})
            self.assertNotIn(key, at['ladders']); L.standing_payload(self.root, L.registry(self.root))
            self.assertEqual(L.nodes(self.root), [])

    def test_an_old_record_without_node_text_still_reads_its_question_text_from_its_own_map(self):
        self.gen(); key = self.item['_key']
        rec = L.read_json(L.record_path(self.root, key), {})
        for n in rec['up'] + rec['down']: n.pop('text')
        L.write_json(L.record_path(self.root, key), rec)
        r = L.v3_payload(self.root, {'records': {}})['records'][key]
        self.assertEqual(r['questions']['M01']['text'], NET_Q)


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class Import(Base):
    """research/dec08-v5/import_v5.py against a synthetic episode: the experiment's record and card, bound to the item's revision."""
    def setUp(self):
        super().setUp()
        _s = importlib.util.spec_from_file_location('import_v5', RESEARCH_ROOT / 'dec08-v5' / 'import_v5.py')
        self.imp = importlib.util.module_from_spec(_s); _s.loader.exec_module(self.imp)
        self.item = {**make_item(), '_revision': 'whatever'}
        d = self.tmp / 'exp'; self.exp = d
        with patch.object(L, 'model_choice', return_value='sol61'): v5.run(self.root, self.item, d, call=self.call(good_output()))
        self.key = 'Xiaoyuzhou:synthetic'
        st.write_json(st.path(self.root, 'dutou-status.json'), {self.key: {'state': 'PENDING', 'reason': 'cap', 'points': 7, 'attached': 0, 'at': 'x'}})
        st.write_json(st.path(self.root, 'dutou-pending.json'), {'keys': [self.key], 'updated_at': 'x'})
        self.imp.EXPERIMENTS = ('exp',); self.imp.HERE = self.tmp

    def run_import(self, *args):
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), patch.object(v4, 'current_item', side_effect=lambda root, key: {**self.item, '_revision': 'rev-import'}):
            code = self.imp.main([str(self.root), *args])
        return code, buf.getvalue()

    def test_dry_run_writes_nothing_and_apply_imports_idempotently_with_backups_and_history(self):
        key = self.key
        v4_rec = {'key': key, 'contract': 'podcast-v4', 'generated_at': '2026-12-07T23:00:00+01:00', 'up': [], 'down': [], 'merge': {}, 'source_revision': 'x'}
        L.write_json(L.record_path(self.root, key), v4_rec)
        put_old = {'key': key, 'points': [], 'generated_at': '2026-12-07T23:00:00+01:00', 'origin': 'podcast-v4'}
        st.write_json(cards.card_path(self.root, key), put_old)
        before = tree(self.root)
        code, out = self.run_import()
        self.assertEqual(code, 0); self.assertIn('DRY RUN', out); self.assertEqual(tree(self.root), before)
        code, out = self.run_import('--apply')
        self.assertEqual(code, 0); self.assertIn('net.json unchanged: True', out); self.assertIn('dutou-pending.json unchanged: True', out)
        rec = L.read_json(L.record_path(self.root, key), {})
        self.assertEqual((rec['contract'], rec['origin_run'], rec['source_revision'], rec['marker']), ('podcast-v5', 'dec08-v5 re-run', 'rev-import', 'AI_INTERPRETATION')); self.assertNotIn('origin', rec)
        self.assertEqual(rec['sections'][0]['paragraphs'][0]['context_paragraphs'], ['P002']); self.assertEqual([n['text'] for n in rec['up'] + rec['down']], [NET_Q, '是甲还是乙？'])
        self.assertIn('P002', rec['paragraphs'])
        card = st.read_json(cards.card_path(self.root, key))
        self.assertEqual((card['origin'], card['origin_run'], card['source_revision']), ('podcast-v5', 'dec08-v5 re-run', 'rev-import')); self.assertEqual(card['revision'], cards.revision_of(v4.prepare(self.root, self.item)['inp']))
        self.assertTrue(all('-v5' in p['sid'] for p in card['points'])); self.assertEqual(len(cards.cards_for(self.root, key)['points']), 2)
        bk = Path(self.root) / 'backups' / self.imp.BACKUP
        self.assertEqual(json.loads((bk / 'reading-records' / L.record_path(self.root, key).name).read_text())['contract'], 'podcast-v4')
        self.assertEqual(json.loads((bk / 'youdianyisi' / 'dutou-status.json').read_text())[key]['points'], 7)
        self.assertEqual(len(list((L.folder(self.root) / 'history').glob('*.json'))), 1); self.assertEqual(len(list(st.path(self.root, 'cards-history').glob('*.json'))), 1)
        self.assertEqual(st.read_json(st.path(self.root, 'dutou-status.json'))[key]['points'], 2)
        self.assertEqual(st.read_json(st.path(self.root, 'dutou-pending.json'))['keys'], [key])
        after = tree(self.root)
        code, out = self.run_import('--apply')
        self.assertIn('ALREADY IMPORTED', out); self.assertEqual(tree(self.root), after)   # idempotent: nothing more is written, no second backup

    def test_a_reused_question_this_net_does_not_have_becomes_the_episodes_own_and_its_solution_follows(self):
        rp = self.exp / 'new' / 'record.json'
        rec = json.loads(rp.read_text())
        rec['up'][0]['qid'] = 'M16'; rec['questions'] = {('M16' if k == 'M01' else k): v for k, v in rec['questions'].items()}   # the re-run's clone had a question M16 this net has not
        rec['solutions'][0]['qid'] = 'M16'; rp.write_text(json.dumps(rec, ensure_ascii=False))
        code, out = self.run_import('--apply')
        self.assertEqual(code, 0); self.assertIn('M16 -> D2', out)
        r = L.read_json(L.record_path(self.root, self.key), {})
        up = r['up'][0]
        self.assertEqual((up['qid'], up['reused'], up['was_mid'], up['text']), ('D2', False, 'M16', NET_Q))
        self.assertEqual(set(r['questions']), {'D1', 'D2'}); self.assertEqual(r['solutions'][0]['qid'], 'D2'); self.assertEqual(r['import_version'], self.imp.VERSION)
        v = L.view(self.root, r, {})
        self.assertEqual(v['questions']['D2'], {'text': NET_Q, 'short': '', 'new': True})

    def test_a_changed_transcript_or_a_missing_quote_refuses(self):
        changed = {**self.item, 'transcript': {**self.item['transcript'], 'segments': [{**s, 'text': s['text'] + '改'} for s in self.item['transcript']['segments']]}}
        import io, contextlib
        with contextlib.redirect_stdout(io.StringIO()), patch.object(v4, 'current_item', return_value={**changed, '_revision': 'r2'}), self.assertRaisesRegex(ValueError, '其他|other|paragraphs'):
            self.imp.main([str(self.root), '--apply'])
        self.assertFalse(L.record_path(self.root, self.key).exists())
