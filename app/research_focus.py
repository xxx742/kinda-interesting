"""Research Focus v1: a versioned, read-mostly representation of the reader's research directions.

Entries carry their own status. Nothing here promotes an AI-inferred entry to user-confirmed:
updates are appended as proposals and a new version file is written only by an explicit,
recorded user decision (not implemented in this preview; the integration point is `decide`).
"""
import copy,hashlib,json,datetime,os,re,tempfile
from pathlib import Path

SCHEMA='research-focus-v1'
ENTRY_STATUS={'USER_CONFIRMED','AI_INFERRED','AI_PROPOSED'}
VERSION_STATUS={'PILOT_BASELINE','USER_CONFIRMED_VERSION'}
MAX_ACTIVE_QUESTIONS=12
MAX_READER_PROFILE=120
NEUTRAL_PROFILE='读者希望用有限注意力获得可迁移的理解'
# 12-13: Research Focus files written before the 关注 editor have no reader_profile key. They keep the exact prompt
# wording they were piloted with, so the owner's existing selection is unchanged. Any file saved by the editor or the
# first-run wizard carries the key, and a fresh install has no such file, so these never reach a new user.
LEGACY_EDITORIAL='价值投资、AI与人类未来、结构经济与商业推理、技术如何改变价值创造/商业模式/战略决策、揭示非显然机制的跨学科思想'
LEGACY_BRIEF='科技、AI、商业、组织与跨领域研究'

def folder(data,agent_test=False):
    return Path(data)/('research-focus-agent-test' if agent_test else 'research-focus')

def _read_folder(data,agent_test=False):
    if agent_test:
        tf=folder(data,agent_test=True)
        if tf.is_dir() and any(not p.is_symlink() for p in tf.glob('rf-*.json')):
            return tf
    return folder(data,agent_test=False)

def sha(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()

# Selection rules for a focus written on this machine (wizard or Settings). Values are the piloted v0.2b rules without its
# direction-specific cap; a focus created before 12-18 kept only max_focus_rescues, so missing keys are filled on read too.
DEFAULT_RULES={'max_focus_rescues':2,'direction_caps':{},'max_per_question':2,'transcribe_first_max':1,'background_max':1,
               'exploration_protected':True,'source_cap':3,'target_min':6,'target_max':8,'top_n':4,'min_quality':3,
               'cap_exception_quality':5,'exploration_max':2}

def validate(rf):
    rf['rules']={**copy.deepcopy(DEFAULT_RULES),**(rf.get('rules') or {})}
    if rf.get('schema_version')!=SCHEMA:raise ValueError('Not a research-focus-v1 record')
    if rf.get('version_status') not in VERSION_STATUS:raise ValueError('Unknown version status')
    if 'reader_profile' in rf and rf['reader_profile'] is not None:
        if not isinstance(rf['reader_profile'],str):raise ValueError('reader_profile must be a string')
        if len(rf['reader_profile'])>MAX_READER_PROFILE:raise ValueError(f'reader_profile must be at most {MAX_READER_PROFILE} characters')
    directions={d['id'] for d in rf['directions']}
    for kind in ('directions','questions','leads'):
        for e in rf[kind]:
            if e.get('status') not in ENTRY_STATUS:raise ValueError(f'{kind} {e.get("id")}: unknown status')
            if not e.get('evidence'):raise ValueError(f'{kind} {e["id"]}: evidence is required')
    for q in rf['questions']:
        if q['direction'] not in directions:raise ValueError(f'question {q["id"]}: unknown direction')
    for l in rf['leads']:
        if l.get('counts_toward') and l['counts_toward'] not in directions:raise ValueError(f'lead {l["id"]}: unknown direction')
    ids=[e['id'] for k in ('directions','questions','leads') for e in rf[k]]
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate Research Focus ids')
    r=rf['rules']
    if not (0<=r['max_focus_rescues']<=2):raise ValueError('Rescue limit must stay within 0..2')
    return rf

def reader_profile_text(rf,legacy=None):
    if not rf:return NEUTRAL_PROFILE
    if legacy and 'reader_profile' not in rf:return legacy
    prof=(rf.get('reader_profile') or '').strip()
    if prof:return prof
    names=[d['name'].strip() for d in rf.get('directions',[]) if d.get('name') and d['name'].strip()]
    if names:return '、'.join(names)
    return NEUTRAL_PROFILE

def load(data,version=None,agent_test=False):
    """Newest research-focus-v1 file, or a named version. Returns the record plus its content hash."""
    rows=[]
    for p in sorted(_read_folder(data,agent_test=agent_test).glob('rf-*.json')):
        if p.is_symlink():continue
        try:rf=json.loads(p.read_text())
        except (OSError,ValueError):continue
        if rf.get('schema_version')==SCHEMA and (version is None or rf['rf_version']==version):rows.append(rf)
    if not rows:return None
    rf=validate(sorted(rows,key=lambda r:r['created_at'])[-1])
    return {**rf,'_sha256':sha({k:v for k,v in rf.items() if not k.startswith('_')})}

def target(rf,ident):
    """Resolve a question or lead id to (kind, entry, direction). None when unknown."""
    for q in rf['questions']:
        if q['id']==ident:return ('QUESTION',q,q['direction'])
    for l in rf['leads']:
        if l['id']==ident:return ('LEAD',l,l.get('counts_toward'))
    return None

def proposals(data,agent_test=False):
    p=_read_folder(data,agent_test=agent_test)/'proposals.jsonl'
    if not p.is_file() or p.is_symlink():return []
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]

