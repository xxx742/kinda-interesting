"""Local configuration over existing producers; no credentials in public views."""
from paths import PODCAST_ROOT, WECHAT_ROOT
import datetime,hashlib,ipaddress,json,os,re,sys
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(WECHAT_ROOT));sys.path.insert(0,str(PODCAST_ROOT))
from wechat_acquisition import AcquisitionError,atomic_json
from wechatrss_sync import LEGACY_ORIGIN,configured_origin,feed_account,feed_origin,native_feed
MODELS=[('deepseek','DeepSeek Flash High','deepseek-flash','high'),('luna56','GPT-6 Luna Medium','gpt-5.6-luna','medium'),('luna','GPT-6 Luna Medium','gpt-6-luna','medium'),('sol61','GPT-6.2 Sol Medium','gpt-6.2-sol','medium')]

def safe_url(value):
    if not isinstance(value,str) or len(value)>2048 or any(c.isspace() for c in value):raise ValueError('需要有效的 HTTPS RSS URL')
    try:
        u=urlsplit(value);port=u.port
        if u.scheme!='https' or not u.hostname or u.username or u.password or port not in (None,443) or u.fragment or u.query:raise ValueError()
        host=u.hostname.lower().rstrip('.')
        if host=='localhost' or '.' not in host or host.endswith(('.local','.localhost','.internal')):raise ValueError()
        try:
            if not ipaddress.ip_address(host).is_global:raise ValueError()
        except ValueError:
            if re.fullmatch(r'[0-9.:]+',host):raise ValueError()
        if '/episode/' in u.path:raise ValueError('单集 URL 不可订阅；请使用节目 RSS 或单集按需导入')
    except (ValueError,TypeError) as e:raise ValueError(str(e) or '拒绝不安全的 URL；仅支持公开 HTTPS 标准端口，无凭据或查询参数') from None
    return value

def path(root, agent_test=False):
    return Path(root)/'workspace'/('model-settings-agent-test.json' if agent_test else 'settings.json')


def model_settings(root, agent_test=False):
    if agent_test:
        p = path(root, agent_test=True)
        if p.is_symlink(): raise ValueError('拒绝符号链接设置路径。')
        return json.loads(p.read_text()) if p.exists() else {}
    return load(root)
def load(root):
    p=path(root)
    if p.is_symlink():raise ValueError('Settings symlink refused')
    return json.loads(p.read_text()) if p.exists() else {'sources':[]}

def sources(root,include_removed=False):
    from publisher_sync import FEEDS,FEED_APPLE_IDS
    rows=[{**({'apple_collection_id':FEED_APPLE_IDS[u]} if u in FEED_APPLE_IDS else {}),'id':'podcast-'+hashlib.sha256(u.encode()).hexdigest()[:16],'kind':'podcast','name':n,'url':u,'enabled':True} for n,u in FEEDS]
    p=Path(root)/'wechat/wechatrss-accounts.json'
    if p.exists():
        config=json.loads(p.read_text())
        origin=config.get('origin') or (configured_origin() if 'WECHATRSS_ORIGIN' in os.environ else LEGACY_ORIGIN)
        rows += [{'id':'wechat-'+a['id'],'account_id':a['id'],'kind':'wechat','name':a['name'],'url':origin+a['feed_path'],'enabled':True} for a in config['accounts']]
    by={r['id']:r for r in rows}
    for r in load(root)['sources']:by[r['id']]=r
    return [r for r in by.values() if include_removed or not r.get('removed')]

def credential(root):
    token=os.environ.get('WECHATRSS_TOKEN')
    p=Path(root)/'wechat/rss-credential.json'
    if not token and p.exists() and not p.is_symlink() and not p.stat().st_mode&0o077:token=json.loads(p.read_text()).get('token')
    return token

