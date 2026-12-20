"""Candidate repair interface. Reuse existing adapters; no model or cache writes.

This is not the interface used by the closed eight-call round. It narrows schema
constraints to mirror existing validation and adds formatting instructions only.
"""
import copy,json,hashlib
import source_locations as sl,framework_contract as fc
from argument_contract import output_schema,validate
from candidate_overlay import GUIDANCE
from thinking_objective import prepare as objective,guidance as objective_guidance
VERSION='claim-calibration-v1-interface-v2'
ROUND='contract-repair-20261021'
STEP_IDS=[f'step{i}' for i in range(1,7)]
INTERFACE_GUIDANCE='''输出接口检查（不改变阅读方法）：source_thesis必须保留，独立简述作者主张，不可用source_thesis_parts替代。所有Schema必需字段均须返回。
steps按数组顺序命名step1、step2、step3，最多step6；depends_on只引用已出现的step身份。不得输出s1、S1或数字身份，不得引用自己或后续步骤。SUFFICIENT仍须3至6组，INSUFFICIENT仍须steps=[]；不能改状态以绕过要求。
evidence中的每个引用对象严格只有span_id一个键，值只从给定枚举选择；不输出quote、id、snap_id或自造位置。SOURCE-SUPPORTED仍须真实对应来源，格式正确不代表语义支持。
Framework为NONE时也必须给非空boundary解释为何不提出；其余框架字段保持空值/空数组。不要为填字段创造新框架或新发现。输出前仅检查这些格式约束，不增加第二次请求或依赖任何历史答案。
'''

def schema(item):
    result=fc.schema_upgrade(sl.wire_schema(output_schema(item,candidate=True),sl.catalog(item)))
    out=copy.deepcopy(result);p=out['properties'];step=p['steps']['items']['properties']
    step['id']={'type':'string','enum':STEP_IDS}
    step['depends_on']['items']={'type':'string','enum':STEP_IDS}
    p['steps']['maxItems']=6
    step['parts']['minItems']=1
    for k in ('text','boundary','core_question','source_thesis','novelty_delta'):
        p[k]['minLength']=1
    p['transferable_framework']['properties']['boundary']['minLength']=1
    sl.check_schema(out)
    return out

def source_payload(item):
    # A book is extracted publisher text (PDF text layer or EPUB XHTML) located by page/paragraph, never a transcript.
    scope='RSS_TEXT_ONLY' if item['kind']=='article' else 'BOOK_TEXT_EXTRACTED' if item['kind']=='book' else 'FULL_ASR_UNREVIEWED'
    payload={'title':item.get('title',''),'source':item['source'],'source_revision':sl.revision(item),'full_text':item['content']['text'],'source_spans':sl.prompt_catalog(item),'evidence_scope':scope}
    if item['kind']=='book':
        fmt=(item.get('book') or {}).get('format','epub')
        payload['source_boundary']=('PDF 文字层提取，段落按缩进推断，按原书页码定位；图表与脚注未提取。' if fmt=='pdf' else 'EPUB 正文提取，按章节段落定位。')+'这是出版文本，不是机器转录。'
    if item['kind']=='episode':
        evidence={e['id']:e['locator'] for e in item['evidence'] if e['kind']=='text'}
        for span in payload['source_spans']:
            loc=evidence[span['paragraph_id']]
            span.update({k:loc[k] for k in ('segment_id','start_ms','end_ms')})
        t=item['transcript']
        payload['transcript_context']={'version':t['version'],'audio_sha256':t['audio_sha256'],
            'raw_asr_sha256':t['provenance']['raw_asr_sha256'], 'verification_status':t['verification_status'],
            'quality_scope':t['provenance'].get('quality_screening_scope'),'coverage':t['quality_report'],
            'isolated_tail':t.get('tail_exclusion'),
            'boundary':'本机机器转录，未经逐字听校。SOURCE-SUPPORTED只代表派生文字有引用，不证明词句准确、说话人归属或外部事实。不得纠正ASR或推断说话人；缺少证据标UNVERIFIED，模型解释标AI-INFERRED。隔离或缺失音频不可补写。时间戳仅定位给定segment。'}
    return payload