def propose(data,rf_version,change,evidence,author):
    """Append a proposed change; it never edits a version file or an entry's status."""
    if change.get('op') not in ('ADD_LEAD','ADD_QUESTION','REVISE_TEXT','RETIRE','CONFIRM'):raise ValueError('Unknown proposal op')
    if not evidence:raise ValueError('A proposal needs source evidence')
    row={'proposal_id':sha([rf_version,change,evidence,author])[:16],'rf_version':rf_version,'change':change,'evidence':evidence,
         'author':author,'status':'PROPOSED','user_decision':None,'proposed_at':datetime.datetime.now(datetime.timezone.utc).isoformat()}
    with open(folder(data)/'proposals.jsonl','a') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
    return row

def decide(*_args,**_kwargs):
    """Future integration point: a user decision event that writes a new version file.
    Deliberately not implemented in the M-C preview, so no path can confirm an entry."""
    raise NotImplementedError('Research Focus confirmation requires an explicit user decision flow (not in this preview)')

def _next_version(old_version,dest_dir):
    m=re.match(r'^rf-v(\d+)$',old_version or '')
    n=int(m.group(1))+1 if m else 1
    while (dest_dir/f'rf-v{n}.json').exists():
        n+=1
    return f'rf-v{n}'

def _next_id(prefix,used):
    n=1
    while f'{prefix}{n}' in used:
        n+=1
    return f'{prefix}{n}'

def _atomic_write_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix='.rf-',suffix='.tmp')
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(obj,f,ensure_ascii=False,indent=1)
        os.replace(tmp,path)
    except BaseException:
        try:os.unlink(tmp)
        except OSError:pass
        raise

def _resolve_direction(directions,used_ids,direction_id=None,new_direction=None):
    new_name=str(new_direction or '').strip()
    if new_name:
        for d in directions:
            if d.get('name','').strip()==new_name:
                return d['id']
        did=_next_id('D',used_ids)
        used_ids.add(did)
        directions.append({'id':did,'name':new_name,'status':'USER_CONFIRMED','evidence':['USER_EDIT']})
        return did
    did=str(direction_id or '').strip()
    if any(d['id']==did for d in directions):
        return did
    raise ValueError('请选择或填写一个研究方向。')

