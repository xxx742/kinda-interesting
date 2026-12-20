"""Model and stage availability: which route exists, whether it may run here, and what this machine proves.

A cell is VERIFIED only when this data root holds a successful record of that exact model on that stage's current
contract. A route that exists in code and is authorized, but has never run here, is IMPLEMENTED_UNVERIFIED. Nothing is
inferred from a model's name being selectable. No check here calls a model.
"""
import glob, json, os
from pathlib import Path

from agy_backend import MODELS as AGY_MODELS
from model_backend import config_for
import api_channel

MODELS = ('deepseek', 'api', 'luna56', 'luna', 'sol61', *AGY_MODELS)
STAGES = ('screening', 'quick', 'focus', 'deep', 'connections', 'cards', 'attach')
LABEL = {'api': 'API 模型', 'deepseek': 'DeepSeek Flash High', 'luna56': 'Luna 6', 'luna': 'Luna 6', 'sol61': 'Sol 6.2',
         'hydrogen': 'Gemini 4 Hydrogen', 'hydrogen_low': 'Gemini 4 Hydrogen · 快'}
MODEL_ID = {'deepseek': 'deepseek-flash', 'luna56': 'gpt-5.6-luna', 'luna': 'gpt-6-luna', 'sol61': 'gpt-6.2-sol', **AGY_MODELS}
# The contract each stage runs today; evidence on an older contract is reported, never counted as verification.
CONTRACT = {'screening': ('daily-brief-screen-v1',), 'quick': ('daily-brief-reader-v4',), 'focus': ('focus-brief-v1',), 'deep': ('shared-intelligence-v2', 'reading-record-v3.5', 'podcast-v5', 'book-chapter-v1'),
            'cards': ('youdianyisi-cards-v1',), 'attach': ('12-11-subject-people',),
            'skeleton': ('book-skeleton-v1',), 'connections': ('connection-comparison', 'connection-semantic-v1.2')}
OLDER = {'quick': ('daily-brief-reader-v1', 'daily-brief-reader-v2', 'daily-brief-reader-v3', 'daily-brief-quick-v1'),
         'deep': ('shared-intelligence-v1', 'deep-reader-v2', 'argument-v1', 'argument-v2', 'reading-mechanism-v1', 'editorial-deep-v1', 'e227-editorial-transfer-v1')}
STATUS = ('VERIFIED', 'IMPLEMENTED_UNVERIFIED', 'MISSING_ADAPTER', 'MISSING_AUTHORIZATION', 'UNSUPPORTED', 'DISABLED_HERE')
# PERSONAL_INSIGHT_GPT_ONLY=1 makes the GPT/Codex models the defaults (DeepSeek is unreachable on the user's current
# network). DeepSeek stays available and selectable: not used by default, never switched off (user decision 2026-11-06).
GPT_ONLY = os.environ.get('PERSONAL_INSIGHT_GPT_ONLY') == '1'
DEFAULT = {'screening': 'luna', 'quick': 'luna', 'focus': 'luna', 'deep': 'sol61', 'connections': 'sol61'} if GPT_ONLY else \
          {'screening': 'deepseek', 'quick': 'deepseek', 'focus': 'luna56', 'deep': 'luna56', 'connections': 'sol61'}
DEFAULT.update(cards='sol61', attach='sol61')
AGY_DEFAULT = dict.fromkeys(STAGES, 'hydrogen')
AGY_DEFAULT.update(screening='hydrogen_low', quick='hydrogen_low', cards='hydrogen_low')


def canon(choice):
    """A stored choice as Settings and every call read it: Luna 5.6 is retired from the selectors, so a saved `luna56` means Luna 6.
    Old records keep their own Luna 5.6 label; nothing stored is rewritten."""
    return 'luna' if choice == 'luna56' else choice


def stored_model(stored, stage, fallback=None, root=None, agent_test=False, *, cli_ready=None):
    """The model a stage uses: the saved Settings choice (luna56 read as luna), else the default."""
    return canon((stored or {}).get(stage + '_model') or default(stage, fallback, root=root, agent_test=agent_test, cli_ready=cli_ready))


def _has_deepseek_key(root=None, agent_test=False):
    if root is not None:
        import reader_settings as rs
        if rs.deepseek_key_status(root, agent_test=agent_test)['set']:
            return True
    key = os.environ.get('DEEPSEEK_API_KEY', '')
    return bool(key and key == key.strip() and not any(c.isspace() for c in key))