def source_membership(items,rows):
    """Match retained publisher identities; names never override a different known feed."""
    def matches(item,row):
        if (item.get('kind')=='episode')!=(row['kind']=='podcast'):return False
        source=item['source'];pod=item.get('podcast') or {}
        if row['kind']=='wechat':return bool(row.get('account_id') and source.get('record_id','').startswith('wechat:'+row['account_id']+':'))
        if row['kind']=='rss':return source.get('system')=='ArticleRSS' and (source.get('feed_url','').rstrip('/')==row['url'].rstrip('/') or source.get('record_id','').startswith('rss:'+row['id'][4:]+':'))
        if pod.get('feed_url'):return pod['feed_url'].rstrip('/')==row['url'].rstrip('/')
        pid=pod.get('podcast_id')
        if pid and row.get('podcast_id'):return pid==row['podcast_id']
        if row.get('podcast_id') and '/podcast/'+row['podcast_id'] in source.get('url',''):return True
        feed=urlsplit(row['url']);page=urlsplit(source.get('url',''))
        if feed.hostname=='feeds.fireside.fm' and page.hostname==feed.path.strip('/').split('/')[0]+'.fireside.fm':return True
        return False
    found={i['_key']:r for i in items for r in rows if matches(i,r)}
    names={r['id']:{r['name']} for r in rows}
    for item in items:
        row=found.get(item['_key'])
        if row:names[row['id']].add(item.get('podcast',{}).get('show_name') or item['source']['name'])
    for item in items:
        if item['_key'] in found:continue
        pod=item.get('podcast') or {}
        if item.get('kind')!='episode' or pod.get('feed_url') or pod.get('podcast_id'):continue
        label=pod.get('show_name') or item['source']['name']
        candidates=[r for r in rows if r['kind']=='podcast' and label in names[r['id']]]
        if len(candidates)==1:found[item['_key']]=candidates[0]
    for item in items:
        row=found.get(item['_key'])
        if row:
            for alias in item.get('_aliases',[]):found[alias]=row
    return found

def project_visibility(items,root):
    # Only response metadata changes. No import, Saved snapshot or cache is rewritten.
    membership=source_membership(items,sources(root,include_removed=True))
    for item in items:
        row=membership.get(item['_key'])
        item['_subscription_id']=row['id'] if row else None
        item['_discovery_hidden']=bool(row and row.get('removed'))
    return items

def normalize(payload):
    kind=payload.get('kind');name=payload.get('name','').strip();url=payload.get('url')
    if kind not in ('wechat','podcast','rss') or not name or len(name)>160:raise ValueError('请填写来源类型与名称（最多160字）')
    account=None
    if kind=='wechat':
        if not isinstance(url,str) or len(url)>2048 or any(c.isspace() for c in url):raise ValueError('需要有效的 WeChatRSS URL')
        try:feed_origin(url)
        except AcquisitionError as ex:raise ValueError(str(ex)) from ex
        account=feed_account(urlsplit(url).path)
        if account=='all':raise ValueError('请添加单个公众号 RSS；不自动发现聚合订阅')
    else:url=safe_url(url)
    sid='wechat-'+account if account else f'{kind}-'+hashlib.sha256(url.encode()).hexdigest()[:16]
    pid=payload.get('podcast_id')
    if pid is not None and (kind!='podcast' or not isinstance(pid,str) or not re.fullmatch(r'[0-9a-f]{24}',pid)):raise ValueError('Invalid canonical podcast ID')
    apple_id=payload.get('apple_collection_id')
    if apple_id is not None and (kind!='podcast' or type(apple_id) is not int or not 0<apple_id<10**16):raise ValueError('节目目录编号无效。')
    return {**({'apple_collection_id':apple_id} if apple_id else {}),**({'podcast_id':pid} if pid else {}),'id':sid,'kind':kind,'name':name,'url':url,'enabled':payload.get('enabled',True) is True,**({'account_id':account} if account else {})}

def validate(root,payload):
    row=normalize(payload)
    if row['kind']=='wechat':
        from wechatrss_sync import fetch_source,normalize as parse
        feed_path=urlsplit(row['url']).path
        native=native_feed(feed_path)
        token=None if native else credential(root)
        if not native and not token:return {'status':'AUTH_REQUIRED','message':'未配置 WeChatRSS 凭据；不会显示凭据值。'}
        raw,receipt=fetch_source(feed_path,token,origin=feed_origin(row['url']))
        if raw is None:return {'status':'AUTH_REQUIRED' if receipt.get('http_status') in (401,403) or receipt.get('missing_credential') else 'SOURCE_UNAVAILABLE','message':'来源校验未通过；检查提供方或本机凭据。'}
        entries,meta=parse(raw,row['account_id'])
        return {'status':'VALID' if entries else 'INCOMPLETE_CONTENT','title':meta['feed_title'],'entries':len(entries),'message':'RSS XML 与公众号身份已校验；正文完整性仍以原文为准。' if entries else 'Feed 返回空列表；不能视为没有新发布，请检查来源供应。'}
    from publisher_sync import fetch_feed,parse_channel
    ch=parse_channel(fetch_feed(row['url']))
    if row['kind']=='rss':
        return {'status':'VALID','title':ch.findtext('title'),'entries':len(ch.findall('item')),'message':'仅验证 XML；未导入原文或调用模型。'}
    return validate_channel(row,ch)

