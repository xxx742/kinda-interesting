"""Bounded EPUB structure adapter. Original bytes are authority; no HTML execution."""
import hashlib, io, json, os, posixpath, re, stat, zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit
from defusedxml.ElementTree import fromstring
from knowledge_publisher import child, guard

VERSION='epub-structure-v1'
MAX_FILE=20*1024*1024
MAX_EXPANDED=64*1024*1024
NS={'opf':'http://www.idpf.org/2007/opf','dc':'http://purl.org/dc/elements/1.1/'}
def sha(b):return hashlib.sha256(b if isinstance(b,bytes) else b.encode()).hexdigest()
def encoded(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,indent=2)+'\n'
def tag(e):return e.tag.rsplit('}',1)[-1]
def text(e):return ' '.join(''.join(e.itertext()).split())
def href(base,value):
 u=urlsplit(value)
 if u.scheme or u.netloc or u.query or '\\' in unquote(u.path):raise ValueError('External or unsafe EPUB reference')
 p=posixpath.normpath(posixpath.join(posixpath.dirname(base),unquote(u.path))) if u.path else base
 if p.startswith('/') or p=='..' or p.startswith('../'):raise ValueError('EPUB reference outside archive')
 return p,unquote(u.fragment)
def archive(raw):
 if not raw or len(raw)>MAX_FILE:raise ValueError('EPUB exceeds 20 MiB')
 z=zipfile.ZipFile(io.BytesIO(raw));names=set();total=0
 if len(z.infolist())>3000:raise ValueError('Too many archive entries')
 for i in z.infolist():
  p=i.filename;total+=i.file_size
  if p in names or p.startswith('/') or '\\' in p or any(x in ('.','..') for x in p.rstrip('/').split('/')) or stat.S_ISLNK(i.external_attr>>16) or i.flag_bits&1:raise ValueError('Unsafe, duplicate, symlink or encrypted EPUB entry')
  names.add(p)
  if total>MAX_EXPANDED or i.file_size>8*1024*1024 or i.file_size>max(1,i.compress_size)*250:raise ValueError('EPUB expansion limit exceeded')
 if z.read('mimetype').strip()!=b'application/epub+zip':raise ValueError('Not an EPUB')
 if 'META-INF/encryption.xml' in names:raise ValueError('Encrypted resources unsupported; use DRM-free EPUB')
 return z

