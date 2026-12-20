"""One local ChatGPT-authenticated inference, no API credentials or fallback."""
import datetime, hashlib, json, os, shutil, signal, subprocess, tempfile
from pathlib import Path
from paths import REPO_ROOT
import cli_probe_cache

_CLI_CACHE = {}

MODEL='gpt-5.6-luna'
EFFORT='medium'
# App-scoped route: preserve the existing CLI for Luna 5.6, Focus and Connections.
DEEP_CLI='/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex'
LABELS={'gpt-5.6-luna':'Luna 6','gpt-6-luna':'Luna 6','gpt-6.1-sol':'Sol 6.2','gpt-6.2-sol':'Sol 6.2'}

def available_models(catalog_path=None):
    """Read-only discovery of Codex models from the local models_cache.json; falls back to built-in names marked unconfirmed."""
    catalog=Path(catalog_path) if catalog_path else Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'models_cache.json'
    raw=[]
    try:
        if catalog.is_file() and not catalog.is_symlink():
            raw=json.loads(catalog.read_text()).get('models',[])
    except (OSError,ValueError,AttributeError):
        raw=[]
    slug_to_id={slug:key for key,slug in DEEP_MODELS.items() if key!='luna56'}
    found=[]
    seen=set()
    for entry in (raw if isinstance(raw,list) else []):
        slug=entry.get('slug') if isinstance(entry,dict) else None
        if not slug or slug in seen:continue
        seen.add(slug)
        choice_id=slug_to_id.get(slug)
        if choice_id:
            found.append({'id':choice_id,'slug':slug,'label':LABELS.get(slug) or entry.get('display_name') or slug,'confirmed':True})
    if found:
        return {'models':found,'unconfirmed':False,'source':'codex_catalog'}
    return {'models':[{'id':'luna','slug':DEEP_MODELS['luna'],'label':'Luna 6','confirmed':False},
                      {'id':'sol61','slug':DEEP_MODELS['sol61'],'label':'Sol 6.2','confirmed':False}],
            'unconfirmed':True,'source':'builtin_fallback'}

def app_cli_installed():
    if source_release():
        return bool(release_binary())
    return Path(DEEP_CLI).is_file() and os.access(DEEP_CLI, os.X_OK)

def source_release():
    return (REPO_ROOT / 'scripts/RELEASE_MANIFEST.txt').is_file()

def release_binary():
    """Release builds: the user's own ChatGPT app ships a current Codex that knows today's models; a standalone Codex
    on PATH can be far older (seen 12-18: 0.146 rejects them). Prefer the app's, else the one on PATH."""
    if Path(DEEP_CLI).is_file() and os.access(DEEP_CLI, os.X_OK):
        return DEEP_CLI
    return shutil.which('codex')

def default_binary():
    return release_binary() if source_release() else shutil.which('codex')

def deep_binary(model):
    if source_release():
        return release_binary()
    if model == MODEL:
        return shutil.which('codex')
    return os.environ.get('PERSONAL_INSIGHT_DEEP_CODEX_BINARY') or (DEEP_CLI if Path(DEEP_CLI).is_file() else shutil.which('codex'))

# Additional choices are authorized only for explicitly initiated Deep Reader v2.
MANUAL_STRATEGIES=('deep-reader-v2','shared-intelligence-v1','shared-intelligence-v2','connection-comparison','daily-brief-screen-v1','daily-brief-reader-v4','book-skeleton-v1')
DEEP_MODELS={'luna56': MODEL, 'luna': 'gpt-6-luna', 'sol61': 'gpt-6.2-sol'}  # 12-11 (user): the Sol choice moved from 6.1 to 6.2, medium; key kept so saved settings stay valid

def deep_config(choice):
    if choice not in DEEP_MODELS:raise ValueError('Unknown Deep Dive model; no fallback')
    return {'provider':'codex-cli','model':DEEP_MODELS[choice],'effort':EFFORT}
