"""Portable one-way Markdown; does not touch a real vault or alter model originals."""
import html,json,re
from urllib.parse import urlsplit

def clean(text):
 s=str(text or '')
 for _ in range(2):
  decoded=html.unescape(s)
  if decoded==s:break
  s=decoded
 s=re.sub(r'<(?=[A-Za-z/!])',lambda m:'\\<',s)
 def link(m):
  label,url=m.group(1),m.group(2)
  if url.startswith(('https://','http://','#')):return m[0]
  return '['+label+'](#source-evidence)' if not re.match(r'\w+:',url) else label
 return re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,s)
def unnumber(s):return re.sub(r'^\s*(?:\d+[.)、]|[-*])\s*','',clean(s))
def md_table(headers, rows):
 def cell(x):return clean(x).replace('|','\\|').replace('\n','<br>')
 return ['| '+' | '.join(headers)+' |','| '+' | '.join('---' for _ in headers)+' |']+['| '+' | '.join(cell(x) for x in row)+' |' for row in rows]+['']

def framework_lines(f):
 if f.get('method_contract')=='deep-reader-v2-lens':
  names={d['id']:d['name'] for d in f['dimensions']}
  return ['## '+clean(f['name']),'','基于来源的 AI 重构 · 作者未必明确提出此框架 · 未经用户确认','',clean(f['question']),'']+['- '+clean(d['name'])+'：'+clean(d['meaning']) for d in f['dimensions']]+['- '+clean(names.get(r['from_dimension'],r['from_dimension']))+' → '+clean(names.get(r['to_dimension'],r['to_dimension']))+'：'+clean(r['mechanism']) for r in f['relations']]+['','适用范围：'+clean(f['applies_within']),'']
 if f.get('method_contract') in ('shared-intelligence-v1','shared-intelligence-v2'):
  from shared_intelligence import markdown
  return [markdown({'title':f['name'],'methods':[f],'boundary':f['limits']},methods_only=True)]
 if f.get('method_contract'):
  return method_lines(f)
 lines=['## Framework Candidate','',clean(f.get('name') or 'NONE'),'']
 if f.get('status')!='PROPOSED':return lines+[clean(f.get('boundary','没有足够新增可迁移方法。')),'']
 if 'decision_question'in f:
  lines+=['**重复决策问题：** '+clean(f['decision_question']),'','### 分析维度','']
  lines+=md_table(['维度','要判断什么','如何改变选择'],[(d['name'],d['diagnostic_question'],d['why_choice_changes']) for d in f['dimensions']])
  lines+=['### 机制关系','','以下是AI提出的机制假设，不是已验证的因果规律。','']
  lines+=md_table(['已有关系','机制','成立条件'],[(r['from_dimension']+' → '+r['to_dimension'],r['mechanism'],r['assumptions']) for r in f['relations']])
  c=f['choices'];lines+=['### 分支选择','']+md_table(['选择','成立条件'],[('A · '+c['a'],c['choose_a_when']),('B · '+c['b'],c['choose_b_when'])])
  lines+=['### 验证与反证信号','']+md_table(['观察','支持判断','应改变判断'],[(x['observe'],x['supports'],x['refutes']) for x in f['signals']])
  d=f['different_domain'];lines+=['### 不同领域应用假设','','**UNVERIFIED · 尚未在该领域独立验证。**','',clean(d['domain'])+'：'+clean(d['application_hypothesis']),'','结构对应：'+clean(d['causal_mapping']),'','类比失效：'+clean(d['breaks_when']),'','**与原文相比的新增性：** '+clean(f['novelty_delta']),'']
 else:
  lines += [clean(f.get('shared_structure','')),'']+[f'{n}. '+unnumber(x) for n,x in enumerate(f.get('decision_steps',[]),1)]+['',clean(f.get('reversal','')),'']
 return lines+['**适用边界：** '+clean(f.get('boundary','')),'']

