"""Read preserved HTML only; safe remote image references, never raw HTML execution."""
from read_metrics import timed
import functools,hashlib,html,json,re
from html.parser import HTMLParser
from urllib.parse import urlsplit,urlunsplit,parse_qs,urlencode
from pathlib import Path
HOSTS={'mmbiz.qpic.cn','mmbiz.qlogo.cn'}
def safe_image_url(value):
 try:
  value=html.unescape(value or '').strip()
  if any(ord(c)<32 for c in value):return None
  u=urlsplit(value)
  if u.scheme=='https' and u.hostname=='wechatrss.waytomaster.com' and u.path=='/api/image' and not u.username and not u.password and u.port in (None,443):
   inner=parse_qs(u.query).get('url',[''])[0];v=safe_image_url(inner) if urlsplit(inner).hostname in HOSTS else None
   return 'https://wechatrss.waytomaster.com/api/image?'+urlencode({'url':v}) if v else None
  if u.scheme!='https' or u.hostname not in HOSTS or u.username or u.password or u.port not in (None,443):return None
  return urlunsplit((u.scheme,u.netloc,u.path,u.query,''))
 except ValueError:return None

def normalized(s):return re.sub(r'\n[ \t]*\n+','\n\n',s).strip()
class Parser(HTMLParser):
 def __init__(self):super().__init__();self.out=[];self.images=[];self.skip=0
 def handle_starttag(self,t,attrs):
  a=dict(attrs)
  if t in ['script','style']:self.skip+=1
  if t in ['p','div','section','br','h1','h2','h3']:self.out.append('\n')
  if t=='img' and not self.skip:
   url=next((safe_image_url(a.get(k)) for k in ['data-src','data-original','src'] if safe_image_url(a.get(k))),None)
   if url and not any(a.get(k) in ('0','1') for k in ['width','height']):self.images.append({'url':url,'alt':a.get('alt','')[:120],'media_type':a.get('data-type',''),'ratio':float(a.get('data-ratio','0') or 0) if re.fullmatch(r'[0-9.]+',a.get('data-ratio','0') or '0') else 0,'raw_offset':len(''.join(self.out))})
 def handle_endtag(self,t):
  if t in ['script','style'] and self.skip:self.skip-=1
  if t in ['p','div','section']:self.out.append('\n')
 def handle_data(self,data):
  if not self.skip:self.out.append(data)
# 12-17: the library holds ~1100 article HTML files; at 256 a full pass (add_context, run several times per Update and on every state poll) never hit the cache. Entries are small (<=40 image refs).
@functools.lru_cache(maxsize=4096)
def parse_file(path,content_sha):
 p=Path(path)
 if p.is_symlink():return []
 parser=Parser();parser.feed(p.read_text());raw=''.join(parser.out);body=normalized(raw);exact=hashlib.sha256(body.encode()).hexdigest()==content_sha
 images=[];seen=set()
 for row in parser.images:
  if row['url'] in seen:continue
  seen.add(row['url']);images.append({'url':row['url'],'alt':row['alt'],'media_type':row['media_type'],'ratio':row['ratio'],'offset':len(normalized(raw[:row['raw_offset']])) if exact else None,'position_verified':exact})
 return images[:40]
@timed('media')
def media_for(item,root):
 if item['source']['system']!='WeChatRSS':return []
 slug=re.sub(r'[^A-Za-z0-9_-]+','-',item['source']['record_id']).strip('-')
 folder=Path(root)/'wechat/article-source'/slug
 if folder.is_symlink() or not folder.exists():return []
 for p in sorted(folder.glob('*.html')):
  images=parse_file(str(p),item['content']['sha256'])
  if images and images[0]['position_verified']:return images
  if images:fallback=images
 return locals().get('fallback',[])