DISABLED=['shell_tool','unified_exec','shell_snapshot','multi_agent','multi_agent_v2','apps','plugins','hooks','computer_use','browser_use','browser_use_external','image_generation','in_app_browser','workspace_dependencies','code_mode_host','skill_search','tool_suggest','goals']

def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(v):return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def environment():
    # No app/API credential is inherited; the CLI alone owns its login store.
    allowed={'HOME','USER','LOGNAME','PATH','TMPDIR','LANG','LC_ALL','SHELL','CODEX_HOME','SSL_CERT_FILE','SSL_CERT_DIR'}
    return {k:v for k,v in os.environ.items() if k in allowed}

def _probe(binary):
    options = dict(capture_output=True, text=True, env=environment(), timeout=8)
    try:
        version = subprocess.run([binary, '--version'], **options)
        auth = subprocess.run([binary, 'login', 'status'], **options)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return version.stdout.strip(), auth.returncode == 0 and 'Logged in using ChatGPT' in auth.stdout + auth.stderr


def cli_status(binary):
    try:
        mtime = Path(binary).stat().st_mtime_ns
    except OSError:
        return None
    return cli_probe_cache.get(_CLI_CACHE, (binary, mtime, os.environ.get('CODEX_HOME')), lambda: _probe(binary))


def capability(root, model=MODEL, binary=None, manual=False):
    binary=binary or default_binary()
    out={'available':False,'model':model,'effort':EFFORT,'auth':'NOT_VERIFIED','status':'NOT_VERIFIED','cli_binary':binary}
    if not binary:return {**out,'status':'CLI_NOT_INSTALLED'}
    try:
        probe=cli_status(binary)
        if probe is None:return {**out,'status':'LOCAL_CHECK_FAILED'}
        cli_version,signed=probe
        if model != MODEL:
            # Catalog support is a preflight, never proof of successful inference.
            catalog=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex')))/'models_cache.json'
            try:models=json.loads(catalog.read_text()).get('models',[]) if catalog.is_file() else []
            except (OSError,ValueError,AttributeError):models=[]
            supported=any(m.get('slug')==model and any(e.get('effort')==EFFORT for e in m.get('supported_reasoning_levels',[])) for m in models)
            # Automatic routes (Focus) keep the catalog gate unchanged.
            if not manual:
                ready=signed and model in DEEP_MODELS.values() and supported
                return {**out,'available':ready,'auth':'CHATGPT' if signed else 'CHATGPT_LOGIN_REQUIRED','cli_version':cli_version,'status':'CONFIGURED_NOT_INFERENCE_VERIFIED' if ready else 'MODEL_OR_LOGIN_UNAVAILABLE','current_inference_verified':False}
            # For an explicit manual choice the shared catalog is discovery evidence, never an entitlement gate.
            observation=latest_observation(root,model,binary,cli_version)
            denied=observation.get('state')=='ACCESS_DENIED'
            ready=signed and model in DEEP_MODELS.values() and not denied
            verified=ready and observation.get('state')=='VERIFIED'
            return {**out,'available':ready,'auth':'CHATGPT' if signed else 'CHATGPT_LOGIN_REQUIRED','cli_version':cli_version,'catalog_visible':supported,'catalog_source':'shared local cache; may belong to a different CLI','status':'ACCESS_DENIED' if denied else 'VERIFIED' if verified else 'CONFIGURED_NOT_INFERENCE_VERIFIED' if ready else 'CHATGPT_LOGIN_REQUIRED','current_inference_verified':verified,'observation':observation,'effective_model':'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS'}
        p=Path(root)/'workspace/codex-capability.json'
        proof=json.loads(p.read_text()) if p.is_file() and not p.is_symlink() else {}
        valid=(signed and proof.get('status')=='VERIFIED' and proof.get('model')==MODEL and proof.get('effort')==EFFORT and proof.get('cli_version')==cli_version)
        return {**out,'available':valid,'auth':'CHATGPT' if signed else 'CHATGPT_LOGIN_REQUIRED','cli_version':cli_version,'status':'VERIFIED' if valid else 'INFERENCE_NOT_VERIFIED','checked_at':now(),'inference_verified_at':proof.get('verified_at'),'effective_model':proof.get('effective_model'),'usage':proof.get('usage')}
    except (OSError,ValueError,subprocess.TimeoutExpired):return {**out,'status':'LOCAL_CHECK_FAILED'}

