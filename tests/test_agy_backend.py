"""The Antigravity transport and ledger are exercised with mocked CLI processes only."""
import json
from pathlib import Path
import stat
import subprocess
from unittest.mock import patch

import pytest

import agy_backend as agy
import insight_runtime as runtime
import model_backend as backend
import model_routes as routes
import reader_settings as settings
import reading_record_live as live
import youdianyisi_store as yds
from candidate_provider import PRE_SEND, ProviderError

PROMPT = '例文\n第二行'
SCHEMA = {'type': 'object', 'properties': {'answer': {'type': 'string'}},
          'required': ['answer'], 'additionalProperties': False}
RESULT = {'answer': '测试'}
USAGE = {'input_tokens': 90, 'cache_read_tokens': 20, 'output_tokens': 7, 'thinking_tokens': 3, 'total_tokens': 97}
NORMALIZED = {'input_tokens': 90, 'cached_input_tokens': 20, 'output_tokens': 7, 'reasoning_output_tokens': 3}
QUOTA = ('Gemini Models\tFive Hour Limit Remaining\t55%\t2026-12-11T20:00:00Z\n'
         'Gemini Models\tWeekly Limit Remaining\t72%\t2026-12-16T20:00:00Z\n')
BINARY = '/synthetic/agy'


def stream(answer, *steps):
    events = [{'event': 'init', 'init': {'agent': 'pi', 'tools': []}}, *steps,
              {'event': 'result', 'result': {'status': 'SUCCESS', 'response': answer, 'usage': USAGE}}]
    return '\n'.join(json.dumps(event) for event in events) + '\n'


@pytest.fixture
def popen(monkeypatch):
    monkeypatch.setattr(agy, 'capability', lambda root: {'available': True, 'cli_binary': BINARY, 'cli_version': '1.5.29'})
    with patch.object(agy.subprocess, 'Popen') as proc:
        process = proc.return_value
        process.returncode = 0
        process.communicate.return_value = stream(json.dumps(RESULT)), 'synthetic diagnostic'
        yield proc


def execution(run):
    return json.loads((run / 'execution.json').read_text())


def test_command_stdin_agent_receipts_and_environment(tmp_path, popen, monkeypatch):
    run = tmp_path / 'run'
    config = backend.config_for('hydrogen_low')
    monkeypatch.setenv('GEMINI_API_KEY', 'SYNTHETIC')
    monkeypatch.setenv('CODEX_HOME', '/synthetic')
    monkeypatch.setenv('LANG', 'en_US.UTF-8')
    raw = '```json\n' + json.dumps(RESULT, ensure_ascii=False) + '\n```\n'

    def start(args, **kw):
        assert args == [BINARY, '--agent', 'pi', '--sandbox', '--disable-slash-commands',
                        '--model', config['model'], '--effort', 'low', '--print-timeout', '600s',
                        '--output-format', 'stream-json', '--input-format', 'stream-json']
        assert PROMPT not in ' '.join(args)
        assert kw['stdin'] == subprocess.PIPE and kw['start_new_session'] is True
        assert set(kw['env']) <= agy.ENV_KEYS
        assert kw['env']['LANG'] == 'en_US.UTF-8'
        assert 'GEMINI_API_KEY' not in kw['env'] and 'CODEX_HOME' not in kw['env']
        work = Path(kw['cwd'])
        files = [p for p in work.rglob('*') if p.is_file()]
        assert files == [work / '.agents/agents/pi/agent.md']
        assert 'tools: []' in files[0].read_text()
        assert execution(run)['status'] == 'IN_FLIGHT'
        popen.return_value.communicate.return_value = stream(raw), 'synthetic diagnostic'
        return popen.return_value

    popen.side_effect = start
    assert agy.invoke(PROMPT, SCHEMA, config, run, alias_map={'a': 'b'}) == RESULT
    (message,), kwargs = popen.return_value.communicate.call_args
    assert kwargs == {'timeout': 600}
    assert message.endswith('\n') and len(message.splitlines()) == 1
    event = json.loads(message)
    content = event['message']['content']
    assert event == {'event': 'user', 'message': {'content': content}}
    assert content.startswith(PROMPT + '\n\n只输出一个符合该 Schema 的 JSON 对象，不要任何其他文字。')
    assert json.loads(content.split('JSON Schema:\n')[1]) == SCHEMA
    assert set(p.name for p in run.iterdir()) == {
        'prompt.txt', 'schema.json', 'request.json', 'execution.json', 'command.json',
        'stdout.jsonl', 'stderr.txt', 'output.txt', 'response.json', 'source-alias-map.json'}
    assert stat.S_IMODE(run.stat().st_mode) == 0o700
    assert (run / 'output.txt').read_text() == raw
    assert json.loads((run / 'response.json').read_text()) == RESULT
    assert not Path(popen.call_args.kwargs['cwd']).exists()
    assert execution(run)['status'] == 'RETURNED'
    assert execution(run)['provider_usage'] == USAGE
    assert execution(run)['usage'] == NORMALIZED
    with pytest.raises(FileExistsError):
        agy.invoke(PROMPT, SCHEMA, config, run)
    assert popen.call_count == 1


