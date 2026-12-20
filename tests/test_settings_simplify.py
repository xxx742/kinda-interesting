"""12-11 Settings simplification: stored luna56 reads as Luna 6, the five Update stages save together, 问题深入 follows its own Settings model,
and the last Update's Token comes from files. Temp roots and fake calls only: no model, no network."""
import json
from unittest.mock import patch

import model_routes as mr
import reader_settings as rs
import youdianyisi_deep as deep
import youdianyisi_store as yds
from test_youdianyisi import FakeDeep, PARTS, deep_net, verdicts

GEMINI_SPLIT = {'screening_model': 'hydrogen_low', 'focus_model': 'hydrogen', 'quick_model': 'hydrogen_low', 'cards_model': 'hydrogen_low', 'attach_model': 'hydrogen'}


def write_settings(root, **values):
    p = rs.path(root); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'sources': [], **values}))


def test_stored_luna56_reads_as_luna_everywhere(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    write_settings(tmp_path, screening_model='luna56', focus_model='luna56', deep_model='luna56', connections_model='luna56', cards_model='sol61')
    stored = rs.load(tmp_path)
    assert [mr.stored_model(stored, s) for s in ('screening', 'focus', 'deep', 'connections', 'cards')] == ['luna', 'luna', 'luna', 'luna', 'sol61']
    assert yds.stage_model(tmp_path, 'connections') == 'luna'
    import focus_brief
    assert focus_brief.focus_model(tmp_path) == 'luna'
    import reading_record_live as live
    assert live.model_choice(tmp_path) == 'luna'
    assert mr.config('luna', 'screening')['model'] == 'gpt-6-luna'


def test_update_stages_save_together_and_gemini_split_matches_agy_default(tmp_path):
    assert {k[:-6]: v for k, v in GEMINI_SPLIT.items()} == {s: mr.AGY_DEFAULT[s] for s in ('screening', 'focus', 'quick', 'cards', 'attach')}
    with patch.object(mr, 'selectable', return_value={}):
        out = rs.save(tmp_path, {'action': 'model', **GEMINI_SPLIT})
        stored = rs.load(tmp_path)
        assert {k: stored[k] for k in GEMINI_SPLIT} == GEMINI_SPLIT
        out = rs.save(tmp_path, {'action': 'model', **{k: 'sol61' for k in GEMINI_SPLIT}})
    stored = rs.load(tmp_path)
    assert all(stored[k] == 'sol61' for k in GEMINI_SPLIT)


def test_a_refused_stage_changes_nothing(tmp_path):
    write_settings(tmp_path, screening_model='luna')
    def pick(root, stage, model):
        if stage == 'attach': raise ValueError('不可用')
        return {}
    with patch.object(mr, 'selectable', side_effect=pick):
        try: rs.save(tmp_path, {'action': 'model', **{k: 'sol61' for k in GEMINI_SPLIT}})
        except ValueError: pass
        else: raise AssertionError('expected refusal')
    assert rs.load(tmp_path)['screening_model'] == 'luna' and 'attach_model' not in rs.load(tmp_path)


class Recording(FakeDeep):
    def __call__(self, root, source, step, prompt, schema, model=None):
        self.models = getattr(self, 'models', []) + [model]
        return super().__call__(root, source, step, prompt, schema, model=model)


def test_question_deep_uses_the_connections_choice_for_any_cli_model(tmp_path):
    for choice, expected in (('luna', 'luna'), ('luna56', 'luna'), ('hydrogen', 'hydrogen'), ('sol61', 'sol61')):
        root = tmp_path / choice; root.mkdir()
        deep_net(root); write_settings(root, connections_model=choice)
        f = Recording(PARTS, verdicts(), {'P004': True})
        assert deep.run(root, 'M01', call=f)['status'] == 'DONE'
        assert set(f.models) == {expected}, choice


def test_question_deep_falls_back_to_sol_when_unset_or_not_runnable(tmp_path):
    for i, stored in enumerate(({}, {'connections_model': 'deepseek'})):
        root = tmp_path / str(i); root.mkdir()
        deep_net(root); write_settings(root, **stored)
        f = Recording(PARTS, verdicts(), {'P004': True})
        assert deep.run(root, 'M01', call=f)['status'] == 'DONE'
        assert set(f.models) == {'sol61'}


def test_last_update_tokens_sum_receipt_pick_and_cards_attach_since_start(tmp_path):
    folder = tmp_path / 'workspace/refresh'
    def receipt(name, started, finished, status, usage, focus):
        d = folder / name; d.mkdir(parents=True)
        (d / 'receipt.json').write_text(json.dumps({'id': name, 'mode': 'brief', 'started_at': started, 'finished_at': finished, 'status': status,
                                                    'metrics': {'usage': usage}, 'focus': {'usage': focus}}))
    receipt('old', '2026-12-10T10:00:00+00:00', '2026-12-10T10:05:00+00:00', 'SUCCESS', {'input_tokens': 999, 'output_tokens': 1}, {})
    receipt('new', '2026-12-11T10:00:00+00:00', '2026-12-11T10:05:00+00:00', 'PARTIAL', {'input_tokens': 100, 'output_tokens': 10}, {'input_tokens': 40, 'output_tokens': 5})
    receipt('running', '2026-12-11T12:00:00+00:00', None, 'RUNNING', {}, {})
    rows = [{'at': '2026-12-10T12:00:00+01:00', 'source': 'refresh:cards', 'input_tokens': 5000, 'output_tokens': 5},   # before the latest Update
            {'at': '2026-12-11T11:07:00+01:00', 'source': 'refresh:cards', 'input_tokens': 20, 'output_tokens': 2},
            {'at': '2026-12-11T11:09:00+01:00', 'source': 'refresh:attach', 'estimate': 99, 'input_tokens': 30, 'output_tokens': 3},
            {'at': '2026-12-11T11:10:00+01:00', 'source': 'oneoff:types', 'input_tokens': 7000, 'output_tokens': 1}]       # not an Update stage
    (tmp_path / 'model-usage.jsonl').write_text('\n'.join(json.dumps(r) for r in rows) + '\n')
    assert rs.last_update_tokens(tmp_path) == {'tokens': 100 + 10 + 40 + 5 + 22 + 33, 'at': '2026-12-11T10:05:00+00:00'}
    assert rs.last_update_tokens(tmp_path / 'empty') is None
