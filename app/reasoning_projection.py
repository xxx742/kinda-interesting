"""Small one-way TEST_ONLY snapshot, derived from canonical relationship sidecars.

Reuse existing publisher escaping, path guards, YAML and exclusive note creation.
Selected Saved explanation only; no complete chapters/transcripts, plugins, or real Vault routes.
"""
from paths import DATA_ROOT
import argparse,json,re,os
from pathlib import Path
from runtime_mode import app_origin, reference_link
import knowledge_publisher as kp
from book_intake import immutable,encoded
from framework_knowledge import project,digest,catalog

VERSION='reasoning-projection-v2'
LEGACY_VERSION='reasoning-projection-v1'
DESTINATION='reasoning-network-v1/TEST_ONLY_Obsidian'
MARKER='TEST_ONLY Reasoning Network v1; disposable derived projection; not canonical.\n'

def boundary(root,destination):
 root=kp.guard(root);dest=kp.guard(destination)
 if dest!=kp.child(root,DESTINATION):raise ValueError('Only the exact isolated TEST_ONLY destination is supported')
 for p in dest.parents:
  if (p/'.obsidian').exists():raise ValueError('Destination is inside an existing Vault')
 return dest

def name(kind,identity,title=''):
 title=re.sub(r'[\\/:*?"<>|\[\]#^\x00-\x1f]', ' ',title)
 title=' '.join(title.split()).strip('. ')[:90] or kind
 return title+' — '+kp.sha(identity)[:10]+'.md'

FIELD_LABELS={'name':'维度名称','meaning':'含义','diagnostic_question':'要判断的问题','why_choice_changes':'如何影响选择','from_dimension':'起点维度','to_dimension':'目标维度','mechanism':'机制解释','assumptions':'成立条件','a':'选择 A','b':'选择 B','choose_a_when':'何时选择 A','choose_b_when':'何时选择 B','observe':'应观察什么','supports':'什么支持这一判断','refutes':'什么会推翻判断','domain':'迁移到的领域','application_hypothesis':'应用假设（未验证）','causal_mapping':'结构对应','breaks_when':'类比失效条件','condition':'条件','outcome':'可能结果','action':'推理步骤','choice':'判断依据','success':'成功标准','failure_or_escalation':'失败与升级条件','weakens':'削弱解释的观察'}

def prose(value,depth=3):
 """Faithful projection of existing explanatory fields; never invent a mechanism."""
 if isinstance(value,dict):
  return '\n\n'.join('#'*min(depth,6)+' '+kp.literal(FIELD_LABELS.get(k,k.replace('_',' ').capitalize()))+'\n\n'+prose(v,depth+1) for k,v in value.items())
 if isinstance(value,list):return '\n\n'.join(prose(v,depth) if isinstance(v,dict) else '- '+kp.literal(v) for v in value)
 return kp.literal(value)

def explanation(f):
 if f.get('decision_question') and f.get('status')=='PROPOSED':
  from knowledge_export import framework_lines
  return '\n'.join(framework_lines(f))+'\n\n'
 if f.get('framework_type') and f.get('question'):
  from shared_intelligence import markdown
  return markdown({'title':f['name'],'methods':[f],'boundary':f.get('limits','')},methods_only=True)+'\n\n'
 labels={'decision_question':'Central question','question':'Central question','novelty_delta':'AI reconstruction and added interpretation','dimensions':'Core variables','relations':'How the variables interact','choices':'Choices and conditions','signals':'Observable signals and counterevidence','different_domain':'Transfer hypothesis and its limits','boundary':'Boundaries','use':'When to use this framework','limits':'Limitations','inputs':'Inputs','mechanism':'Proposed mechanism','steps':'Reasoning steps','criteria':'Success and escalation criteria','adaptation':'Reconstruction relative to the source'}
 return ''.join('## '+labels.get(k,k)+'\n\n'+prose(v)+'\n\n' for k,v in f.items() if k not in {'id','name','status','evidence','origin_type'} and v)

def wikilink(filename,label):return '[['+filename[:-3]+'|'+label.replace('|',' ') +']]'
def header(kind,identity,version,**extra):
 return kp.yaml({'note_id':kind+':'+identity,'canonical_id':identity,'content_version':version,'projection':VERSION,'test_only':True,'user_confirmed':False,**extra})