@pytest.mark.parametrize('answer', ['plain text', '{"answer":3}'])
def test_invalid_answer_is_failed_and_usage_is_kept(tmp_path, popen, answer):
    popen.return_value.communicate.return_value = stream(answer), ''
    with pytest.raises(ValueError, match='返回格式不符'):
        agy.invoke(PROMPT, SCHEMA, backend.config_for('hydrogen'), tmp_path / 'run')
    assert execution(tmp_path / 'run')['status'] == 'FAILED'
    assert execution(tmp_path / 'run')['usage'] == NORMALIZED
    assert popen.call_count == 1


@pytest.mark.parametrize('step', [{'step_type': 'tool', 'tool_name': 'run_command'},
                                 {'step_type': 'tool_result', 'tool_info': {'output': 'synthetic'}}])
def test_tool_events_are_rejected(tmp_path, popen, step):
    event = {'event': 'step_update', 'step_update': step}
    popen.return_value.communicate.return_value = stream(json.dumps(RESULT), event), ''
    with pytest.raises(ValueError, match='使用工具'):
        agy.invoke(PROMPT, SCHEMA, backend.config_for('hydrogen'), tmp_path / 'run')
    assert execution(tmp_path / 'run')['tool_execution_observed'] is True
    assert execution(tmp_path / 'run')['status'] == 'FAILED'


@pytest.mark.parametrize('error_class', [PRE_SEND, 'TIMEOUT_AFTER_SEND'])
def test_start_failure_and_timeout(tmp_path, popen, error_class):
    process = popen.return_value
    process.pid = 7001
    if error_class == PRE_SEND:
        popen.side_effect = OSError('synthetic spawn error')
    else:
        process.returncode = -9
        process.communicate.side_effect = [subprocess.TimeoutExpired(BINARY, 600), ('partial', 'stderr')]
    with patch.object(agy.os, 'killpg') as kill:
        with pytest.raises(ProviderError) as error:
            agy.invoke(PROMPT, SCHEMA, backend.config_for('hydrogen'), tmp_path / 'run')
        if error_class == PRE_SEND:
            kill.assert_not_called()
        else:
            kill.assert_called_once_with(7001, agy.signal.SIGKILL)
            assert (tmp_path / 'run' / 'stdout.jsonl').read_text() == 'partial'
    assert error.value.error_class == error_class
    receipt = execution(tmp_path / 'run')
    assert receipt['status'] == 'FAILED' and receipt['error_class'] == error_class