def validate_channel(row,ch):
    from podcast_policy import eligibility
    from publisher_sync import publication
    link=ch.findtext('link') or '';match=re.search(r'/podcast/([0-9a-f]{24})(?:[/?#]|$)',link);pid=match[1] if match else None
    if row.get('podcast_id') and pid!=row['podcast_id']:raise ValueError('RSS 返回的父节目身份不匹配，未订阅。')
    counts={}
    for x in ch.findall('item'):
        state=eligibility(publication(x));counts[state]=counts.get(state,0)+1
    return {'status':'VALID','title':ch.findtext('title'),'podcast_id':pid,'counts':counts,'message':'仅验证 XML；未导入、下载音频或调用模型。'}

# Models with a real, validated comparison run. Others are not offered, rather than assumed to work.
CONNECTION_MODELS=('luna56','sol61')

def enable_library_retention(root):
    stored = load(root)
    if stored.get('library_retention_confirmed') is True:
        return
    stored['library_retention_confirmed'] = True
    stored.setdefault('storage_rules', {})['auto_prune_library_text'] = True
    _write_settings(root, stored)


def _write_settings(root, settings, agent_test=False):
    settings['updated_at'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    from wechat_acquisition import ensure_private_directory
    from candidate_clicks import save as atomic_replace
    ensure_private_directory(Path(root), Path('workspace'))
    target = path(root, agent_test=agent_test)
    if target.is_symlink():
        raise ValueError('Settings symlink refused')
    atomic_replace(target, settings)


def set_storage_backend(root, value):
    if value not in ('json', 'sqlite'):
        raise ValueError('请选择本地文件或数据库。')
    settings = load(root)
    settings['storage_backend'] = value
    _write_settings(root, settings)


def set_obsidian_export_path(root, value):
    settings = load(root)
    settings['obsidian_export_path'] = str(value or '').strip()
    _write_settings(root, settings)


def ensure_onboarded_if_nonempty(root, has_items):
    if not has_items:
        return False
    stored = load(root)
    if stored.get('onboarded') is True:
        return True
    stored['onboarded'] = True
    _write_settings(root, stored)
    return True


def save(root,payload,agent_test=False,*,source_only=False):
    isolated = agent_test and payload.get('action') in ('model', 'api_model', 'onboarded')
    c = model_settings(root, agent_test=isolated)
    stage_keys={'screening_model':'screening','quick_model':'quick','focus_model':'focus','deep_model':'deep','connections_model':'connections','cards_model':'cards','attach_model':'attach'}
    if payload.get('action')=='onboarded':
        c['onboarded']=True
    elif payload.get('action')=='api_model':
        from api_channel import normalize as normalize_api_model
        c['api_model'] = normalize_api_model(payload)
    elif payload.get('action')=='storage_rules':
        from storage_cleanup import RULE_DEFAULTS
        cur=dict(c.get('storage_rules') or {})
        for k in RULE_DEFAULTS:
            if k in payload:
                if not isinstance(payload[k],bool):raise ValueError('存储规则开关必须是布尔值')
                if k=='auto_prune_library_text' and payload[k] and c.get('library_retention_confirmed') is not True:
                    raise ValueError('请先预览并确认清理资料库旧全文。')
                cur[k]=payload[k]
        c['storage_rules']=cur
    elif payload.get('action')=='model' and ('skeleton_model' in payload or any(k in payload for k in stage_keys)):
        import model_routes as mr
        # The whole-book skeleton uses the Deep route; an empty choice follows 读透. It is saved together with any
        # stage choices in the same payload (Settings' "默认用哪个模型" sends both); before 12-18 it shadowed them.
        if 'skeleton_model' in payload:
            v=payload['skeleton_model']
            if v:
                if v not in mr.MODELS:raise ValueError('未知模型；未更改设置。')
                mr.selectable(root,'deep',v,agent_test=isolated)
                c['skeleton_model']=v
            else:c.pop('skeleton_model',None)
        # 4393: every stage accepts any model whose route is authorized here (verified or not); the matrix says which.
        for key,stage in stage_keys.items():
            if key in payload:
                if payload[key] is None:
                    c.pop(key, None)
                    continue
                if payload[key] not in mr.MODELS:raise ValueError('未知模型；未更改设置。')
                if isolated and payload[key]=='api':mr.selectable(root,stage,'api',agent_test=True)
                else:mr.selectable(root,stage,payload[key])
                c[key]=payload[key]
    elif payload.get('action')=='model':
        choice=payload.get('default_model')
        model=next((m for m in models(root) if m['id']==choice),None)
        if not model or model['state'] in ('unavailable','setup-needed'):raise ValueError('此模型尚不可用；请先配置支持的授权适配器')
        c['default_model']=choice
    else:
        known={r['id']:r for r in sources(root,include_removed=True)}
        if payload.get('action')=='remove':
            if payload.get('id') not in known:raise ValueError('来源已改变，请刷新 Settings')
            row={**known[payload['id']],'removed':True,'enabled':False};old=row['id']
        else:row=normalize(payload);old=payload.get('id')
        if old and old not in known:raise ValueError('来源已改变，请刷新 Settings')
        # Editing a URL updates the same local subscription identity; no history rewrite.
        if old:
            row['id']=old
            previous=known[old]
            if previous.get('url')==row['url'] and previous.get('apple_collection_id'):
                row['apple_collection_id']=previous['apple_collection_id']
        if any(not r.get('removed') and r['id']!=row['id'] and (r['url']==row['url'] or row.get('podcast_id') and r.get('podcast_id')==row['podcast_id']) for r in known.values()):raise ValueError('此 RSS 已订阅，请编辑已有来源')
        if source_only and any(not r.get('removed') and r['url'].rstrip('/')==row['url'].rstrip('/') for r in known.values()):
            raise ValueError('这个来源已经订阅。')
        if not source_only and 'apple_collection_id' in row and not (old and known[old].get('url')==row['url'] and row['apple_collection_id']==known[old].get('apple_collection_id')):
            row.pop('apple_collection_id')
        c['sources']=[r for r in c['sources'] if r['id']!=row['id']]+[row]
    _write_settings(root,c,agent_test=isolated)
    if source_only:return {'status':'SAVED','source':row,'sources':sources(root,include_removed=True)}
    return {'status':'REMOVED' if payload.get('action')=='remove' else 'SAVED','settings':view(root,agent_test=agent_test)}

def models(root):
    # Inspect only this app's API environment and retained execution receipts. Never Codex auth.json.
    key=os.environ.get('DEEPSEEK_API_KEY','');present=bool(key and key==key.strip() and not any(c.isspace() for c in key))
    cache=set();stage_cache={};last_generation={}
    for p in (Path(root)/'insight-results').glob('*.json'):
        if p.is_symlink():continue
        try:
            v=json.loads(p.read_text())
            if v.get('status')=='SUCCESS':
                identity=(v.get('model'),v.get('effort'));cache.add(identity)
                method=v.get('method_version','')
                stage='screening' if method.startswith('daily-brief-screen') else 'quick' if 'quick_insight' in v else 'deep'
                stage_cache.setdefault(identity,set()).add(stage)
                execution=v.get('execution') or {}
                if execution.get('http_status')==200 and execution.get('returned_model')==v.get('model'):
                    last_generation[identity]=max(last_generation.get(identity,''),execution.get('finished_at') or v.get('generated_at',''))
        except (OSError,ValueError):continue
    probe_path=Path(root)/'workspace/model-authorization.json'
    probe={}
    if probe_path.is_file() and not probe_path.is_symlink():
        try:probe=json.loads(probe_path.read_text())
        except (ValueError,OSError):pass
    bound=present and probe.get('key_binding')==hashlib.sha256(key.encode()).hexdigest()
    result=[]
    for id,label,model,effort in MODELS:
        cached=(model,effort) in cache
        state=('generate-ready' if present and not (bound and probe.get('status') in ('AUTH_REQUIRED','MODEL_UNAVAILABLE')) else 'setup-needed') if id=='deepseek' else ('cache-only' if cached else 'setup-needed')
        result.append({'id':id,'label':label,'model':model,'effort':effort,'state':state,'secret_present':present if id=='deepseek' else False,'cached':cached,'authorization':'Application API adapter configured. Current authorization evidence is shown separately; no fallback.' if id=='deepseek' and present else 'API key not configured' if id=='deepseek' else '应用尚未接入 GPT 生成。官方 Codex CLI/SDK 可复用受管理的 ChatGPT 登录；独立应用也可申请 Sign in with ChatGPT。缺少 API Key 不代表永久不可用；所选模型仍须真实推理验证。','authorization_check':{k:v for k,v in probe.items() if k!='key_binding'} if id=='deepseek' and bound else {'status':'NOT_VERIFIED'},'verification_gap':'当前应用未完成所选 GPT 模型的 CLI/SDK 推理；model/list 不能证明访问权限。' if id!='deepseek' else '目录检查不证明推理权限；以真实调用回执为准。','authorized_route':'DeepSeek application API' if id=='deepseek' else 'Managed Codex CLI/SDK local login; or app-owned Sign in with ChatGPT authorization','generation':id=='deepseek' and state=='generate-ready'})
    for row in result:
        identity=(row['model'],row['effort']);stages=stage_cache.get(identity,set())
        # SCREEN uses disabled thinking, so its cache is separate from high-effort Quick.
        if row['id']=='deepseek':stages=stages|stage_cache.get((row['model'],'none'),set())
        row.update(configured=row['secret_present'],availability='live-capable' if row['generation'] else 'cache-only' if row['cached'] else 'configured' if row['secret_present'] else 'unavailable',
                   capabilities={stage:'live-capable' if row['generation'] else 'cache-only' if stage in stages else 'unavailable' for stage in ('screening','quick','deep')},
                   last_generation_at=last_generation.get(identity),current_inference_verified=False)
    from codex_backend import capability
    codex=capability(root)
    for row in result:
        if row['id']=='luna56':
            live=codex['available']
            row.update(label='Codex GPT · GPT-6 Luna Medium',generation=live,configured=codex['auth']=='CHATGPT',current_inference_verified=live,state='generate-ready' if live else 'cache-only' if row['cached'] else 'setup-needed',availability='live-capable' if live else 'cache-only' if row['cached'] else 'unavailable',authorization='本机 Codex / ChatGPT 登录；使用 Codex 额度，不需要新的 OpenAI API key。',authorization_check=codex,authorized_route='Managed local Codex CLI; ChatGPT login',verification_gap='CLI 回执不返回独立 effective model；请求固定 gpt-5.6-luna / medium，无供应商回退。',capabilities={**row['capabilities'],'deep':'live-capable' if live else row['capabilities']['deep']})
    return result

def skeleton_model(stored, root=None, agent_test=False):
    """The whole-book skeleton model: the stored choice, else the Deep Dive model. Settings shows it by name instead of
    "follow Deep Dive" (11-09); since 11-10 it may be DeepSeek as well as a Codex model."""
    import model_routes as mr
    return stored.get('skeleton_model') or stored.get('deep_model') or mr.default('deep', root=root, agent_test=agent_test)


def last_update_tokens(root):
    """Token (input + output) the newest finished Update spent: screening and quick from its receipt, the recommendation pick from its
    receipt, and 有意思在哪 / 挂接 from the usage ledger since that Update began. None when there is no finished Update. Reads files only."""
    best=None
    for p in (Path(root)/'workspace/refresh').glob('*/receipt.json'):
        try:
            r=json.loads(p.read_text())
            if r.get('mode')!='brief' or not r.get('finished_at') or r.get('status')=='RUNNING':continue
            if best is None or r['started_at']>best['started_at']:best=r
        except (OSError,ValueError,KeyError,TypeError):continue
    if not best:return None
    def count(u):
        u=u if isinstance(u,dict) else {}
        return sum((u.get(k) or 0) for k in ('input_tokens','output_tokens','prompt_tokens','completion_tokens') if isinstance(u.get(k) or 0,(int,float)))
    total=count((best.get('metrics') or {}).get('usage'))+count((best.get('focus') or {}).get('usage'))
    try:begin=datetime.datetime.fromisoformat(best['started_at'])
    except ValueError:return None
    ledger=Path(root)/'model-usage.jsonl'
    if ledger.is_file():
        for line in ledger.read_text().splitlines():
            try:
                row=json.loads(line)
                if row.get('status')=='RESERVED' or row.get('meter_duplicate') or row.get('cap_charge') is False:continue
                if not str(row.get('source','')).startswith(('refresh:cards','refresh:attach')) or datetime.datetime.fromisoformat(row['at'])<begin:continue
                total+=(row.get('input_tokens') or row.get('estimate') or 0)+(row.get('output_tokens') or 0)
            except (ValueError,KeyError,TypeError):continue
    return {'tokens':int(total),'at':best.get('finished_at')}


def deepseek_key_status(root,agent_test=False):
    """Status of the local DeepSeek key without ever returning the key itself."""
    import candidate_key
    if agent_test:
        p=candidate_key.key_path(root,agent_test=True)
        if not p.is_file():return {'set':False,'last4':''}
        try:
            val=p.read_text()
            candidate_key.validate(val)
            return {'set':True,'last4':val[-4:]}
        except (OSError,ValueError):return {'set':False,'last4':''}
    key=os.environ.get('DEEPSEEK_API_KEY','')
    if key and key==key.strip() and not any(c.isspace() for c in key):
        return {'set':True,'last4':key[-4:]}
    return {'set':False,'last4':''}


def save_model_key(root,payload,agent_test=False):
    """Save or remove a provider API key on disk (mode 600)."""
    import api_channel, candidate_key
    if isinstance(payload,dict) and payload.get('provider')=='api':
        path = candidate_key.key_path(root, agent_test=agent_test, filename='api-model.key')
        removing = payload.get('remove') is True
        if removing:
            candidate_key.remove(path)
        else:
            candidate_key.store(payload.get('key'), path=path)
        return {'status': 'REMOVED' if removing else 'SAVED',
                'message': '已移除 API 模型 Key' if removing else '已保存 API 模型 Key',
                'model_keys': {'api': api_channel.key_status(root, agent_test)},
                'settings': view(root, agent_test=agent_test)}
    if not isinstance(payload,dict) or payload.get('provider')!='deepseek':
        raise ValueError('目前仅支持 DeepSeek API Key。')
    path=candidate_key.key_path(root,agent_test=agent_test)
    if payload.get('remove') is True:
        candidate_key.remove(path)
        if not agent_test:os.environ.pop('DEEPSEEK_API_KEY',None)  # a test removal never touches the live key
        return {'status':'REMOVED','message':'已移除 DeepSeek API Key','model_keys':{'deepseek':deepseek_key_status(root,agent_test=agent_test)},'settings':view(root,agent_test=agent_test)}
    value=candidate_key.validate(payload.get('key'))
    candidate_key.store(value,path=path)
    if not agent_test:os.environ['DEEPSEEK_API_KEY']=value  # a test key never becomes the live key
    return {'status':'SAVED','message':'已保存 DeepSeek API Key','model_keys':{'deepseek':deepseek_key_status(root,agent_test=agent_test)},'settings':view(root,agent_test=agent_test)}


def view(root,agent_test=False):
    from podcast_policy import window
    from podcast_policy import local_timezone_name
    from podcast_jobs import config
    model,_=config();start,end=window()
    import agy_backend, api_channel, codex_backend, model_routes as mr, research_focus, storage_cleanup
    from model_backend import CLI_CHOICES, config_for, deep_capability
    access={choice:deep_capability(root,config_for(choice)['model']) for choice in CLI_CHOICES}
    # New Deep runs on one contract: the table states what can actually start, not what the old routes could.
    rows=models(root)
    for row in rows:
        if row['id'] in access:row['capabilities']={**row['capabilities'],'deep':'live-capable' if access[row['id']]['can_invoke'] else 'unavailable'}
        elif row['capabilities'].get('deep')=='live-capable':row['capabilities']={**row['capabilities'],'deep':'cache-only' if row['cached'] else 'unavailable'}
        # Deep-only Codex models take their whole status from the same check that gates the call.
        if row['id'] in access and row['id']!='luna56':
            a=access[row['id']];live=a['can_invoke']
            row.update(generation=live,configured=a.get('auth')=='CHATGPT',state='generate-ready' if live else 'cache-only' if row['cached'] else 'setup-needed',availability='live-capable' if live else 'cache-only' if row['cached'] else 'unavailable',authorization='本机 Codex / ChatGPT 登录；使用 Codex 额度，不需要新的 OpenAI API key。' if live else a['message'],authorization_check=a,authorized_route='Managed local Codex CLI; ChatGPT login',verification_gap=a['message'],current_inference_verified=a['current_inference_verified'])
    stored=load(root)
    quota = {k:v for k,v in agy_backend.capability(root).items()
             if k in ('available','message','five_hour_remaining','weekly_remaining')}
    model_config = model_settings(root, agent_test=True) if agent_test else stored
    stage_choices = {**stored, **model_config}
    rf = research_focus.load(root, agent_test=agent_test)
    local_cli_available = bool(quota.get('available') or any(r.get('id') in ('luna', 'sol61') and r.get('generation') for r in rows))
    onboarded = bool((model_config.get('onboarded') if agent_test else False) or stored.get('onboarded'))
    api_cfg = model_config.get('api_model') or {}
    ds_status = deepseek_key_status(root, agent_test=agent_test)
    api_status = api_channel.key_status(root, agent_test)
    api_models = []
    if ds_status.get('set'):
        api_models.append({'id': 'deepseek', 'slug': 'deepseek', 'label': 'DeepSeek', 'confirmed': True})
    if api_cfg.get('model') and api_status.get('set'):
        api_models.append({'id': 'api', 'slug': api_cfg['model'], 'label': api_cfg['model'], 'confirmed': True})
    model_catalog = {
        'codex': codex_backend.available_models(),
        'antigravity': agy_backend.available_models(),
        'api': {'models': api_models, 'unconfirmed': False, 'source': 'user_config'},
    }
    cli_ready = {k: v['can_invoke'] for k, v in access.items()}
    stage_models = {s: mr.stored_model(stage_choices, s, root=root, agent_test=agent_test, cli_ready=cli_ready)
                    for s in mr.STAGES}
    return {'model_matrix':mr.matrix(root,agent_test=agent_test),'model_catalog':model_catalog,'api_model':api_cfg,'model_keys':{'deepseek':ds_status,'api':api_status},'gemini_quota':quota,'local_cli_available':local_cli_available,'onboarded':onboarded,'research_focus':research_focus.public(rf,root,agent_test=agent_test),'stage_models':stage_models,'last_update':last_update_tokens(root),
            'deep_model':stage_models['deep'],'skeleton_model':mr.canon(stage_choices.get('skeleton_model') or stage_models['deep']),'connections_model':mr.stored_model(stored,'connections',root=root,agent_test=agent_test,cli_ready=cli_ready),'connection_models':[{'id':k,'state':access[k]['state']} for k in (*CONNECTION_MODELS, *agy_backend.MODELS)],'manual_deep_models':access,'sources':sources(root,include_removed=True),'models':rows,'default_model':stage_choices.get('default_model',stage_models['screening']),'wechat_secret_present':bool(credential(root)),'window':{'from':str(start),'to':str(end),'timezone':local_timezone_name(),'days':21},'asr':{'engine':'whisper.cpp','model':model.name,'model_present':model.is_file(),'mode':'publisher transcript first; local ASR on explicit request only'},'scheduler':False,'storage_rules':storage_cleanup.storage_rules(root),'obsidian_export_path':stored.get('obsidian_export_path','')}

def _https_url(url):
    try:
        u=urlsplit(url) if isinstance(url,str) else None
        return url if u and u.scheme=='https' and u.hostname and not u.username and not u.password else None
    except ValueError:return None


def refresh_episode_cover(root,item_key,url):
    """Add podcast.cover_url to an imported episode as a NEW immutable revision (transcript, description_source and raw ASR binding
    carried over unchanged; no network, no model). Call: refresh_episode_cover(Path('private-data'),'xiaoyuzhou:<eid>','https://...')."""
    import podcast_derivative as pd,transcript_evidence as te
    if not _https_url(url):raise ValueError('cover url must be https without credentials')
    eid=item_key.split(':',1)[-1];rows=[]
    for p in sorted((Path(root)/'imports/podcast').glob(f'xiaoyuzhou-{eid}--*.json')):
        v=json.loads(p.read_text());v['_revision']=hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:16];rows.append(v)
    if not rows:raise ValueError('no imported revision for '+item_key)
    item=te.select_revision(rows);item.pop('_revision')
    if not (item.get('podcast') or {}).get('podcast_id'):raise ValueError('item has no podcast_id')
    item['podcast']['cover_url']=url
    item['source']['captured_at']=datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')  # must outrank the old revision
    return pd.publish_revision(item,Path(root).resolve())


