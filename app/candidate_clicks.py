"""Durable explicit-click jobs using the existing Deep runtime and immutable caches.

A reservation survives refresh/restart. Interrupted work never restarts itself.
No benchmark budget, automatic retries, provider fallback or generation on reads.
"""
import datetime,hashlib,json,threading,uuid,re
from pathlib import Path
from candidate_reading import config as reading_config,project
from insight_runtime import deep_insight,analysis_descriptor
from thinking_objective import prepare
_LOCK=threading.Lock()
_ACTIVE=set()
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def folder(root):
 p=Path(root)/'candidate/user-clicks';p.mkdir(parents=True,exist_ok=True);return p
def save(path,value):
 tmp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2));tmp.replace(path)
def run_name(result):
 d=result.get('diagnostic')
 return d.get('run','') if isinstance(d,dict) else Path(result.get('run') or '').name
def read(root,identity):
 if len(identity)!=64 or any(x not in '0123456789abcdef' for x in identity):raise ValueError('Invalid job identity')
 p=folder(root)/(identity+'.json')
 if not p.exists():raise ValueError('Job unavailable')
 v=json.loads(p.read_text())
 with _LOCK:active=identity in _ACTIVE
 if v['status']=='RUNNING' and not active:
  v={**v,'status':'INTERRUPTED','message':'服务曾中断，未自动重发；可核对费用记录后手动重试。'}
 # Project historical access failures truthfully without rewriting their immutable records.
 if v.get('status')=='ERROR' and v.get('analysis_strategy') in ('deep-reader-v2','shared-intelligence-v1','shared-intelligence-v2'):
  name=run_name(v.get('result',{}))
  if re.fullmatch(r'(deep-reader-v2|shared|shared-v2)-\d{8}T\d{12}',name):
   from storage_cleanup import read_run_file
   raw_events=read_run_file(Path(root)/'model-runs'/name,'stdout.jsonl')
   if raw_events:
    from codex_backend import provider_error,LABELS
    error=provider_error(raw_events.decode('utf-8',errors='replace'),v.get('model',''))
    if error:
     result={**v.get('result',{}),'failure_stage':'MODEL_ACCESS','text':LABELS.get(v.get('model'),v.get('model'))+' 当前无法使用。请检查模型访问权限。'}
     result['diagnostic']={**result.get('diagnostic',{}),'stage':'MODEL_ACCESS','provider_error':error}
     v={**v,'phase':'模型访问失败','message':result['text'],'result':result}
 # Read-only failure projection: billed incomplete output is not a successful Deep.
 if v.get('analysis_strategy') and v['status']=='ERROR':
  name=run_name(v.get('result',{}))
  if re.fullmatch(r'deep-\d{8}T\d{12}',name):
   from storage_cleanup import read_run_file
   run=Path(root)/'model-runs'/name
   raw_exec=read_run_file(run,'execution.json');raw_resp=read_run_file(run,'provider-response.json')
   if raw_exec:
    receipt=json.loads(raw_exec.decode('utf-8'))
    if receipt.get('usage'):
     from candidate_provider import usage_cost_range
     v={**v,'usage':receipt['usage'],'cost_usd_range':usage_cost_range(receipt['usage']),'failure_receipt_projection':True}
   if raw_resp:
    provider=json.loads(raw_resp.decode('utf-8'));finish=(provider.get('choices') or [{}])[0].get('finish_reason')
    if finish=='length':
     v={**v,'phase':'输出达到上限，v2未采用','message':'本次v2输出被截断，未保存为有效分析；已有v1仍可阅读。失败调用可能计费，用量见回执；本次不允许重试。','finish_reason':finish}
 return v