def parse(raw):
 z=archive(raw)
 def xml(p):return fromstring(z.read(p),forbid_entities=True,forbid_external=True)
 container=xml('META-INF/container.xml');opf=next(e.get('full-path') for e in container.iter() if tag(e)=='rootfile')
 opf,_=href('',opf);package=xml(opf);meta=package.find('opf:metadata',NS)
 def values(k):return [text(e) for e in meta.findall('dc:'+k,NS)]
 identifiers=values('identifier');uid=package.get('unique-identifier');work=next((text(e) for e in meta.findall('dc:identifier',NS) if e.get('id')==uid),'') or (identifiers[0] if identifiers else '')
 title=(values('title') or ['Untitled'])[0];authors=values('creator')
 work_id=sha(work or encoded([title,authors]));edition=sha(raw)
 manifest={e.get('id'):e for e in package.findall('opf:manifest/opf:item',NS)}
 spine=[];blocks=[];anchors={};issues=[]
 for ref in package.findall('opf:spine/opf:itemref',NS):
  if ref.get('linear')=='no':continue
  e=manifest.get(ref.get('idref'))
  if e is None:raise ValueError('Broken spine idref')
  path,_=href(opf,e.get('href',''));spine.append({'idref':ref.get('idref'),'href':path})
  if e.get('media-type') not in ('application/xhtml+xml','text/html'):raise ValueError('Unsupported spine media')
  doc=xml(path);ordinal=0
  def visit(node,route):
   nonlocal ordinal
   t=tag(node)
   if t in ('script','style','head','iframe','object','svg'):return
   original=node.get('id') or node.get('{http://www.w3.org/XML/1998/namespace}id')
   if original:
    if (path,original) in anchors:raise ValueError('Duplicate original XHTML anchor')
    anchors[(path,original)]=len(blocks)
   if t in ('p','h1','h2','h3','h4','h5','h6','pre','dt','dd') or (t=='li' and not any(tag(c) in ('p','li','ul','ol') for c in node)):
    s=text(node)
    if s:
     ordinal+=1;blocks.append({'text':s,'href':path,'original_id':original,'element_path':route,'ordinal':ordinal,'text_sha256':sha(s),'heading':t.startswith('h')})
    # Nested IDs can designate a span within this block, never a guessed paragraph.
    for c in node.iter():
     cid=c.get('id')
     if c is not node and cid:
      if (path,cid) in anchors:raise ValueError('Duplicate original XHTML anchor')
      anchors[(path,cid)]=max(0,len(blocks)-1)
    return
   for n,c in enumerate(node):visit(c,route+'/'+str(n))
  anchors[(path,'')]=len(blocks);visit(doc,'0')
 toc=[]
 nav=next((e for e in manifest.values() if 'nav' in e.get('properties','').split()),None)
 if nav is not None:
  navpath,_=href(opf,nav.get('href'));doc=xml(navpath)
  section=next((e for e in doc.iter() if tag(e)=='nav' and ('toc' in e.get('{http://www.idpf.org/2007/ops}type','').split() or e.get('role')=='doc-toc')),None)
  def walk(e,depth=0):
   if tag(e)=='ol':depth+=1
   if tag(e)=='a':
    p,f=href(navpath,e.get('href',''));toc.append({'label':text(e),'href':p,'fragment':f,'depth':depth,'position':anchors.get((p,f))})
   for c in e:walk(c,depth)
  if section is not None:walk(section)
 if not toc:
  ncx=next((e for e in manifest.values() if e.get('media-type')=='application/x-dtbncx+xml'),None)
  if ncx is not None:
   np,_=href(opf,ncx.get('href'));doc=xml(np)
   def walkncx(e,depth=0):
    if tag(e)=='navPoint':
     depth+=1;c=next((c for c in e if tag(c)=='content'),None);label=next((c for c in e if tag(c)=='navLabel'),None)
     if c is not None:
      p,f=href(np,c.get('src',''));toc.append({'label':text(label) if label is not None else p,'href':p,'fragment':f,'depth':depth,'position':anchors.get((p,f))})
    for c in e:walkncx(c,depth)
   walkncx(doc)
 if not toc:raise ValueError('No usable EPUB TOC; import rejected rather than inventing chapters')
 for row in toc:
  if row['position'] is None:issues.append('Unresolved TOC: '+row['label'])
 boundaries=[r for r in toc if r['depth']==min(x['depth'] for x in toc) and r['position'] is not None]
 positions=[r['position'] for r in boundaries]
 if positions!=sorted(set(positions)):raise ValueError('Ambiguous or out-of-order chapter boundaries')
 if positions and positions[0]>0:boundaries.insert(0,{'label':'Front matter','href':blocks[0]['href'],'fragment':'','position':0,'depth':0})
 chapters=[];items=[]
 for n,row in enumerate(boundaries):
  chunk=blocks[row['position']:(boundaries[n+1]['position'] if n+1<len(boundaries) else len(blocks))]
  if not chunk:continue
  cid='book-'+sha(edition+'|'+row['href']+'#'+row['fragment'])[:48];body='\n\n'.join(b['text'] for b in chunk);bodysha=sha(body);ev=[];offset=0
  for b in chunk:
   bid='b-'+sha(encoded([b['href'],b['element_path'],b['text_sha256']]))[:24]
   loc={k:b[k] for k in ('href','original_id','element_path','ordinal','text_sha256')}
   loc.update(start=offset,end=offset+len(b['text']),edition_sha256=edition)
   ev.append({'id':bid,'kind':'text','content_sha256':bodysha,'locator':loc});offset+=len(b['text'])+2
  item={'schema_version':'1.0','id':cid,'kind':'book','title':title+' — '+row['label'],
   'source':{'system':'book','name':', '.join(authors) or title,'url':work if work.startswith(('http://','https://')) else '', 'published_at':None,'captured_at':'edition:'+edition,'record_id':'book:'+cid},
   'access':{'status':'full','reason':'Local DRM-free EPUB; text projection, original XHTML retained'},'content':{'text':body,'sha256':bodysha},'evidence':ev,
   'recommendation':{'priority':'CANNOT_ASSESS','reasons':[],'evidence_ids':[],'method':'explicit-book-import'},
   'processing':{'status':'complete','limitations':['Text reading view; layout, images and fixed page numbers not represented'],'is_fixture':False},
   'book':{'parser_version':VERSION,'work_id':work_id,'edition_sha256':edition,'chapter_id':cid,'chapter_title':row['label'],'order':n,'original_href':row['href'],'original_fragment':row['fragment'],'archive_path':'books/originals/'+edition+'.epub'}}
  items.append(item);chapters.append({**item['book'],'item':'book:'+cid,'title':row['label'],'paragraphs':len(ev)})
 for r in toc:
  r['chapter_id']=next((c['chapter_id'] for c,br in reversed(list(zip(chapters,boundaries))) if r['position'] is not None and r['position']>=br['position']),None)
 return {'schema_version':VERSION,'work_id':work_id,'identifier':work,'edition_sha256':edition,'title':title,'authors':authors,'rights':values('rights'),'spine':spine,'toc':toc,'chapters':chapters,'issues':issues},items