def save_edit(data,payload,agent_test=False):
    """Write a new research-focus-v1 version file for a user edit. Never modifies or deletes old files."""
    if not isinstance(payload,dict):raise ValueError('无效的请求格式。')
    current=load(data,agent_test=agent_test)
    directions=copy.deepcopy(current['directions']) if current else []
    questions=copy.deepcopy(current['questions']) if current else []
    leads=copy.deepcopy(current['leads']) if current else []
    rules=copy.deepcopy(current['rules']) if current else copy.deepcopy(DEFAULT_RULES)
    # A pre-editor focus carries its piloted wording into the first edited version (see LEGACY_EDITORIAL).
    reader_profile=(current.get('reader_profile',LEGACY_EDITORIAL) or '') if current else ''
    used_ids={e['id'] for e in (*directions,*questions,*leads)}
    action=payload.get('action')
    if action=='profile':
        prof=str(payload.get('reader_profile') or '').strip()
        if len(prof)>MAX_READER_PROFILE:raise ValueError(f'一句话关注不能超过 {MAX_READER_PROFILE} 字。')
        reader_profile=prof
    elif action=='add_question':
        text=str(payload.get('text') or '').strip()
        if not text:raise ValueError('问题内容不能为空。')
        if len([q for q in questions if not q.get('archived')])>=MAX_ACTIVE_QUESTIONS:
            raise ValueError(f'最多保留 {MAX_ACTIVE_QUESTIONS} 个关注问题。')
        did=_resolve_direction(directions,used_ids,payload.get('direction_id'),payload.get('new_direction'))
        qid=_next_id('Q',used_ids)
        used_ids.add(qid)
        questions.append({'id':qid,'direction':did,'text':text,'status':'USER_CONFIRMED','evidence':['USER_EDIT']})
    elif action=='edit_question':
        qid=str(payload.get('id') or '').strip()
        q=next((x for x in questions if x['id']==qid and not x.get('archived')),None)
        if not q:raise ValueError('找不到要编辑的问题。')
        text=str(payload.get('text') or '').strip()
        if not text:raise ValueError('问题内容不能为空。')
        did=_resolve_direction(directions,used_ids,payload.get('direction_id'),payload.get('new_direction'))
        q['text']=text
        q['direction']=did
        q['status']='USER_CONFIRMED'
        q['evidence']=q.get('evidence') or ['USER_EDIT']
    elif action=='archive_question':
        qid=str(payload.get('id') or '').strip()
        q=next((x for x in questions if x['id']==qid and not x.get('archived')),None)
        if not q:raise ValueError('找不到要归档的问题。')
        q['archived']=True
    elif action=='wizard_focus':
        prof=str(payload.get('reader_profile') or '').strip()
        if len(prof)>MAX_READER_PROFILE:raise ValueError(f'一句话关注不能超过 {MAX_READER_PROFILE} 字。')
        raw_qs=[str(x or '').strip() for x in (payload.get('questions') or []) if str(x or '').strip()]
        if len([q for q in questions if not q.get('archived')])+len(raw_qs)>MAX_ACTIVE_QUESTIONS:
            raise ValueError(f'最多保留 {MAX_ACTIVE_QUESTIONS} 个关注问题。')
        reader_profile=prof
        if raw_qs:
            did=_resolve_direction(directions,used_ids,None,payload.get('direction_name') or '研究关注')
            for text in raw_qs:
                qid=_next_id('Q',used_ids)
                used_ids.add(qid)
                questions.append({'id':qid,'direction':did,'text':text,'status':'USER_CONFIRMED','evidence':['USER_EDIT']})
    else:
        raise ValueError('未知的研究关注操作。')
    dest_dir=folder(data,agent_test=agent_test)
    rf_version=_next_version(current['rf_version'] if current else None,dest_dir)
    now=datetime.datetime.now(datetime.timezone.utc)
    if current and current.get('created_at'):
        try:
            prev=datetime.datetime.fromisoformat(current['created_at'])
            if now<=prev:now=prev+datetime.timedelta(microseconds=1)
        except ValueError:pass
    new_rf={
        'schema_version':SCHEMA,
        'rf_version':rf_version,
        'parent_version':current['rf_version'] if current else None,
        'version_status':'USER_CONFIRMED_VERSION',
        'created_at':now.isoformat(),
        'provenance':'USER_EDIT',
        'directions':directions,
        'questions':questions,
        'leads':leads,
        'rules':rules,
    }
    # Always present (possibly empty), so an edited focus never falls back to the legacy owner text below.
    new_rf['reader_profile']=reader_profile
    validate(new_rf)
    _atomic_write_json(dest_dir/f'{rf_version}.json',new_rf)
    return load(data,version=rf_version,agent_test=agent_test)

def public(rf,data,agent_test=False):
    """Read path for the UI: entries with status, the version provenance and open proposals."""
    if not rf:return None
    return {k:rf[k] for k in ('rf_version','parent_version','version_status','created_at','provenance','directions','questions','leads','rules')}|{'reader_profile':rf.get('reader_profile',LEGACY_EDITORIAL),'sha256':rf['_sha256'],'proposals':[p for p in proposals(data,agent_test=agent_test) if p['status']=='PROPOSED']}
