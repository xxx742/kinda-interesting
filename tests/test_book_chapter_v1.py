"""12-09 book chapter 读透 v1 (one main call over the full chapter + the v4 tier check) and its runner. Mocks only; no model is ever called."""
from paths import DATA_ROOT, RESEARCH_ROOT
import importlib.util, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
import atlas_demo as ad
import book_chapter_v1 as bk
import podcast_deep_v4 as v4
import podcast_deep_v5 as v5
import youdianyisi_cards as cards
import youdianyisi_net as net
import youdianyisi_store as st

_spec = importlib.util.spec_from_file_location('book_run', RESEARCH_ROOT / 'dec09-book-exp' / 'run.py')
HAS_RESEARCH_RUNNER = Path(_spec.origin).is_file()
if HAS_RESEARCH_RUNNER:
    sys.path.insert(0, str(RESEARCH_ROOT / 'dec07-exp'))
    runner = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(runner)

EDITION = 'cd43bdf6b01608de1e37f4b42ef3990f1f069deebbf02038ec084459435638ad'   # Power and Progress
NET_Q = '新技术的收益归谁，取决于什么条件？'
CHAPTER_ID, ITEM_KEY = 'book-c1', 'book:book-c1'
LONG = ('The most important lesson of this history is that technology does not decide who benefits; the choices of managers, workers and governments about how machines are used '
        'determine whether productivity gains are shared.')


def paras():
    """12 English paragraphs on pages 19-30 (each ~400 characters), with a number written as a word, a number as digits and a name."""
    base = [
        'Early in the nineteenth century, three million workers in Britain still worked at home or in small workshops, and wages in textiles hardly moved for forty years. ' + 'The owners kept the gains. ' * 12,
        LONG + ' ' + 'Machines were not neutral. ' * 12,
        'In 1850 the average factory hand earned 12 shillings a week, while profits per spindle rose sharply. ' + 'Workers had little voice. ' * 14,
        'Ferdinand de Lesseps promoted the canal with an unusual certainty about its payoff, and investors followed him with enthusiasm. ' + 'The vision shaped the decisions. ' * 11,
        'Later the unions grew to two million members and pushed for a share of the new productivity. ' + 'Bargaining power changed the outcome. ' * 11,
        'Nothing in the technology required the pay rise; it came from organization and politics. ' + 'Countervailing power matters. ' * 13,
    ]
    return base + [f'Filler paragraph number {i} about the history of machines and wages in the economy. ' + 'It adds context for the argument. ' * 10 for i in range(6)]