def provider_error(raw,model):
    """Only classify explicit provider errors, never infer access denial from a generic failure."""
    for line in raw.splitlines():
        try:
            event=json.loads(line)
            if event.get('type') not in ('error','turn.failed'):continue
            message=event.get('message') or (event.get('error') or {}).get('message','')
            try:detail=json.loads(message)
            except (ValueError,TypeError):detail={}
            err=detail.get('error') or {};text=err.get('message',message)
            if model in text and 'not supported when using Codex with a ChatGPT account' in text:
                return {'kind':'MODEL_ACCESS_DENIED','http_status':detail.get('status'),'code':err.get('code'),'message':'Selected model is not supported on this Codex ChatGPT route.'}
        except (ValueError,TypeError,AttributeError):continue
    return None

def latest_observation(root,model,binary,cli_version):
    latest={}
    if root is None:return latest
    from storage_cleanup import iter_run_entries,read_run_file
    root_p=Path(root)
    entries=[]
    for sub,pat in (('model-runs','deep-reader-v2-*'),('model-runs','shared-*'),('focus-brief/runs','*')):
        entries.extend(iter_run_entries(root_p/sub,pat))
    for name,run_path,_archived in entries:
        try:
            raw_exec=read_run_file(run_path,'execution.json')
            if not raw_exec:continue
            receipt=json.loads(raw_exec.decode('utf-8'))
            if receipt.get('requested',{}).get('model')!=model or receipt.get('requested',{}).get('effort')!=EFFORT:continue
            recorded=receipt.get('cli_binary')
            if not recorded:
                raw_cmd=read_run_file(run_path,'command.json')
                if not raw_cmd:continue
                recorded=json.loads(raw_cmd.decode('utf-8'))[0]
            if recorded!=binary:continue
            recorded_version=receipt.get('cli_version')
            if recorded_version is not None and recorded_version!=cli_version:continue
            if recorded_version is None:
                # Legacy denials are usable only while that exact executable predates the receipt.
                if receipt.get('status')=='RETURNED':continue
                finished=datetime.datetime.fromisoformat(receipt['finished_at'].replace('Z','+00:00')).timestamp()
                if Path(binary).stat().st_mtime>finished:continue
            error=receipt.get('provider_error')
            if not error and receipt.get('status')=='FAILED':
                raw_ev=read_run_file(run_path,'stdout.jsonl')
                if raw_ev:error=provider_error(raw_ev.decode('utf-8',errors='replace'),model)
            state='VERIFIED' if receipt.get('status')=='RETURNED' and receipt.get('exit_code')==0 else 'ACCESS_DENIED' if (error or {}).get('kind')=='MODEL_ACCESS_DENIED' else None
            at=receipt.get('finished_at','')
            if state and at>latest.get('at',''):latest={'state':state,'at':at,'run':name,'provider_error':error}
        except (OSError,ValueError,IndexError,TypeError,KeyError):continue
    return latest

