#!/usr/bin/env python3
"""WeChatRSS incremental importer. Existing provider/token, ContentItem v1, no model calls."""
from __future__ import annotations
import base64,ssl,html
import argparse,datetime as dt,email.utils,getpass,hashlib,importlib.util,json,os,re,sys,tempfile,urllib.error,urllib.parse,urllib.request,xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import DATA_ROOT, SERVER_FILE

from wechat_acquisition import (AcquisitionError,MAX_BYTES,atomic_json,atomic_bytes,canonical_wechat_content,
                                ensure_private_directory,export_items,normalize_date,now_iso,sha256,slug,
                                split_capture_stats,validate_cli_data_root)
# Compatibility for existing WeChatRSS subscriptions and receipts.
LEGACY_ORIGIN='https://wechatrss.waytomaster.com'
ORIGIN='http://127.0.0.1:8001'

def configured_origin():
 value=os.environ.get('WECHATRSS_ORIGIN',ORIGIN).rstrip('/')
 u=urllib.parse.urlsplit(value)
 if u.path or u.query or u.fragment or u.username or u.password or not u.hostname:
  raise AcquisitionError('WeChatRSS 需要填写服务地址，不含路径或凭据')
 if u.scheme=='http' and u.hostname in ('127.0.0.1','localhost') and u.port not in (0,):
  return value
 if u.scheme=='https' and u.port in (None,443):
  from reader_settings import safe_url
  return safe_url(value)
 raise AcquisitionError('WeChatRSS 服务须使用本机 HTTP 或公开 HTTPS')

def feed_origin(url):
 u=urllib.parse.urlsplit(url)
 origin=f'{u.scheme}://{u.netloc}'
 allowed={configured_origin()}
 if 'WECHATRSS_ORIGIN' not in os.environ:allowed.add(LEGACY_ORIGIN)
 if origin not in allowed or u.query or u.fragment or u.username or u.password:
  raise AcquisitionError('微信来源须使用已配置的 WeChatRSS 服务地址，无查询参数或凭据')
 safe_feed_path(u.path)
 return origin
PRIVATE=DATA_ROOT
BASELINE=PRIVATE/'wechat-trial-t0/2026-10-16T11-24-57-279Z/articles.json'
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):raise AcquisitionError('redirect refused; authentication may be required')
class TextReader(HTMLParser):
 def __init__(self):super().__init__();self.out=[];self.skip=0;self.images=0;self.media=0
 def handle_starttag(self,t,a):
  if t in ['script','style']:self.skip+=1
  if t in ['p','div','section','br','h1','h2','h3']:self.out.append('\n')
  if t=='img':self.images+=1
  if t in ['video','audio','iframe']:self.media+=1
 def handle_endtag(self,t):
  if t in ['script','style'] and self.skip:self.skip-=1
  if t in ['p','div','section']:self.out.append('\n')
 def handle_data(self,d):
  if not self.skip:self.out.append(d)
def plain(body):
 p=TextReader();p.feed(body)
 return re.sub(r'\n[ \t]*\n+','\n\n',''.join(p.out)).strip(),p.images,p.media
def child(node,*names):
 for x in node:
  if x.tag.rsplit('}',1)[-1].lower() in names:return ''.join(x.itertext()).strip()
 return ''