def statuses(root):return [read(root,p.stem) for p in folder(root).glob('*.json') if re.fullmatch(r'[a-f0-9]{64}',p.stem)]
def public(v):return {k:x for k,x in v.items() if k not in ('result',)}
def start(root,item,p):
 from model_backend import CLI_CHOICES, config_for, deep_capability
 codex=p.get('provider_choice')=='luna56'
 current=p.get('contract')=='shared-intelligence-v2' and p.get('deep_v2') is not True
 shared=current or (p.get('contract')=='shared-intelligence-v1' and p.get('deep_v2') is not True)
 deep_model=(p.get('deep_v2') is True or shared) and p.get('provider_choice') in CLI_CHOICES and not codex
 if p.get('provider_choice') not in ('deepseek','luna56') and not (current and p.get('provider_choice')=='api') and not deep_model:raise ValueError('Unsupported provider; no fallback')
 if p.get('context_source_ids'):raise ValueError('此阅读入口不发送私人 Shared Content；可填写可选背景。')
 task=prepare(p.get('thinking_objective','open_discovery'),p.get('decision_context') or {})
 if item['kind']=='episode':
  from argument_contract import has_reliable_transcript
  if not has_reliable_transcript(item):raise ValueError('当前仅有节目简介，完整 Deep 需要可靠转录。可阅读来源和播放已有音频。')
 cfg={**reading_config('deepseek'),'user_click':True}
 suggestion=None
 if p.get('deep_v2') is True:
  import runtime_mode,deep_reader_v2 as drv2
  if not runtime_mode.deep_v2_enabled():raise ValueError('Deep v2 未在此运行环境启用；未调用模型')
  if not (codex or deep_model):raise ValueError('Deep v2 请选择 Luna 或 Sol；未切换供应商')
  if p.get('retry'):raise ValueError('Deep v2 不自动重试；需要时重新点击开始')
  selected=config_for(p['provider_choice'])
  access=deep_capability(root,selected['model'])
  if not access['can_invoke']:raise ValueError(access['message'])
  if p.get('rf_question_id'):suggestion=drv2.suggestion(root,p['rf_question_id'])
  cfg={**selected,'analysis_strategy':drv2.STRATEGY,'method':drv2.VERSION,'guidance_revision':drv2.GUIDANCE_REVISION,'user_click':True}
  codex=False
 if shared and p.get('provider_choice') in ('deepseek','api') and p.get('deep_v2') is not True:
  import model_routes as mr,shared_intelligence_v2 as si2
  choice=p['provider_choice']
  if not mr.authorization(root,only=(choice,))[choice]['ok']:
   raise ValueError(('DeepSeek' if choice=='deepseek' else 'API 模型')+' 未授权；未调用模型')
  cfg={**mr.config(choice,'deep',root),'analysis_strategy':si2.VERSION,'method':si2.VERSION,'guidance_revision':si2.REVISION,'user_click':True}
 elif codex or (shared and deep_model):
  from codex_backend import capability
  if deep_model:
   access=deep_capability(root,config_for(p['provider_choice'])['model'])
   if not access['can_invoke']:raise ValueError(access['message'])
  elif not capability(root)['available']:raise ValueError('Codex GPT 当前不可用；未切换供应商')
  if (task['objective']!='open_discovery' and not current) or p.get('retry'):raise ValueError('Codex 共享研究只接受一次明确的来源分析；无自动重试')
  version=p['contract'] if shared else 'shared-intelligence-v1'
  cfg={**config_for(p['provider_choice']),'analysis_strategy':version,'method':version,'user_click':True}
  if current:
   import shared_intelligence_v2 as si2
   cfg['guidance_revision']=si2.REVISION
  if current and task['objective']!='open_discovery' and p.get('rf_question_id'):
   import deep_reader_v2 as drv2
   suggestion=drv2.suggestion(root,p['rf_question_id'])
  codex=True
 if p.get('analysis_strategy') and not codex and p.get('deep_v2') is not True:
  import deep_intelligence_v2 as dv2
  import two_stage_deep as ts
  contract=ts if p['analysis_strategy']==ts.STRATEGY else dv2
  if p['analysis_strategy']!=contract.STRATEGY or item.get('id')!=dv2.PILOT_ITEM or item.get('_revision')!=dv2.PILOT_REVISION or p.get('retry') or task['objective']!='open_discovery':raise ValueError('v2 pilot only permits one explicit E255 request')
  cfg.update(analysis_strategy=contract.STRATEGY,method=contract.VERSION,interface_version=contract.VERSION,max_output_tokens=32000 if contract is ts else 16000)
  if contract is ts:cfg.update(round='two-stage-pilot-20261024',two_stage_phase='synthesis',stage1_map_sha256=ts.read_map(root,item)['map_sha256'])
 # The 4393 test fixture replaces only the model call; every check above already ran for the chosen model.
 if p.get('fixture') is True:
  import os,shared_intelligence_v2 as si2,deep_fixture
  if os.environ.get('PERSONAL_INSIGHT_DEEP_FIXTURE')!='1':raise ValueError('测试夹具未在此运行环境启用；未调用模型')
  if p.get('contract')!='shared-intelligence-v2':raise ValueError('测试夹具只覆盖 shared-intelligence-v2')
  cfg=deep_fixture.config(si2.REVISION);suggestion=None
 # Manifest identity is source revision bound. Actual image bytes also bind runtime cache.
 from candidate_media import rows
 identity=hashlib.sha256(json.dumps([item['_key'],item['_revision'],task,cfg,rows(item,root)],sort_keys=True).encode()).hexdigest()
 path=folder(root)/(identity+'.json')
 with _LOCK:
  # A failure is not a result: an explicit new_attempt click starts one new job and keeps every earlier record.
  if p.get('new_attempt') is True and cfg.get('analysis_strategy') in ('deep-reader-v2','shared-intelligence-v1','shared-intelligence-v2'):
   attempt=0
   while True:
    following=hashlib.sha256((identity+':attempt:'+str(attempt+1)).encode()).hexdigest()
    if not (folder(root)/(following+'.json')).exists():break
    attempt+=1;path=folder(root)/(following+'.json')
   current=json.loads(path.read_text()) if path.exists() else None
   if current and current['status'] not in ('RUNNING','SUCCESS') or (current and current['status']=='RUNNING' and path.stem not in _ACTIVE):
    identity=following;path=folder(root)/(identity+'.json')
   else:identity=path.stem
  if path.exists():
   old=json.loads(path.read_text())
   if old['status']=='RUNNING' and identity in _ACTIVE:return public(old)
   if old['status']=='SUCCESS':return {**public(old),'cache_hit':True,'message':'已命中缓存 · 未新增调用或费用'}
   if item.get('id')=='publisher-91c337b109a42fdfba7c135b' or p.get('retry') is not True:return public({**old,'status':'INTERRUPTED' if old['status']=='RUNNING' else old['status']})
  job={'id':identity,'item':item['_key'],'source_revision':item['_revision'],'task':task,'provider':cfg['provider'],'model':cfg['model'],'effort':cfg['effort'],'analysis_strategy':cfg.get('analysis_strategy'),'status':'RUNNING','phase':'准备来源与图片','message':'正在准备来源并提交一次分析；刷新页面后仍可查看进度。','started_at':now(),'attempt':(old.get('attempt',0)+1) if path.exists() else 1,'cache_hit':False}
  save(path,job);_ACTIVE.add(identity)
 def progress(phase):
  job.update(phase=phase);save(path,job)
 def work():
  try:
   result=deep_insight(item,cfg,data=root,objective=task['objective'],decision_context=task['decision_context'],contract_recovery=True,retry=p.get('retry') is True,on_progress=progress,cache_only=p.get('cache_only') is True,**({'rf_suggestion':suggestion} if suggestion else {}))
   hit=result.pop('_cache_hit',False)
   if result.get('status')=='SUCCESS':
    result=project(analysis_descriptor(item,result),item,root)
   status='SUCCESS' if result.get('status')=='SUCCESS' else 'ERROR'
   job.update(status=status,phase='已保存有效分析缓存' if status=='SUCCESS' else '未保存为有效分析',message=('已命中缓存 · 未新增调用或费用' if hit else '已完成并保存缓存 · 语义待核对') if status=='SUCCESS' else result.get('text','分析未完成')+(' 本次单次验证不允许重试。' if item.get('id')=='publisher-91c337b109a42fdfba7c135b' else ' Deep v2 预览不重试；诊断保留在运行记录中。' if cfg.get('analysis_strategy')=='deep-reader-v2' else ' 请查看诊断；仅手动重试会再发一次请求。'),result=result,cache_hit=hit,finished_at=now())
   if result.get('failure_stage')=='MODEL_ACCESS':job.update(phase='模型访问失败',message=result['text'])
   if result.get('execution'):job['usage']=result['execution'].get('usage');job['cost_usd_range']=result['execution'].get('estimated_cost_usd_range')
  except Exception as e:job.update(status='ERROR',phase='请求失败',message='分析未完成：'+str(e)[:800]+'。检查网络、密钥或来源后可手动重试；未自动重发。',finished_at=now())
  finally:
   save(path,job)
   with _LOCK:_ACTIVE.discard(identity)
 threading.Thread(target=work,name='user-deep-'+identity[:8],daemon=True).start()
 return public(job)
