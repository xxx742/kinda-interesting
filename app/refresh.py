"""User-triggered refresh, reusing immutable producers/caches and the Store owner lock."""
from paths import PODCAST_ROOT, WECHAT_ROOT
import copy
import datetime as dt
import fcntl
import hashlib
import json
import os
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(WECHAT_ROOT))
sys.path.insert(0, str(PODCAST_ROOT))
from wechat_acquisition import atomic_json, ensure_private_directory
from daily_brief import recent
from insight_runtime import quick_batch, record_path
import update_preset
from insight_view import model_config
import editorial


def now(): return dt.datetime.now(dt.timezone.utc).isoformat()


class RefreshBusy(ValueError): pass
FOCUS_SCREEN_PASSES=3
PRE_SEND_RETRY_SECONDS=2
# 4393 (run-4393.sh) turns these on: concurrent screening waves and automatic Quick for recommendations (PRD v1.0 §28).
SCREEN_PARALLEL=max(1,min(8,int(os.environ.get('PERSONAL_INSIGHT_SCREEN_PARALLEL','1'))))  # 12-10: ceiling 4 -> 8 (4422 runs 6)
PICK_QUICK=os.environ.get('PERSONAL_INSIGHT_PICK_QUICK')=='1'
SCREEN_BATCH=5  # 12-10 T3 (user approved; research/dec10-overhead t3_*): items per screening call (was 3)
PICK_BATCH=3  # 12-10 T2: picks per full-Quick call (was 1)
NO_MODEL = '还没有可用的模型，请先在设置里登录 Codex / Antigravity 或填写 Key。'
UNREACHABLE=object()  # a batch whose request never reached the provider


