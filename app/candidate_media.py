"""Candidate-only source-bound media transport. No caller-supplied remote URLs."""
import base64,hashlib,html,io,json,os,threading,time,urllib.request,urllib.error,functools,re
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from source_locations import revision
_LOCK=threading.Lock()
_REGISTERED={}
def manifest(root):
 p=Path(root)/'candidate/media/manifest.json'
 return {**(json.loads(p.read_text())['items'] if p.is_file() and not p.is_symlink() else {}),**_REGISTERED.get(str(Path(root).resolve()),{})}
def source_revision(item):
 raw={k:v for k,v in item.items() if not k.startswith('_')}
 producer=item.get('_producer_candidates')
 if producer is not None:
  if producer['present']:raw['candidates']=producer['value']
  else:raw.pop('candidates',None)
 return revision(raw)
@functools.lru_cache(maxsize=32)
def channel_logos(root,account_id=None):
 import xml.etree.ElementTree as ET
 result={}
 pattern='*/*.sanitized.xml' if account_id is None else '*/'+re.sub(r'[^A-Za-z0-9_-]+','-',account_id).strip('-')[:90]+'.sanitized.xml'
 for p in sorted((Path(root)/'wechat/acquisitions').glob(pattern)):
  try:
   c=ET.parse(p).getroot().find('channel');u=c.findtext('image/url')
   if u:result[c.findtext('title')]=u
  except (ValueError,ET.ParseError,OSError,AttributeError):pass
 return result

def rows(item,root):
 rev=source_revision(item);key=str(Path(root).resolve())
 cached=manifest(root).get(rev)
 if cached:return cached['images']
 from wechat_media import media_for
 from podcast_reading import artwork
 sys_name=item.get('source',{}).get('system')
 if sys_name=='WeChatRSS':
  images=[{**im,'role':'inline'} for im in media_for(item,root)]
 elif sys_name=='ArticleRSS':
  from article_rss_media import media_for as rss_media_for, og_image_for
  images=[{**im,'role':'inline','source_system':'ArticleRSS'} for im in rss_media_for(item,root)]
  og=og_image_for(item,root)
  if og:images.append({'url':og,'alt':(item.get('title') or '')[:120],'role':'cover','position_verified':False,'source_system':'ArticleRSS'})
 else:
  images=[]
 art=artwork(item,root) if item.get('kind')=='episode' else None
 if art:images.append({'url':art,'role':'artwork','position_verified':False})
 account=item['source']['record_id'].split(':')[1] if sys_name=='WeChatRSS' and ':' in item['source']['record_id'] else None
 logo=channel_logos(key,account).get(item['source'].get('name')) if account else None
 if logo:images.append({'url':logo,'role':'logo','position_verified':False})
 for im in images:im['id']=hashlib.sha256(im['url'].encode()).hexdigest()
 _REGISTERED.setdefault(key,{})[rev]={'source_id':item['source']['record_id'],'content_sha256':item['content']['sha256'],'images':images}
 return images
def project(item,root):
 images=rows(item,root);rev=source_revision(item)
 def local(im):return {**im,'remote_url':im['url'],'url':f"/api/image/{rev}/{im['id']}"}
 item['_media']=[local(im) for im in images if im['role']=='inline']
 item['_channel_logo']=next((local(im)['url'] for im in images if im['role']=='logo'),None)
 art=next((local(im)['url'] for im in images if im['role']=='artwork'),None)
 if art:item['_podcast_artwork']=art
 if item.get('source',{}).get('system')=='ArticleRSS':
  cover=next((local(im) for im in images if im['role']=='cover'),None)
  item['_cover']=cover or next((im for im in item['_media'] if im.get('media_type')!='gif'),None) or (item['_media'][0] if item['_media'] else None)
 else:
  item['_cover']=next((im for im in item['_media'] if im.get('media_type') in ('jpeg','jpg') and (not im.get('ratio') or .35<=im['ratio']<=1.8)),None) or next((im for im in item['_media'] if im.get('media_type')!='gif' and (not im.get('ratio') or .35<=im['ratio']<=1.8)),None) or (item['_media'][0] if item['_media'] else None)
 if art:item['_cover']={'url':art,'alt':'发布方节目封面'}
 return item
HOSTS={'mmbiz.qpic.cn','mmbiz.qlogo.cn','wx.qlogo.cn','wechatrss.waytomaster.com','media24.fireside.fm','cdn.fireside.fm','image.xyzcdn.net','imagev2.xmcdn.com'}
# 12-19: Apple Podcasts directory artwork (is1-ssl … is5-ssl.mzstatic.com), used for shows found through the Apple directory.
HOST_SUFFIXES=('.mzstatic.com',)
def allowed_host(host):return bool(host) and (host in HOSTS or host.endswith(HOST_SUFFIXES))
def safe(url):
 u=urlsplit(url)
 if u.scheme!='https' or not allowed_host(u.hostname) or u.username or u.password or u.port not in (None,443):raise ValueError('Media destination denied')
 return url
class Redirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):return super().redirect_request(req,fp,code,msg,headers,safe(newurl))
def _download_article_image(remote):
 import sys
 from paths import PODCAST_ROOT
 from article_rss_sync import safe_rss_image_url
 if str(PODCAST_ROOT) not in sys.path:
  sys.path.insert(0,str(PODCAST_ROOT))
 from podcast_processing import _request
 checked=safe_rss_image_url(remote)
 if not checked:raise ValueError('Media destination denied')
 _,_,raw,_=_request(checked,limit=8*1024*1024,deadline=time.monotonic()+15,headers={'User-Agent':'Mozilla/5.0'},redact_error_body=True)
 return raw or b''

def fetch(root,rev,identity):
 entry=manifest(root).get(rev,{})
 row=next((im for im in entry.get('images',[]) if im['id']==identity),None)
 if not row:raise ValueError('Media not captured for this source revision')
 is_rss=row.get('source_system')=='ArticleRSS' or str(entry.get('source_id','')).startswith('rss:')
 folder=Path(root)/'candidate/media/cache';folder.mkdir(parents=True,exist_ok=True)
 p=folder/(identity+'.bin');meta=folder/(identity+'.json')
 with _LOCK:
  if p.exists() and meta.exists():
   b=p.read_bytes();m=json.loads(meta.read_text())
   if hashlib.sha256(b).hexdigest()!=m['sha256']:raise ValueError('Cached media integrity mismatch')
   try:os.utime(p,ns=(time.time_ns(),p.stat().st_mtime_ns))
   except OSError:pass
   return b,m
 url=row['url'];u=urlsplit(url);inner=parse_qs(u.query).get('url',[''])[0] if u.hostname=='wechatrss.waytomaster.com' else ''
 candidates=[html.unescape(inner).replace('http://','https://',1),url] if inner else [url]
 errors=[]
 # 12-12 (user saw 「图片暂不可用」 on first open): the image CDN drops some of many parallel requests; one short retry per
 # candidate on a network error, never on a refused destination or a bad image.
 def download(remote):
  for attempt in range(2):
   try:
    req=urllib.request.Request(remote,headers={'User-Agent':'Mozilla/5.0','Referer':'https://mp.weixin.qq.com/'})
    with urllib.request.build_opener(Redirect).open(req,timeout=15) as response:return response.read(8*1024*1024+1)
   except (urllib.error.URLError,TimeoutError,ConnectionError,OSError) as e:
    if attempt or isinstance(e,urllib.error.HTTPError) and e.code<500:raise
    time.sleep(0.8)
 for remote in dict.fromkeys(candidates):
  try:
   if is_rss:
    b=_download_article_image(remote)
   else:
    safe(remote);b=download(remote)
   if len(b)>8*1024*1024:raise ValueError('Image exceeds 8 MiB')
   from PIL import Image
   with Image.open(io.BytesIO(b)) as im:
    fmt=im.format;w,h=im.size
    if fmt not in ('PNG','JPEG','WEBP','GIF') or w*h>40000000:raise ValueError('Unsupported image')
    if is_rss and (w<=1 or h<=1):raise ValueError('Tracking pixel rejected')
   m={'sha256':hashlib.sha256(b).hexdigest(),'mime':{'PNG':'image/png','JPEG':'image/jpeg','WEBP':'image/webp','GIF':'image/gif'}[fmt],'width':w,'height':h,'bytes':len(b),'origin':remote}
   with _LOCK:
    if not p.exists():
     p.write_bytes(b);meta.write_text(json.dumps(m))
   return b,m
  except Exception as e:errors.append(type(e).__name__)
 raise ValueError('原图获取失败；可打开原始来源，或稍后手动重试。'+','.join(errors))
def visual_input(item,root,limit=8):
 """Deterministic source order sample, omit logos/banners; disclose partial coverage."""
 candidates=[im for im in rows(item,root) if im['role']=='inline' and im.get('media_type')!='gif' and (not im.get('ratio') or .3<=im['ratio']<=3)]
 # Include evenly spaced article images rather than the first eight branding images.
 selected=candidates if len(candidates)<=limit else [candidates[round(n*(len(candidates)-1)/(limit-1))] for n in range(limit)]
 parts=[];identities=[];failed=[]
 for im in selected:
  try:
   b,m=fetch(root,source_revision(item),im['id'])
   if min(m['width'],m['height'])<140:continue
   identities.append({'id':im['id'],'sha256':m['sha256'],'source_revision':source_revision(item),'offset':im.get('offset'),'width':m['width'],'height':m['height']})
   parts.extend([{'type':'text','text':'原文图片 identity='+im['id']+'，位置字符 '+str(im.get('offset'))},{'type':'image_url','image_url':{'url':'data:'+m['mime']+';base64,'+base64.b64encode(b).decode(),'detail':'high'}}])
  except Exception:failed.append(im['id'])
 return parts,{'mode':'TEXT_AND_IMAGES' if identities else 'TEXT_ONLY','images':identities,'failed':failed,'captured':len(candidates),'selected':len(selected),'selection':'source-order evenly spaced, maximum eight; images not exhaustive','disclosure':'图片部分不可用，未见图片不作推断。' if failed else '图片为原始来源素材，视觉观察不等于外部事实核验。'}
