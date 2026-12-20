"""Existing Publisher RSS -> ContentItem; description evidence only, no ASR/audio download."""
import datetime,email.utils,hashlib,importlib.util,json,re,subprocess,sys,xml.etree.ElementTree as E
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import DATA_ROOT, WECHAT_ROOT

DATA=DATA_ROOT
sys.dont_write_bytecode=True;sys.path.insert(0,str(WECHAT_ROOT))
from transcript_evidence import description_evidence
from wechatrss_sync import plain,load_reader
from wechat_acquisition import atomic_bytes,atomic_json,ensure_private_directory,export_items,now_iso
FEEDS=[('乱翻书','https://feed.xyzfm.space/yxuruh3f9mc4'),('知行小酒馆','https://feed.xyzfm.space/j8yp8gxkmgqr'),('面基','https://feed.xyzfm.space/6hpdgggtxpxb')]  # 12-13 user: new-install examples
# 小宇宙 refuses direct RSS since 11-19; the samples read through Apple's directory (feedUrl == the URL above, checked 12-06).
FEED_APPLE_IDS={'https://feed.xyzfm.space/yxuruh3f9mc4':1591595410,'https://feed.xyzfm.space/j8yp8gxkmgqr':1559695855,'https://feed.xyzfm.space/6hpdgggtxpxb':1686741064}
def fetch_feed(url):
 from reader_settings import safe_url
 from podcast_processing import _request,MAX_PAGE_BYTES
 safe_url(url)
 return _request(url,limit=MAX_PAGE_BYTES)[2]
class SourceRefused(ValueError):
 """The feed address answered with a web page instead of RSS (an access-restricted page). Not retried around: the source refused."""
def parse_channel(raw):
 if re.match(br'\s*<(?:!doctype\s+html|html[\s>])',raw,re.I):raise SourceRefused('源站返回网页而不是 RSS（访问受限页）')
 if re.search(br'<!\s*(?:DOCTYPE|ENTITY)',raw.replace(b'\x00',b''),re.I):raise ValueError('DTD/entity refused')
 root=E.fromstring(raw)
 atom='{http://www.w3.org/2005/Atom}'
 if root.tag==atom+'feed':
  ch=E.Element('channel')
  E.SubElement(ch,'title').text=''.join(root.find(atom+'title').itertext()) if root.find(atom+'title') is not None else ''
  for entry in root.findall(atom+'entry'):
   item=E.SubElement(ch,'item')
   for source,target in [('title','title'),('id','guid'),('summary','description'),('content','{http://purl.org/rss/1.0/modules/content/}encoded')]:
    node=entry.find(atom+source)
    if node is not None:E.SubElement(item,target).text=''.join(node.itertext())
   for link in entry.findall(atom+'link'):
    if link.get('rel','alternate')=='alternate' and link.get('href'):
     E.SubElement(item,'link').text=link.get('href');break
   published=entry.findtext(atom+'published')
   if published:
    try:E.SubElement(item,'pubDate').text=email.utils.format_datetime(datetime.datetime.fromisoformat(published))
    except ValueError:pass
  if ch.findtext('title'):return ch
 ch=root.find('channel')
 if ch is None or not ch.findtext('title'):raise ValueError('Expected podcast show RSS channel')
 return ch
APPLE_HOST='itunes.apple.com'
def apple_lookup(params, *, endpoint='lookup', deadline=None):
 """Apple Podcasts' public directory (Search API lookup), JSON. Read-only; no account or key."""
 from urllib.parse import urlencode
 from podcast_processing import _request,MAX_PAGE_BYTES
 raw=_request('https://'+APPLE_HOST+'/'+endpoint+'?'+urlencode(params),limit=MAX_PAGE_BYTES,allow_hosts={APPLE_HOST},deadline=deadline)[2]
 return json.loads(raw or b'{}').get('results') or []
def apple_feed_identity(url):
 """Use HTTPS for directory records that still publish the legacy HTTP spelling."""
 return ('https://' + url[7:] if url.startswith('http://') else url).rstrip('/')