def test_preflight_caps_and_effort(tmp_path, popen):
    config = backend.config_for('hydrogen_low')
    for args in [('超' * 200001, config, None), (PROMPT, config, [object()]),
                 (PROMPT, {**config, 'effort': 'high'}, None)]:
        prompt, cfg, images = args
        with pytest.raises(ValueError):
            agy.invoke(prompt, SCHEMA, cfg, tmp_path / 'run', image_parts=images)
    assert not (tmp_path / 'run').exists()
    popen.assert_not_called()


@pytest.mark.parametrize('case', ['ready', 'absent', 'login', 'exhausted'])
def test_capability_is_cached_and_does_not_send_prompts(monkeypatch, case):
    monkeypatch.setattr(agy, '_CACHE', {})
    monkeypatch.setenv('PERSONAL_INSIGHT_AGY_BINARY', BINARY)
    outputs = [subprocess.CompletedProcess([], 0, 'agy 1.5.29', ''),
               subprocess.CompletedProcess([], 0, QUOTA, '')]
    if case == 'absent':
        outputs = [FileNotFoundError(BINARY)]
    elif case == 'login':
        outputs[-1] = subprocess.CompletedProcess([], 1, '', 'authentication required')
    elif case == 'exhausted':
        outputs[-1] = subprocess.CompletedProcess([], 0, QUOTA.replace('55%', '0%'), '')
    with patch.object(agy.subprocess, 'run', side_effect=outputs) as run:
        result = agy.capability('unused')
        assert result == agy.capability('a different root')
    assert [call.args[0] for call in run.call_args_list] == [[BINARY, '--version'], *([[BINARY, 'usage']] if case != 'absent' else [])]
    assert result['available'] == (case == 'ready')
    if case in ('ready', 'exhausted'):
        assert result['five_hour_remaining'] == (55 if case == 'ready' else 0)
        assert result['weekly_remaining'] == 72
    if case != 'ready':
        assert result['message']


@pytest.mark.parametrize('choice, module', [('sol61', backend.codex_backend), ('hydrogen', agy)])
def test_dispatcher_passes_original_configuration(tmp_path, choice, module):
    config = {**backend.config_for(choice), 'user_click': True}
    with patch.object(module, 'invoke', return_value=RESULT) as call:
        assert backend.invoke(PROMPT, SCHEMA, config, tmp_path, data=tmp_path) == RESULT
    call.assert_called_once_with(PROMPT, SCHEMA, config, tmp_path, data=tmp_path)
    assert call.call_args.args[2] is config


def test_defaults_and_explicit_settings(tmp_path, monkeypatch):
    monkeypatch.setattr('update_preset.UPDATE_PRESET', None)
    monkeypatch.delenv('PERSONAL_INSIGHT_MODEL_BACKEND', raising=False)
    assert {stage: routes.default(stage) for stage in routes.STAGES} == routes.DEFAULT
    monkeypatch.setenv('PERSONAL_INSIGHT_MODEL_BACKEND', 'agy')
    assert {stage: routes.default(stage) for stage in routes.STAGES} == {
        'screening': 'hydrogen_low', 'quick': 'hydrogen_low', 'focus': 'hydrogen', 'deep': 'hydrogen',
        'connections': 'hydrogen', 'cards': 'hydrogen_low', 'attach': 'hydrogen'}
    assert live.model_choice(tmp_path) == 'hydrogen'
    assert yds.stage_model(tmp_path, 'cards') == 'hydrogen_low'
    settings.path(tmp_path).parent.mkdir()
    settings.path(tmp_path).write_text(json.dumps({'sources': [], 'screening_model': 'luna',
                                                  'deep_model': 'luna56', 'cards_model': 'sol61'}))
    assert runtime.stage_config('screening', tmp_path)['provider'] == 'codex-cli'
    assert runtime.stage_config('quick', tmp_path)['effort'] == 'low'
    assert live.model_choice(tmp_path) == 'luna'  # 12-11: a stored luna56 reads as Luna 6
    assert yds.stage_model(tmp_path, 'cards') == 'sol61'


