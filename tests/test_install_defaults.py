"""Fresh-install model defaults and install/start script hygiene tests. No model calls."""
from paths import REPO_ROOT
import json
import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

import api_channel
import codex_backend
import candidate_key
import model_routes as mr
import reader_settings as rs

ROOT = REPO_ROOT


def _no_cli_env(monkeypatch):
    monkeypatch.delenv('DEEPSEEK_API_KEY', raising=False)
    monkeypatch.delenv('PERSONAL_INSIGHT_GPT_ONLY', raising=False)
    monkeypatch.delenv('PERSONAL_INSIGHT_MODEL_BACKEND', raising=False)
    monkeypatch.delenv('PERSONAL_INSIGHT_FOCUS_MODEL', raising=False)
    monkeypatch.setattr(mr, 'GPT_ONLY', False)
    monkeypatch.setattr(shutil, 'which', lambda _name: None)
    monkeypatch.setenv('PERSONAL_INSIGHT_AGY_BINARY', '/nonexistent/agy')
    monkeypatch.setenv('PERSONAL_INSIGHT_DEEP_CODEX_BINARY', '/nonexistent/codex')
    # A release copy prefers the ChatGPT app's bundled Codex; a Mac with ChatGPT installed must not leak into a no-CLI test.
    monkeypatch.setattr(codex_backend, 'DEEP_CLI', '/nonexistent/ChatGPT.app/codex')


def test_fresh_root_without_keys_or_cli_has_no_selection(tmp_path, monkeypatch):
    _no_cli_env(monkeypatch)
    called_cmds = []
    def fake_run(cmd, *args, **kwargs):
        called_cmds.append(cmd)
        raise FileNotFoundError(cmd[0])
    with patch.object(subprocess, 'run', side_effect=fake_run):
        view = rs.view(tmp_path)
    assert not any('codex' in str(c[0]) and 'exec' in c for c in called_cmds)
    assert not any('agy' in str(c[0]) and '-p' in c for c in called_cmds)
    assert view['stage_models'] == dict.fromkeys(mr.STAGES)
    assert all(view[field] is None for field in ('default_model', 'deep_model', 'skeleton_model', 'connections_model'))
    ds_cells = [c for c in view['model_matrix']['cells'] if c['model'] == 'deepseek']
    assert not ds_cells
    assert not view['model_matrix']['models']


def test_fresh_root_with_deepseek_key_defaults_all_stages_to_deepseek(tmp_path, monkeypatch):
    _no_cli_env(monkeypatch)
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture-test-placeholder')
    view = rs.view(tmp_path)
    assert view['stage_models'] == {s: 'deepseek' for s in mr.STAGES}
    assert view['deep_model'] == 'deepseek'
    assert view['skeleton_model'] == 'deepseek'
    ds_cells = [c for c in view['model_matrix']['cells'] if c['model'] == 'deepseek']
    assert ds_cells and all(c['status'] == 'IMPLEMENTED_UNVERIFIED' for c in ds_cells)


def test_fresh_root_with_api_model_configured_defaults_supported_stages_to_api(tmp_path, monkeypatch):
    _no_cli_env(monkeypatch)
    (tmp_path / 'workspace').mkdir(parents=True, exist_ok=True)
    rs.path(tmp_path).write_text(json.dumps({
        'sources': [],
        'api_model': {'service': 'openai', 'base_url': 'https://api.openai.com/v1', 'model': 'gpt-5-mini'},
    }))
    candidate_key.store('fixture-api-placeholder', path=candidate_key.key_path(tmp_path, filename='api-model.key'))

    view = rs.view(tmp_path)
    for stage in api_channel.STAGES:
        assert view['stage_models'][stage] == 'api'
    assert view['stage_models']['connections'] is None
    assert view['skeleton_model'] == 'api'


