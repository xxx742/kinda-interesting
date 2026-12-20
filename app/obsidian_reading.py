"""Structured reading projection. Only template-owned links are active Markdown."""
import html
import json
import re

VERSION='obsidian-reading-v2.2'

def text(value):
    # Decode only benign punctuation entities, then escape Markdown/HTML again.
    # Never restore angle brackets, ampersands, control characters or URI syntax.
    raw=re.sub(r'&#(?:x[0-9a-fA-F]+|[0-9]+);',lambda m: html.unescape(m[0]) if html.unescape(m[0]) in '%[]（）。，、；！？' else m[0],str(value or ''))
    raw=html.escape(raw,quote=False)
    raw=raw.replace('\\','\\\\')
    for char in '*_`#|[]':raw=raw.replace(char,'\\'+char)
    for char in '!^$':raw=raw.replace(char,'\\'+char)
    # Bare source URLs/URIs cannot become active links; explicit safe links are
    # provided by the template, never taken from source Markdown.
    return raw.replace(':','\\:')

def plain(value):
    # Properties are plain text, not Markdown. Disable only Wiki-link delimiters.
    return str(value or '').replace('[[','［［').replace(']]','］］')

def identity(snapshot):
    from podcast_reading import show_label
    src=snapshot['source'];pod=snapshot.get('podcast') or {}
    return {k:plain('、'.join(map(str,v)) if isinstance(v,list) else v) for k,v in {
        'publisher':show_label(snapshot) if src.get('name') else 'Unknown Source',
        'platform':{'Xiaoyuzhou':'小宇宙','PublisherRSS':'发布方 RSS','WeChatRSS':'微信 RSS','ArticleRSS':'文章 RSS'}.get(src.get('system'),src.get('system')),
        'published':src.get('published_at'),
        'author':snapshot.get('author'),
        'hosts':pod.get('hosts'),
        'guests':pod.get('guests'),
        'publisher_organization':pod.get('publisher_name'),
    }.items() if v}

def link(path,label,anchor=''):
    alias=plain(label).replace('|','¦').replace('[','［').replace(']','］').replace('\n',' ')
    return '[['+path.removesuffix('.md')+('#'+anchor if anchor else '')+'|'+alias+']]'

def view_original(url):
    from knowledge_publisher import original_link
    return original_link(url).strip().replace('[原始来源 ↗]', '[查看原文]', 1)

def table(headers,rows):
    return '\n'.join(['| '+' | '.join(headers)+' |','| '+' | '.join('---' for _ in headers)+' |']+['| '+' | '.join(text(c).replace('\n','<br>') for c in row)+' |' for row in rows])+'\n\n'

def meta(kind,title,snapshot=None):
    values={'type':kind,'status':'Source snapshot' if kind=='source' else 'Saved · Unconfirmed','title':plain(title)}
    if snapshot:values.update(identity(snapshot))
    return '---\n'+''.join(k+': '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in values.items())+'---\n\n'

def reading_metadata(snapshot,kind):
    ident=identity(snapshot)
    from knowledge_publisher import original_link
    rows=[('来源',ident.get('publisher') or 'Unknown Source'),('平台',ident.get('platform') or '未记录')]
    if ident.get('published'):rows.append(('发布',ident['published']))
    rows += [('状态','来源快照 · 未确认' if kind=='source' else '已保存 · 未确认'),('类型','Podcast' if snapshot.get('kind')=='episode' else '文章')]
    return '\n'.join('**'+k+'：** '+text(v)+'  ' for k,v in rows)+'\n'+original_link(snapshot['source'].get('url'))

def footer(audit_path):
    return '\n> [!info]- 来源、版本与审计\n> 保存不等于确认；来源绑定不等于外部事实验证。\n> 完整元数据：`'+audit_path+'`（JSON，离线可查）。\n'

def framework(row,paths,audit,related=()):
    f=row['framework'];s=row['source_snapshot'];a=row['parent_analysis']
    lines=[meta('framework',f['name'],s)+'# '+text(f['name']),'*AI 提炼的方法候选 · 已保存，未确认*',reading_metadata(s,'framework'),
           '## 它帮助决定什么？',text(f.get('decision_question') or f.get('shared_structure')),
           '## 核心机制']
    for r in f.get('relations',[]):
        lines+=['- **'+text(r['from_dimension'])+' → '+text(r['to_dimension'])+'：** '+text(r['mechanism'])+' 成立条件：'+text(r['assumptions'])]
    if not f.get('relations'):lines+=[text(f.get('shared_structure','机制未单独记录。'))]
    lines+=['## 决策维度',table(['维度','要判断什么','如何影响选择'],[(d['name'],d['diagnostic_question'],d['why_choice_changes']) for d in f.get('dimensions',[])])]
    if f.get('choices'):
        c=f['choices'];lines+=['## 怎样选择？','**A · '+text(c['a'])+'**',text(c['choose_a_when']),'**B · '+text(c['b'])+'**',text(c['choose_b_when'])]
    else:lines+=['## 怎样选择？']+['- '+text(x) for x in f.get('decision_steps',[])]
    lines+=['## 什么证据会改变判断？']
    for signal in f.get('signals',[]):
        lines+=['- **观察：** '+text(signal['observe'])+' **支持：** '+text(signal['supports'])+' **应改变判断：** '+text(signal['refutes'])]
    lines+=['## 适用与限制',text(f.get('boundary'))]
    if f.get('novelty_delta'):lines+=['**相对来源的新增推断：** '+text(f['novelty_delta'])]
    d=f.get('different_domain')
    if d:lines+=['> [!note]- 迁移应用假设 · 未独立验证']+['> '+text(d.get(k)) for k in ('domain','application_hypothesis','causal_mapping','breaks_when')]
    lines+=['## Related Frameworks']
    if not related:lines+=['尚无适用于本版本的 Reviewed 语义关系。候选请到 Home 的审核队列查看。']
    for r in related:
        lines+=['- '+link(r['path'],r['name'])+' · **'+r['type']+'** · 人工审核关系，非事实认证。'+text(r['rationale'])]
    lines+=['## 从哪里来？',text(identity(s)['publisher'])+' · '+text(s['title']),link(paths['Analysis'],'为什么提出这个框架')+' · '+link(paths['Source'],'核对原文'),footer(audit)]
    return '\n\n'.join(lines)+'\n'