def prepare(item):
    # Full-source public draft only. Does not load shared/personal context or old answers.
    from argument_contract import has_reliable_transcript
    if item['kind']=='episode' and not has_reliable_transcript(item):
        raise ValueError('Full-source interface draft requires complete transcript')
    output=schema(item);task=objective('open_discovery')
    payload=source_payload(item)
    prompt=GUIDANCE+'\n'+json.dumps(payload,ensure_ascii=False)+'\n使用既有结构：text简述判断；source_thesis_parts覆盖主要来源命题；steps为3至6组公开论证说明；novelty_delta允许没有新增；保留竞争解释、反转和边界。\n'+objective_guidance(task)+'\n'+sl.GUIDANCE+'\n'+fc.GUIDANCE+'\n'+INTERFACE_GUIDANCE+'\n实际Schema必需的顶层键：'+json.dumps(output['required'],ensure_ascii=False)
    h=lambda value:hashlib.sha256(value.encode()).hexdigest()
    return {'interface_version':VERSION,'prompt':prompt,'schema':output,'prompt_sha256':h(prompt),'schema_sha256':h(json.dumps(output,sort_keys=True,ensure_ascii=False)),'source_revision':sl.revision(item),'model_called':False,'status':'PREPARED_NOT_INVOKED'}

def normalize_wire(raw,allowed_spans):
    """Pure identity/key aliases only; never fill, reorder or rewrite semantic content."""
    out=copy.deepcopy(raw);changes=[];steps=out.get('steps',[])
    if not isinstance(steps,list):raise ValueError('Steps must be an array')
    aliases={};declared=set()
    for index,step in enumerate(steps,1):
        if not isinstance(step,dict):raise ValueError('Step must be an object')
        old=step.get('id');forms=(f'step{index}',f's{index}',f'S{index}',str(index))
        if not isinstance(old,str) or old not in forms or old in declared:
            raise ValueError('Ambiguous, duplicate or nonconsecutive step identity; no normalization')
        declared.add(old)
        for form in forms:aliases[form]=f'step{index}'
    for index,step in enumerate(steps,1):
        old=step['id'];new=f'step{index}'
        if old!=new:changes.append({'path':['steps',index-1,'id'],'original':old,'normalized':new,'operation':'identity_alias'})
        step['id']=new
        refs=step.get('depends_on')
        if not isinstance(refs,list):raise ValueError('Dependency array missing; no fabrication')
        for j,ref in enumerate(refs):
            if not isinstance(ref,str) or ref not in aliases:raise ValueError('Unknown dependency; no normalization')
            canonical=aliases[ref]
            if int(canonical[4:])>=index:raise ValueError('Self/forward dependency; no normalization')
            if ref!=canonical:changes.append({'path':['steps',index-1,'depends_on',j],'original':ref,'normalized':canonical,'operation':'identity_alias'})
            refs[j]=canonical
    allowed=set(allowed_spans)
    def visit(value,path):
        if isinstance(value,dict):
            if 'snap_id' in value:
                if set(value)!={'snap_id'} or not isinstance(value['snap_id'],str) or value['snap_id'] not in allowed:
                    raise ValueError('Ambiguous or unknown source key; no normalization')
                token=value.pop('snap_id');value['span_id']=token
                changes.append({'path':path,'original':{'snap_id':token},'normalized':{'span_id':token},'operation':'exact_span_key_alias'})
                return
            for k,v in value.items():visit(v,path+[k])
        elif isinstance(value,list):
            for k,v in enumerate(value):visit(v,path+[k])
    visit(out,[])
    return out,changes

def validate_output(raw,item):
    """Safe canonicalisation followed by unchanged strict argument/evidence checks."""
    normalized,_=normalize_wire(raw,sl.catalog(item))
    sl.validate_wire(normalized,schema(item));resolved=fc.resolve(sl.resolve(normalized,item));sl.validate_locations(resolved,item);validate(resolved,item,strict=True)
    return resolved

def config(choice):
    from candidate_overlay import config as base
    result=base(choice);result.update(method=VERSION,interface_version=VERSION,round=ROUND)
    return result

def reviewed(analysis,data):
    """Read-only decision overlay; does not change immutable analysis identity/history."""
    from pathlib import Path
    path=Path(data)/'candidate'/ROUND/'product-review.json'
    out=copy.deepcopy(analysis)
    if not path.exists():return out
    reviews=json.loads(path.read_text()).get('analyses',{})
    r=reviews.get(out.get('analysis_id'))
    if r and r.get('source_revision')==out.get('source_revision') and r.get('run')==out.get('run'):
        out['acceptance_layers']={**out.get('acceptance_layers',{}),**r['layers']}
        out['operator_review']=r.get('summary');out['product_acceptance']=r['layers']['product']
    return out