def deep_capability(root,model):
    binary=deep_binary(model)
    if not binary or not Path(binary).is_file():
        result={'available':False,'status':'CLI_NOT_INSTALLED','model':model,'effort':EFFORT,'cli_binary':binary,'current_inference_verified':False}
    else:result=capability(root,model,binary=binary,manual=True)
    state='VERIFIED' if result.get('current_inference_verified') or result.get('status')=='VERIFIED' else 'ACCESS_DENIED' if result.get('status')=='ACCESS_DENIED' else 'UNVERIFIED' if result.get('available') else 'UNAVAILABLE'
    label=LABELS.get(model,model)
    message=label+' 已验证可用。' if state=='VERIFIED' else label+' 当前无法使用。请检查模型访问权限。' if state=='ACCESS_DENIED' else label+' 尚未验证；开始分析会发起一次请求。' if state=='UNVERIFIED' else label+' 当前无法使用。请检查本机 Codex 配置与登录。'
    return {**result,'state':state,'message':message,'can_invoke':result.get('available',False),'current_inference_verified':state=='VERIFIED'}

LEAN_INSTRUCTIONS='你是一个文本分析助手。只根据用户给的材料作答，严格按给定的 JSON 结构输出，不调用任何工具。'
LEAN_CONFIG=['include_environment_context=false','include_apps_instructions=false','include_collaboration_mode_instructions=false','include_permissions_instructions=false']

def command(binary,work,run,model=MODEL):
    if model not in DEEP_MODELS.values():raise ValueError('Unapproved Codex model; no fallback')
    args=[binary,'exec','--ignore-user-config','--ignore-rules','--ephemeral','--skip-git-repo-check','--sandbox','read-only','--cd',str(work),'--model',model]
    # 12-10 T1 (user approved; research/dec10-overhead): a short instruction plus no environment / apps / collaboration / permissions context
    # cut the CLI's fixed input from ~11.8k to ~8.2k Token per call; a real screening prompt gave the same priorities (16,325 -> 12,674 input).
    for config in ['model_reasoning_effort="medium"','forced_login_method="chatgpt"','project_doc_max_bytes=0','web_search="disabled"','model_provider="openai"','approval_policy="never"',
                   'instructions='+json.dumps(LEAN_INSTRUCTIONS,ensure_ascii=False),*LEAN_CONFIG]:
        args+=['--config',config]
    for feature in DISABLED:args+=['--disable',feature]
    return args+['--json','--output-schema',str(run/'schema.json'),'--output-last-message',str(run/'output.txt'),'-']

# Startup notices the newer CLI emits as `error` items before the turn begins. Matched by exact prefix, recorded in
# the receipt and never treated as output. 12-12: codex-cli 0.177 rejects `-c tools.view_image=false` outright (every call failed), so it is no longer passed; there is no
# replacement switch exists there), so a tool item of any kind still rejects the whole output below.
CLI_NOTICES=('Codex is ignoring ','Code Mode is unavailable ')
def cli_notices(raw):
    return [e['item']['message'] for e in map(json.loads,filter(str.strip,raw.splitlines())) if (e.get('item') or {}).get('type')=='error' and str(e['item'].get('message','')).startswith(CLI_NOTICES)]

def inspect_events(raw):
    events=[json.loads(line) for line in raw.splitlines() if line.strip()]
    if not any(e.get('type')=='turn.completed' for e in events):raise ValueError('No completed Codex turn')
    if any(e.get('type') in ('error','turn.failed') for e in events):raise ValueError('Codex reported a failed turn')
    for e in events:
        item=e.get('item')
        if item and item.get('type')=='error':
            if not str(item.get('message','')).startswith(CLI_NOTICES):raise ValueError('Codex reported an unknown error item; output rejected')
        elif item and item.get('type') not in ('agent_message','reasoning'):raise ValueError('Unexpected tool or item; output rejected')
    return next(e.get('usage') for e in reversed(events) if e.get('type')=='turn.completed')

