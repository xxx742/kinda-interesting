"""Traceable local full-text search. No model calls, remote index, or stored second corpus."""
from read_metrics import timed
import re,datetime
from podcast_reading import show_label
CONCEPTS={
 'gtm':(['go-to-market','市场进入','进入市场','出海','商业化'],'GTM与市场进入相关；出海/商业化是相关决策场景，并非同义词'),
 'go-to-market':(['GTM','市场进入','出海','商业化'],'市场进入相关概念，非原文包含查询词'),
 '市场进入':(['GTM','go-to-market','进入市场','出海','商业化'],'市场进入与出海/商业化决策相关，并非词义相等')}
CONTEXT=['客户','渠道','市场','定价','本地化','用户','收入','品牌','产品','企业','经销','需求','竞争','销售']
def boundary_term(term):
 # 12-07: a query made of Latin letters and digits with at least one digit (155, 4155d5ce, A100) matches only as a whole token:
 # the characters right before and after must not be digits or Latin letters. Chinese and plain-word queries are unchanged.
 return bool(re.fullmatch(r'[A-Za-z0-9]+',term)) and any(c.isdigit() for c in term)

def locate(text,term):
 pattern=re.escape(term)
 if term=='出海':pattern=r'出海(?!量)'
 if term.casefold()=='gtm' or boundary_term(term):pattern=r'(?<![A-Za-z0-9])'+pattern+r'(?![A-Za-z0-9])'
 m=re.search(pattern,text,re.I);return m.start() if m else -1

def flatten(value,path=''):
 if isinstance(value,str):yield path,value
 elif isinstance(value,dict):
  for k,v in value.items():
   if k not in ('evidence','evidence_ids','run','content_sha256','source_id','analysis_id','model','prompt_version','skill_sha256','methods_sha256','generated_at','status','support_status','id','depends_on'):yield from flatten(v,path+'.'+k)
 elif isinstance(value,list):
  for n,v in enumerate(value):yield from flatten(v,path+f'.{n}')