def make_root(tmp, with_net=True):
    root = Path(tmp) / 'root'
    ps = paras()
    text, ev, pos = '', [], 0
    ev.append({'id': 'pg019-001', 'kind': 'text', 'locator': {'start': 0, 'end': 5, 'heading': True, 'page': 19}})
    text = 'Title'
    for i, t in enumerate(ps):
        page = 19 + i
        s = len(text) + 1
        text += '\n' + t
        ev.append({'id': f'pg{page:03d}-{i + 2:03d}', 'kind': 'text', 'locator': {'start': s, 'end': s + len(t), 'heading': False, 'page': page}})
    item = {'id': CHAPTER_ID, 'kind': 'book', 'title': 'Power and Progress — 1 Control over Technology', 'content': {'text': text, 'sha256': 'x'}, 'evidence': ev,
            'source': {'system': 'book', 'name': 'A, B', 'published_at': None, 'record_id': ITEM_KEY}, 'book': {}}
    (root / 'imports' / 'book').mkdir(parents=True); (root / 'books' / 'maps').mkdir(parents=True); (root / 'books' / 'skeletons' / EDITION).mkdir(parents=True)
    (root / 'imports' / 'book' / f'{CHAPTER_ID}.json').write_text(json.dumps(item))
    (root / 'books' / 'maps' / f'{EDITION}.json').write_text(json.dumps({'title': 'Power and Progress', 'chapters': [
        {'chapter_title': 'Title Page', 'chapter_id': 'book-t', 'item': 'book:book-t', 'page_start': 2, 'page_end': 4, 'auxiliary': True},
        {'chapter_title': '1 Control over Technology', 'chapter_id': CHAPTER_ID, 'item': ITEM_KEY, 'page_start': 19, 'page_end': 30, 'auxiliary': False}]}))
    (root / 'books' / 'skeletons' / EDITION / '20261106T145530412815.json').write_text(json.dumps({'output': {
        'thesis': {'statement': '进步不会自动发生，取决于技术方向与收益分配。', 'support': 'CITED'},
        'chapters': [{'chapter_id': CHAPTER_ID, 'declared_role': '奠定全书基础的一章。', 'relation_to_thesis': '拆解生产率与工资之间的两个非必然环节。', 'support': 'CITED'}]}}))
    if with_net:
        mem = lambda i: {'pid': f'P00{i}', 'key': f'art:{i}', 'title': f'文章{i}', 'domain': f'领域{i}', 'role': '例证', 'condition': 'c', 'text': f'成员{i}', 'quote': 'q', 'support_grade': '作者证明', 'added_at': '2026-12-01', 'origin': 'GENERATED'}
        pool = {f'P00{i}': {'key': f'art:{i}', 'sid': None, 'member': True, 'title': f'文章{i}', 'text': f'成员{i}', 'basis': 'b', 'quote': 'q', 'domain': f'领域{i}', 'origin': 'GENERATED'} for i in (1, 2, 3)}
        n = {'marker': 'AI_INTERPRETATION', 'version': 1, 'updated_at': None, 'pool_pids': pool, 'mechanisms': [
            {'mid': 'M01', 'sentence': '收益归谁取决于议价能力', 'question': NET_Q, 'predicts': 'p', 'distinguishing': 'd', 'kind': '人与激励', 'specific': True, 'qualified': True, 'members': [mem(1), mem(2), mem(3)], 'origin': 'GENERATED'}]}
        st.write_json(net.net_path(root), n)
        st.write_json(st.path(root, 'short_names.json'), {'M01': '收益归谁'})
    return root


def pid(n): return f'pg{19 + n - 2:03d}-{n:03d}'      # paragraph number n (2..13) of the synthetic chapter


def point(p, quote=None, **kw):
    return {'kind': '新机制', 'this_source': f'{p}这一点说明机制', 'basis': '一个例子', 'basis_kind': '案例', 'paragraph_id': p, 'quote': quote or LONG, 'support_ids': [], **kw}


def sec(i, ps, heading='新技术的收益归谁，取决于使用者能否被替代，而不取决于技术有多先进', text=None):
    text = text or '作者先给出判断，再用历史例子说明依据；这是论证的重建，并不是复述。' * 4
    return {'id': f'R{i}', 'heading': heading, 'paragraphs': [{'text': text, 'source_paragraphs': list(ps)}, {'text': text, 'source_paragraphs': list(ps)}]}


def good_output():
    return {'thesis': {'title': '技术的收益归谁，取决于权力而非技术本身', 'text': '这一章的核心判断。'},
            'sections': [sec(1, [pid(2)]), sec(2, [pid(3)]), sec(3, [pid(4)]), sec(4, [pid(5)]), sec(5, [pid(6)])], 'boundary': '没有证明什么。',
            'up': [], 'down': [{'ref': 'M01', 'text': 'x', 'kind': '决定因素', 'why': '因为', 'answer': {'text': '回答的白话', 'quote': {'paragraph_id': pid(3), 'quote': LONG[:100]}, 'alternative': '另一种解释', 'reversal': '反转条件', 'sections': ['R2']}}],
             'inventory': [], 'solutions': [],
            'points': [point(pid(3)), point(pid(4), quote='In 1850 the average factory hand earned 12 shillings a week, while profits per spindle rose sharply.'),
                       point(pid(5), quote='the quote that the author never wrote'), point(pid(7), quote='Nothing in the technology required the pay rise; it came from organization and politics.')]}