def atom_lines(a,linked=None):
 refs=[]
 for rid in dict.fromkeys(r['id'] for r in a.get('evidence',[])):
  refs.append('（原文 '+rid+'）' if linked is not None and rid in linked else '[原文 '+rid+'](#evidence-'+rid+')')
  if linked is not None:linked.add(rid)
 refs=' '.join(refs)
 return '- **'+a.get('support_status','UNVERIFIED')+'** '+clean(a.get('text',''))+(' '+refs if refs else '')

def method_lines(m):
 lines=['## '+clean(m['name']),'',clean(m['origin_type'])+' · 方法候选，非用户确认','',atom_lines(m['description']),'']
 for key,label in [('mechanism','机制'),('procedure','使用方法'),('conditions','适用条件'),('limits','局限')]:
  if m[key]:lines+=['### '+label,'']+[atom_lines(a) for a in m[key]]+['']
 return lines+[clean(m['adaptation']),'']

def render(row,framework_only=False,diagnostic=None):
 linked=set()
 def atom(x):return atom_lines(x,linked)
 source=row['source_snapshot'];a=row.get('analysis') or row['parent_analysis'];f=row.get('framework') or a.get('transferable_framework',{'status':'NONE'});sid=row.get('framework_id') or a['analysis_id'];kind='Framework Candidate' if framework_only else 'Saved Analysis'
 meta={'export_version':'knowledge-markdown-v1','id':sid,'title':source['title'],'kind':kind,'status':'SAVED','user_confirmed':False,'source':source['source']['name'],'published_at':source['source'].get('published_at'),'original_url':source['source']['url'],'source_id':source['source']['record_id'],'content_sha256':source['content']['sha256'],'analysis_id':a['analysis_id'],'analysis_version':a.get('schema_version','legacy-text-v1'),'prompt_version':a.get('prompt_version','NOT_RECORDED'),'skill':a.get('skill_version','NOT_RECORDED'),'model':a.get('model','NOT_RECORDED'),'effort':a.get('effort','NOT_RECORDED'),'saved_at':row['saved_at']}
 transcript=source.get('transcript') or {}
 if transcript.get('coverage') in ('FULL_ASR_UNREVIEWED','INCOMPLETE'):
  meta.update(transcript_coverage=transcript['coverage'],audio_sha256=transcript['audio_sha256'],raw_asr_sha256=transcript['provenance']['raw_asr_sha256'],asr_model_sha256=transcript['provenance']['model_sha256'],asr_tool_version=transcript['provenance']['tool_version'],asr_verification='UNREVIEWED')
 raw_url=source['source']['url'];u=urlsplit(raw_url)
 original_link='[原始来源]('+raw_url.replace('(','%28').replace(')','%29').replace('<','%3C').replace('>','%3E')+')' if u.scheme in ('https','http') and u.hostname and not u.username and not any(ord(c)<32 for c in raw_url) else '原始来源链接协议不安全，未创建可点击链接'
 lines=['---']+[k+': '+json.dumps(v,ensure_ascii=False) for k,v in meta.items()]+['---','','# '+clean(f.get('name') if framework_only and f.get('name') else source['title'])+' · '+kind,'','保存表示留存，不表示认同或事实验证。','',original_link+' · [论证](#argument-reconstruction) · [框架](#framework-candidate) · [证据](#source-evidence)','','## Argument Reconstruction','',clean(a.get('text','')),'']
 if a.get('schema_version') in ('shared-intelligence-v1','shared-intelligence-v2'):
  from shared_intelligence import markdown
  lines += [markdown(a),'']
 elif a.get('schema_version')=='editorial-deep-v1':
  from two_stage_deep import editorial_markdown
  lines += [editorial_markdown(a),'']
 elif a.get('schema_version')=='deep-intelligence-v2':
  lines+=['## '+clean(a['title']),'']
  for t in a['themes']:
   lines+=['### '+clean(t['title']),'',atom(t['viewpoint'])]+[atom(x) for x in t['details']]
   for c in t['cases']:lines+=['#### '+clean(c['title']),'']+[atom(x) for x in c['account']+c['explanation']]
   lines+=[atom(x) for x in t['explanation']+t['limits']]+['']
  lines+=['## 证据边界','']+[atom(x) for x in a['evidence_boundaries']]
  for c in a['challenges']:lines+=['### '+clean(c['question']),'']+[atom(x) for x in c['discussion']]
  for m in a['method_candidates']:lines+=method_lines(m)
 elif a.get('schema_version')=='argument-v2':
  lines+=['### 问题与作者主张','',clean(a['core_question']),'',clean(a['source_thesis']),'']+[atom(x) for x in a.get('source_thesis_parts',[])]+['','### 原文观察','']+[atom(x) for x in a['observations']]+['','### 关键假设','']+[atom(x) for x in a['key_assumptions']]+['','### 机制与推导','']
  for n,s in enumerate(a['steps'],1):
   lines+=['#### 步骤 '+str(n),'']+[atom(x) for x in s['parts']]+['','依赖：'+('、'.join('步骤 '+x.removeprefix('step') for x in s['depends_on']) or '来源观察'),'']+[atom(x) for x in s['assumptions']]+['']
  lines+=['### 竞争解释','']
  for rival in a['competing_explanations']:lines += [atom(x) for x in rival['parts']]+['','不同预测：'+clean(rival['different_prediction']),'','需要观察：'+clean(rival['evidence_needed']),'','当前判断：'+clean(rival['judgment']),'']
  lines+=['### 反转条件','']+[atom(x) for x in a['reversal_conditions']]+['']
 elif a.get('schema_version')=='argument-v1':
  lines+=['### 问题与作者主张','',clean(a['core_question']),'',clean(a['source_thesis']),'']
  for n,s in enumerate(a['steps'],1):lines+=['### 步骤 '+str(n),'','**模型标注 '+s['support_status']+'**：'+clean(s['claim']),'','假设：'+'；'.join(map(clean,s['assumptions'])),'']
  for r in a['competing_explanations']:lines+=['### 竞争解释','',clean(r['explanation']),'',clean(r['different_prediction']),'',clean(r['evidence_needed']),'',clean(r['judgment']),'']
  lines+=['### 反转条件','']+['- '+clean(x) for x in a['reversal_conditions']]+['']
 if framework_only:
  cut=lines.index('## Argument Reconstruction');prefix,argument=lines[:cut],lines[cut:];lines=prefix+framework_lines(f)+argument
 else:lines+=framework_lines(f)
 if diagnostic:lines+=['## 本轮质量诊断（非独立验证）','',clean(diagnostic['summary']),'']
 source_note='本地ASR派生文字，未经人工逐字核实。时间戳来自转写片段；覆盖完整不代表用词、发言归属或外部事实正确。音频和原始转写仍保存在Personal Insight私有Store，此Markdown仅为派生副本。' if transcript.get('coverage') in ('FULL_ASR_UNREVIEWED','INCOMPLETE') else '原文内容由RSS保存，图片未识读；下列为绑定原文hash的文字证据。'
 lines+=['## Evidence Boundary','',clean(a.get('boundary','原分析未单列边界；不可视为事实验证。')),'','## source-evidence','',source_note,'']
 cited=set()
 def collect(x):
  if isinstance(x,dict):
   if 'evidence_ids'in x:cited.update(x['evidence_ids'])
   if 'id' in x and 'quote' in x:cited.add(x['id'])
   for v in x.values():collect(v)
  elif isinstance(x,list):
   for v in x:collect(v)
 collect(a)
 if not cited:cited={e['id'] for e in source['evidence'] if e['kind']=='text'}
 for e in source['evidence']:
  if e['id'] in cited and e['kind']=='text':
   loc=e['locator'];timing=''
   if loc.get('segment_id'):
    def stamp(ms):return f'{ms//60000:02d}:{ms//1000%60:02d}.{ms%1000:03d}'
    timing='；segment '+loc['segment_id']+'；'+stamp(loc['start_ms'])+'–'+stamp(loc['end_ms'])+'；ASR未逐字核实'
   lines+=['### evidence-'+e['id'],'','字符 '+str(loc['start'])+'–'+str(loc['end'])+'；hash '+source['content']['sha256']+timing,'']+['> '+clean(p) for p in source['content']['text'][loc['start']:loc['end']].splitlines()]+['']
 return '\n'.join(lines).strip()+'\n'
