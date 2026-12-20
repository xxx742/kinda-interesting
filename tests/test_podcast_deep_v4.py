"""12-07 experiment method v4 and its harness: quote validation, two-tier check, coverage, blind A/B mapping, dry run, write boundaries. Mocks only; no model."""
from paths import RESEARCH_ROOT
import json, random, sys, tempfile, unittest
import youdianyisi_cards as cards
import youdianyisi_store as st
from pathlib import Path
from unittest.mock import patch

import podcast_deep_v4 as v4
import podcast_speakers as ps
import reading_record_live as L
RESEARCH_DIR = RESEARCH_ROOT / 'dec07-exp'
HAS_RESEARCH_RUNNER = (RESEARCH_DIR / 'run.py').is_file()
if HAS_RESEARCH_RUNNER:
    sys.path.insert(0, str(RESEARCH_DIR))
    import harness as h
    import run as runner

SHA = 'b' * 64
N = 40


def sentence(i): return f'第{i}段的内容是这样的，说话人在这里讲了一个很长的例子，用来说明机制{i}如何起作用，数据是{i * 7}个。'


def make_item():
    segs = [{'id': 'seg-%05d' % (i + 1), 'start_ms': i * 60000, 'end_ms': i * 60000 + 50000, 'text': sentence(i + 1)} for i in range(N)]
    return {'_key': 'Xiaoyuzhou:synthetic', 'kind': 'episode', 'title': '合成的一期', '_transcript_status': {'valid': True}, '_revision': 'dec07-exp',
            'transcript': {'text_sha256': SHA, 'segments': segs}, 'content': {'text': '\n'.join(s['text'] for s in segs)},
            'audio': {'duration_ms': N * 60000}, 'podcast': {'description': '节目简介'}}


def tree(root): return sorted((str(p.relative_to(root)), p.stat().st_size) for p in Path(root).rglob('*') if p.is_file())


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        self.tmp = Path(t.name); self.root = self.tmp / 'exp-root'; self.out = self.tmp / 'out'
        self.root.mkdir(); self.item = make_item()

    def sidecar(self):
        al = [{'id': s['id'], 'start_ms': s['start_ms'], 'end_ms': s['end_ms'], 'speaker': i % 2, 'overlap_ratio': .9} for i, s in enumerate(self.item['transcript']['segments'])]
        ps.import_aligned(self.root, self.item, al, {'0': '甲', '1': '乙'})

    def prep(self): return v4.prepare(self.root, self.item)


def point(pid='P003', quote=None, **kw):
    q = quote if quote is not None else sentence(3)[:20]
    return {'kind': '新机制', 'this_source': '一个机制', 'basis': '一个例子', 'basis_kind': '案例', 'who': ['甲'], 'exchange': '', 'paragraph_id': pid, 'quote': q, 'support_ids': [], **kw}


class Validation(Base):
    def test_quote_must_be_verbatim_in_the_cited_paragraph(self):
        inp = self.prep()['inp']
        out = {'overview': 'o', 'threads': [], 'points': [
            point('P003'),                                           # verbatim
            point('P003', quote='第 3 段 的内容是这样的'.replace(' ', '')),  # whitespace-insensitive ok
            point('P003', quote='根本不在原文里的一句话'),                # not verbatim
            point('P004', quote=sentence(3)[:20]),                    # real text, wrong paragraph
            point('P999'),                                            # paragraph does not exist
            point('P005', quote='')]}                                 # empty
        v = v4.validate(out, inp)
        self.assertEqual([p['paragraph_id'] for p in v['points']], ['P003', 'P003'])
        self.assertEqual(v['offered'], 6)
        self.assertEqual(len(v['dropped']), 4)
        self.assertEqual([p['sid'] for p in v['points']], ['V1', 'V2'])

    def test_speaker_label_in_a_quote_is_ignored_not_trusted(self):
        inp = self.prep()['inp']
        v = v4.validate({'points': [point('P003', quote='〔甲〕' + sentence(3)[:15])]}, inp)
        self.assertEqual(len(v['points']), 1)
        self.assertNotIn('〔', v['points'][0]['quote'])

    def test_overlong_quote_dropped(self):
        inp = self.prep()['inp']
        inp['paragraphs']['P003'] = '字' * 400
        self.assertEqual(v4.validate({'points': [point('P003', quote='字' * 200)]}, inp)['points'], [])

    def test_support_and_thread_refs_are_filtered(self):
        inp = self.prep()['inp']
        v = v4.validate({'points': [point('P003', support_ids=['P004', 'P003', 'P404', 'P004', 'P005', 'P006', 'P007'])],
                         'threads': [{'title': 't', 'reading': ['r'], 'source_paragraphs': ['P001', 'P500']}]}, inp)
        self.assertEqual(v['points'][0]['support_ids'], ['P004', 'P005', 'P006'])
        self.assertEqual(v['threads'][0]['source_paragraphs'], ['P001'])
        self.assertEqual(v['thread_refs_dropped'], 1)


