"""Reversible display views and chapter-aware selection; never edits ASR or Deep."""
import hashlib,json,re
VERSION='spoken-paragraph-v1'
TRANSITION=re.compile(r'^(但是|所以|那么|另一方面|接下来|总的来说|我的意思是|我觉得|你刚才|那其实|比如说|因为我们|实际上)')

def chapters(item):
    description=item.get('description_source',{}).get('content',{}).get('text','') or item.get('podcast',{}).get('description','')
    section=description.split('时间轴',1)[-1].split('猜你想看',1)[0] if '时间轴' in description else ''
    result=[{'start_ms':0,'title':'开场'}]
    for line in section.splitlines():
        m=re.match(r'\s*(\d{1,2}):(\d{2})\s+(.+)',line)
        if m:result.append({'start_ms':(int(m[1])*60+int(m[2]))*1000,'title':m[3]})
    return sorted({x['start_ms']:x for x in result}.values(),key=lambda x:x['start_ms'])

def paragraph_view(item):
    segs=(item.get('transcript') or {}).get('segments',[])
    if not segs:return []
    boundaries=[c['start_ms'] for c in chapters(item)[1:]];result=[];start=0;offset=0;start_offset=0;length=0
    for n,s in enumerate(segs):
        length+=len(s['text']);next_s=segs[n+1] if n+1<len(segs) else None
        gap=next_s['start_ms']-s['end_ms'] if next_s else 0
        reason='end' if next_s is None else 'chapter' if any(s['start_ms']<t<=next_s['start_ms'] for t in boundaries) else 'punctuation' if re.search(r'[。！？!?；;]$',s['text']) and length>=40 else 'pause' if gap>=180 and length>=90 else 'transition' if length>=110 and TRANSITION.match(next_s['text']) else 'long-turn-boundary' if length>=420 else None
        offset+=len(s['text'])
        if reason:
            result.append({'id':'para-'+segs[start]['id'],'start_index':start,'end_index':n+1,'start':start_offset,'end':offset,'start_ms':segs[start]['start_ms'],'end_ms':s['end_ms'],'boundary':reason})
            start=n+1;start_offset=offset+1;length=0
        offset+=1
    return result

def validate_paragraphs(item,view):
    segs=item['transcript']['segments'];text=item['content']['text'];cursor=0;pieces=[]
    for p in view:
        a,b=p['start_index'],p['end_index'];assert a==cursor and a<b<=len(segs)
        block='\n'.join(s['text'] for s in segs[a:b]);assert text[p['start']:p['end']]==block
        assert p['start_ms']==segs[a]['start_ms'] and p['end_ms']==segs[b-1]['end_ms'];pieces.append(block);cursor=b
    assert cursor==len(segs) and '\n'.join(pieces)==text
    return {'segments':cursor,'paragraphs':len(view),'exact_text_sha256':hashlib.sha256(text.encode()).hexdigest(),'reversible':True,'version':VERSION}

def selected_coverage(item,max_chars=4200):
    view=paragraph_view(item);cs=chapters(item);duration=item['audio']['duration_ms'];selected=set();windows=[];used=0
    for n,c in enumerate(cs):
        end=cs[n+1]['start_ms'] if n+1<len(cs) else duration
        available=[p for p in view if c['start_ms']<=p['start_ms']<end]
        windows.append({'chapter':c,'paragraphs':[],'available':available,'end':end})
    for fraction in (.35,.8):
        for w in windows:
            available=[p for p in w['available'] if p['id'] not in selected]
            if not available:continue
            target=w['chapter']['start_ms']+(w['end']-w['chapter']['start_ms'])*fraction
            p=min(available,key=lambda p:abs(p['start_ms']-target));size=p['end']-p['start']
            if used+size>max_chars:continue
            selected.add(p['id']);used+=size;w['paragraphs'].append(p)
    for w in windows:
        w['paragraphs'].sort(key=lambda p:p['start_ms']);del w['available'];del w['end']
    assert all(w['paragraphs'] for w in windows),'Insufficient chapter coverage within budget'
    return windows

