"""Compact transport for existing Podcast Deep. Canonical source records stay local."""
import copy,hashlib,json
import source_locations as sl
VERSION='podcast-alias-v1'
def sha(v):return hashlib.sha256(json.dumps(v,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def mapping(item):
 spans=sl.catalog(item);ev={e['id']:e['locator'] for e in item['evidence'] if e['kind']=='text'}
 entries={f'S{i}':{'span_id':sid,**loc,**{k:ev[loc['paragraph_id']][k] for k in ('segment_id','start_ms','end_ms')}} for i,(sid,loc) in enumerate(spans.items(),1)}
 t=item['transcript'];body={'version':VERSION,'source_revision':sl.revision(item),'source_id':item['source']['record_id'],'content_sha256':item['content']['sha256'],'audio_sha256':t['audio_sha256'],'raw_asr_sha256':t['provenance']['raw_asr_sha256'],'transcript_version':t['version'],'entries':entries}
 return {**body,'mapping_sha256':sha(body)}
def validate_mapping(record,item):
 if record!=mapping(item):raise ValueError('Podcast alias map version/source/hash/entries mismatch')
def wire_schema(schema,record):
 out=copy.deepcopy(schema);out['$defs']['source_ref']['properties']['span_id']['enum']=list(record['entries']);sl.check_schema(out);return out
def compact(prompt,item,record,assessment=None):
 validate_mapping(record,item)
 start=prompt.index('\n{"title":')+1;payload,end=json.JSONDecoder().raw_decode(prompt[start:]);rows=[[a,v['start_ms'],v['end_ms'],v['quote']] for a,v in record['entries'].items()]
 if '\n'.join(r[3] for r in rows)!=item['content']['text'] or payload['full_text']!=item['content']['text']:raise ValueError('Compact transcript incomplete')
 payload={k:v for k,v in payload.items() if k not in ('full_text','source_spans')}
 payload.update(source_format=['span_id','start_ms','end_ms','text'],source_rows=rows,source_mapping={'version':VERSION,'sha256':record['mapping_sha256']},citation_contract='span_id仅使用给定S别名；本地可信映射还原原始版本、片段与时间。定位不证明词句准确或发言归属。')
 if assessment:payload['transcript_context']['sample_assessment']=assessment
 return prompt[:start]+json.dumps(payload,ensure_ascii=False,separators=(',',':'))+prompt[start+end:]
def expand(response,record,item):
 validate_mapping(record,item);out=copy.deepcopy(response)
 def walk(v):
  if isinstance(v,dict):
   if 'span_id' in v:
    if set(v)!={'span_id'} or v['span_id'] not in record['entries']:raise ValueError('Unknown or ambiguous Podcast alias')
    v['span_id']=record['entries'][v['span_id']]['span_id'];return
   for x in v.values():walk(x)
  elif isinstance(v,list):
   for x in v:walk(x)
 walk(out);return out

def assessment(data,item):
 from pathlib import Path
 for p in (Path(data)/'workspace/podcast-processing').glob('*.json'):
  j=json.loads(p.read_text())
  if j.get('item')==item.get('_key') and j.get('adopted_revision')==sl.revision(item) and j.get('sample_assessment'):return j['sample_assessment']
 return None

# One explicitly authorized pilot, using an exclusive receipt beside existing click jobs.
# Reservation is consumed even if the connection fails: billing may be unknown.
def budget(body):
 if body.get('model')!='deepseek-flash' or body.get('max_tokens')!=16000 or body.get('thinking')!={'type':'enabled'} or body.get('reasoning_effort')!='high' or body.get('tools'):raise ValueError('E255 model/parameter gate failed')
 messages='\n'.join(m['content'] for m in body['messages'])
 upper=len(messages.encode())+4096
 estimate=(upper*.30+16000*1.2)/1e6
 if upper+16000>1000000 or estimate>.20:raise ValueError('E255 context/budget gate failed')
 return {'message_characters':len(messages),'conservative_input_tokens':upper,'output_limit':16000,'estimated_upper_usd':estimate,'price_verified':'2026-10-23','price_reference':'https://api-docs.deepseek.com/quick_start/pricing/','price_usd_per_million':{'input_cache_miss_peak':.30,'output_peak':1.2},'method':'UTF-8 byte count + 4096 framing reserve; not tokenizer or invoice'}
def reserve_e255(data,body,record,run):
 from pathlib import Path
 if not record or record['source_id']!='8fa0b58e-8359-4609-8e84-30c9a632df50' or record['source_revision']!='20423a91131d6b125d5f6fe367d9f4bb2abd36bc9dff9830cd72c7ff71e01464':raise ValueError('E255 source gate failed')
 check=budget(body);folder=Path(data)/'candidate/user-clicks';approval=json.loads((folder/'e255-one-call.approval').read_text())
 if approval!={'request_sha256':sha(body),'mapping_sha256':record['mapping_sha256'],'max_calls':1,'max_preflight_usd':.20}:raise ValueError('E255 explicit approval/request binding mismatch')
 with (folder/'e255-one-call.reservation').open('x') as f:json.dump({'request_sha256':sha(body),'mapping_sha256':record['mapping_sha256'],'run':str(run),'budget':check,'max_calls':1},f,ensure_ascii=False,indent=2)
 return check