class Tiers(Base):
    def test_two_tiers_only_and_unknown_or_missing_reads_as_not_wanted(self):
        self.assertEqual(v4.CHECK_SCHEMA['properties']['items']['items']['properties']['tier']['enum'], ['有意思', '不要'])
        v = v4.validate({'points': [point('P001', quote=sentence(1)[:15]), point('P002', quote=sentence(2)[:15]), point('P003'), point('P004', quote=sentence(4)[:15])]}, self.prep()['inp'])
        out = {'items': [{'sid': 'V1', 'tier': '有意思', 'supported': True, 'why': ''}, {'sid': 'V2', 'tier': '常识可用', 'supported': True, 'why': ''},
                         {'sid': 'V3', 'tier': '有意思', 'supported': False, 'why': ''}]}  # V4 missing
        v4.apply_check(v, out)
        self.assertEqual([p['tier'] for p in v['points']], ['有意思', '不要', '有意思', '不要'])
        self.assertEqual(v['visible'], ['V1'])  # unsupported or 不要 never visible

    def test_check_prompt_carries_each_point_with_its_paragraph_and_speakers(self):
        self.sidecar(); prep = self.prep()
        v = v4.validate({'points': [point('P003', who=['甲', '乙'], exchange='乙追问了甲', support_ids=['P004'])]}, prep['inp'])
        text = v4.check_prompt(v, prep)
        for needle in ('V1', '[P003]', '[P004]', '乙追问了甲', '甲、乙', '〔甲〕'): self.assertIn(needle, text)