def manual_episode(root,url):
    """Supported one-episode page adapter, regardless of date; metadata only."""
    import podcast_processing as pp
    page,eid=pp.safe_episode_url(url)
    episode,verified_id,page_url=pp.fetch_episode(page)
    if verified_id!=eid:raise ValueError("Episode identity mismatch")
    meta=pp.episode_metadata(episode)
    item=pp._make_item(eid,meta['title'],page_url,meta['published_at'],Path(root),None,None,meta.get('duration_ms'),None,is_fixture=False,description=meta['description'])
    item['podcast']={'audio_url':meta.get('audio_url'),'evidence_scope':'METADATA_ONLY'}
    from transcript_evidence import description_evidence
    item['evidence']=description_evidence(item['content']['text'],lines=True)  # same shape as publisher RSS notes
    # Keep the page's own show identity, so the episode belongs to its subscribed show (podcast_id) instead of "小宇宙".
    show=episode.get('podcast') if isinstance(episode.get('podcast'),dict) else {}
    if isinstance(show.get('pid'),str) and re.fullmatch(r'[0-9a-f]{24}',show['pid']):item['podcast']['podcast_id']=show['pid']
    if isinstance(show.get('title'),str) and show['title'].strip():item['podcast']['show_name']=item['source']['name']=show['title'].strip()
    cover=_https_url(((show.get('image') or {}).get('picUrl') if isinstance(show.get('image'),dict) else None) or ((episode.get('image') or {}).get('picUrl') if isinstance(episode.get('image'),dict) else None))
    if cover:item['podcast']['cover_url']=cover  # artwork() trusts it for Xiaoyuzhou items that carry podcast_id
    dest=pp.export_item(item,Path(root),eid)
    import user_imports  # the user imported this by hand: it counts as new on the import day (12-07 r4)
    user_imports.record(root,item['source']['system']+':'+item['id'])
    return {'status':'IMPORTED','file':str(dest.relative_to(root)),'message':'仅导入明确请求的这一集简介；可从搜索打开，再主动转录／分析。没有下载音频或调用模型。'}


