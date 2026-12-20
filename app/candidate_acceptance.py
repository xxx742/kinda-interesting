"""Read-only review projection. Stale source/Quick versions cannot be displayed as valid."""
import copy
from source_locations import revision,validate_locations
from editorial import digest

def project(value,items):
 out=copy.deepcopy(value);current={i['_key']:i for i in items}
 for e in out.get('examples',[]):
  i=current.get(e.get('item_key'));valid=bool(i and revision(i)==e.get('source_revision'))
  if valid and e.get('preview_analysis'):
   try:validate_locations(e['preview_analysis'],i)
   except ValueError:valid=False
  e['binding_valid']=valid
  if not valid:
   e.pop('analysis',None);e.pop('preview_analysis',None);e.pop('core_excerpt',None);e['status']='INVALID_SOURCE';e['reason']='来源版本已变，旧输出暂不展示；历史原件保留。'
 for b in out.get('recommendations',[]):
  for d in b.get('decisions',[]):
   i=current.get(d.get('item_key'));valid=bool(i and revision(i)==d.get('source_revision') and digest(i.get('_quick',{}))==d.get('quick_version'))
   if valid:
    try:validate_locations({'source_evidence':d.get('source_evidence',[])},i)
    except ValueError:valid=False
   d['binding_valid']=valid
   if not valid:
    for k in ('reason','comparison','reading_delta','attention_value'):d[k]='来源/Quick版本失效，保留旧记录待重审。'
    d['source_evidence']=[];d['action']='INVALID_SOURCE';d['final_selected']=False
 if out.get('repair_round'):out['repair_round']=project(out['repair_round'],items)
 return out
