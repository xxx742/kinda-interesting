"""One bounded candidate run: at most eight attempted model invocations, all paths shared."""
import datetime,fcntl,json
from pathlib import Path

ROUND='recovery-20261020'
def round_folder(data,round_id=None):
    if round_id not in (None,ROUND,'deepseek-calibration-20261021','contract-repair-20261021','reading-pilot-20261021'):raise ValueError('Unknown calibration round')
    return Path(data)/'candidate'/(round_id or '')

def ensure_approved(data,config,round_id=None):
    p=round_folder(data,round_id)/'payload-approval.json'
    if not p.is_file() or p.is_symlink():raise ValueError('模型载荷/目的地授权待确认；未调用模型。已有Historical Example可继续阅读。')
    approval=json.loads(p.read_text())
    if approval.get('closed') is True:raise ValueError('本轮受控校准已结束；已有结果仍可阅读。')
    if round_id in ('deepseek-calibration-20261021','contract-repair-20261021','reading-pilot-20261021'):
        if approval.get('approved') is not True or config not in approval.get('configs',[]):raise ValueError('Provider configuration outside approved calibration')
        return
    if approval.get('effort') and approval['effort']!=config.get('effort'):raise ValueError('模型推理配置与授权不符')
    if approval.get('approved') is not True or approval.get('model')!=config.get('model'):raise ValueError('模型目的地与批准范围不符')

def invoke(prompt,schema,config,run,data,round_id=None):
    from insight_runtime import invoke as execute,digest
    if round_id in ('deepseek-calibration-20261021','contract-repair-20261021','reading-pilot-20261021'):return calibrated_invoke(prompt,schema,config,run,data)
    ensure_approved(data,config,round_id)
    approval=json.loads((round_folder(data,round_id)/'payload-approval.json').read_text())
    if approval.get('prompt_sha256_allowlist') is not None and digest(prompt) not in approval['prompt_sha256_allowlist']:raise ValueError('未批准本轮之外的模型载荷；不调用模型。')
    if round_id in ('deepseek-calibration-20261021','contract-repair-20261021','reading-pilot-20261021'):
        from candidate_provider import credentials
        credentials(config)
    folder=round_folder(data,round_id)/'calls';folder.mkdir(parents=True,exist_ok=True);folder.chmod(0o700)
    with (folder/'budget.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        slots=list(folder.glob('slot-*.json'))
        limit=6 if round_id==ROUND else 8
        if len(slots)>=limit:raise ValueError(f'本轮{limit}次模型调用预算已用完；保留已有结果，不再调用。')
        dest=folder/f'slot-{len(slots)+1:02d}.json'
        with dest.open('x') as f:json.dump({'attempt':len(slots)+1,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'prompt_sha256':digest(prompt),'requested':config,'run':str(run),'effective_model':'UNKNOWN_UNLESS_PROVIDER_RETURNS_ID'},f)
    if round_id in ('deepseek-calibration-20261021','contract-repair-20261021','reading-pilot-20261021'):
        from candidate_provider import invoke as direct
        return direct(prompt,schema,config,run,data=data)
    from youdianyisi_store import metered, usage_source
    return metered(data,usage_source(config),prompt,schema,run,lambda:execute(prompt,schema,config,run),model=config.get("model"))

def calibrated_invoke(prompt,schema,config,run,data):
    """Frozen exact outbound body allowlist; each planned request at most once."""
    from candidate_provider import request_body,sha,credentials,invoke as direct
    rid=config.get('round','deepseek-calibration-20261021')
    if rid not in ('deepseek-calibration-20261021','contract-repair-20261021','reading-pilot-20261021'):raise ValueError('Unknown bounded provider round')
    ensure_approved(data,config,rid)
    folder=round_folder(data,rid);approval=json.loads((folder/'payload-approval.json').read_text())
    request_hash=sha(request_body(prompt,schema,config))
    if request_hash not in approval.get('request_sha256_allowlist',[]):raise ValueError('此文章、模型或追问未包含在两次阅读试点授权中；未调用模型，可继续阅读已有版本。' if rid=='reading-pilot-20261021' else 'BLOCKED: outbound request not frozen/approved')
    credentials(config)
    calls=folder/'calls';calls.mkdir(exist_ok=True)
    with (calls/'generation.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ValueError('Sequential calibration already running') from None
        slots=[json.loads(p.read_text()) for p in calls.glob('slot-*.json')]
        limit=2 if rid in ('contract-repair-20261021','reading-pilot-20261021') else 8
        if len(slots)>=limit or any(s['request_sha256']==request_hash for s in slots):raise ValueError('Budget exhausted or this request already attempted; no retry')
        sequence=approval.get('request_sha256_sequence')
        if sequence is not None and request_hash!=sequence[len(slots)]:raise ValueError('Frozen sequential allocation mismatch')
        dest=calls/f'slot-{len(slots)+1:02d}.json'
        row={'attempt':len(slots)+1,'request_sha256':request_hash,'requested':config,'run':str(run),'status':'RESERVED','at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
        with dest.open('x') as f:json.dump(row,f,indent=2)
        try:return direct(prompt,schema,config,run,data=data)
        finally:
            receipt=Path(run)/'execution.json';row['execution']=json.loads(receipt.read_text()) if receipt.exists() else {'status':'FAILED_BEFORE_TRANSPORT'};row['status']=row['execution']['status'];dest.write_text(json.dumps(row,indent=2))