def _has_api_model(root, stage, agent_test=False):
    if root is None or stage not in api_channel.STAGES:
        return False
    import reader_settings as rs
    settings = rs.model_settings(root, agent_test).get('api_model') or {}
    try:
        normalized = api_channel.normalize(settings)
    except ValueError:
        return False
    return bool(normalized and settings.get('base_url') == normalized['base_url']
                and api_channel.key_status(root, agent_test)['set'])


def default(stage, codex_default=None, root=None, agent_test=False, *, cli_ready=None):
    if os.environ.get('PERSONAL_INSIGHT_MODEL_BACKEND') == 'agy':
        return AGY_DEFAULT[stage]
    focus = os.environ.get('PERSONAL_INSIGHT_FOCUS_MODEL') if stage == 'focus' else None
    if focus in MODELS:
        return focus
    if codex_default or GPT_ONLY or root is None:
        return codex_default or DEFAULT[stage]

    from codex_backend import DEEP_MODELS, deep_capability
    from agy_backend import capability

    def ready(choice):
        if choice == 'deepseek':
            return _has_deepseek_key(root, agent_test=agent_test)
        if choice == 'api':
            return _has_api_model(root, stage, agent_test=agent_test)
        if choice in AGY_MODELS:
            return cli_ready['hydrogen'] if cli_ready is not None else capability(root)['available']
        if cli_ready is not None:
            return cli_ready[choice]
        return deep_capability(root, DEEP_MODELS[choice])['can_invoke']

    codex_choice = 'luna' if stage in ('screening', 'quick', 'focus', 'deep') else 'sol61'
    return next((choice for choice in ('deepseek', 'api', codex_choice, 'sol61' if codex_choice == 'luna' else 'luna',
                                        AGY_DEFAULT[stage]) if ready(choice)), None)


def label_for(config):
    """The reader-facing name of the model a config actually calls; never a fixed provider name."""
    if (config or {}).get('provider') == 'api':
        return api_channel.label(config)
    model = (config or {}).get('model')
    return next((LABEL[k] for k, v in MODEL_ID.items() if v == model), model or '未知模型')
COST = {'api': api_channel.COST, 'deepseek': 'DeepSeek API，按 Token 计费（应用 API key）', 'luna56': '本机 Codex，使用 Codex / ChatGPT 额度',
        'luna': '本机 Codex，使用 Codex / ChatGPT 额度', 'sol61': '本机 Codex，使用 Codex / ChatGPT 额度',
        **dict.fromkeys(AGY_MODELS, '本机 Antigravity，使用 Google AI Pro 额度')}


def config(model, stage, root=None):
    """The provider config a stage sends for a model. DeepSeek keeps its existing stage configs."""
    if model not in MODELS or stage not in STAGES: raise ValueError('Unknown model or stage; no fallback')
    if model == 'api':
        if stage not in api_channel.STAGES: raise ValueError('此环节尚不支持 API 模型。')
        from reader_settings import load
        settings = (load(root).get('api_model') or {}) if root is not None else {}
        direct = config('deepseek', stage)
        return {**direct, 'provider': 'api', 'model': settings.get('model') or '',
                'service': settings.get('service'), 'api_config_id': api_channel.identity(settings)}
    if model == 'deepseek':
        import insight_runtime as ir
        if stage == 'screening': return ir.screen_config()
        if stage == 'quick': return ir.reader_config()
        if stage in ('cards', 'attach'):
            return {'provider': 'deepseek', 'model': MODEL_ID[model], 'effort': 'medium',
                    'thinking': 'enabled', 'max_output_tokens': 16000}
        return {'provider': 'deepseek', 'model': 'deepseek-flash', 'effort': 'high'}  # deep, connections, focus
    c = config_for(model)
    if stage == 'screening': c = {**c, 'method': 'daily-brief-screen-v1'}
    if stage == 'quick': c = {**c, 'method': 'daily-brief-reader-v4'}
    return c


def _production_record(row):
    if not isinstance(row, dict):
        return False
    for part in (row, row.get('origin'), row.get('execution')):
        if isinstance(part, dict):
            if any(part.get(flag) for flag in ('test_fixture', 'fixture', 'agent_test')):
                return False
            if any(str(part.get(field, '')).upper().replace('-', '_') in ('TEST', 'TEST_ONLY', 'FIXTURE', 'AGENT_TEST', 'AGENT_TEST_WRITE', 'DETERMINISTIC_FIXTURE')
                   for field in ('origin', 'kind', 'marker', 'actor', 'model')):
                return False
    return True


