"""One text-only Antigravity inference using the CLI's existing Google login."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import cli_probe_cache

from codex_backend import now, sha

MODELS = {'hydrogen': 'gemini-4-hydrogen-medium', 'hydrogen_low': 'gemini-4-hydrogen-low'}
ENV_KEYS = {'HOME', 'USER', 'LOGNAME', 'PATH', 'TMPDIR', 'LANG', 'LC_ALL', 'SHELL', 'SSL_CERT_FILE', 'SSL_CERT_DIR'}
TIMEOUT = 600
AGENT = """---
name: pi
description: Returns exactly the JSON object the user asks for. No tools.
tools: []
mainAgent: true
subagent: false
---
You are a text-processing function. Read the user's request and reply with only the requested JSON object. Never use tools.
"""
def drop_extra_fields(value, schema, path='$'):
    """Remove, in place, object keys a schema forbids (additionalProperties false). Returns the removed paths. Values are never changed or invented."""
    out = []
    if not isinstance(schema, dict): return out
    if isinstance(value, dict):
        props = schema.get('properties') or {}
        if schema.get('additionalProperties') is False and props:
            for k in [k for k in value if k not in props]:
                del value[k]; out.append(f'{path}.{k}')
        for k, v in value.items():
            if k in props: out += drop_extra_fields(v, props[k], f'{path}.{k}')
    elif isinstance(value, list) and isinstance(schema.get('items'), dict):
        for i, v in enumerate(value): out += drop_extra_fields(v, schema['items'], f'{path}[{i}]')
    return out


FENCE = re.compile(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```', re.I | re.S)
_QUOTA = {'Five Hour Limit Remaining': 'five_hour_remaining', 'Weekly Limit Remaining': 'weekly_remaining'}
_CACHE = {}
_MODELS_CACHE = {}


def environment():
    return {key: value for key, value in os.environ.items() if key in ENV_KEYS}


def binary_path():
    return os.environ.get('PERSONAL_INSIGHT_AGY_BINARY') or shutil.which('agy') or str(Path.home() / '.local/bin/agy')


def _check(binary):
    base = {'available': False, 'five_hour_remaining': None, 'weekly_remaining': None, 'cli_binary': binary}
    options = dict(capture_output=True, text=True, env=environment(), timeout=4)
    try:
        version = subprocess.run([binary, '--version'], **options)
        if version.returncode or not version.stdout.strip():
            return {**base, 'status': 'LOCAL_CHECK_FAILED', 'message': '无法检查 Antigravity。'}
        base['cli_version'] = version.stdout.strip()
        usage = subprocess.run([binary, 'usage'], **options)
    except FileNotFoundError:
        return {**base, 'status': 'CLI_NOT_INSTALLED', 'message': '未安装 Antigravity。'}
    except (OSError, subprocess.TimeoutExpired):
        return {**base, 'status': 'LOCAL_CHECK_FAILED', 'message': '无法读取 Gemini 额度。'}
    for line in usage.stdout.splitlines():
        fields = [part.strip() for part in line.split('\t')]
        if len(fields) >= 3 and fields[0] == 'Gemini Models' and fields[1] in _QUOTA:
            percent = re.fullmatch(r'(100|[0-9]{1,2})%', fields[2])
            if percent:
                base[_QUOTA[fields[1]]] = int(percent[1])
    remaining = [base[key] for key in _QUOTA.values()]
    if 0 in remaining:
        return {**base, 'status': 'QUOTA_EXHAUSTED', 'message': 'Gemini 额度已用完。'}
    if usage.returncode == 0 and None not in remaining:
        return {**base, 'available': True, 'status': 'CONFIGURED_NOT_INFERENCE_VERIFIED', 'message': ''}
    if re.search(r'login|log in|sign.in|authenticat|not logged', usage.stdout + usage.stderr, re.I):
        return {**base, 'status': 'LOGIN_REQUIRED', 'message': '请先登录 Antigravity。'}
    return {**base, 'status': 'LOCAL_CHECK_FAILED', 'message': '无法读取 Gemini 额度。'}


def capability(root):
    """The CLI login and quota are shared across workspace roots."""
    binary = binary_path()
    return dict(cli_probe_cache.get(_CACHE, binary, lambda: _check(binary)))


def _list_models(binary):
    fallback = [{'id': 'hydrogen', 'slug': MODELS['hydrogen'], 'label': 'Gemini 4', 'confirmed': False}]
    try:
        out = subprocess.run([binary, 'models'], capture_output=True, text=True, env=environment(), timeout=4)
        if out.returncode != 0:
            return {'models': fallback, 'unconfirmed': True, 'source': 'builtin_fallback'}
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return {'models': fallback, 'unconfirmed': True, 'source': 'builtin_fallback'}
    found = []
    seen = set()
    for line in out.stdout.splitlines():
        parts = [p.strip() for p in line.split('\t') if p.strip()]
        if not parts:
            continue
        slug = parts[0]
        if not slug or ' ' in slug or slug in seen:
            continue
        seen.add(slug)
        display = parts[1] if len(parts) > 1 else slug
        choice_id = 'hydrogen' if slug in MODELS.values() or slug.startswith('gemini-4-hydrogen') else slug
        found.append({'id': choice_id, 'slug': slug, 'label': display, 'confirmed': True})
    if found:
        return {'models': found, 'unconfirmed': False, 'source': 'agy_cli'}
    return {'models': fallback, 'unconfirmed': True, 'source': 'builtin_fallback'}


def available_models(binary=None):
    """Read-only discovery of Antigravity models via `agy models`; falls back to built-in names marked unconfirmed."""
    bin_path = binary or binary_path()
    result = cli_probe_cache.get(_MODELS_CACHE, bin_path, lambda: _list_models(bin_path))
    return {**result, 'models': [dict(m) for m in result['models']]}


def _events(stdout):
    terminal = []
    tool_observed = False
    for line in stdout.splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        kind = event.get('event')
        if kind == 'result':
            result = event['result']
            if not isinstance(result, dict):
                raise ValueError('Malformed Antigravity result')
            terminal.append(result)
        elif kind == 'step_update':
            step = event['step_update']
            tool_observed |= (
                step.get('step_type') in ('tool', 'tool_call', 'tool_result', 'subagent')
                or any(step.get(key) is not None for key in ('tool_name', 'tool_info', 'subagent_info'))
            )
        elif kind != 'init':
            raise ValueError('Unexpected Antigravity event')
    if len(terminal) != 1 and not tool_observed:
        raise ValueError('Expected one Antigravity result')
    return (terminal[0] if len(terminal) == 1 else {}), tool_observed


def invoke(prompt, schema, config, run, image_parts=None, alias_map=None, data=None):
    from candidate_provider import PRE_SEND, ProviderError
    from source_locations import validate_wire

    model = config.get('model')
    effort = config.get('effort')
    if config.get('provider') != 'agy-cli' or model not in MODELS.values() or effort != model.rsplit('-', 1)[1]:
        raise ValueError('Gemini 模型设置无效。')
    if image_parts:
        raise ValueError('Gemini 当前仅支持文字材料。')
    if len(prompt.encode()) > 600000:
        raise ValueError('材料太长，未调用 Gemini。')
    access = capability(data)
    if not access['available']:
        raise ValueError(access['message'])
    binary = access['cli_binary']
    run = Path(run).resolve()
    run.mkdir(parents=True, exist_ok=False, mode=0o700)

    def save(name, value):
        (run / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')

    (run / 'prompt.txt').write_text(prompt, encoding='utf-8')
    save('schema.json', schema)
    request = {'provider': 'agy-cli', 'model': model, 'effort': effort, 'prompt': prompt, 'schema': schema}
    save('request.json', request)
    if alias_map:
        save('source-alias-map.json', alias_map)
    receipt = {
        'requested': config, 'cli_binary': binary, 'cli_version': access.get('cli_version'),
        'status': 'IN_FLIGHT', 'started_at': now(), 'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(),
        'schema_sha256': sha(schema), 'request_sha256': sha(request), 'usage': None, 'provider_usage': None,
        'returned_model': None, 'returned_effort': None, 'effective_model': 'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS',
        'billing': 'Existing Google AI Pro allowance; cash cost unknown', 'cli_warnings': [],
        'authentication': 'Google login owned by Antigravity CLI', 'no_fallback': True,
    }
    save('execution.json', receipt)
    content = prompt + '\n\n只输出一个符合该 Schema 的 JSON 对象，不要任何其他文字。\nJSON Schema:\n' + json.dumps(schema, ensure_ascii=False)
    message = json.dumps({'event': 'user', 'message': {'content': content}}, ensure_ascii=False) + '\n'
    try:
        with tempfile.TemporaryDirectory(prefix='personal-insight-agy-') as work:
            agent = Path(work) / '.agents/agents/pi/agent.md'
            agent.parent.mkdir(parents=True)
            agent.write_text(AGENT, encoding='utf-8')
            args = [binary, '--agent', 'pi', '--sandbox', '--disable-slash-commands', '--model', model,
                    '--effort', effort, '--print-timeout', f'{TIMEOUT}s',
                    '--output-format', 'stream-json', '--input-format', 'stream-json']
            save('command.json', args)
            try:
                process = subprocess.Popen(args, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                           stderr=subprocess.PIPE, encoding='utf-8', errors='replace',
                                           env=environment(), start_new_session=True)
            except OSError as ex:
                receipt.update(error_class=PRE_SEND, process_error=str(ex))
                raise ProviderError('无法启动 Antigravity，未发送请求。', PRE_SEND) from None
            try:
                stdout, stderr = process.communicate(message, timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                stdout, stderr = process.communicate()
                receipt['error_class'] = 'TIMEOUT_AFTER_SEND'
            (run / 'stdout.jsonl').write_text(stdout, encoding='utf-8')
            (run / 'stderr.txt').write_text(stderr, encoding='utf-8')
            receipt['exit_code'] = process.returncode
            if receipt.get('error_class') == 'TIMEOUT_AFTER_SEND':
                raise ProviderError('Gemini 等待超时。', 'TIMEOUT_AFTER_SEND')
            try:
                terminal, tool_observed = _events(stdout)
            except (ValueError, KeyError, TypeError, AttributeError) as ex:
                receipt['validation_error'] = str(ex)
                raise ValueError('Gemini 返回不完整。') from None
            receipt['tool_execution_observed'] = tool_observed
            usage = terminal.get('usage')
            if isinstance(usage, dict):
                receipt['provider_usage'] = usage
                receipt['usage'] = {
                    'input_tokens': usage.get('input_tokens'), 'cached_input_tokens': usage.get('cache_read_tokens'),
                    'output_tokens': usage.get('output_tokens'), 'reasoning_output_tokens': usage.get('thinking_tokens'),
                }
            raw = terminal.get('response')
            if isinstance(raw, str):
                (run / 'output.txt').write_text(raw, encoding='utf-8')
            if tool_observed:
                raise ValueError('Gemini 尝试使用工具，结果未采用。')
            if process.returncode or terminal.get('status') != 'SUCCESS' or not isinstance(raw, str):
                raise RuntimeError('Gemini 调用未完成。')
            try:
                fenced = FENCE.fullmatch(raw.strip())
                result = json.loads(fenced[1] if fenced else raw)
                save('response.json', result)
                dropped = drop_extra_fields(result, schema)
                if dropped: receipt['dropped_extra_fields'] = dropped  # 12-19: a stray key the schema forbids is removed and recorded, not a reason to throw the whole result away
                validate_wire(result, schema)
            except ValueError as ex:
                receipt['validation_error'] = str(ex)
                raise ValueError('Gemini 返回格式不符，结果未采用。') from None
            receipt['status'] = 'RETURNED'
            return result
    except Exception as ex:
        receipt.update(status='FAILED', diagnostic=str(ex))
        raise
    finally:
        receipt['finished_at'] = now()
        save('execution.json', receipt)
