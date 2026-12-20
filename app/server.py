"""Host-only workspace; immutable imports and append-only, atomic user events."""
from paths import CONTRACTS_ROOT, DATA_ROOT, WEB_DIST
import argparse, errno, hashlib, json, mimetypes, os, re, secrets, sqlite3, threading, time, fcntl
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
LADDER_LOCK=threading.Lock()  # ?pi_layout=ladder demo: one expansion call at a time
from urllib.parse import urlsplit, unquote, parse_qs

import runtime_mode
import state_freshness
import source_favorites
import source_retraction
from storage import library as library_storage
from read_metrics import timed,stage,capture,header as timing_header
from insight_view import add_context, model_config
from transcript_evidence import validate_transcript_binding
from insight_runtime import deep_insight,available_analyses,analysis_descriptor
from refresh import RefreshBusy
SCHEMA=json.loads((CONTRACTS_ROOT/'item.schema.json').read_text())
def digest(b): return hashlib.sha256(b).hexdigest()
_AUDIO_CACHE={}
def file_identity(path):
    st=path.stat();return (st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
def file_digest(path):
    identity=file_identity(path)
    cached=_AUDIO_CACHE.get(str(path))
    if cached and cached[0]==identity: return cached[1]
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    result=h.hexdigest(); _AUDIO_CACHE[str(path)]=(identity,result); return result
def validate_schema(v,s,path='$'):
    types={'object':dict,'array':list,'string':str,'integer':int,'boolean':bool,'null':type(None)}
    if 'type' in s:
        ts=s['type'] if isinstance(s['type'],list) else [s['type']]
        if not any(isinstance(v,types[t]) and not(t=='integer' and isinstance(v,bool)) for t in ts): raise ValueError(path+' wrong type')
    if 'const' in s and v!=s['const']: raise ValueError(path+' wrong constant')
    if 'enum' in s and v not in s['enum']: raise ValueError(path+' invalid value')
    if isinstance(v,str):
        if len(v)<s.get('minLength',0) or ('pattern' in s and not re.search(s['pattern'],v)): raise ValueError(path+' invalid string')
    if isinstance(v,int) and v<s.get('minimum',v): raise ValueError(path+' below minimum')
    if isinstance(v,dict):
        for k in s.get('required',[]):
            if k not in v: raise ValueError(path+' missing '+k)
        for k,val in v.items():
            if k in s.get('properties',{}): validate_schema(val,s['properties'][k],path+'.'+k)
    if isinstance(v,list):
        for val in v: validate_schema(val,s.get('items',{}),path+'[]')
def safe_path(root,rel):
    p=Path(rel)
    if p.is_absolute() or not p.parts or any(x in ('..','.') for x in p.parts): raise ValueError('Unsafe path')
    target=root/p
    for part in [target,*target.parents]:
        if part==root.parent: break
        if part.is_symlink(): raise ValueError('Symlink denied')
    if not target.resolve().is_relative_to(root.resolve()): raise ValueError('Outside data boundary')
    return target

def validate_item(item,root):
    validate_schema(item,SCHEMA)
    if digest(item['content']['text'].encode())!=item['content']['sha256']: raise ValueError('Content SHA mismatch')
    if item.get('kind')=='book':
        from book_intake import validate_source
        validate_source(item,root)
    for c in item.get('candidates',[]):
        if 'confirmed' in c: raise ValueError('Producer cannot confirm insights')
    segments={s['id']:s for s in item.get('transcript',{}).get('segments',[])}
    if len(segments)!=len(item.get('transcript',{}).get('segments',[])): raise ValueError('Duplicate segment')
    if (item.get('transcript') or {}).get('coverage') in ('FULL_ASR_UNREVIEWED','INCOMPLETE'):
        validate_transcript_binding(item)
        provenance=item['transcript']['provenance']
        raw=safe_path(root,provenance['raw_asr_path'])
        if not raw.is_file() or raw.stat().st_size>100*1024*1024: raise ValueError('Raw ASR missing or exceeds 100 MiB')
        if file_digest(raw)!=provenance['raw_asr_sha256']: raise ValueError('Raw ASR SHA mismatch')
        from transcript_evidence import validate_raw_binding
        validate_raw_binding(item,json.loads(raw.read_text()))
        tail=item['transcript'].get('tail_exclusion')
        if tail:
            audit=safe_path(root,tail['audit_path'])
            if not audit.is_file() or file_digest(audit)!=tail['audit_sha256']: raise ValueError('Tail isolation audit missing or changed')
            record=json.loads(audit.read_text())
            if record.get('original_raw_sha256')!=provenance['raw_asr_sha256'] or record.get('audio_sha256')!=item['audio']['sha256'] or any(record.get(k)!=tail[k] for k in ('start_ms','end_ms','excluded_segment_ids','status')): raise ValueError('Tail isolation provenance mismatch')
    audio=item.get('audio')
    if audio:
        path=safe_path(root,audio['path'])
        if path.suffix.lower() not in ('.mp3','.wav','.m4a','.ogg','.flac','.aac','.opus','.mp4'): raise ValueError('Unsupported audio media type')
        if not path.is_file():
            from storage_cleanup import has_valid_tombstone
            if not ((item.get('transcript') or {}).get('coverage')=='FULL_ASR_UNREVIEWED' and has_valid_tombstone(root,audio)):
                raise ValueError('Audio SHA mismatch or missing file')
        elif file_digest(path)!=audio['sha256']: raise ValueError('Audio SHA mismatch or missing file')
    for s in segments.values():
        if s['start_ms']>s['end_ms'] or (audio and s['end_ms']>audio['duration_ms']): raise ValueError('Invalid transcript bounds')
    ids=set()
    for e in item['evidence']:
        if e['id'] in ids: raise ValueError('Duplicate evidence')
        ids.add(e['id']); loc=e['locator']
        if e['kind']=='text':
            a,b=loc.get('start'),loc.get('end')
            if type(a)!=int or type(b)!=int or not 0<=a<b<=len(item['content']['text']) or e['content_sha256']!=item['content']['sha256']: raise ValueError('Invalid text evidence')
        else:
            s=segments.get(loc.get('segment_id')); a,b=loc.get('start_ms'),loc.get('end_ms')
            if not audio or not s or type(a)!=int or type(b)!=int or not s['start_ms']<=a<b<=s['end_ms'] or e['content_sha256']!=audio['sha256']: raise ValueError('Invalid audio evidence')
    if not ids and item['recommendation']['priority']!='CANNOT_ASSESS': raise ValueError('No evidence: cannot assess')
    for obj in [item['recommendation'],*item.get('candidates',[])]:
        if any(x not in ids for x in obj['evidence_ids']): raise ValueError('Unknown evidence reference')
    if len({c['id'] for c in item.get('candidates',[])})!=len(item.get('candidates',[])): raise ValueError('Duplicate candidate')

def candidate_task(root,p):
    from thinking_objective import context_provider,prepare
    mode=p.get('thinking_objective','open_discovery');selected=p.get('context_source_ids',[])
    if not isinstance(selected,list) or any(not isinstance(x,str) for x in selected):raise ValueError('Invalid context selection')
    if mode=='open_discovery' and selected:raise ValueError('Open Discovery不使用个人背景')
    _,sources=context_provider(root,selected);context=p.get('decision_context') or {};prepare(mode,context,sources)
    return {'objective':mode,'decision_context':context,'context_sources':sources,'contract_recovery':True}

def inventory(items,q,d):
    from collections import Counter
    return {'total':len(items),'by_kind':dict(Counter(i['kind'] for i in items)),
            'by_source':dict(Counter(i.get('_source_label') or i['source']['name'] for i in items)),
            'quick':dict(Counter(i.get('_quick',{}).get('status','PENDING') for i in items)),
            'with_transcript':sum(bool(i.get('transcript')) for i in items),'quarantined':len(q),'duplicate_versions':d}

def historical_featured(root,items):
    """Read-only dated Candidate batch; never bypass current Picks acceptance."""
    name='0c6bd1d77ab9e74f8b8859dccda1d81ab4710a38cef2a13258f4b19fd4db9273-editorial-v1.4-grounding-value-recovery-candidate-b6787746afee29da-20261020T081633049763.json'
    paths=list((root/'editorial').rglob(name))
    if not paths:return {'picks':[]}
    batch=json.loads(paths[0].read_text());current={i['_key']:i for i in items};inputs={i.get('item_key'):i for i in batch.get('inputs',[])}
    picks=[]
    for p in batch.get('picks',[]):
        i=current.get(p.get('item_key'));binding=inputs.get(p.get('item_key'),{})
        if i and binding.get('source_revision')==i['_revision'] and binding.get('content_sha256')==i['content']['sha256']:picks.append(p)
    return {'picks':picks,'generated_at':batch.get('generated_at'),'status':'HISTORICAL_UNREVIEWED','current_recommendation':False}


def focus_brief_state(root,snapshot,brief=None,items=None,*,retracted=()):
    """M-C preview: the stored Focus selection for the published snapshot. Reading never calls a model."""
    import focus_brief,research_focus
    key=(snapshot or {}).get('input_key')
    rf=research_focus.load(root)
    # Without an active Research Focus the Daily Brief is simply the rule ranking, with no Focus state at all.
    rows=[r for r in (focus_brief.records(root,key) if key else []) if rf and r.get('rf_sha256')==rf['_sha256']]
    record=next((r for r in rows if r['origin']['kind'] in ('MODEL_RUN','CARRIED_FORWARD')),rows[0] if rows else None)
    record=focus_brief.served(root,record,items,rf)  # same-day picks stay; read-time only
    def visible(row):
        if not row or not retracted:return row
        sel=source_retraction.omit(row['selection'],retracted,('top','additional'))
        entries=sel['top']+sel['additional']
        return {**row,'selection':{**sel,'count':len(entries),'rescues':sum(p.get('basis')=='FOCUS_RESCUE' for p in entries)}}
    record=visible(record)
    rows=[visible(r) for r in rows]
    generation=focus_brief.availability(root,key,rf_sha256=rf['_sha256']) if key and rf else None
    from daily_brief import recent
    from datetime import datetime,timezone
    # Same rule as the rule ranking: a snapshot older than the window offers nothing as today's picks.
    return {'active':bool(rf),'current':bool(key and recent((snapshot or {}).get('generated_at'),datetime.now(timezone.utc))),'publication_key':key,'snapshot_generated_at':(snapshot or {}).get('generated_at'),'record':record,'records':rows,'research_focus':research_focus.public(rf,root),
            'generation':generation,'state':focus_status(record,generation,brief),'screening':(brief or {}).get('focus') if (brief or {}).get('focus',{}).get('publication_key')==key else None,
            'refresh':'每次简报更新完成后，自动为新的快照生成一次 Focus 选择；同一快照不重复生成，失败不自动重试。打开页面不会调用模型。'}

def focus_status(record,generation,brief):
    """One state for the Daily Brief: READY, RUNNING, WAITING_SCREENING, FAILED, BUDGET_EXHAUSTED or PENDING."""
    if record:return 'READY'
    if (brief or {}).get('status')=='RUNNING':return 'RUNNING'
    if not generation:return 'PENDING'
    if generation['needs_retry_confirmation']:return 'FAILED'
    if not generation['allowed']:return 'BUDGET_EXHAUSTED'
    return 'WAITING_SCREENING' if (brief or {}).get('focus',{}).get('state')=='WAITING_SCREENING' else 'PENDING'

class Store:
    def __init__(self,root):
        self.root=Path(root).resolve(); self.lock=threading.Lock(); self.events=[]; self.recovery=[]; self._import_cache={}; self.library_cache=state_freshness.Cache(); self.focus_guard=threading.Lock()
        self.favorite_changes=source_favorites.Changes()
        self.state=safe_path(self.root,'workspace'); self.state.mkdir(parents=True,exist_ok=True)
        self.lockfile=open(safe_path(self.root,'workspace/server.lock'),'a+')
        try: fcntl.flock(self.lockfile,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: self.lockfile.close(); raise ValueError('Another workspace instance already owns this data root')
        self.log=safe_path(self.root,'workspace/events'); self.log.mkdir(exist_ok=True)
        for p in sorted(self.log.glob('*.json')):
            try:
                if p.is_symlink(): raise ValueError('Symlink event')
                e=json.loads(p.read_text())
                if not isinstance(e,dict) or any(k not in e for k in ('version','item','source_revision','source_title','action','at')) or not isinstance(e['item'],str) or not isinstance(e['source_revision'],str) or e['action'] not in ('feedback','reading_feedback','challenge','revise','confirm','reject','reopen','create'): raise ValueError('Malformed committed event')
                if e['version']!=len(self.events)+1: raise ValueError('Event sequence gap')
                self.events.append(e)
            except Exception as ex: self.recovery.append({'file':p.name,'reason':str(ex)}); break
        for p in self.log.glob('*.tmp'): self.recovery.append({'file':p.name,'reason':'Uncommitted atomic-write temporary file ignored'})
        from refresh import Refresh
        self.refresh=Refresh(self)
    def close(self):
        recovery=getattr(self,'_mirror_recovery',None)
        if recovery is not None:recovery.close()
        worker=getattr(getattr(self,'refresh',None),'thread',None)
        if worker and worker.is_alive() and worker is not threading.current_thread(): worker.join()
        if not self.lockfile.closed: fcntl.flock(self.lockfile,fcntl.LOCK_UN); self.lockfile.close()
    def load_import(self,p,mirrored=None):
        # Same inode/size/mtime/ctime identity rule as verified audio. Memory only;
        # imports and their referenced artifacts remain the authoritative store.
        signature=file_identity(p)
        if signature[1]>library_storage.MAX_IMPORT_BYTES:raise ValueError('Import too large')
        # A SQLite revision and a JSON revision have independent validation cache entries.
        cache_key=str(p) if mirrored is None else ('sqlite',str(p))
        validation_signature=signature if mirrored is None else (signature,mirrored)
        cache=getattr(self,'_import_cache',None)
        if cache is None:self._import_cache={};cache=self._import_cache
        prior=cache.get(cache_key)
        if prior and prior[0]==validation_signature:
            try:
                dependencies=tuple((name,file_identity(safe_path(self.root,name))) for name,_ in prior[1])
                if dependencies==prior[1]:return json.loads(prior[2])
            except OSError:
                pass
        raw=p.read_bytes() if mirrored is None else mirrored
        value=json.loads(raw);validate_item(value,self.root)
        transcript=value.get('transcript') or {};provenance=transcript.get('provenance') or {};tail=transcript.get('tail_exclusion') or {}
        audio_info=value.get('audio') or {}
        audio_dep=audio_info.get('path')
        if audio_dep and not safe_path(self.root,audio_dep).is_file() and audio_info.get('sha256'):
            tomb='imports/podcast/audio/'+audio_info['sha256']+'.deleted.json'
            if safe_path(self.root,tomb).is_file():audio_dep=tomb
        names=[name for name in [audio_dep,provenance.get('raw_asr_path'),tail.get('audit_path'),(value.get('book') or {}).get('archive_path')] if name]
        dependencies=tuple((name,file_identity(safe_path(self.root,name))) for name in names)
        if file_identity(p)!=signature:raise ValueError('Import changed during validation; retry reading')
        cache[cache_key]=(validation_signature,dependencies,raw,digest(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()))
        return value

    @timed('sources')
    def imports(self,keys=None,*,db=None):
        items={}; versions={}; quarantine=[]; duplicates=0
        for system in library_storage.SYSTEMS:
            try: folder=safe_path(self.root,'imports/'+system)
            except ValueError as ex: quarantine.append({'file':system,'reason':str(ex)}); continue
            if not folder.exists(): continue
            if db is None:
                paths=folder.glob('*.json') if keys is None else {p for key in keys for p in folder.glob(key.split(':',1)[-1]+'*.json')}
                revisions=((p,None) for p in sorted(paths))
            else:
                revisions=library_storage.revisions(db,folder,system,keys)
            for p,raw in revisions:
                try:
                    if p.is_symlink(): raise ValueError('Symlink import denied')
                    if db is not None and raw is None:
                        # Keep the canonical validation error for oversized or non-regular imports.
                        if p.is_file():raise ValueError('Import too large')
                        raise IsADirectoryError(errno.EISDIR,os.strerror(errno.EISDIR),str(p))
                    v=self.load_import(p) if db is None else self.load_import(p,raw)
                    cache_key=str(p) if db is None else ('sqlite',str(p))
                    cached=self._import_cache.get(cache_key);rev=cached[3] if cached and len(cached)>3 else digest(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()); v['_revision']=rev
                    key=v['source']['system']+':'+v['id']; v['_key']=key
                    if keys is not None and key not in keys:continue
                    if key in versions: duplicates+=1
                    versions.setdefault(key, []).append(v)
                except Exception as ex: quarantine.append({'file':system+'/'+p.name,'reason':str(ex)})
        from transcript_evidence import select_revision
        import user_imports
        ledger=user_imports.load(self.root)
        return [user_imports.attach(select_revision(rows),ledger) for rows in versions.values()],quarantine,duplicates
    @timed('library')
    def view_items(self,keys=None,*,db=None):
        requested=keys
        items,q,d=self.imports(requested) if db is None else self.imports(requested,db=db)
        keys={i['_key'] for i in items}
        for event in self.events:
            if requested is not None and event['item'] not in requested:continue
            if event['item'] in keys or not event.get('source_snapshot'): continue
            saved=event['source_snapshot']
            if 'title' not in saved: continue
            restored=dict(saved); restored['_key']=event['item']; restored['_revision']=saved['revision']; restored['_source_unavailable']=True; restored['candidates']=[]
            restored['audio']=None
            items.append(restored); keys.add(event['item'])
        for item in items:
            item['_producer_candidates']={'present':'candidates' in item,'value':item.get('candidates',[])}
            item['candidates']=[dict(c) for c in item.get('candidates',[])]
            seen=set()
            for event in self.events:
                cid=event.get('candidate')
                if event['item']!=item['_key'] or not cid or cid in seen or 'source_candidate' not in event: continue
                seen.add(cid)
                saved=dict(event['source_candidate'])
                saved['_review_source']=event.get('source_snapshot')
                saved['_stale']=event['source_revision']!=item['_revision']
                item['candidates']=[c for c in item['candidates'] if c['id']!=cid]+[saved]
        return items,q,d
    def youdianyisi_loader(self):
        """Loader for youdianyisi_cards.generate: the same item view the Reader uses, so episodes carry their transcript status."""
        def load(root,key):
            items,_,_=self.view_items({key})
            item=next((i for i in add_context(items,self.root) if i['_key']==key),None)
            if item is None:raise ValueError('读不到这份内容：'+key)
            return item
        return load
    def history_reliable(self):
        return not any(x['file'].endswith('.json') for x in self.recovery)
    def ensure_writable(self):
        if not self.history_reliable(): raise ValueError('History damaged; read-only until recovered')
    @timed('state')
    def snapshot(self,library=False,*,db=None):
        items,q,d=self.view_items() if db is None else self.view_items(db=db)
        items=add_context(items,self.root,include_presentation=not library,include_analysis_details=not library)
        from podcast_reading import presentation
        # Projection belongs to the API response, not the immutable saved records.
        analyses=self.saved_analyses();frameworks=self.saved_frameworks()
        if runtime_mode.reading_enabled() and not library:
            from candidate_reading import cached_project as project
            for row in analyses:
                row['analysis']=project(row['analysis'],row['source_snapshot'],self.root)
        for row in [*analyses,*frameworks]:
            row['_presentation']=presentation(row['source_snapshot'],self.root)
        from editorial import current
        from daily_brief import build
        discovery=[i for i in items if not i.get('_discovery_hidden')]
        snapshot=current(discovery,data=self.root)
        refresh_status=self.refresh.status()
        from daily_brief import published
        snapshot=published(self.root,refresh_status.get('brief')) or snapshot
        from framework_knowledge import project as framework_knowledge
        knowledge=framework_knowledge(items,frameworks,self.root) if not library else None
        knowledge_revision=digest(json.dumps([[str(p),file_identity(p)] for p in sorted((self.root/'framework-relations').glob('*.json')) if not p.is_symlink()]+[[i['_key'],i['_revision'],[a['analysis_id'] for a in i.get('_analyses',[])]] for i in items]+[[f['framework_id'],f['framework_sha256']] for f in frameworks],sort_keys=True).encode())
        retracted=source_retraction.keys(self.root)
        if library:
            from library_reading import item_summary,saved_summary
            items=[item_summary(i) for i in items]
            analyses=[saved_summary(r) for r in analyses]
            frameworks=[saved_summary(r) for r in frameworks]
        return {'retracted_sources':sorted(retracted),'knowledge_revision':knowledge_revision,'framework_knowledge':knowledge,'operational':runtime_mode.operational(),'deep_fixture':os.environ.get('PERSONAL_INSIGHT_DEEP_FIXTURE')=='1','inventory':inventory(items,q,d),'podcast_jobs':__import__('podcast_jobs').statuses(self.root) if runtime_mode.operational() else [],'historical_featured':historical_featured(self.root,discovery) if runtime_mode.reading_enabled() else None,'deep_jobs':[__import__('candidate_clicks').public(j) for j in __import__('candidate_clicks').statuses(self.root)] if runtime_mode.reading_enabled() else [],'reading_pilot':__import__('candidate_reading').budget_status(self.root) if runtime_mode.reading_enabled() else None,'candidate':runtime_mode.reading_enabled(),'deep_v2':runtime_mode.deep_v2_enabled(),'context_provider':[] if runtime_mode.operational() else __import__('thinking_objective').context_provider(self.root)[0] if runtime_mode.reading_enabled() else [],'candidate_calls':len(list((self.root/'candidate/recovery-20261020/calls').glob('slot-*.json'))),'candidate_limit':6,'prior_candidate_calls':len(list((self.root/'candidate/calls').glob('slot-*.json'))),'refresh':refresh_status,'analysis_diagnostics':self.analysis_diagnostics(),'editorial':source_retraction.omit(snapshot,retracted,('picks',)),'daily_brief':build(discovery,snapshot,self.events if self.history_reliable() else [],retracted=retracted),'focus_brief':focus_brief_state(self.root,snapshot,refresh_status.get('brief'),discovery,retracted=retracted) if runtime_mode.focus_brief_enabled() else None,'saved_frameworks':frameworks,'saved_analyses':analyses,'items':items,'quarantine':q,'duplicates':d,'source_health':{'wechat_gap':'来源状态见刷新记录；空 Feed 不等于没有新发布','podcast_scope':'Publisher RSS 简介；未转录'},'version':len(self.events),'events':self.events,'recovery':self.recovery,'history_reliable':self.history_reliable()}
    def focus_active(self):
        import research_focus
        return runtime_mode.focus_brief_enabled() and runtime_mode.operational() and research_focus.load(self.root) is not None
    def focus_auto(self):
        """Called once at the end of a brief pass. Reuses a stored selection; never retries a failed snapshot on its own."""
        import focus_brief,research_focus
        if not self.focus_guard.acquire(False):return {'state':'BUSY'}
        try:
            state=json.loads(json.dumps(self.snapshot(),ensure_ascii=False,default=str))
            key=state['daily_brief'].get('publication_key')
            if not key:return {'state':'NO_SNAPSHOT'}
            rf=research_focus.load(self.root);gate=focus_brief.availability(self.root,key,rf_sha256=rf['_sha256'])
            if gate['has_selection']:return {'state':'REUSED','publication_key':key}
            if gate['needs_retry_confirmation']:return {'state':'FAILED','publication_key':key,'error':gate['last_error'] or ('上次调用被中断' if gate['interrupted'] else '上次调用未成功')}
            # 12-11 (user): nothing new to choose from -> keep the previous selection, no model call, no budget use.
            kept=focus_brief.carry_forward(state=state,data=self.root)
            if kept:return {'state':'REUSED_PREVIOUS','publication_key':key,'count':kept['selection']['count'],'from':kept['origin']['from_selection_id'],'reused_candidates':kept['pool']['count'],'new_candidates':0}
            if not gate['allowed']:return {'state':'BUDGET_EXHAUSTED','publication_key':key}
            try:record,_=focus_brief.generate(state=state,data=self.root)
            except focus_brief.FocusCallFailed as ex:return {'state':'FAILED','publication_key':key,'status':ex.status,'error':str(ex)[:200]}
            except focus_brief.FocusRefused as ex:return {'state':'FAILED','publication_key':key,'error':str(ex)[:200]}
            return {'state':'SELECTED','publication_key':key,'count':record['selection']['count'],'usage':record['usage'],'reused_candidates':record['pool'].get('reused_candidates',0),'new_candidates':record['pool'].get('new_candidates',record['pool']['count'])}
        finally:self.focus_guard.release()
    def focus_generate(self,payload):
        """Explicit Focus selection or retry for the published snapshot: one subscription call."""
        import focus_brief
        if not self.focus_guard.acquire(False):raise RefreshBusy('Focus 正在生成，请等待。')
        try:
            if self.refresh.active:raise RefreshBusy('简报正在更新；请在快照发布后再生成 Focus。')
            state=json.loads(json.dumps(self.snapshot(),ensure_ascii=False,default=str))  # same full state the CLI reads
            if payload.get('publication_key')!=state['daily_brief']['publication_key']:raise Conflict('已发布快照已变化；请刷新后再决定是否生成。')
            try:record,path=focus_brief.generate(state=state,data=self.root,retry=payload.get('retry') is True)
            except focus_brief.FocusCallFailed as ex:
                return {'status':ex.status,'message':'调用未成功，已记录且未自动重试。'+('额度或频率受限，请稍后再显式重试。' if ex.status=='QUOTA_OR_RATE_LIMIT' else ''),'run':Path(ex.run).name}
            return {'status':'SUCCESS','selection_id':record['selection_id'],'publication_key':record['publication_key'],'count':record['selection']['count'],'usage':record['usage']}
        finally:self.focus_guard.release()
    def library_read(self,read,requested=None):
        from storage.research import using
        root=getattr(self,'root',None)
        choice=requested or (library_storage.backend(root) if root is not None else 'json')
        if choice=='json':
            with stage('storage_json'):return read(None,('json',None))
        recovery=getattr(self,'_mirror_recovery',None)
        if recovery is not None and recovery.running():
            with stage('storage_fallback_recovering'):return read(None,('fallback','recovering'))
        projection_failed=False
        with stage('storage_check'),library_storage.checked(root) as (db,reason,identity):
            if db is not None:
                try:
                    with stage('storage_sqlite'),using(root,db):return read(db,('sqlite',identity))
                except sqlite3.Error:
                    projection_failed=True
                    reason='unavailable'
        if recovery is not None:
            if projection_failed:recovery.failed_identity=identity
            if reason=='stale':recovery.schedule()
        if reason=='missing' and not getattr(self,'_library_bootstrap_attempted',False):
            self._library_bootstrap_attempted=True
            try:
                library_storage.rebuild(root,missing_only=True)
                self.invalidate_storage_cache()
            except (OSError,ValueError,sqlite3.Error) as ex:
                library_storage.log.warning('Library SQLite initialization failed (%s)',type(ex).__name__)
        with stage('storage_fallback_'+reason):return read(None,('fallback',reason))

    def research_read(self,read,backend=None):
        return self.library_read(lambda db,_:read(),backend)

    def library_state(self,token,*,backend=None,agent_test=False):
        return self.library_read(lambda db,key:self._library_state(token,db,key,agent_test=agent_test),backend)

    def _library_state(self,token,db,storage_key,*,agent_test=False):
        """Library snapshot reused while its recorded inputs, in-memory state and publication windows hold."""
        from datetime import datetime,timezone
        from daily_brief import WINDOW,instant
        active=self.refresh.active
        memory_key=[len(self.events),len(self.recovery),json.dumps(active,sort_keys=True,ensure_ascii=False,default=str) if active else None,token,storage_key]
        favorites=source_favorites.visible(self.root,agent_test=agent_test)
        memory_key.extend((agent_test, sorted(source_retraction.keys(self.root)), favorites))
        with stage('freshness'):entry=self.library_cache.get(self.root,memory_key,datetime.now(timezone.utc))
        if entry:return entry,'hit'
        def make():
            snapshot=self.snapshot(library=True) if db is None else self.snapshot(library=True,db=db)
            value={**snapshot,'csrf':token,'favorites':favorites}
            from podcast_policy import effective_at
            instants=[instant(effective_at(i['source'])) for i in value['items']]
            instants+=[instant((value.get(k) or {}).get('generated_at')) for k in ('editorial','daily_brief')]
            return value,instants
        with stage('build'):entry=self.library_cache.build(self.root,memory_key,make,lambda instants:state_freshness.valid_until(instants,WINDOW,datetime.now(timezone.utc)))
        return entry,'miss'
    @timed('saved_analyses')
    def saved_analyses(self):
        folder=safe_path(self.root,'workspace/saved-analyses')
        rows=[]
        for p in sorted(folder.glob('*.json')):
            if p.is_symlink(): continue
            try:
                row=json.loads(p.read_text())
                if p.stem!=row['analysis']['analysis_id'] or row['status']!='SAVED' or row['user_confirmed'] is not False: continue
                if digest(row['source_snapshot']['content']['text'].encode())!=row['source_snapshot']['content']['sha256'] or digest(json.dumps(row['analysis'],sort_keys=True,ensure_ascii=False).encode())!=row.get('analysis_sha256'):continue
                rows.append(row)
            except (KeyError,ValueError,OSError):continue
        tests=self.test_artifacts()
        return self.with_lifecycle('analysis',[self.mark_test(r,tests.get(r['analysis']['analysis_id'])) for r in rows],lambda r:r['analysis']['analysis_id'])
    @staticmethod
    def mark_test(row,entry):
        # An entry naming `saved_at` covers only that saved instance, so a later user save of the same version is not mislabelled.
        return {**row,'_test_artifact':entry} if entry and entry.get('saved_at') in (None,row.get('saved_at')) else row
    def lifecycle(self):
        """Append-only archive/restore/remove log; the last event per saved object wins."""
        p=safe_path(self.root,'workspace/saved-lifecycle.jsonl');state={}
        if p.is_file() and not p.is_symlink():
            for line in p.read_text().splitlines():
                try:e=json.loads(line)
                except ValueError:continue
                if isinstance(e,dict) and e.get('kind') in ('analysis','framework') and e.get('action') in ('archive','restore','remove'):state[(e['kind'],e.get('id'))]=e
        return state
    def with_lifecycle(self,kind,rows,key):
        state=self.lifecycle()
        return [{**r,'_archived':{'at':state[(kind,key(r))]['at']}} if state.get((kind,key(r)),{}).get('action')=='archive' else r for r in rows]
    def framework_references(self,framework_id):
        node='saved:'+framework_id;refs=[]
        for p in sorted(safe_path(self.root,'framework-relations').glob('*.json')):
            if p.is_symlink():continue
            if node in p.read_text():refs.append(p.name)
        return refs
    def saved_lifecycle(self,payload):
        """Archive, restore or remove one Saved object. Removing never deletes the generated analysis it came from."""
        with self.lock:
            self.ensure_writable()
            kind,sid,action=payload.get('kind'),payload.get('id'),payload.get('action')
            if kind not in ('analysis','framework') or action not in ('archive','restore','remove') or not isinstance(sid,str) or not re.fullmatch(r'[a-f0-9]{64}',sid):raise ValueError('Invalid saved lifecycle request')
            rows=self.saved_analyses() if kind=='analysis' else self.saved_frameworks()
            row=next((r for r in rows if (r['analysis']['analysis_id'] if kind=='analysis' else r['framework_id'])==sid),None)
            if row is None:raise ValueError('Saved object not found')
            archived='_archived' in row
            if (action=='archive' and archived) or (action=='restore' and not archived):return {'kind':kind,'id':sid,'action':action,'reused':True}
            folder='workspace/saved-analyses/' if kind=='analysis' else 'workspace/saved-frameworks/'
            if action=='remove':
                if payload.get('confirm')!=sid:raise ValueError('Removal requires explicit confirmation of this item')
                refs=self.framework_references(sid) if kind=='framework' else []
                if refs:raise Conflict('This Framework is referenced by '+str(len(refs))+' relation file(s); archive it instead of removing it')
                removed=safe_path(self.root,'workspace/saved-removed');removed.mkdir(exist_ok=True)
                os.replace(safe_path(self.root,folder+sid+'.json'),removed/(kind+'-'+sid+'.'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'.json'))
            e={'schema_version':'saved-lifecycle-v1','kind':kind,'id':sid,'action':action,'at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'origin':payload.get('origin') if payload.get('origin') in ('READER_UI','AGENT_TEST') else 'API'}
            with open(safe_path(self.root,'workspace/saved-lifecycle.jsonl'),'a') as f:f.write(json.dumps(e,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
            return {**e,'reused':False}
    def save_analysis(self,payload):
        with self.lock:
            self.ensure_writable()
            aid=payload.get('analysis_id','')
            if not isinstance(aid,str) or not re.fullmatch(r'[a-f0-9]{64}',aid):raise ValueError('Invalid analysis identity')
            items,_,_=self.imports() if runtime_mode.reading_enabled() else self.view_items();item=next((x for x in items if x['_key']==payload.get('item')),None)
            if not item or item['_revision']!=payload.get('source_revision'):raise Conflict('Source revision changed')
            analysis=next((x for x in available_analyses(item,self.root) if x['analysis_id']==aid),None)
            if analysis is None:raise ValueError('Analysis version unavailable; cannot save client-supplied text')
            if runtime_mode.reading_enabled():
                from candidate_reading import project
                if project(analysis,item,self.root).get('status') in ('REJECTED','READ_ONLY_NOT_ADOPTED'):raise ValueError('Read-only or rejected Candidate cannot be saved')
            path=safe_path(self.root,'workspace/saved-analyses/'+aid+'.json')
            if path.exists():return {'saved':json.loads(path.read_text()),'reused':True}
            path.parent.mkdir(exist_ok=True)
            # Save the canonical import, not the Reader view: view fields (e.g. `candidates`) would make the
            # snapshot disagree with the bound source revision. Older saved records are left as they are.
            canonical=next((i for i in self.imports()[0] if i['_key']==item['_key']),None)
            snapshot={k:v for k,v in (canonical or {}).items() if not k.startswith('_')}
            from source_locations import revision as source_revision
            if not canonical or source_revision(snapshot)!=item['_revision']:raise Conflict('Source revision changed')
            row={'schema_version':'saved-analysis-v1','status':'SAVED','user_confirmed':False,'saved_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'item':item['_key'],'source_revision':item['_revision'],'source_snapshot':snapshot,'analysis':analysis,'analysis_sha256':digest(json.dumps(analysis,sort_keys=True,ensure_ascii=False).encode())}
            temporary=safe_path(self.root,'workspace/saved-analyses/'+aid+'.'+secrets.token_hex(6)+'.tmp')
            with open(temporary,'x') as f:json.dump(row,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
            os.replace(temporary,path)
            fd=os.open(path.parent,os.O_RDONLY);os.fsync(fd);os.close(fd)
            return {'saved':row,'reused':False}
    def analysis_diagnostics(self):
        result={}
        for p in safe_path(self.root,'analysis-diagnostics').glob('*.json'):
            if p.is_symlink():continue
            try:
                row=json.loads(p.read_text())
                if p.stem==row['analysis_id']:result[p.stem]=row
            except (KeyError,ValueError,OSError):continue
        return result
    @timed('saved_frameworks')
    def saved_frameworks(self):
        folder=safe_path(self.root,'workspace/saved-frameworks');rows=[]
        for p in sorted(folder.glob('*.json')):
            if p.is_symlink():continue
            try:
                row=json.loads(p.read_text())
                if row['framework_id']==p.stem and row['status']=='SAVED' and row['user_confirmed'] is False and digest(json.dumps(row['framework'],sort_keys=True,ensure_ascii=False).encode())==row['framework_sha256']:rows.append(row)
            except (KeyError,ValueError,OSError,TypeError):continue
        tests=self.test_artifacts()
        return self.with_lifecycle('framework',[self.mark_test(r,tests.get(r['framework_id'])) for r in rows],lambda r:r['framework_id'])
    def test_artifacts(self):
        p=safe_path(self.root,'workspace/test-artifacts.json')
        if not p.is_file() or p.is_symlink():return {}
        try:v=json.loads(p.read_text())
        except ValueError:return {}
        return {e['id']:{k:e.get(k) for k in ('actor','recorded_at','reason','saved_at')} for e in v.get('entries',[]) if e.get('kind') in ('saved_framework','saved_analysis') and e.get('user_decision') is False}
    def save_framework(self,payload):
        with self.lock:
            self.ensure_writable();aid=payload.get('analysis_id')
            rows=self.saved_analyses();parent=next((s for s in rows if s['analysis']['analysis_id']==aid),None)
            if parent is None:
                items,_,_=self.view_items();item=next((i for i in items if i['_key']==payload.get('item')),None)
                if not item or item['_revision']!=payload.get('source_revision'):raise Conflict('Source revision changed')
                a=next((a for a in available_analyses(item,self.root) if a['analysis_id']==aid),None)
                if not a:raise ValueError('Analysis unavailable')
                canonical=next((i for i in self.imports([item['_key']])[0] if i['_key']==item['_key']),item)
                parent={'item':item['_key'],'source_snapshot':{k:v for k,v in canonical.items() if not k.startswith('_')},'analysis':a}
            a=parent['analysis'];f=a.get('transferable_framework',{})
            if a.get('schema_version') in ('shared-intelligence-v1','shared-intelligence-v2'):
                if a.get('status')!='SUCCESS' or a.get('read_only'):raise ValueError('Read-only research cannot be saved')
                if a['schema_version']=='shared-intelligence-v2':from shared_intelligence_v2 import validate_record
                else:from shared_intelligence import validate_record
                validate_record(a,parent['source_snapshot'])
                candidate=next((m for m in a['methods'] if m['id']==payload.get('candidate_id')),None)
                if candidate is None:raise ValueError('Explicit shared framework identity required')
                f={**candidate,'status':'PROPOSED','method_contract':a['schema_version']}
            if a.get('schema_version')=='deep-reader-v2':
                if a.get('status')!='SUCCESS' or a.get('read_only'):raise ValueError('Read-only research cannot be saved')
                import deep_reader_v2 as drv2
                bound=next((i for i in add_context(self.imports()[0],self.root) if i['_key']==parent['item']),None)
                if bound is None:raise Conflict('Source unavailable')
                drv2.validate_record(a,bound)
                cid=payload.get('candidate_id')
                if isinstance(cid,str) and cid.startswith('lens:') and cid[5:].isdigit() and int(cid[5:])<len(a['lenses']):f=drv2.lens_framework(a,int(cid[5:]))
                elif cid!='framework':raise ValueError('Explicit Deep v2 lens or framework identity required')
            if a.get('schema_version')=='deep-intelligence-v2':
                from deep_intelligence_v2 import as_saved_framework
                candidate=next((m for m in a['method_candidates'] if m['id']==payload.get('candidate_id')),None)
                if candidate is None:raise ValueError('Explicit v2 method candidate identity required')
                f=as_saved_framework(candidate)
            if runtime_mode.reading_enabled() and a.get('interface_version'):
                from candidate_reading import project
                source=next((i for i in self.imports()[0] if i['_key']==parent['item']),parent['source_snapshot'])
                if project(a,source,self.root).get('status')=='REJECTED':raise ValueError('Rejected Candidate cannot become a saved framework')
            if f.get('status')!='PROPOSED':raise ValueError('NONE: no framework candidate to save')
            fid=digest(json.dumps([aid,f],sort_keys=True,ensure_ascii=False).encode());path=safe_path(self.root,'workspace/saved-frameworks/'+fid+'.json')
            if path.exists():return {'framework':json.loads(path.read_text()),'reused':True}
            path.parent.mkdir(exist_ok=True)
            origin=payload.get('save_origin') if payload.get('save_origin') in ('READER_UI',) else 'API'
            row={'schema_version':'saved-framework-v1','save_origin':origin,'framework_id':fid,'parent_analysis_id':aid,'parent_analysis':a,'framework':f,'framework_sha256':digest(json.dumps(f,sort_keys=True,ensure_ascii=False).encode()),'source_snapshot':parent['source_snapshot'],'item':parent['item'],'saved_at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'status':'SAVED','user_confirmed':False}
            self.write_derived(path,row);return {'framework':row,'reused':False}
    def write_derived(self,path,row):
        temporary=path.with_suffix('.'+secrets.token_hex(6)+'.tmp')
        with open(temporary,'x') as f:json.dump(row,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(temporary,path)
        fd=os.open(path.parent,os.O_RDONLY);os.fsync(fd);os.close(fd)
    def export_analysis(self,payload):
        from knowledge_export import render
        with self.lock:
            self.ensure_writable();fid=payload.get('framework_id')
            row=next((x for x in self.saved_frameworks() if x['framework_id']==fid),None) if fid else next((x for x in self.saved_analyses() if x['analysis']['analysis_id']==payload.get('analysis_id')),None)
            if row is None:raise ValueError('Only explicitly saved analyses/frameworks can export')
            aid=row.get('parent_analysis_id') or row['analysis']['analysis_id'];markdown=render(row,framework_only=bool(fid),diagnostic=self.analysis_diagnostics().get(aid));version=digest(markdown.encode())[:12];sid=row['framework_id'] if fid else row['analysis']['analysis_id'];folder=safe_path(self.root,'exports/knowledge');folder.mkdir(parents=True,exist_ok=True)
            name=('framework-' if fid else 'analysis-')+sid[:20]+'-'+version+'.md';path=safe_path(self.root,'exports/knowledge/'+name)
            if path.exists() and path.read_text()!=markdown:
                name=name[:-3]+'--'+secrets.token_hex(4)+'.md';path=safe_path(self.root,'exports/knowledge/'+name)
            if not path.exists():
                with open(path,'x') as f:f.write(markdown);f.flush();os.fsync(f.fileno())
            return {'file':'exports/knowledge/'+name,'url':'/api/knowledge-export/'+name,'markdown':markdown,'sha256':digest(markdown.encode()),'status':'SAVED','user_confirmed':False}
    # 12-06: the search corpus (sources + context + analyses + Saved) took ~0.9 s to rebuild on every keystroke while the matching itself
    # takes ~0.1 s. It is now built once and reused until something it reads changes: the event log grows, or a file is added/replaced
    # in one of the folders it reads (directory mtimes, one level deep), or SEARCH_TTL passes as a safety net.
    SEARCH_TTL=300
    SEARCH_DIRS=('imports','imports/wechat','imports/rss','imports/podcast','imports/book','youdianyisi','youdianyisi/cards','reading-records','editorial','focus-brief/selections','exports/knowledge')
    def _search_signature(self):
        marks=[]
        for rel in self.SEARCH_DIRS:
            p=self.root/rel
            try:marks.append(p.stat().st_mtime_ns)
            except OSError:marks.append(0)
        return (len(getattr(self,'events',())),tuple(marks))
    def _search_corpus(self,db=None,storage_key=None):
        sig=(self._search_signature(),storage_key);now=time.monotonic();c=getattr(self,'_search_cache',None)
        if c and c[0]==sig and now-c[1]<self.SEARCH_TTL and (not storage_key or storage_key[0]!='fallback'):return c[2]
        items,_,_=self.view_items() if db is None else self.view_items(db=db)
        items=add_context(items,self.root,include_presentation=False)
        analyses=self.saved_analyses()
        if runtime_mode.reading_enabled():
            from candidate_reading import cached_project as project
            for row in analyses:
                row['analysis']=project(row['analysis'],row['source_snapshot'],self.root)
        corpus={'items':items,'saved_analyses':analyses,'saved_frameworks':self.saved_frameworks()}
        self._search_cache=(sig,now,corpus);return corpus
    @timed('search')
    def search(self,query,filters=None,*,backend=None,agent_test=False):
        from content_search import search
        # Search consumes sources, analyses and Saved, not the full Reader UI,
        # image manifests, job diagnostics, refresh history or Daily Brief.
        def run(db,key):
            favorites=source_favorites.visible(self.root,agent_test=agent_test) if hasattr(self,'root') else {}
            return search(self._search_corpus(db,key),query,filters,favorite_keys=favorites)
        return self.library_read(run,backend)
    def book_collection(self):
        from book_intake import maps
        from framework_knowledge import digest as node_digest
        from datetime import datetime,timezone
        books=maps(self.root)
        keys=[c['item'] for b in books for c in b['chapters']]
        items,_,_=self.imports(keys);sources={i['_key']:i for i in items}
        for b in books:
            # The archived original is written once at import, so its time is the import date the mixed Library sorts by.
            original=self.root/'books'/'originals'/(b['edition_sha256']+('.pdf' if b.get('format')=='pdf' else '.epub'))
            b['imported_at']=datetime.fromtimestamp(original.stat().st_mtime,timezone.utc).isoformat() if original.is_file() else None
            for c in b['chapters']:
                i=sources.get(c['item']);c['available']=bool(i and i['book']['edition_sha256']==b['edition_sha256'])
                if c['available']:c.update(source_revision=i['_revision'],node_version=node_digest(i['book']))
        return books

    def application_context(self,payload,with_question=False,*,origin=None):
        from application_context import prepare
        from insight_view import add_context
        ref={k:payload.get(k) for k in ('id','version','source_revision')}
        saved=self.saved_frameworks();items=[]
        if str(ref['id']).startswith('method:') or str(ref['id']).startswith('saved:'):
            key=payload.get('item');self.validate_reader_key(key)
            items,_,_=self.imports([key]);items=add_context(items,self.root,include_presentation=False)
        if with_question and not isinstance(payload.get('question'),str):raise ValueError('Question is required')
        return prepare(items,saved,ref,payload.get('question') if with_question else None,origin=origin)

    def invalidate_storage_cache(self):
        self._storage_cache=None
    def _database_status(self):
        recovery=getattr(self,'_mirror_recovery',None)
        choice=library_storage.backend(self.root)
        if recovery is not None and recovery.running():
            return {'storage_backend':choice,'database_state':'recovering','database_bytes':0}
        state=library_storage.status(self.root)
        if choice=='sqlite' and recovery is not None:
            if state['database_state']=='stale':
                recovery.schedule()
                if recovery.running():state['database_state']='recovering'
            elif state['database_state']=='current' and recovery.failed_identity is not None:
                if recovery.failed_identity==library_storage.current_identity(self.root):
                    state['database_state']='unavailable'
                else:
                    recovery.failed_identity=None
        return state
    def storage(self,refresh=False):
        import storage_cleanup
        with self.lock:
            if not refresh and getattr(self,'_storage_cache',None) is not None:
                return {**self._storage_cache,**self._database_status()}
            summary=storage_cleanup.storage_summary(self.root)
            self._storage_cache=summary
            return {**summary,**self._database_status()}
    def configure_storage(self,payload):
        with self.lock:
            self.ensure_writable()
            if self.refresh.active:raise RefreshBusy('请等待更新完成。')
            if payload.get('action')=='rebuild':
                try:
                    library_storage.rebuild(self.root)
                    self.invalidate_storage_cache()
                except (OSError,ValueError,sqlite3.Error) as ex:
                    library_storage.log.warning('Library SQLite rebuild failed (%s)',type(ex).__name__)
                    raise ValueError('数据库重建失败，请稍后再试。') from ex
            else:
                from reader_settings import set_storage_backend
                set_storage_backend(self.root,payload.get('storage_backend'))
            return self._database_status()
    def clean_storage(self,payload):
        import storage_cleanup
        category=payload.get('category');confirm=payload.get('confirm') is True
        if not isinstance(category,str) or not category:raise ValueError('请指定要清理的存储分类')
        if category=='library_text':
            if not self.refresh.guard.acquire(False):
                raise RefreshBusy('正在刷新，请等待完成后再清理。')
            try:
                with self.lock:
                    self.ensure_writable()
                    result=storage_cleanup.clean_category(self.root,category,confirm=confirm,preview_id=payload.get('preview_id'))
                    if confirm:
                        self._import_cache.clear()
                        self.library_cache=state_freshness.Cache()
                        self._storage_cache=storage_cleanup.storage_summary(self.root)
                        result['storage']={**self._storage_cache,**self._database_status()}
                    return result
            finally:
                self.refresh.guard.release()
        if self.refresh.active:raise RefreshBusy('正在刷新，请等待完成后再清理。')
        if confirm:
            with self.lock:
                self.ensure_writable()
                out=storage_cleanup.clean_category(self.root,category,confirm=True,active_refresh_id=(self.refresh.active or {}).get('id'))
                if category=='podcast_audio':
                    self._import_cache.clear()
                    self.library_cache=state_freshness.Cache()
                self._storage_cache=storage_cleanup.storage_summary(self.root)
                return {**out,'storage':{**self._storage_cache,**self._database_status()}}
        return storage_cleanup.clean_category(self.root,category,confirm=False,active_refresh_id=(self.refresh.active or {}).get('id'))
    def validate_reader_key(self,key):
        if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}:[A-Za-z0-9_-]{1,120}',key):raise ValueError('Invalid Reader identity')
    @timed('presentation')
    def presentation(self,requests):
        if not isinstance(requests,list) or not 0<len(requests)<=50:raise ValueError('Presentation batch must contain 1–50 identities')
        for row in requests:
            if not isinstance(row,dict):raise ValueError('Invalid presentation identity')
            self.validate_reader_key(row.get('key'))
            if not isinstance(row.get('revision'),str):raise ValueError('Missing source revision')
        expected={r['key']:r['revision'] for r in requests};items,_,_=self.view_items(set(expected))
        from candidate_media import project
        result=[]
        for item in items:
            if item['_revision']!=expected[item['_key']]:continue
            project(item,self.root)
            result.append({k:item[k] for k in ('_key','_revision','_cover','_channel_logo','_podcast_artwork') if k in item})
        return result
    @timed('reader')
    def reader(self,query,*,backend=None):
        key=query.get('item');self.validate_reader_key(key)
        return self.library_read(lambda db,_:self._reader(query,key,db),backend)
    def _reader(self,query,key,db):
        items,_,_=self.view_items({key}) if db is None else self.view_items({key},db=db)
        item=next((i for i in items if i['_key']==key),None)
        if item and query.get('revision') and item['_revision']!=query['revision']:raise Conflict('Source revision changed')
        analyses=[r for r in self.saved_analyses() if r['item']==key]
        frameworks=[r for r in self.saved_frameworks() if r['item']==key]
        if not item and not analyses and not frameworks:raise ValueError('Reader source unavailable')
        if item:item=add_context([item],self.root)[0]
        from candidate_reading import cached_project
        from podcast_reading import presentation
        for row in analyses:
            row['analysis']=cached_project(row['analysis'],row['source_snapshot'],self.root)
        for row in [*analyses,*frameworks]:row['_presentation']=presentation(row['source_snapshot'],self.root)
        from library_reading import share_snapshot_fields
        return {'item':item,'saved_analyses':[share_snapshot_fields(r,item) for r in analyses],'saved_frameworks':[share_snapshot_fields(r,item) for r in frameworks]}
    def mechanism_graph(self):
        """Question → mechanism → source graph; read only."""
        import mechanism_graph as mg,research_focus
        items,_,_=self.view_items();items=add_context(items,self.root,include_presentation=False);rf=research_focus.load(self.root) or {}
        return mg.graph(self.root,items,self.saved_frameworks(),self.saved_analyses(),rf.get('questions') or [])
    def mechanism_links(self,action,payload):
        # Generate is the explicit model call (fit, then links only when the material fits); Review records a decision. Both append-only.
        import mechanism_graph as mg
        item=payload.get('item','')
        if action=='GENERATE':
            self.ensure_writable()
            model,invoke=self.semantic_route()
            if not model['available']:raise ValueError((model.get('message') or '模型不可用。')+' 没有改用其他模型。')
            items,_,_=self.view_items();items=add_context(items,self.root,include_presentation=False)
            by='AGENT_TEST' if payload.get('initiated_by')=='AGENT_TEST' else 'USER_ACTION'
            row=mg.generate(self.root,items,self.saved_frameworks(),self.saved_analyses(),item,invoke,{k:v for k,v in model.items() if k in ('provider','model','effort','label')},fit_only=payload.get('fit_only') is True,initiated_by=by)
            outcome={'kind':row['kind'],'run_id':row['run_id'],'fit':row['fit']['fit'],'reason':row['fit']['reason'],'links':len(row['links'])}
        else:
            with self.lock:
                self.ensure_writable()
                row=mg.review(self.root,item,payload.get('run_id'),payload.get('link_id'),payload.get('decision'),'AGENT_TEST' if payload.get('initiated_by')=='AGENT_TEST' else 'USER_ACTION')
            outcome={'kind':'REVIEW','decision':row['decision']}
        return {'outcome':outcome,'graph':self.mechanism_graph()}
    def framework_knowledge(self):
        from framework_knowledge import project
        items,_,_=self.view_items()
        return project(add_context(items,self.root,include_presentation=False),self.saved_frameworks(),self.root)
    def semantic_route(self):
        """The configured Deep v2 model route (Codex / Luna, no fallback), or the labelled offline fixture when explicitly enabled."""
        import connection_semantic as cs,model_backend as mb
        from datetime import datetime,timezone
        if os.environ.get('PERSONAL_INSIGHT_SEMANTIC_FIXTURE')=='1':
            return {'provider':'fixture','model':'deterministic-fixture-v1','available':True,'label':'测试夹具（不是模型）'},cs.fixture
        # The model comes from Settings. An unavailable one is reported, never swapped for another.
        from reader_settings import load
        import model_routes as mr
        choice=mr.canon(load(self.root).get('connections_model') or mr.default('connections',root=self.root));config=mr.config(choice,'connections')
        cached=getattr(self,'_semantic_capability',None)
        if config['provider']=='agy-cli':
            cap=mb.deep_capability(self.root,config['model'])
        else:
            if not cached or cached[2]!=choice or time.time()-cached[0]>300:
                if choice=='deepseek':
                    auth=mr.authorization(self.root,only=('deepseek',))[choice]
                    cap={'available':auth['ok'],'status':'READY' if auth['ok'] else 'UNAVAILABLE','message':auth['message']}
                else:
                    cap=mb.deep_capability(self.root,config['model'])
                cached=self._semantic_capability=(time.time(),cap,choice)
            cap=cached[1]
        usage={}
        def invoke(prompt,schema,req):
            run=self.root/'connection-semantic'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+req['prompt_sha256'][:8])
            invoke.receipt['run']=run.name
            from candidate_provider import invoke as route
            try:return route(prompt,schema,{**config,'analysis_strategy':'connection-comparison','user_click':True},run,data=self.root)
            finally:
                p=run/'execution.json'
                if p.is_file():usage.update(json.loads(p.read_text()).get('usage') or {})
        invoke.usage=usage;invoke.receipt={}
        return {**config,'available':cap.get('available',False),'status':cap.get('status'),'message':cap.get('message'),'label':mr.LABEL[choice]},invoke
    def connections(self,item,action=None,payload=None):
        # Find / Refresh are local; Semantic is the one explicit model call; Review records a decision. All append-only.
        import connection_discovery as cd,connection_semantic as cs
        from framework_knowledge import project
        items,_,_=self.view_items();items=add_context(items,self.root,include_presentation=False);saved=self.saved_frameworks()
        if not any(x['_key']==item for x in items):raise ValueError('Unknown item')
        knowledge=project(items,saved,self.root);outcome=None
        model,invoke=self.semantic_route() if action in (None,'SEMANTIC') else (None,None)
        if action in ('FIND','REFRESH','REVIEW','REVALIDATE'):
            with self.lock:
                self.ensure_writable()
                if action=='FIND':outcome=cd.find(self.root,items,saved,knowledge,item)
                elif action=='REFRESH':outcome=cd.refresh(self.root,items,saved,knowledge,item)
                elif action=='REVALIDATE':
                    row=cd.append(self.root,cs.revalidate(self.root,items,saved,item,payload.get('run_id'),payload.get('initiated_by') or 'USER_ACTION'))
                    outcome={'kind':'REVALIDATE','changed':True,'run_id':row['run_id'],'provider':row['model'].get('provider')}
                else:r=cs.review(self.root,items,saved,knowledge,item,payload.get('run_id'),payload.get('pair_id'),payload.get('decision'));outcome={'kind':'REVIEW','changed':True,'decision':r['decision'],'relation_id':r['relation_id']}
            if action=='REVIEW':knowledge=project(items,saved,self.root)
        elif action=='SEMANTIC':
            self.ensure_writable()
            if not model['available']:raise ValueError((model.get('message') or '模型不可用。')+' 没有改用其他模型。')
            ids=payload.get('candidates') or []
            if not isinstance(ids,list) or not 0<len(ids)<=cs.MAX_PAIRS:raise ValueError(f'请选择 1–{cs.MAX_PAIRS} 条线索。')
            row=cs.compare(self.root,items,saved,item,ids,invoke,{k:v for k,v in model.items() if k in ('provider','model','effort','label')})
            row['usage']=dict(getattr(invoke,'usage',{}) or {})
            with self.lock:cd.append(self.root,row)
            outcome={'kind':'SEMANTIC','changed':True,'run_id':row['run_id'],'provider':model['provider']}
        return cd.view(self.root,items,saved,knowledge,item,outcome,model if model else self.semantic_route()[0])
    def mutate(self,payload):
        with self.lock:
            self.ensure_writable()
            if type(payload.get('version'))!=int or payload['version']!=len(self.events): raise Conflict('State changed; refresh before saving')
            items,_,_=self.view_items(); item=next((x for x in items if x['_key']==payload.get('item')),None)
            if not item: raise ValueError('Unknown item')
            if payload.get('source_revision')!=item['_revision']: raise Conflict('Source import changed; refresh and inspect before saving')
            action=payload.get('action')
            if action not in ('feedback','reading_feedback','challenge','revise','confirm','reject','reopen','create'): raise ValueError('Invalid action')
            candidate=payload.get('candidate')
            if action=='create':
                refs=payload.get('evidence_ids',[])
                if not isinstance(refs,list) or not refs or any(x not in [e['id'] for e in item['evidence']] for x in refs): raise ValueError('Select valid source evidence')
                candidate='user-'+secrets.token_hex(8)
                item['candidates'].append({'id':candidate,'text':payload.get('text',''),'evidence_ids':refs,'counterarguments':[],'limitations':['User-authored candidate; inspect the evidence before confirmation.']})
            if action not in ('feedback','reading_feedback') and candidate not in [x['id'] for x in item.get('candidates',[])]: raise ValueError('Unknown candidate')
            text=payload.get('text','')
            if not isinstance(text,str) or len(text)>10000: raise ValueError('Invalid text')
            if action in ('create','revise') and not text.strip(): raise ValueError('Claim cannot be empty')
            if action=='confirm' and not next(c for c in item['candidates'] if c['id']==candidate)['evidence_ids']: raise ValueError('Evidence required for confirmation')
            if action=='feedback' and text not in ('unread','reading','read','saved','interested','not_interested','interest_reset'): raise ValueError('Invalid feedback')
            if action=='reading_feedback':
                if not runtime_mode.reading_enabled() or text not in ('useful','confusing','substantive_error') or candidate is not None:raise ValueError('Invalid Candidate reading feedback')
                if not any(a['analysis_id']==payload.get('analysis_id') for a in available_analyses(item,self.root)):raise ValueError('Unknown analysis')
            e={'version':len(self.events)+1,'item':item['_key'],'source_revision':item['_revision'],'source_title':item['title'],'candidate':candidate,'action':action,'text':text,'at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
            if action=='reading_feedback':e.update(analysis_id=payload['analysis_id'],knowledge_promotion=False)
            if candidate:
                c=next(x for x in item['candidates'] if x['id']==candidate)
                chosen=c.get('_review_source') or {'revision':item['_revision'],'content':item['content'],'evidence':item['evidence'],'transcript':item.get('transcript'),'audio':item.get('audio'),'source':item['source'],**{k:item[k] for k in ('title','kind','id','schema_version','access','recommendation','processing')}}
                e['source_candidate']={k:v for k,v in c.items() if not k.startswith('_')}
                e['source_snapshot']=chosen
                e['source_revision']=chosen['revision']
                e['source_title']=chosen['title']
                e['source_content_sha256']=chosen['content']['sha256']
                e['evidence']=[x for x in chosen['evidence'] if x['id'] in c['evidence_ids']]
            path=safe_path(self.root,f'workspace/events/{e["version"]:010d}.json'); tmp=path.with_suffix('.'+secrets.token_hex(6)+'.tmp')
            with open(tmp,'x') as f: json.dump(e,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
            if path.exists(): raise Conflict('Event already exists')
            os.replace(tmp,path)
            fd=os.open(self.log,os.O_RDONLY); os.fsync(fd); os.close(fd)
            self.events.append(e); return e
    def export(self,payload):
        with self.lock:
            self.ensure_writable()
            if payload.get('version')!=len(self.events): raise Conflict('State changed; refresh')
            events=[e for e in self.events if e['item']==payload.get('item') and e.get('candidate')==payload.get('candidate')]
            if not events or events[-1]['action']!='confirm': raise ValueError('Explicit current confirmation required')
            e=events[-1]; text=next((x['text'] for x in reversed(events) if x['action']=='revise'),e['source_candidate']['text'])
            folder=safe_path(self.root,'exports'); folder.mkdir(exist_ok=True)
            filename=f'insight-{e["version"]}-{secrets.token_hex(6)}.md'; path=safe_path(self.root,'exports/'+filename)
            with open(path,'x') as f:
                f.write(f'# Personal insight\n\n{text}\n\nUser judgment, not independently verified fact.\n\nSource: {e["source_title"]}\nSource revision: {e["source_revision"]}\nConfirmed event: {e["version"]}\n\n## Review history\n\n')
                f.write('## Original evidence snapshot\n\n```json\n'+json.dumps(e.get('source_snapshot',{}),ensure_ascii=False,indent=2)+'\n```\n\n')
                for h in events: f.write(f'- {h["at"]} · {h["action"]}: {h["text"]}\n')
                f.flush(); os.fsync(f.fileno())
            return {'file':'exports/'+filename}
class Conflict(Exception): pass

IMMUTABLE_CACHE='private, max-age=31536000, immutable'
def cache_policy(path):
    # 12-11 (user): list/tab switches must not re-download images. Content-addressed images (URL changes with content) and hashed Vite assets are immutable; everything else stays no-store.
    if re.fullmatch(r'/api/image/[^/]+/[^/]+',path):return IMMUTABLE_CACHE
    if re.fullmatch(r'/assets/[^/]*[-.][A-Za-z0-9_-]{8}\.[A-Za-z0-9]+',path):return IMMUTABLE_CACHE
    return 'no-store'

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def headers_common(self,cacheable=False):
        self.send_header('X-Content-Type-Options','nosniff'); self.send_header('Referrer-Policy','no-referrer'); self.send_header('Cache-Control',cache_policy(unquote(urlsplit(self.path).path)) if cacheable else 'no-store')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' https:; media-src 'self' https:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
    def reply_entry(self,entry,metrics,cache):
        unchanged=self.headers.get('If-None-Match')==entry['etag']
        self.send_response(304 if unchanged else 200);self.headers_common();self.send_header('ETag',entry['etag']);self.send_header('X-State-Cache',cache)
        self.send_header('Server-Timing',timing_header(metrics))
        if unchanged:self.end_headers();return
        self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(entry['body'])));self.end_headers();self.wfile.write(entry['body'])
    def reply(self,status,obj,metrics=None):
        with stage('json'):b=json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status);self.headers_common();self.send_header('Content-Type','application/json')
        if metrics is not None:self.send_header('Server-Timing',timing_header(metrics))
        self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
    def research_reply(self,read):
        with capture() as metrics:
            return self.reply(200,self.server.store.research_read(read),metrics)
    def allowed(self): return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        with source_retraction.test_view(self.headers.get('X-Agent-Test')=='1'):
            return self.get_view()
    def get_view(self):
        if not self.allowed(): return self.reply(403,{'error':'Host denied'})
        path=unquote(urlsplit(self.path).path)
        try:
            if path=='/api/research-review/e255-editorial' and runtime_mode.reading_enabled():
                from two_stage_deep import load_editorial_preview
                from research_review import ITEM,REVISION
                if parse_qs(urlsplit(self.path).query).get('source_revision')!=[REVISION]:raise ValueError('Editorial source revision mismatch')
                items,_,_=self.server.store.imports()
                item=next((i for i in items if i['id']==ITEM and i['_revision']==REVISION),None)
                if item is None:raise ValueError('Editorial source unavailable')
                return self.reply(200,load_editorial_preview(self.server.store.root,item))
            if path=='/api/research-review/e255-two-stage' and runtime_mode.reading_enabled():
                from research_review import load_review,ITEM,REVISION
                query=parse_qs(urlsplit(self.path).query)
                if query.get('source_revision')!=[REVISION]:raise ValueError('Review source revision mismatch')
                items,_,_=self.server.store.imports()
                item=next((i for i in items if i['id']==ITEM and i['_revision']==REVISION),None)
                if item is None:raise ValueError('Review source unavailable')
                return self.reply(200,load_review(self.server.store.root,item))
            if path.startswith('/t58-benchmark') and runtime_mode.reading_enabled() and not runtime_mode.operational():
                names={'/t58-benchmark':'view.html','/t58-benchmark/':'view.html','/t58-benchmark/view.js':'view.js','/t58-benchmark/view.css':'view.css','/t58-benchmark/data.json':'data.json'}
                name=names.get(path)
                if name is None:return self.reply(404,{'error':'Not found'})
                p=safe_path(self.server.store.root,'candidate/t58-abcd-20261021/'+name)
                if not p.is_file():return self.reply(404,{'error':'Not ready'})
                b=p.read_bytes();self.send_response(200);self.headers_common();self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            if path.startswith('/api/book-page/'):
                from book_intake import page
                parts=path.split('/')
                if len(parts)!=5 or not parts[4].isdigit():raise ValueError('Invalid page path')
                b=page(self.server.store.root,parts[3],int(parts[4]));self.send_response(200);self.headers_common();self.send_header('Content-Type','image/png');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            if path.startswith('/api/book-skeleton/'):
                import book_skeleton
                return self.reply(200,book_skeleton.status(self.server.store.root,path.rsplit('/',1)[-1]))
            if path.startswith('/api/book-chapters/'):  # 12-09: per-chapter size, start-card estimate and 读透 state; stored files only, no model
                import book_chapter_v1
                return self.reply(200,book_chapter_v1.chapters_view(self.server.store.root,path.rsplit('/',1)[-1]))
            if path.startswith('/api/book-pdf/'):
                # The archived original for the in-app PDF reader: local server only, digest-checked, never cached publicly.
                from book_intake import pdf_original
                b=pdf_original(self.server.store.root,path.rsplit('/',1)[-1])
                if b is None:return self.reply(404,{'error':'Not a PDF edition'})
                self.send_response(200);self.headers_common();self.send_header('Content-Type','application/pdf');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            if path.startswith('/api/book-cover/'):
                from book_intake import cover
                found=cover(self.server.store.root,path.rsplit('/',1)[-1])
                if not found:return self.reply(404,{'error':'This EPUB declares no cover image'})
                b,mime=found;self.send_response(200);self.headers_common();self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            if path.startswith('/api/image/') and runtime_mode.reading_enabled():
                from candidate_media import fetch
                parts=path.split('/')
                if len(parts)!=5:raise ValueError('Invalid media path')
                b,m=fetch(self.server.store.root,parts[3],parts[4]);self.send_response(200);self.headers_common(True);self.send_header('Content-Type',m['mime']);self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            if path.startswith('/api/podcast-job/') and runtime_mode.operational():
                from podcast_jobs import read
                return self.reply(200,read(self.server.store.root,path.rsplit('/',1)[-1]))
            if path.startswith('/api/deep-job/') and runtime_mode.reading_enabled():
                from candidate_clicks import read
                job=read(self.server.store.root,path.rsplit('/',1)[-1])
                if job.get('result',{}).get('status')=='SUCCESS':
                    from candidate_reading import project
                    items,_,_=self.server.store.imports()
                    source=next((i for i in items if i['_key']==job['item'] and i['_revision']==job['source_revision']),None)
                    if source:job={**job,'result':project(job['result'],source,self.server.store.root)}
                return self.reply(200,job)
            if path=='/api/search':
                query={k:v[0] for k,v in parse_qs(urlsplit(self.path).query).items()}
                with capture() as metrics:return self.reply(200,{'query':query.get('q',''),'results':self.server.store.search(query.get('q',''),query,agent_test=self.headers.get('X-Agent-Test')=='1')},metrics)
            if path.startswith('/api/knowledge-export/'):
                name=path[len('/api/knowledge-export/'):];p=safe_path(self.server.store.root,'exports/knowledge/'+name)
                if not re.fullmatch(r'[a-z0-9_-]+[.]md',name) or not p.is_file():return self.reply(404,{'error':'Not found'})
                b=p.read_bytes();self.send_response(200);self.headers_common();self.send_header('Content-Type','text/markdown; charset=utf-8');self.send_header('Content-Disposition','attachment; filename="'+name+'"');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
            if path=='/api/acceptance' and runtime_mode.reading_enabled() and not runtime_mode.operational():
                p=self.server.store.root/'candidate/acceptance.json'
                if not p.exists():return self.reply(200,{'status':'PREPARING','decisions':[],'examples':[]})
                value=json.loads(p.read_text());current={i['_key']:i for i in self.server.store.snapshot()['items']}
                for d in value.get('decisions',[]):
                    i=current.get(d['item_key']);d['binding_valid']=bool(i and i['_revision']==d['source_revision'] and __import__('editorial').digest(i.get('_quick',{}))==d['quick_version'] and all(__import__('quality_lab').quote_error(i,e) is None for e in d.get('source_evidence',[])))
                return self.reply(200,value)
            if path=='/api/calibration' and runtime_mode.reading_enabled() and not runtime_mode.operational():
                p=self.server.store.root/'candidate/deepseek-calibration-20261021/acceptance.json'
                from candidate_acceptance import project
                value=json.loads(p.read_text()) if p.exists() else {'status':'PREPARING','examples':[],'recommendations':[]}
                repair=self.server.store.root/'candidate/contract-repair-20261021/acceptance.json'
                if repair.exists():value['repair_round']=json.loads(repair.read_text())
                diagnosis=repair.parent/'offline-diagnosis.json'
                if diagnosis.exists():
                    fixtures={f['case']:f for f in json.loads(diagnosis.read_text())['fixtures']}
                    for e in value.get('examples',[]):
                        f=fixtures.get(e.get('case'))
                        if f:
                            e['diagnosis']=f['primary_class']+' · '+f['primary_reason']+' · 离线别名映射后契约 '+f['normalized_actual_contract']+'（未改变原始FAILED身份）'
                            e['acceptance_layers']={'structural':'FAIL' if f['raw_schema_errors'] else 'PASS_WIRE_ONLY','evidence':'NOT_ACCEPTED','argument_contract':'FAIL_ORIGINAL','semantic':'FAIL_OPERATOR_REVIEW','product':'TEST_ONLY'}
                return self.reply(200,project(value,add_context(self.server.store.imports()[0],self.server.store.root)))
            if path.startswith('/api/youdianyisi/'):  # 有点意思: every GET here reads stored files only; none calls a model
                import youdianyisi_service as ys,youdianyisi_cards,youdianyisi_net,youdianyisi_net2
                root=self.server.store.root;q=parse_qs(urlsplit(self.path).query);name=path.rsplit('/',1)[1]
                if name=='today':return self.research_reply(lambda:{'day':ys.st.today(),'cards':youdianyisi_cards.today_cards(root,persist=self.headers.get('X-Agent-Test')!='1')})
                if name=='today-band':
                    import youdianyisi_today_band;return self.research_reply(lambda:youdianyisi_today_band.band_view(root,youdianyisi=((self.server.store.refresh.status() or {}).get('brief') or {}).get('youdianyisi')))  # W1 band: stored files only, no model; `waiting` comes from the latest brief refresh
                if name=='cards':
                    def read_cards():
                        import youdianyisi_dutou as yd
                        keys=[k for k in q.get('key',[])[:40] if k]
                        out={k:ys.card_public(youdianyisi_cards.cards_for(root,k)) for k in keys}
                        key=keys[0] if keys else ''
                        return {'key':key,'card':out.get(key),'cards':out,'dutou':yd.public(root,key) if key else None}
                    return self.research_reply(read_cards)
                if name=='net':return self.research_reply(lambda:youdianyisi_net.net_view(root))
                if name=='research-original':
                    import net_research
                    try: return self.reply(200,net_research.original(root,(q.get('mid') or [''])[0],(q.get('pid') or [''])[0]))
                    except (OSError,ValueError,KeyError): return self.reply(404,{'error':'不能核实该来源的本地原文或引文。'})
                if name=='net2':
                    import net_research
                    return self.research_reply(lambda:{**youdianyisi_net2.net2_view(root),'research_candidates':net_research.public(root)})  # v2 net: stored files only, no model
                if name=='net-reads':  # W1: 速览 + 一句理由 of the net's sources, read from what is already stored (no model, nothing generated)
                    import youdianyisi_reads
                    store=self.server.store
                    def read_net_sources(db,_):
                        keys=[a['key'] for a in youdianyisi_net2.net2_view(root).get('articles',[])]
                        rows=store.view_items(set(keys)) if db is None else store.view_items(set(keys),db=db)
                        items=add_context(rows[0],root,include_presentation=False,include_analysis_details=False)
                        return {'reads':youdianyisi_reads.net_reads(items,keys)}
                    with capture() as metrics:return self.reply(200,store.library_read(read_net_sources),metrics)
                if name=='deep':
                    store=self.server.store
                    def deep(db,_):
                        def sources(keys):
                            return store.imports(keys)[0] if db is None else store.imports(keys,db=db)[0]
                        return ys.deep_payload(root,(q.get('mid') or [''])[0],sources)
                    return self.reply(200,store.library_read(deep))
                if name=='settings':return self.reply(200,ys.settings_view(root))
                return self.reply(404,{'error':'Not found'})
            if path=='/api/research-focus' and runtime_mode.deep_v2_enabled():
                from deep_reader_v2 import pinned_focus
                return self.reply(200,pinned_focus(self.server.store.root) or {'questions':[]})
            if path=='/api/storage':
                q=parse_qs(urlsplit(self.path).query)
                return self.reply(200,self.server.store.storage(refresh=q.get('refresh')==['1']))
            if path=='/api/settings' and runtime_mode.operational():
                from reader_settings import view
                store = self.server.store
                settings = store.research_read(lambda: view(store.root, agent_test=self.headers.get('X-Agent-Test')=='1'))
                return self.reply(200,{**settings,'refresh':store.refresh.status()})
            if path=='/api/state':
                agent_test=self.headers.get('X-Agent-Test')=='1'
                library=parse_qs(urlsplit(self.path).query).get('view')==['library']
                if library:
                    with capture() as metrics:entry,cache=self.server.store.library_state(self.server.token,agent_test=agent_test)
                    return self.reply_entry(entry,metrics,cache)
                store=self.server.store
                def state(db,_):
                    snap=store.snapshot(db=db)
                    if not agent_test and not store.refresh.active and store.history_reliable():
                        retracted=set(snap.get('retracted_sources') or ())
                        if any(i['_key'] not in retracted for i in snap.get('items',())) or store.book_collection():
                            from reader_settings import ensure_onboarded_if_nonempty
                            ensure_onboarded_if_nonempty(store.root,True)
                    favorites=source_favorites.visible(store.root,agent_test=agent_test)
                    return {**snap,'csrf':self.server.token,'favorites':favorites}
                with capture() as metrics:return self.reply(200,store.library_read(state),metrics)
            if path=='/api/presentation':
                rows=json.loads(parse_qs(urlsplit(self.path).query).get('items',['[]'])[0])
                with capture() as metrics:return self.reply(200,{'items':self.server.store.presentation(rows)},metrics)
            if path=='/api/reader':
                query={k:v[0] for k,v in parse_qs(urlsplit(self.path).query).items()}
                with capture() as metrics:return self.reply(200,self.server.store.reader(query),metrics)
            if path=='/api/books':
                from book_intake import maps
                return self.reply(200,{'books':self.server.store.book_collection()})
            if path=='/api/application-context':
                query={k:v[0] for k,v in parse_qs(urlsplit(self.path).query).items()}
                return self.reply(200,self.server.store.application_context(query,origin=runtime_mode.app_origin(self.server.server_port)))
            if path=='/api/connections':
                return self.reply(200,self.server.store.connections(parse_qs(urlsplit(self.path).query).get('item',[''])[0]))
            if path=='/api/mechanism-graph':
                with capture() as metrics:return self.reply(200,self.server.store.mechanism_graph(),metrics)
            if path=='/api/ladder':
                import ladder_demo
                return self.reply(200,ladder_demo.load(self.server.store.root))
            if path=='/api/atlas':  # 11-15 question atlas demo (atlas_demo.py), read only
                import atlas_demo
                import reading_record_live
                return self.research_reply(lambda:reading_record_live.augment(self.server.store.root,atlas_demo.load(self.server.store.root)))
            if path=='/api/reading-v3':  # 11-16 reading record v3 trial (reading_record.py), read only
                import reading_record
                import reading_record_live
                return self.research_reply(lambda:reading_record_live.v3_payload(self.server.store.root,reading_record.load(self.server.store.root)))
            if path=='/api/framework-knowledge':
                with capture() as metrics:return self.reply(200,self.server.store.framework_knowledge(),metrics)
            if path.startswith('/api/audio/'):
                key=path[len('/api/audio/'):]; items,_,_=self.server.store.imports(); item=next((x for x in items if x['_key']==key),None)
                if not item or 'audio' not in item: raise ValueError('Audio unavailable')
                p=safe_path(self.server.store.root,item['audio']['path'])
                if not p.is_file(): return self.reply(404,{'error':'音频已在转录后清理'})
                data=p.read_bytes()
                if digest(data)!=item['audio']['sha256']: raise ValueError('Audio identity changed')
                start,end=0,len(data)-1; status=200; r=self.headers.get('Range')
                if r:
                    m=re.fullmatch(r'bytes=(\d*)-(\d*)',r)
                    if not m: return self.reply(416,{'error':'Invalid range'})
                    if m[1]: start=int(m[1]); end=int(m[2]) if m[2] else end
                    else: start=max(0,len(data)-int(m[2]))
                    if start>end or end>=len(data): return self.reply(416,{'error':'Range outside audio'})
                    status=206
                self.send_response(status); self.headers_common(); self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream'); self.send_header('Accept-Ranges','bytes')
                if status==206:self.send_header('Content-Range',f'bytes {start}-{end}/{len(data)}')
                self.send_header('Content-Length',str(end-start+1)); self.end_headers(); self.wfile.write(data[start:end+1]); return
            if path.startswith('/api/'): return self.reply(404,{'error':'Not found'})
            rel='index.html' if path=='/' else path.lstrip('/'); p=safe_path(WEB_DIST,rel)
            if not p.is_file(): return self.reply(404,{'error':'Not found'})
            b=p.read_bytes(); self.send_response(200); self.headers_common(True); self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
        except (BrokenPipeError,ConnectionResetError):return
        except Exception as ex: self.reply(400,{'error':str(ex)})
    def do_POST(self):
        if not self.allowed() or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}' or self.headers.get('X-Workspace-CSRF')!=self.server.token: return self.reply(403,{'error':'Origin or CSRF denied'})
        try:
            n=int(self.headers.get('Content-Length','0'))
            if self.path=='/api/book-import':
                from book_intake import intake,MAX_FILE
                if not 0<n<=MAX_FILE:raise ValueError('Book file exceeds 20 MiB')
                if self.headers.get('X-Legal-DRM-Free')!='true':raise ValueError('Explicit lawful DRM-free import acknowledgement required')
                raw=self.rfile.read(n)
                with self.server.store.lock:
                    self.server.store.ensure_writable()
                    result=intake(self.server.store.root,raw)
                if runtime_mode.operational():
                    import book_skeleton
                    try:result={**result,'skeleton_started':bool(book_skeleton.on_import(self.server.store.root,result))}
                    except (ValueError,OSError) as ex:result={**result,'skeleton_error':str(ex)[:200]}
                return self.reply(200,result)
            if self.path=='/api/view':  # 有点意思 Y0: passive view log; own file, no state revision, no model, not an event
                import youdianyisi_viewlog as vl
                if not 0<n<=vl.MAX_BODY: raise ValueError('Invalid request length')
                payload=json.loads(self.rfile.read(n))
                with self.server.store.lock:
                    vl.record(self.server.store.root,payload,agent_test=self.headers.get('X-Agent-Test')=='1')
                return self.reply(200,{'ok':True})
            if not 0<n<=100000: raise ValueError('Invalid request length')
            p=json.loads(self.rfile.read(n))
            if self.path=='/api/storage/clean':
                out=self.server.store.clean_storage(p)
            elif self.path=='/api/storage/database':
                out=self.server.store.configure_storage(p)
            elif self.path in ('/api/obsidian/preview','/api/obsidian/export'):
                import obsidian_export
                store=self.server.store
                agent_test=self.headers.get('X-Agent-Test')=='1'
                raw_path=p.get('path','')
                active=bool(store.refresh.active)
                if self.path=='/api/obsidian/preview':
                    out=obsidian_export.preview(store.root,raw_path,agent_test=agent_test,refresh_active=active)
                else:
                    with store.lock:
                        out=obsidian_export.export(store.root,raw_path,agent_test=agent_test,refresh_active=active)
                        if not agent_test:
                            from reader_settings import set_obsidian_export_path
                            set_obsidian_export_path(store.root,raw_path)
            elif self.path=='/api/source-subscription' and runtime_mode.operational():
                from source_subscription import bounded
                from reader_settings import save
                store=self.server.store
                store.ensure_writable()
                out=bounded(p)
                if out['status']=='VALID':
                    with store.lock:
                        if store.refresh.active:raise RefreshBusy('请等待刷新完成，再修改设置。')
                        out=save(store.root,out['source'],source_only=True)
            elif self.path in ('/api/settings','/api/source-validate','/api/episode-import','/api/model-validate','/api/model-key') and runtime_mode.operational():
                from reader_settings import save,validate,manual_episode,verify_model,save_model_key
                self.server.store.ensure_writable()
                if self.server.store.refresh.active:raise RefreshBusy('请等待刷新完成，再修改设置。')
                with self.server.store.lock:
                    if self.path=='/api/settings':
                        out=save(self.server.store.root,p,agent_test=self.headers.get('X-Agent-Test')=='1')
                        if p.get('action')=='storage_rules':self.server.store.invalidate_storage_cache()
                    elif self.path=='/api/model-key':
                        out=save_model_key(self.server.store.root,p,agent_test=self.headers.get('X-Agent-Test')=='1')
                    elif self.path=='/api/model-validate':out=verify_model(self.server.store.root,p.get('model'))
                    elif self.path=='/api/source-validate':out=validate(self.server.store.root,p)
                    else:out=manual_episode(self.server.store.root,p.get('url'))
            elif self.path=='/api/research-focus' and runtime_mode.operational():
                import research_focus
                from reader_settings import view
                self.server.store.ensure_writable()
                if self.server.store.refresh.active:raise RefreshBusy('请等待刷新完成，再修改关注。')
                agent_test=self.headers.get('X-Agent-Test')=='1'
                with self.server.store.lock:
                    rf=research_focus.save_edit(self.server.store.root,p,agent_test=agent_test)
                    out={'status':'SAVED','research_focus':research_focus.public(rf,self.server.store.root,agent_test=agent_test),'settings':view(self.server.store.root,agent_test=agent_test)}
            elif self.path=='/api/favorites':
                store=self.server.store
                key=p.get('item')
                agent_test=self.headers.get('X-Agent-Test')=='1'
                if not isinstance(key,str) or not key or len(key)>300:raise ValueError('找不到这份来源。')
                try:
                    with store.lock:
                        store.ensure_writable()
                        def lookup(item_key):
                            return next(iter(store.view_items({item_key})[0]),None)
                        undo=store.favorite_changes.apply(store.root,key,p.get('action'),lookup,agent_test=agent_test,undo=p.get('undo'))
                        out={'favorites':source_favorites.visible(store.root,agent_test=agent_test),'undo':undo}
                except OSError as ex:
                    raise ValueError('暂时无法保存收藏记录。') from ex
            elif self.path=='/api/youdianyisi/retract':
                store=self.server.store
                key=p.get('item')
                agent_test=self.headers.get('X-Agent-Test')=='1'
                if not isinstance(key,str) or not key or len(key)>300:raise ValueError('找不到这篇来源。')
                try:
                    with source_retraction.idle(store),store.lock:
                        store.ensure_writable()
                        action=p.get('action')
                        if action=='retract' and not store.view_items({key})[0]:raise ValueError('找不到这篇来源。')
                        out=source_retraction.change(store.root,key,action,note=p.get('note',''),agent_test=agent_test,expected=p.get('undo'))
                        with source_retraction.test_view(agent_test):
                            out['retracted']=key in source_retraction.keys(store.root)
                except OSError as ex:
                    raise ValueError('暂时无法保存退回记录。') from ex
            elif self.path=='/api/youdianyisi/settings':
                import youdianyisi_service as ys
                out=ys.save_settings(self.server.store.root,p)
            elif self.path=='/api/youdianyisi/deep':
                import youdianyisi_service as ys
                mid=p.get('mid')
                if not isinstance(mid,str):raise ValueError('问题编号无效')
                self.server.store.ensure_writable()
                out={'mid':mid,'job':ys.start_deep(self.server.store.root,mid,call=getattr(self.server.store,'youdianyisi_call',None))}
            elif self.path=='/api/book-skeleton' and runtime_mode.operational():
                import book_skeleton
                self.server.store.ensure_writable()
                out=book_skeleton.start(self.server.store.root,p.get('edition',''),user_click=p.get('confirmed') is True)
            elif self.path=='/api/book-chapter' and runtime_mode.reading_enabled():  # 12-09: 开始读透这一章 (book_chapter_v1.generate_chapter); only this click calls a model: main + tier check
                import book_chapter_v1 as bc,reading_record_live as rrl
                if p.get('confirmed') is not True:raise ValueError('需要明确点击「开始读透这一章」；未调用模型。')
                self.server.store.ensure_writable()
                try:rec=bc.generate_chapter(self.server.store.root,p.get('edition',''),p.get('chapter',''),regenerate=p.get('regenerate') is True,source_revision=p.get('source_revision'))
                except rrl.Stale as ex:raise Conflict(str(ex))
                out={'key':rec['key'],'points':rec['points'],'generated_at':rec['generated_at']}
            elif self.path=='/api/book-citation':
                from book_intake import citation
                items,_,_=self.server.store.imports({p.get('item','')})
                item=next((i for i in items if i['_key']==p.get('item')),None)
                if not item or item.get('kind')!='book':raise ValueError('Book unavailable or quarantined')
                out=citation(self.server.store.root,item,p)
            elif self.path=='/api/focus-generate' and runtime_mode.focus_brief_enabled() and runtime_mode.operational():
                out=self.server.store.focus_generate(p)
            elif self.path=='/api/event': out=self.server.store.mutate(p)
            elif self.path=='/api/reading-record' and runtime_mode.reading_enabled():  # one click, one record call + one merge check (reading_record_live.py)
                import reading_record_live as rrl
                self.server.store.ensure_writable()
                items,_,_=self.server.store.imports()
                ctx=add_context(items,self.server.store.root)
                import youdianyisi_service as ys,youdianyisi_dutou as yd
                reading_item=next((i for i in ctx if i['_key']==p.get('item')),None)
                previous=None
                if ys.hook_enabled() and reading_item and reading_item.get('kind')=='episode' and not p.get('batch'):
                    previous=yd.snapshot(self.server.store.root,reading_item['_key'],include_hidden=True)[0]
                try:out=rrl.handle(self.server.store.root,ctx,p)
                except rrl.Stale as ex:raise Conflict(str(ex))
                try:  # 读透 finished (an error never reaches here): make this episode's points and attach it to the net, in the background, after the reply
                    if ys.hook_enabled():yd.maybe_start(self.server.store.root,reading_item,self.server.store.youdianyisi_loader(),call=getattr(self.server.store,'youdianyisi_call',None),before_single_pass_points=previous)
                except Exception:pass
            elif self.path=='/api/atlas-reaction':
                import atlas_demo
                with self.server.store.lock: out=atlas_demo.react(self.server.store.root,p)
            elif self.path=='/api/ladder-reaction':
                import ladder_demo
                with self.server.store.lock: out=ladder_demo.react(self.server.store.root,p)
            elif self.path=='/api/ladder-expand':
                import ladder_demo
                with LADDER_LOCK: out=ladder_demo.expand(self.server.store.root,p)
            elif self.path=='/api/refresh' and runtime_mode.reading_enabled() and not runtime_mode.operational():raise ValueError('Candidate验收不采集或批量生成，请使用Deep目标选择。')
            elif self.path=='/api/refresh':
                if runtime_mode.operational() and p.get('mode','brief') not in ('reindex','rss','brief','quick'):raise ValueError('MAIN 支持 Update my brief、纯同步与本地索引重建。')
                out=self.server.store.refresh.start(mode=p.get('mode','brief') if runtime_mode.operational() else 'legacy',retry_failed=p.get('retry_failed') is True,curate=False if runtime_mode.operational() else p.get('curate') is True,token=p.get('token') if isinstance(p.get('token'),str) and len(p['token'])<=4096 else None,item=p.get('item') if p.get('mode')=='quick' and isinstance(p.get('item'),str) else None)
            elif self.path in ('/api/mechanism-links/generate','/api/mechanism-links/review'):out=self.server.store.mechanism_links(self.path.rsplit('/',1)[1].upper(),p)
            elif self.path.startswith('/api/connections/') and self.path.rsplit('/',1)[1] in ('find','refresh','semantic','review','revalidate'):out=self.server.store.connections(p.get('item',''),self.path.rsplit('/',1)[1].upper(),p)
            elif self.path=='/api/export': out=self.server.store.export(p)
            elif self.path=='/api/save-framework':
                from podcast_reading import presentation
                out=self.server.store.save_framework(p);row=out['framework'];out['framework']={**row,'_presentation':presentation(row['source_snapshot'],self.server.store.root)}
            elif self.path=='/api/application-context': out=self.server.store.application_context(p,with_question=True,origin=runtime_mode.app_origin(self.server.server_port))
            elif self.path=='/api/export-analysis': out=self.server.store.export_analysis(p)
            elif self.path=='/api/brief-dismiss':
                ids=p.get('ids');out={'dismissed':self.server.store.refresh.dismiss_failed(set(ids) if isinstance(ids,list) and all(isinstance(i,str) for i in ids) else None)}
            elif self.path=='/api/saved-lifecycle':out=self.server.store.saved_lifecycle(p)
            elif self.path=='/api/save-deep':
                from podcast_reading import presentation
                out=self.server.store.save_analysis(p);row=out['saved'];out['saved']={**row,'_presentation':presentation(row['source_snapshot'],self.server.store.root)}
            elif self.path=='/api/recommendation' and runtime_mode.reading_enabled() and not runtime_mode.operational():
                from candidate_overlay import config
                from editorial import generate
                cfg=config(p.get('provider_choice'))
                frozen=self.server.store.root/'candidate/deepseek-calibration-20261021/prepared'/('recommendation-'+('ds' if p.get('provider_choice')=='deepseek' else 'luna'))/'sources.json'
                sources=json.loads(frozen.read_text());live={i['_key']:i for i in add_context(self.server.store.imports()[0],self.server.store.root)}
                from source_locations import revision
                if any(i['_key'] not in live or revision(live[i['_key']])!=revision(i) or live[i['_key']].get('_quick')!=i.get('_quick') for i in sources):raise ValueError('Saved Recommendation source/Quick revision changed')
                out=generate(sources,cfg,self.server.store.root,candidate=True,contract_recovery=True)
            elif self.path=='/api/deep-preview' and runtime_mode.reading_enabled():
                from thinking_objective import prepare,digest as task_digest
                items,_,_=self.server.store.imports();item=next((i for i in items if i['_key']==p.get('item')),None)
                if not item or item['_revision']!=p.get('source_revision'):raise ValueError('Source revision changed')
                extra=candidate_task(self.server.store.root,p);task=prepare(extra['objective'],extra['decision_context'],extra['context_sources'])
                out={'thinking_objective':task['objective'],'context_status':task['context_status'],'context_sha256':task_digest(task),'source_revision':item['_revision'],'context_sources':[{'id':x['id'],'version':x['version']} for x in task['context_sources']],'model_called':False}
            elif self.path=='/api/reading-feedback' and runtime_mode.reading_enabled():
                self.server.store.mutate({**p,'action':'reading_feedback','text':p.get('feedback'),'candidate':None})
                out={'status':'RECORDED','knowledge_promotion':False}
            elif self.path=='/api/podcast-process' and runtime_mode.operational():
                from podcast_jobs import start
                with self.server.store.lock:
                    items,_,_=self.server.store.imports();item=next((i for i in items if i['_key']==p.get('item')),None)
                    if not item or item['_revision']!=p.get('source_revision') or item.get('retention'):
                        raise Conflict('原文版本已变化，请重新打开。')
                    out=start(self.server.store.root,item,retry=p.get('retry') is True,
                              current_item=lambda: next((i for i in self.server.store.imports()[0] if i['_key']==item['_key']),None))
            elif self.path=='/api/deep':
                items,_,_=self.server.store.imports() if runtime_mode.reading_enabled() else self.server.store.view_items(); item=next((i for i in add_context(items,self.server.store.root) if i['_key']==p.get('item')),None)
                if not item or item['_revision']!=p.get('source_revision'): raise ValueError('Source revision changed')
                # Book chapters use the same user-started Deep v2 contract as articles; older contracts stay article-only.
                if item.get('kind')=='book' and p.get('contract')!='shared-intelligence-v2':raise ValueError('书籍章节只使用 shared-intelligence-v2 Deep Dive；未调用模型。')
                # The Reader states the contract before the click; a request without one is refused rather than guessed.
                from model_backend import CLI_CHOICES
                from model_routes import canon as canon_choice
                from reading_record_live import model_choice as deep_choice
                if p.get('contract')=='shared-intelligence-v2' and not p.get('provider_choice'):
                    p['provider_choice']=canon_choice(deep_choice(self.server.store.root))
                # New research runs on one contract. Older contracts remain readable and are never regenerated from here.
                if runtime_mode.operational() and (p.get('deep_v2') is True or p.get('contract')!='shared-intelligence-v2'):raise ValueError('新的 Deep Dive 只使用 shared-intelligence-v2；历史契约仅可读取。未调用模型。')
                if p.get('contract')=='shared-intelligence-v2' and p.get('provider_choice') not in ('deepseek','api',*CLI_CHOICES):raise ValueError('研究契约与模型不匹配；未调用或切换模型。')
                manual_deep_model=p.get('contract')=='shared-intelligence-v2' and p.get('provider_choice') in CLI_CHOICES and p['provider_choice']!='luna56'
                if runtime_mode.operational() and p.get('provider_choice') not in ('deepseek','api','luna56') and not manual_deep_model:
                    from reader_settings import MODELS
                    m=next((m for m in MODELS if m[0]==p.get('provider_choice')),None)
                    if not m:raise ValueError('Unknown model; no fallback')
                    task=__import__('thinking_objective').prepare(p.get('thinking_objective','open_discovery'),p.get('decision_context') or {})
                    cached=[a for a in item.get('_analyses',[]) if a.get('model')==m[2] and a.get('effort')==m[3] and a.get('source_revision')==item['_revision'] and a.get('thinking_task')==task and a.get('method_version')==__import__('candidate_reading').VERSION and a.get('status')!='REJECTED']
                    if not cached:raise ValueError('此模型没有匹配来源/方法/问题版本的缓存；未配置支持的授权生成适配器。未调用或切换模型。')
                    return self.reply(200,{**cached[-1],'cache_hit':True})
                if runtime_mode.reading_enabled() and (p.get('provider_choice') in ('deepseek','api','luna56') or manual_deep_model):
                    from candidate_clicks import start
                    with self.server.store.lock:
                        current=next((i for i in self.server.store.imports()[0] if i['_key']==item['_key']),None)
                        if not current or current['_revision']!=item['_revision'] or current.get('retention'):
                            raise Conflict('原文版本已变化，请重新打开。')
                        out=start(self.server.store.root,item,p)
                    return self.reply(202,out)
                if runtime_mode.reading_enabled() and not p.get('provider_choice'):raise ValueError('请先选择模型；未调用模型。')
                if item.get('_frozen_deep') and not p.get('upgrade'): out={'status':'SUCCESS','frozen':item['_frozen_deep']}
                else:
                    extra={}
                    if runtime_mode.reading_enabled():
                        extra=candidate_task(self.server.store.root,p)
                    cfg=model_config()
                    if runtime_mode.reading_enabled() and p.get('provider_choice'):
                        from candidate_deep_interface import config
                        cfg=config(p['provider_choice'])
                        if p.get('reading_pilot') is True:
                            from candidate_reading import config as reading_config
                            cfg=reading_config(p['provider_choice'])
                    result=deep_insight(item,cfg,require_transcript=p.get('require_transcript') is True,retry=p.get('retry') is True,data=self.server.store.root,**extra)
                    out=analysis_descriptor(item,result) if result.get('status')=='SUCCESS' else result
                    if runtime_mode.reading_enabled():
                        from candidate_deep_interface import reviewed
                        out=reviewed(out,self.server.store.root)
                        if result.get('status')=='SUCCESS':
                            from candidate_reading import project
                            out=project(out,item,self.server.store.root)
            else: return self.reply(404,{'error':'Not found'})
            self.reply(200,out)
        except (Conflict, RefreshBusy) as ex: self.reply(409,{'error':str(ex)})
        except (BrokenPipeError,ConnectionResetError):return
        except Exception as ex: self.reply(400,{'error':str(ex)})
def _raise_open_file_limit(target=8192):
    """The SQLite mirror's change watch holds one handle per watched file; a Terminal launch on macOS starts at 256."""
    try:
        import resource
        soft,hard=resource.getrlimit(resource.RLIMIT_NOFILE)
        want=target if hard==resource.RLIM_INFINITY else min(target,hard)
        if soft!=resource.RLIM_INFINITY and soft<want: resource.setrlimit(resource.RLIMIT_NOFILE,(want,hard))
    except (ImportError,ValueError,OSError): pass
def _warm_cli_probes(root):
    import agy_backend as agy
    import codex_backend as codex

    probes = [lambda: agy.capability(root), agy.available_models]
    binaries = {codex.deep_binary(model) for model in codex.DEEP_MODELS.values()}
    for binary in filter(None, binaries):
        probes.append(lambda binary=binary: codex.cli_status(binary))
    for probe in probes:
        threading.Thread(target=probe, name='cli-probe-warmup', daemon=True).start()


def make_server(root,port=4381):
    _raise_open_file_limit()
    store=Store(root)
    try: server=ThreadingHTTPServer(('127.0.0.1',port),Handler)
    except Exception: store.close(); raise
    server.store=store; server.token=secrets.token_urlsafe(32)
    try:
        library_storage.initialize_backend(store.root)
        if runtime_mode.operational():
            store.refresh.recover_youdianyisi()
            _warm_cli_probes(store.root)
    except Exception:
        server.server_close()
        store.close()
        raise
    store._mirror_recovery=library_storage.Recovery(store.root)
    if library_storage.backend(store.root)=='sqlite':store._database_status()
    return server
def port_busy_message(port, timeout=2):
    """Plain message for a taken port (12-20 user): say whether Kinda Interesting already answers there, otherwise how to pick another port."""
    import urllib.request
    try:
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=timeout) as r: ours='<title>有点意思' in r.read(4096).decode('utf-8','replace')
    except Exception: ours=False
    if ours: return f'有点意思已经在运行，直接打开 http://127.0.0.1:{port} 即可。'
    return f'端口 {port} 已被其他程序占用。换个端口启动，例如：\n  PORT=8080 ./start.sh\n然后打开 http://127.0.0.1:8080'
if __name__=='__main__':
    startup_started=time.perf_counter()
    if runtime_mode.reading_enabled():
        from candidate_key import load
        load()
    ap=argparse.ArgumentParser(); ap.add_argument('--data-root',default=str(DATA_ROOT)); ap.add_argument('--port',type=int,default=4381); args=ap.parse_args()
    approved=DATA_ROOT.resolve()
    if Path(args.data_root).resolve()!=approved: ap.error('--data-root must be this installation’s private-data directory')
    try: s=make_server(args.data_root,args.port)
    except OSError as ex:
        if ex.errno!=errno.EADDRINUSE: raise
        print(port_busy_message(args.port),flush=True); raise SystemExit(1)
    print(f'有点意思 http://127.0.0.1:{s.server_port} · initialization {(time.perf_counter()-startup_started)*1000:.1f}ms',flush=True)
    try:s.serve_forever()
    except KeyboardInterrupt:pass
    finally:s.server_close(); s.store.close()