def immutable(path,raw):
 guard(path);path.parent.mkdir(parents=True,exist_ok=True)
 if path.exists():
  if path.read_bytes()!=raw:raise ValueError('Immutable import collision; original preserved')
  return False
 # Reuse the publisher's exclusive-link protocol for complete-file visibility.
 pending=path.with_suffix(path.suffix+'.publisher-pending');guard(pending)
 if pending.exists():
  if pending.read_bytes()!=raw:raise ValueError('Unknown pending import')
 else:
  with pending.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
 created=False
 try:
  os.link(pending,path)
  created=True
 except FileExistsError:
  if path.read_bytes()!=raw:raise ValueError('Concurrent immutable import conflict')
 pending.unlink()
 return created


def intake(root,raw):
 root=guard(root)
 pdf=raw[:5]==b'%PDF-'
 if pdf:
  import book_pdf
  if not raw or len(raw)>MAX_FILE:raise ValueError('PDF exceeds 20 MiB')
  book,items=book_pdf.parse(raw)
 else:book,items=parse(raw)
 edition=book['edition_sha256']
 # All structure is validated before the first persistent write. Interrupted
 # imports can be retried; the map is written last as the completion marker.
 immutable(child(root,'books/originals/'+edition+('.pdf' if pdf else '.epub')),raw)
 from storage.library import sync_revision
 for item in items:
  path=child(root,'imports/book/'+item['id']+'.json')
  if immutable(path,encoded(item).encode()):sync_revision(root,path)
 immutable(child(root,'books/maps/'+edition+'.json'),encoded(book).encode())
 return book

COVER_TYPES={'image/png','image/jpeg','image/gif','image/webp'}
def pdf_original(root,edition):
 if not re.fullmatch(r'[0-9a-f]{64}',edition or ''):raise ValueError('Invalid edition')
 p=child(guard(root),'books/originals/'+edition+'.pdf')
 if not p.is_file():return None
 raw=p.read_bytes()
 if sha(raw)!=edition:raise ValueError('PDF edition digest mismatch')
 return raw

