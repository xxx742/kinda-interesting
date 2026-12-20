"""Version-bound candidate links over existing frameworks. No knowledge promotion."""
from read_metrics import timed
import hashlib
import json
from pathlib import Path
from source_locations import revision

VERSION = 'framework-relationships-v1'
QUALITY_VERSION = 'framework-quality-v1.1'
DISPOSITIONS = {'RECOMMENDED','EXPLORATORY','NOT_RECOMMENDED'}
TYPES = {'COMPONENT_OF','DEEPENS','OVERLAPS_WITH','RELATED_BY_ANALOGY','CONTRASTS_WITH'}
SYMMETRIC = {'OVERLAPS_WITH','RELATED_BY_ANALOGY','CONTRASTS_WITH'}


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def describe(f):
    """Reader-facing context already present in the stored framework; nothing is generated."""
    dims = [d.get('name') for d in f.get('dimensions') or [] if isinstance(d, dict) and d.get('name')]
    return {'question': f.get('decision_question') or f.get('question') or f.get('core_question'),
            'use': f.get('use') or f.get('shared_structure'), 'origin_type': f.get('origin_type'), 'dimension_names': dims}


def fixture(analysis):
    """Deterministic test output (deep_fixture) is never knowledge: it stays out of the catalog and discovery."""
    return bool((analysis or {}).get('test_fixture')) or (analysis or {}).get('model') == 'test-fixture'


def catalog(items, saved):
    nodes = {}
    for row in saved:
        if fixture(row.get('parent_analysis')): continue
        key='saved:'+row['framework_id'];source=row['source_snapshot'];f=row['framework']
        nodes[key]={'id':key,'item':row['item'],'analysis_id':row['parent_analysis_id'],
                    'saved_framework_id':row['framework_id'],'method_id':f.get('id'),
                    'name':f['name'],'version':digest(f),'source_revision':revision(source),
                    'state':'SAVED','user_confirmed':row.get('user_confirmed',False),
                    'test_artifact':bool(row.get('_test_artifact')),'save_origin':row.get('save_origin','UNRECORDED'),
                    **describe(f),'_source':source,'_framework':f}
    for item in items:
        if item.get('kind')=='book':
            key='chapter:'+item['id'];b=item['book']
            nodes[key]={'id':key,'item':item['_key'],'kind':'BOOK_CHAPTER','analysis_id':None,'method_id':None,
                        'name':item['title'],'version':digest(b),'source_revision':item.get('_revision') or revision(item),
                        'state':'SOURCE','user_confirmed':False,'_source':item,'_framework':b}
        for a in item.get('_analyses',[]):
            if a.get('schema_version') not in ('shared-intelligence-v1','shared-intelligence-v2') or a.get('status')!='SUCCESS' or fixture(a):continue
            for f in a.get('methods',[]):
                key='method:'+a['analysis_id']+':'+f['id']
                nodes[key]={'id':key,'item':item['_key'],'analysis_id':a['analysis_id'],'method_id':f['id'],
                            'name':f['name'],'version':digest(f),'source_revision':item.get('_revision') or revision(item),
                            'state':'CANDIDATE','user_confirmed':False,**describe(f),'_source':item,'_framework':f}
    return nodes


def endpoint(node):
    return {k:node[k] for k in ('id','version','source_revision')}


def relation_id(a,b,kind):
    pair=sorted((a,b)) if kind in SYMMETRIC else [a,b]
    return digest([kind,*pair])


def binding(ref,nodes):
    node=nodes.get(ref.get('id'))
    if node is None:return '目标不可用'
    if ref.get('version')!=node['version']:return '框架版本不匹配'
    if ref.get('source_revision')!=node['source_revision']:return '来源版本不匹配'
    return None


