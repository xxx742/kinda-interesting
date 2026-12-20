"""Read-only research layer and offline import. Never put research-only points in the production matching pool."""
import hashlib
import json
from pathlib import Path
import re
import stat

from net_works import safe_name, work_key
import youdianyisi_store as st

NAME = 'research-candidates.json'
LABEL = '研究候选'
MID = re.compile(r'N[0-9]{2,4}\Z')
SYSTEM = {'WeChatRSS':'wechat','ArticleRSS':'rss','book':'book','PublisherRSS':'podcast','Xiaoyuzhou':'podcast'}
MAX = 64*1024*1024


def _regular(root, relative):
    r = Path(relative)
    if r.is_absolute() or '..' in r.parts or not r.parts or not all(safe_name(x) for x in r.parts):
        raise ValueError('原文位置不受支持')
    base = Path(root).resolve()
    p = base / r
    if p.resolve() != p or not p.is_file(): raise ValueError('原文缺失或不是普通原文文件')
    s = p.stat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink!=1 or s.st_size>MAX: raise ValueError('原文文件不适合核验')
    return p


def local_relative(raw):
    p = Path(raw)
    if p.is_absolute():
        if p.parts.count('private-data') != 1: raise ValueError('原文没有唯一的数据根')
        p = Path(*p.parts[p.parts.index('private-data')+1:])
    if p.is_absolute() or '..' in p.parts or not all(safe_name(x) for x in p.parts): raise ValueError('原文位置无效')
    return str(p)


def item_meta(root, key):
    system, _, iid = key.partition(':')
    if system not in SYSTEM or not re.fullmatch(r'[A-Za-z0-9_-]+', iid) or not safe_name(iid): raise ValueError('未知来源类型或来源键')
    sub = Path('imports')/SYSTEM[system]
    folder = Path(root)/sub
    if folder.resolve()!=folder.absolute(): raise ValueError('来源目录无效')
    candidates = []
    for path in sorted(folder.glob(iid+'*.json')):
        if path.stem.split('--',1)[0]!=iid or not safe_name(path.name): continue
        row = json.loads(_regular(root,sub/path.name).read_bytes())
        src = row.get('source') or {}
        if row.get('id')==iid and src.get('system') == system: candidates.append((src.get('captured_at') or '', row))
    if not candidates: raise ValueError('原文没有匹配的资料库身份：'+key)
    return max(candidates,key=lambda v:v[0])[1]


def source_text(root, key, relative, item=None):
    item = item or item_meta(root,key)
    system, iid = key.split(':',1)
    p = Path(relative); parts=p.parts
    if system in ('WeChatRSS', 'ArticleRSS'):
        slug = re.sub(r'[^A-Za-z0-9_-]+','-',item['source']['record_id']).strip('-')
        valid = len(parts)==4 and parts[:3]==(SYSTEM[system],'article-source',slug) and re.fullmatch(r'[0-9a-f]{64}\.txt',p.name)
    elif system=='book':
        valid = parts==('imports','book',iid+'.json')
    else:
        valid=len(parts)==3 and parts[:2]==('podcast-work',iid) and re.fullmatch(r'transcript-[0-9a-f]{64}\.json',p.name)
    if not valid: raise ValueError('路径与来源键不相符：'+key)
    raw = _regular(root,relative).read_bytes()
    if system=='book':
        doc=json.loads(raw)
        if doc['id']!=iid or doc['source']['system']!='book': raise ValueError('书章身份不匹配')
        body=doc['content']['text']
    elif system in ('WeChatRSS', 'ArticleRSS'): body=raw.decode('utf-8')
    else: body='\n'.join(s['text'] for s in json.loads(raw)['segments'])
    return body,raw


