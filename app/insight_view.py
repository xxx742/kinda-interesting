"""Read-only derived view over existing imports; never rewrites sources or review events."""
from paths import DATA_ROOT, WECHAT_ROOT
from read_metrics import timed
import runtime_mode
import importlib.util,json,sys
from pathlib import Path
DATA=DATA_ROOT
sys.path.insert(0,str(WECHAT_ROOT))
from insight_runtime import configured,record_path,available_analyses,load_analysis_records,load_failed_analysis_records
from wechatrss_sync import item_for
from wechat_media import media_for
from transcript_evidence import has_full_transcript, validate_transcript_binding
CONFIG=DATA/'overnight/20261017/model.json'
_QUICK_INDEX={}
@timed('quick_index')
def intelligence_index(data,files=None,by_method=None,by_item_method=None):
 index={}
 for path in (data/'insight-results').glob('quick-*.json'):
  if path.is_symlink():continue
  stat=path.stat();sig=(stat.st_ino,stat.st_mtime_ns,stat.st_ctime_ns,stat.st_size)
  prior=_QUICK_INDEX.get(str(path))
  if not prior or prior[0]!=sig:
   try:record=json.loads(path.read_text())
   except (OSError,ValueError):continue
   _QUICK_INDEX[str(path)]=(sig,record)
  record=_QUICK_INDEX[str(path)][1]
  if files is not None:files[str(path)]=record
  identity=tuple(record.get(k) for k in ('item_key','content_sha256','method_version','model','effort'))
  if record.get('provider')=='api':
   identity+=(((record.get('execution') or {}).get('requested') or {}).get('api_config_id'),)
  index.setdefault(identity,[]).append(record)
  if by_method is not None:
   by_method.setdefault((record.get('item_key'),record.get('content_sha256'),record.get('method_version')),[]).append(record)
  if by_item_method is not None:
   by_item_method.setdefault((record.get('item_key'),record.get('method_version')),[]).append(record)
 return index

def _rebind_and_validate(item,raw,data):
 """Metadata rebinding requires the original immutable import as proof."""
 from insight_runtime import input_identity
 from source_locations import revision
 from editorial import quick_error
 record={k:v for k,v in raw.items() if not k.startswith('_')}
 if record.get('source_revision')!=item['_revision']:
  original=None
  for folder in ('wechat','rss','podcast'):
   for path in (data/'imports'/folder).glob(item['id']+'*.json'):
    if path.is_symlink():continue
    try:source=json.loads(path.read_text())
    except (OSError,ValueError):continue
    if revision(source)==record.get('source_revision'):original=source;break
   if original:break
  if not original or input_identity(original)!=input_identity(item):return None
  record.update(_input_reuse_verified=input_identity(item),_reused_for_revision=item['_revision'],_reused_source_revision=record['source_revision'])
 return None if quick_error(item,record) else record

@timed('quick_binding')
def cached_intelligence(item,config,data,index,by_item_method=None):
 from wechat_acquisition import canonical_wechat_content
 source=__import__('transcript_evidence').quick_source(item)
 tail=(config['method'],config['model'],config['effort'])
 if config.get('provider')=='api':tail+=(config.get('api_config_id'),)
 candidates=list(index.get((item['_key'],source['content']['sha256'])+tail,[]))
 if not candidates and source.get('source',{}).get('system')=='WeChatRSS' and source.get('kind')=='article':
  _,canon_sha,_=canonical_wechat_content(source)
  if canon_sha!=source['content']['sha256']:
   candidates=list(index.get((item['_key'],canon_sha)+tail,[]))
  if not candidates and by_item_method is not None:
   candidates=[r for r in by_item_method.get((item['_key'],config['method']),[])
               if r.get('model')==config['model'] and r.get('effort')==config['effort']
               and (config.get('provider')!='api' or ((r.get('execution') or {}).get('requested') or {}).get('api_config_id')==config.get('api_config_id'))]
 for raw in sorted(candidates,key=lambda r:r.get('generated_at',''),reverse=True):
  record=_rebind_and_validate(item,raw,data)
  if record:return record
 return None