_UNITS={}
def source_units(source):
    """Readable passages of a source, each an exact span: transcript paragraphs for an episode, evidence spans otherwise."""
    key=source['content']['sha256']
    if key not in _UNITS:
        rows=[]
        if source.get('kind')=='episode' and (source.get('transcript') or {}).get('segments'):
            from podcast_reading import paragraph_view
            rows=[{'start':p['start'],'end':p['end'],'start_ms':p['start_ms'],'end_ms':p['end_ms']} for p in paragraph_view(source)]
        if not rows:rows=[{'start':p['locator']['start'],'end':p['locator']['end'],'start_ms':p['locator'].get('start_ms'),'end_ms':p['locator'].get('end_ms')} for p in source.get('evidence',[]) if p.get('kind')=='text']
        _UNITS[key]=rows
    return _UNITS[key]

CONTEXT_CHARS,NEIGHBOUR_CHARS=320,160
def evidence_context(e,source):
    """What surrounds a quote in its own source. Every piece is an exact span; neighbours stay separate, never joined into one sentence."""
    text=source['content']['text'];units=source_units(source);start,end=e.get('start'),e.get('end')
    at=[i for i,u in enumerate(units) if type(start)==int and u['start']<end and start<u['end']]
    if not at:return {'fragment':True,'before':'','after':'','text':e.get('quote',''),'quote_start':0,'quote_end':len(e.get('quote',''))}
    first,last=units[at[0]],units[at[-1]]
    lo,hi=max(first['start'],start-CONTEXT_CHARS),min(last['end'],end+CONTEXT_CHARS)
    prev=units[at[0]-1] if at[0] else None;after=units[at[-1]+1] if at[-1]+1<len(units) else None
    return {'text':text[lo:hi],'quote_start':start-lo,'quote_end':end-lo,'clipped_start':lo>first['start'],'clipped_end':hi<last['end'],
            'fragment':hi-lo<20,'start_ms':first['start_ms'],'end_ms':last['end_ms'],
            'before':text[max(prev['start'],prev['end']-NEIGHBOUR_CHARS):prev['end']] if prev else '','after':text[after['start']:min(after['end'],after['start']+NEIGHBOUR_CHARS)] if after else ''}

def with_context(rows,nodes):
    return [{**e,'context':evidence_context(e,nodes[e['node_id']]['_source'])} if e.get('node_id') in nodes else e for e in rows]

def evidence_error(e,nodes):
    node=nodes.get(e.get('node_id'))
    if not node:return '证据框架不可用'
    source=node['_source'];text=source['content']['text'];start,end=e.get('start'),e.get('end')
    if e.get('source_revision')!=node['source_revision'] or e.get('content_sha256')!=source['content']['sha256']:return '证据来源版本不匹配'
    if type(start)!=int or type(end)!=int or not 0<=start<end<=len(text) or text[start:end]!=e.get('quote'):return '证据引文不匹配'
    span=next((p for p in source.get('evidence',[]) if p['id']==e.get('paragraph_id') and p['kind']=='text'),None)
    if not span or not span['locator']['start']<=start<span['locator']['end']:return '证据段落不匹配'
    # A transcript line is a few characters: a quote may run across lines, and it is still one exact span of the text checked above.
    if end>span['locator']['end'] and source.get('kind')!='episode':return '证据段落不匹配'
    return None


