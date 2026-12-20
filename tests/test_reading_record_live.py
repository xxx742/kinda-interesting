"""Reading record v3 for a live item: builder, show-notes gate, caps, merge id reuse, refusals. A fake invoke stands in for the model."""
import json, re, tempfile, unittest
from pathlib import Path
import atlas_demo as ad
import reading_record as rr
import reading_record_live as rrl

LINES = ['房地产下行的力量正在走到我们身后。', '新产业主要提高了供给能力。', '家庭承担了分散的损失。']
NOTES = '本期简介\n新产业主要带来供给改善，而居民收入没有同步提高。\n嘉宾：某某'
ARTICLE = {'_key': 'wechat:a1', '_revision': 'rev1', 'kind': 'article', 'title': '一篇文章', 'content': {'text': '\n'.join(LINES)}}
SEGS = [{'id': f's{i}', 'start_ms': i * 1000, 'end_ms': i * 1000 + 900, 'text': t + ' '} for i, t in enumerate(LINES)]
EPISODE = {'_key': 'PublisherRSS:e1', '_revision': 'rev2', 'kind': 'episode', 'title': '一集', 'podcast': {'description': NOTES},
           'content': {'text': ' '.join(s['text'].strip() for s in SEGS)}, 'transcript': {'segments': SEGS, 'coverage': 'FULL_ASR_UNREVIEWED'},
           '_transcript_status': {'valid': True}}


def ans(quote, pid, sec='R1'):
    return {'text': '这篇认为……', 'quote': {'paragraph_id': pid, 'quote': quote}, 'alternative': '', 'reversal': '', 'sections': [sec]}


def output(notes=('新产业主要带来供给改善，而居民收入没有同步提高。', '编造的简介句子'), ref='Q5'):
    para = '论证' * 200
    n = lambda i: notes[i] if i < len(notes) else ''
    return {'thesis': {'title': '核心', 'text': '主张'}, 'boundary': 'b', 'moves': [],
            'sections': [{'id': 'R1', 'heading': 'h1', 'paragraphs': [{'text': para, 'source_paragraphs': ['P001']}]}, {'id': 'R2', 'heading': 'h2', 'paragraphs': [{'text': para, 'source_paragraphs': ['P002']}]}],
            'up': [{'ref': ref, 'text': '生产率收益如何分配？', 'why': 'w', 'answer': ans('新产业主要提高了供给能力', 'P002'), 'shownotes_quote': n(0)}],
            'down': [{'ref': '', 'text': f'新问题{i}', 'kind': '决定因素', 'why': 'w', 'answer': ans('家庭承担了分散的损失', 'P003'), 'shownotes_quote': n(1) if i == 0 else ''} for i in range(3)]}


class Fake:
    def __init__(self, *outs): self.outs, self.calls, self.prompts = list(outs), 0, []
    def __call__(self, prompt, schema, cfg, run, data=None):
        self.calls += 1; self.prompts.append(prompt)
        Path(run).mkdir(parents=True, exist_ok=True)
        (Path(run) / 'execution.json').write_text(json.dumps({'usage': {'input_tokens': 20000, 'output_tokens': 5000}}))
        return self.outs.pop(0)