def any_cached_intelligence(item,methods,data,by_method,preferred_models=(),by_item_method=None):
 """Return the newest valid cached record matching any listed method, regardless of model or preset."""
 from wechat_acquisition import canonical_wechat_content
 source=__import__('transcript_evidence').quick_source(item)
 sha=source['content']['sha256']
 is_wechat=source.get('source',{}).get('system')=='WeChatRSS' and source.get('kind')=='article'
 canon_sha=canonical_wechat_content(source)[1] if is_wechat else sha
 for method in methods:
  candidates=by_method.get((item['_key'],sha,method),[])
  if not candidates and is_wechat:
   if canon_sha!=sha:
    candidates=by_method.get((item['_key'],canon_sha,method),[])
   if not candidates and by_item_method is not None:
    candidates=by_item_method.get((item['_key'],method),[])
  for raw in sorted(candidates,key=lambda r:(r.get('generated_at',''),1 if r.get('model') in preferred_models else 0),reverse=True):
   record=_rebind_and_validate(item,raw,data)
   if record:return record
 return None
def model_config():
 d=json.loads(CONFIG.read_text()) if CONFIG.exists() else configured()
 return {k:d[k] for k in ['model','effort']}
@timed('context')
def add_context(items,data=None,include_presentation=True,include_analysis_details=True):
 data=Path(data) if data is not None else DATA
 c=model_config()
 records=load_analysis_records(data)
 failed_records=load_failed_analysis_records(data)
 from insight_runtime import stage_config
 chosen_models={cfg.get('model') for stage in ('screening','quick') if (cfg := stage_config(stage,data)) is not None and cfg.get('model')}
 quick_files={};method_index={};item_method_index={}
 quick_index=intelligence_index(data,quick_files,method_index,item_method_index)
 # Existing records are already enumerated above. Avoid hundreds of distinct
 # missing-file globs, which also thrash Python's glob pattern cache.
 failure_files={}
 for path in sorted((data/'insight-results/failures').glob('quick-*.json')):
  if not path.is_symlink():failure_files[path.name[:70]]=path
 # Read-only: the best successful screening / Quick of any earlier revision of an item (preferring reader Quick over
 # screening), so a Reader whose body was re-captured can still show the fuller overview. No model call.
 def _prev_rank(rec):
  mv=str(rec.get('method_version',''))
  tier=2 if mv=='daily-brief-reader-v4' else 1 if mv.startswith('daily-brief-reader-') else 0
  return (tier,rec.get('generated_at',''))
 previous={}
 for rec in quick_files.values():
  if rec.get('status')=='SUCCESS' and str(rec.get('method_version','')).startswith('daily-brief-') and rec.get('item_key') and rec.get('quick_insight'):
   k=rec['item_key']
   if k not in previous or _prev_rank(rec)>_prev_rank(previous[k]):previous[k]=rec
 for item in items:
  if item.get('retention'):
   summary=item.get('retention_quick')
   item.update(_quick={'status':'SUCCESS','quick_insight':summary} if summary else {'status':'NOT_REQUESTED'},_analyses=[])
   continue
  if item.get('kind')=='book':
   # Books never enter Daily Brief or Quick. A chapter's analyses are only the Deep Dives the reader started on it.
   item.update(_quick={'status':'NOT_REQUESTED'},_source_label=item['source']['name'],_discovery_hidden=True,_library_visible=True)
   item['_analyses']=available_analyses(item,data,records,failed_records)
   if runtime_mode.reading_enabled() and include_analysis_details:
    from candidate_reading import cached_project as project
    item['_analyses']=[project(a,item,data,reviewed=True) for a in item['_analyses']]
   continue
  from article_reading import project as article_project
  article_project(item)
  if item.get('kind')=='episode':
   from podcast_reading import paragraph_view,show_label,artwork
   item['_source_label']=show_label(item)
   if include_presentation:
    item['_podcast_artwork']=artwork(item,data)
    item['_paragraphs']=paragraph_view(item)
    from podcast_speakers import load as speakers_load
    sp=speakers_load(data,item) if data is not None else None
    if sp:item['_speakers']=sp
   valid=has_full_transcript(item)
   reason=''
   if item.get('transcript'):
    try: validate_transcript_binding(item)
    except (KeyError,TypeError,ValueError) as ex: reason=str(ex)
   item['_transcript_status']={'valid':valid,'state':'FULL_ASR_UNREVIEWED' if valid else 'INCOMPLETE' if item.get('transcript') else 'DESCRIPTION_ONLY','reason':reason}
   if item.get('audio') and data is not None:
    audio_path=Path(data)/item['audio']['path']
    if not audio_path.is_file():
     item['_audio_available']=False
     from storage_cleanup import has_valid_tombstone
     if has_valid_tombstone(Path(data),item['audio']):item['_audio_cleaned']=True
  item['_analyses']=available_analyses(item,data,records,failed_records)
  if runtime_mode.reading_enabled() and include_analysis_details:
   from candidate_deep_interface import reviewed
   from candidate_reading import cached_project as project
   item['_analyses']=[project(a,item,data,reviewed=True) for a in item['_analyses']]
  from podcast_policy import project as intake_project
  intake_project(item)
  if include_presentation:
   item['_media']=media_for(item,data)
   if runtime_mode.reading_enabled():
    from candidate_media import project as media_project
    media_project(item,data)
  p=record_path(item,c,data);item['_quick']=quick_files.get(str(p),{'status':'PENDING'})
  if str(p) not in quick_files and p.stem in failure_files:item['_quick']=json.loads(failure_files[p.stem].read_text())
  if data==DATA and item['source']['record_id']=='wechat:MzIyMzA5NjEyMA==:2647686948:1':
   item['_frozen_deep']=[{'name':v,'text':(DATA/path).read_text(),'status':'unconfirmed'} for v,path in [('v2','insight-thinking-pilot/20261016-v2/INSIGHT_V2_DEMO.md'),('v3','insight-thinking-pilot/20261016-v3/INSIGHT_A11_DEMO.md')]]
  if item.get('_transcript_status',{}).get('valid'):
   from podcast_quick import cache_path
   tq=cache_path(item,c,data)
   if str(tq) in quick_files:
    item['_quick_description']=item['_quick'];item['_quick']=quick_files[str(tq)]
  from insight_runtime import brief_config
  modern=record_path(item,brief_config(),data)
  if str(modern) in quick_files:
   item['_quick_legacy']=item['_quick'];item['_quick']=quick_files[str(modern)]
  if (item['kind']=='article' or item['_quick'].get('method_version')=='daily-brief-quick-v1') and item['_quick'].get('status')=='SUCCESS':
   from editorial import quick_error
   problem=quick_error(item,item['_quick'])
   if problem:item['_quick']={'status':'INVALID','reason':problem}
  from insight_runtime import brief_config,SCREEN_VERSION,READER_VERSION,LEGACY_READER_VERSION
  # Reuse any valid screening / Reader Quick for this content version regardless of model or preset.
  record=cached_intelligence(item,brief_config(),data,quick_index,item_method_index)
  if record:item['_quick']=record
  preview=any_cached_intelligence(item,(SCREEN_VERSION,),data,method_index,chosen_models,item_method_index)
  if preview:item['_preview']=preview
  reader_quick=any_cached_intelligence(item,(READER_VERSION,'daily-brief-reader-v3','daily-brief-reader-v2',LEGACY_READER_VERSION),data,method_index,chosen_models,item_method_index)
  if reader_quick:
   item['_reader_quick']=reader_quick
   item['_quick_previous']=item['_quick'];item['_quick']=reader_quick
  # The legacy tiny transcript is retained for history, but never promoted as full audio evidence.
  from daily_brief import instant
  generated=instant(item['_quick'].get('generated_at'));captured=instant(item['source'].get('captured_at'))
  item['_quick_source_stale']=bool(item['_quick'].get('status')=='SUCCESS' and not item['_quick'].get('method_version','').startswith('daily-brief-') and generated and captured and generated<captured)
  if (item.get('_reader_quick') or {}).get('status')!='SUCCESS':
   old=previous.get(item['_key'])
   if old and old.get('source_revision')!=item['_revision'] and ((item.get('_preview') or {}).get('status')!='SUCCESS' or str(old.get('method_version','')).startswith('daily-brief-reader-')):
    item['_previous_preview']={k:old.get(k) for k in ('quick_insight','generated_at','method_version','coverage','input_basis')}
  if item['kind']=='episode' and item['source']['system']!='PublisherRSS' and not item.get('_transcript_status',{}).get('valid'):item['_legacy_asr_warning']='旧tiny ASR不作为完整音频证据；请打开原节目核对。'
  if include_presentation:
   from lean_editorial import assess
   item['_screening']=assess(item)
 # Group legacy import with the verified Publisher episode by shared public ID; retain history aliases.
 publishers=[i for i in items if i['source']['system']=='PublisherRSS']
 hidden=set()
 for old in items:
  if old['kind']!='episode' or old['source']['system']=='PublisherRSS':continue
  for current in publishers:
   rid=current['source']['record_id']
   if len(rid)==24 and rid in old['source']['url'] and not old.get('candidates'):
    current.setdefault('_aliases',[]).append(old['_key']);hidden.add(old['_key'])
 from reader_settings import project_visibility
 return project_visibility([i for i in items if i['_key'] not in hidden],data)
