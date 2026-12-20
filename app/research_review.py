"""Read-only projection of the two fixed E255 runs. Never a canonical Deep adapter.

The returned stage payloads are the original JSON, including the invalid mechanism
objects. This module has no generation, persistence, save or acceptance operation.
"""
import json
from pathlib import Path
from jsonschema import Draft202012Validator
import podcast_deep_request as pdr
import source_locations as sl

ITEM='publisher-91c337b109a42fdfba7c135b'
REVISION='20423a91131d6b125d5f6fe367d9f4bb2abd36bc9dff9830cd72c7ff71e01464'
RUNS=[('source-map-20261024T114831466152','b27049d94510e7a6f510ebc915d9371b3beceb9420e37f588912edb8eff65b1f'),('deep-20261024T115235494546','dd21b55f792df7ed2a7ce5f2d38359e39f912b96e27d23f12751b837b05cc45a')]
REVIEW_NOTES=[
 '以下为本地审阅意见，不是模型原文；模型的来源与推断标签原样保留，标签本身也可能错误。',
 '结构：七个mechanism均是完整命题对象，契约要求命题数组；原始JSON完整，未截断。只读展示没有修复或采用它。',
 '遗漏：Stage 1的T6包含报价/钓鱼邮件/含税到手价、订船、纠纷判断及版本回归；Stage 2保留任务与回归概念，却没有展开这些具体业务验收例子。',
 '重复：Benchmark主题与M1/M7、路由主题与M2、红线主题与M6反复陈述；187处范围引用展开为3101次逐段引用，宽范围与重复不等于证据更强。',
 '归属：Stage 2将机器稿未听校说明标为SOURCE-SUPPORTED并引用开场语；这是输入元数据边界，并不由这些讲话片段支持。查看引用不代表该标签已获认可。',
 '方法：M3为概念关系，M4主要是目标定义；M7与M1部分重复，并把变化中的107任务快照写成“稳定”来源步骤。方法数量不能替代操作价值。',
 '案例：Edward的设计、供应商协调及后续能力描述较完整；24小时报表/沟通结果不能被读作整条生产、交付和销售链已完成。',
 '不确定性：61%附近否定关系、专名、数字、说话人及外部事实仍未听校或独立核验。本视图不纠正原文、不消除这些风险。'
]

def _read(root,relative):
 root=Path(root).resolve();p=root/relative
 if not p.resolve().is_relative_to(root) or any(x.is_symlink() for x in [p,*p.parents] if x!=root and x.is_relative_to(root)):raise ValueError('Unsafe review evidence path')
 return json.loads(p.read_text())

def load_review(root,item):
 if item.get('id')!=ITEM or item.get('_revision')!=REVISION or sl.revision(item)!=REVISION:raise ValueError('Review source revision mismatch')
 mapping=pdr.mapping(item);stages=[];receipts=[];errors=[]
 for n,(name,request_sha) in enumerate(RUNS):
  prefix='model-runs/'+name+'/'
  request=_read(root,prefix+'request.json');schema=_read(root,prefix+'schema.json');receipt=_read(root,prefix+'execution.json');provider=_read(root,prefix+'provider-response.json');raw=_read(root,prefix+'response.json');aliases=_read(root,prefix+'source-alias-map.json')
  if pdr.sha(request)!=request_sha or receipt['request_sha256']!=request_sha or pdr.sha(schema)!=receipt['schema_sha256'] or aliases.pop('request_sha256')!=request_sha:raise ValueError('Review request/schema receipt mismatch')
  pdr.validate_mapping(aliases,item)
  choice=provider['choices'][0]
  if choice['finish_reason']!='stop' or json.loads(choice['message']['content'])!=raw:raise ValueError('Review original response mismatch')
  found=list(Draft202012Validator(schema).iter_errors(raw))
  if n==0:
   if found:raise ValueError('Unexpected source map defect')
  else:
   expected={('method_candidates',i,'mechanism') for i in range(7)}
   if len(found)!=7 or {tuple(e.path) for e in found}!=expected or any(e.validator!='type' or not isinstance(e.instance,dict) for e in found):raise ValueError('Unexpected research schema defect')
   # Inspect each object against the atom subschema, without wrapping/converting it.
   atom_schema={'$defs':schema['$defs'],**schema['properties']['method_candidates']['items']['properties']['mechanism']['items']}
   for m in raw['method_candidates']:sl.validate_wire(m['mechanism'],atom_schema)
   errors=[{'path':list(e.path),'expected':'array','returned':'object'} for e in found]
  from two_stage_deep import expand_ranges
  resolved=sl.resolve(pdr.expand(expand_ranges(raw,mapping),mapping,item),item)
  sl.validate_locations(resolved,item)
  stages.append(raw)
  receipts.append({'run':name,'request_sha256':request_sha,'status':receipt['status'],'finish_reason':choice['finish_reason'],'usage':receipt.get('usage'),'latency_seconds':receipt.get('latency_seconds'),'cost_usd_range':receipt.get('estimated_cost_usd_range')})
 return {'status':'UNADOPTED_READ_ONLY','source_revision':REVISION,'source_url':item['source']['url'],'title':item['title'],'stage1':stages[0],'stage2':stages[1],'aliases':mapping['entries'],'mapping_sha256':mapping['mapping_sha256'],'receipts':receipts,'validation_errors':errors,'review_notes':REVIEW_NOTES,'user_confirmed':False}
