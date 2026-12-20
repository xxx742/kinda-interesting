"""A focus written on a fresh install carries every selection rule the Focus brief reads (12-18 clean-install run)."""
import json

import research_focus as rf


def test_wizard_focus_on_empty_root_has_all_selection_rules(tmp_path):
    rf.save_edit(tmp_path, {'action': 'wizard_focus', 'questions': ['AI 普及之后，普通人的工作会怎么变？'],
                            'reader_profile': ''})
    loaded = rf.load(tmp_path)
    assert set(rf.DEFAULT_RULES) <= set(loaded['rules'])
    assert loaded['rules']['min_quality'] == 3 and loaded['rules']['direction_caps'] == {}
    stored = json.loads(next((tmp_path).rglob('rf-*.json')).read_text())
    assert stored['rules']['target_min'] == 6


def test_focus_saved_with_only_rescue_limit_is_filled_on_read(tmp_path):
    rf.save_edit(tmp_path, {'action': 'wizard_focus', 'questions': ['问题'], 'reader_profile': ''})
    path = next(tmp_path.rglob('rf-*.json'))
    old = json.loads(path.read_text())
    old['rules'] = {'max_focus_rescues': 1}
    path.write_text(json.dumps(old, ensure_ascii=False))
    rules = rf.load(tmp_path)['rules']
    assert rules['max_focus_rescues'] == 1 and rules['min_quality'] == 3 and rules['source_cap'] == 3


def test_existing_rules_win_over_defaults(tmp_path):
    rf.save_edit(tmp_path, {'action': 'wizard_focus', 'questions': ['问题'], 'reader_profile': ''})
    path = next(tmp_path.rglob('rf-*.json'))
    old = json.loads(path.read_text())
    old['rules'] = {'max_focus_rescues': 2, 'min_quality': 4, 'direction_caps': {'D1': 2}}
    path.write_text(json.dumps(old, ensure_ascii=False))
    rules = rf.load(tmp_path)['rules']
    assert rules['min_quality'] == 4 and rules['direction_caps'] == {'D1': 2} and rules['top_n'] == 4