def test_saved_stage_choices_are_never_overridden(tmp_path, monkeypatch):
    _no_cli_env(monkeypatch)
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture-test-placeholder')
    (tmp_path / 'workspace').mkdir(parents=True, exist_ok=True)
    rs.path(tmp_path).write_text(json.dumps({
        'sources': [],
        'screening_model': 'luna',
        'deep_model': 'sol61',
        'connections_model': 'luna56',
    }))
    view = rs.view(tmp_path)
    assert view['stage_models']['screening'] == 'luna'
    assert view['stage_models']['deep'] == 'sol61'
    assert view['stage_models']['connections'] == 'luna'
    assert view['stage_models']['quick'] == 'deepseek'


def test_install_and_start_scripts_have_no_owner_paths_or_flags():
    owner_flags = (
        'PERSONAL_INSIGHT_DEEP_FIXTURE',
        'PERSONAL_INSIGHT_FOCUS_FIXTURE',
        'PERSONAL_INSIGHT_SEMANTIC_FIXTURE',
        'PERSONAL_INSIGHT_GPT_ONLY',
        'PERSONAL_INSIGHT_MODEL_BACKEND',
        'PERSONAL_INSIGHT_AGY_BINARY',
        'PERSONAL_INSIGHT_DEEP_CODEX_BINARY',
        'PERSONAL_INSIGHT_FOCUS_MODEL',
    )
    for name in ('install.sh', 'start.sh', 'doctor.sh'):
        text = (ROOT / name).read_text(encoding='utf-8')
        assert ('/opt/' + 'anaconda3') not in text, name
        assert ('/' + 'Users/') not in text, name
        for flag in owner_flags:
            assert flag not in text, f'{flag} found in {name}'
    start_text = (ROOT / 'start.sh').read_text(encoding='utf-8')
    assert '.venv/bin/python' in start_text
    assert '${PORT:-4381}' in start_text


def test_release_without_chatgpt_app_falls_back_to_codex_on_path(tmp_path, monkeypatch):
    import codex_backend as cb
    import insight_runtime

    marker = tmp_path / 'scripts/RELEASE_MANIFEST.txt'
    marker.parent.mkdir()
    marker.touch()
    installed = tmp_path / 'bundled-codex'
    installed.touch(mode=0o755)
    monkeypatch.setattr(cb, 'REPO_ROOT', tmp_path)
    monkeypatch.setattr(cb, 'DEEP_CLI', str(installed))
    monkeypatch.setattr(shutil, 'which', lambda _name: None)
    monkeypatch.setattr(Path, 'home', lambda: pytest.fail('Legacy Codex config was consulted'))
    missing = tmp_path / 'no-chatgpt-app/codex'
    monkeypatch.setattr(cb, 'DEEP_CLI', str(missing))
    assert not cb.app_cli_installed()
    assert cb.deep_binary(cb.DEEP_MODELS['sol61']) is None
    assert insight_runtime.configured()['model'] is None
    monkeypatch.setattr(shutil, 'which', lambda _name: '/synthetic/bin/codex')
    assert cb.app_cli_installed()
    assert cb.deep_binary(cb.DEEP_MODELS['sol61']) == '/synthetic/bin/codex'
    assert cb.default_binary() == '/synthetic/bin/codex'


def test_release_prefers_chatgpt_app_codex_over_older_path_codex(tmp_path, monkeypatch):
    import codex_backend as cb

    marker = tmp_path / 'scripts/RELEASE_MANIFEST.txt'
    marker.parent.mkdir()
    marker.touch()
    bundled = tmp_path / 'bundled-codex'
    bundled.touch(mode=0o755)
    monkeypatch.setattr(cb, 'REPO_ROOT', tmp_path)
    monkeypatch.setattr(cb, 'DEEP_CLI', str(bundled))
    monkeypatch.setattr(shutil, 'which', lambda _name: '/synthetic/old/codex')
    assert cb.app_cli_installed()
    for model in (cb.MODEL, cb.DEEP_MODELS['luna'], cb.DEEP_MODELS['sol61']):
        assert cb.deep_binary(model) == str(bundled)
    assert cb.default_binary() == str(bundled)