def plan(root,destination,items,saved,relation_ids,*,port=None):
 origin_url=app_origin(port)
 port=int(origin_url.rsplit(':',1)[1])
 dest=boundary(root,destination)
 if not relation_ids or len(relation_ids)>8 or len(set(relation_ids))!=len(relation_ids):raise ValueError('Select 1–8 exact comparison IDs')
 knowledge=project(items,saved,root);relations=[r for r in knowledge['relationships'] if r['id'] in relation_ids]
 if len(relations)!=len(relation_ids):raise ValueError('Selected relationship unavailable')
 if any(not r['binding_valid'] or not r.get('quality',{}).get('binding_valid') or r.get('demonstration')!='OFFLINE_INSPECTED_V1' for r in relations):raise ValueError('Changed endpoint/evidence/review; projection blocked')
 # Rejected/ambiguous comparisons remain canonical audit records, not default graph edges.
 relations=[r for r in relations if r.get('semantic_status') not in {'REJECTED','AMBIGUOUS_EVIDENCE'} and r.get('quality',{}).get('disposition')!='NOT_RECOMMENDED']
 if not relations:raise ValueError('No reviewable candidate relationships selected')
 originals=catalog(items,saved)
 ids={r[side]['id'] for r in relations for side in ['a','b']};nodes={n['id']:n for n in knowledge['nodes'] if n['id'] in ids}
 names={k:name('Chapter' if n.get('kind')=='BOOK_CHAPTER' else 'Framework',k,n['name']) for k,n in nodes.items()}
 relation_names={r['id']:name('Comparison',r['id'],('Candidate' if r['semantic_status']=='CANDIDATE' else 'Exploratory analogy')+' — '+(originals[r['a']['id']]['_framework'].get('chapter_title') or nodes[r['a']['id']]['name'])+' & '+(originals[r['b']['id']]['_framework'].get('chapter_title') or nodes[r['b']['id']]['name'])) for r in relations}
 files={};backlinks={}
 for k,n in nodes.items():
  meta={'source_id':n['item'],'source_revision':n['source_revision'],'source_state':n['state'],'candidate_status':'SOURCE' if n.get('kind')=='BOOK_CHAPTER' else 'SAVED_UNCONFIRMED' if n['state']=='SAVED' else 'CANDIDATE','independent_review':'PENDING','adoption_state':'NOT_ADOPTED'}
  canonical=origin_url+reference_link(n['item'],k,n['source_revision'],n['version'])
  body=header('node',k,n['version'],**meta)+'# '+kp.literal(n['name'])+'\n\nTEST_ONLY · 现有解释的只读投影；Saved 不代表用户确认，候选关系尚未采用。\n\n[在 Personal Insight 打开]('+canonical+')\n\n'
  if n.get('kind')!='BOOK_CHAPTER':
   body+='这是现有 Saved／研究候选的忠实解释投影，包含 AI 重构；不是来源逐字主张或已验证因果律。\n\n'+explanation(originals[k]['_framework'])
  assessment=next((a for a in knowledge['assessments'] if a['framework']['id']==k),None)
  if assessment:
   if not assessment['binding_valid']:raise ValueError('Chapter reconstruction revision mismatch')
   body+='## 解释候选\n\n'+ '\n\n'.join(kp.literal(assessment[f]) for f in ['value','overlap','transfer','limits'])+'\n\n'
  body+='## 关联比较（均未采用）\n\n'
  for r in relations:
   if k not in (r['a']['id'],r['b']['id']):continue
   target=r['b']['id'] if k==r['a']['id'] else r['a']['id'];rf=relation_names[r['id']]
   body+='- '+wikilink(rf,r['semantic_status'])+' → '+wikilink(names[target],kp.literal(nodes[target]['name']))+'\n'
  body+='\n## Evidence supporting this reading\n\n以下是与本次比较直接相关的来源原话；定位成功仅证明引文一致，不验证解释中的因果关系。\n\n'
  seen=set()
  for r in relations:
   for e in r['evidence']:
    if e['node_id']!=k or e['paragraph_id'] in seen:continue
    seen.add(e['paragraph_id']);body+='> '+kp.literal(e['quote']).replace('\n','\n> ')+'\n\n'
  body+='## Provenance\n\n'+kp.literal(originals[k]['_source']['title'])+'\n\nCanonical source, source revision and explanation version are retained in the note properties and the versioned Personal Insight link. No user judgment is inferred.\n'
  files[names[k]]=body
 for r in relations:
  fn=relation_names[r['id']];q=r['quality'];body=header('relation',r['id'],r['relation_version'],candidate_status=r['semantic_status'],relationship_type=r['type'],independent_review=r['independent_review'],adoption_state=r['adoption_state'],quality_disposition=q['disposition'],a_version=r['a'],b_version=r['b'])
  body+='# '+kp.literal('候选深化' if r['semantic_status']=='CANDIDATE' else '探索类比（不构成共同机制）')+'\n\n'+wikilink(names[r['a']['id']],'起点')+(' → ' if r['type']=='DEEPENS' else ' ↔ ')+wikilink(names[r['b']['id']],'终点')+'\n\n'
  body+='未采用 · 独立审阅待定 · 离线人工选段和 AI 重构，不是自动发现。\n\n## 两侧在讨论什么\n\n'
  for side in ['a','b']:
   node=originals[r[side]['id']];f=node['_framework'];a=next((a for a in knowledge['assessments'] if a['framework']['id']==node['id'] and a['binding_valid']),None)
   body+='**'+kp.literal(node['name'])+'**\n\n'+kp.literal(a['value'] if a else f.get('decision_question') or f.get('question') or '本来源没有单独的问题字段；请阅读关联解释。')+'\n\n'
  for label,key in [('关系解释','reason'),('方向','direction_rationale'),('新增解释价值','explanatory_gain'),('适用条件','conditions'),('差异','differences'),('失效边界','limits'),('来源与审阅','provenance')]:body+='## '+label+'\n\n'+kp.literal(r[key])+'\n\n'
  body+='## 有限证据摘录\n\n按端点分组展示支持比较的原话。引文一致不证明跨时代因果律；ASR 原话也不等同于核实后的业务结果。\n\n'
  for e in r['evidence']:
   body+='### '+kp.literal(nodes[e['node_id']]['name'])+'\n\n> '+kp.literal(e['quote']).replace('\n','\n> ')+'\n\n<details>\n<summary>Technical locator</summary>\n\n'+kp.literal(e['paragraph_id'])+' · '+kp.literal(e['source_revision'])+' · '+str(e['start'])+'–'+str(e['end'])+'\n\n</details>\n\n'
  files[fn]=body
 files['Home.md']=header('index','reasoning-network-v1',VERSION,candidate_status='NOT_ADOPTED')+'# Reasoning Network · TEST_ONLY\n\n离线选段与 AI 重构演示。独立审阅、用户采用均待定。原生 Graph 连线仅是导航；类型、方向、证据与限制在比较笔记及 canonical sidecar 中。候选深化和探索类比分开标注；拒绝及歧义案例仅留 canonical 审计侧车，不投影成默认边。\n\n'+'\n'.join('- '+wikilink(names[k],kp.literal(n['name'])) for k,n in nodes.items())+'\n'
 files['TEST_ONLY.txt']=MARKER
 hashes={n:kp.sha(v) for n,v in files.items()}
 # Backlinks are derived for verification only, never a separate knowledge store.
 import re
 for origin,body in files.items():
  for target in re.findall(r'\[\[([^\]|]+)',body):
   target+='.md'
   if target not in files:raise ValueError('Unresolved Wikilink')
   backlinks.setdefault(target,[]).append(origin)
 return {'schema_version':VERSION,'destination':str(dest),'relation_ids':sorted(relation_ids),'port':port,'files':files,'expected':hashes,'backlinks':backlinks,'plan_sha256':digest(hashes)}

