"""Settings' "默认用哪个模型" sends the stage choices and the book skeleton in one payload; both must be saved.
Before 12-18 the skeleton branch shadowed the stages, so choosing Gemini 4 there changed only the skeleton."""
import json
import model_routes as mr
import reader_settings as rs

def test_default_model_payload_saves_stages_and_skeleton_together(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, 'selectable', lambda *a, **k: None)
    (tmp_path / 'workspace').mkdir(parents=True)
    rs.path(tmp_path).write_text(json.dumps({'sources': []}))
    payload = {'action': 'model', 'screening_model': 'hydrogen_low', 'focus_model': 'hydrogen', 'quick_model': 'hydrogen_low',
               'cards_model': 'hydrogen_low', 'attach_model': 'hydrogen', 'deep_model': 'hydrogen', 'skeleton_model': 'hydrogen'}
    rs.save(tmp_path, payload)
    stored = rs.load(tmp_path)
    assert {k: stored.get(k) for k in payload if k != 'action'} == {k: v for k, v in payload.items() if k != 'action'}

def test_unknown_stage_model_in_a_combined_payload_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(mr, 'selectable', lambda *a, **k: None)
    (tmp_path / 'workspace').mkdir(parents=True)
    rs.path(tmp_path).write_text(json.dumps({'sources': []}))
    try:
        rs.save(tmp_path, {'action': 'model', 'skeleton_model': 'hydrogen', 'focus_model': 'nope'})
    except ValueError:
        assert 'focus_model' not in rs.load(tmp_path) and 'skeleton_model' not in rs.load(tmp_path)
        return
    raise AssertionError('unknown model accepted')