class Live(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        ad.folder(self.root).mkdir(parents=True)
        (ad.folder(self.root) / 'input-x.json').write_text(json.dumps({'questions': {'Q5': '生产率收益如何分配？'}, 'paragraphs': {}}))
        ad.write(self.root, 'questions.json', {'Q5': {'id': 'Q5', 'text': '生产率收益如何分配？', 'level': 'up', 'origin': 'LIBRARY', 'first_source': 'x'},
                                               'S1': {'id': 'S1', 'text': '已有的子问题', 'level': 'sub', 'origin': 'AI', 'first_source': 'x'}})
        ad.write(self.root, 'ladder-x.json', {'slug': 'x', 'key': 'wechat:old', 'title': '旧来源', 'kind_label': '文章', 'quote_kind': '原文', 'thesis': {'title': '', 'text': ''},
                                              'up': [{'qid': 'Q5', 'answer': {'text': '旧回答', 'quote': None}}], 'down': [{'qid': 'S1', 'answer': {'text': '旧回答', 'quote': None}}]})
        self.net([('Q5', '生产率收益如何分配？'), ('S1', '已有的子问题')])
    def tearDown(self): self.tmp.cleanup()
    def net(self, rows):
        """12-17: an article 读透 may only reuse the 网's questions; these mids stand in for the old Q5 / S1 refs."""
        from test_youdianyisi_net2 import write, mech, member, qualifying_members
        write(self.root, [{**mech(mid, qualifying_members(mid,member('P' + mid, 'k' + mid))), 'question': text} for mid, text in rows])
    def merge_out(self, same=()): return {'same': [{'ids': list(g), 'why': 'w'} for g in same], 'narrower': []}

    def test_builder_numbers_paragraphs_like_the_atlas_inputs(self):
        a = rrl.build_input(ARTICLE)
        self.assertEqual(list(a['paragraphs']), ['P001', 'P002', 'P003']); self.assertEqual(a['quote_kind'], '原文'); self.assertEqual(a['show_notes'], '')
        e = rrl.build_input(EPISODE)
        self.assertEqual(e['kind_label'], '播客'); self.assertTrue(e['quote_kind'].startswith('机器转录')); self.assertIn('居民收入', e['show_notes']); self.assertTrue(e['paragraphs']['P001'])

    def test_episode_without_adopted_transcript_is_refused_before_any_call(self):
        fake = Fake()
        for bad in ({**EPISODE, '_transcript_status': {'valid': False}}, {k: v for k, v in EPISODE.items() if k != 'transcript'}):
            with self.assertRaisesRegex(ValueError, '先处理这一集'): rrl.handle(self.root, [bad], {'item': bad['_key'], 'source_revision': bad['_revision']}, fake)
        self.assertEqual(fake.calls, 0)

    def test_stale_revision_refused_and_existing_needs_regenerate(self):
        fake = self.router(output())
        with self.assertRaises(rrl.Stale): rrl.handle(self.root, [ARTICLE], {'item': 'wechat:a1', 'source_revision': 'old'}, fake)
        self.assertEqual(len(fake.calls), 0)
        p = {'item': 'wechat:a1', 'source_revision': 'rev1'}
        rrl.handle(self.root, [ARTICLE], p, fake); self.assertEqual(len(fake.calls), 2)
        with self.assertRaisesRegex(ValueError, '重新生成'): rrl.handle(self.root, [ARTICLE], p, fake)
        self.assertEqual(len(fake.calls), 2)
        rrl.handle(self.root, [ARTICLE], {**p, 'regenerate': True}, fake); self.assertEqual(len(fake.calls), 4)

    def test_show_notes_quote_kept_only_when_verbatim(self):
        fake = self.router(output())
        r = rrl.generate(self.root, EPISODE, 'rev2', invoke=fake, batch='notes-1')  # the v3 steps: an episode outside a batch run goes to podcast_deep_v4 (r6)
        self.assertIn('居民收入', fake.prompts[0]); self.assertIn('shownotes_quote', fake.prompts[0])
        self.assertEqual(r['up'][0]['shownotes_quote'], '新产业主要带来供给改善，而居民收入没有同步提高。')
        self.assertEqual(r['down'][0]['shownotes_quote'], '')
        self.assertEqual((r['dropped']['notes_offered'], r['dropped']['notes_dropped']), (2, 1))
        self.assertEqual(rrl.clean_notes_quote('新产业主要带来 供给改善', NOTES), '新产业主要带来 供给改善', 'whitespace-insensitive')
        a = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(output()))
        self.assertNotIn('shownotes_quote', a['up'][0])

    def test_focus_line_is_optional_and_empty_leaves_the_prompt_unchanged(self):
        plain, with_q, blank = self.router(output()), self.router(output()), self.router(output())
        rrl.generate(self.root, ARTICLE, 'rev1', invoke=plain)
        rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=blank, focus='  \n ')
        rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=with_q, focus='房地产下行会不会拖累消费？')
        self.assertEqual(plain.prompts[0], blank.prompts[0]); self.assertNotIn('特别想弄清', plain.prompts[0])
        self.assertIn('房地产下行会不会拖累消费？', with_q.prompts[0]); self.assertIn('不要为了回应它而编造', with_q.prompts[0])
        self.assertEqual(rrl.clean_focus(None), ''); self.assertEqual(len(rrl.clean_focus('字' * 900)), rrl.MAX_FOCUS)

    def test_handle_passes_focus_and_reports_the_model_used(self):
        from reader_settings import path
        settings = path(self.root)
        settings.parent.mkdir(exist_ok=True)
        settings.write_text('{"sources": [], "deep_model": "luna"}')
        fake = self.router(output())
        out = rrl.handle(self.root, [ARTICLE], {'item': 'wechat:a1', 'source_revision': 'rev1', 'focus': '我的问题'}, fake)
        self.assertIn('我的问题', fake.prompts[0]); self.assertEqual(out['model'], 'gpt-6-luna')

    def test_record_model_follows_the_deep_stage_setting(self):
        s = self.root / 'workspace' / 'settings.json'; s.parent.mkdir(parents=True)
        for choice, expect in (('sol61', 'gpt-6.2-sol'), ('luna', 'gpt-6-luna'), ('deepseek', 'deepseek-flash')):
            s.write_text(json.dumps({'deep_model': choice}))
            r = rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=self.router(output()))
            self.assertEqual(r['model'], expect, choice)
        rows = [r for r in map(json.loads, (self.root / 'model-usage.jsonl').read_text().splitlines()) if r.get('meter_duplicate')]
        self.assertEqual({x['model'] for x in rows}, {'gpt-6.2-sol', 'gpt-6-luna', 'deepseek-flash'})

    def test_output_ledger_and_new_ids_do_not_collide(self):
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(output()))
        ids = [n['qid'] for n in r['down']]
        self.assertTrue(all(i.startswith('R') for i in ids)); self.assertEqual(len(set(ids)), 2); self.assertEqual(r['dropped']['new_questions_dropped'], 1)
        self.assertEqual([n['qid'] for n in r['up']], ['Q5'])
        self.assertEqual((r['marker'], r['version']), ('AI_INTERPRETATION', 'reading-record-v3.5')); self.assertNotIn('methods', r); self.assertEqual(r['moves'], [])
        rows = [r for r in map(json.loads, (self.root / 'model-usage.jsonl').read_text().splitlines()) if r.get('meter_duplicate')]
        self.assertEqual([(x['call'], x['step']) for x in rows], [('reading-record-v3', 'record'), ('reading-record-v3', 'verify')])
        self.assertTrue(rrl.record_path(self.root, 'wechat:a1').is_file())

    def test_cap_refuses_before_sending_and_a_failed_call_is_not_retried(self):
        long = {**ARTICLE, 'content': {'text': '\n'.join(['很长的一段话' * 100] * 400)}}
        fake = Fake(output())
        with self.assertRaisesRegex(ValueError, '上限'): rrl.generate(self.root, long, 'rev1', invoke=fake)
        self.assertEqual(fake.calls, 0)
        def boom(*a, **k): raise RuntimeError('net')
        with self.assertRaises(ValueError): rrl.generate(self.root, ARTICLE, 'rev1', invoke=boom)
        rows = [r for r in map(json.loads, (self.root / 'model-usage.jsonl').read_text().splitlines()) if r.get('meter_duplicate')]
        self.assertEqual(len(rows), 1); self.assertEqual(rows[0]['status'], 'FAILED')
        self.assertFalse(rrl.record_path(self.root, 'wechat:a1').is_file())

    def alias_record(self, new_id, to='S1', narrower=()):
        """A record whose merge alias was written by an older click or by batch_merge: v3.5 itself never writes one."""
        p = rrl.record_path(self.root, 'wechat:a1'); r = json.loads(p.read_text())
        r['merge'] = {'status': 'DONE', 'alias': {new_id: to}, 'same': [], 'narrower': list(narrower)}; p.write_text(json.dumps(r))

    def test_a_stored_merge_alias_still_resolves_in_served_views(self):
        first = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(output()))
        new = first['down'][0]['qid']
        self.alias_record(new, narrower=[{'child': first['down'][1]['qid'], 'parent': 'Q5', 'why': '更细'}])
        atlas = rrl.augment(self.root, ad.load(self.root))
        lad = atlas['ladders']['wechat:a1']
        self.assertEqual(lad['down'][0]['qid'], 'S1')
        self.assertIn('wechat:a1', [s['key'] for s in atlas['questions']['S1']['sources']]); self.assertIn('wechat:old', [s['key'] for s in atlas['questions']['S1']['sources']])
        self.assertEqual(atlas['questions']['Q5']['children'][0]['id'], lad['down'][1]['qid'])
        v3 = rrl.v3_payload(self.root, {'records': {}, 'questions': {}})
        self.assertTrue(v3['records']['wechat:a1']['production'])
        self.assertEqual(v3['records']['wechat:a1']['questions']['S1']['text'], '已有的子问题')

    def test_no_merge_check_per_click_and_the_record_says_so(self):
        inv = self.router(output())
        r = rrl.handle(self.root, [ARTICLE], {'item': 'wechat:a1', 'source_revision': 'rev1'}, inv)
        self.assertNotIn('merge', inv.steps()); self.assertEqual(r['merge'], 'NOT_USED')
        rec = json.loads(rrl.record_path(self.root, 'wechat:a1').read_text())
        self.assertEqual(rec['merge'], {'status': 'NOT_USED', 'alias': {}, 'same': [], 'narrower': []})


    # ---------- R1h (2026-11-17): 思考路径 ----------
    def mv(self, question='D1', type='换问法', sections=('R1',), quote=('', ''), **kw):
        return {'type': type, 'move': '把A换成B', 'how': '作者先……再……', 'sections': list(sections), 'quote': {'paragraph_id': quote[0], 'quote': quote[1]},
                'reveals': '看清了结构', 'question': question, 'limit': '到此为止', **kw}

    def test_moves_map_question_refs_keep_verbatim_quotes_and_count_in_dropped(self):
        o = output(); o['moves'] = [self.mv('U1', quote=('P002', '新产业主要提高了供给能力')), self.mv('D2', '划定边界', ('R1', 'R2')), self.mv('')]
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=Fake(o, self.merge_out()))
        self.assertEqual([m['qid'] for m in r['moves']], [r['up'][0]['qid'], r['down'][1]['qid'], None])
        a, b, c = r['moves']
        self.assertEqual(a['quote'], {'paragraph_id': 'P002', 'quote': '新产业主要提高了供给能力'}); self.assertIsNone(b['quote'])
        self.assertEqual(set(a), {'type', 'move', 'how', 'sections', 'quote', 'reveals', 'qid', 'limit'}); self.assertEqual(b['sections'], ['R1', 'R2'])
        self.assertIn('P002', r['paragraphs']); self.assertNotIn('methods', r); self.assertNotIn('howto', r)
        self.assertEqual({k: r['dropped'][k] for k in ('moves_offered', 'moves_dropped', 'moves_quote_dropped')}, {'moves_offered': 3, 'moves_dropped': 0, 'moves_quote_dropped': 0})

    def test_moves_gates_filter_sections_drop_unknown_type_and_keep_a_move_with_a_bad_quote(self):
        o = output(); o['moves'] = [self.mv('D9', sections=('R1', 'R9')), self.mv(sections=('R9',)), self.mv(type='随便'), self.mv('D1', quote=('P002', '原文里没有的一句话'))]
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=Fake(o, self.merge_out()))
        self.assertEqual(len(r['moves']), 2); first, second = r['moves']
        self.assertEqual((first['sections'], first['qid']), (['R1'], None), 'unknown section left out, unknown question ref gives no qid')
        self.assertEqual((second['quote'], second['qid'] == r['down'][0]['qid']), (None, True), 'a bad quote keeps the move without a quote')
        self.assertEqual({k: r['dropped'][k] for k in ('moves_offered', 'moves_dropped', 'moves_quote_dropped')}, {'moves_offered': 4, 'moves_dropped': 2, 'moves_quote_dropped': 1})

    def test_moves_follow_the_merge_alias_in_served_views(self):
        o = output(); o['moves'] = [self.mv('D1'), self.mv('')]
        first = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(o)); self.alias_record(first['down'][0]['qid'])
        v = rrl.v3_payload(self.root, {'records': {}, 'questions': {}})['records']['wechat:a1']
        self.assertEqual([m['qid'] for m in v['moves']], ['S1', None])
        self.assertEqual(rrl.augment(self.root, ad.load(self.root))['ladders']['wechat:a1']['moves'][0]['qid'], 'S1')

    def test_regenerate_keeps_the_previous_record_in_history_and_records_ignores_it(self):
        first = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(output()))
        self.assertFalse((rrl.folder(self.root) / 'history').exists())
        rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=self.router(output()))
        files = list((rrl.folder(self.root) / 'history').glob('*.json'))
        self.assertEqual(len(files), 1); self.assertRegex(files[0].name, r'^wechat_a1-[0-9a-f]{8}-\d{4}-\d\d-\d\dT\d\d-\d\d-\d\d-\d\d-\d\d\.json$')
        self.assertEqual(json.loads(files[0].read_text())['generated_at'], first['generated_at'])
        self.assertEqual(list(rrl.records(self.root)), ['wechat:a1'])
        (rrl.folder(self.root) / 'runs').mkdir(exist_ok=True); (rrl.folder(self.root) / 'runs' / 'x.json').write_text('{}')
        self.assertEqual(list(rrl.records(self.root)), ['wechat:a1'])

    def test_a_v3_record_with_methods_is_still_served_untouched(self):
        rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(output()))
        p = rrl.record_path(self.root, 'wechat:a1'); r = json.loads(p.read_text())
        r.pop('moves'); r['version'] = 'reading-record-v3'; r['methods'] = [{'title': '旧方法', 'statement': '说明'}]; p.write_text(json.dumps(r))
        v = rrl.v3_payload(self.root, {'records': {}, 'questions': {}})['records']['wechat:a1']
        self.assertEqual(v['methods'], [{'title': '旧方法', 'statement': '说明'}]); self.assertNotIn('moves', v)
        self.assertNotIn('moves', rrl.augment(self.root, ad.load(self.root))['ladders']['wechat:a1'])

    # ---------- R1j (2026-11-21): 解法卡; R1k: no after-the-fact deletion; K5 (2026-11-26): rubric + self-revision ----------
    def sol(self, question='U1', sections=('R1',), quotes=(('P002', '新产业主要提高了供给能力'),), ask=('为什么选？', '代价能不能承受？'), basis='author', **kw):
        return {'solution': '先问为什么选', 'gist': '展开', 'when': '你反复比较选项时', 'check': {'q': '能说出要解决什么吗？', 'yes': '用它筛选', 'no': '先想清楚', 'basis': basis},
                'ask': list(ask), 'overturns': '好学生思维', 'why': '没有完美选项', 'question': question, 'sections': list(sections),
                'quotes': [{'paragraph_id': a, 'quote': b} for a, b in quotes], 'examples': ['考研的听友', ' '], 'warned': '', **kw}

    def solutions_output(self, *cards, inventory=(('P002', '新产业主要提高了供给能力'), ('P003', '编造的盘点'))):
        o = output(); o.pop('moves'); o['solutions'] = list(cards)
        o['inventory'] = [{'paragraph_id': a, 'quote': b, 'kind': '推翻前提', 'note': 'n'} for a, b in inventory]; return o

    def router(self, record, revise=None, merge=None, verify=None, compare=None):
        """Answers each call by its schema: record, verify (items), self-revision (review), compare (verdict) or merge (same). revise=None echoes
        the draft back; verify=None accepts every question it is shown; compare=None says 条件差异 with one stance per source shown."""
        calls, prompts, schemas = [], [], {}
        def invoke(prompt, schema, cfg, run, data=None):
            props = schema['properties']; prompts.append(prompt)
            step = 'merge' if 'same' in props else 'revise' if 'review' in props else 'verify' if 'items' in props else 'compare' if 'verdict' in props else 'record'
            calls.append((step, cfg['model'], prompt)); schemas.setdefault(step, schema)
            Path(run).mkdir(parents=True, exist_ok=True); (Path(run) / 'execution.json').write_text(json.dumps({'usage': {'input_tokens': 1000}}))
            if step == 'record': return record
            if step == 'merge': return merge or self.merge_out()
            if step == 'verify':
                if callable(verify): return verify(prompt)
                return verify or {'items': [{'qid': q, 'answers': True, 'why': '直接回答'} for q in re.findall(r'^qid：(\S+)$', prompt, re.M)]}
            if step == 'compare':
                if callable(compare): return compare(prompt)
                return compare or {'verdict': '条件差异', 'why': '各自成立于不同条件', 'stances': [{'key': k, 'line': f'立场{k}'} for k in re.findall(r'^\[(.+?)\] 《', prompt, re.M)]}
            if callable(revise): return revise(prompt)
            return revise or {'review': [], 'solutions': json.loads(prompt.split('初稿卡片（JSON）：\n')[1].split('\n\n原文盘点')[0])}
        invoke.calls = calls; invoke.prompts, invoke.schemas = prompts, schemas
        invoke.steps = lambda: [c[0] for c in calls]
        return invoke

    def test_solution_gates_sections_quotes_questions_and_refs(self):
        o = self.solutions_output(
            self.sol('U1'),                                                        # kept as is
            self.sol('D2', sections=('R9', 'R2'), basis='whatever'),               # unknown section left out; basis falls back to ai
            self.sol('D1', quotes=(('P002', '原文里没有'), ('P003', '家庭承担了分散的损失'))),  # one bad quote removed, card kept
            self.sol('', sections=('R9',)),                                        # no section left: dropped
            self.sol(quotes=(('P002', '编造的一句'),)),                             # no verbatim quote left: dropped
            self.sol(ask=('先列出选项', '然后比较？', '代价能不能承受？')),            # steps removed, one question left: dropped
            self.sol('X7', ask=('先列出选项', '为什么选？', '能不能给到？')))          # step removed, two questions kept; unknown ref: no qid
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(o))
        sols = r['solutions']
        self.assertEqual(len(sols), 4)
        self.assertEqual([c['qid'] for c in sols], [r['up'][0]['qid'], r['down'][1]['qid'], r['down'][0]['qid'], None])
        self.assertEqual(sols[1]['sections'], ['R2']); self.assertEqual(sols[1]['check']['basis'], 'ai')
        self.assertEqual([q['paragraph_id'] for q in sols[2]['quotes']], ['P003']); self.assertEqual(sols[3]['ask'], ['为什么选？', '能不能给到？'])
        self.assertEqual(sols[0]['examples'], ['考研的听友'])
        self.assertEqual({k: r['dropped'][k] for k in ('solutions_offered', 'solutions_dropped', 'solution_quotes_dropped', 'solution_asks_dropped')},
                         {'solutions_offered': 7, 'solutions_dropped': 3, 'solution_quotes_dropped': 2, 'solution_asks_dropped': 3})
        self.assertEqual([i['paragraph_id'] for i in r['inventory']], ['P002'], 'only verbatim inventory entries are kept')
        self.assertIn('P003', r['paragraphs']); self.assertNotIn('moves', r)

    def test_record_prompt_carries_the_rubric_and_the_inventory_step(self):
        inv = self.router(self.solutions_output())
        rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        prompt = inv.calls[0][2]
        self.assertIn('4a. inventory', prompt); self.assertIn('评判标准', prompt); self.assertIn('不写这张卡和其他卡的区别', prompt)

    def test_self_revision_runs_on_sol_sees_no_source_and_its_cards_pass_the_gates(self):
        (self.root / 'workspace').mkdir(exist_ok=True); (self.root / 'workspace' / 'settings.json').write_text(json.dumps({'deep_model': 'luna'}))
        def revise(prompt):
            self.assertNotIn(LINES[0], prompt, 'the revision never sees the source text, only the inventory')
            return {'review': [{'card': 1, 'action': 'rewrite', 'reason': 'r'}, {'card': 2, 'action': 'drop', 'reason': '常识'}],
                    'solutions': [self.sol('D1', solution='别把一次选择当成押注一生'), self.sol(quotes=(('P002', '盘点之外编造的'),))]}
        inv = self.router(self.solutions_output(self.sol('U1'), self.sol('D1')), revise)
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertEqual([(c[0], c[1]) for c in inv.calls], [('record', 'gpt-6-luna'), ('verify', 'gpt-6.2-sol'), ('revise', 'gpt-6.2-sol')])
        self.assertEqual([c['solution'] for c in r['solutions']], ['别把一次选择当成押注一生'], 'a revised card without a verbatim quote is dropped')
        self.assertEqual(r['solutions'][0]['qid'], r['down'][0]['qid'])
        self.assertEqual((r['revision']['status'], r['revision']['draft'], r['revision']['final']), ('DONE', 2, 1)); self.assertEqual(len(r['solutions_draft']), 2)
        v = rrl.v3_payload(self.root, {'records': {}, 'questions': {}})['records']['wechat:a1']
        for k in ('inventory', 'solutions_draft', 'revision'): self.assertNotIn(k, v)
        self.assertNotIn('inventory', rrl.augment(self.root, ad.load(self.root))['ladders']['wechat:a1'])

    def test_consistency_check_records_kept_cards_the_revision_lost_without_restoring_drafts(self):
        """K5 (2026-11-27): the 42章经 case — the review rewrites cards 2 and 4 but the output holds only card 2's rewrite. Card 4 is
        recorded as lost, not put back as its draft (the user judged the restored draft worse than no card)."""
        draft = [self.sol('U1', solution=f'初稿{i}') for i in range(1, 5)]
        rv = lambda prompt: {'review': [{'card': 1, 'action': 'drop', 'reason': '常识'}, {'card': 2, 'action': 'rewrite', 'reason': 'r'},
                                        {'card': 3, 'action': 'drop', 'reason': '解释'}, {'card': 4, 'action': 'rewrite', 'reason': 'r'}],
                             'solutions': [{**self.sol('D1', solution='改写2'), 'from': [2]}]}
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.solutions_output(*draft), rv))
        self.assertEqual([c['solution'] for c in r['solutions']], ['改写2']); self.assertEqual(r['revision']['lost'], [4])

    def test_consistency_check_keeps_merges_once_in_draft_order_and_never_shows_drafts(self):
        draft = [self.sol('U1', solution=f'初稿{i}') for i in range(1, 5)]
        rv = lambda prompt: {'review': [{'card': 1, 'action': 'rewrite', 'reason': 'r'}, {'card': 2, 'action': 'rewrite', 'reason': '与 4 合并'},
                                        {'card': 3, 'action': 'rewrite', 'reason': 'r'}, {'card': 4, 'action': 'rewrite', 'reason': '与 2 合并'}],
                             'solutions': [{**self.sol('U1', solution='合成2和4'), 'from': [2, 4]}, {**self.sol(solution='改写1'), 'from': [1]},
                                           {**self.sol(solution='改写3但原文编造', quotes=(('P002', '编造'),)), 'from': [3]}]}
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.solutions_output(*draft), rv))
        self.assertEqual([c['solution'] for c in r['solutions']], ['改写1', '合成2和4'], 'merge kept once, in draft order; a gated-out rewrite is lost')
        self.assertEqual(r['revision']['lost'], [3])

    def test_a_revision_without_from_is_read_in_order_and_a_card_the_review_skips_is_lost(self):
        draft = [self.sol('U1', solution=f'初稿{i}') for i in range(1, 4)]
        rv = lambda prompt: {'review': [{'card': 1, 'action': 'keep', 'reason': 'r'}, {'card': 2, 'action': 'drop', 'reason': 'r'}],
                             'solutions': [self.sol(solution='保留1')]}
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.solutions_output(*draft), rv))
        self.assertEqual([c['solution'] for c in r['solutions']], ['保留1']); self.assertEqual(r['revision']['lost'], [3])

    def test_a_failed_revision_keeps_the_draft_and_no_cards_means_no_revision(self):
        def boom(prompt): raise RuntimeError('down')
        inv = self.router(self.solutions_output(self.sol('U1'), self.sol('D1')), boom)
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertEqual((len(r['solutions']), r['revision']['status'], r['merge']['status']), (2, 'FAILED', 'NOT_USED'))
        self.tearDown(); self.setUp()
        inv = self.router(self.solutions_output())
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertEqual((r['solutions'], r['revision']['status'], [c[0] for c in inv.calls]), ([], 'SKIPPED', ['record', 'verify']))

    def test_no_card_is_deleted_after_the_fact_and_removed_cards_are_never_served(self):
        """R1k: a record still holding R1j's solutions_common never serves it."""
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.solutions_output(self.sol('U1'), self.sol('D1'))))
        self.assertEqual(len(r['solutions']), 2); self.assertNotIn('increment', r)
        p = rrl.record_path(self.root, 'wechat:a1'); rec = json.loads(p.read_text()); rec['solutions_common'] = [rec['solutions'][0]]; p.write_text(json.dumps(rec))
        self.assertNotIn('solutions_common', rrl.v3_payload(self.root, {'records': {}, 'questions': {}})['records']['wechat:a1'])
        self.assertNotIn('solutions_common', rrl.augment(self.root, ad.load(self.root))['ladders']['wechat:a1'])

    def test_solutions_follow_the_merge_alias_in_served_views(self):
        first = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.solutions_output(self.sol('D1'), self.sol(''))))
        self.alias_record(first['down'][0]['qid'])
        v = rrl.v3_payload(self.root, {'records': {}, 'questions': {}})['records']['wechat:a1']
        self.assertEqual([c['qid'] for c in v['solutions']], ['S1', None])
        self.assertEqual(rrl.augment(self.root, ad.load(self.root))['ladders']['wechat:a1']['solutions'][0]['qid'], 'S1')


    # ---------- B (2026-11-27): density-test batch mode ----------
    def focus_selection(self, key, links):
        d = self.root / 'focus-brief' / 'selections'; d.mkdir(parents=True, exist_ok=True)
        (d / 'x.json').write_text(json.dumps({'generated_at': '2026-11-27T10:00:00', 'selection': {'top': [{'item_key': key, 'focus_links': links}], 'additional': []}}))

    def test_batch_record_gets_the_focus_hint_and_defers_revision_and_merge(self):
        self.focus_selection('wechat:a1', [{'target': 'Q5', 'relation': 'ADVANCES'}, {'target': 'L2', 'relation': 'OPENS'}])
        inv = self.router(self.solutions_output(self.sol('U1')))
        r = rrl.handle(self.root, [ARTICLE], {'item': 'wechat:a1', 'source_revision': 'rev1', 'batch': 'b-p4'}, invoke=inv)
        self.assertEqual([c[0] for c in inv.calls], ['record'], 'no revision and no per-item merge in a batch')
        self.assertIn('Q5（推进）：生产率收益如何分配？', inv.calls[0][2]); self.assertNotIn('L2', inv.calls[0][2].split('推荐时，这篇被关联到')[1])
        rec = json.loads(rrl.record_path(self.root, 'wechat:a1').read_text())
        self.assertEqual((rec['batch'], rec['merge']['status'], rec['revision']['status']), ('b-p4', 'PENDING_BATCH', 'DEFERRED_BATCH'))
        self.assertEqual(rec['hint'], [{'qid': 'Q5', 'relation': 'ADVANCES'}]); self.assertTrue(rec['up'][0]['from_hint'])
        v = rrl.v3_payload(self.root, {'records': {}, 'questions': {}})['records']['wechat:a1']
        self.assertEqual(v['solutions'], []); self.assertIn('暂不显示', v['solutions_note']); self.assertNotIn('solutions_draft', v)

    def test_an_ordinary_click_gets_no_hint_and_a_bad_batch_name_is_ignored(self):
        self.focus_selection('wechat:a1', [{'target': 'Q5', 'relation': 'ADVANCES'}])
        inv = self.router(self.solutions_output(self.sol('U1')))
        rrl.handle(self.root, [ARTICLE], {'item': 'wechat:a1', 'source_revision': 'rev1', 'batch': '../x'}, invoke=inv)
        self.assertEqual([c[0] for c in inv.calls], ['record', 'verify', 'revise']); self.assertNotIn('推荐时，这篇被关联到', inv.calls[0][2])

    def test_batch_merge_lets_two_new_sources_meet_on_a_new_question(self):
        second = {**ARTICLE, '_key': 'wechat:a2', 'title': '另一篇'}
        rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.solutions_output()), batch='b-p4')
        rrl.generate(self.root, second, 'rev1', invoke=self.router(self.solutions_output()), batch='b-p4')
        a, b = (json.loads(rrl.record_path(self.root, k).read_text()) for k in ('wechat:a1', 'wechat:a2'))
        qa, qb = a['down'][0]['qid'], b['down'][0]['qid']
        merge = {'same': [{'ids': [qa, qb], 'why': '同一个机制'}, {'ids': [a['down'][1]['qid'], 'Q5'], 'why': '层级不同'}],
                 'narrower': [{'child': b['down'][1]['qid'], 'parent': 'Q5', 'why': '更细'}]}
        inv = self.router(None, merge=merge)
        out = rrl.batch_merge(self.root, 'b-p4', invoke=inv)
        self.assertEqual((out['sources'], out['same'], out['narrower'], out['dropped']), (2, 1, 1, 1))
        self.assertEqual([c[0] for c in inv.calls], ['merge']); self.assertIn('旧来源', inv.calls[0][2], 'the library is in the check too')
        a, b = (json.loads(rrl.record_path(self.root, k).read_text()) for k in ('wechat:a1', 'wechat:a2'))
        self.assertEqual((a['merge']['status'], b['merge']['alias']), ('DONE', {qb: qa}))
        atlas = rrl.augment(self.root, ad.load(self.root))
        self.assertEqual(sorted(s['key'] for s in atlas['questions'][qa]['sources']), ['wechat:a1', 'wechat:a2'])
        self.assertTrue((rrl.folder(self.root) / 'batches' / 'b-p4.json').is_file())


    # ---------- S1 (2026-11-29): reading record v3.5, standing questions ----------
    def legacy(self, slug, qids, at='2026-11-01T10:00:00'):
        """An 11-15 style atlas ladder answering the given sub-questions (registered in the atlas questions when new)."""
        qs = ad.read(self.root, 'questions.json', {})
        for q in qids: qs.setdefault(q, {'id': q, 'text': f'问题{q}', 'level': 'sub', 'origin': 'AI', 'first_source': slug})
        ad.write(self.root, 'questions.json', qs)
        (ad.folder(self.root) / f'input-{slug}.json').write_text(json.dumps({'questions': {}, 'paragraphs': {'P001': '原文'}}))
        ad.write(self.root, f'ladder-{slug}.json', {'slug': slug, 'key': f'wechat:{slug}', 'title': f'来源{slug}', 'kind_label': '文章', 'quote_kind': '原文', 'generated_at': at,
                 'thesis': {'title': '', 'text': ''}, 'up': [{'qid': 'Q5', 'answer': {'text': '上层回答', 'quote': None}}],
                 'down': [{'qid': q, 'answer': {'text': f'{slug}对{q}的回答', 'quote': {'paragraph_id': 'P001', 'quote': '原文'}, 'alternative': '', 'reversal': ''}} for q in qids]})

    def put_standing(self, *rows):
        """rows: (id, text, members). Writes _standing.json the way seed_standing / promotion do."""
        qs = {}
        st = {'marker': 'STANDING_QUESTIONS', 'anchors': ['Q5', 'Q6'], 'questions': [{'id': i, 'text': t, 'level': 'sub', 'origin': 'APPROVED_DEFAULT', 'members': list(m), 'anchors': ['Q5'], 'added_at': '2026-11-29T09:00:00'} for i, t, m in rows]}
        rrl.write_json(rrl.folder(self.root) / '_standing.json', st)
        return st

    def downs(self, *refs):
        o = output()
        o['down'] = [{'ref': r, 'text': f'新问题{i}' if not r else '照抄', 'kind': '决定因素', 'why': 'w', 'answer': ans('家庭承担了分散的损失', 'P003')} for i, r in enumerate(refs)]
        return o

    def rec(self, key='wechat:a1'): return json.loads(rrl.record_path(self.root, key).read_text())

    def standing_of(self, qid): return next(q for q in rrl.standing_read(self.root)['questions'] if q['id'] == qid)

    def test_prompt_offers_only_the_net_questions_not_standing_or_candidates(self):
        self.put_standing(('S9', '一个常驻的问题？', ()))
        self.legacy('y', ['S2']); self.legacy('z', ['S2', 'S5']); ad.write(self.root, 'questions.json', {**ad.read(self.root, 'questions.json', {}), 'S7': {'id': 'S7', 'text': '没人回答过的问题', 'level': 'sub', 'origin': 'AI', 'first_source': 'x'}})
        inv = self.router(output()); rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        p = inv.prompts[0]
        self.assertIn('地图上已有的问题（编号 | 问题）：\nQ5 | 生产率收益如何分配？\nS1 | 已有的子问题', p)
        for gone in ('常驻问题', '候选问题', '地图上已有的子问题', 'S9', 'S5', 'S7', 'S2'): self.assertNotIn(gone, p)
        self.assertIn('最多 2 个', p); self.assertIn('只回答一个问题也可以', p)
        self.assertEqual(inv.schemas['record']['properties']['down']['minItems'], 1); self.assertEqual(inv.schemas['record']['properties']['up']['minItems'], 0)
        self.assertEqual(rr.SCHEMA['properties']['down']['minItems'], 3)
        self.assertEqual(rrl.schema_for(True)['properties']['down']['items']['required'][-1], 'shownotes_quote')

    def test_an_empty_net_says_so_and_a_down_ref_to_a_net_question_is_reused_and_verified(self):
        self.net([])
        inv = self.router(output()); rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertIn('地图上已有的问题（编号 | 问题）：\n（现在没有）', inv.prompts[0])
        self.net([('M01', '网里的一个问题？')])
        o = self.downs('M01', '')
        o['up'] = []
        inv = self.router(o); r = rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=inv)
        self.assertEqual(r['up'], []); self.assertEqual((r['down'][0]['qid'], r['down'][0]['reused']), ('M01', True))
        self.assertEqual(r['down'][0]['verified'], {'answers': True, 'why': '直接回答'}); self.assertEqual(r['down'][1]['verified']['own'], True)
        self.assertEqual(inv.steps().count('verify'), 1); self.assertIn('qid：M01', [c[2] for c in inv.calls if c[0] == 'verify'][0])

    def test_an_up_that_is_not_a_net_question_is_dropped_and_its_solution_loses_the_qid(self):
        o = self.solutions_output(self.sol('U1'), self.sol('D1'))
        o['up'][0]['ref'] = 'Q9'; o['up'][0]['text'] = '网里没有的上层问题'
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(o))
        self.assertEqual(r['up'], []); self.assertEqual(r['dropped']['new_up_dropped'], 1)
        self.assertEqual([c['qid'] for c in r['solutions_draft']][0], None)
        reg = json.loads((rrl.folder(self.root) / '_questions.json').read_text())
        self.assertNotIn('Q9', reg); self.assertNotIn('网里没有的上层问题', {q['text'] for q in reg.values()})

    def test_a_click_no_longer_promotes_or_compares(self):
        self.legacy('y', ['S1']); self.legacy('z', ['S1']); self.put_standing(('S1', '已有的子问题', ()))
        inv = self.router(self.solutions_output(self.sol('U1')) | {'down': self.downs('S1', '', '')['down']})
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertEqual((r['promoted'], r['compare']), ([], []))
        self.assertEqual(inv.steps(), ['record', 'verify', 'revise']); self.assertNotIn('compare', inv.schemas)
        self.assertEqual(r['down'][0]['verified']['answers'], True)
        self.assertIsNone(self.standing_of('S1').get('compare'))
        self.assertEqual([x['step'] for x in map(json.loads, (self.root / 'model-usage.jsonl').read_text().splitlines()) if x.get('meter_duplicate')],
                         ['record', 'verify', 'revise'])

    def test_candidates_newest_source_first_at_most_20_and_unverified_do_not_count(self):
        for i in range(25): self.legacy(f'c{i:02d}', [f'C{i:02d}'], at=f'2026-11-{1 + i % 25:02d}T10:00:00')
        qs = rrl.registry(self.root); st = rrl.standing_read(self.root)
        got = rrl.candidates(self.root, 'wechat:a1', qs, st)
        self.assertEqual(len(got), 20); self.assertEqual(got[0]['id'], 'C24'); self.assertEqual([c['id'] for c in got[:2]], ['C24', 'C23'])
        self.assertEqual(rrl.counted({'verified': {'answers': False}}), None); self.assertEqual(rrl.counted({'verified': {'answers': None}}), None); self.assertEqual(rrl.counted({}), 'legacy')

    def test_more_than_two_new_questions_are_trimmed_and_their_ids_not_kept(self):
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.downs('S1', '', '', '')))  # one reused, three new
        self.assertEqual([n['reused'] for n in r['down']], [True, False, False]); self.assertEqual(r['dropped']['new_questions_dropped'], 1)
        reg = json.loads((rrl.folder(self.root) / '_questions.json').read_text())
        self.assertEqual({q['text'] for q in reg.values()}, {'新问题1', '新问题2'}, 'the third new question is not registered')
        r = rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=self.router(output()))  # three new, no reuse: the first two stay
        reg = json.loads((rrl.folder(self.root) / '_questions.json').read_text())
        self.assertEqual([reg[n['qid']]['text'] for n in r['down']], ['新问题0', '新问题1']); self.assertEqual(r['dropped']['new_questions_dropped'], 1)

    def test_a_card_on_a_trimmed_question_loses_its_qid(self):
        o = self.solutions_output(self.sol('D3'), self.sol('D1'))
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(o))
        self.assertEqual([c['qid'] for c in r['solutions_draft']], [None, r['down'][0]['qid']])

    def test_verify_flags_every_reused_node_and_counts_rejections(self):
        from reader_settings import path
        settings = path(self.root)
        settings.parent.mkdir(exist_ok=True)
        settings.write_text('{"sources": [], "deep_model": "luna"}')
        o = self.downs('S1', '', ''); inv = self.router(o, verify=lambda p: {'items': [{'qid': 'Q5', 'answers': True, 'why': '直接'}, {'qid': 'S1', 'answers': False, 'why': '只是话题相近'}]})
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertEqual([c[:2] for c in inv.calls if c[0] == 'verify'], [('verify', 'gpt-6.2-sol')])
        self.assertEqual(r['up'][0]['verified'], {'answers': True, 'why': '直接'}); self.assertEqual(r['down'][0]['verified'], {'answers': False, 'why': '只是话题相近'})
        self.assertEqual(r['down'][1]['verified'], {'answers': True, 'why': '这篇写出的问题', 'own': True})
        self.assertEqual((r['verify']['status'], r['verify']['model'], r['verify']['checked'], r['verify']['rejected']), ('DONE', 'gpt-6.2-sol', 2, 1)); self.assertIn('at', r['verify'])
        p = [c[2] for c in inv.calls if c[0] == 'verify'][0]
        self.assertIn('qid：S1', p); self.assertIn('已有的子问题', p); self.assertIn('这篇认为', p); self.assertIn('引用所在的整段原文：新产业主要提高了供给能力。', p); self.assertNotIn('新问题1', p, 'own questions are not sent')
        self.assertEqual(r['promoted'], [])

    def test_a_failed_or_partial_verify_leaves_null_and_never_counts(self):
        def boom(p): raise RuntimeError('down')
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.downs('S1', ''), verify=boom))
        self.assertEqual((r['verify']['status'], r['verify']['checked'], r['verify']['rejected']), ('FAILED', 0, 0)); self.assertIn('down', r['verify']['error'])
        self.assertEqual([n['verified']['answers'] for n in r['up'] + r['down']], [None, None, True])
        self.assertEqual(r['merge']['status'], 'NOT_USED'); self.assertTrue(rrl.record_path(self.root, 'wechat:a1').is_file())
        # a call that omits a question leaves that one null
        r = rrl.generate(self.root, ARTICLE, 'rev1', regenerate=True, invoke=self.router(self.downs('S1', ''), verify={'items': [{'qid': 'Q5', 'answers': True, 'why': 'w'}]}))
        self.assertEqual([n['verified']['answers'] for n in r['up'] + r['down']], [True, None, True]); self.assertEqual((r['verify']['status'], r['verify']['checked']), ('DONE', 1))
        self.put_standing(('S1', '已有的子问题', ()))
        s = {x['id']: x for x in rrl.standing_payload(self.root, rrl.registry(self.root))}['S1']
        self.assertEqual([x['key'] for x in s['sources']], ['wechat:old']); self.assertEqual(s['excluded'], 1)

    def test_a_rejected_or_new_question_is_never_promoted(self):
        no = {'items': [{'qid': 'Q5', 'answers': True, 'why': 'w'}, {'qid': 'S1', 'answers': False, 'why': '不是这个问题'}]}
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.downs('S1', '', ''), verify=no))
        self.assertEqual(r['promoted'], []); self.assertFalse((rrl.folder(self.root) / '_standing.json').exists())

    def test_a_rejected_answer_does_not_count_toward_compare(self):
        self.legacy('y', ['S1']); self.put_standing(('S1', '已有的子问题', ()))
        no = {'items': [{'qid': 'Q5', 'answers': True, 'why': 'w'}, {'qid': 'S1', 'answers': False, 'why': 'x'}]}
        inv = self.router(self.downs('S1', '', ''), verify=no)
        rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertNotIn('compare', inv.steps())

    def test_augment_standing_payload_has_counted_sources_only_and_member_answers_count(self):
        self.net([('Q5', '生产率收益如何分配？'), ('S1', '已有的子问题'), ('S3', '问题S3')])
        self.legacy('y', ['S1', 'S3']); self.put_standing(('N', '合并的常驻问题？', ('S1', 'S3')))
        no = {'items': [{'qid': 'Q5', 'answers': True, 'why': 'w'}, {'qid': 'S3', 'answers': False, 'why': '话题相近'}]}
        rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.downs('S3', '', ''), verify=no))
        rrl.generate(self.root, {**ARTICLE, '_key': 'wechat:a2'}, 'rev1', invoke=self.router(self.downs('S1', '', '')))
        atlas = rrl.augment(self.root, ad.load(self.root))
        (e,) = atlas['standing']
        self.assertEqual(set(e), {'id', 'text', 'origin', 'anchors', 'members', 'added_at', 'promoted_from', 'compare', 'sources', 'excluded'})
        self.assertEqual((e['id'], e['members'], e['origin'], e['anchors'], e['promoted_from']), ('N', ['S1', 'S3'], 'APPROVED_DEFAULT', ['Q5'], None))
        self.assertEqual(sorted(s['key'] for s in e['sources']), ['wechat:a2', 'wechat:old', 'wechat:y']); self.assertEqual(e['excluded'], 1, 'a1 answered only S3 and was rejected')
        y = next(s for s in e['sources'] if s['key'] == 'wechat:y')
        self.assertEqual([a['qid'] for a in y['answers']], ['S1', 'S3'], 'a source answering several members keeps all of them in one entry')
        self.assertEqual((y['qid'], y['question'], y['answer'], y['verified'], y['title'], y['kind_label'], y['generated_at']), ('S1', '已有的子问题', 'y对S1的回答', 'legacy', '来源y', '文章', '2026-11-01T10:00:00'))
        self.assertEqual(y['quote'], {'paragraph_id': 'P001', 'quote': '原文'}); self.assertEqual(set(y['answers'][0]), {'qid', 'question', 'answer', 'quote', 'alternative', 'reversal', 'sections', 'verified'})
        a2 = next(s for s in e['sources'] if s['key'] == 'wechat:a2')
        self.assertEqual((a2['verified'], a2['sections'], a2['qid']), ('yes', ['R1'], 'S1')); self.assertEqual(a2['quote']['paragraph_id'], 'P003')
        self.assertTrue(atlas['questions']['S1']['standing'] and atlas['questions']['S3']['standing']); self.assertNotIn('standing', atlas['questions']['Q5'])
        self.assertEqual(rrl.augment(self.root, ad.load(self.root))['standing'], atlas['standing'], 'reading it twice changes nothing and calls no model')

    def test_augment_without_records_or_standing_adds_an_empty_list(self):
        self.assertEqual(rrl.augment(self.root, ad.load(self.root))['standing'], [])

    def test_seed_standing_is_idempotent_and_makes_n1_n2_valid_refs(self):
        self.legacy('y', ['R88b0a1']); rrl.write_json(rrl.folder(self.root) / '_questions.json', {})
        st = rrl.seed_standing(self.root)
        self.assertEqual([q['id'] for q in st['questions']], ['R88b0a2', 'N1', 'N2']); self.assertEqual(st['anchors'], ['Q5', 'Q6']); self.assertEqual(st['marker'], 'STANDING_QUESTIONS')
        n1 = st['questions'][1]; self.assertEqual((n1['origin'], n1['members'], n1['level'], n1['anchors']), ('APPROVED_DEFAULT', ['R88b0a1', 'S11'], 'sub', ['Q5']))
        self.assertEqual(st['questions'][2]['members'], ['R01b1f2', 'R88b0a4', 'Rae0332']); self.assertEqual(st['questions'][0]['members'], [])
        reg = json.loads((rrl.folder(self.root) / '_questions.json').read_text())
        self.assertEqual(reg['N1'], {'id': 'N1', 'text': n1['text'], 'level': 'sub', 'origin': 'STANDING', 'first_source': None})
        before = (rrl.folder(self.root) / '_standing.json').read_text(); rrl.seed_standing(self.root)
        self.assertEqual((rrl.folder(self.root) / '_standing.json').read_text(), before)
        self.net([('N1', n1['text'])])
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.downs('N1', '', '')))
        self.assertEqual((r['down'][0]['qid'], r['down'][0]['reused']), ('N1', True))

    def test_new_ids_never_reuse_a_standing_id_after_a_regeneration(self):
        import hashlib
        taken = f"R{hashlib.sha1(b'wechat:a1').hexdigest()[:5]}1"
        reg = {taken: {'id': taken, 'text': '早先写出、已升为常驻的问题', 'level': 'sub', 'origin': 'AI', 'first_source': 'wechat:a1'}}
        rrl.write_json(rrl.folder(self.root) / '_questions.json', reg); self.put_standing((taken, '早先写出、已升为常驻的问题', ()))
        inv = self.router(output()); r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=inv)
        self.assertNotIn(taken, inv.prompts[0]); self.assertNotIn('常驻问题', inv.prompts[0]); self.assertNotIn(taken, [n['qid'] for n in r['down']])
        self.assertEqual(json.loads((rrl.folder(self.root) / '_questions.json').read_text())[taken]['text'], '早先写出、已升为常驻的问题')

    def test_a_batch_record_is_not_verified_so_its_reused_answers_never_count(self):
        r = rrl.generate(self.root, ARTICLE, 'rev1', invoke=self.router(self.downs('S1', '', '')), batch='b-p4')
        self.assertEqual(r['verify'], {'status': 'DEFERRED_BATCH'}); self.assertEqual(r['merge']['status'], 'PENDING_BATCH')
        self.assertEqual([n['verified']['answers'] for n in r['up'] + r['down']], [None, None, True, True])
        self.put_standing(('S1', '已有的子问题', ()))
        self.assertEqual([s['key'] for s in rrl.standing_payload(self.root, rrl.registry(self.root))[0]['sources']], ['wechat:old'])