def mock_call(raw_main, check_all=True, seen=None):
    def call(root, key, step, prompt, schema, model=None):
        if seen is not None: seen.append(step)
        if step == bk.STEP_MAIN: return raw_main, 'sol61'
        sids = [l.split('《')[0][3:] for l in prompt.splitlines() if l.startswith('## ')]
        return {'items': [{'sid': s, 'tier': '有意思' if check_all else '不要', 'supported': True, 'why': 'ok'} for s in sids]}, 'sol61'
    return call


def tree(root): return sorted((str(p.relative_to(root)), p.stat().st_size) for p in Path(root).rglob('*') if p.is_file())


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = make_root(self.tmp.name)
        self.item = bk.chapter_item(self.root, 1, EDITION)
        self.out = Path(self.tmp.name) / 'out'

    # ---- input and prompt ----
    def test_chapter_item_prepare(self):
        self.assertEqual(self.item['_key'], ITEM_KEY)
        prep = bk.prepare(self.root, self.item)
        self.assertEqual(len(prep['inp']['paragraphs']), 12)
        self.assertEqual(list(prep['inp']['paragraphs'])[0], 'pg019-002')     # the book's own ids; the heading is left out
        self.assertEqual(prep['meta']['pg021-004']['page'], 21)
        self.assertEqual(prep['pages'], [19, 30])
        self.assertIsNone(prep['speakers'])
        with self.assertRaises(ValueError): bk.chapter_item(self.root, 9, EDITION)

    def test_prompt_parts(self):
        prep = bk.prepare(self.root, self.item)
        nq = [{'mid': 'M01', 'short': '收益归谁', 'question': NET_Q, 'sentence': 's'}]
        t = bk.build_prompt(prep, nq)
        for must in ('进步不会自动发生', '奠定全书基础的一章', '拆解生产率与工资之间', f'M01 | {NET_Q}', '【第 19–28 页】', '【第 29–38 页】', '[pg019-002] Early in the nineteenth century', '英国工业革命早期工资停滞',
                     '这一章自己给出了答案', '他的口味', 'Token 一律写 Token', '英文逐字', '不得把它当作这一章的论据'):
            self.assertIn(must, t, must)
        for bad in ('说话人', '〔', '播客', '一集', '词元', '{', '}'):
            self.assertNotIn(bad, t.replace('{', '').replace('}', '') if bad in '{}' else t, bad)
        pts = t.split('第三部分')[1].split('地图上已有的问题')[0]
        self.assertNotIn('exchange', pts); self.assertNotIn('一来一回', pts)

    def test_schema_strict_and_points_neutral(self):
        def walk(s):
            if isinstance(s, dict):
                if s.get('type') == 'object':
                    self.assertIs(s.get('additionalProperties'), False)
                    self.assertEqual(sorted(s['required']), sorted(s['properties']))
                for v in s.values(): walk(v)
            elif isinstance(s, list):
                for v in s: walk(v)
        walk(bk.SCHEMA)
        props = bk.SCHEMA['properties']['points']['items']['properties']
        self.assertNotIn('who', props); self.assertNotIn('exchange', props)
        self.assertIn('who', v4.POINT['properties'])          # v4's own schema is untouched
        self.assertEqual(bk.SCHEMA['properties']['sections']['minItems'], 5)
        self.assertEqual(v5.SCHEMA['properties']['sections']['minItems'], 4)

    # ---- estimate ----
    def test_estimate_is_english_aware_and_restored(self):
        english = 'x' * 119418
        self.assertAlmostEqual(bk.estimate_text(english), 41934, delta=2500)     # the measured skeleton call
        self.assertGreater(ad.estimate(english), 90000)                           # what the product's own formula says (it would refuse the chapter)
        before = ad.estimate
        with bk.english_estimate(): self.assertLess(ad.estimate(english), 50000)
        self.assertIs(ad.estimate, before)

    def test_targets_scale_with_pages(self):
        a = bk.targets({'pages': [19, 47]}); b = bk.targets({'pages': [261, 304]})
        self.assertEqual((a['points_lo'], a['points_hi']), (6, 12)); self.assertEqual((b['points_lo'], b['points_hi']), (9, 18))

    # ---- validation ----
    def test_validate_quotes_pages_and_rules_restored(self):
        prep = bk.prepare(self.root, self.item)
        nq = [{'mid': 'M01', 'short': '', 'question': NET_Q, 'sentence': 's'}]
        old = (v4.MAX_QUOTE, v5._Cites, v5.hard_tokens)
        v = bk.validate(good_output(), prep, self.item, nq)
        self.assertEqual((v4.MAX_QUOTE, v5._Cites, v5.hard_tokens), old)          # the book rules are restored
        self.assertEqual(len(v['points']), 3)                                       # the invented quote is dropped; the 200-character sentence stays (v4 alone keeps 140)
        self.assertEqual([x['paragraph_id'] for x in v['points']], [pid(3), pid(4), pid(7)])
        self.assertEqual(len(v['dropped_points']), 1)
        self.assertEqual(len(v['down']), 1); self.assertEqual(v['down'][0]['qid'], 'M01')
        self.assertEqual(v['pages'][pid(3)], 20)
        self.assertTrue(all(isinstance(x['paragraph_id'], str) for x in v['points']))
        self.assertEqual(v['counts']['points_offered'], 4)
        v4only = v4.validate({'points': [point(pid(3))]}, prep['inp'])
        self.assertEqual(len(v4only['points']), 0)                                  # without the book rules the 200-character quote is too long for v4

    def test_english_number_words_and_ids_in_citation_check(self):
        prep = bk.prepare(self.root, self.item)
        out = good_output()
        out['sections'][0] = sec(1, [pid(2)], text='作者说三百万名工人仍在家里或小作坊工作（见 pg019-002），工资四十年几乎没动，两个因素。')
        v = bk.validate(out, prep, self.item, [])
        flags = {f['token'] for f in v['citation_check']['flags'] if f['unit'].startswith('section R1')}
        self.assertNotIn('三百万', flags)            # 'three million' in the paragraph
        self.assertNotIn('四十', flags)              # 'forty years'
        self.assertNotIn('pg', flags); self.assertNotIn('019', flags)
        out['sections'][0] = sec(1, [pid(2)], text='作者说有九百万名工人。')
        v = bk.validate(out, prep, self.item, [])
        self.assertTrue(any(f['token'].startswith('九百万') for f in v['citation_check']['flags']))
        self.assertEqual(bk.english_values('three million workers, 3 million, twenty-five and forty'), {3000000, 25, 40})

    def test_citation_repair_within_neighbours(self):
        prep = bk.prepare(self.root, self.item)
        out = good_output()
        out['sections'][0] = sec(1, [pid(2)], text='作者提到 Ferdinand de Lesseps 在运河上的确定性。')          # the name is two paragraphs after pid(2)
        v = bk.validate(out, prep, self.item, [])
        self.assertIn(pid(5), v['sections'][0]['paragraphs'][0]['source_paragraphs'])
        self.assertTrue(any(r['token'] == 'ferdinand' for r in v['citation_check']['repairs']))

    # ---- the run ----
    def test_run_end_to_end_with_mocks(self):
        steps = []
        before = tree(self.root)
        r = bk.run(self.root, self.item, self.out, call=mock_call(good_output(), seen=steps))
        self.assertEqual(steps, [bk.STEP_MAIN, v4.STEP_CHECK])
        self.assertEqual(tree(self.root), before)                                   # nothing written under the data root
        rec = json.loads((self.out / 'new' / 'record.json').read_text())
        self.assertEqual((rec['contract'], rec['marker'], rec['origin']), ('book-chapter-v1-trial', 'AI_INTERPRETATION', 'experiment'))
        self.assertEqual(rec['points']['check'], 'DONE'); self.assertEqual(rec['points']['visible'], 3)
        self.assertEqual(rec['pages'][pid(3)], 20); self.assertEqual(rec['chapter']['number'], '1')
        self.assertEqual(len(r['validated']['visible']), 3)
        card = json.loads((self.out / 'new' / 'card.json').read_text())
        self.assertEqual((card['origin'], card['contract']), ('experiment', 'book-chapter-v1-trial'))
        self.assertEqual([x['page'] for x in card['points']], [20, 21, 24])
        self.assertTrue(card['checked'])
        self.assertTrue((self.out / 'new' / 'prompt-main.txt').is_file() and (self.out / 'new' / 'prompt-check.txt').is_file())
        steps.clear()                                                               # stored raw outputs are reused: no second spend
        bk.run(self.root, self.item, self.out, call=mock_call(good_output(), seen=steps))
        self.assertEqual(steps, [])
        bk.step_check(self.root, self.item, self.out, call=mock_call(good_output(), seen=steps), force=True)
        self.assertEqual(steps, [v4.STEP_CHECK])

    def test_cap_refuses_before_any_call(self):
        steps = []
        with patch.object(bk, 'MAX_INPUT', 1000), self.assertRaises(ValueError):
            bk.step_main(self.root, self.item, self.out, call=mock_call(good_output(), seen=steps))
        self.assertEqual(steps, [])
        with self.assertRaises(ValueError): bk.step_check(self.root, self.item, self.out, call=mock_call(good_output(), seen=steps))   # no main output yet
        self.assertEqual(steps, [])

    def test_real_call_path_uses_the_english_estimate_for_the_cap(self):
        """L.call's cap (60,000) uses ad.estimate: a chapter of 90,000 English characters passes inside the book run and would be refused outside it."""
        prompt = 'a' * 100000
        import reading_record_live as L
        with self.assertRaises(ValueError): L.call(self.root, 'k', 's', prompt, {}, invoke=lambda *a, **k: {})
        with bk.english_estimate():
            with self.assertRaises(ValueError) as cm: L.call(self.root, 'k', 's', 'a' * 300000, {}, invoke=lambda *a, **k: {})
            self.assertIn('太长', str(cm.exception))
            out, _ = L.call(self.root, 'k', 's', prompt, {}, invoke=lambda *a, **k: {'ok': 1})
            self.assertEqual(out, {'ok': 1})

    @unittest.skipUnless((DATA_ROOT / 'books' / 'maps' / f'{EDITION}.json').is_file(), 'the stored book is not in this checkout')
    def test_real_chapters_found(self):
        for n, first in ((1, 'pg019-003'), (8, 'pg261-003')):
            it = bk.chapter_item(DATA_ROOT, n, EDITION)
            self.assertEqual(next(iter(bk.prepare(DATA_ROOT, it)['inp']['paragraphs'])), first)


