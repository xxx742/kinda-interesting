"""12-08 experiment A: the reasoning call after the podcast single-pass 读透 and its runner. Mocks only; no model."""
from paths import RESEARCH_ROOT
import importlib.util, json, random, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
import podcast_deep_v4 as v4
import podcast_reason_v4 as pr
import reading_record_live as L
import youdianyisi_cards as cards
import youdianyisi_store as st

# the runner is research/dec08-expA/run.py; load it under its own name (research/dec07-exp/run.py is also called run)
_spec = importlib.util.spec_from_file_location('expA_run', RESEARCH_ROOT / 'dec08-expA' / 'run.py')
HAS_RESEARCH_RUNNER = Path(_spec.origin).is_file()
if HAS_RESEARCH_RUNNER:
    sys.path.insert(0, str(RESEARCH_ROOT / 'dec07-exp'))
    import harness as h
    runner = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(runner)

N = 40
SHA = 'c' * 64


def sentence(i): return f'第{i}段的内容是这样的，说话人在这里讲了一个很长的例子，用来说明机制{i}如何起作用，数据是{i * 7}个。'


def make_item():
    segs = [{'id': 'seg-%05d' % (i + 1), 'start_ms': i * 60000, 'end_ms': i * 60000 + 50000, 'text': sentence(i + 1)} for i in range(N)]
    return {'_key': 'Xiaoyuzhou:synthetic', 'kind': 'episode', 'title': '合成的一期', '_transcript_status': {'valid': True}, '_revision': 'dec08-expA',
            'transcript': {'text_sha256': SHA, 'segments': segs}, 'content': {'text': '\n'.join(s['text'] for s in segs)},
            'audio': {'duration_ms': N * 60000}, 'podcast': {'description': '节目简介'}}


def tree(root): return sorted((str(p.relative_to(root)), p.stat().st_size) for p in Path(root).rglob('*') if p.is_file())


def pt(sid, pid, tier='有意思', supported=True, support=(), **kw):
    return {'sid': sid, 'kind': '新机制', 'this_source': f'点{sid}是一个机制', 'basis': '一个例子', 'basis_kind': '案例', 'who': ['甲'], 'exchange': '', 'paragraph_id': pid,
            'quote': sentence(int(pid[1:]))[:20], 'support_ids': list(support), 'tier': tier, 'supported': supported, 'why': '', **kw}


def make_validated():
    pts = [pt('V1', 'P003', support=['P004']), pt('V2', 'P010'), pt('V3', 'P030', tier='不要', support=['P031'])]
    return {'overview': '这一集的概述文字', 'threads': [{'title': '第一条线', 'reading': ['甲说了这个。', '乙接话。'], 'source_paragraphs': ['P001', 'P002', 'P005']},
                                                   {'title': '第二条线', 'reading': ['后半段。'], 'source_paragraphs': ['P020', 'P021', 'P022']}],
            'points': pts, 'dropped': [], 'offered': 3, 'visible': ['V1', 'V2'], 'uncovered_windows': [], 'thread_refs_dropped': 0}


NET_Q = '为什么越是被看重的东西，人们越怀疑它？'


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.tmp = Path(t.name); self.root = self.tmp / 'expA-root'; self.out = self.tmp / 'out'
        self.root.mkdir(); self.item = make_item(); self.key = self.item['_key']
        prep = v4.prepare(self.root, self.item)
        v4.write_product(self.root, prep, self.item, 'dec08-expA', make_validated(), [], 'sol61', 'DONE')
        from test_youdianyisi_net2 import qualifying_members
        st.write_json(st.path(self.root, 'net.json'), {'marker': 'AI_INTERPRETATION', 'mechanisms': [
            {'mid': 'M01', 'sentence': '一个机制的一句话', 'question': NET_Q, 'specific': True, 'members': qualifying_members('M01'), 'qualified': True}, {'mid': 'M02', 'sentence': '另一个机制', 'question': '另一个问题？', 'specific': True, 'members': qualifying_members('M02'), 'qualified': True}]})
        st.write_json(st.path(self.root, 'short_names.json'), {'M01': '看重与怀疑'})

    def plan(self, **kw):
        with patch.object(L, 'model_choice', return_value='sol61'): return pr.plan(self.root, self.item, self.out, **kw)


