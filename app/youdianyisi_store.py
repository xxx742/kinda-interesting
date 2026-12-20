"""有点意思 v1 backend: paths, settings, atomic JSON writes, ledger spend, and a standalone Library item loader.

Everything lives under <root>/youdianyisi/ (spec docs/dec04/YOUDIANYISI_V1_SPEC.md). No model call happens here.
Dates follow the local system clock.
"""
import json, os, time, threading
from contextvars import ContextVar
from uuid import uuid4
from pathlib import Path
from datetime import datetime, timedelta

import reading_record_live as L

FOLDER = 'youdianyisi'
DEFAULT_SETTINGS = {'cards_enabled': True, 'attach_enabled': True, 'daily_token_cap': 150000}  # 12-10: 4422's own settings.json holds 300000 (user)
CAP_PREFIXES = ("",)  # all model-call sources in the shared ledger
POINT_STAGES = ('refresh:cards', 'refresh:attach', 'dutou:cards', 'dutou:attach')
_TOKEN_LOCK = threading.RLock()
_IN_METER = ContextVar("daily_token_meter_active", default=False)


class TokenCapReached(ValueError):
    error_class = "DAILY_TOKEN_CAP"

    def __init__(self):
        super().__init__("今日 Token 额度不足，未调用模型。")
safe_key = L.safe_key


def folder(root): return Path(root) / FOLDER
def path(root, *parts): return folder(root).joinpath(*parts)
def now(): return datetime.now().astimezone()
def today(): return now().strftime('%Y-%m-%d')
def stamp(): return now().isoformat(timespec='seconds')


def read_json(p, default=None):
    from storage.research import read
    return read(p, default, _read_json)


def _read_json(p, default):
    p = Path(p)
    if not p.is_file(): return default
    try: return json.loads(p.read_text())
    except ValueError: return default


def write_json(p, value):
    """Atomic: temporary file in the same folder, then replace."""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1))
    os.replace(tmp, p)
    from storage.research import sync_document
    sync_document(p)


def settings(root):
    saved = read_json(path(root, 'settings.json'), {}) or {}
    out = dict(DEFAULT_SETTINGS)
    for k, v in saved.items():
        if k in DEFAULT_SETTINGS and type(v) is type(DEFAULT_SETTINGS[k]): out[k] = v
    return out


def save_settings(root, **changes):
    s = settings(root)
    for k, v in changes.items():
        if k not in DEFAULT_SETTINGS: raise ValueError('未知设置：' + k)
        if type(v) is not type(DEFAULT_SETTINGS[k]) or (k == 'daily_token_cap' and v < 0): raise ValueError('设置值无效：' + k)
        s[k] = v
    write_json(path(root, 'settings.json'), s)
    return s


def _local_day(value):
    try:
        return datetime.fromisoformat(value).astimezone().date().isoformat()
    except (TypeError, ValueError):
        return None


def _usage_tokens(usage):
    return sum(usage.get(key, usage.get(alias)) or 0
               for key, alias in (('input_tokens', 'prompt_tokens'), ('output_tokens', 'completion_tokens')))


def _legacy_refresh_usage(root, day, prefixes, metered_runs):
    """Include same-day usage written before the refresh stages joined the shared ledger."""
    total = 0
    root = Path(root)
    gate = datetime.fromisoformat(day)
    oldest = (gate - timedelta(days=1)).strftime('%Y%m%d')
    newest = (gate + timedelta(days=1)).strftime('%Y%m%d')
    counted = set(metered_runs)
    if any(source.startswith(prefixes) for source in ('refresh:screening', 'refresh:quick', 'refresh:editorial', 'model')):
        for p in (root / 'workspace' / 'refresh').glob('*/receipt.json'):
            if not oldest <= p.parent.name[:8] <= newest:
                continue
            receipt = read_json(p, {}) or {}
            for call in receipt.get('model_calls', []):
                execution = call.get('execution') or {}
                at = execution.get('started_at') or receipt.get('started_at')
                source = usage_source(call.get('requested') or {})
                if call.get('kind') == 'editorial':
                    source = 'refresh:editorial'
                if call.get('run') in counted or _local_day(at) != day or not source.startswith(prefixes):
                    continue
                counted.add(call.get('run'))
                total += _usage_tokens(execution.get('usage') or {})
    focus = root / 'focus-brief' / 'usage-ledger.jsonl'
    if 'refresh:focus'.startswith(prefixes) and focus.is_file():
        for line in focus.read_text().splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if (not row.get('usage') or row.get('run') in counted or _local_day(row.get('at')) != day):
                continue
            counted.add(row.get('run'))
            total += _usage_tokens(row['usage'])
    return total