def normalize(raw,expected_id):
 if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',raw,re.I):raise AcquisitionError('DTD/entities refused')
 try:r=ET.fromstring(raw)
 except ET.ParseError:raise AcquisitionError('response not valid XML') from None
 if r.tag!='rss' or r.find('channel') is None:raise AcquisitionError('response not RSS; not a successful empty feed')
 ch=r.find('channel');rows=[]
 for n in ch.findall('item'):
  url=child(n,'link');parsed=urllib.parse.urlsplit(url);q=urllib.parse.parse_qs(parsed.query)
  biz=q.get('__biz',[''])[0];mid=q.get('mid',[''])[0];idx=q.get('idx',[''])[0]
  if parsed.scheme!='https' or parsed.hostname!='mp.weixin.qq.com' or biz!=expected_id or not mid.isdigit() or not idx.isdigit():
   raise AcquisitionError('article URL identity/source mismatch; source withheld')
  body=child(n,'encoded','content') or child(n,'description','summary')
  text,images,media=plain(body)
  blocked=bool(re.search(r'请先登录|登录后查看|登录失效|please log.?in|sign in to continue',text[:2000],re.I))
  if blocked:text=''
  title=child(n,'title') or 'Untitled';author=child(n,'author','creator');normalization=None
  if not blocked:
   from article_reading import recover
   reading=recover(title,text,author)
   if reading['body_recovered_from_title']:
    text='\n\n'.join(reading['paragraphs'])
    normalization={'method':'rss-reading-v1','body_recovered_from_title':True,'original_title':title}
   elif reading['title_kind']=='SOURCE_EXCERPT':
    normalization={'method':'rss-reading-v1','original_title':title,'display_title':reading['display_title']}
  date=child(n,'pubdate','published','updated')
  try:published=email.utils.parsedate_to_datetime(date).astimezone(dt.timezone.utc).isoformat() if date else None
  except (TypeError,ValueError):published=normalize_date(date)
  if date and not re.search(r'(?:[+-]\d{4}|GMT|UTC|Z|[+-]\d{2}:\d{2})$',date,re.I):published=None
  capture_stats=None
  if text:
   text,capture_stats=split_capture_stats(text)
  rows.append({'identity':f'wechat:{biz}:{mid}:{idx}','account_id':biz,'title':title,
    'author':author,'url':url,'guid':child(n,'guid'),'published_at':published,
    **({'normalization':normalization} if normalization else {}),
    **({'capture_stats':capture_stats} if capture_stats else {}),
    'text':text,'text_sha256':sha256(text.encode()),'html':body,'html_sha256':sha256(body.encode()),
    'images':images,'embedded_media':media,'access':'unavailable' if blocked else 'partial' if text else 'metadata_only',
    'body_kind':'LONG_RSS_TEXT_UNVERIFIED' if len(text)>=1000 else 'SHORT_TEXT_POSSIBLE_SUMMARY' if text else 'NO_READABLE_BODY'})
 return rows,{'last_build_date_raw':child(ch,'lastbuilddate','updated'),'feed_title':child(ch,'title')}
NATIVE_FEED = re.compile(r'/feed/MP_WXS_([0-9]+)\.xml')

def native_feed(path):
 return NATIVE_FEED.fullmatch(path)

def safe_feed_path(path):
 if not native_feed(path) and not re.fullmatch(r'/api/rss/[A-Za-z0-9=]+',path):raise AcquisitionError('unexpected WeChatRSS feed path')
 return path

def feed_account(path):
 safe_feed_path(path)
 native = native_feed(path)
 return base64.b64encode(native[1].encode('ascii')).decode('ascii') if native else path.rsplit('/',1)[-1]
def fetch_source(path,token,*,origin=None):
 origin=feed_origin((origin or configured_origin())+path)
 if native_feed(path):token=None
 url=origin+path+('?' + urllib.parse.urlencode({'token':token}) if token else '')
 receipt={'endpoint':origin+path,'started_at':now_iso(),'automatic_retries':0,'authentication':'existing WeChatRSS query token supplied by caller; omitted from receipts','auth_supplied':bool(token),'http_status':None}
 try:
  req=urllib.request.Request(url,headers={'Accept':'application/rss+xml, application/xml','User-Agent':'personal-insight-rss/1.0'})
  context=ssl.create_default_context()
  # python.org builds on macOS may lack a configured OpenSSL CA bundle.
  # Add the OS trust bundle, keeping normal hostname/certificate verification.
  if sys.platform=='darwin' and Path('/etc/ssl/cert.pem').is_file():context.load_verify_locations('/etc/ssl/cert.pem')
  handlers=[NoRedirect(),urllib.request.HTTPSHandler(context=context)]
  if urllib.parse.urlsplit(origin).hostname in ('127.0.0.1','localhost'):handlers.append(urllib.request.ProxyHandler({}))
  with urllib.request.build_opener(*handlers).open(req,timeout=20) as response:
   receipt['http_status']=response.status;body=response.read(MAX_BYTES+1)
   if len(body)>MAX_BYTES:raise AcquisitionError('response exceeds 8 MiB')
  receipt.update(response_sha256=sha256(body),bytes=len(body));return body,receipt
 except urllib.error.HTTPError as e:
  receipt.update(http_status=e.code,error_class='HTTPError',error='authorization rejected' if e.code in [401,403] else 'HTTP response error')
  try:
   detail=json.loads(e.read(8192));errors=detail.get('detail',[]) if isinstance(detail,dict) else []
   if isinstance(errors,list) and any(isinstance(x,dict) and x.get('loc')==['query','token'] and x.get('type')=='missing' for x in errors):
    receipt.update(error='Required RSS token is missing',missing_credential=True)
  except (ValueError,OSError):pass
 except (urllib.error.URLError,TimeoutError,OSError,AcquisitionError) as e:
  receipt.update(error_class=type(e).__name__,error=str(e) if isinstance(e,AcquisitionError) else 'network/request failed; raw exception withheld')
 finally:receipt['finished_at']=now_iso()
 return None,receipt