def good_output():
    q = lambda pid, n=20: {'paragraph_id': pid, 'quote': sentence(int(pid[1:]))[:n]}
    ans = lambda pid, secs=('S1',): {'text': '回答的白话', 'quote': q(pid), 'alternative': '另一种解释', 'reversal': '反转条件', 'sections': list(secs)}
    sol = lambda title, pid, asks=('甲问？', '乙问？'): {'solution': title, 'gist': '要点', 'when': '什么时候', 'check': {'q': '先判断什么？', 'yes': '是', 'no': '否', 'basis': 'author'},
                                                       'ask': list(asks), 'overturns': '推翻的前提', 'why': '诊断', 'question': 'D1', 'sections': ['S1'], 'quotes': [q(pid)],
                                                       'examples': ['例子'], 'warned': ''}
    return {'up': [{'ref': 'M01', 'text': NET_Q, 'why': '因为', 'answer': ans('P003')}],
            'down': [{'ref': '', 'text': '是甲还是乙？', 'kind': '竞争解释', 'why': '因为', 'answer': ans('P010', ('S2',))}],
            'solutions': [sol('换掉一个问法', 'P003'), sol('没有原话的卡', 'P010')],
            'threads': [{'id': 'S1', 'claim': '被看重的东西越稀缺，旁人越倾向怀疑它的来路', 'paragraph_id': 'P001', 'quote': sentence(1)[:20]},
                        {'id': 'S2', 'claim': '决定走向的是约束条件而不是个人意愿', 'paragraph_id': 'P020', 'quote': sentence(20)[:20]}]}


class Input(Base):
    def test_prompt_is_built_from_the_v4_record_the_cited_paragraphs_and_the_net_questions_only(self):
        p = self.plan(); prompt = p['prompt']
        self.assertIn('这一集的概述文字', prompt); self.assertIn('第一条线', prompt); self.assertIn('点V1是一个机制', prompt)
        self.assertIn(NET_Q, prompt); self.assertIn('M01 | 看重与怀疑 | ', prompt); self.assertIn('一个机制的一句话', prompt)
        for pid in ('P003', 'P004', 'P010', 'P001', 'P002', 'P020', 'P021', 'P030', 'P031'): self.assertIn(f'[{pid}] ', prompt, pid)
        self.assertIn(sentence(3), prompt)
        # a paragraph nothing cites (no point, no thread among its first two cited paragraphs) is not in the input: the transcript is not sent
        for pid in ('P007', 'P015', 'P025', 'P035', 'P040', 'P022', 'P005'):
            self.assertNotIn(f'[{pid}] ', prompt, pid); self.assertNotIn(sentence(int(pid[1:])), prompt, pid)
        self.assertEqual(p['pids'], sorted(p['pids'])); self.assertEqual(len(p['pids']), 9)
        self.assertLess(len(prompt), 6000)

    def test_kept_and_not_kept_points_are_labelled_and_quotes_travel_with_them(self):
        prompt = self.plan()['prompt']
        self.assertIn('（留下）', prompt); self.assertIn('（未留下）', prompt)
        self.assertIn(f'原话「{sentence(3)[:20]}」[P003]', prompt)

    def test_input_files_are_written_under_out_only_and_say_what_was_cut(self):
        before = tree(self.root)
        self.plan()
        self.assertEqual(tree(self.root), before)
        d = json.loads((self.out / 'reason' / 'input.json').read_text())
        self.assertEqual(d['points_visible'], 2); self.assertEqual(d['threads'], 2); self.assertEqual(d['paragraph_selection']['cut'], [])
        self.assertTrue((self.out / 'reason' / 'prompt-reason.txt').is_file())

    def test_the_paragraph_cap_is_respected_whole_paragraphs_only_and_the_cut_is_recorded(self):
        p = self.plan(para_cap=250)
        sel = p['selection']
        self.assertLessEqual(sel['chars'], 250)
        self.assertEqual(sel['chars'], sum(len(p['prep']['shown'][x]) for x in p['pids']))
        self.assertTrue(sel['cut']); self.assertTrue(all(c['paragraph_id'] not in p['pids'] for c in sel['cut']))
        # the visible points' quote paragraphs come first, so they survive the cut
        self.assertIn('P003', p['pids']); self.assertIn('P010', p['pids'])
        self.assertLess(len(p['pids']), 9)
        # and the product cap is the module's
        self.assertEqual(pr.select_paragraphs(p['prep'], p['rec'], p['card'])[1]['cap'], pr.MAX_PARA_CHARS)

    def test_a_missing_v4_record_refuses_before_any_call(self):
        L.record_path(self.root, self.key).unlink()
        with self.assertRaisesRegex(ValueError, 'podcast-v4'): self.plan()

    def test_no_net_question_is_allowed(self):
        st.write_json(st.path(self.root, 'net.json'), {'mechanisms': []})
        self.assertIn('（现在没有）', self.plan()['prompt'])