@timed('matching')
def search(snapshot,query,filters=None,*,favorite_keys=()):
 from source_favorites import book_key
 q=query.strip();filters=filters or {};favorite_keys=set(favorite_keys)
 favorite_keys.update(i['_key'] for i in snapshot['items']
                      if i['kind']=='book' and book_key(i['book']['edition_sha256']) in favorite_keys)
 scope=filters.get('scope','all');related=str(filters.get('related','0')).lower() in ('1','true')
 if not q or len(q)>200:return []
 hidden={i['_key'] for i in snapshot['items'] if i.get('_discovery_hidden') and not (i.get('kind')=='book' and i.get('_library_visible'))}
 groups={}
 def add(item,text,field,metadata=False,target=None,evidence_id=None,offset=0):
  key=item['_key'];src=item['source'];date=src.get('published_at')
  if filters.get('favorites')=='1' and key not in favorite_keys:return
  target=target or {};knowledge=bool(target.get('analysis_id') or target.get('framework_id'))
  if key in hidden and not (scope=='insights' and (target.get('saved_analysis_id') or target.get('framework_id'))):return
  if scope=='sources' and (knowledge or field.startswith('Quick')):return
  if scope=='insights' and not knowledge:return
  if filters.get('source') and filters['source'] not in (src['name'],show_label(item)) or filters.get('kind') and filters['kind']!=item['kind']:return
  if filters.get('from') or filters.get('to'):
   try:day=datetime.datetime.fromisoformat(date.replace('Z','+00:00')).astimezone().date().isoformat()
   except (ValueError,TypeError,AttributeError):return
   if filters.get('from') and day<filters['from'] or filters.get('to') and day>filters['to']:return
  pos=locate(text,q);term=q;kind='Metadata Match' if metadata else 'Exact / Text Match';relation=''
  if pos<0:
   if metadata or not related:return
   terms,why=CONCEPTS.get(q.casefold(),([],''))
   for t in terms:
    p=locate(text,t)
    if p>=0:
     window=text[max(0,p-180):p+240]
     promotional=sum(x in window for x in ['榜单','开放申报','欢迎点击','提交您的','关注公众号','扫码'])>=2
     if not promotional and len({x for x in CONTEXT if x in window})>=2:pos=p;term=t;kind='Related Concept Match';relation=why;break
  if pos<0:return
  left=max(0,pos-65);right=min(len(text),pos+len(term)+100)
  entity='framework' if target.get('framework_id') or field.startswith(('Framework','已保存Framework')) else 'saved_analysis' if target.get('saved_analysis_id') else 'deep' if target.get('analysis_id') else 'quick' if field.startswith('Quick') else 'source'
  score,reason=score_hit(q,text,field,kind,entity,pos)
  hit={'score':score,'rank_reason':reason,'entity':entity,'location_label':location_label(field),'match_type':kind,'field':field,'snippet':('…' if left else '')+text[left:right]+('…' if right<len(text) else ''),'matched_term':text[pos:pos+len(term)],'query':q,'relation':relation,'evidence_id':evidence_id,'start':offset+pos,'end':offset+pos+len(term),**(target or {})}
  if item.get('_article_reading',{}).get('changed') and field in ('原文','标题'):
   from article_reading import clean
   hit['snippet']=clean(hit['snippet'])[0]
  group=groups.setdefault(key,{'item_key':key,'title':item.get('_article_reading',{}).get('display_title',item['title']),'source':src,'source_label':show_label(item),'published_at':date,'kind':item['kind'],'hits':[]})
  signature=(field,hit.get('analysis_id'),hit.get('framework_id'),hit.get('evidence_id'),kind)
  if any((h['field'],h.get('analysis_id'),h.get('framework_id'),h.get('evidence_id'),h['match_type'])==signature for h in group['hits']):return
  group['hits'].append(hit)
 # 12-07 r5: only human-readable content is searched (titles, source names, show notes / body text, 速览). Saved analyses, saved frameworks,
 # old Deep Dive analyses, ids, hashes and dates are not indexed.
 for item in snapshot['items']:
  add(item,item.get('_article_reading',{}).get('display_title',item['title']),'标题',True);add(item,item['source']['name'],'来源',True)
  add(item,'Book EPUB' if item['kind']=='book' else 'Podcast' if item['kind']=='episode' else '微信 Article','类型/日期',True)
  for e in item['evidence']:
   if e['kind']=='text':add(item,item['content']['text'][e['locator']['start']:e['locator']['end']],'节目简介' if item['kind']=='episode' else '原文',evidence_id=e['id'],offset=e['locator']['start'])
  for k in ['quick_insight','reason','boundary']:add(item,item.get('_quick',{}).get(k,''),'Quick.'+k)
 # Group books by immutable edition only in the result view. Every match keeps
 # its chapter/evidence/version endpoint; no new source identity is persisted.
 editions={}
 by_key={i['_key']:i for i in snapshot['items']}
 for key,row in list(groups.items()):
  item=by_key.get(key)
  if not item or item.get('kind')!='book':continue
  b=item['book'];edition=b['edition_sha256']
  for hit in row['hits']:hit.update(chapter_item=key,chapter_title=b['chapter_title'],source_revision=item.get('_revision'),edition_sha256=edition)
  if edition not in editions:
   row.update(edition_sha256=edition,title=item['title'].rsplit(' — ',1)[0]);editions[edition]=row
  else:editions[edition]['hits'].extend(row['hits']);del groups[key]
 rows=list(groups.values())
 for row in rows:
  row['hits'].sort(key=lambda h:(-h['score'],h.get('analysis_id') or '',h['field']))
  unique=[];seen=set()
  for h in row['hits']:
   signature=(h.get('chapter_item'),h.get('framework_id') or h.get('analysis_id'),h.get('evidence_id'),h['matched_term'].casefold(),h['snippet'],h['match_type'])
   if signature in seen:continue
   seen.add(signature);unique.append(h)
  row['favorite']=row['item_key'] in favorite_keys or any(hit.get('chapter_item') in favorite_keys for hit in unique)
  row['hits']=unique[:12];row['score']=row['hits'][0]['score'];row['match_tier']='related' if row['hits'][0]['match_type']=='Related Concept Match' else 'direct'
 rows.sort(key=lambda row:(not row['favorite'],-row['score'],row['item_key']))
 return rows


def score_hit(q,text,field,match_type,entity,pos):
 if match_type=='Related Concept Match':return (25 if entity in ('framework','saved_analysis','deep') else 20),'可选相关概念，低于直接匹配'
 main_name=field in ('Framework.name','已保存Framework.name')
 if main_name:return 150,'框架名称直接匹配'
 if field in ('标题','Saved.标题','已保存Framework.原文标题'):
  full=q.casefold()==text.casefold();return (145 if full and field=='标题' else 140 if full else 124),'标题直接匹配'
 if field.endswith('decision_question') or field.endswith('core_question'):return 130,'决策问题直接匹配'
 if '.dimensions.' in field and field.endswith('.name'):return 128,'分析维度名称直接匹配'
 if field in ('来源','Saved.来源','已保存Framework.来源'):return 110,'来源元数据匹配'
 if match_type=='Metadata Match':return 70,'类型或日期元数据匹配'
 if field.endswith('boundary') or 'evidence_repairs' in field:return 60,'限定或定位说明中的提及'
 if entity=='framework':return 112,'框架内容直接匹配'
 if entity=='saved_analysis':return 104,'已存分析直接匹配'
 if entity=='deep':return 100,'Deep Dive 直接匹配'
 if entity=='quick':return 96,'核心判断直接匹配'
 return 98,'原文直接匹配'


def location_label(field):
 if field.startswith(('Framework','已保存Framework')):return '分析框架'
 if field.startswith('Deep'):
  m=re.search(r'[.]steps[.](\d+)',field)
  return '论证第'+str(int(m[1])+1)+'步' if m else 'Deep Dive'
 if field.startswith('Quick'):return '核心判断'
 if '标题' in field:return '标题'
 if '来源' in field:return '来源'
 return field