def comparison_inputs(item):
    windows=selected_coverage(item);ps=[p for w in windows for p in w['paragraphs']];segs=item['transcript']['segments'];ids=[n for p in ps for n in range(p['start_index'],p['end_index'])]
    a={'scope':'SAME_SELECTED_CHAPTER_WINDOWS_NOT_EXHAUSTIVE','segments':[[f'text-{segs[n]["id"]}',segs[n]['start_ms'],segs[n]['end_ms'],segs[n]['text']] for n in ids]}
    b={'scope':a['scope'],'paragraphs':[{'start_ms':p['start_ms'],'end_ms':p['end_ms'],'evidence':[[f'text-{s["id"]}',s['text']] for s in segs[p['start_index']:p['end_index']]]} for p in ps]}
    assert [row[0] for row in a['segments']]==[row[0] for p in b['paragraphs'] for row in p['evidence']]
    assert ''.join(row[3] for row in a['segments'])==''.join(row[1] for p in b['paragraphs'] for row in p['evidence'])
    return a,b


def show_label(item):
    """Presentation only: never change platform, publisher, or episode identity."""
    if item.get('kind')!='episode':return item['source']['name']
    show=(item.get('podcast') or {}).get('show_name')
    if isinstance(show,str) and show.strip():return show.strip()
    if item['source'].get('system')=='PublisherRSS':return item['source']['name']
    return '节目名未核实 · '+item['source']['name']


def presentation(item,data):
    """Read-only projection of this exact snapshot, never of a newer import."""
    from transcript_evidence import has_full_transcript,validate_transcript_binding
    result={'_revision':hashlib.sha256(json.dumps(item,sort_keys=True,ensure_ascii=False).encode()).hexdigest()}
    if item.get('kind')!='episode':return result
    valid=has_full_transcript(item);reason=''
    if item.get('transcript'):
        try:validate_transcript_binding(item)
        except (KeyError,TypeError,ValueError) as ex:reason=str(ex)
    result.update(_source_label=show_label(item),_podcast_artwork=artwork(item,data),
                  _paragraphs=paragraph_view(item),
                  _transcript_status={'valid':valid,'state':'FULL_ASR_UNREVIEWED' if valid else 'INCOMPLETE' if item.get('transcript') else 'DESCRIPTION_ONLY','reason':reason})
    if item.get('audio') and data is not None:
        from pathlib import Path
        if not (Path(data)/item['audio']['path']).is_file():
            result['_audio_available']=False
            from storage_cleanup import has_valid_tombstone
            if has_valid_tombstone(Path(data),item['audio']):result['_audio_cleaned']=True
    return result


def artwork(item,data):
    """Use only stored publisher metadata, never invent or fetch artwork."""
    from pathlib import Path
    from urllib.parse import urlsplit
    p=item.get('podcast') or {};url=p.get('cover_url') if item['source'].get('system')=='PublisherRSS' or item['source'].get('system')=='Xiaoyuzhou' and p.get('podcast_id') else None
    if not url and item['source'].get('system')=='Xiaoyuzhou' and p.get('podcast_id'):
        # An episode imported before imports kept the show image: the publisher page's show image, recorded beside the
        # episode's processing files, so adding it never publishes a new revision (which would stale its Quick and records).
        try:
            side=json.loads((Path(data)/'podcast-work'/item['id']/'cover.json').read_text())
            if side.get('record_id')==item['source']['record_id'] and side.get('podcast_id')==p['podcast_id']:url=side.get('url')
        except (OSError,ValueError,TypeError,KeyError):pass
    if not url:
        provenance=p.get('metadata_provenance') or {}
        try:
            root=Path(data).resolve();path=root/provenance['snapshot_path']
            if not path.resolve().is_relative_to(root) or any(x.is_symlink() for x in [path,*path.parents]):return None
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=provenance['snapshot_sha256']:return None
            match=re.search(r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',raw.decode(),re.S)
            episode=json.loads(match[1])['props']['pageProps']['episode']
            if episode['eid']!=item['source']['record_id'] or episode['podcast']['title']!=show_label(item):return None
            url=episode['podcast']['image']['picUrl']
        except (KeyError,TypeError,ValueError,OSError):return None
    try:
        u=urlsplit(url)
        return url if u.scheme=='https' and u.hostname and not u.username and not u.password else None
    except (TypeError,ValueError):return None