class Schema(unittest.TestCase):
    def test_up_may_be_empty_and_the_v3_shapes_are_kept(self):
        self.assertEqual(pr.SCHEMA['properties']['up']['minItems'], 0)
        self.assertEqual(sorted(pr.SCHEMA['properties']), ['down', 'solutions', 'threads', 'up']); self.assertIn('threads', pr.SCHEMA['required'])
        self.assertEqual(pr.SCHEMA['properties']['threads']['items']['required'], ['id', 'claim', 'paragraph_id', 'quote'])
        self.assertEqual(pr.SCHEMA['properties']['solutions']['items'], L.SCHEMA_V35['properties']['solutions']['items'])
        self.assertEqual(pr.SCHEMA['properties']['down']['items']['properties']['kind']['enum'], ['决定因素', '竞争解释'])
        self.assertEqual(pr.SCHEMA['properties']['up']['items']['properties']['answer']['required'], ['text', 'quote', 'alternative', 'reversal', 'sections'])

    def test_the_prompt_keeps_the_v3_wording_for_the_three_parts(self):
        for w in ('竞争解释', '决定因素', 'when', 'check', 'ask', 'overturns', 'warned', 'alternative', 'reversal', '另一种解释', '评判标准', '宁少勿滥', '他的口味'):
            self.assertIn(w, pr.PROMPT.replace('{rubric}', 'x') + pr.rr.RUBRIC + v4.taste_block() if w in ('评判标准', '宁少勿滥', '他的口味') else pr.PROMPT, w)
        self.assertNotIn('词元', pr.PROMPT)

    def test_the_prompt_asks_for_mechanisms_not_people_and_one_claim_per_thread(self):
        for w in ('threads', '40 个汉字', '不以任何人、节目或公司为主语', '抽象要求', '依据：', '全部，顺序不变'): self.assertIn(w, pr.PROMPT, w)