def prepare(root, rows):
    import source_retraction
    if not isinstance(rows,list) or not rows: raise ValueError('需要非空候选数组')
    hidden=source_retraction.keys(root)
    seen=set(); shorts=set(); out=[]
    for m in rows:
        if not isinstance(m,dict): raise ValueError('候选对象无效')
        mid,short=m.get('mid') or '',m.get('short_name') or ''
        if not MID.fullmatch(mid) or mid in seen or short in shorts or not re.fullmatch(r'[\u3400-\u9fff]{2,16}',short): raise ValueError('候选短名或内部标识无效/重复')
        seen.add(mid); shorts.add(short)
        q={k:m[k] for k in ('mid','short_name','sentence','question','predicts','distinguishing','type','kind')}
        if not all(isinstance(v,str) and v.strip() for v in q.values()): raise ValueError('候选描述不完整')
        members=[]; ids=set(); works=set(); domains=set()
        for e in m['members']:
            pid=e['pid']; key=e['key']; quote=e['quote']
            if not isinstance(quote,str) or not quote.strip() or not re.fullmatch(re.escape(mid)+r'-S\d{2,4}',pid) or pid in ids: raise ValueError('引文或成员编号无效')
            if key in hidden: raise ValueError('不能导入已退回来源')
            ids.add(pid)
            meta=item_meta(root,key)
            rel=local_relative(e['source_path']);body,raw=source_text(root,key,rel,meta)
            start=body.find(quote)
            if start<0 or quote.encode() not in raw: raise ValueError(f'{mid}/{pid} 引文和本地原文不完全一致；未写入')
            work=work_key(root,key)
            if not work or work in works: raise ValueError('同一题的不同证据必须来自不同的可辨识作品')
            works.add(work); domains.add(e['domain'])
            if not e['domain'].strip() or not e['condition'].strip() or e['role'] not in ('例证','限定','条件','反例','竞争解释'): raise ValueError('证据说明不完整')
            members.append({**{k:e[k] for k in ('pid','key','title','domain','role','condition','quote')},'work_key':work,'kind':meta['kind'],
                'relative':rel,'sha256':hashlib.sha256(raw).hexdigest(),'publisher':meta['source'].get('name'),'offset':start})
        if len(works)<3 or len(domains)<2: raise ValueError('每题至少三部作品、两个领域')
        out.append({**q,'status':'research','origin':'RESEARCH_CANDIDATE','qualified':False,'members':members})
    return {'version':1,'label':LABEL,'questions':out}


def save(root, prepared, apply=False):
    path=st.path(root,NAME)
    if path.resolve()!=path.absolute(): raise ValueError('拒绝链接目标')
    content=(json.dumps(prepared,ensure_ascii=False,indent=2)+'\n').encode()
    changed=not path.exists() or path.read_bytes()!=content
    if changed and apply:
        from source_retraction import _write
        _write(path,content)
    return {'mode':'write' if apply else 'preview','changed':changed,'written':bool(changed and apply),
            'questions':len(prepared['questions']),'exact_quotes':sum(len(q['members']) for q in prepared['questions'])}


def saved(root):
    p=st.path(root,NAME)
    if not p.exists(): return []
    p=_regular(root,'youdianyisi/'+NAME)
    from source_retraction import keys
    hidden=keys(root)
    return [{**q,'members':[m for m in q['members'] if m['key'] not in hidden]} for q in json.loads(p.read_bytes())['questions']]


def public(root):
    return [{**q,'members':[{k:v for k,v in m.items() if k not in ('relative','offset','sha256')} for m in q['members']]} for q in saved(root)]


def original(root,mid,pid):
    for q in saved(root):
        if q['mid']!=mid: continue
        for e in q['members']:
            if e['pid']!=pid: continue
            body,raw=source_text(root,e['key'],e['relative'])
            quote=e['quote'];start=e['offset']
            if hashlib.sha256(raw).hexdigest()!=e['sha256'] or body[start:start+len(quote)]!=quote:
                raise ValueError('本地原文已经改变，无法确认原来的引文。')
            return {'title':e['title'],'kind':e['kind'],'question':q['short_name'],'before':body[:start],'quote':quote,'after':body[start+len(quote):]}
    raise ValueError('没有这条研究候选证据。')
