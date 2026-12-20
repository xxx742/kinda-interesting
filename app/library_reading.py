"""Transport-only summaries. Full immutable content is fetched by the Reader."""
import json

def analysis_summary(a):
    keys=('analysis_id','source_revision','schema_version','status','model','provider','effort','label','generated_at','analysis_strategy','pilot_status','text','core_question','method_version','read_only')
    return {k:a[k] for k in keys if k in a}

def item_summary(item):
    out={k:v for k,v in item.items() if k not in ('content','evidence','transcript','description_source','_analyses','_paragraphs','_speakers','_frozen_deep')}
    out['content']={**item['content'],'text':item['content']['text'][:1200]}
    out['evidence']=[]
    if item.get('transcript'):out['transcript']={k:v for k,v in item['transcript'].items() if k in ('coverage','audio_sha256','version','tail_exclusion')}
    out['_analyses']=[analysis_summary(a) for a in item.get('_analyses',[])]
    out['_reader_summary']=True
    out['_presentation_pending']=True
    if '_article_reading' in out:
        out['_article_reading']={k:v for k,v in out['_article_reading'].items() if k not in ('blocks','paragraphs')}
        out['_article_reading']['paragraphs']=item['_article_reading']['paragraphs'][:2]
    return out

SHARED_FIELDS=('content','evidence','transcript')

def share_snapshot_fields(row,item):
    """Send a Saved snapshot field once when its serialized value equals the same field of the response item.
    Equality is checked on the exact JSON, never inferred from item identity or revision; other fields stay historical."""
    snap=row['source_snapshot']
    if not item or not isinstance(snap,dict):return row
    encode=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
    shared=[f for f in SHARED_FIELDS if f in snap and f in item and encode(snap[f])==encode(item[f])]
    if not shared:return row
    return {**row,'source_snapshot':{**{k:v for k,v in snap.items() if k not in shared},'_shared_with_item':shared}}

def saved_summary(row):
    out={**row,'source_snapshot':item_summary(row['source_snapshot'])}
    if '_presentation' in out:out['_presentation']={k:v for k,v in out['_presentation'].items() if k!='_paragraphs'}
    for field in ('analysis','parent_analysis'):
        if field in out:out[field]=analysis_summary(out[field])
    return out