class Validation(unittest.TestCase):
    paras = {f'P{i:03d}': sentence(i) for i in range(1, N + 1)}
    nets = [{'mid': 'M01', 'short': '看重与怀疑', 'question': NET_Q, 'sentence': 's'}]

    def v(self, out): return pr.validate(out, self.paras, ['S1', 'S2'], self.nets)

    def test_good_items_are_kept_in_the_v3_shape_and_the_up_text_is_the_nets(self):
        r = self.v(good_output())
        self.assertEqual([u['qid'] for u in r['up']], ['M01']); self.assertEqual(r['up'][0]['text'], NET_Q)
        self.assertEqual(r['down'][0]['qid'], 'D1'); self.assertEqual(r['down'][0]['answer']['sections'], ['S2'])
        self.assertEqual(r['down'][0]['answer']['quote'], {'paragraph_id': 'P010', 'quote': sentence(10)[:20]})
        self.assertEqual([c['solution'] for c in r['solutions']], ['换掉一个问法', '没有原话的卡'])
        self.assertEqual(r['solutions'][0]['qid'], 'D1'); self.assertEqual(r['solutions'][0]['sections'], ['S1'])
        self.assertEqual(r['dropped'], []); self.assertEqual(r['threads'], [])   # no thread_refs given: the threads check is off

    def test_a_quote_that_is_not_verbatim_drops_the_item_and_records_it(self):
        o = good_output()
        o['up'][0]['answer']['quote']['quote'] = '根本不在原文里的一句话'
        o['down'][0]['answer']['quote'] = {'paragraph_id': 'P011', 'quote': sentence(10)[:20]}   # real text, wrong paragraph
        o['solutions'][0]['quotes'] = [{'paragraph_id': 'P003', 'quote': '编造的一句'}]
        o['solutions'][1]['quotes'] = [{'paragraph_id': 'P999', 'quote': '段落不存在'}]
        r = self.v(o)
        self.assertEqual((r['up'], r['down'], r['solutions']), ([], [], []))
        whys = [d['why'] for d in r['dropped']]
        self.assertEqual(whys.count('quote not verbatim in the cited paragraph'), 3); self.assertIn('paragraph not found', whys)
        self.assertEqual({d['where'] for d in r['dropped'] if d['where'] != 'solution'}, {'up U1', 'down D1', 'solution quote'})
        self.assertEqual(sum(1 for d in r['dropped'] if d['where'] == 'solution'), 2)   # both cards named as dropped

    def test_the_model_may_cite_any_paragraph_of_the_whole_episode(self):
        o = good_output(); o['down'][0]['answer']['quote'] = {'paragraph_id': 'P037', 'quote': sentence(37)[:20]}   # a paragraph that was not sent
        self.assertEqual(self.v(o)['down'][0]['answer']['quote']['paragraph_id'], 'P037')

    def test_an_up_ref_outside_the_net_is_dropped_and_up_may_be_empty(self):
        o = good_output(); o['up'][0]['ref'] = 'M99'
        r = self.v(o)
        self.assertEqual(r['up'], []); self.assertEqual(r['dropped'][0]['why'], 'ref is not one of the 网 questions')
        o['up'] = []
        self.assertEqual(self.v(o)['up'], [])
        self.assertEqual(pr.validate({'up': [], 'down': [], 'solutions': []}, self.paras, ['S1'], [])['counts']['solutions_kept'], 0)

    def test_unknown_thread_ids_are_removed_and_a_solution_without_a_valid_thread_or_two_questions_is_dropped(self):
        o = good_output()
        o['solutions'][0]['sections'] = ['R9']
        o['solutions'][1]['ask'] = ['先做这个', '一个问题？']
        r = self.v(o)
        self.assertEqual(r['solutions'], [])
        o = good_output(); o['down'][0]['answer']['sections'] = ['S2', 'S7']
        r = self.v(o)
        self.assertEqual(r['down'][0]['answer']['sections'], ['S2']); self.assertEqual(r['counts']['section_refs_dropped'], 1)

    def test_a_speaker_label_copied_into_a_quote_is_removed_not_trusted(self):
        o = good_output(); o['solutions'][0]['quotes'] = [{'paragraph_id': 'P003', 'quote': '〔甲〕' + sentence(3)[:15]}]
        c = self.v(o)['solutions'][0]
        self.assertNotIn('〔', c['quotes'][0]['quote'])

    def test_a_solution_card_points_to_the_down_question_that_was_kept_by_position(self):
        o = good_output()
        o['down'].insert(0, {'ref': '', 'text': '被去掉的', 'kind': '决定因素', 'why': '', 'answer': {**o['down'][0]['answer'], 'quote': {'paragraph_id': 'P010', 'quote': '没有'}}})
        o['solutions'][0]['question'] = 'D1'; o['solutions'][1]['question'] = 'D2'
        r = self.v(o)
        self.assertEqual([x['text'] for x in r['down']], ['是甲还是乙？'])
        self.assertEqual([c['qid'] for c in r['solutions']], [None, 'D1'])