if __name__ == '__main__': unittest.main()


def test_registry_keeps_standing_questions_without_a_first_source(tmp_path):
    """S2 (2026-11-30): N1/N2 have first_source None; registry(root) with no excluded key must still hold them, or the Reader shows blank question texts."""
    rrl.write_json(rrl.folder(tmp_path) / '_questions.json', {'N9': {'id': 'N9', 'text': '常驻', 'level': 'sub', 'origin': 'STANDING', 'first_source': None}})
    assert rrl.registry(tmp_path)['N9']['text'] == '常驻'
    assert rrl.registry(tmp_path, 'wechat:any')['N9']['text'] == '常驻'


def test_article_prompt_includes_net_questions_and_verified_answers_join_net(tmp_path):
    import youdianyisi_net as net, youdianyisi_net2 as net2
    from test_youdianyisi_net2 import write, mech, member, qualifying_members
    m4 = {**mech('M04', qualifying_members('M04',member('P1', 'x'))), 'question': '网问题四'}
    m8 = {**mech('M08', qualifying_members('M08',member('P2', 'y'))), 'question': '网问题八'}
    write(tmp_path, [m4, m8])
    inp = rrl.build_input(ARTICLE)
    prompt, *_ = rrl.prompt_for(tmp_path, inp)
    assert 'M04 | 网问题四' in prompt and 'M08 | 网问题八' in prompt

    t = Live()
    t.root = tmp_path
    out = t.downs('', '')
    out['up'][0]['ref'] = 'M04'; out['up'][0]['text'] = '网问题四'
    out['down'][0]['ref'] = 'M08'; out['down'][0]['text'] = '网问题八'
    # M04 passes verify, M08 fails verify -> only M04 enters the net!
    inv = t.router(out, verify=lambda p: {'items': [
        {'qid': 'M04', 'answers': True, 'why': 'ok'},
        {'qid': 'M08', 'answers': False, 'why': '不支撑'},
    ]})
    r = rrl.generate(tmp_path, ARTICLE, 'rev1', invoke=inv)
    assert r['up'][0]['qid'] == 'M04' and r['up'][0]['reused'] is True
    assert r['down'][0]['qid'] == 'M08' and r['down'][0]['reused'] is True
    assert r['up'][0]['verified']['answers'] is True
    assert r['down'][0]['verified']['answers'] is False
    # Not written into _questions.json
    reg = json.loads((rrl.folder(tmp_path) / '_questions.json').read_text())
    assert 'M04' not in reg and 'M08' not in reg
    # View carries question texts for M04/M08
    v = rrl.view(tmp_path, r, rrl.registry(tmp_path))
    assert v['questions']['M04']['text'] == '网问题四' and v['questions']['M08']['text'] == '网问题八'
    # net2 includes M04 (verified true) and excludes M08 (verified false)
    n2v = net2.net2_view(tmp_path)
    got = [m for m in n2v['materials'] if m['article'] == 'wechat:a1']
    assert [(m['mid'], m['kind'], m['label']) for m in got] == [('M04', 'answer', net2.LABEL_RECORD)]