def evidence(root):
    """Successful runs on this data root, by (model id, contract). Fixture records are excluded."""
    from storage import research
    from youdianyisi_store import read_json

    root = Path(root); seen = {}
    def add(model, contract, where):
        if model and contract: seen.setdefault((model, contract), []).append(where)
    for stage in ('cards', 'attach'):
        pattern = f'youdianyisi/{stage}/*.json'
        paths = research.documents(root, pattern)
        for path in root.glob(pattern) if paths is None else paths:
            if path.is_symlink() or 'agent-test' in path.name.lower() or 'fixture' in path.name.lower():
                continue
            row = read_json(path)
            if (not _production_record(row) or row.get('marker') != 'AI_INTERPRETATION'
                    or row.get('model_choice') == 'api'):
                continue
            model = row.get('model_id') or row.get('model')
            if stage == 'cards':
                if row.get('origin') != 'GENERATED':
                    continue
                contract = row.get('contract', CONTRACT['cards'][0])
                # Legacy cards stored Gemini and DeepSeek choice IDs. The old Sol/Luna choice IDs are ambiguous.
                model = {**AGY_MODELS, 'deepseek': MODEL_ID['deepseek']}.get(model, model)
            else:
                if (row.get('result') or {}).get('status') != 'DONE':
                    continue
                contract = row.get('rule')
            add(row.get('api_config_id') or model, contract, path.name)
    for p in glob.glob(str(root / 'insight-results' / '**' / '*.json'), recursive=True):
        try: r = json.loads(Path(p).read_text())
        except (OSError, ValueError): continue
        if Path(p).is_symlink() or not _production_record(r) or r.get('status') != 'SUCCESS': continue
        if r.get('provider') == 'api':
            requested = (r.get('execution') or {}).get('requested') or {}
            add(requested.get('api_config_id'), r.get('method_version'), Path(p).name)
        else:
            add(r.get('model') or (r.get('config') or {}).get('model'), r.get('method_version') or r.get('schema_version'), Path(p).name)
    from storage_cleanup import iter_run_entries, read_run_file
    for name, run_path, _archived in iter_run_entries(root / 'connection-semantic'):
        try:
            raw = read_run_file(run_path, 'execution.json')
            if not raw: continue
            r = json.loads(raw.decode('utf-8'))
        except (OSError, ValueError): continue
        if _production_record(r) and r.get('status') == 'RETURNED': add((r.get('requested') or {}).get('model'), 'connection-comparison', name)
    for p in glob.glob(str(root / 'focus-brief' / 'selections' / '*.json')):
        try: r = json.loads(Path(p).read_text())
        except (OSError, ValueError): continue
        if not _production_record(r): continue
        o = r.get('origin') or {}
        if o.get('kind') == 'MODEL_RUN' and o.get('model') in MODEL_ID: add(MODEL_ID[o['model']], r.get('schema_version'), Path(p).name)
        if o.get('kind') == 'MODEL_RUN' and o.get('model') == 'api':
            add(o.get('api_config_id'), r.get('schema_version'), Path(p).name)
    for p in (root / 'books' / 'skeletons').glob('*/*.json'):
        try: r = json.loads(p.read_text())
        except (OSError, ValueError): continue
        if Path(p).is_symlink() or not _production_record(r) or r.get('status') != 'SUCCESS': continue
        cfg = r.get('config') or {}
        mid = cfg.get('api_config_id') if cfg.get('provider') == 'api' else cfg.get('model')
        add(mid, r.get('schema_version'), p.name)
    ledger = root / 'model-usage.jsonl'
    if ledger.is_file():
        with ledger.open() as rows:
            for line in rows:
                try: row = json.loads(line)
                except ValueError: continue
                if _production_record(row) and row.get('status') == 'RETURNED':
                    stage = str(row.get('source', '')).partition(':')[2]
                    if (stage, row.get('step')) in (('cards','points'), ('attach','attach')):
                        add(row.get('api_config_id'), row.get('contract'), row.get('at'))
                    if stage == 'deep' and row.get('contract'):
                        mid = row.get('api_config_id') if row.get('provider') == 'api' else row.get('model')
                        add(mid, row['contract'], row.get('at'))
    return seen