class Threads(unittest.TestCase):
    paras = Validation.paras
    refs = {'S1': ['P001', 'P002', 'P005'], 'S2': ['P020', 'P021']}

    def v(self, out, names=('付宇', '弃本读专')): return pr.validate(out, self.paras, ['S1', 'S2'], Validation.nets, self.refs, names)

    def test_every_thread_gets_its_claim_in_order_with_a_verbatim_quote(self):
        r = self.v(good_output())
        self.assertEqual([x['id'] for x in r['threads']], ['S1', 'S2']); self.assertEqual(r['dropped'], [])
        self.assertEqual(r['counts']['threads_expected'], 2); self.assertEqual(r['counts']['threads_kept'], 2); self.assertEqual(r['counts']['thread_person_flags'], 0)
        o = good_output(); o['threads'].reverse()
        self.assertEqual([x['id'] for x in self.v(o)['threads']], ['S1', 'S2'])   # the record's order, not the model's

    def test_a_missing_overlong_unquoted_or_foreign_paragraph_claim_is_dropped_and_recorded(self):
        o = good_output()
        o['threads'] = [{**o['threads'][0], 'claim': '长' * 41}, {**o['threads'][1], 'quote': '根本不在原文里的一句话'}]
        r = self.v(o)
        self.assertEqual(r['threads'], []); self.assertEqual(r['counts']['threads_kept'], 0)
        self.assertEqual(sorted(d['why'] for d in r['dropped'] if d['where'].startswith('thread')), ['claim longer than 40 characters', 'quote not verbatim in the cited paragraph'])
        o = good_output(); o['threads'][0]['paragraph_id'] = 'P020'; o['threads'].pop()    # P020 is not a paragraph of S1; S2 has no claim
        r = self.v(o)
        self.assertEqual(r['threads'], []); self.assertEqual(sorted(d['why'] for d in r['dropped'] if d['where'].startswith('thread')),
                                                           ['no claim for this thread', "paragraph is not one of the thread's paragraphs"])
        self.assertEqual(self.v(good_output())['threads'][0]['claim'], '被看重的东西越稀缺，旁人越倾向怀疑它的来路')
        self.assertLessEqual(len(self.v(good_output())['threads'][0]['claim']), pr.MAX_CLAIM)

    def test_a_claim_that_starts_with_a_person_or_show_name_is_flagged_not_dropped(self):
        o = good_output(); o['threads'][0]['claim'] = '付宇离开是因为重新判断了自己的优势'
        o['threads'][1]['claim'] = '这一条的主语很长很长，后面才提到弃本读专'    # a name beyond the first 6 characters is not flagged
        r = self.v(o)
        self.assertEqual(len(r['threads']), 2); self.assertEqual([f['name'] for f in r['thread_flags']], ['付宇'])
        self.assertEqual(r['threads'][0]['person_subject'], '付宇'); self.assertIsNone(r['threads'][1]['person_subject']); self.assertEqual(r['counts']['thread_person_flags'], 1)

    def test_names_come_from_the_speaker_sidecar_and_the_title_not_from_generic_labels(self):
        prep = {'speakers': {'speakers': [{'key': '0', 'name': '付宇'}, {'key': '1'}]}, 'inp': {'title': '弃本读专 | 为什么在爆火时离开？'}}
        n = pr.person_names(prep, {'podcast': {'show': '某某播客'}})
        self.assertIn('付宇', n); self.assertIn('弃本读专', n); self.assertIn('某某播客', n); self.assertNotIn('说话人2', n)
        self.assertEqual(pr.person_subject('弃本读专里谈到', n), '弃本读专'); self.assertEqual(pr.person_subject('技术拐点上', n), '')