def apple_show(DATA,feed_url,name=None):
 """The Apple directory entry for a show, matched by its own publisher feed URL (identity check), cached in publisher/apple-directory.json.
 Not cached yet and a show name known: search Apple's public directory once by name; only an entry whose feedUrl is exactly this
 subscription's URL is accepted, then remembered so later refreshes skip the search."""
 path=DATA/'publisher/apple-directory.json';known=json.loads(path.read_text()) if path.exists() else {}
 if feed_url in known or not name:return known.get(feed_url)
 try:rows=apple_lookup({'media':'podcast','term':name,'limit':16,'country':'CN'},endpoint='search')
 except Exception:return None
 key=feed_url.rstrip('/')
 hit=next((r for r in rows if isinstance(r,dict) and r.get('kind')=='podcast' and type(r.get('collectionId')) is int
           and isinstance(r.get('feedUrl'),str) and r['feedUrl'].rstrip('/')==key),None)
 if not hit:return None
 show={'collection_id':hit['collectionId'],'name':str(hit.get('collectionName') or name)[:160],'verified_at':now_iso(),'check':'Apple feedUrl == subscription URL'}
 try:
  import os,tempfile
  ensure_private_directory(DATA,Path('publisher'))
  fd,tmp=tempfile.mkstemp(prefix='.apple-directory-',dir=path.parent)
  with os.fdopen(fd,'w') as f:json.dump({**known,feed_url:show},f,ensure_ascii=False,indent=1)
  os.chmod(tmp,0o600);os.replace(tmp,path)
 except OSError:pass  # the lookup still serves this refresh; it is simply repeated next time
 return show
def apple_episodes(collection_id,limit=60):
 rows=apple_lookup({'id':collection_id,'media':'podcast','entity':'podcastEpisode','limit':limit})
 show=next((r for r in rows if r.get('wrapperType')=='track' and r.get('kind')=='podcast'),None)
 return show,[r for r in rows if r.get('wrapperType')=='podcastEpisode']
def publication(x):
 try:
  parsed=email.utils.parsedate_to_datetime(x.findtext('pubDate'))
  return parsed.isoformat() if parsed.tzinfo else None
 except (ValueError,TypeError,IndexError):return None