def authorization(root, only=MODELS, agent_test=False):
    """Whether each model may be invoked here, from the same checks that gate a real call."""
    import codex_backend as cb, reader_settings as rs
    out = {}
    if 'api' in only:
        settings = rs.model_settings(root, agent_test).get('api_model') or {}
        try: normalized = api_channel.normalize(settings)
        except ValueError: normalized = None
        ok = bool(normalized and settings.get('base_url') == normalized['base_url']
                  and api_channel.key_status(root, agent_test)['set'])
        out['api'] = {'ok': ok, 'message': '应用 API Key 已配置' if ok else '请填写 API 服务、地址、模型名和 Key。'}
    if 'deepseek' in only:
        ds = next((m for m in rs.models(root) if m['id'] == 'deepseek'), {})
        ok = _has_deepseek_key(root, agent_test=True) if agent_test else bool(ds.get('secret_present'))
        out['deepseek'] = {'ok': ok, 'message': '应用 API key 已配置' if ok else '未配置 DeepSeek API key'}
    for choice in only:
        if choice in cb.DEEP_MODELS:
            access = cb.deep_capability(root, cb.DEEP_MODELS[choice])
            out[choice] = {'ok': bool(access.get('can_invoke', access.get('available'))), 'message': access.get('message') or access.get('status', '')}
        elif choice in AGY_MODELS:
            from agy_backend import capability
            access = capability(root)
            out[choice] = {'ok': access['available'], 'message': access['message']}
    return out


def cell(model, stage, auth, seen, api_settings=None):
    route = 'deep' if stage == 'skeleton' else stage
    if model == 'api' and route not in api_channel.STAGES:
        return {'model':model,'stage':stage,'runs':0,'older_contracts':[],'cost':COST[model],
                'status':'UNSUPPORTED','reason':'此环节尚不支持 API 模型。'}
    mid = api_channel.identity(api_settings or {}) if model == 'api' else MODEL_ID[model]
    contracts = CONTRACT.get(stage, ())
    runs = [w for c in contracts for w in seen.get((mid, c), [])]
    older = [c for c in OLDER.get(stage, ()) if seen.get((mid, c))]
    base = {'model': model, 'stage': stage, 'runs': len(runs), 'older_contracts': older, 'cost': COST[model]}
    # An environment that has switched a provider off says so first; whether a route exists elsewhere is secondary.
    if auth[model].get('disabled'): return {**base, 'status': 'DISABLED_HERE', 'reason': auth[model]['message']}
    if not auth[model]['ok']: return {**base, 'status': 'MISSING_AUTHORIZATION', 'reason': auth[model]['message']}
    if runs: return {**base, 'status': 'VERIFIED', 'reason': f'本机有 {len(runs)} 次成功记录（当前契约）'}
    why = '路由已接通、已授权，本机尚无当前契约的成功记录；需要一次你批准的真实调用来验证'
    if older: why += '（旧契约有成功记录：' + '、'.join(older) + '）'
    return {**base, 'status': 'IMPLEMENTED_UNVERIFIED', 'reason': why}


def matrix(root, agent_test=False):
    from reader_settings import model_settings
    from codex_backend import app_cli_installed
    settings = model_settings(root, agent_test).get('api_model') or {}
    auth, seen = authorization(root, agent_test=agent_test), evidence(root)
    candidates = ('luna', 'sol61', 'deepseek', 'api') if app_cli_installed() else ('deepseek', 'api')
    candidates += ('hydrogen', 'hydrogen_low')
    visible = tuple(m for m in candidates if auth.get(m, {}).get('ok'))
    diagnostic_stages = (*STAGES, 'skeleton')
    return {'stages': list(diagnostic_stages), 'models': [{'id': m, 'label': api_channel.label(settings) if m == 'api' else LABEL[m]} for m in visible],
            'cells': [cell(m, s, auth, seen, settings) for m in visible for s in diagnostic_stages], 'authorization': auth}


def selectable(root, stage, model, agent_test=False):
    """A stage may use a model whose route is authorized (verified or not). Unauthorized or missing routes are refused."""
    from reader_settings import model_settings
    settings = model_settings(root, agent_test).get('api_model') if model == 'api' else None
    c = cell(model, stage, authorization(root, only=(model,), agent_test=agent_test), evidence(root), settings)
    if model == 'api' and c['status'] in ('UNSUPPORTED', 'MISSING_AUTHORIZATION'):
        raise ValueError(c['reason'])
    if model in AGY_MODELS and c['status'] == 'MISSING_AUTHORIZATION':
        raise ValueError(c['reason'])
    if c['status'] not in ('VERIFIED', 'IMPLEMENTED_UNVERIFIED'): raise ValueError(f"{LABEL[model]} 不能用于 {stage}：{c['reason']}")
    return c