@unittest.skipUnless(HAS_RESEARCH_RUNNER, 'internal research runner excluded from release')
class R(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = make_root(self.tmp.name)
        self.item = bk.chapter_item(self.root, 1, EDITION)
        self.out = Path(self.tmp.name) / 'C1'
        (Path(self.tmp.name) / 'RESULTS.md').write_text('x\n' + runner.MARK_A + '\nold\n' + runner.MARK_B + '\n')
        runner.EXPS['C1']['number'] = 1

    def judge(self, uns=0, title=True, pe=0):
        def j(step, prompt, schema):
            self.assertEqual(step, 'judge')
            return {'unsupported': [{'where': f'点 {i}', 'statement': 's', 'why': 'w'} for i in range(uns)], 'headline': {'judgement_sentence': title, 'subject': 'mechanism', 'why': 'w'},
                    'headings': [{'id': f'R{i}', 'text': 't', 'subject': 'person_event' if i <= pe else 'mechanism'} for i in range(1, 6)]}, {'step': 'judge', 'model': 'mock', 'estimate': 1, 'input_tokens': 5, 'output_tokens': 2}
        return j

    def attach_call(self, calls):
        def call(root, source, step, prompt, schema, model=None):
            calls.append((source, step))
            if step == 'attach':
                pids = [l[1:5] for l in prompt.splitlines() if l.startswith('[P') and '《' in l and l[1:5] not in ('P001', 'P002', 'P003')]
                return {'domains': [{'pid': p, 'domain': '历史'} for p in pids], 'assignments': [{'mid': 'M01', 'pid': p, 'role': '例证', 'condition': 'c'} for p in pids[:2]], 'new_mechanisms': []}, 'sol61'
            return {'mechanisms': [], 'members': [{'mid': 'M01', 'pid': x, 'support': '作者证明', 'fits': True, 'why': 'ok'} for x in ('P004', 'P005')]}, 'sol61'
        return call

    def run_all(self, **kw):
        calls = []
        runner.main(['--exp', 'C1', '--root', str(self.root), '--out', str(self.out)], call=mock_call(good_output()), jcall=self.judge(**kw), attach_call=self.attach_call(calls))
        return calls

    def test_render_caps_and_cites(self):
        prep = bk.prepare(self.root, self.item)
        v = bk.validate(good_output(), prep, self.item, [{'mid': 'M01', 'short': '', 'question': NET_Q, 'sentence': ''}])
        v['visible'] = [x['sid'] for x in v['points']]
        text = runner.render(prep, v)
        self.assertIn('【标题】技术的收益归谁', text); self.assertIn('依据：' + pid(2), text); self.assertIn('原话：「' + LONG, text)
        paras = runner.judge_paras(prep, v)
        self.assertIn(f'[{pid(3)}]', paras)
        self.assertTrue(all(len(l) <= runner.PARA_CAP + 40 for l in paras.splitlines()))
        self.assertIn('the choices of managers', paras)                        # the window is centred on the quote
        self.assertEqual(runner.capped('short text', ['x']), 'short text')
        self.assertTrue(runner.capped('a' * 700 + 'NEEDLE phrase here' + 'b' * 700, ['NEEDLE phrase']).count('NEEDLE') == 1)

    def test_score_and_bars(self):
        s = runner.score_judge({'unsupported': [{'where': 'a', 'statement': 's', 'why': 'w'}] * 2, 'headline': {'judgement_sentence': True, 'subject': 'mechanism', 'why': ''},
                                'headings': [{'id': 'R1', 'text': 't', 'subject': 'mechanism'}, {'id': 'R2', 'text': 't', 'subject': 'person_event'}]})
        self.assertEqual((s['unsupported'], s['person_event'], s['headline_judgement']), (2, 1, True))
        prep = bk.prepare(self.root, self.item)
        card = {'points': [{'sid': str(i), 'supported': True, 'tier': '有意思', 'paragraph_id': pid(3), 'quote': LONG} for i in range(5)]}
        b = runner.bars(s, card, prep, {'attached': 3})
        self.assertEqual((b['1_title_judgement'], b['2_headings_no_person_event'], b['3_points'], b['4_unsupported'], b['5_attached'], b['all']), (True, False, True, True, True, False))
        card['points'][0]['quote'] = 'not in the paragraph'
        self.assertFalse(runner.bars(None, card, prep, None)['3_points'])
        b = runner.bars(None, {'points': []}, prep, None)
        self.assertIsNone(b['1_title_judgement']); self.assertIsNone(b['all'])
        s['unsupported'] = 3
        self.assertFalse(runner.bars(s, card, prep, {'attached': 3})['4_unsupported'])

    def test_full_run_attach_report(self):
        before_net = net.net_path(self.root).read_text()
        calls = self.run_all()
        self.assertEqual([c for c in calls], [('dutou:attach', 'attach'), ('dutou:attach', 'check')])
        res = json.loads((self.out / 'attach' / 'result.json').read_text())
        self.assertEqual(res['attached'], 2)
        self.assertEqual({r['short'] for r in res['attached_points']}, {'收益归谁'})
        self.assertEqual(res['visible_points'], 3); self.assertEqual(len(res['waiting_in_pool']), 1)
        self.assertEqual((self.out / 'attach' / 'net.before.json').read_text(), before_net)
        m = json.loads((self.out / 'metrics.json').read_text())
        self.assertEqual(m['bars']['3_points'], False)                                       # 3 < 5
        self.assertEqual(m['bars']['5_attached'], False); self.assertEqual(m['bars']['all'], False)    # 2 < 3
        self.assertTrue((self.out / 'RESULTS.md').is_file())
        self.assertIn('| 这一章 |', (Path(self.tmp.name) / 'RESULTS.md').read_text())
        self.assertTrue(cards.card_path(self.root, ITEM_KEY).is_file())                     # the card went into the clone
        self.assertEqual(net._new_points.__name__, '_new_points')                           # the original function is back
        n = []
        runner.main(['--exp', 'C1', '--root', str(self.root), '--out', str(self.out), '--step', 'attach'], attach_call=self.attach_call(n))
        self.assertEqual(n, [])                                                               # a stored result is not recomputed

    def test_attach_only_takes_this_chapters_points(self):
        other = {'marker': 'AI_INTERPRETATION', 'origin': 'x', 'key': 'art:9', 'title': 'o', 'revision': 'r', 'source_revision': 'r', 'model': 'm', 'generated_at': '2026-12-09T00:00:00+01:00',
                 'day': '2026-12-09', 'published_at': '', 'checked': True, 'none_reason': '', 'quote_dropped': 0,
                 'points': [{'sid': 'o-1', 'kind': '新机制', 'this_source': 'o', 'basis': 'b', 'basis_kind': '案例', 'paragraph_id': 'p', 'quote': 'q', 'paragraph': 'q', 'support_ids': [], 'support': {}, 'tier': '有意思', 'supported': True, 'why': ''}]}
        st.write_json(cards.card_path(self.root, 'art:9'), other)
        calls = self.run_all()
        res = json.loads((self.out / 'attach' / 'result.json').read_text())
        self.assertEqual(res['attach']['new_points'], 3)                                     # the chapter's three, not the other card's point
        self.assertTrue(all(e['key'] != 'art:9' for e in net.load(self.root)['pool_pids'].values()))

    def test_dry_run_writes_only_under_out(self):
        before = tree(self.root)
        with patch.object(runner.h, 'judge_backend', lambda *a, **k: ({'name': 'mock', 'model': 'mock', 'why': 'w'}, None)):
            res = runner.dry_run('C1', self.root, self.out)
        self.assertEqual(tree(self.root), before)
        self.assertTrue((self.out / 'dry-run.json').is_file() and (self.out / 'new' / 'prompt-main.txt').is_file())
        self.assertEqual([c['step'] for c in res['calls']], ['book-v1-main', 'v4-check', 'judge', 'attach', 'attach-check'])
        self.assertTrue(all(c['estimate'] for c in res['calls']))
        self.assertEqual(net._new_points.__name__, '_new_points'); self.assertEqual(st.over_cap.__name__, 'over_cap')

    def test_prereg_required_and_product_root_refused(self):
        with patch.object(runner, 'HERE', Path(self.tmp.name) / 'nowhere'), self.assertRaises(SystemExit): runner.require_prereg()
        runner.require_prereg()                                                              # the real file carries the registered bar
        self.assertIn('1. 总标题是判断句', (RESEARCH_ROOT / 'dec09-book-exp' / 'RESULTS.md').read_text())
        bad = Path(self.tmp.name) / 'private-data'; bad.mkdir()
        with self.assertRaises(ValueError): runner.main(['--exp', 'C1', '--root', str(bad), '--out', str(self.out)])


if __name__ == '__main__': unittest.main()