def today_spend(root, prefixes=CAP_PREFIXES, day=None):
    """Local-day charges, including unresolved reservations and recorded legacy refresh usage."""
    day = day or today()
    prefixes = tuple(prefixes)
    f = Path(root) / 'model-usage.jsonl'
    total = 0
    calls = {}
    metered_runs = set()
    for line in f.read_text().splitlines() if f.is_file() else ():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if row.get('budget_id') and row.get('run'):
            metered_runs.add(row['run'])
        if _local_day(row.get('at')) != day or not str(row.get('source', '')).startswith(prefixes):
            continue
        if row.get('meter_duplicate'):
            continue
        charge = 0 if row.get('cap_charge') is False else (
            (row['input_tokens'] if row.get('input_tokens') is not None else row.get('estimate') or 0)
            + (row.get('output_tokens') or 0))
        if row.get('budget_id'):
            calls[row['budget_id']] = charge
        else:
            total += charge
    return total + sum(calls.values()) + _legacy_refresh_usage(root, day, prefixes, metered_runs)


def over_cap(root, est, reserve=0, cap=None, prefixes=CAP_PREFIXES):
    """True when sending a call of estimated size `est` (plus a reserve for the step after it) would pass today's cap."""
    cap = settings(root)['daily_token_cap'] if cap is None else cap
    return today_spend(root, prefixes) + 1.15 * est + reserve > cap


def usage_source(config):
    method = config.get('method') or config.get('analysis_strategy') or 'model'
    return {'daily-brief-screen-v1': 'refresh:screening',
            'daily-brief-reader-v4': 'refresh:quick',
            'focus-brief-v1': 'refresh:focus'}.get(method, method)


def metered(root, source, prompt, schema, run, operation, *, model=None, estimate=None):
    """Reserve input plus headroom before dispatch. Replace the reservation with observed usage when available."""
    if root is None or _IN_METER.get():
        return operation()
    if estimate is None:
        estimate = max(len(prompt.encode('utf-8')) // 4, len(prompt) // 3) + len(json.dumps(schema)) // 4
    estimate = max(1, estimate)
    with _TOKEN_LOCK:
        if over_cap(root, estimate):
            raise TokenCapReached()
        from reading_record import ledger
        start = {'budget_id': uuid4().hex, 'at': stamp(), 'source': source, 'model': model, 'run': str(run)}
        Path(root).mkdir(parents=True, exist_ok=True)
        ledger(root, {**start, 'status': 'RESERVED', 'estimate': int(1.15 * estimate + .999)})
    active = _IN_METER.set(True)
    failure = None
    try:
        return operation()
    except Exception as ex:
        failure = ex
        raise
    finally:
        _IN_METER.reset(active)
        receipt = read_json(Path(run) / 'execution.json', {}) or {}
        usage = receipt.get('usage') or {}
        error = receipt.get('error_class') or getattr(failure, 'error_class', None)
        unsent = error in ('TRANSPORT_PRE_SEND', 'HTTP_401', 'HTTP_429') or (failure is not None and not receipt)
        with _TOKEN_LOCK:
            ledger(root, {**start, 'status': 'FAILED' if failure else 'RETURNED', 'estimate': estimate,
                          'input_tokens': usage.get('input_tokens', usage.get('prompt_tokens')),
                          'output_tokens': usage.get('output_tokens', usage.get('completion_tokens')),
                          'cap_charge': not unsent})


def load_item(root, key):
    """Standalone Library lookup for articles: imports/<system>/<id>*.json. Episodes come back without _transcript_status, so
    build_input refuses them; callers inside the server pass their own loader (Store.view_items) for those."""
    sys_, _, iid = key.partition(':')
    best = None
    for sub in ('wechat', 'rss', 'podcast'):
        for p in sorted((Path(root) / 'imports' / sub).glob(iid + '*.json')):
            try: v = json.loads(p.read_text())
            except ValueError: continue
            if (v.get('source') or {}).get('system') != sys_ or v.get('id') != iid: continue
            v['_key'] = key
            if best is None or (v['source'].get('captured_at') or '') > (best['source'].get('captured_at') or ''): best = v
    if best is None: raise ValueError('读不到这份内容：' + key)
    return best


def stage_model(root, stage):
    from model_routes import stored_model
    from reader_settings import load
    return stored_model(load(root), stage, root=root)


def default_call(root, source, step, prompt, schema, model=None, *, effort=None):
    from model_routes import default
    if model is None and source in POINT_STAGES:
        raise ValueError('还没有可用的模型，请先在设置里配置此环节的模型。')
    options = {} if effort is None else {'effort': effort}
    return L.call(root, source, step, prompt, schema, model=model or default('deep', 'sol61'), **options)