def analysis(row,paths,audit,max_refs=6):
    a=row['analysis'];source=row['source_snapshot'];refs=[]
    def evidence(value):
        if isinstance(value,dict):
            if set(value)=={'id','quote'} and value not in refs:refs.append(value)
            for v in value.values():evidence(v)
        elif isinstance(value,list):
            for v in value:evidence(v)
    evidence(a.get('steps',[]));evidence(a.get('observations',[]))
    lines=[meta('analysis',source['title'],source)+'# '+text(source['title']),reading_metadata(source,'analysis'),'## 为什么提出这个框架？','*AI 论证重建 · 未确认*','## 中心判断',text(a.get('text')),'**论证问题：** '+text(a.get('core_question')),'**作者主张（分析重建，待核对）：** '+text(a.get('source_thesis')),'## 来源直接支持的观察']
    observations=a.get('observations',[])
    def atoms(value):
        if isinstance(value,dict):
            if 'support_status' in value and 'text' in value:yield value
            for v in value.values():yield from atoms(v)
        elif isinstance(value,list):
            for v in value:yield from atoms(v)
    supported=[x for x in atoms(observations or a.get('steps',[])) if x['support_status']=='SOURCE-SUPPORTED']
    lines+=['- '+text(x['text']) for x in supported] or ['原记录未提供独立的来源观察。']
    lines+=['## AI 推断与关键假设']
    inferred=[]
    for x in atoms([a.get('steps',[]),observations]):
        if x['support_status']!='SOURCE-SUPPORTED' and x['text'] not in [y['text'] for y in inferred]:inferred.append(x)
    lines+=['- '+text(x['text']) for x in inferred]
    assumptions=list(a.get('key_assumptions',[]))+[x for step in a.get('steps',[]) for x in step.get('assumptions',[])]
    seen=set()
    for x in assumptions:
        value=x.get('text') if isinstance(x,dict) else x
        if value and value not in seen:lines+=['- **假设：** '+text(value)];seen.add(value)
    lines+=['## 主要竞争解释']
    for rival in a.get('competing_explanations',[]):
        lines += [text(x['text']) for x in rival.get('parts',[])]
        if rival.get('explanation'):lines +=[text(rival['explanation'])]
        lines +=['**不同预测：** '+text(rival.get('different_prediction')),'**还缺什么证据：** '+text(rival.get('evidence_needed')),'**当前判断：** '+text(rival.get('judgment'))]
    lines+=['## 反转条件']+['- '+text(x.get('text') if isinstance(x,dict) else x) for x in a.get('reversal_conditions',[])]
    selected=[]
    def first_ref(value,role):
        found=[]
        def walk(x):
            if isinstance(x,dict):
                if set(x)=={'id','quote'}:found.append(x)
                for v in x.values():walk(v)
            elif isinstance(x,list):
                for v in x:walk(v)
        walk(value)
        for ref in found:
            if ref not in [x[1] for x in selected]:selected.append((role,ref));break
    first_ref(supported,'来源观察')
    first_ref(inferred,'AI 推断的来源上下文，非独立证明')
    first_ref(a.get('competing_explanations',[]),'竞争解释')
    first_ref(a.get('reversal_conditions',[]),'反转条件')
    for ref in refs:
        if ref not in [x[1] for x in selected]:selected.append(('补充定位',ref))
    lines+=['## 优先核对的关键证据','按来源观察、推断上下文、竞争解释和反转条件覆盖既有引用；不重新评估证据强弱。']
    for role,ref in selected[:max_refs]:lines +=['- **'+role+'：** '+link(paths['Source'],'查看原文','^pi-evidence-'+ref['id'])+'：'+text(ref['quote'])]
    lines+=['**证据边界：** '+text(a.get('boundary')),link(paths['Framework'],'返回 Framework')+' · '+link(paths['Source'],'打开完整来源'),footer(audit)]
    return '\n\n'.join(lines)+'\n'

def source(snapshot,audit):
    raw=snapshot['content']['text'];evidence=sorted((e for e in snapshot['evidence'] if e['kind']=='text'),key=lambda e:(e['locator']['start'],e['locator']['end']))
    # Non-overlapping preserved text spans make one source body, not an appended
    # second evidence copy. Exact offsets are retained in audit JSON.
    cursor=0;parts=[]
    for e in evidence:
        start,end=e['locator']['start'],e['locator']['end']
        if start<cursor:raise ValueError('Overlapping source evidence requires explicit projection design')
        span=text(raw[start:end]);tail=span[len(span.rstrip('\n')):]
        parts.append(text(raw[cursor:start]));parts.append(span.rstrip('\n')+' ^pi-evidence-'+e['id']+'\n\n'+tail)
        cursor=end
    parts.append(text(raw[cursor:]))
    return '\n\n'.join([meta('source',snapshot['title'],snapshot)+'# '+text(snapshot['title']),reading_metadata(snapshot,'source'),'## 原始正文',''.join(parts),footer(audit)])+'\n'
