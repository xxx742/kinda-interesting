"""Immutable text spans for candidate wire outputs. Location is not semantic support."""
import copy,hashlib,json,re
VERSION='source-spans-v2-enum'
def revision(item):return hashlib.sha256(json.dumps({k:v for k,v in item.items() if not k.startswith('_')},ensure_ascii=False,sort_keys=True).encode()).hexdigest()
def catalog(item):
 text=item['content']['text'];sha=hashlib.sha256(text.encode()).hexdigest()
 if sha!=item['content']['sha256']:raise ValueError('Source content hash mismatch')
 result={};seen=set();rev=revision(item)
 for e in item['evidence']:
  if e['kind']!='text':continue
  if e['id'] in seen:raise ValueError('Duplicate paragraph identity')
  seen.add(e['id']);start,end=e['locator']['start'],e['locator']['end']
  if type(start)!=int or type(end)!=int or not 0<=start<end<=len(text):raise ValueError('Invalid paragraph span')
  if e.get('content_sha256',sha)!=sha:raise ValueError('Paragraph source hash mismatch')
  # Every chunk stays inside one paragraph, preserving all original code points.
  pos=start
  while pos<end:
   stop=min(end,pos+200)
   if stop<end:
    breaks=[m.end()+pos for m in re.finditer(r'[。！？；\n]',text[pos:stop])]
    if breaks:stop=breaks[-1]
   token=f"{rev[:12]}/{e['id']}/{pos}-{stop}"
   result[token]={'source_id':item['source']['record_id'],'source_revision':rev,'content_sha256':sha,'paragraph_id':e['id'],'start':pos,'end':stop,'quote':text[pos:stop]};pos=stop
 return result

def reference_schema():return {'type':'object','additionalProperties':False,'required':['span_id'],'properties':{'span_id':{'type':'string','minLength':1}}}
def wire_schema(schema,span_ids=None):
 out=copy.deepcopy(schema)
 def visit(x):
  if isinstance(x,dict):
   if x.get('type')=='object' and set(x.get('properties',{}))=={'id','quote'}:
    x.clear();x.update({'$ref':'#/$defs/source_ref'} if span_ids is not None else reference_schema());return
   for v in x.values():visit(v)
  elif isinstance(x,list):
   for v in x:visit(v)
 visit(out)
 if span_ids is not None:
  ref=reference_schema();ref['properties']['span_id']['enum']=list(span_ids)
  if not span_ids:raise ValueError('No permitted source spans')
  out['$defs']={'source_ref':ref}
 return out

def check_schema(schema):
 try:from jsonschema import Draft202012Validator
 except ImportError:raise RuntimeError('jsonschema unavailable; no model call') from None
 Draft202012Validator.check_schema(schema)

def validate_wire(response,schema):
 from jsonschema import Draft202012Validator,ValidationError
 try:Draft202012Validator(schema).validate(response)
 except ValidationError as e:raise ValueError('Wire schema rejected at '+str(list(e.absolute_path))+': '+e.validator) from None

def resolve(response,item):
 spans=catalog(item);out=copy.deepcopy(response)
 def visit(x):
  if isinstance(x,dict):
   if 'span_id' in x:
    if set(x)!={'span_id'} or x['span_id'] not in spans:raise ValueError('Unknown or ambiguous source span')
    loc=spans[x['span_id']];x.clear();x.update(id=loc['paragraph_id'],quote=loc['quote'],source_locator={k:v for k,v in loc.items() if k!='quote'});return
   for v in x.values():visit(v)
  elif isinstance(x,list):
   for v in x:visit(v)
 visit(out);return out

def validate_locations(response,item,required=True):
 catalog(item);text=item['content']['text'];rev=revision(item);ev={e['id']:e for e in item['evidence'] if e['kind']=='text'}
 def visit(x):
  if isinstance(x,dict):
   if 'quote' in x and 'id' in x:
    loc=x.get('source_locator')
    if not loc:
     if required:raise ValueError('Missing exact source span binding')
    else:
     e=ev.get(x['id']);a,b=loc.get('start'),loc.get('end')
     if set(loc)!={'source_id','source_revision','content_sha256','paragraph_id','start','end'} or not e or type(a)!=int or type(b)!=int or not e['locator']['start']<=a<b<=e['locator']['end'] or loc['paragraph_id']!=x['id'] or loc['source_id']!=item['source']['record_id'] or loc['source_revision']!=rev or loc['content_sha256']!=item['content']['sha256'] or text[a:b]!=x['quote']:raise ValueError('Source span identity/revision/text mismatch')
   for v in x.values():visit(v)
  elif isinstance(x,list):
   for v in x:visit(v)
 visit(response)

def prompt_catalog(item):
 return [{'span_id':k,'paragraph_id':v['paragraph_id'],'text':v['quote']} for k,v in catalog(item).items()]
GUIDANCE='来源接口：evidence仅返回给定span_id，不输出或改写quote；span_id只从Schema枚举中选择，不重新计算字符位置。程序按固定Source ID/Revision/Paragraph/Span提取原文；不同片段必须是独立引用。无匹配则不引用；SOURCE-SUPPORTED仍须真实来源支持。定位准确不证明主张成立。'