def test_legacy_runtime_dispatches_agy_before_creating_run(tmp_path, popen):
    cfg = routes.config('hydrogen_low', 'quick')
    assert runtime.invoke(PROMPT, SCHEMA, cfg, tmp_path / 'run') == RESULT
    assert execution(tmp_path / 'run')['requested'] == cfg


def test_attach_call_ledger_keeps_normalized_usage_and_origin(tmp_path, popen, monkeypatch):
    monkeypatch.setenv('PERSONAL_INSIGHT_MODEL_BACKEND', 'agy')
    answer, model = yds.default_call(tmp_path, 'refresh:attach:synthetic', 'attach', PROMPT, SCHEMA,
                                    model=yds.stage_model(tmp_path, 'attach'))
    assert answer == RESULT
    row, = (r for r in map(json.loads, (tmp_path / 'model-usage.jsonl').read_text().splitlines()) if r.get('meter_duplicate'))
    assert row['marker'] == 'AI_INTERPRETATION'
    assert row['step'] == 'attach' and row['status'] == 'RETURNED'
    assert row['model'] == model == 'gemini-4-hydrogen-medium'
    assert {k: row[k] for k in NORMALIZED} == NORMALIZED


def test_settings_checks_quota_while_state_never_checks_it(tmp_path, monkeypatch):
    from server import Store

    monkeypatch.setenv('PERSONAL_INSIGHT_MAIN', '1')
    monkeypatch.setenv('PERSONAL_INSIGHT_MODEL_BACKEND', 'agy')
    quota = {'available': True, 'five_hour_remaining': 55, 'weekly_remaining': 72, 'message': '', 'cli_binary': BINARY}
    store = Store(tmp_path)
    try:
        with patch.object(agy, 'capability', side_effect=AssertionError('state must not check quota')):
            store.snapshot()
            store.library_state('synthetic')
        with patch.object(agy, 'capability', return_value=quota), \
             patch.object(backend.codex_backend, 'capability', return_value={'available': False, 'auth': 'NOT_VERIFIED'}), \
             patch.object(backend.codex_backend, 'deep_capability', return_value={'available': False, 'can_invoke': False, 'state': 'UNAVAILABLE', 'message': '不可用', 'current_inference_verified': False}):
            saved = settings.save(tmp_path, {'action': 'model', 'cards_model': 'hydrogen', 'attach_model': 'hydrogen_low'})
        assert saved['settings']['gemini_quota'] == {key: value for key, value in quota.items() if key != 'cli_binary'}
        assert yds.stage_model(tmp_path, 'cards') == 'hydrogen'
        assert yds.stage_model(tmp_path, 'attach') == 'hydrogen_low'
    finally:
        store.close()


def test_expired_quota_returns_stale_while_one_probe_runs(monkeypatch, tmp_path):
    from threading import Event, Thread

    started, release = Event(), Event()
    stale, fresh = {'available': True}, {'available': False}
    monkeypatch.setattr(agy, '_CACHE', {BINARY: (-1000, stale)})
    monkeypatch.setattr(agy, 'binary_path', lambda: BINARY)

    def check(binary):
        started.set()
        assert release.wait(5)
        return fresh

    monkeypatch.setattr(agy, '_check', check)
    with patch.object(agy.cli_probe_cache.threading, 'Thread', side_effect=Thread) as spawn:
        try:
            assert agy.capability(tmp_path) == stale
            assert started.wait(5)
            assert agy.capability(tmp_path) == stale
            assert spawn.call_count == 1
        finally:
            release.set()
            with agy.cli_probe_cache._lock:
                pending = agy.cli_probe_cache._inflight.get((id(agy._CACHE), BINARY))
            if pending is not None:
                assert pending.wait(5)
    assert agy.capability(tmp_path) == fresh