@timed('relations')
def project(items,saved,root):
    nodes=catalog(items,saved);links=[];assessments=[];diagnostics=[];seen=set();assessment_seen=set();quality_rows=[]
    folder=Path(root)/'framework-relations'
    for path in sorted(folder.glob('*.json')):
        if path.is_symlink():continue
        try:
            data=json.loads(path.read_text())
            if data.get('schema_version')==QUALITY_VERSION:
                quality_rows.extend((path.name,row) for row in data.get('evaluations',[]));continue
            if data.get('schema_version')!=VERSION:raise ValueError('Unsupported relationship version')
            for raw in data.get('relationships',[]):
                kind=raw.get('type');a,b=raw.get('a',{}),raw.get('b',{})
                if kind not in TYPES or not a.get('id') or not b.get('id') or a['id']==b['id']:raise ValueError('Invalid relationship endpoints/type')
                rid=relation_id(a['id'],b['id'],kind)
                if raw.get('id')!=rid or rid in seen:raise ValueError('Duplicate or invalid relationship identity')
                if raw.get('candidate') is not True or raw.get('user_confirmed') is not False or raw.get('epistemic_status') not in ('AI_INFERRED','SOURCE_ESTABLISHED'):raise ValueError('Candidate layer cannot promote knowledge')
                if not all(isinstance(raw.get(k),str) and raw[k].strip() for k in ('reason','limits')) or not raw.get('evidence'):raise ValueError('Relationship requires reasons, evidence and limits')
                if {e.get('node_id') for e in raw['evidence']}!={a['id'],b['id']}:raise ValueError('Evidence required for both endpoints')
                if raw.get('demonstration')=='OFFLINE_INSPECTED_V1':
                    if raw.get('adoption_state')!='NOT_ADOPTED' or raw.get('independent_review')!='PENDING':raise ValueError('Offline fixture cannot invent adoption/review')
                    if raw.get('semantic_status') not in ('CANDIDATE','EXPLORATORY','REJECTED','AMBIGUOUS_EVIDENCE'):raise ValueError('Missing semantic status')
                    if not all(isinstance(raw.get(k),str) and raw[k].strip() for k in ('direction_rationale','explanatory_gain','conditions','differences','provenance')):raise ValueError('Offline comparison semantics incomplete')
                seen.add(rid)
                problems=[p for p in [binding(a,nodes),binding(b,nodes),*(evidence_error(e,nodes) for e in raw['evidence'])] if p]
                links.append({**raw,'relation_version':digest(raw),'binding_valid':not problems,'issues':list(dict.fromkeys(problems))})
            for raw in data.get('assessments',[]):
                ref=raw.get('framework',{});identity=(ref.get('id'),ref.get('version'))
                if identity in assessment_seen:raise ValueError('Duplicate framework assessment')
                if raw.get('candidate') is not True or raw.get('epistemic_status')!='AI_INFERRED':raise ValueError('Unapproved assessment status')
                assessment_seen.add(identity)
                problem=binding(ref,nodes)
                assessments.append({**raw,'binding_valid':not problem,'issues':[problem] if problem else []})
        except (OSError,ValueError,KeyError,TypeError) as ex:
            diagnostics.append({'file':path.name,'error':str(ex)})
    # Quality is an append-only candidate assessment, independently bound to
    # the immutable link version. It never changes type or epistemic status.
    by_id={r['id']:r for r in links};quality_seen=set()
    for filename,row in quality_rows:
        try:
            if row.get('candidate') is not True or row.get('user_confirmed') is not False or row.get('epistemic_status')!='AI_INFERRED':raise ValueError('Quality review cannot confirm knowledge')
            if row.get('disposition') not in DISPOSITIONS:raise ValueError('Invalid relationship disposition')
            if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('relationship','gain','shared_mechanism','differences','generic_risk','rationale','summary','application','limits')):raise ValueError('Relationship quality review is incomplete')
            identity=(row['relation_id'],row['relation_version'])
            if identity in quality_seen:raise ValueError('Duplicate relationship quality assessment')
            quality_seen.add(identity);link=by_id.get(row['relation_id'])
            if link is None:raise ValueError('Quality review target unavailable')
            valid=row['relation_version']==link['relation_version'] and row.get('a')==link['a'] and row.get('b')==link['b']
            if link.get('semantic_status') in ('REJECTED','AMBIGUOUS_EVIDENCE') and row['disposition']!='NOT_RECOMMENDED':raise ValueError('Blocked semantic evidence cannot be recommended')
            link['quality']={**row,'binding_valid':valid,'issues':[] if valid else ['关系评价版本不匹配']}
        except (ValueError,KeyError,TypeError) as ex:diagnostics.append({'file':filename,'error':str(ex)})
    return {'schema_version':VERSION,'nodes':[{k:v for k,v in n.items() if not k.startswith('_')} for n in nodes.values()],
            'relationships':links,'assessments':assessments,'diagnostics':diagnostics}