class Prompt(Base):
    def test_speaker_labels_keep_paragraph_ids_and_plain_text(self):
        self.sidecar(); prep = self.prep()
        self.assertEqual(list(prep['shown']), list(prep['inp']['paragraphs']))
        self.assertTrue(prep['shown']['P001'].startswith('〔甲〕')); self.assertTrue(prep['shown']['P002'].startswith('〔乙〕'))
        self.assertNotIn('〔', prep['inp']['paragraphs']['P001'])
        self.assertIn('[P002] 〔乙〕', v4.build_prompt(prep))

    def test_without_a_sidecar_no_labels(self):
        prep = self.prep()
        self.assertIsNone(prep['speakers']); self.assertNotIn('〔', v4.build_prompt(prep)); self.assertEqual(prep['shown'], prep['inp']['paragraphs'])

    def test_targets_scale_with_length(self):
        self.assertEqual(v4.targets(83), {'threads': 7, 'points_lo': 8, 'points_hi': 16})
        self.assertEqual(v4.targets(600), {'threads': 12, 'points_lo': 20, 'points_hi': 20})
        self.assertEqual(v4.targets(5)['points_lo'], 1)

    def test_prompt_reuses_the_cards_taste_text_and_asks_for_the_whole_episode(self):
        p = v4.build_prompt(self.prep())
        self.assertIn(v4.taste_block(), p); self.assertIn('他的口味', p); self.assertIn('从头读到尾', p); self.assertIn('exchange', p)
        self.assertNotIn('词元', p)


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class Coverage(unittest.TestCase):
    def test_windows_by_paragraph_start(self):
        meta = {f'P{i}': {'start_ms': i * 5 * 60000} for i in range(8)}  # 0,5,10,...,35 min: windows 0,0,1,1,2,2,3,3
        c = h.coverage(meta, 40 * 60000, ['P0', 'P4'], ['P2', 'P7'])
        self.assertEqual((c['windows'], c['with_point'], c['with_point_or_cited']), (4, 2, 4))
        self.assertEqual(c['missing_point_windows'], ['10-20 分钟', '30-40 分钟']); self.assertEqual(c['missing_cited_windows'], [])

    def test_last_paragraph_past_the_end_counts_in_the_last_window(self):
        meta = {'P1': {'start_ms': 41 * 60000}}
        self.assertEqual(h.coverage(meta, 40 * 60000, ['P1'], [])['with_point'], 1)


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class MetricsAndOld(Base):
    def test_metrics_counts_visible_points_and_dialogue(self):
        self.sidecar(); prep = self.prep()
        pts = [{**point('P001'), 'tier': '有意思', 'supported': True, 'who': ['甲', '乙']}, {**point('P002'), 'tier': '不要', 'supported': True},
               {**point('P003'), 'tier': '有意思', 'supported': True, 'exchange': '追问'}]
        b = {'label': 'new', 'points': pts, 'offered': 5, 'sections': 3, 'cited': {'P010'}, 'usage': [{'input_tokens': 100, 'output_tokens': 10}, {'estimate': 50}]}
        m = h.metrics(b, prep, N * 60000)
        self.assertEqual((m['points_offered'], m['points_grounded'], m['points_interesting'], m['sections']), (5, 3, 2, 3))
        self.assertEqual(m['dialogue_declared'], 2)
        self.assertEqual(m['dialogue_by_speakers'], 0)  # one speaker per synthetic paragraph
        self.assertEqual(m['input_tokens'], {'total': 150, 'estimated': True})

    def test_old_points_keep_the_three_point_shape_and_write_only_under_out(self):
        prep = self.prep(); prompts = []

        def call(root, key, step, prompt, schema, model=None):
            prompts.append((step, prompt, model))
            if step == 'old-points':
                return {'docs': [{'doc_id': 'D1', 'none_reason': '', 'points': [
                    {'kind': '新机制', 'this_source': 'a', 'basis': 'b', 'basis_kind': '案例', 'paragraph_id': 'D1-P003', 'quote': sentence(3)[:15], 'support_ids': ['D1-P004']},
                    {'kind': '点子', 'this_source': 'a', 'basis': 'b', 'basis_kind': '案例', 'paragraph_id': 'D1-P004', 'quote': '不在原文', 'support_ids': []}]}]}, model
            return {'items': [{'sid': 'O1', 'tier': '有意思', 'supported': True, 'why': 'w'}]}, model
        before = tree(self.root)
        res, usage = h.old_points(self.root, self.item, prep, call, self.out)
        self.assertEqual((res['offered'], len(res['points']), res['points'][0]['tier'], res['points'][0]['support_ids']), (2, 1, '有意思', ['P004']))
        self.assertEqual([s for s, *_ in prompts], ['old-points', 'old-check']); self.assertEqual(tree(self.root), before)
        self.assertTrue((self.out / 'old' / 'points.json').is_file()); self.assertEqual({u['step'] for u in usage}, {'old-points', 'old-check'})


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class Judge(Base):
    def make_call(self, seen):
        def jcall(step, prompt, schema):
            seen.append((step, prompt))
            if step == 'list': return {'items': [{'id': 'J1', 'what': '甲', 'paragraph_ids': ['P003'], 'why': 'w'}, {'id': 'J2', 'what': '乙', 'paragraph_ids': ['P004'], 'why': 'w'},
                                                 {'id': 'J3', 'what': '丙', 'paragraph_ids': ['P005'], 'why': 'w'}]}, {'step': step, 'estimate': 1}
            return {'items': [{'id': 'J1', 'captured': 'A', 'note': ''}, {'id': 'J2', 'captured': 'both', 'note': ''}],
                    'unsupported_A': [{'statement': 's', 'why': 'w'}], 'unsupported_B': []}, {'step': step, 'estimate': 1}
        return jcall

    def test_mapping_recorded_hidden_from_the_judge_and_applied_to_the_score(self):
        prep, seen = self.prep(), []
        for seed in range(6):
            out = self.tmp / f'j{seed}'; seen.clear()
            r = h.judge(prep, '这是第一份结果的正文', '这是第二份结果的正文', out, self.make_call(seen), rng=random.Random(seed))
            m = json.loads((out / 'judge' / 'mapping.json').read_text())
            self.assertEqual(sorted(m), ['A', 'B']); self.assertEqual(sorted(m.values()), ['new', 'old'])
            for step, prompt in seen:
                for word in ('新版', '旧版', 'new', 'old', 'mapping', '映射'): self.assertNotIn(word, prompt)
            a_text = '这是第一份结果的正文' if m['A'] == 'new' else '这是第二份结果的正文'
            self.assertIn(a_text, dict(seen)['verdict'])
            # A captured J1 and J2 (both), B captured J2: the version behind each label gets those
            s = r['score']
            self.assertEqual(s['captured'][m['A']], 2); self.assertEqual(s['captured'][m['B']], 1)
            self.assertEqual(s['unsupported'][m['A']], 1); self.assertEqual(s['unsupported'][m['B']], 0); self.assertEqual(s['neither'], 1)
            self.assertEqual(sorted(p.name for p in (out / 'judge').iterdir() if p.is_file()),
                             ['list.json', 'mapping.json', 'prompt-list.txt', 'prompt-verdict.txt', 'score.json', 'text-A.txt', 'text-B.txt', 'usage.json', 'verdict.json'])

    def test_both_labellings_occur_and_a_stored_judge_is_not_paid_twice(self):
        prep, seen = self.prep(), []
        maps = set()
        for seed in range(12):
            maps.add(tuple(h.assign_ab(random.Random(seed)).items()))
        self.assertEqual(len(maps), 2)
        out = self.tmp / 'jj'
        h.judge(prep, 'x', 'y', out, self.make_call(seen)); n = len(seen)
        h.judge(prep, 'x', 'y', out, self.make_call(seen))
        self.assertEqual((n, len(seen)), (2, 2))

    def test_verdict_prompt_has_only_cited_paragraphs_not_the_transcript(self):
        prep = self.prep()
        items = [{'id': 'J1', 'what': 'w', 'paragraph_ids': ['P003'], 'why': ''}]
        p = h.verdict_prompt(prep, items, '甲（依据段落：P003、P007）', '乙（依据段落：P007、P009、P999）')
        for pid in ('P003', 'P007', 'P009'): self.assertEqual(p.count(f'[{pid} @'), 1)
        self.assertNotIn('[P040 @', p); self.assertNotIn('[P001 @', p); self.assertNotIn('P999 @', p)

    def test_judge_list_prompt_has_the_transcript_and_no_outputs(self):
        p = h.list_prompt(self.prep())
        self.assertIn('[P001 @0:00]', p); self.assertIn('他的口味', p); self.assertNotIn('【A】', p)

    def test_unsupported_and_bars(self):
        j = {'captured': {'new': 10, 'old': 2}, 'unsupported': {'new': 1, 'old': 1}}
        new = {'input_tokens': {'total': 50}}; old = {'input_tokens': {'total': 60}}
        self.assertEqual(h.bars(j, old, new), {'captured': True, 'unsupported': True, 'input_tokens': True, 'all': True})
        self.assertFalse(h.bars({**j, 'captured': {'new': 9, 'old': 2}}, old, new)['captured'])
        self.assertFalse(h.bars({**j, 'unsupported': {'new': 2, 'old': 1}}, old, new)['all'])
        self.assertTrue(h.bars({**j, 'captured': {'new': 5, 'old': 0}}, old, new)['captured']); self.assertFalse(h.bars({**j, 'captured': {'new': 4, 'old': 0}}, old, new)['captured'])
        self.assertFalse(h.bars(j, {'input_tokens': {'total': 40}}, new)['input_tokens'])