def apple_capture(DATA,name,url,show,stable,imported,covers,stamp,eligibility,limit=None,*,allow_https_upgrade=False):
 """The publisher feed refused us; read the same show from Apple Podcasts' public directory. Same item shape and writer as RSS;
 the subscription keeps its feed URL as identity. Episodes already imported (any system, e.g. a pasted 小宇宙 link) are skipped."""
 meta,eps=apple_episodes(show['collection_id'])
 catalog_url=(meta or {}).get('feedUrl') or ''
 identity=apple_feed_identity(catalog_url) if allow_https_upgrade else catalog_url.rstrip('/')
 if identity!=url.rstrip('/'):raise ValueError('Apple directory entry no longer matches this feed')
 rows=[];excluded={'ARCHIVE':0,'DATE_REQUIRED':0,'FUTURE':0,'ALREADY_IMPORTED':0};eligible=0
 for e in eps:
  date=e.get('releaseDate');date=datetime.datetime.fromisoformat(date.replace('Z','+00:00')).isoformat() if date else None
  state=eligibility(date)
  if state!='ACTIVE':excluded[state]+=1;continue
  guid=e.get('episodeGuid') or str(e.get('trackId'))
  xyz=re.fullmatch(r'[0-9a-f]{24}',guid or '')
  eid,canonical=stable.get((url,guid),('publisher-'+hashlib.sha256((url+'\0'+guid).encode()).hexdigest()[:24],guid))
  if canonical in imported or (url,guid) in stable:excluded['ALREADY_IMPORTED']+=1;continue  # never rewrite an episode we already hold (keeps its 速览 valid)
  eligible+=1
  if limit is not None and len(rows)>=limit:continue
  text=plain(e.get('description') or e.get('shortDescription') or '')[0];h=hashlib.sha256(text.encode()).hexdigest()
  link='https://www.xiaoyuzhoufm.com/episode/'+guid if xyz else (e.get('trackViewUrl') or '')
  ms=e.get('trackTimeMillis');duration='%02d:%02d:%02d'%(ms//3600000,ms//60000%60,ms//1000%60) if isinstance(ms,int) else None
  item={'schema_version':'1.0','id':eid,'kind':'episode','title':e.get('trackName') or 'Untitled','source':{'system':'PublisherRSS','name':name,'url':link,'published_at':date,'captured_at':stamp,'record_id':canonical},'access':{'status':'partial','reason':'基于节目简介（经 Apple 播客目录）· 未转录；未下载或收听音频'},'content':{'text':text,'sha256':h},'evidence':description_evidence(text),'recommendation':{'priority':'CANNOT_ASSESS','reasons':['QUICK_INSIGHT_PENDING'],'evidence_ids':[],'method':'Publisher notes via Apple Podcasts directory, not analyzed'},'processing':{'status':'pending','is_fixture':False,'limitations':['DESCRIPTION_ONLY_NOT_TRANSCRIBED','QUICK_INSIGHT_PENDING']},'podcast':{'cover_url':covers.get(url) or meta.get('artworkUrl600'),'duration':duration,'audio_url':e.get('episodeUrl'),'guid':guid,'feed_url':url,'evidence_scope':'DESCRIPTION_ONLY_NOT_TRANSCRIBED','via':'APPLE_PODCASTS_DIRECTORY','apple_collection_id':show['collection_id']}}
  load_reader().validate_item(item,DATA);rows.append(item)
 created=0
 for item in rows:
  basis={**item,'source':{k:v for k,v in item['source'].items() if k!='captured_at'}}
  digest=hashlib.sha256(json.dumps(basis,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16];dest=DATA/'imports/podcast'/f'{item["id"]}--{digest}.json'
  if not dest.exists():atomic_json(dest,item,DATA);created+=1
 return {'status':'SUCCESS','transport':'APPLE_PODCASTS_DIRECTORY','error':'本次经 Apple 播客目录获取' if allow_https_upgrade else '源站拒绝访问 RSS；本次经 Apple 播客目录获取','episodes':len(rows),'created':created,'unchanged':len(rows)-created,'excluded':excluded,'eligible':eligible,'model_calls':0,'media_fetches':0}
def capture(limit=None,replay=None,root=None,feeds=None,on_source=None):
 DATA=Path(root) if root is not None else globals()["DATA"]
 prior=json.loads(Path(replay).read_text()) if replay else []
 aliases={};stable={};imported=set();covers={}
 for p in (DATA/'imports/podcast').glob('*.json'):
  item=json.loads(p.read_text())
  imported.add(item['source'].get('record_id'))
  if item.get('podcast',{}).get('feed_url') and item['podcast'].get('cover_url'):covers[item['podcast']['feed_url']]=item['podcast']['cover_url']
  if item['source']['system']=='PublisherRSS':
   aliases[(item['source']['name'],item['source']['url'])]=item['source']['record_id']
   stable[(item.get('podcast',{}).get('feed_url'),item.get('podcast',{}).get('guid'))]=(item['id'],item['source']['record_id'])
 stamp=now_iso();out=ensure_private_directory(DATA,Path('publisher/acquisitions')/stamp.replace(':',''));receipts=[]
 from reader_settings import sources
 from podcast_policy import eligibility
 subscriptions=[r for r in sources(DATA) if r['kind']=='podcast' and r['enabled']]
 directory={r['url']:{'collection_id':r['apple_collection_id']} for r in subscriptions if r.get('apple_collection_id')}
 selected=feeds if feeds is not None else [(r['name'],r['url']) for r in subscriptions]
 for name,url in selected:
  result={'name':name,'url':url,'captured_at':stamp,'mode':'OFFLINE_REPLAY' if replay else 'LIVE'}
  try:
   if not replay and url in directory:
    result.update(apple_capture(DATA,name,url,directory[url],stable,imported,covers,stamp,eligibility,limit,allow_https_upgrade=True));receipts.append(result)
    if on_source:on_source(result)
    continue
   if replay:
    source=next(x for x in prior if x['url']==url and x['status']=='SUCCESS');raw=(DATA/source['snapshot']).read_bytes()
   else:
    raw=fetch_feed(url)
   try:ch=parse_channel(raw)
   except SourceRefused:
    show=None if replay else apple_show(DATA,url,name)
    if not show:raise
    result.update(apple_capture(DATA,name,url,show,stable,imported,covers,stamp,eligibility,limit));receipts.append(result)
    if on_source:on_source(result)
    continue
   snapshot=out/(hashlib.sha256(url.encode()).hexdigest()[:12]+'.xml');atomic_bytes(snapshot,raw,DATA)
   cover=next((x.attrib.get('href') for x in ch if x.tag.endswith('}image')),None)
   rows=[];seen=set();excluded={'ARCHIVE':0,'DATE_REQUIRED':0,'FUTURE':0};eligible=0
   for x in ch.findall('item'):
    date=publication(x);state=eligibility(date)
    if state!='ACTIVE':excluded[state]+=1;continue
    eligible+=1
    if limit is not None and len(rows)>=limit:continue
    link=x.findtext('link') or '';guid=x.findtext('guid') or link;body=x.findtext('{http://purl.org/rss/1.0/modules/content/}encoded') or x.findtext('description') or ''
    text=plain(body)[0];h=hashlib.sha256(text.encode()).hexdigest()
    episode=re.search(r'/episode/([a-f0-9]{24})',link);canonical=aliases.get((name,link),episode[1] if episode else guid)
    if canonical in seen:continue
    seen.add(canonical);eid,canonical=stable.get((url,guid),('publisher-'+hashlib.sha256((url+'\0'+canonical).encode()).hexdigest()[:24],canonical))
    ev=description_evidence(text)
    enclosure=x.find('enclosure');audio_url=enclosure.attrib.get('url') if enclosure is not None else None
    duration=x.findtext('{http://www.itunes.com/dtds/podcast-1.0.dtd}duration')
    item={'schema_version':'1.0','id':eid,'kind':'episode','title':x.findtext('title') or 'Untitled','source':{'system':'PublisherRSS','name':name,'url':link,'published_at':date,'captured_at':stamp,'record_id':canonical},'access':{'status':'partial','reason':'基于节目简介 · 未转录；未下载或收听音频'},'content':{'text':text,'sha256':h},'evidence':ev,'recommendation':{'priority':'CANNOT_ASSESS','reasons':['QUICK_INSIGHT_PENDING'],'evidence_ids':[],'method':'Publisher RSS only, not analyzed'},'processing':{'status':'pending','is_fixture':False,'limitations':['DESCRIPTION_ONLY_NOT_TRANSCRIBED','QUICK_INSIGHT_PENDING']},'podcast':{'cover_url':cover,'duration':duration,'audio_url':audio_url,'guid':guid,'feed_url':url,'evidence_scope':'DESCRIPTION_ONLY_NOT_TRANSCRIBED'}}
    transcript=next((t for t in x if t.tag.endswith('}transcript') and t.attrib.get('url')),None)
    if transcript is not None and transcript.attrib['url'].startswith('https://'):
     item['podcast'].update(transcript_url=transcript.attrib['url'],transcript_type=transcript.attrib.get('type',''))
    load_reader().validate_item(item,DATA);rows.append(item)
   # Reuse existing immutable writer, at the podcast boundary.
   created=0
   for item in rows:
    basis={**item,'source':{k:v for k,v in item['source'].items() if k!='captured_at'}}
    digest=hashlib.sha256(json.dumps(basis,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16];dest=DATA/'imports/podcast'/f'{item["id"]}--{digest}.json'
    if not dest.exists():atomic_json(dest,item,DATA);created+=1
   from podcast_policy import local_timezone_name
   result.update(status='SUCCESS',snapshot=str(snapshot.relative_to(DATA)),sha256=hashlib.sha256(raw).hexdigest(),episodes=len(rows),created=created,unchanged=len(rows)-created,excluded=excluded,eligible=eligible,automatic_window_days=21,timezone=local_timezone_name(),model_calls=0,media_fetches=0)
  except SourceRefused as e:result.update(status='SOURCE_REFUSED',error=str(e))
  except Exception as e:result.update(status='FAILED',error='RSS fetch/parse failed: '+type(e).__name__)
  receipts.append(result)
  if on_source:on_source(result)
 atomic_json(out/'receipt.json',receipts,DATA);print(json.dumps(receipts,ensure_ascii=False,indent=2));return receipts
if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser();p.add_argument('--replay',type=Path);args=p.parse_args();capture(replay=args.replay)