def page(root,edition,number):
 """One original PDF page as PNG, rendered on request from the archived file."""
 import book_pdf
 raw=pdf_original(root,edition)
 if raw is None:raise ValueError('Not a PDF edition')
 book,_=book_pdf.parse(raw)
 if not (type(number)==int and 1<=number<=book['coverage']['pages_total']):raise ValueError('Page out of range')
 return book_pdf.page_image(raw,number)

def cover(root,edition):
 """The cover image the EPUB itself declares (EPUB 3 cover-image property, else the EPUB 2 <meta name="cover">), read
 from the archived original after its digest is checked. Nothing is extracted to disk. None when the book declares none."""
 if not re.fullmatch(r'[0-9a-f]{64}',edition or ''):raise ValueError('Invalid edition')
 if pdf_original(root,edition) is not None:return page(root,edition,1),'image/png'
 raw=child(guard(root),'books/originals/'+edition+'.epub').read_bytes()
 if sha(raw)!=edition:raise ValueError('EPUB edition digest mismatch')
 z=archive(raw)
 def xml(p):return fromstring(z.read(p),forbid_entities=True,forbid_external=True)
 opf=next(e.get('full-path') for e in xml('META-INF/container.xml').iter() if tag(e)=='rootfile');opf,_=href('',opf);package=xml(opf)
 items=package.findall('opf:manifest/opf:item',NS)
 item=next((e for e in items if 'cover-image' in (e.get('properties') or '').split()),None)
 if item is None:
  ref=next((m.get('content') for m in package.iter() if tag(m)=='meta' and m.get('name')=='cover'),None)
  item=next((e for e in items if e.get('id')==ref),None)
 if item is None or item.get('media-type') not in COVER_TYPES:return None
 path,_=href(opf,item.get('href',''));data=z.read(path)
 if len(data)>4*1024*1024:return None
 return data,item.get('media-type')

def maps(root):
 folder=child(root,'books/maps');out=[]
 for p in sorted(folder.glob('*.json')):
  guard(p);b=json.loads(p.read_text());out.append(b)
 return out

def validate_source(item,root):
 b=item['book'];p=child(root,b['archive_path']);raw=p.read_bytes()
 if sha(raw)!=b['edition_sha256']:raise ValueError('Book edition digest mismatch; citation disabled')
 if b.get('format')=='pdf':
  # Re-extracted from the archived PDF with the same tool; a different extractor version shows up as a mismatch.
  import book_pdf
  _,items=book_pdf.parse(raw);expected=next((i for i in items if i['id']==item['id']),None)
  if expected!={k:v for k,v in item.items() if not k.startswith('_')}:raise ValueError('PDF chapter/anchor mismatch; citation disabled')
  return
 # Reconstruct from original bytes. This checks chapter boundaries, original
 # XHTML anchors, text fingerprints and offsets, rather than trusting a map.
 _,items=parse(raw);expected=next((i for i in items if i['id']==item['id']),None)
 if expected!= {k:v for k,v in item.items() if not k.startswith('_')}:raise ValueError('EPUB chapter/anchor mismatch; citation disabled')

def citation(root,item,ref):
 from source_locations import revision
 validate_source(item,root)
 if ref.get('source_revision')!=revision(item):raise ValueError('Book source revision mismatch')
 e=next((e for e in item['evidence'] if e['id']==ref.get('paragraph_id')),None)
 if not e:raise ValueError('Missing original paragraph')
 a,b=ref.get('start'),ref.get('end');loc=e['locator']
 if type(a)!=int or type(b)!=int or not loc['start']<=a<b<=loc['end'] or item['content']['text'][a:b]!=ref.get('quote'):raise ValueError('Quote/anchor mismatch; no approximate resolution')
 return {'verified':True,'paragraph_id':e['id'],'original_location':{k:v for k,v in loc.items() if k not in ('start','end')},'quote':ref['quote'],'source_revision':revision(item)}
