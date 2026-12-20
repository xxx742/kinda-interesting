"""Reading record v3 trial (R1 overnight run): shaping, verbatim quotes, section refs, the gate and the call limits.
No model is called: a fake invoke stands in for Codex and writes the usage the real CLI would record."""
import json, tempfile, unittest
from pathlib import Path
import reading_record as rr

INPUT = {'marker': 'RESEARCH_DEMO', 'slug': 'x', 'key': 'K:x', 'title': '测试来源', 'kind_label': '文章', 'quote_kind': '原文',
         'paragraphs': {'P001': '房地产下行的力量正在走到我们身后。', 'P002': '新产业主要提高了供给能力。', 'P003': '家庭承担了分散的损失。'},
         'questions': {'Q5': '生产率收益如何分配？'}}


def answer(quote, pid, sections):
    return {'text': '这篇认为……', 'quote': {'paragraph_id': pid, 'quote': quote}, 'alternative': '', 'reversal': '', 'sections': sections}


def output(sections=('R1', 'R2'), bad_quote=False, long=True):
    para = '论证' * (200 if long else 10)
    return {'thesis': {'title': '核心', 'text': '主张'},
            'sections': [{'id': 'R1', 'heading': '第一节判断', 'paragraphs': [{'text': para, 'source_paragraphs': ['P001', 'P999']}]},
                         {'id': 'R2', 'heading': '第二节判断', 'paragraphs': [{'text': para, 'source_paragraphs': ['P002']}]}],
            'boundary': '没有证明全国普遍成立。', 'moves': [],
            'up': [{'ref': 'Q5', 'text': '生产率收益如何分配？', 'why': '直接追问', 'answer': answer('新产业主要提高了供给能力', 'P002', ['R2'])}],
            'down': [{'ref': '', 'text': f'子问题{i}', 'kind': '决定因素', 'why': 'w',
                      'answer': answer('编造的话' if bad_quote and i == 0 else '家庭承担了分散的损失', 'P003', [sections[i % len(sections)]])} for i in range(3)]}


class Fake:
    def __init__(self, out): self.out, self.calls = out, 0
    def __call__(self, prompt, schema, cfg, run, data=None):
        self.calls += 1
        Path(run).mkdir(parents=True)
        (Path(run) / 'execution.json').write_text(json.dumps({'usage': {'input_tokens': 30000, 'output_tokens': 7000}}))
        return self.out


class ReadingRecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        (self.root / rr.INPUTS).mkdir(parents=True)
        (self.root / rr.INPUTS / 'input-x.json').write_text(json.dumps(INPUT, ensure_ascii=False))
        rr.folder(self.root).mkdir(parents=True)
        (rr.folder(self.root) / 'deep-v2-baseline.json').write_text(json.dumps({'sources': {'x': [{'chars': 600}]}}))
    def tearDown(self): self.tmp.cleanup()

    def test_record_keeps_verbatim_quotes_and_section_refs_and_passes_the_gate(self):
        r = rr.generate(self.root, 'x', invoke=Fake(output()), first=True)
        self.assertEqual([n['qid'] for n in r['up']], ['Q5'])
        self.assertTrue(all(n['answer']['sections'] for n in r['up'] + r['down']))
        self.assertEqual(r['sections'][0]['paragraphs'][0]['source_paragraphs'], ['P001'], 'unknown paragraph ids are dropped, not kept')
        self.assertEqual(r['dropped']['source_paragraphs'], 1)
        g = json.loads((rr.folder(self.root) / 'gate.json').read_text())
        self.assertTrue(g['pass']); self.assertFalse(g['stopped'])
        row = json.loads((self.root / 'model-usage.jsonl').read_text().splitlines()[-1])
        self.assertEqual((row['call'], row['input_tokens'], row['marker']), (rr.VERSION, 30000, 'RESEARCH_DEMO'))

    def test_a_dropped_quote_an_unknown_section_or_a_short_reconstruction_stops_all_further_calls(self):
        for out in (output(bad_quote=True), output(sections=('R9',)), output(long=False)):
            self.tearDown(); self.setUp()
            rr.generate(self.root, 'x', invoke=Fake(out), first=True)
            self.assertTrue(json.loads((rr.folder(self.root) / 'gate.json').read_text())['stopped'])
            fake = Fake(output())
            with self.assertRaises(ValueError): rr.generate(self.root, 'x', invoke=fake)
            self.assertEqual(fake.calls, 0, 'a stopped gate refuses before sending')

    def test_limits_refuse_before_sending(self):
        with (rr.folder(self.root) / 'usage.jsonl').open('w') as f:
            for _ in range(rr.MAX_CALLS): f.write(json.dumps({'status': 'RETURNED', 'input_tokens': 1000}) + '\n')
        fake = Fake(output())
        with self.assertRaises(ValueError): rr.generate(self.root, 'x', invoke=fake)
        self.assertEqual(fake.calls, 0)
        (rr.folder(self.root) / 'usage.jsonl').write_text(json.dumps({'status': 'RETURNED', 'input_tokens': rr.MAX_INPUT}) + '\n')
        with self.assertRaises(ValueError): rr.generate(self.root, 'x', invoke=fake)
        self.assertEqual(fake.calls, 0)

    def test_a_failed_call_is_recorded_and_not_retried(self):
        def boom(*a, **k): raise RuntimeError('network')
        with self.assertRaises(ValueError): rr.generate(self.root, 'x', invoke=boom)
        rows = (rr.folder(self.root) / 'usage.jsonl').read_text().splitlines()
        self.assertEqual(len(rows), 1); self.assertEqual(json.loads(rows[0])['status'], 'FAILED')


if __name__ == '__main__': unittest.main()
