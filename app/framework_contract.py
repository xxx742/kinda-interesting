"""Candidate wire identities separate variable edges from declared choice rules."""
import copy
VERSION='framework-choices-v1'
IDS=[f'd{i}' for i in range(1,7)]
def schema_upgrade(schema):
 out=copy.deepcopy(schema);f=out['properties']['transferable_framework'];p=f['properties']
 p['dimensions']['items']['properties']['id']={'type':'string','enum':IDS};p['dimensions']['items']['required'].append('id')
 for k in ('from_dimension','to_dimension'):p['relations']['items']['properties'][k]={'type':'string','enum':IDS}
 rule={'type':'object','additionalProperties':False,'required':['from_dimension','to_choice','mechanism','assumptions'],'properties':{'from_dimension':{'type':'string','enum':IDS},'to_choice':{'type':'string','enum':['A','B','BOTH']},'mechanism':{'type':'string'},'assumptions':{'type':'string'}}}
 p['decision_rules']={'type':'array','items':rule};f['required'].append('decision_rules');return out

def resolve(response):
 out=copy.deepcopy(response);f=out['transferable_framework'];names={d['id']:d['name'] for d in f['dimensions']}
 if len(names)!=len(f['dimensions']) or any(k not in IDS for k in names):raise ValueError('Framework dimension ID duplicate/unknown')
 for r in f['relations']:
  if r['from_dimension'] not in names or r['to_dimension'] not in names:raise ValueError('Undeclared variable relationship')
  r['from_dimension']=names[r['from_dimension']];r['to_dimension']=names[r['to_dimension']]
 for r in f['decision_rules']:
  if r['from_dimension'] not in names:raise ValueError('Undeclared decision rule variable')
  r['from_dimension']=names[r['from_dimension']]
 validate(f);return out

def validate(f):
 rules=f.get('decision_rules',[]);names={d['name'] for d in f['dimensions']}
 if f['status']=='NONE' and rules:raise ValueError('Framework NONE contains decision rules')
 for r in rules:
  if set(r)!={'from_dimension','to_choice','mechanism','assumptions'} or r['from_dimension'] not in names or r['to_choice'] not in ('A','B','BOTH') or not r['mechanism'].strip() or not r['assumptions'].strip():raise ValueError('Invalid declared decision rule')
  branches=['a','b'] if r['to_choice']=='BOTH' else [r['to_choice'].lower()]
  if any(not f['choices'][b].strip() or not f['choices']['choose_'+b+'_when'].strip() for b in branches):raise ValueError('Decision rule lacks declared choice')
GUIDANCE='Framework接口：维度用唯一d1..d6身份；relations只表示已声明维度间的变量/机制关系。维度如何影响选择放decision_rules，to_choice只能A/B/BOTH，复用choices中已有分支；不能用“选择边界”等未声明节点。条件组合不是必然因果，signals须与分支和反转方向一致。NONE时decision_rules=[]。'