def redact(raw,token):
 text=raw.decode('utf-8',errors='strict').replace(token,'[REDACTED]')
 text=re.sub(r'([?&](?:amp;)?(?:token|api_key|access_token)=)[^\s"\x27<>\]&]+',r'\1[REDACTED]',text,flags=re.I)
 if token in text:raise AcquisitionError('credential redaction failed')
 return text.encode()
def item_for(a,account,captured):
 h=a['text_sha256'];ev=[];start=0
 for i,p in enumerate(a['text'].split('\n\n')):
  end=start+len(p)
  if p.strip():ev.append({'id':f'p{i:04}','kind':'text','content_sha256':h,'locator':{'start':start,'end':end}})
  start=end+2
 return {'schema_version':'1.0','id':'wechat-'+sha256(account['id'].encode())[:12]+'-'+a['identity'].split(':')[-2]+'-'+a['identity'].split(':')[-1],
 'kind':'article','title':a['title'],'source':{'system':'WeChatRSS','name':account['name'],'url':a['url'],'published_at':a['published_at'],'captured_at':captured,'record_id':a['identity'],**({'capture_stats':a['capture_stats']} if a.get('capture_stats') else {})},
 'access':{'status':a['access'],'reason':'Preserved RSS text; original-page completeness and media not independently verified.'},
 'content':{'text':a['text'],'sha256':h},'evidence':ev,
 'recommendation':{'priority':'CANNOT_ASSESS','reasons':['QUICK_INSIGHT_PENDING'],'evidence_ids':[],'method':'not analyzed; RSS ingestion only'},
 'processing':{'status':'pending','is_fixture':False,**({'normalization':a['normalization']} if a.get('normalization') else {}),'limitations':['QUICK_INSIGHT_PENDING','HTML-to-text: block newlines, script/style omitted, entities decoded; Unicode offsets bind normalized text.','Images/video references retained in private source HTML; media not fetched.']}}
def known_versions(root,baseline):
 known={(a['identity'],a['text_sha256']) for a in baseline}
 for p in (root/'imports/wechat').glob('*.json'):
  x=json.loads(p.read_text());known.add((x['source']['record_id'],x['content']['sha256']))
  _,canon_sha,_=canonical_wechat_content(x)
  known.add((x['source']['record_id'],canon_sha))
 return known