def invoke(prompt,schema,config,run,image_parts=None,alias_map=None,data=None):
    model=config.get('model')
    if config.get('provider')!='codex-cli' or config.get('effort')!=EFFORT or model not in DEEP_MODELS.values():raise ValueError('Codex model/effort mismatch; no fallback')
    # Other models need an explicit choice: a user click for Deep v2, or the configured Focus model.
    if model!=MODEL and not (config.get('analysis_strategy')=='focus-brief-v1' or config.get('analysis_strategy') in MANUAL_STRATEGIES and config.get('user_click') is True):raise ValueError('Selected model is authorized only for manual Deep v2 or the configured Focus model; no fallback')
    if image_parts:raise ValueError('This bounded Codex route accepts source text and image references only')
    if len(prompt.encode())>600000:raise ValueError('Bounded source input exceeds 600 KB')
    manual=config.get('analysis_strategy') in MANUAL_STRATEGIES and config.get('user_click') is True
    # A non-default model (Luna 6, Sol 6.2) is reached only through the CLI that lists it, whatever the strategy; the
    # default PATH CLI answers 'model_not_found' for it (seen on the Focus selection, 2026-11-05).
    routed=manual or model!=MODEL
    access=deep_capability(data,model) if routed else capability(data,model)
    if not access['available']:raise ValueError(access.get('message') or f'{model} 当前无法使用。请检查模型访问权限。')
    binary=deep_binary(model) if routed else default_binary()
    run=Path(run).resolve();run.mkdir(parents=True,exist_ok=False,mode=0o700)
    def save(name,v):(run/name).write_text(json.dumps(v,ensure_ascii=False,indent=2))
    (run/'prompt.txt').write_text(prompt);save('schema.json',schema)
    request={'provider':'codex-cli','model':model,'effort':EFFORT,'prompt':prompt,'schema':schema}
    save('request.json',request)
    if alias_map:save('source-alias-map.json',alias_map)
    receipt={'requested':config,'cli_binary':binary,'cli_version':access.get('cli_version'),'status':'IN_FLIGHT','started_at':now(),'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'schema_sha256':sha(schema),'request_sha256':sha(request),'usage':None,'returned_model':None,'returned_effort':None,'effective_model':'UNKNOWN_NOT_RETURNED_BY_CLI_EVENTS','billing':'Existing ChatGPT/Codex allowance; cash cost unknown','authentication':'ChatGPT login owned by Codex CLI','no_fallback':True}
    save('execution.json',receipt)
    try:
        with tempfile.TemporaryDirectory(prefix='personal-insight-inference-') as work:
            args=command(binary,work,run,model);save('command.json',args)
            # New process group allows timeout cleanup of CLI and its children.
            try:p=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=environment(),start_new_session=True)
            except OSError as ex:
                from candidate_provider import ProviderError,PRE_SEND
                receipt['error_class']=PRE_SEND
                raise ProviderError('Codex CLI could not start; nothing was sent: '+str(ex),PRE_SEND) from None
            try:stdout,stderr=p.communicate(prompt,timeout=600)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL);stdout,stderr=p.communicate()
                (run/'stdout.jsonl').write_text(stdout);(run/'stderr.txt').write_text(stderr)
                from candidate_provider import ProviderError
                receipt['error_class']='TIMEOUT_AFTER_SEND'
                raise ProviderError('Codex timed out; no automatic retry','TIMEOUT_AFTER_SEND')
            (run/'stdout.jsonl').write_text(stdout);(run/'stderr.txt').write_text(stderr)
            receipt['exit_code']=p.returncode
            if p.returncode:
                receipt['provider_error']=provider_error(stdout,model)
                if receipt['provider_error']:raise RuntimeError(LABELS[model]+' 当前无法使用。请检查模型访问权限。')
                raise RuntimeError(LABELS[model]+' 调用未完成。请查看运行诊断；未重试或切换模型。')
            receipt['cli_warnings']=cli_notices(stdout)
            receipt['usage']=inspect_events(stdout)
            raw=(run/'output.txt').read_text();result=json.loads(raw);save('response.json',result)
            from source_locations import validate_wire
            validate_wire(result,schema)
            receipt.update(status='RETURNED',tool_execution_observed=False)
            return result
    except Exception as e:
        receipt.update(status='FAILED',diagnostic=str(e));raise
    finally:
        receipt['finished_at']=now();save('execution.json',receipt)