def test_non_net_up_is_dropped_and_own_questions_skip_verify_call(tmp_path):
    ad.folder(tmp_path).mkdir(parents=True, exist_ok=True)
    ad.write(tmp_path, 'questions.json', {'Q4': {'id': 'Q4', 'text': '自己写过的问题', 'level': 'up', 'origin': 'LIBRARY', 'first_source': 'wechat:a1'}})
    t = Live()
    t.root = tmp_path
    out = t.downs('', '')
    out['up'][0]['ref'] = 'Q4'; out['up'][0]['text'] = '自己写过的问题'
    inv = t.router(out)
    r = rrl.generate(tmp_path, ARTICLE, 'rev1', invoke=inv)
    assert r['up'] == [] and r['dropped']['new_up_dropped'] == 1
    assert [n['verified'] for n in r['down']] == [{'answers': True, 'why': '这篇写出的问题', 'own': True}] * 2
    assert 'verify' not in inv.steps()
    assert r['verify']['status'] == 'SKIPPED'
    assert r['promoted'] == [] and r['compare'] == [] and 'compare' not in inv.steps()


def test_article_net_answer_from_a_record_shows_in_net2_and_no_old_lists_are_offered(tmp_path):
    import youdianyisi_net2 as net2
    from test_youdianyisi_net2 import write, mech, member, qualifying_members
    write(tmp_path, [{**mech('M04', qualifying_members('M04',member('P1', 'x'))), 'question': '网问题四'}])
    t = Live()
    t.root = tmp_path
    out = t.downs('M04', '')
    out['up'] = []
    inv = t.router(out)
    r = rrl.generate(tmp_path, ARTICLE, 'rev1', invoke=inv)
    assert '常驻问题' not in inv.prompts[0] and '候选问题' not in inv.prompts[0] and 'M04 | 网问题四' in inv.prompts[0]
    assert r['down'][0]['verified']['answers'] is True
    got = [m for m in net2.net2_view(tmp_path)['materials'] if m['article'] == 'wechat:a1']
    assert [(m['mid'], m['kind'], m['label']) for m in got] == [('M04', 'answer', net2.LABEL_RECORD)]