def load_reader():
 spec=importlib.util.spec_from_file_location('content_reader',SERVER_FILE)
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def run(config,root,token=None,replay=None,aggregate=False):
 stamp=now_iso();runid=stamp.replace(':','').replace('-','');out=ensure_private_directory(root,Path('wechat/acquisitions')/runid)
 baseline=json.loads((root/BASELINE.relative_to(PRIVATE)).read_text()) if (root/BASELINE.relative_to(PRIVATE)).exists() else [];known=known_versions(root,baseline);original={(a['identity'],a['text_sha256']) for a in baseline};reader=load_reader()
 totals={'received':0,'new_to_local':0,'duplicates':0,'baseline_duplicates':0,'exports_created':0,'exports_unchanged':0,'failed_sources':0}
 sources=[];index=[]
 accounts=list(config['accounts']);aggregate_rows={};aggregate_receipt=None
 origin=feed_origin((config.get('origin') or configured_origin())+'/api/rss/all')
 if aggregate and not replay:
  raw,aggregate_receipt=fetch_source('/api/rss/all',token,origin=origin)
  if raw is not None:
   clean=redact(raw,token) if token else raw
   if re.search(br'<!\s*(?:DOCTYPE|ENTITY)\b',clean,re.I):raise AcquisitionError('DTD/entities refused')
   feed=ET.fromstring(clean);channel=feed.find('channel')
   if feed.tag!='rss' or channel is None:raise AcquisitionError('response not RSS')
   atomic_bytes(out/'aggregate.sanitized.xml',clean,root)
   known_accounts={a['id'] for a in accounts}
   for node in channel.findall('item'):
    biz=urllib.parse.parse_qs(urllib.parse.urlsplit(child(node,'link')).query).get('__biz',[''])[0]
    if not re.fullmatch(r'[A-Za-z0-9=]+',biz):raise AcquisitionError('Aggregate item missing safe source identity')
    if biz not in known_accounts:
     accounts.append({'id':biz,'name':'WeChatRSS · '+biz,'feed_path':'/api/rss/'+biz});known_accounts.add(biz)
    aggregate_rows.setdefault(biz,[]).append(node)
 for account in accounts:
  status={'account_id':account['id'],'name':account['name'],'provider_health_at_config':account.get('provider_health','UNKNOWN'),'endpoint':origin+account['feed_path']}
  try:
   safe_feed_path(account['feed_path'])
   if aggregate and not replay:
    request={**aggregate_receipt,'mode':'LIVE_AGGREGATE','projection':'Items grouped by original URL __biz; absent sources are not proof of empty publishing'}
    if aggregate_receipt.get('http_status')==200:
     feed=ET.Element('rss');channel=ET.SubElement(feed,'channel');ET.SubElement(channel,'title').text=account['name']
     for node in aggregate_rows.get(account['id'],[]):channel.append(node)
     raw=ET.tostring(feed,encoding='utf-8')
    else:raw=None
   elif replay:
    previous=next((s for s in replay['sources'] if s['account_id']==account['id']),None)
    if not previous or not previous.get('snapshot'):status.update(status='SOURCE_UNAVAILABLE',error='No successful snapshot for offline replay');totals['failed_sources']+=1;sources.append(status);continue
    raw=(root/previous['snapshot']).read_bytes();request={'mode':'OFFLINE_REPLAY','http_status':None,'snapshot':previous['snapshot']}
   else:raw,request=fetch_source(account['feed_path'],token,origin=origin)
   status['request']=request
   if raw is None:
    status['status']='AUTH_REQUIRED' if request.get('http_status') in [401,403] or request.get('missing_credential') else 'SOURCE_UNAVAILABLE';totals['failed_sources']+=1;sources.append(status);continue
   # Redacted snapshots preserve article HTML and contain no RSS authentication token.
   clean=redact(raw,token) if token and not native_feed(account['feed_path']) else raw
   snap=out/(slug(account['id'])+'.sanitized.xml');atomic_bytes(snap,clean,root);snap.chmod(0o600);status['snapshot']=str(snap.relative_to(root));status['snapshot_sha256']=sha256(clean)
   rows,feed=normalize(clean,account['id']);status.update(feed);status['received']=len(rows);status['new_to_local']=0;status['duplicates']=0;status['baseline_duplicates']=0;status['incomplete_items']=0
   for a in rows:
    totals['received']+=1;version=(a['identity'],a['text_sha256']);dup=version in known
    if not a['text']:status['incomplete_items']+=1
    if dup:status['duplicates']+=1;totals['duplicates']+=1
    else:status['new_to_local']+=1;totals['new_to_local']+=1
    if version in original:status['baseline_duplicates']+=1;totals['baseline_duplicates']+=1
    # Raw evidence remains files under owning private domain, never another article DB.
    rawdir=ensure_private_directory(root,Path('wechat/article-source')/slug(a['identity']))
    atomic_bytes(rawdir/(a['html_sha256']+'.html'),a['html'].encode(),root)
    atomic_bytes(rawdir/(a['text_sha256']+'.txt'),a['text'].encode(),root)
    if a['text']:
     item=item_for(a,account,stamp);reader.validate_item(item,root);created,unchanged=export_items([item],root)
     totals['exports_created']+=created;totals['exports_unchanged']+=unchanged;known.add(version)
    index.append({k:v for k,v in a.items() if k not in ['html','text']}|{'duplicate':dup,'captured_at':stamp,'body_text_characters':len(a['text']),'raw_source_directory':str(rawdir.relative_to(root))})
   status['newest_published_at']=max((a['published_at'] for a in rows if a['published_at']),default=None)
   status['content_status']='INCOMPLETE_CONTENT' # no original-page/media equivalence claimed
   status['status']='INCOMPLETE_CONTENT' if not rows or status['incomplete_items'] else 'SUCCESS_WITH_NEW_ITEMS' if status['new_to_local'] else 'SUCCESS_NO_NEW_ITEMS'
   if not rows:status['error']='Feed returned no articles; successful transport does not prove source supply/coverage'
   sources.append(status)
  except (AcquisitionError,UnicodeError,ValueError,OSError) as e:
   status.update(status='SOURCE_UNAVAILABLE',error=str(e) if isinstance(e,AcquisitionError) else type(e).__name__);totals['failed_sources']+=1;sources.append(status)
 result={'mode':'OFFLINE_REPLAY' if replay else 'LIVE_AGGREGATE' if aggregate else 'LIVE','captured_at':stamp,'config_service':'WeChatRSS','totals':totals,'sources':sources,'index_file':str((out/'articles-index.json').relative_to(root)),'quick_insight':'QUICK_INSIGHT_PENDING','no_model_calls':True}
 atomic_json(out/'articles-index.json',index,root);atomic_json(out/'receipt.json',result,root)
 print(json.dumps({'receipt':str(out/'receipt.json'),**totals,'source_statuses':[{k:s.get(k) for k in ['name','status','received','new_to_local','duplicates','newest_published_at']} for s in sources]},ensure_ascii=False,indent=2),flush=True)
 return result

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',type=Path,default=PRIVATE/'wechat/wechatrss-accounts.json');p.add_argument('--data-root',type=Path,default=PRIVATE);p.add_argument('--replay',type=Path);p.add_argument('--prompt-feed-url',action='store_true');p.add_argument('--feed-url-file',type=Path,help='consume/delete one explicitly supplied private temporary credential file');args=p.parse_args()
 root=validate_cli_data_root(args.data_root);config=json.loads(args.config.read_text())
 if config.get('service')!='WeChatRSS':raise SystemExit('Wrong service; refusing supplier switch')
 origin=feed_origin((config.get('origin') or configured_origin())+'/api/rss/all')
 token=os.environ.get('WECHATRSS_TOKEN')
 if (args.prompt_feed_url or args.feed_url_file) and not args.replay:
  if args.feed_url_file:
   secret=args.feed_url_file.absolute()
   if secret.is_symlink() or not secret.resolve().is_relative_to(PRIVATE.resolve()) or secret.stat().st_size>16384:raise SystemExit('Credential file must be a small explicit private-data file')
   value=secret.read_text().strip();secret.unlink()
  else:value=getpass.getpass('Existing WeChatRSS aggregate Feed URL (hidden; not stored): ')
  u=urllib.parse.urlsplit(value)
  if feed_origin(f'{u.scheme}://{u.netloc}{u.path}')!=origin or u.path not in ['/api/rss/all']+[a['feed_path'] for a in config['accounts']]:raise SystemExit('Unexpected authorized feed URL')
  token=urllib.parse.parse_qs(u.query).get('token',[None])[0]
 result=run(config,root,token,json.loads(args.replay.read_text()) if args.replay else None)
 return 2 if result['totals']['failed_sources']==len(config['accounts']) else 0
if __name__=='__main__':sys.exit(main())