@pytest.mark.parametrize('deepseek,api,codex,agy,expected', [
    (True, True, True, True, 'deepseek'),
    (False, True, True, True, 'api'),
    (False, False, True, False, 'codex'),
    (False, False, True, True, 'codex'),
    (False, False, False, True, 'agy'),
    (False, False, False, False, 'none'),
])
def test_default_prefers_authorized_channels(tmp_path, monkeypatch, deepseek, api, codex, agy, expected):
    _no_cli_env(monkeypatch)
    monkeypatch.setattr(mr, '_has_deepseek_key', lambda *a, **k: deepseek)
    monkeypatch.setattr(mr, '_has_api_model', lambda root, stage, **kw: api and stage in api_channel.STAGES)
    monkeypatch.setattr('codex_backend.deep_capability', lambda *_: {'can_invoke': codex})
    monkeypatch.setattr('agy_backend.capability', lambda _: {'available': agy})
    gpt = {**mr.DEFAULT, 'screening': 'luna', 'quick': 'luna', 'focus': 'luna', 'deep': 'luna'}
    routes = {
        'deepseek': dict.fromkeys(mr.STAGES, 'deepseek'),
        'api': {**gpt, **dict.fromkeys(api_channel.STAGES, 'api')},
        'codex': gpt,
        'agy': mr.AGY_DEFAULT,
        'none': dict.fromkeys(mr.STAGES),
    }
    assert {s: mr.default(s, root=tmp_path) for s in mr.STAGES} == routes[expected]


def test_installed_but_signed_out_codex_is_skipped(tmp_path, monkeypatch):
    _no_cli_env(monkeypatch)
    other_cli = tmp_path / 'codex'
    other_cli.touch()
    monkeypatch.setattr(shutil, 'which', lambda name: str(other_cli) if name == 'codex' else None)
    monkeypatch.setattr('codex_backend.deep_capability', lambda *_: {
        'can_invoke': False, 'auth': 'CHATGPT_LOGIN_REQUIRED',
    })
    monkeypatch.setattr('agy_backend.capability', lambda _: {'available': False})
    assert mr.default('screening', root=tmp_path) is None


def test_brief_refuses_unauthorized_quick_before_starting_worker(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    from server import Store

    _no_cli_env(monkeypatch)
    rs.path(tmp_path).parent.mkdir()
    rs.path(tmp_path).write_text(json.dumps({'sources': [], 'screening_model': 'luna', 'quick_model': 'deepseek'}))
    with patch.object(mr, 'authorization', return_value={'luna': {'ok': True}, 'deepseek': {'ok': False}}), \
         patch('refresh.threading.Thread') as thread:
        store = Store(tmp_path)
        try:
            with pytest.raises(ValueError, match='更新今日需要授权.*设置 → 模型'):
                store.refresh.start(mode='brief')
            thread.assert_not_called()
            assert store.refresh.active is None
            assert not store.refresh.records()
        finally:
            store.close()


def test_explicit_default_overrides_keep_their_precedence(tmp_path, monkeypatch):
    _no_cli_env(monkeypatch)
    monkeypatch.setenv('DEEPSEEK_API_KEY', 'fixture-test-placeholder')
    monkeypatch.setattr(mr, 'GPT_ONLY', True)
    monkeypatch.setitem(mr.DEFAULT, 'screening', 'luna')
    assert mr.default('screening', root=tmp_path) == 'luna'
    monkeypatch.setenv('PERSONAL_INSIGHT_FOCUS_MODEL', 'sol61')
    assert mr.default('focus', root=tmp_path) == 'sol61'
    monkeypatch.setenv('PERSONAL_INSIGHT_MODEL_BACKEND', 'agy')
    assert mr.default('focus', root=tmp_path) == mr.AGY_DEFAULT['focus']
    assert mr.stored_model({'focus_model': 'hydrogen_low'}, 'focus', root=tmp_path) == 'hydrogen_low'


def test_brief_refuses_missing_model_before_starting_worker(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    from server import Store

    _no_cli_env(monkeypatch)
    with patch('refresh.threading.Thread') as thread:
        store = Store(tmp_path)
        try:
            with pytest.raises(ValueError, match='还没有可用的模型，请先在设置里登录 Codex / Antigravity 或填写 Key。'):
                store.refresh.start(mode='brief')
            thread.assert_not_called()
            assert not store.refresh.records()
        finally:
            store.close()
