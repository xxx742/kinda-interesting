"""Transparent, conservative local reading hints; never claims audio understanding.

This is a derived rule pass, not a model recommendation or a canonical assessment.
Duration is disclosed, never used to rank. No generation or network calls.
"""
import re
from podcast_policy import automatic
VERSION='local-reading-hints-v1'
RANKING_VERSION='daily-brief-ranking-v3-podcast-evidence'

def podcast_advantage(item):
    """A modest tie advantage for substantive, screened metadata; never duration/audio."""
    if item.get('kind')!='episode' or item.get('_quick_source_stale'):return False
    q=item.get('_preview') or item.get('_quick') or {}
    text=item.get('description_source',{}).get('content',{}).get('text') or ('' if item.get('transcript') else item.get('content',{}).get('text',''))
    return bool(q.get('status')=='SUCCESS' and q.get('priority') in ('READ','SKIM') and
                q.get('editorial_priority') in ('HIGH','MEDIUM') and len(q.get('evidence') or [])>=2 and len(text.strip())>=300 and
                re.search(r'为什么|为何|如何|机制|成本|定价|供应链|激励|竞争|因果|商业|组织|模型|Agent|AI',text,re.I))

def assess(item,now=None):
    episode=item.get('kind')=='episode';q=item.get('_preview') or item.get('_quick') or {};text=item.get('title','')+'\n'+item.get('content',{}).get('text','')
    mechanism=bool(re.search(r'为什么|为何|如何|机制|成本|利润|定价|现金流|供应链|激励|竞争|因果|how |why ',text,re.I))
    routine=bool(re.search(r'发布|上线|推出|上新|launch|release|new tool',item.get('title',''),re.I)) and not mechanism
    active=automatic(item,now);scope='METADATA_ONLY' if episode else 'CACHED_QUICK' if q.get('status')=='SUCCESS' else 'SOURCE_TEXT_ONLY'
    # A transcript exists separately, but preliminary podcast hints always use description metadata.
    if episode:
        metadata=item.get('podcast',{}).get('description')
        if metadata:text=item['title']+'\n'+metadata;mechanism=bool(re.search(r'为什么|为何|如何|机制|成本|利润|定价|现金流|供应链|激励|竞争',text))
        elif item.get('transcript'):mechanism=False;text=item['title']
    priority='MEDIUM' if active and mechanism and not routine else 'LOW'
    recommend=active and not routine and (mechanism if episode else q.get('status')=='SUCCESS' and q.get('priority')=='READ')
    depth='TRANSCRIBE_FIRST' if episode and not item.get('_transcript_status',{}).get('valid') else 'DEEP' if recommend else 'QUICK'
    reason='节目元数据涉及机制问题，值得先核对简介；未据此判断音频论证。' if episode and recommend else ('已有 Quick 建议进一步理解：'+q.get('reason','请核对原文论据。')) if recommend else '常规工具发布，暂以快速了解为主；有实质机制证据时再提高优先级。' if routine else '现有证据不足以优先推荐；保留来源，不强行入选。'
    if not active:reason='不在播客自动窗口；保留为可搜索历史，只接受单集主动操作。'
    if item.get('_quick_source_stale'):
        recommend=False;priority='LOW';depth='QUICK';scope='HISTORICAL_QUICK';reason='历史 Quick 对应此前来源版本；保留阅读，本次简报等待新版本结果。'
    if active and q.get('method_version') in ('daily-brief-quick-v1','daily-brief-screen-v1','daily-brief-reader-v1','daily-brief-reader-v2','daily-brief-reader-v3','daily-brief-reader-v4') and q.get('status')=='SUCCESS':
        priority=q['editorial_priority'];depth=q['reading_depth'];reason=q['reason']
        recommend=priority in ('HIGH','MEDIUM') and q.get('priority') not in ('SKIP','UNKNOWN')
        scope='METADATA_ONLY' if episode else 'AI_QUICK'
        text=item.get('description_source',{}).get('content',item.get('content',{})).get('text','')
        evidence=q.get('evidence') or []
        if evidence:
            e=evidence[0];text=text[e['locator']['start']:e['locator']['end']]
        return {'method':'daily-brief-ranking-v1','quick_version':__import__('editorial').digest(q),'stage':scope,'attention_value':q['attention_value'],'editorial_priority':priority,'reading_depth':depth,'recommend':recommend,'reason':reason,'source_evidence':text[:180],'duration':item.get('podcast',{}).get('duration'),'boundary':q.get('boundary','')+' · AI草稿与规则排序，未经事实核验；播客仅元数据。'}
    return {'method':VERSION,'stage':scope,'attention_value':reason,'editorial_priority':priority,'reading_depth':depth,'recommend':recommend,'reason':reason,'source_evidence':text[:180],'duration':item.get('podcast',{}).get('duration'),'boundary':'本地规则提示，未经模型策选或事实核验；长度不计分，收藏与兴趣不表示赞同。'}

def picks(items,now=None):
    rows=[]
    for item in items:
        if item.get('_discovery_hidden'):continue
        hint=assess(item,now)
        if hint['recommend']:
            rows.append({'item_key':item['_key'],'record_id':item['source']['record_id'],**hint})
    # Huxiu is a provisional, modest tie-break inside the same priority only.
    names={i['source'].get('name','') for i in items}
    bykey={i['_key']:i for i in items}
    def order(row):
        i=bykey[row['item_key']]
        from datetime import datetime
        from podcast_policy import effective_at
        try:published=datetime.fromisoformat(effective_at(i['source']).replace('Z','+00:00')).timestamp()
        except (ValueError,TypeError,KeyError,AttributeError):published=0
        score={'HIGH':0,'MEDIUM':1,'LOW':2}[row['editorial_priority']]-(.35 if podcast_advantage(i) else 0)
        return (score,not (len(names)<20 and '虎嗅' in i['source']['name']),-published,i['_key'])
    rows.sort(key=order)
    selected=[];counts={}
    for row in rows:
        name=bykey[row['item_key']]['source']['name']
        if counts.get(name,0)>=2:continue
        selected.append(row);counts[name]=counts.get(name,0)+1
        if len(selected)==4:break
    return selected