def verify_model(root,choice):
    """Explicit authorized API catalog check, no generation and no account-token access."""
    if choice!='deepseek':return {'status':'UNAVAILABLE','message':'未配置支持的授权适配器；不会读取 Codex 凭据。'}
    from candidate_provider import credentials
    import urllib.request,urllib.error,ssl
    _,headers,secret=credentials({'provider':'deepseek'})
    check={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'key_binding':hashlib.sha256(secret.encode()).hexdigest(),'generation_calls':0,'endpoint':'https://api.deepseek.com/models'}
    try:
        context=ssl.create_default_context()
        if sys.platform=='darwin' and Path('/etc/ssl/cert.pem').is_file():context.load_verify_locations('/etc/ssl/cert.pem')
        with urllib.request.urlopen(urllib.request.Request(check['endpoint'],headers=headers),timeout=20,context=context) as r:
            body=r.read(1024*1024+1)
            if len(body)>1024*1024:raise ValueError('Catalog too large')
            catalog=json.loads(body)
            available=any(m.get('id')=='deepseek-flash' for m in catalog.get('data',[]))
            check.update(status='CATALOG_VISIBLE' if available else 'MODEL_UNAVAILABLE',http_status=r.status,model='deepseek-flash',message='模型目录可见；这不是所选模型的推理权限测试，未生成内容。' if available else 'API 接受凭据，但模型目录未提供 deepseek-flash；不切换其他模型。')
    except urllib.error.HTTPError as e:check.update(status='AUTH_REQUIRED' if e.code in (401,403) else 'UNAVAILABLE',http_status=e.code,message='API 授权／模型目录检查未通过；没有生成或重试。')
    except Exception as e:check.update(status='UNAVAILABLE',error_class=type(e).__name__,message='网络／目录检查未完成；未记录原始错误或凭据，没有生成或重试。')
    from wechat_acquisition import ensure_private_directory
    from candidate_clicks import save as replace
    ensure_private_directory(Path(root),Path('workspace'))
    p=Path(root)/'workspace/model-authorization.json'
    if p.is_symlink():raise ValueError('Authorization receipt symlink refused')
    replace(p,check)
    return {k:v for k,v in check.items() if k!='key_binding'}