class Run(Base):
    def mock(self, calls, out=None):
        def call(root, key, step, prompt, schema, model=None):
            calls.append((step, prompt, model)); return (out or good_output()), model
        return call

    def test_end_to_end_with_a_mock_writes_only_under_out_and_records_the_step(self):
        calls = []
        with patch.object(L, 'model_choice', return_value='sol61'):
            r = pr.run(self.root, self.item, self.out, call=self.mock(calls))
        self.assertEqual([(c[0], c[2]) for c in calls], [(pr.STEP, 'sol61')])
        self.assertEqual([u['step'] for u in r['usage']], [pr.STEP]); self.assertTrue(r['usage'][0]['estimate'])
        self.assertEqual(len(r['validated']['solutions']), 2); self.assertEqual(r['validated']['counts']['threads_expected'], 2)
        for f in ('input.json', 'prompt-reason.txt', 'raw.json', 'validated.json', 'usage.json'): self.assertTrue((self.out / 'reason' / f).is_file(), f)

    def test_a_stored_raw_output_is_reused_and_force_pays_again(self):
        calls = []
        with patch.object(L, 'model_choice', return_value='sol61'):
            pr.run(self.root, self.item, self.out, call=self.mock(calls)); pr.run(self.root, self.item, self.out, call=self.mock(calls))
            self.assertEqual(len(calls), 1)
            pr.run(self.root, self.item, self.out, call=self.mock(calls), force=True)
        self.assertEqual(len(calls), 2)

    def test_refused_before_sending_when_the_estimate_passes_the_cap(self):
        calls = []
        with patch.object(L, 'MAX_INPUT', 1000), patch.object(L, 'model_choice', return_value='sol61'), self.assertRaises(ValueError): pr.run(self.root, self.item, self.out, call=self.mock(calls))
        self.assertEqual(calls, [])

    def test_a_failed_call_still_records_its_usage(self):
        def boom(root, key, step, prompt, schema, model=None): raise ValueError('模型调用失败')
        with patch.object(L, 'model_choice', return_value='sol61'), self.assertRaises(ValueError): pr.run(self.root, self.item, self.out, call=boom)
        u = json.loads((self.out / 'reason' / 'usage.json').read_text())
        self.assertEqual([(x['step'], x['status']) for x in u], [(pr.STEP, 'FAILED')])


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class Judge(Base):
    def old_v(self):
        v = pr.validate(good_output(), Validation.paras, ['S1', 'S2'], Validation.nets)
        return runner.norm_new(v)

    def verdict(self, mapping):
        """A judge answer keyed by A / B; the old version is the one that mapping makes A or B."""
        o, n = [k for k, v in mapping.items() if v == 'old'][0], [k for k, v in mapping.items() if v == 'new'][0]
        idea = lambda i, ver, cov: {'id': f'{ver}{i}', 'version': ver, 'idea': f'想法{i}', 'covered_by_other': cov, 'note': ''}
        return {'ideas_solutions': [idea(1, o, 'same'), idea(2, o, 'equally_useful'), idea(3, o, 'no'), idea(1, n, 'same')],
                'ideas_reasoning': [idea(1, o, 'no'), idea(1, n, 'no')],
                'unsupported_' + o: [], 'unsupported_' + n: [{'statement': 's', 'why': 'w'}],
                'solutions_preference': {'better': n, 'why': '新的更好用'},
                'thread_statements': [{'version': o, 'text': '旧一', 'subject': 'person_event'}, {'version': o, 'text': '旧二', 'subject': 'person_event'},
                                      {'version': n, 'text': '新一', 'subject': 'mechanism'}, {'version': n, 'text': '新二', 'subject': 'person_event'}]}

    def run_judge(self, rng):
        seen = []

        def jcall(step, prompt, schema):
            seen.append(prompt)
            mp = json.loads((self.out / 'judge' / 'mapping.json').read_text())   # written before the call
            v = self.verdict(mp)
            v.setdefault('unsupported_A', []); v.setdefault('unsupported_B', [])
            return v, {'step': step, 'model': 'judge', 'estimate': 1, 'input_tokens': None, 'output_tokens': None}
        with patch.object(L, 'model_choice', return_value='sol61'):
            prep = v4.prepare(self.root, self.item)
            r = runner.step_judge(prep, self.old_v(), self.old_v(), self.out, jcall, rng=rng)
        return r, seen[0]

    def test_mapping_is_recorded_hidden_from_the_prompt_and_applied_to_the_score(self):
        r, prompt = self.run_judge(random.Random(3))
        mp = json.loads((self.out / 'judge' / 'mapping.json').read_text())
        self.assertEqual(sorted(mp.values()), ['new', 'old'])
        for w in ('old', 'new', '旧版', '新版', '旧', '12-07', '推理调用', 'sol61'): self.assertNotIn(w, prompt, w)
        self.assertIn('【A】', prompt); self.assertIn('【B】', prompt)
        s = r['score']
        self.assertEqual((s['solutions']['old_ideas'], s['solutions']['new_ideas'], s['solutions']['old_covered_by_new']), (3, 1, 2))
        self.assertEqual(s['reasoning']['share'], 0.0)
        self.assertEqual(s['unsupported'], {'old': 0, 'new': 1}); self.assertEqual(s['solutions_preference']['better'], 'new')
        self.assertEqual((s['threads']['old']['person_event'], s['threads']['new']['person_event'], s['threads']['new']['statements']), (2, 1, 2))
        self.assertIn('主线', prompt); self.assertIn('(e)', prompt)
        self.assertTrue(r['mapping'] == mp)

    def test_both_labellings_occur_and_a_stored_verdict_is_not_paid_twice(self):
        got = set()
        for i in range(40):
            with tempfile.TemporaryDirectory() as t:
                m = runner.h.assign_ab(random.Random(i)); got.add(m['A'])
        self.assertEqual(got, {'old', 'new'})
        self.run_judge(random.Random(1))
        calls = []
        prep = v4.prepare(self.root, self.item)
        runner.step_judge(prep, self.old_v(), self.old_v(), self.out, lambda *a: calls.append(a) or ({}, {}))
        self.assertEqual(calls, [])

    def test_the_judge_prompt_holds_the_quoted_paragraphs_not_the_transcript(self):
        r, prompt = self.run_judge(random.Random(5))
        self.assertIn('[P003 @', prompt); self.assertIn('[P010 @', prompt)
        self.assertNotIn(sentence(25), prompt); self.assertLess(len(prompt), 8000)

    def test_a_quoted_paragraph_is_capped_at_300_characters_around_the_cited_sentence(self):
        long = ''.join(f'这是第{i:03d}句很长很长的话，内容各不相同。' for i in range(60))
        prep = {'meta': {'P001': {'start_ms': 61000}, 'P002': {'start_ms': 0}}, 'shown': {'P001': long, 'P002': '短段落。'}}
        line = runner.capped_line(prep, 'P001', ['这是第040句很长很长的话'])
        body = line.split('] ', 1)[1]
        self.assertTrue(line.startswith('[P001 @1:01]')); self.assertLessEqual(len(body), runner.PARA_CAP + 2)
        self.assertIn('第040句', body); self.assertTrue(body.startswith('…') and body.endswith('…'))
        self.assertTrue(runner.capped_line(prep, 'P001', ['没有这句话的内容'])[13:].startswith('这是第000句'))   # not found: the head of the paragraph
        self.assertEqual(runner.capped_line(prep, 'P002', ['短段落'])[-4:], '短段落。')   # a short paragraph is whole

    def test_old_headings_and_new_claims_are_rendered_the_same_way(self):
        new = {**self.old_v(), 'threads': ['机制一的判断']}; old = {**self.old_v(), 'threads': ['阅读小节的标题']}
        a, b = runner.render_version(new), runner.render_version(old)
        self.assertTrue(a.startswith('【主线（每条一句话）】\n1. 机制一的判断\n')); self.assertTrue(b.startswith('【主线（每条一句话）】\n1. 阅读小节的标题\n'))
        self.assertEqual(a.split('\n', 2)[0], b.split('\n', 2)[0])

    def test_bars(self):
        sc = lambda sc_, rc, un, uo=0, pe=0: {'solutions': {'share': sc_}, 'reasoning': {'share': rc}, 'unsupported': {'new': un, 'old': uo}, 'threads': {'new': {'person_event': pe}}}
        v = {'solutions': [1], 'threads': ['甲', '乙'], 'thread_counts': {'threads_expected': 2, 'threads_kept': 2}}
        self.assertTrue(runner.bars(sc(2 / 3, 2 / 3, 0, 0), v, 25000)['all'])
        self.assertFalse(runner.bars(sc(0.6, 1, 0), v, 100)['solutions'])
        self.assertFalse(runner.bars(sc(1, 0.6, 0), v, 100)['reasoning'])
        self.assertFalse(runner.bars(sc(1, 1, 2, 1), v, 100)['unsupported'])
        self.assertFalse(runner.bars(sc(1, 1, 0), v, 25001)['input_tokens'])
        self.assertFalse(runner.bars(sc(1, 1, 0), {**v, 'solutions': []}, 100)['solutions'])       # the new version needs at least one 解法
        self.assertTrue(runner.bars(sc(1, 1, 0, 0, 1), v, 100)['threads']); self.assertFalse(runner.bars(sc(1, 1, 0, 0, 2), v, 100)['threads'])   # criterion 5: at most 1 person / event claim
        self.assertFalse(runner.bars(sc(1, 1, 0), {**v, 'thread_counts': {'threads_expected': 3, 'threads_kept': 2}}, 100)['threads'])             # a thread without a claim
        self.assertFalse(runner.bars(sc(1, 1, 0), {'solutions': [1]}, 100)['all'])
        self.assertTrue(runner.bars(sc(None, None, 0), v, 100)['all'])                         # nothing to cover in the old version

    def test_results_file_is_plain_chinese_and_carries_no_ids(self):
        r, _ = self.run_judge(random.Random(2))
        b = runner.bars(r['score'], self.old_v(), 20000)
        text = runner.results_md('E1', self.old_v(), self.old_v(), [], [{'step': pr.STEP, 'input_tokens': 20000}], r, {'name': 'DeepSeek Flash High', 'why': '另一家'}, b, 5000)
        import re
        self.assertIn('不成立', text); self.assertIn('20,000 Token（实际计数）', text)
        self.assertIsNone(re.search(r'\b[MDQNS]\d{1,2}\b|P\d{3}|sid', text))


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class DryRun(Base):
    def test_dry_run_makes_no_call_and_writes_only_under_out(self):
        before = tree(self.root)
        old = {'version': 'reading-record-v3.4', 'model': 'sol61', 'up': [], 'down': [], 'solutions': [], 'merge': {}}

        def no(*a, **k): raise AssertionError('a model call was attempted')
        with patch.object(h, 'load_item', return_value=self.item), patch.object(L, 'call', no), patch.object(v4, 'default_call', no), patch('candidate_provider.invoke', no), \
                patch.dict('os.environ', {'DEEPSEEK_API_KEY': 'x'}), patch.object(L, 'model_choice', return_value='sol61'), \
                patch.dict(runner.EXPS, {'T': {'key': self.key, 'label': '合成'}}), patch.object(runner, 'old_record', return_value=(old, 'synthetic')):
            r = runner.dry_run('T', self.root, self.out)
        self.assertEqual(tree(self.root), before)
        self.assertEqual({c['version'] for c in r['calls']}, {'new', 'old', 'judge'})
        new = [c for c in r['calls'] if c['version'] == 'new']
        self.assertEqual(len(new), 1); self.assertEqual(new[0]['step'], pr.STEP); self.assertGreater(new[0]['estimate'], 10500)
        self.assertEqual(r['totals']['new'], new[0]['estimate'])
        self.assertTrue((self.out / 'dry-run.json').is_file()); self.assertTrue((self.out / 'reason' / 'prompt-reason.txt').is_file())
        self.assertEqual(r['judge']['different_family'], True)
        # nothing was written outside out: the only new files are under out
        self.assertTrue(all(p.is_relative_to(self.out) for p in self.tmp.rglob('*') if p.is_file() and p not in {q for q in self.root.rglob('*')}))

    def test_the_product_data_folder_is_refused(self):
        pd = self.tmp / 'private-data'; pd.mkdir()
        with self.assertRaises(ValueError): h.check_root(pd)
        with self.assertRaises(SystemExit), patch.object(runner, 'HERE', self.tmp): runner.require_prereg()

    def test_the_success_bar_is_written_before_any_run(self):
        text = (RESEARCH_ROOT / 'dec08-expA' / 'RESULTS.md').read_text()
        self.assertIn(runner.PREREG_MARK, text); self.assertIn('2/3', text); self.assertIn('25,000 Token', text); runner.require_prereg()
        self.assertIn('5. 主线提炼', text); self.assertIn('12-08', text); self.assertIn('应用户要求加入', text); self.assertIn('300 字', text)
        self.assertNotIn('词元', text)

    def test_the_two_experiments_are_the_brief_s_items(self):
        self.assertEqual(runner.EXPS['E1']['key'], 'Xiaoyuzhou:xiaoyuzhou-6af5472a14d01a26f8a8af9e'); self.assertEqual(runner.EXPS['E2']['key'], 'Xiaoyuzhou:xiaoyuzhou-6ad80d28b381c0fcba1945c0')


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class OldVersion(Base):
    def test_e1_old_is_the_newest_plain_v3_record_with_solutions_in_history(self):
        d = L.folder(self.root) / 'history'; d.mkdir(parents=True, exist_ok=True)
        base = L.safe_key(self.key)
        mk = lambda name, **kw: L.write_json(d / name, {'version': 'reading-record-v3.4', 'generated_at': '2026-11-26T15:15:22+01:00', 'solutions': [{'solution': 's'}], **kw})
        mk(f'{base}-2026-11-17T20-29-58-01-00.json', version='reading-record-v3.1', generated_at='2026-11-17T20:29:58+01:00')
        mk(f'{base}-2026-11-26T15-15-22-01-00.json')
        mk(f'{base}-2026-11-26T15-21-19-01-00-before-reconcile.json', generated_at='2026-11-27T00:00:00+01:00')   # a working copy, not a stored version
        mk(f'{base}-2026-12-07T23-00-00-01-00.json', contract='podcast-v4', version='podcast-v4', generated_at='2026-12-07T23:00:00+01:00')
        rec, name = runner.old_e1(self.root, self.key)
        self.assertEqual((rec['version'], name), ('reading-record-v3.4', f'{base}-2026-11-26T15-15-22-01-00.json'))

    def test_e1_old_without_a_stored_record_is_refused(self):
        with self.assertRaises(ValueError): runner.old_e1(self.root, self.key)


if __name__ == '__main__': unittest.main()