class Run(Base):
    def mock(self, calls):
        def call(root, key, step, prompt, schema, model=None):
            calls.append((step, model, prompt))
            if step == v4.STEP_MAIN:
                return {'overview': '概述', 'threads': [{'title': 't', 'reading': ['r'], 'source_paragraphs': ['P001', 'P002']}],
                        'points': [point('P003'), point('P004', quote='原文里没有'), point('P005', quote=sentence(5)[:15], exchange='一来一回', who=['甲', '乙'])]}, 'mock-main'
            return {'items': [{'sid': 'V1', 'tier': '有意思', 'supported': True, 'why': ''}, {'sid': 'V2', 'tier': '不要', 'supported': True, 'why': ''}]}, 'mock-check'
        return call

    def test_new_method_end_to_end_with_mocks(self):
        from reader_settings import path
        settings = path(self.root)
        settings.parent.mkdir(exist_ok=True)
        settings.write_text('{"sources": [], "deep_model": "luna"}')
        calls, before = [], tree(self.root)
        r = v4.run(self.root, self.item, self.out, call=self.mock(calls))
        self.assertEqual([c[0] for c in calls], [v4.STEP_MAIN, v4.STEP_CHECK])
        self.assertEqual(calls[0][1], L.model_choice(self.root)); self.assertEqual(calls[1][1], v4.CHECK_MODEL)
        v = r['validated']
        self.assertEqual((v['offered'], len(v['points']), len(v['dropped'])), (3, 2, 1))   # the bad quote never reaches the check
        self.assertNotIn('原文里没有', calls[1][2])
        self.assertEqual(v['visible'], ['V1']); self.assertEqual([u['step'] for u in r['usage']], [v4.STEP_MAIN, v4.STEP_CHECK])
        self.assertEqual(tree(self.root), before)  # the data root is untouched
        files = {str(p.relative_to(self.out)) for p in self.out.rglob('*') if p.is_file()}
        self.assertEqual(files, {'new/' + n for n in ('input.json', 'prompt-main.txt', 'prompt-check.txt', 'raw-main.json', 'raw-check.json', 'validated.json', 'usage.json')})

    def test_stored_output_is_reused_and_force_pays_again(self):
        calls = []
        v4.run(self.root, self.item, self.out, call=self.mock(calls)); self.assertEqual(len(calls), 2)
        v4.run(self.root, self.item, self.out, call=self.mock(calls)); self.assertEqual(len(calls), 2)
        v4.run(self.root, self.item, self.out, call=self.mock(calls), force=True); self.assertEqual(len(calls), 4)

    def test_refused_before_sending_when_the_estimate_passes_the_cap(self):
        calls = []
        with patch.object(L, 'MAX_INPUT', 1000), self.assertRaises(ValueError): v4.run(self.root, self.item, self.out, call=self.mock(calls))
        self.assertEqual(calls, [])

    def test_a_failed_call_still_records_its_usage(self):
        def boom(root, key, step, prompt, schema, model=None): raise ValueError('模型调用失败')
        with self.assertRaises(ValueError): v4.run(self.root, self.item, self.out, call=boom)
        u = json.loads((self.out / 'new' / 'usage.json').read_text())
        self.assertEqual([(x['step'], x['status']) for x in u], [(v4.STEP_MAIN, 'FAILED')])

    def test_zero_points_skips_the_check_call(self):
        calls = []

        def call(root, key, step, prompt, schema, model=None): calls.append(step); return {'overview': 'o', 'threads': [], 'points': []}, model
        r = v4.run(self.root, self.item, self.out, call=call)
        self.assertEqual((calls, r['validated']['visible']), ([v4.STEP_MAIN], []))



