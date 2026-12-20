import json
import subprocess
from unittest.mock import patch

import agy_backend
import codex_backend
import reader_settings as rs
import storage_cleanup


def test_codex_available_models_reads_local_catalog_and_marks_missing_unconfirmed(tmp_path):
    catalog = tmp_path / 'models_cache.json'
    catalog.write_text(json.dumps({
        'models': [
            {'slug': 'gpt-6-luna', 'display_name': 'GPT-6-Luna'},
            {'slug': 'gpt-6.2-sol', 'display_name': 'GPT-6.2-Sol'},
        ]
    }), encoding='utf-8')
    found = codex_backend.available_models(catalog_path=catalog)
    assert found['unconfirmed'] is False
    assert found['source'] == 'codex_catalog'
    assert [m['id'] for m in found['models']] == ['luna', 'sol61']
    assert all(m['confirmed'] is True for m in found['models'])

    missing = codex_backend.available_models(catalog_path=tmp_path / 'nonexistent.json')
    assert missing['unconfirmed'] is True
    assert missing['source'] == 'builtin_fallback'
    assert all(m['confirmed'] is False for m in missing['models'])


def test_agy_available_models_reads_cli_and_marks_missing_unconfirmed():
    agy_backend._MODELS_CACHE.clear()
    fake_out = subprocess.CompletedProcess(
        args=['agy', 'models'],
        returncode=0,
        stdout='gemini-4-hydrogen-medium\tGemini 4 Hydrogen (Medium)\ngemini-4-hydrogen-low\tGemini 4 Hydrogen (Low)\n',
        stderr='',
    )
    with patch.object(subprocess, 'run', return_value=fake_out) as mock_run:
        found = agy_backend.available_models(binary='/fake/agy')
    assert found['unconfirmed'] is False
    assert found['source'] == 'agy_cli'
    assert len(found['models']) == 2
    assert all(m['confirmed'] is True for m in found['models'])
    assert not any('-p' in call.args[0] for call in mock_run.call_args_list)

    agy_backend._MODELS_CACHE.clear()
    with patch.object(subprocess, 'run', side_effect=FileNotFoundError('/missing/agy')):
        missing = agy_backend.available_models(binary='/missing/agy')
    assert missing['unconfirmed'] is True
    assert missing['source'] == 'builtin_fallback'
    assert all(m['confirmed'] is False for m in missing['models'])


def test_settings_view_includes_model_catalog_without_inference(tmp_path):
    agy_backend._MODELS_CACHE.clear()
    called = []

    def fake_run(cmd, **kwargs):
        called.append(cmd)
        raise FileNotFoundError(cmd[0])

    with patch.object(subprocess, 'run', side_effect=fake_run):
        v = rs.view(tmp_path)
    assert 'model_catalog' in v
    assert set(v['model_catalog'].keys()) == {'codex', 'antigravity', 'api'}
    assert not any('exec' in c for c in called)
    assert not any('-p' in c for c in called)


def test_storage_categories_have_no_english_update_record():
    names = [row[1] for row in storage_cleanup.CATEGORIES]
    assert '更新记录' in names
    assert all('Update' not in name for name in names)