def inspect(p):
 dest=kp.guard(p['destination']);found=kp.inventory(dest);manifest=dest/'projection-manifest.json'
 if found:
  if not manifest.exists():raise ValueError('Unknown destination; no files overwritten')
  complete='projection-complete.json' in found
  if 'TEST_ONLY.txt' in found and found['TEST_ONLY.txt']!=kp.sha(MARKER):raise ValueError('TEST_ONLY marker modified')
  m=json.loads(manifest.read_text())
  if m.get('schema_version')!=VERSION or m.get('destination')!=str(dest):raise ValueError('Manifest identity mismatch')
  if m.get('plan_sha256')!=p['plan_sha256'] or m.get('expected')!=p['expected']:raise ValueError('Source/selection/projection changed; make a separately reviewed version')
  for fn,h in m['expected'].items():
   if (fn in found and found[fn]!=h) or (complete and fn not in found):raise ValueError('Edited or missing managed note: '+fn)
 return {'mode':'PREVIEW','destination':str(dest),'create':[n for n in p['expected'] if n not in found],'skip':[n for n in p['expected'] if n in found],'notes':len([n for n in p['files'] if n.endswith('.md')]),'wikilink_targets':len(p['backlinks']),'writes':0}

def publish(root,p,confirmed_destination):
 dest=boundary(root,p['destination'])
 if str(kp.guard(confirmed_destination))!=str(dest):raise ValueError('Exact TEST_ONLY destination must be separately confirmed')
 # A preview is derived and may have been retained while canonical records
 # changed. Rebuild from current sources/sidecars before any destination write;
 # neither old valid bindings nor a caller-edited note plan grant authority.
 current=load_plan(root,dest,p['relation_ids'],port=p['port'])
 if current!=p:raise ValueError('Projection changed after preview; regenerate and inspect the current plan')
 preview=inspect(p)
 # Snapshot immutable scope: no updates, deletes or user-note overwrites.
 # Pending files and partial first publication are recoverable by exact retry.
 manifest={'schema_version':VERSION,'destination':str(dest),'plan_sha256':p['plan_sha256'],'expected':p['expected']}
 if not dest.exists():dest.mkdir(parents=True)
 # Write ownership manifest before notes. Exact retry checks any present note.
 mp=dest/'projection-manifest.json'
 if not mp.exists():immutable(mp,encoded(manifest).encode())
 for fn,body in p['files'].items():kp.exclusive_note(kp.child(dest,fn),body)
 immutable(dest/'projection-complete.json',encoded({'plan_sha256':p['plan_sha256'],'status':'COMPLETE'}).encode())
 return {**preview,'mode':'PUBLISHED','writes':len(preview['create'])}