def invoke_mock(calls, fail_check=False, points=None):
    """The model behind reading_record_live.call: routed by the schema. Records (step, prompt)."""
    def invoke(prompt, schema, cfg, run, data=None):
        main = 'threads' in schema['properties']
        calls.append(('main' if main else 'check', prompt))
        if main:
            return {'overview': '这一集的概述', 'threads': [{'title': '第一条线', 'reading': ['甲说了这个。', '乙接话。'], 'source_paragraphs': ['P001', 'P002', 'P999']},
                                                        {'title': '第二条线', 'reading': ['后半段。'], 'source_paragraphs': ['P030']}],
                    'points': points if points is not None else [point('P003', who=['甲', '乙'], exchange='乙追问，甲改写了问题', support_ids=['P004']),
                                                                 point('P005', quote=sentence(5)[:15]), point('P006', quote='不在原文里的话')]}
        if fail_check: raise ValueError('check boom')
        return {'items': [{'sid': 'V1', 'tier': '有意思', 'supported': True, 'why': 'ok'}, {'sid': 'V2', 'tier': '不要', 'supported': True, 'why': ''}]}
    return invoke


class Windows(Base):
    def test_prompt_marks_each_ten_minute_window_and_asks_for_every_window(self):
        p = v4.build_prompt(self.prep())
        for m in ('【0:00–10:00】', '【10:00–20:00】', '【30:00–40:00】'): self.assertIn(m, p)
        self.assertLess(p.index('【10:00–20:00】'), p.index('[P011]')); self.assertGreater(p.index('[P011]'), p.index('【10:00–20:00】'))
        self.assertEqual(p.count('【10:00–20:00】'), 1)
        self.assertIn('每个时间窗口都过一遍', p); self.assertIn('开场寒暄、广告、结尾致谢', p)
        self.assertLess(p.index('【0:00–10:00】'), p.index('[P001]'))
        self.assertNotIn('【', v4.build_prompt(self.prep()).split('正文（')[0].replace('【起止时间】', ''))

    def test_uncovered_windows_are_computed_from_the_validated_points_without_a_call(self):
        prep = self.prep()
        v = v4.validate({'points': [point('P003'), point('P025', quote=sentence(25)[:15])]}, prep['inp'])
        self.assertEqual(v4.uncovered_windows(v, prep), ['10-20 分钟', '30-40 分钟'])
        self.assertEqual(v4.uncovered_windows({'points': []}, prep), ['0-10 分钟', '10-20 分钟', '20-30 分钟', '30-40 分钟'])

    def test_the_stricter_tier_wording_is_gone_and_the_new_rule_is_in_the_prompts(self):
        prep = self.prep(); v = v4.validate({'points': [point('P003')]}, prep['inp'])
        for text in (v4.build_prompt(prep), v4.check_prompt(v, prep)):
            self.assertIn('只有结论、没有机制', text); self.assertIn('哪怕听起来合理', text)
        self.assertIn('个案是否值得报道', v4.check_prompt(v, prep))
        self.assertEqual(v4.TIERS, ('有意思', '不要')); self.assertNotIn('拿不准时往低一档放', v4.V4_CHECK)
        self.assertNotIn('拿不准时往低一档放', cards.CHECK)  # 12-10 (user): the article cards check uses the same tie-break as v4