class Refresh:
    def __init__(self, store, *, screening_batch_size=None):
        if screening_batch_size is not None and screening_batch_size < 1:raise ValueError('Screening batch size must be positive')
        self.screening_batch_size = screening_batch_size
        self.store = store
        self.root = store.root
        self.folder = ensure_private_directory(self.root, Path('workspace/refresh'))
        self.guard = threading.Lock()
        self.active = None
        self.thread = None
        # Screening batches run concurrently; every change to the job record goes through this lock.
        self._lock = threading.RLock()
        self._yd_job = None
        self._yd_running = set()

    def records(self):
        records = []
        for folder in self.folder.iterdir():
            if not folder.is_dir() or folder.is_symlink(): continue
            paths=sorted(p for p in folder.glob('*.json') if p.name!='receipt.json' and not p.is_symlink())
            candidates=([paths[-1]] if paths else [])+([folder/'receipt.json'] if (folder/'receipt.json').is_file() and not (folder/'receipt.json').is_symlink() else [])
            rows=[]
            for p in candidates:
                try:rows.append(json.loads(p.read_text()))
                except (OSError,ValueError):continue
            if rows:records.append(max(rows,key=lambda r:r.get('updated_at') or r.get('finished_at') or r['started_at']))
        return sorted(records, key=lambda r:r['started_at'], reverse=True)

    def _yd_pending(self):
        from youdianyisi_store import path, read_json
        return read_json(path(self.root, 'refresh-pending.json'), {}).get('keys', [])

    def _save_yd_pending(self, keys):
        from youdianyisi_store import path, write_json
        write_json(path(self.root, 'refresh-pending.json'), {'keys': list(dict.fromkeys(keys))})

    def recover_youdianyisi(self):
        """Recover abandoned work after acquiring the workspace's server lock."""
        with self._lock:
            record = next((r for r in self.records() if r.get('youdianyisi')), None)
            if not record or record['youdianyisi'].get('state') != 'RUNNING' or record['id'] in self._yd_running:
                return
            keys = record['youdianyisi'].get('keys')
            if keys is None:
                keys = self._picks(record)
            self._save_yd_pending(self._yd_pending() + keys)
            record['youdianyisi'].update(state='INTERRUPTED',
                label='有点意思卡片：上次被中断，下次更新时补做')
            record['updated_at'] = now()
            self._checkpoint(record)

    def status(self):
        records = self.records()
        latest = self.active or (records[0] if records else None)
        if latest and latest['status'] == 'RUNNING' and not self.active:
            latest = {**latest, 'status':'INTERRUPTED', 'stage':'上次刷新中断；已写入内容保留，模型状态不明的任务需要显式重试'}
        def summarize(row):
            if row and row.get('mode')=='rss':
                received=sum(s.get('received',0) for s in row.get('sources',[]))
                return {**row,'fetched_items':received,'fetched_unchanged':max(0,received-row.get('new_versions',0)),'updated_items':max(0,row.get('new_versions',0)-row.get('new_items',0)),'failed_sources':sum(s['status'] not in ('SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS') for s in row.get('sources',[]))}
            return row
        latest=summarize(latest)
        last_rss=summarize(next((r for r in records if r.get('mode','legacy') not in ('reindex','quick')),None))
        if last_rss and last_rss['status']=='RUNNING' and not self.active:last_rss={**last_rss,'status':'INTERRUPTED','stage':'上次 RSS 抓取中断；未自动重试。'}
        success = next((r['finished_at'] for r in records if r['status']=='SUCCESS' and r.get('mode','legacy') not in ('reindex','quick')), None)
        brief=self.active if self.active and self.active.get('mode')=='brief' else next((r for r in records if r.get('mode')=='brief'),None)
        if brief:
            brief=copy.deepcopy(brief)
            if brief['status']=='RUNNING' and not (self.active and self.active['id']==brief['id']):brief.update(status='INTERRUPTED',stage='服务曾中断；点击 Update my brief 继续未发出的任务，已预约请求不重发。');brief['counts']={**brief.get('counts',{}),'running':0,'failed':brief.get('counts',{}).get('failed',0)+brief.get('counts',{}).get('running',0)}
            import brief_dismissed
            brief=brief_dismissed.apply(brief,self.root)
            brief['state']='processing' if brief['status']=='RUNNING' else 'ready' if brief['status']=='SUCCESS' else 'needs_attention'
        return {'brief':brief,'latest':latest,'last_rss':last_rss,'last_successful_at':success, 'running':self.active is not None}

    def dismiss_failed(self, ids=None):
        """「不再提示」: record the last brief's failed tasks as dismissed. Local file only; never a model call, never a refresh."""
        import brief_dismissed
        brief = self.active if self.active and self.active.get('mode') == 'brief' else next((r for r in self.records() if r.get('mode') == 'brief'), None)
        self.store.ensure_writable()
        return brief_dismissed.dismiss(self.root, brief, ids, now())

    def start(self, retry_failed=False, curate=False, token=None,mode='legacy',item=None,limit=30):
        if mode not in ('legacy','reindex','rss','brief','quick'):raise ValueError('Unknown refresh mode')
        if mode=='quick' and not item:raise ValueError('Quick requires one content identity')
        if mode in ('brief','rss','legacy'):
            from reader_settings import sources
            if not any(s.get('enabled') for s in sources(self.root)):
                raise ValueError('还没有已启用的来源；请先在设置 → 来源里添加或启用订阅。')
        if not self.guard.acquire(False): raise RefreshBusy('刷新正在进行，请等待完成。')
        owner = open(self.folder/'refresh.lock','a+')
        try:
            fcntl.flock(owner,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.store.ensure_writable()
            if mode == 'brief':
                self.check_brief_models()
            elif mode == 'quick':
                from insight_runtime import stage_config
                if stage_config('quick', self.root, **({'use_preset':False} if update_preset.active() else {})) is None:
                    raise ValueError(NO_MODEL)
            record = {'id':dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'-'+secrets.token_hex(3),
                      'started_at':now(), 'mode':mode,'network_fetch':mode not in ('reindex','quick'),'inserted':0,'skipped':0,'failed':0,'status':'RUNNING', 'stage':'准备刷新', 'new_items':0,
                      'config':model_config(), 'new_versions':0, 'quick_created':0, 'quick_reused':0, 'model_calls':[],
                      'failures':[], 'sources':[], 'retry_failed':retry_failed, 'explicit_curation':curate}
            if mode in ('brief','quick'):
                record.update(pipeline_version=2,item=item,screen_limit=max(1,min(30,int(limit))))
                from insight_runtime import stage_config
                record.update(config=stage_config('screening',self.root),tasks=[],excluded={},sync_done=False,planned=False,recommendations_recomputed=0)
                previous=next((r for r in self.records() if r.get('mode')=='brief'),None)
                if mode=='brief' and previous and previous.get('pipeline_version')==2 and (previous['status'] in ('RUNNING','WAITING','INTERRUPTED') or retry_failed and previous['status']=='PARTIAL'):
                    record=copy.deepcopy(previous);record.update(status='RUNNING',retry_failed=retry_failed,resumed_at=now(),planned=False);record.pop('finished_at',None);record.pop('unreachable',None)
            self.active = record
            self._save()
            self.thread = threading.Thread(target=self._run, args=(owner,token), daemon=True)
            self.thread.start()
            return dict(record)
        except Exception:
            owner.close(); self.active=None; self.guard.release(); raise

    def check_brief_models(self):
        import model_routes as mr
        from reader_settings import load

        stored = load(self.root)
        preset = update_preset.active()
        choices = {mr.stored_model(stored, stage, root=self.root) for stage in ('screening', 'quick')}
        if None in choices:
            raise ValueError(NO_MODEL)
        if preset:
            choices = {preset.effective_model(choice) for choice in choices}
        auth = mr.authorization(self.root, only=sorted(choices))
        missing = [mr.LABEL[choice] for choice, status in auth.items() if not status['ok']]
        if missing:
            raise ValueError(f'更新今日需要授权：{"、".join(missing)}。请前往设置 → 模型登录本机工具或配置 API Key。')

    def _save(self):
        with self._lock:self._save_locked()

    def _save_locked(self):
        # Each progress checkpoint is immutable; receipt is only written on completion.
        self.active['updated_at']=now()
        if self.active.get('mode') in ('brief','quick'):
            tasks=self.active.get('tasks',[])
            self.active['counts']={k:sum(t['status']==state for t in tasks) for k,state in [('pending','PENDING'),('running','RUNNING'),('done','DONE'),('skipped','SKIPPED'),('failed','FAILED')]}
            self.active['counts']['skipped']+=sum(self.active.get('excluded',{}).values())
            self.active['counts']['reused']=sum(t.get('reused',False) for t in tasks)
            # The automatic full Quick of the picks is its own stage for the reader; counts above still include it.
            picks=[t for t in tasks if t.get('automatic')=='PICK']
            self.active['pick_counts']={'total':len(picks),'done':sum(t['status']=='DONE' for t in picks),'failed':sum(t['status']=='FAILED' for t in picks)}
        self._checkpoint(copy.deepcopy(self.active))

    def _checkpoint(self, record):
        path = self.folder/record['id']/(now().replace(':','')+'-'+secrets.token_hex(3)+'.json')
        atomic_json(path, record, self.root)

    def _stage(self, value):
        with self._lock:
            self.active = {**self.active, 'stage':value}
            self._save()

    def _fail(self, stage, message):
        self.active['failures'].append({'stage':stage, 'message':message})
        self._save()

    def _acquire(self, token=None):
        from wechatrss_sync import feed_origin,native_feed,run
        from publisher_sync import capture
        from reader_settings import sources,credential
        from urllib.parse import urlsplit
        rows=[];progress_lock=threading.Lock()
        def append(row):
            with progress_lock:
                rows.append(row)
                if self.active:
                    self.active['sources']=list(rows)
                    self.active['stage']='来源结果 · '+row['name']+' · '+row['status']
                    self._save()
        effective=token or credential(self.root)
        def wechat(source):
            account={'id':source['account_id'],'name':source['name'],'feed_path':urlsplit(source['url']).path}
            native=native_feed(account['feed_path'])
            source_token=None if native else effective
            if not source_token and not native:
                append({'name':source['name'],'account_id':account['id'],'status':'AUTH_REQUIRED','received':0,'message':'缺少 WeChatRSS 凭据；未抓取此来源。'});return
            try:
                result=run({'accounts':[account],'origin':feed_origin(source['url'])},self.root,source_token,aggregate=False)
                for s in result['sources']:
                    request=s.get('request',{})
                    append({'name':s['name'],'account_id':s.get('account_id'),'status':s['status'],'received':s.get('received',0),'http_status':request.get('http_status'),'message':s.get('error') or request.get('error') or ('Feed 缺失正文或返回空列表；不会把传输成功当作内容完整。' if s['status']=='INCOMPLETE_CONTENT' else '')})
            except Exception as ex:append({'name':source['name'],'account_id':account['id'],'status':'FAILED','received':0,'message':'来源同步失败：'+type(ex).__name__})
        def podcast_row(s):append({'name':s['name'],'status':s['status'],'received':s.get('episodes',0),'created':s.get('created',0),'message':s.get('error',''),'excluded':s.get('excluded',{}),'unchanged':s.get('unchanged',0)})
        def podcast(source):
            try:capture(root=self.root,feeds=[(source['name'],source['url'])],on_source=podcast_row)
            except Exception as ex:append({'name':source['name'],'status':'FAILED','received':0,'message':'节目同步失败：'+type(ex).__name__})
        def rss_article(source):
            from article_rss_sync import sync_source
            try:
                res=sync_source(source,self.root)
                append({'name':res['name'],'status':res['status'],'received':res.get('received',0),'new_to_local':res.get('new_to_local',0),'duplicates':res.get('duplicates',0),'no_date_skipped':res.get('no_date_skipped',0),'message':res.get('message','')})
            except Exception as ex:append({'name':source['name'],'status':'FAILED','received':0,'message':'来源同步失败：'+type(ex).__name__})
        from concurrent.futures import ThreadPoolExecutor
        # Bounded source I/O only. Each existing producer retains its immutable receipt/import writer.
        selected=[s for s in sources(self.root) if s['enabled']]
        with ThreadPoolExecutor(max_workers=3,thread_name_prefix='rss-source') as pool:
            futures=[pool.submit(wechat if s['kind']=='wechat' else rss_article if s['kind']=='rss' else podcast,s) for s in selected]
            for future in futures:future.result()
        return rows

    def _previous_calls(self, identity):
        # A checkpoint (or finalized receipt.json) before invocation reserves the call, including an ambiguous interruption.
        calls={}
        for rec in self.records():
            for c in rec.get('model_calls',[]):
                if c.get('identity')==identity: calls[c['run']]=c
        # A call that never reached the provider is not an attempt; it neither blocks nor counts.
        from candidate_provider import pre_send
        return [c for c in calls.values() if c['state']!='SUCCESS' and c.get('error_class')!='DAILY_TOKEN_CAP' and not pre_send(c)]

    def _call(self, kind, identity, operation, config=None):
        prior=self._previous_calls(identity)
        if prior and (not self.active['retry_failed'] or len(prior)>=2):
            self._fail(kind,'已有失败或中断的模型尝试；需选择重试失败任务（同版本最多两次）。')
            return False
        from candidate_provider import error_class,PRE_SEND
        for attempt in (1,2):
            run=self.root/'model-runs'/('refresh-'+kind+'-'+self.active['id']+'-'+secrets.token_hex(3))
            call={'kind':kind,'identity':identity,'run':str(run),'state':'RESERVED','requested':config or self.active['config'],'attempt':attempt}
            with self._lock:self.active['model_calls'].append(call);self._save()
            try:
                operation(run)
                with self._lock:call['state']='SUCCESS';self._save()
                return True
            except Exception as ex:
                with self._lock:call.update(state='FAILED',diagnostic=str(ex),error_class=error_class(ex));self._save()
                # Only a request the provider never received is sent again, once: it cannot have been billed.
                if call['error_class']==PRE_SEND and call['requested'].get('provider')!='api' and attempt==1:time.sleep(PRE_SEND_RETRY_SECONDS);continue
                self._fail(kind,('模型服务无法连接，请求未送达，未计费' if call['error_class']==PRE_SEND else '模型任务失败，已有结果保留')+'；诊断：'+call['error_class'])
                return False

    def _run(self, owner, token=None):
        try:
            if self.active.get('mode') in ('brief','quick'):
                self._run_brief(token);return
            before,_,_=self.store.imports()
            identities={i['_key'] for i in before}
            versions={(i['_key'],i['content']['sha256']) for i in before}
            if self.active.get('mode')=='reindex':
                self._stage('重新读取本地导入与缓存绑定 · 不访问 RSS 或模型')
                self._reconcile_brief()
                items,q,duplicates=self.store.imports()
                self.active.update(scanned=len(items),skipped=len(items),failed=len(q),duplicate_versions=duplicates,status='PARTIAL' if q else 'SUCCESS')
                if q:self._fail('imports',str(len(q))+' 条导入未通过校验，原文件保留。')
                return
            self._stage('检查 RSS 来源')
            self.active['sources']=self._acquire(token)
            for source in self.active['sources']:
                if source['status'] not in ('SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS'):
                    self._fail('source',source['name']+'：'+source['status'])
            items,quarantine,_=self.store.imports()
            self.active['new_items']=sum(i['_key'] not in identities for i in items)
            self.active['new_versions']=sum((i['_key'],i['content']['sha256']) not in versions for i in items)
            if quarantine:self._fail('imports','导入隔离区有无效记录，请检查来源。')
            self.active.update(inserted=self.active['new_items'],skipped=max(0,len(items)-self.active['new_items']),failed=len(quarantine)+sum(s['status'] not in ('SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS') for s in self.active['sources']),scanned=len(items))
            if self.active.get('mode')=='rss':
                self.active['status']='PARTIAL' if self.active['failures'] else 'SUCCESS'
                return
            config=self.active['config']
            from podcast_policy import automatic,effective_at
            retracted=__import__('source_retraction').keys(self.root)
            eligible=[i for i in items if i['_key'] not in retracted and automatic(i) and recent(effective_at(i['source']),dt.datetime.now(dt.timezone.utc)) and i['source']['system'] in ('WeChatRSS','ArticleRSS','PublisherRSS') and i['evidence'] and i['content']['text'] and not i['processing'].get('is_fixture')]
            self._stage('增量生成 Quick Insight')
            for item in eligible:
                path=record_path(item,config,self.root)
                if path.exists():self.active['quick_reused']+=1;continue
                self._call('quick',path.stem,lambda run,i=item:quick_batch([i],config,run,data=self.root))
                if path.exists():self.active['quick_created']+=1
                else:
                    atomic_json(self.root/'insight-results/failures'/(path.stem+'-'+self.active['id']+'.json'),
                                {'status':'FAILED','record_id':item['source']['record_id'],'content_sha256':item['content']['sha256'],
                                 'requested':config,'generated_at':now(),'error':'Refresh task failed or requires explicit retry; see refresh receipt.'},self.root)
            self._stage('更新当期编辑精选')
            current_time=dt.datetime.now(dt.timezone.utc)
            inputs=[]
            for item in eligible:
                path=record_path(item,config,self.root)
                if path.exists() and recent(effective_at(item['source']),current_time):
                    inputs.append({**item,'_quick':json.loads(path.read_text())})
            previous=editorial.current(items,data=self.root)
            # Do not curate an incomplete eligible batch after a failed Quick.
            pending_current=any(recent(effective_at(i['source']),current_time) and not record_path(i,config,self.root).exists() for i in eligible)
            signature=editorial.input_key(editorial.payload(inputs))
            needed=bool(inputs) and not pending_current and (self.active['explicit_curation'] or not previous or previous.get('input_key')!=signature or previous.get('schema_version')!=editorial.VERSION or previous.get('model')!=config['model'] or previous.get('effort')!=config['effort'] or not recent(previous.get('generated_at'),current_time))
            if needed:
                identity='editorial-'+editorial.VERSION+'-'+signature+'-'+hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()[:12]
                # Forced freshness creates a new record; previous files are never reused as current.
                self._call('editorial',identity,lambda run:editorial.generate(inputs,config,data=self.root,force=True,run_dir=run))
            self.active['editorial_inputs']=len(inputs)
            self.active['status']='PARTIAL' if self.active['failures'] else 'SUCCESS'
        except Exception as ex:
            self._fail('refresh','刷新未完成：'+type(ex).__name__)
            self.active['status']='FAILED'
        finally:
            if self.active.get('mode')=='brief' and not self.active.get('item') and self.active.get('status') in ('SUCCESS','PARTIAL'):
                self._prune_library()
            self.active['finished_at']=now();self.active['stage']='简报已就绪' if self.active.get('mode')=='brief' and self.active['status']=='SUCCESS' else ('无法连接 '+self.active['unreachable']['label']+' · 请求未送达，未计费；条目保持待办，可在 Settings 换模型后继续') if self.active.get('unreachable') else '简报部分就绪 · 需要处理失败或继续待办' if self.active.get('mode')=='brief' else '刷新完成' if self.active['status']=='SUCCESS' else '刷新结束，部分任务需要处理'
            try:
                self._save()
                atomic_json(self.folder/self.active['id']/'receipt.json',self.active,self.root)
                try:
                    import storage_cleanup
                    with self._lock:
                        if storage_cleanup.storage_rules(self.root).get('auto_clean_refresh_steps',True):
                            storage_cleanup.prune_refresh_steps(self.root,exclude_ids={self.active['id'], *self._yd_running})
                except Exception:pass
                if hasattr(self.store,'invalidate_storage_cache'):self.store.invalidate_storage_cache()
            finally:
                self.active=None
                job, self._yd_job = self._yd_job, None
                try:
                    if job:
                        try:
                            threading.Thread(target=self._youdianyisi_background,args=job,daemon=True,name='youdianyisi-bg').start()
                        except RuntimeError:
                            with self._lock:
                                self._yd_running.discard(job[0])
                            self.recover_youdianyisi()
                finally:
                    fcntl.flock(owner,fcntl.LOCK_UN);owner.close();self.guard.release()

    def _prune_library(self):
        try:
            from library_retention import prune
            from storage_cleanup import storage_rules
            with self.store.lock:
                if storage_rules(self.root)['auto_prune_library_text']:
                    self.store.ensure_writable()
                    self.active['library_retention']=prune(self.root,preview=False)
        except Exception as ex:
            self.active['library_retention']={'error':type(ex).__name__}

    def _brief_plan(self,items):
        from insight_view import add_context
        from insight_runtime import stage_config
        from daily_brief import admission
        history={}
        for record in self.records():
            for t in record.get('tasks',[]):history.setdefault(t['id'],t)
        from reader_settings import sources
        disabled={s['name']:'SOURCE_DISABLED' for s in sources(self.root,include_removed=True) if not s['enabled']}
        self.brief_history=history
        tasks=[];excluded={}
        stage = 'QUICK' if self.active.get('item') else 'SCREEN'
        cfg = stage_config('quick' if stage == 'QUICK' else 'screening', self.root,
                           **({'use_preset':False} if stage == 'QUICK' and update_preset.active() else {}))
        retracted=__import__('source_retraction').keys(self.root) if not self.active.get('item') else set()
        for item in add_context(items,self.root):
            if self.active.get('item') and item['_key']!=self.active['item']:continue
            if item['_key'] in retracted:continue
            reason=admission(item,disabled,window=not self.active.get('item'))
            if reason:
                excluded[reason]=excluded.get(reason,0)+1;continue
            q=item.get('_quick',{})
            path=record_path(item,cfg,self.root)
            t={'id':path.stem,'item':item['_key'],'source_revision':item['_revision'],'title':item['title'],'source':item['source']['name'],'kind':item['kind'],'stage':stage,'status':'PENDING','attempts':0,'quick_path':str(path.relative_to(self.root)),'config':cfg}
            cached=item.get('_reader_quick') if stage=='QUICK' else item.get('_preview')
            valid_legacy=q.get('status')=='SUCCESS' and not item.get('_quick_source_stale') and not editorial.quick_error(item,q)
            if stage=='SCREEN' and q.get('method_version')=='daily-brief-reader-v4':valid_legacy=False  # a single-item Reader Quick is not a screening; the item still needs its _preview
            if cached or valid_legacy and (stage=='SCREEN' or q.get('reasoning')):t.update(status='DONE',reused=True)
            elif path.exists():t.update(status='FAILED',reason='缓存校验失败，原件保留；未覆盖或重发。')
            else:
                old=history.get(t['id']) or next((h for h in history.values() if h['item']==t['item'] and h.get('source_revision')==t['source_revision'] and h.get('stage')==stage),{})
                if old.get('status') in ('FAILED','RUNNING'):
                    from candidate_provider import pre_send
                    failed_model=(old.get('failed_config') or old.get('config') or {}).get('model')
                    # Unsent requests never count; a failure under another model is retried by the model now chosen.
                    if pre_send(old) or failed_model!=cfg.get('model'):t.update(previous_failure={'model':failed_model,'reason':old.get('reason','')})
                    else:t.update(status='FAILED',attempts=old.get('attempts',1),failed_config=old.get('failed_config') or old.get('config'),reason=old.get('reason','上次调用中断；未自动重发。'))
            tasks.append(t)
        tasks.sort(key=lambda t:(t['kind']!='episode',t['source'],t['id']))
        self.active.update(tasks=tasks,excluded=excluded,planned=True)
        self._save()

    def _brief_publish(self,items):
        from insight_view import add_context
        from lean_editorial import picks,RANKING_VERSION
        from daily_brief import admission
        from reader_settings import sources
        disabled={s['name']:'SOURCE_DISABLED' for s in sources(self.root,include_removed=True) if not s['enabled']}
        retracted=__import__('source_retraction').keys(self.root)
        inputs=[i for i in add_context(items,self.root) if i['_key'] not in retracted and not admission(i,disabled) and (i.get('_preview') or i.get('_quick',{}).get('status')=='SUCCESS' and not i.get('_quick_source_stale'))]
        rows=[{'item_key':i['_key'],'record_id':i['source']['record_id'],'source_revision':i['_revision'],'content_sha256':i['content']['sha256'],'quick_version':editorial.digest(i.get('_preview') or i['_quick'])} for i in inputs]
        rows.sort(key=lambda r:r['item_key'])
        from podcast_policy import local_timezone_name
        signature=editorial.digest({'inputs':rows,'method':RANKING_VERSION,'policy':{'article_hours':48,'podcast_days':21,'timezone':local_timezone_name()}})
        dest=ensure_private_directory(self.root,Path('editorial/batches'))/('brief-'+signature+'.json')
        if not dest.exists():
            bykey={r['item_key']:r for r in rows}
            chosen=[{**p,**bykey[p['item_key']]} for p in picks(inputs)]
            record={'schema_version':'daily-brief-v1','status':'PUBLISHED','generated_at':now(),'job_id':self.active['id'],'input_key':signature,'method':RANKING_VERSION,'inputs':rows,'picks':chosen,'batch_judgment':'基于来源绑定的AI短预览增量排序；精选复用同一短预览，未经事实核验。','why_not_latest_only':'阅读价值与深度分别判断；不足四条不补齐。'}
            atomic_json(dest,record,self.root)
            self.active['recommendations_recomputed']=self.active.get('recommendations_recomputed',0)+1
        else:record=json.loads(dest.read_text())
        self.active.update(recommendation_updated_at=record['generated_at'],recommendation_key=signature,published_items=len(rows),published_picks=len(record['picks']))
        metrics=self.active.setdefault('metrics',{})
        if record['picks']:metrics.setdefault('recommendations_available_at',now())
        self._save()
        return inputs,record['picks']

    def _claim(self,batch):
        with self._lock:
            for t,_ in batch:t.update(status='RUNNING',attempts=t['attempts']+1,updated_at=now())

    def _brief_execute(self,batch):
        # The batch was claimed (RUNNING) by the caller, so a concurrent wave never picks the same task twice.
        import model_routes as mr
        self._stage(('短预览初筛 · ' if batch[0][0]['stage']=='SCREEN' else '生成 Quick · ')+mr.label_for(batch[0][0]['config']))
        identity='brief-'+editorial.digest([t['id'] for t,_ in batch])
        before=len(self.active['model_calls'])
        success=self._call('quick',identity,lambda run:quick_batch([i for _,i in batch],batch[0][0]['config'],run,data=self.root),config=batch[0][0]['config'])
        with self._lock:
            mine=[c for c in self.active['model_calls'][before:] if c.get('identity')==identity]
            return self._brief_settle(batch,success,mine[-1] if mine else {'diagnostic':'同版本请求已预约、失败或达上限；未发出新请求。'})

    def _brief_settle(self,batch,success,call):
        execution=Path(call.get('run',''))/'execution.json'
        if execution.is_file():call['execution']=json.loads(execution.read_text())
        from candidate_provider import PRE_SEND
        if not success and call.get('error_class')=='DAILY_TOKEN_CAP':
            for t,_ in batch:
                t.update(status='PENDING',attempts=t['attempts']-1,updated_at=now(),reason='今日 Token 额度不足，未调用模型。')
            self._save()
            return False
        if not success and call.get('error_class')==PRE_SEND:
            # Nothing reached the provider: the items stay pending for the next explicit update.
            import model_routes as mr
            for t,_ in batch:t.update(status='PENDING',attempts=t['attempts']-1,updated_at=now(),reason='无法连接 '+mr.label_for(t['config'])+'；请求未送达，未计费，保持待办')
            self.active['unreachable']={'model':batch[0][0]['config'].get('model'),'label':mr.label_for(batch[0][0]['config']),'at':now()}
            self._stage('无法连接 '+mr.label_for(batch[0][0]['config'])+' · 请求未送达，未计费；条目保持待办，可在 Settings 换模型后继续')
            return UNREACHABLE
        for t,item in batch:
            path=self.root/t['quick_path'];problem='结果未保存'
            if path.exists():
                try:problem=editorial.quick_error(item,json.loads(path.read_text()))
                except (OSError,ValueError,KeyError,TypeError):problem='无效缓存'
            t.update(status='FAILED' if problem else 'DONE',updated_at=now(),reason=(call.get('diagnostic') or problem) if problem else '')
            if problem:t.update(failed_config=t['config'],error_class=call.get('error_class') or 'VALIDATION')
            if not problem:
                self.active['quick_created']+=1
                if t['stage']=='QUICK':self.active.setdefault('metrics',{}).setdefault('first_quick_at',now())
        self._save()
        return success

    def _run_brief(self,token):
        from daily_brief import admission
        metrics=self.active.setdefault('metrics',{})
        if not self.active.get('sync_done'):
            before,_,_=self.store.imports();prior={i['_key']:i['_revision'] for i in before}
            if not self.active.get('item'):
                self._stage('同步来源 · 内容逐个可读，无需等待 AI')
                self.active['sources']=self._acquire(token)
            items,q,_=self.store.imports()
            self.active.update(sync_done=True,new_items=sum(i['_key'] not in prior for i in items),new_versions=sum(prior.get(i['_key'])!=i['_revision'] for i in items),scanned=len(items),inserted=sum(i['_key'] not in prior for i in items))
            metrics['content_available_at']=now()
            for s in self.active['sources']:
                if s['status'] not in ('SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS'):self._fail('source',s['name']+'：'+s['status']+' · '+s.get('message',''))
            if q:self._fail('imports','导入隔离记录 '+str(len(q))+' 条；原件保留。')
            self._save()
        items,quarantine,_=self.store.imports();live={i['_key']:i for i in items}
        if not self.active.get('planned'):self._brief_plan(items)
        for t in self.active['tasks']:
            if t['status']=='RUNNING':t.update(status='FAILED',reason='服务中断后请求状态未知；不自动重发。')
            if t['status']=='FAILED' and self.active.get('retry_failed') and t['attempts']<2 and not (self.root/t['quick_path']).exists() and not __import__('brief_dismissed').is_dismissed(self.root,t):t.update(status='PENDING',reason='')
        self._brief_publish(items)
        calls=0;screened=0;consecutive=0;blocked=False
        # With Research Focus active a pass screens further, so the selection normally sees the whole window.
        limit=self.active.get('screen_limit',30)*(FOCUS_SCREEN_PASSES if self._focus_applies() else 1)
        preset=update_preset.active()
        batch_size=getattr(self,'screening_batch_size',None) or (
            (preset.screening_batch or limit) if preset else SCREEN_BATCH)
        while screened<limit and not blocked:
            # One wave: up to SCREEN_PARALLEL batches of SCREEN_BATCH, claimed first, then sent concurrently.
            chosen=[]
            for t in self.active['tasks']:
                if len(chosen)>=min(batch_size*SCREEN_PARALLEL,limit-screened):break
                if t['stage']!='SCREEN' or t['status']!='PENDING':continue
                item=live.get(t['item']);reason=admission(item) if item else 'SOURCE_MISSING'
                if not reason and item['_revision']!=t['source_revision']:reason='SOURCE_CHANGED'
                if reason:t.update(status='SKIPPED',reason=reason);continue
                chosen.append((t,item))
            wave=[chosen[n:n+batch_size] for n in range(0,len(chosen),batch_size)]
            if not wave:break
            for b in wave:self._claim(b)
            with ThreadPoolExecutor(max_workers=len(wave)) as pool:results=list(pool.map(self._brief_execute,wave))
            calls+=len(wave);screened+=sum(len(b) for b,r in zip(wave,results) if r is not UNREACHABLE)
            with self._lock:self._brief_publish(items)
            if any(r is UNREACHABLE for r in results):blocked=True;break
            consecutive=0 if any(results) else consecutive+len(results)
            http=[(c.get('execution') or {}).get('http_status') for c in self.active['model_calls'][-len(wave):]]
            if any(h in (401,403,404,429) for h in http) or consecutive>=2:blocked=True;break
        with self._lock:self._brief_publish(items)
        for t in self.active['tasks']:
            if blocked or calls>=14:break
            if t['stage']!='QUICK' or t['status']!='PENDING':continue
            # An explicit single-item Quick; automatic pick Quick runs after the selection below.
            if not self.active.get('item'):continue
            item=live.get(t['item'])
            if not item or admission(item,window=False) or item['_revision']!=t['source_revision']:t.update(status='SKIPPED',reason='来源已变化或离开自动窗口');continue
            self._claim([(t,item)]);success=self._brief_execute([(t,item)]);calls+=1
            if success is UNREACHABLE:blocked=True;break
            with self._lock:self._brief_publish(items)
            consecutive=0 if success else consecutive+1
            http=(self.active['model_calls'][-1].get('execution') or {}).get('http_status') if self.active['model_calls'] else None
            if http in (401,403,404,429) or consecutive>=2:blocked=True
        pending=any(t['status']=='PENDING' for t in self.active['tasks']);failed=any(t['status']=='FAILED' for t in self.active['tasks'])
        self._focus_stage(blocked,pending)
        # 12-11 (user): raw feed snapshots are kept for the last 3 Updates only; image cache & old runs follow storage rules. Never fails an Update.
        try:
            import storage_cleanup
            rules=storage_cleanup.storage_rules(self.root)
        except Exception:rules={'auto_prune_snapshots':True,'auto_cap_image_cache':True,'auto_compress_model_runs':True}
        if rules.get('auto_prune_snapshots',True):
            try:
                import snapshot_retention
                self.active['retention']=snapshot_retention.prune(self.root)
            except Exception as ex:self.active['retention']={'error':type(ex).__name__}
        if rules.get('auto_cap_image_cache',True):
            try:
                import storage_cleanup
                self.active['image_retention']=storage_cleanup.prune_image_cache(self.root)
            except Exception as ex:self.active['image_retention']={'error':type(ex).__name__}
        if rules.get('auto_compress_model_runs',True):
            try:
                import storage_cleanup
                self.active['run_archive']=storage_cleanup.compress_old_model_runs(self.root)
            except Exception as ex:self.active['run_archive']={'error':type(ex).__name__}
        if not blocked and not pending:self._pick_quick(items,live);self._youdianyisi_defer()
        pending=any(t['status']=='PENDING' for t in self.active['tasks']);failed=any(t['status']=='FAILED' for t in self.active['tasks'])
        metrics['pass_finished_at']=now();metrics['provider_attempts']=len(self.active['model_calls'])
        metrics['analysis_failures']=sum(c['state']!='SUCCESS' for c in self.active['model_calls'])
        metrics['provider_failures']=sum(c.get('execution',{}).get('status') in ('FAILED','BLOCKED') for c in self.active['model_calls'])
        # DeepSeek reports prompt/completion tokens, Codex input/output tokens; both are kept under their own names.
        metrics['usage']={k:sum((c.get('execution',{}).get('usage') or {}).get(k,0) or 0 for c in self.active['model_calls']) for k in ('prompt_tokens','completion_tokens','prompt_cache_hit_tokens','prompt_cache_miss_tokens','input_tokens','cached_input_tokens','output_tokens','reasoning_output_tokens')}
        if not failed and not pending:
            for diagnostic in self.active['failures']:
                if diagnostic['stage']=='quick':diagnostic['resolved_at']=now()
        self.active['status']='WAITING' if pending else 'PARTIAL' if failed or any(not f.get('resolved_at') for f in self.active['failures']) or quarantine else 'SUCCESS'
        self.active['retry_failed']=False
        self._save()

    def _picks(self, record=None):
        """The recommendations of the snapshot just published: the Focus selection when Focus applies, else the brief picks."""
        retracted=__import__('source_retraction').keys(self.root)
        record = self.active if record is None else record
        publication = (record.get('focus') or {}).get('publication_key')
        if publication or (record is self.active and self._focus_applies()):
            import focus_brief
            rec=focus_brief.latest(self.root,publication or '')
            sel=(rec or {}).get('selection') or {}
            return [p['item_key'] for p in sel.get('top',[])+sel.get('additional',[]) if p['item_key'] not in retracted]
        key=record.get('recommendation_key')
        p=self.root/'editorial/batches'/('brief-'+key+'.json') if key else None
        return [x['item_key'] for x in json.loads(p.read_text()).get('picks',[]) if x['item_key'] not in retracted] if p and p.exists() else []

    def _pick_quick(self,items,live):
        """User decision 2026-11-06 (amends Single-Pass): every recommendation gets its full Quick automatically, one item
        per call, a few at a time. 12-10 T2 (user approved): up to PICK_BATCH picks share one call, like screening, so the CLI's fixed
        input is paid once per batch instead of once per pick.
        An existing valid Quick of the chosen model is reused; ordinary content keeps its screening preview."""
        if not PICK_QUICK or self.active.get('mode')!='brief' or self.active.get('item'):return
        from insight_runtime import stage_config
        from insight_view import add_context
        from daily_brief import admission
        cfg=stage_config('quick',self.root);todo=[]
        picks=self._picks()
        picked_items=[live[k] for k in picks if k in live and not admission(live[k])]
        enriched={i['_key']:i for i in add_context(picked_items,self.root,include_presentation=False,include_analysis_details=False)} if picked_items else {}
        for key in picks:
            item=live.get(key)
            if not item or admission(item):continue
            if (enriched.get(key) or {}).get('_reader_quick'):continue
            path=record_path(item,cfg,self.root)
            if path.exists():continue
            t={'id':path.stem,'item':key,'source_revision':item['_revision'],'title':item['title'],'source':item['source']['name'],'kind':item['kind'],'stage':'QUICK',
               'status':'PENDING','attempts':0,'quick_path':str(path.relative_to(self.root)),'config':cfg,'automatic':'PICK'}
            old=next((h for h in getattr(self,'brief_history',{}).values() if h.get('id')==t['id'] and h.get('status')=='FAILED'),None)
            if old:continue  # a failed pick Quick is reported, not resent; the retry button sends it again
            with self._lock:self.active['tasks'].append(t)
            todo.append((t,item))
        if not todo:return
        preset=update_preset.active()
        todo=list(update_preset.batches(todo,preset.quick_batch if preset else PICK_BATCH))
        self._stage('为推荐生成速览 · '+__import__('model_routes').label_for(cfg))
        for n in range(0,len(todo),SCREEN_PARALLEL):
            wave=todo[n:n+SCREEN_PARALLEL]
            for b in wave:self._claim(b)
            with ThreadPoolExecutor(max_workers=len(wave)) as pool:results=list(pool.map(self._brief_execute,wave))
            if any(r is UNREACHABLE for r in results):break
        self.active.setdefault('metrics',{})['pick_quick_finished_at']=now();self._save()

    def _youdianyisi_defer(self):
        """12-10 (user): the brief is ready once the picks have their Quick; 有点意思 cards + attach run in the background after the
        refresh has finished (started from _run's finally), so the user never waits for them. Same keys and rules as _youdianyisi_step."""
        try:
            import youdianyisi_service as ys
            if not ys.hook_enabled() or self.active.get('mode')!='brief' or self.active.get('item'):return
            import youdianyisi_dutou as yd
            waiting=yd.pending_keys(self.root)
            with self._lock:
                pending = self._yd_pending()
                keys = list(dict.fromkeys(self._picks() + waiting + pending))
                if not keys:return
                self.active['failures']=[f for f in self.active['failures'] if f.get('stage')!='youdianyisi']
                self.active['youdianyisi']={'state':'RUNNING','reason':'','label':'有点意思卡片：后台生成与挂接中','keys':keys}
                self._save()
                self._yd_job=(self.active['id'],keys,waiting)
                self._yd_running.add(self.active['id'])
        except Exception as ex:
            try:self.active['youdianyisi']={'state':'FAILED','reason':type(ex).__name__,'label':'有点意思卡片：失败 · '+type(ex).__name__};self._fail('youdianyisi',type(ex).__name__)
            except Exception:pass

    def _youdianyisi_background(self,record_id,keys,waiting):
        """Runs after the refresh finished. One 有点意思 step at a time (shared with the 读透 hook through youdianyisi_dutou._LOCK);
        the outcome is written into the finished record as a new checkpoint. Never raises."""
        import youdianyisi_service as ys, youdianyisi_dutou as yd
        try:
            with yd._LOCK:
                before={k:yd.snapshot(self.root,k,include_hidden=True) for k in waiting}
                result=ys.refresh_step(self.root,keys,self.store.youdianyisi_loader(),call=getattr(self.store,'youdianyisi_call',None),
                                       **({'preset':preset} if (preset:=update_preset.active()) else {}))
                if waiting and result['state'] in ('DONE', 'SKIPPED'):yd.settle(self.root,waiting,before=before,result=result)
        except Exception as ex:
            result={'state':'FAILED','reason':type(ex).__name__,'label':'有点意思卡片：失败 · '+type(ex).__name__}
        try:
            with self._lock:
                record=next(r for r in self.records() if r.get('id')==record_id)
                record['youdianyisi']=result
                if result.get('state')=='FAILED':
                    record['failures']=record.get('failures',[])+[{'stage':'youdianyisi','message':result.get('label','')}]
                    if record.get('status')=='SUCCESS':record['status']='PARTIAL'
                record['updated_at']=now();record.setdefault('metrics',{})['youdianyisi_finished_at']=now()
                old_steps = list((self.folder/record_id).glob('*.json'))
                self._checkpoint(record)
                import storage_cleanup
                if storage_cleanup.storage_rules(self.root).get('auto_clean_refresh_steps',True):
                    for step in old_steps:
                        if step.name != 'receipt.json' and not step.is_symlink():
                            step.unlink(missing_ok=True)
                deferred = result.get('deferred_card_keys', [])
                if deferred:
                    pending = self._yd_pending()
                    self._save_yd_pending(pending + deferred)
                elif result['state'] in ('DONE', 'SKIPPED'):
                    pending = self._yd_pending()
                    remaining = [key for key in pending if key not in keys]
                    if remaining != pending:
                        self._save_yd_pending(remaining)
                if hasattr(self.store,'invalidate_storage_cache'):self.store.invalidate_storage_cache()
        except Exception as ex:print("youdianyisi background: record not updated:",type(ex).__name__,ex,file=sys.stderr)
        finally:
            with self._lock:self._yd_running.discard(record_id)

    def _youdianyisi_step(self):
        """有点意思: after the picks are final, cards for them, then the net attach. Part of this user-started job only; never raises, never retries.
        A failure is recorded as a failure of this step (the refresh becomes PARTIAL); the rest of the result is untouched."""
        try:
            import youdianyisi_service as ys
            if not ys.hook_enabled() or self.active.get('mode')!='brief' or self.active.get('item'):return
            self.active['failures']=[f for f in self.active['failures'] if f.get('stage')!='youdianyisi']
            import youdianyisi_dutou as yd
            waiting=yd.pending_keys(self.root)  # 读透 episodes whose points were left over (cap / unfinished); they ride along with the picks
            keys=list(dict.fromkeys(self._picks()+waiting))
            if not keys:return
            self._stage('有点意思 · 为推荐生成卡片并挂接')
            before={k:yd.snapshot(self.root,k,include_hidden=True) for k in waiting}
            result=ys.refresh_step(self.root,keys,self.store.youdianyisi_loader(),call=getattr(self.store,'youdianyisi_call',None),
                                       **({'preset':preset} if (preset:=update_preset.active()) else {}))
            if waiting and result['state'] in ('DONE', 'SKIPPED'):yd.settle(self.root,waiting,before=before,result=result)
            self.active['youdianyisi']=result
            if result['state']=='FAILED':self._fail('youdianyisi',result['label'])
            self._save()
        except Exception as ex:
            try:self.active['youdianyisi']={'state':'FAILED','reason':type(ex).__name__,'label':'有点意思卡片：失败 · '+type(ex).__name__};self._fail('youdianyisi',type(ex).__name__)
            except Exception:pass

    def _focus_applies(self):
        return self.active.get('mode')=='brief' and not self.active.get('item') and self.store.focus_active()

    def _focus_stage(self,blocked,pending=False):
        """End of a brief pass: produce or reuse the Focus selection of the snapshot just published. Individual screening
        failures do not hold it back, and neither does screening that did not finish within this pass: the user is never asked
        to choose, so the selection runs on the candidates screened so far (the same single call as before, same budget gate).
        Only a provider that is unreachable or refusing, or a pass that screened nothing at all, leaves it for the next pass."""
        if not self._focus_applies():return
        failed=sum(t['status']=='FAILED' for t in self.active['tasks'])
        if blocked or (pending and not any(t['status']=='DONE' for t in self.active['tasks'])):
            self.active['focus']={'state':'WAITING_SCREENING','pending':sum(t['status']=='PENDING' for t in self.active['tasks']),'failed':failed,'publication_key':self.active.get('recommendation_key')}
            self._save();return
        self._stage('研究焦点选择 · 为这个快照选出今日推荐')
        try:result=self.store.focus_auto()
        except Exception as ex:result={'state':'FAILED','error':type(ex).__name__}
        self.active['focus']={**result,'failed':failed}
        if result.get('state') in ('SELECTED','REUSED_PREVIOUS'):
            metrics=self.active.setdefault('metrics',{})
            if result.get('state')=='SELECTED':metrics['focus_selected_at']=now()
            if 'reused_candidates' in result:metrics['focus_reused_candidates']=result['reused_candidates']
            if 'new_candidates' in result:metrics['focus_new_candidates']=result['new_candidates']
        self._save()

    def _reconcile_brief(self):
        previous=next((r for r in self.records() if r.get('mode')=='brief'),None)
        if not previous:return
        parent=self.active
        try:
            self.active=copy.deepcopy(previous)
            items,quarantine,_=self.store.imports()
            self._brief_plan(items)
            pending=any(t['status']=='PENDING' for t in self.active['tasks'])
            failed=any(t['status']=='FAILED' for t in self.active['tasks'])
            source_failure=any(s['status'] not in ('SUCCESS','SUCCESS_NO_NEW_ITEMS','SUCCESS_WITH_NEW_ITEMS') for s in self.active['sources'])
            self.active.update(status='WAITING' if pending else 'PARTIAL' if failed or source_failure or quarantine else 'SUCCESS',stage='本地缓存版本已核对；未发出模型请求',reconciled_at=now())
            self._brief_publish(items)
            self._save()
            try:
                import storage_cleanup
                if storage_cleanup.storage_rules(self.root).get('auto_clean_refresh_steps',True):
                    storage_cleanup.prune_refresh_steps(self.root,only_run_id=self.active['id'])
            except Exception:pass
        finally:self.active=parent