def update_preview(p):
 """Explicit, recoverable replacement of unchanged managed output only."""
 dest=kp.guard(p['destination']);found=kp.inventory(dest)
 mp=kp.child(dest,'projection-manifest.json');journal=kp.child(dest,'projection-update.json')
 if not mp.exists():raise ValueError('Unknown destination; update requires an ownership manifest')
 active=json.loads(journal.read_text()) if journal.exists() else None
 if active and active.get('next_plan')!=p['plan_sha256']:raise ValueError('Unfinished projection update; retry the same plan')
 if active:
  backup=kp.child(dest,active['backup']);previous=json.loads(kp.child(backup,'projection-manifest.json').read_text())
 else:previous=json.loads(mp.read_text());backup=kp.child(dest,'.projection-history/'+previous['plan_sha256']+'-'+p['plan_sha256'])
 if previous.get('schema_version') not in {VERSION,LEGACY_VERSION} or previous.get('destination')!=str(dest):raise ValueError('Manifest identity mismatch')
 old=previous['expected'];new=p['expected']
 if digest(old)!=previous['plan_sha256']:raise ValueError('Invalid ownership manifest')
 for fn,h in old.items():
  kp.child(dest,fn)
  if found.get(fn)==h:continue
  # A journal authorizes only the exact old -> new transition, never arbitrary edits.
  if active and (fn not in found and fn not in new or found.get(fn)==new.get(fn) and fn in new):continue
  raise ValueError('Edited or missing managed note: '+fn)
 for fn in new:
  kp.child(dest,fn)
  if fn not in old and fn in found and (not active or found[fn]!=new[fn]):raise ValueError('Unowned target note: '+fn)
 if not active and previous['expected']==new:return {**inspect(p),'update':[],'retire':[],'backup':str(backup)}
 return {'mode':'UPDATE_PREVIEW','destination':str(dest),'create':[n for n in new if n not in found], 'update':[n for n in new if n in found and found[n]!=new[n]],'retire':[n for n in old if n not in new and n in found], 'backup':str(backup),'writes':0,'previous':previous}