class Product(Base):
    def setUp(self):
        super().setUp(); self.sidecar(); self.calls = []

    def run_ep(self, **kw):
        # 12-09: L.generate routes an episode to v5 now; these tests are about v4's own product path
        return v4.generate_episode(self.root, self.item, 'dec07-exp', invoke=invoke_mock(self.calls, **{k: v for k, v in kw.items() if k in ('fail_check', 'points')}), **{k: v for k, v in kw.items() if k == 'regenerate'})

    def test_v4_generate_episode_makes_two_calls_and_the_record_carries_the_contract(self):
        from reader_settings import path
        settings = path(self.root)
        settings.parent.mkdir(exist_ok=True)
        settings.write_text('{"sources": [], "deep_model": "luna"}')
        rec = self.run_ep()
        self.assertEqual([c[0] for c in self.calls], ['main', 'check'])
        self.assertEqual((rec['contract'], rec['source_revision'], rec['marker'], rec['key']), ('podcast-v4', 'dec07-exp', 'AI_INTERPRETATION', self.item['_key']))
        self.assertEqual(L.read_json(L.record_path(self.root, self.item['_key']), {})['contract'], 'podcast-v4')
        self.assertEqual([u['step'] for u in rec['usage']], [v4.STEP_MAIN, v4.STEP_CHECK]); self.assertTrue(all(u['estimate'] for u in rec['usage']))
        self.assertEqual(rec['thesis']['text'], '这一集的概述')
        s1 = rec['sections'][0]
        self.assertEqual((s1['heading'], s1['speakers'], s1['paragraphs'][0]['source_paragraphs'], s1['paragraphs'][1]['source_paragraphs']), ('第一条线', ['甲', '乙'], ['P001', 'P002'], []))
        self.assertEqual(rec['dropped'], {'points': 1, 'thread_refs': 1}); self.assertEqual(len(rec['dropped_points']), 1)
        self.assertEqual(rec['points'], {'offered': 3, 'kept': 2, 'visible': 1, 'check': 'DONE'})
        self.assertEqual(rec['uncovered_windows'], ['10-20 分钟', '20-30 分钟', '30-40 分钟'])
        self.assertEqual((rec['up'], rec['down'], rec['solutions']), ([], [], []))
        ledger = [r for r in v4.ledger_rows(self.root)]
        self.assertEqual([(r['call'], r['step'], r['source']) for r in ledger if r.get('meter_duplicate')], [(L.VERSION, 'v4-main', self.item['_key']), (L.VERSION, 'v4-check', self.item['_key'])])

    def test_the_card_has_who_exchange_origin_and_only_interesting_points_are_visible(self):
        self.run_ep()
        card = st.read_json(cards.card_path(self.root, self.item['_key']))
        self.assertEqual((card['origin'], card['marker'], card['checked'], card['source_revision']), ('podcast-v4', 'AI_INTERPRETATION', True, 'dec07-exp'))
        self.assertEqual(card['revision'], cards.revision_of(L.build_input(self.item)))   # cards.generate would skip it as existing
        a, b = card['points']
        for k in ('kind', 'this_source', 'basis', 'basis_kind', 'paragraph_id', 'quote', 'support_ids', 'tier', 'who', 'exchange', 'paragraph', 'support'): self.assertIn(k, a)
        self.assertEqual((a['who'], a['exchange'], a['tier'], a['support_ids']), (['甲', '乙'], '乙追问，甲改写了问题', '有意思', ['P004']))
        self.assertEqual(b['tier'], '不要')
        vis = cards.cards_for(self.root, self.item['_key'])['points']
        self.assertEqual([p['sid'] for p in vis], [a['sid']])
        import youdianyisi_service as ys
        pub = ys.card_public(cards.cards_for(self.root, self.item['_key']))['points'][0]
        self.assertEqual((pub['who'], pub['exchange']), (['甲', '乙'], '乙追问，甲改写了问题'))
        idx = st.read_json(cards.index_path(self.root)); self.assertEqual({r['origin'] for r in idx}, {'podcast-v4'})

    def test_article_reading_stays_on_v3(self):
        art = {'_key': 'wechat:a1', '_revision': 'r', 'kind': 'article', 'title': 'A', 'content': {'text': '第一段。\n第二段。'}}
        with patch.object(L, 'prompt_for', side_effect=RuntimeError('v3 reached')), self.assertRaises(RuntimeError): L.generate(self.root, art, 'r', invoke=invoke_mock(self.calls))
        self.assertEqual(self.calls, [])

    def test_revision_binding_refusals_and_regenerate_keep_history(self):
        with self.assertRaises(L.Stale): v4.generate_episode(self.root, self.item, 'old', invoke=invoke_mock(self.calls))
        self.assertEqual(self.calls, [])
        self.run_ep(); n = len(self.calls)
        with self.assertRaisesRegex(ValueError, '重新生成'): self.run_ep()
        self.assertEqual(len(self.calls), n)
        self.run_ep(regenerate=True); self.assertEqual(len(self.calls), 2 * n)
        self.assertEqual(len(list((L.folder(self.root) / 'history').glob('*.json'))), 1)
        self.assertEqual(len(list(st.path(self.root, 'cards-history').glob('*.json'))), 1)

    def test_a_failed_main_call_writes_nothing_and_a_failed_check_keeps_an_unchecked_card(self):
        def boom(prompt, schema, cfg, run, data=None): raise RuntimeError('x')
        with self.assertRaises(ValueError): v4.generate_episode(self.root, self.item, 'dec07-exp', invoke=boom)
        self.assertFalse(L.record_path(self.root, self.item['_key']).exists())
        rec = self.run_ep(fail_check=True)
        self.assertTrue(rec['points']['check'].startswith('FAILED')); self.assertEqual(rec['points']['visible'], 0)
        card = st.read_json(cards.card_path(self.root, self.item['_key']))
        self.assertFalse(card['checked']); self.assertEqual(cards.cards_for(self.root, self.item['_key'])['points'], [])

    def test_opening_the_reading_view_never_calls_a_model(self):
        self.run_ep()
        with patch.object(L, 'call', side_effect=AssertionError('model called')):
            payload = L.v3_payload(self.root, {'records': {}})
            self.assertEqual(payload['records'][self.item['_key']]['contract'], 'podcast-v4'); self.assertTrue(payload['records'][self.item['_key']]['production'])
            L.augment(self.root, {'ladders': {}, 'questions': {}}); L.standing_payload(self.root, L.registry(self.root))

    def test_import_refuses_on_revision_mismatch_and_writes_the_record_and_card_otherwise(self):
        v4.run(self.root, self.item, self.out, call=lambda root, key, step, prompt, schema, model=None: (
            {'overview': 'o', 'threads': [{'title': 't', 'reading': ['r'], 'source_paragraphs': ['P001']}], 'points': [point('P003', who=['甲'])]}, 'm') if step == v4.STEP_MAIN
            else ({'items': [{'sid': 'V1', 'tier': '有意思', 'supported': True, 'why': ''}]}, 'm'))
        exp = self.out.parent / 'exp-copy'; import shutil; shutil.copytree(self.out, exp)
        before = tree(self.root)
        changed = {**self.item, 'transcript': {**self.item['transcript'], 'segments': [{**s, 'text': s['text'] + '改'} for s in self.item['transcript']['segments']]}}
        with self.assertRaisesRegex(ValueError, '版本已变化'): v4.import_exp(self.root, exp, self.item['_key'], item=changed)
        with self.assertRaisesRegex(ValueError, '另一份内容'): v4.import_exp(self.root, exp, 'Xiaoyuzhou:other', item=self.item)
        self.assertEqual(tree(self.root), before)
        with patch.object(L, 'call', side_effect=AssertionError('model called')):
            rec, card = v4.import_exp(self.root, exp, self.item['_key'], item=self.item)
        self.assertEqual((rec['contract'], rec['imported_from'], rec['source_revision']), ('podcast-v4', 'dec07-exp', 'dec07-exp')); self.assertIn('修改前的提示', rec['import_note'])
        self.assertEqual((card['origin'], card['checked'], len(card['points']), card['points'][0]['who']), ('podcast-v4', True, 1, ['甲']))
        self.assertEqual(rec['sections'][0]['speakers'], ['甲'])
        with self.assertRaisesRegex(ValueError, '已经有播客读透记录'): v4.import_exp(self.root, exp, self.item['_key'], item=self.item)


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class DryRun(Base):
    def test_dry_run_makes_no_call_and_writes_only_under_out(self):
        self.sidecar()
        before = tree(self.root)

        def no(*a, **k): raise AssertionError('a model call was attempted')
        with patch.object(h, 'load_item', return_value=self.item), patch.object(L, 'call', no), patch.object(L, 'generate', no), patch('candidate_provider.invoke', no), \
                patch.dict('os.environ', {'DEEPSEEK_API_KEY': 'x'}), patch.object(L, 'model_choice', return_value='sol61'):
            for exp in ('E1', 'E2'):
                r = runner.dry_run(exp, self.root, self.out / exp)
                self.assertEqual({c['version'] for c in r['calls']}, {'old', 'new', 'judge'} if exp == 'E2' else {'old', 'new', 'judge'})
                self.assertTrue(all(c['estimate'] > 0 for c in r['calls'] if not c.get('no_call'))); self.assertEqual(r['totals']['new'], sum(c['estimate'] for c in r['calls'] if c['version'] == 'new'))
        self.assertEqual(tree(self.root), before)
        self.assertTrue((self.out / 'E2' / 'new' / 'prompt-main.txt').is_file()); self.assertTrue((self.out / 'E2' / 'dry-run.json').is_file())
        r2 = json.loads((self.out / 'E2' / 'dry-run.json').read_text())
        self.assertIn('old-points', [c['step'] for c in r2['calls']]); self.assertEqual(r2['judge']['different_family'], True)

    def test_judge_falls_back_to_the_generator_model_and_says_so(self):
        with patch.dict('os.environ', {}, clear=False), patch('candidate_key.KEY_FILE', self.tmp / 'no.key'), patch.object(L, 'model_choice', return_value='sol61'):
            import os; os.environ.pop('DEEPSEEK_API_KEY', None)
            info, _ = h.judge_backend(self.root, self.out)
        self.assertEqual((info['different_family'], info['model']), (False, 'sol61')); self.assertIn('同一个模型', info['why'])


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class Guards(Base):
    def test_the_product_data_folder_is_refused(self):
        pd = self.tmp / 'private-data'; pd.mkdir()
        with self.assertRaises(ValueError): h.check_root(pd)
        with self.assertRaises(ValueError): h.check_root(h.REPO / 'private-data')
        self.assertEqual(h.check_root(self.root), self.root.resolve())

    def test_the_success_bar_is_written_before_any_run(self):
        text = (h.HERE / 'RESULTS.md').read_text()
        self.assertIn(h.PREREG_MARK, text); self.assertIn('5 倍', text); runner.require_prereg()

    def test_old_record_for_e2_refuses_an_existing_record(self):
        L.write_json(L.record_path(self.root, self.item['_key']), {'key': self.item['_key']})
        with self.assertRaises(ValueError): h.old_record(self.root, self.item, h.EXPS['E2'])

    def test_results_file_is_plain_chinese_without_ids(self):
        m = lambda **k: {'points_grounded': 2, 'points_interesting': 1, 'sections': 3, 'coverage': {'windows': 4, 'with_point': 2, 'with_point_or_cited': 3, 'missing_point_windows': ['10-20 分钟'], 'missing_cited_windows': []},
                         'input_tokens': {'total': 10, 'estimated': False}, 'output_tokens': {'total': 5, 'estimated': False}, 'calls': 2, **k}
        j = {'score': {'items': 10, 'captured': {'new': 6, 'old': 1}, 'unsupported': {'new': 0, 'old': 1}}, 'mapping': {'A': 'new', 'B': 'old'}}
        text, b = h.results_md('E1', m(), m(), j, {'name': 'X', 'why': '理由'})
        self.assertTrue(b['all']); self.assertIn('结论：成立', text); self.assertNotIn('xiaoyuzhou', text.lower()); self.assertNotRegex(text, r'P\d{3}')


if __name__ == '__main__':
    unittest.main()