def replace_owned(path,body,allowed):
 path=kp.guard(path)
 if path.exists() and kp.file_hash(path) not in allowed:raise ValueError('Concurrent manual edit: '+path.name)
 temp=kp.child(path.parent,'.'+path.name+'.projection-pending')
 kp.exclusive_note(temp,body)
 # Check again immediately before the atomic replace.
 if path.exists() and kp.file_hash(path) not in allowed:raise ValueError('Concurrent manual edit: '+path.name)
 os.replace(temp,path)
 kp.sync_dir(path.parent)

def update(root,p,confirmed_destination):
 dest=boundary(root,p['destination'])
 if str(kp.guard(confirmed_destination))!=str(dest):raise ValueError('Exact TEST_ONLY destination must be separately confirmed')
 if load_plan(root,dest,p['relation_ids'],port=p['port'])!=p:raise ValueError('Projection changed after preview; regenerate and inspect the current plan')
 preview=update_preview(p)
 if not any(preview[k] for k in ('create','update','retire')) and 'previous' not in preview:return {**preview,'mode':'UPDATED','writes':0}
 previous=preview['previous'];backup=kp.guard(preview['backup']);backup.mkdir(parents=True,exist_ok=True)
 journal=kp.child(dest,'projection-update.json')
 # Preserve the complete previous managed snapshot before making it invisible to Graph.
 if not journal.exists():
  for fn,h in previous['expected'].items():
   old=kp.child(dest,fn)
   if kp.file_hash(old)!=h:raise ValueError('Concurrent manual edit: '+fn)
   target=kp.child(backup,fn);target.parent.mkdir(parents=True,exist_ok=True);kp.exclusive_note(target,old.read_text())
  kp.exclusive_note(kp.child(backup,'projection-manifest.json'),encoded(previous))
  cp=kp.child(dest,'projection-complete.json')
  if cp.exists():kp.exclusive_note(kp.child(backup,'projection-complete.json'),cp.read_text())
  kp.exclusive_note(journal,encoded({'next_plan':p['plan_sha256'],'backup':str(backup.relative_to(dest))}))
 # On interruption the journal and immutable backup permit only an exact retry.
 for fn,body in p['files'].items():
  target=kp.child(dest,fn);allowed={p['expected'][fn]}
  if fn in previous['expected']:allowed.add(previous['expected'][fn])
  if target.exists() and kp.file_hash(target)==p['expected'][fn]:continue
  if target.exists():replace_owned(target,body,allowed)
  else:kp.exclusive_note(target,body)
 for fn in previous['expected']:
  if fn in p['expected']:continue
  target=kp.child(dest,fn)
  if target.exists():
   if kp.file_hash(target)!=previous['expected'][fn]:raise ValueError('Concurrent manual edit: '+fn)
   target.unlink()
 manifest={'schema_version':VERSION,'destination':str(dest),'plan_sha256':p['plan_sha256'],'expected':p['expected']}
 for fn,body in [('projection-manifest.json',encoded(manifest)),('projection-complete.json',encoded({'plan_sha256':p['plan_sha256'],'status':'COMPLETE'}))]:
  target=kp.child(dest,fn);replace_owned(target,body,{kp.file_hash(target)} if target.exists() else set())
 journal.unlink();kp.sync_dir(dest)
 return {k:v for k,v in {**preview,'mode':'UPDATED','writes':len(preview['create'])+len(preview['update'])+len(preview['retire'])}.items() if k!='previous'}

def load_plan(root,destination,ids,*,port=None):
 import sys
 from server import Store
 from insight_view import add_context
 s=Store.__new__(Store);s.root=kp.guard(root);s.events=[]
 items,q,_=s.imports();items=add_context(items,s.root,include_presentation=False)
 return plan(root,destination,items,s.saved_frameworks(),ids,port=port)

if __name__=='__main__':
 ap=argparse.ArgumentParser();ap.add_argument('mode',choices=['preview','publish','update-preview','update']);ap.add_argument('--relation-id',action='append',required=True);ap.add_argument('--confirmed-test-only-destination');ap.add_argument('--port',type=int);args=ap.parse_args()
 root=DATA_ROOT;destination=root/DESTINATION;p=load_plan(root,destination,args.relation_id,port=args.port)
 result=publish(root,p,args.confirmed_test_only_destination) if args.mode=='publish' else update(root,p,args.confirmed_test_only_destination) if args.mode=='update' else update_preview(p) if args.mode=='update-preview' else inspect(p)
 print(json.dumps(result,ensure_ascii=False,indent=2))
