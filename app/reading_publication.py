"""RC2 publication profile using the RC1 boundary/hash/atomic primitives.

Managed current views may advance after explicit human review. Every previous
view and manifest is archived by content hash in isolated control storage.
Canonical knowledge, RC1 publications and user notes are never written.
"""
import fcntl
import json
import re
import unicodedata
from pathlib import Path
import knowledge_publisher as kp
import knowledge_relations as kr
import obsidian_reading as rd

VERSION='personal-insight-reading-publication-v2'

def config(data):
    c=kp.read_json(kp.child(kr.base(data),'control/selection.json'))
    if c.get('schema_version')!=VERSION or not isinstance(c.get('framework_ids'),list) or not c['framework_ids'] or c['framework_ids']!=sorted(set(c['framework_ids'])):raise kp.PublicationError('Invalid explicit publication selection')
    return c

def initialize(data,framework_ids,candidates=()):
    ids=sorted(set(framework_ids))
    if not ids:raise kp.PublicationError('Select exact Framework IDs')
    bundles={fid:kp.verify_bundle(data,fid) for fid in ids}
    rows=[kr.validate(r,bundles) for r in candidates]
    if len({r['id'] for r in rows})!=len(rows) or any(r['status']!='Candidate' or r['review_revision']!=0 or r.get('previous_sha256') is not None or r.get('reviewer') for r in rows):raise kp.PublicationError('Initialization creates Candidate records only')
    root=kr.base(data);control=kp.child(root,'control');selection={'schema_version':VERSION,'framework_ids':ids,'relation_ids':sorted(r['id'] for r in rows)}
    target=kp.child(control,'selection.json')
    if target.exists():
        if kp.read_json(target)!=selection:raise kp.PublicationError('Selection is frozen; use another bounded release for a new scope')
        kr.load(data,selection['relation_ids'],bundles)
        return {'status':'UNCHANGED','frameworks':len(ids)}
    if control.exists():
        expected={'relations/'+r['id']+'/000000.json':kp.sha(kp.encoded(r)+'\n') for r in rows}
        expected['selection.json']=kp.sha(kp.encoded(selection)+'\n')
        for rel,h in kp.inventory(control).items():
            name=rel.removesuffix('.publisher-pending')
            if name not in expected or h!=expected[name]:raise kp.PublicationError('Unknown control files; do not auto-adopt')
    control.mkdir(parents=True,exist_ok=True)
    # A selection receipt is committed last. A partial init can be retried only
    # when its known selection and candidate bytes match (handled below).
    for row in rows:kp.exclusive_note(kp.child(control,'relations/'+row['id']+'/000000.json'),kp.encoded(row)+'\n')
    kp.exclusive_note(target,kp.encoded(selection)+'\n')
    return {'status':'INITIALIZED','frameworks':len(ids),'candidate_relations':len(rows),'canonical_writes':0}

def natural_name(value):
    value=unicodedata.normalize('NFC',str(value or '')).strip().translate(str.maketrans({'[':'［',']':'］'}))
    value=re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|#\[\]^]', '－', value).strip(' .')
    while len(value.encode('utf-8'))>180:value=value[:-1]
    return value if value and value not in ('.','..') else 'Unknown Source'

def bundle_paths(bundle):
    f,a,s=bundle;fid=f['framework_id'];aid=a['analysis']['analysis_id'];revision=a['source_revision'];sid='source-'+kp.sha(a['item'])
    logical={'Framework':'framework-'+fid,'Analysis':'analysis-'+aid,'Source':sid}
    versions={'Framework':fid,'Analysis':aid,'Source':revision}
    titles={'Framework':f['framework']['name'],'Analysis':s['title'],'Source':s['title']}
    publisher=rd.identity(s).get('publisher') or 'Unknown Source'
    if publisher.startswith('节目名未核实'):publisher='Unknown Source'
    paths={kind:'Library/'+kind+'/'+('' if kind=='Framework' else natural_name(publisher)+'/')+natural_name(titles[kind])+'.md' for kind in logical}
    return paths,logical,versions,titles

def build_plan(data,destination,framework_ids=None):
    data=kp.guard(data);destination=kp.guard(destination);allowed=kp.child(kr.base(data),'vaults')
    if destination==allowed or not destination.is_relative_to(allowed):raise kp.PublicationError('RC2 destination must be a new TEST_ONLY folder below RC2 vaults')
    c=config(data)
    if framework_ids is not None and sorted(framework_ids)!=c['framework_ids']:raise kp.PublicationError('Explicit selection mismatch')
    bundles={fid:kp.verify_bundle(data,fid) for fid in c['framework_ids']};relations=kr.load(data,c['relation_ids'],bundles)
    info={fid:bundle_paths(b) for fid,b in bundles.items()}
    # Same node reuses a path; only real case/Unicode/name collisions get a suffix.
    groups={}
    for fid,(paths,logical,versions,titles) in info.items():
        for kind,path in paths.items():groups.setdefault(unicodedata.normalize('NFC',path).casefold(),{}).setdefault((logical[kind],versions[kind]),[]).append((fid,kind))
    occupied=set(groups)
    for nodes in groups.values():
        if len(nodes)<2:continue
        for identity,refs in sorted(nodes.items()):
            token=kp.objhash(identity);n=4
            while True:
                original=info[refs[0][0]][0][refs[0][1]]
                path=original[:-3]+' — '+token[:n]+'.md';key=unicodedata.normalize('NFC',path).casefold()
                if key not in occupied:break
                n+=1
                if n>64:raise kp.PublicationError('Unresolvable title collision')
            occupied.add(key)
            for fid,kind in refs:info[fid][0][kind]=path
    files={'TEST_ONLY.txt':'TEST_ONLY Personal Insight v0.7-RC2 disposable Vault\n'};nodes={};edges=[]
    def add(path,body):
        if path in files and files[path]!=body:raise kp.PublicationError('Dependency/path collision')
        files[path]=body
    for fid,b in bundles.items():
        f,a,s=b;paths,logical,versions,titles=info[fid];related=[]
        for row in relations:
            if row['status']!='Reviewed':continue
            x,y=row['from']['version_id'],row['to']['version_id']
            if fid==x or (fid==y and row['type']=='complements'):
                other=y if fid==x else x;related.append({'path':info[other][0]['Framework'],'name':info[other][3]['Framework'],'type':row['type'],'rationale':row['rationale']})
                edges.append({'kind':'semantic','from':paths['Framework'],'to':info[other][0]['Framework'],'relation_id':row['id'],'review_revision':row['review_revision'],'type':row['type'],'from_version':versions['Framework'],'to_version':other})
        for kind in ('Framework','Analysis','Source'):
            audit='_system/audit/'+logical[kind]+('--'+versions[kind] if kind=='Source' else '')+'.json'
            metadata={'schema_version':VERSION,'projection_version':rd.VERSION,'note_id':logical[kind],'node_type':kind,'version_id':versions[kind],'source_revision':a['source_revision'],'item_key':a['item'],'source':s['source'],'source_content_sha256':s['content']['sha256'],'source_evidence':s['evidence'],'parent_analysis_id':a['analysis']['analysis_id'],'status':'SOURCE_SNAPSHOT' if kind=='Source' else 'SAVED','user_confirmed':False,'owner':'source-author' if kind=='Source' else 'AI-generated','analysis_metadata':{k:v for k,v in a['analysis'].items() if k not in ('text','steps','observations','transferable_framework','competing_explanations','reversal_conditions','source_thesis_parts','key_assumptions')},'transcript_provenance':{k:v for k,v in (s.get('transcript') or {}).items() if k!='segments'},'audio_provenance':s.get('audio')}
            metadata.update(analysis_sha256=a['analysis_sha256'],saved_at=f.get('saved_at') if kind=='Framework' else a.get('saved_at'),test_only_destination=True,source_is_fixture=s.get('processing',{}).get('is_fixture'),source_snapshot_metadata={k:v for k,v in s.items() if k not in ('content','transcript','evidence')})
            if kind=='Framework':metadata.update(framework_sha256=f['framework_sha256'],framework_descriptor=f['framework'])
            # Source audit is independent of which Framework references it.
            if kind=='Source':
                metadata={k:metadata[k] for k in ('schema_version','projection_version','note_id','node_type','version_id','source_revision','item_key','source','source_content_sha256','source_evidence','owner','transcript_provenance','audio_provenance','test_only_destination','source_is_fixture','source_snapshot_metadata')}
            add(audit,json.dumps(metadata,ensure_ascii=False,indent=2)+'\n')
            if kind=='Framework':body=rd.framework(f,paths,audit,related)
            elif kind=='Analysis':body=rd.analysis(a,paths,audit)
            else:body=rd.source(s,audit)
            properties={'cssclasses':['pi-reading','pi-source' if kind=='Source' else 'pi-knowledge'],'logical_id':logical[kind],'version_id':versions[kind],'source_hash':s['content']['sha256'],'evidence_locator':audit}
            body=body.replace('---\n','---\n'+''.join(k+': '+json.dumps(v,ensure_ascii=False)+'\n' for k,v in properties.items()),1)
            add(paths[kind],body)
            nodes[paths[kind]]={'note_id':logical[kind],'kind':kind,'version_id':versions[kind],'audit':audit}
        edges.extend([{'kind':'provenance','from':paths['Framework'],'to':paths['Analysis']},{'kind':'provenance','from':paths['Framework'],'to':paths['Source']},{'kind':'provenance','from':paths['Analysis'],'to':paths['Framework']},{'kind':'provenance','from':paths['Analysis'],'to':paths['Source']}])
    queue=['# Relationship Review Queue','候选理由来自既有保存记录的人工整理，不是新模型分析。Candidate / Rejected 的端点仅为文字，不形成知识链接。']
    for row in relations:
        x,y=row['from']['version_id'],row['to']['version_id'];name=info[x][3]['Framework']+' ↔ '+info[y][3]['Framework']
        queue+=['## '+rd.text(name),'**'+row['status']+' · '+row['type']+' · 审核修订 '+str(row['review_revision'])+'**','**理由：** '+rd.text(row['rationale']),'**适用范围：** '+rd.text(row['applicability']),'**反例／失效：** '+rd.text(row['counterexample']),'**已有证据：**']
        for e in row['evidence']:queue+=['- '+rd.text(info[e['framework_version']][3]['Framework'])+' · '+rd.text(e['evidence_id'])+'：'+rd.text(e['quote'])]
        queue+=['这些引文支持各自框架的观察，不独立证明二者关系。','**审核者：** '+rd.text(row.get('reviewer') or '尚无'),'**审核说明：** '+rd.text(row.get('review_note') or '待人工判断')]
        # Human uses a CLI, never edits JSON. No endpoint paths or active links.
        queue+=['接受为 Reviewed（仅在本人已核对后运行）：','```sh',f'python3 knowledge_publisher.py review --relation {row["id"]} --decision Reviewed --reviewer "你的姓名" --review-note "说明认可范围" --expected-review {row["review_revision"]}','```','拒绝时将 Reviewed 改为 Rejected；暂存候选时改为 Candidate。命令仅追加审核记录，不确认知识、不自动改 Vault。然后对本 Vault 执行 preview / publish / verify。','> [!info]- 精确版本绑定','> '+row['from']['node_id']+' / '+x,'> '+row['to']['node_id']+' / '+y]
    add('Relationship Review Queue.md','\n\n'.join(queue)+'\n')
    library=['# Framework Library','**Saved 不等于 Confirmed。没有 Reviewed 关系时，框架簇保持独立。**']
    for fid in c['framework_ids']:
        f=bundles[fid][0]['framework'];library+=['- '+rd.link(info[fid][0]['Framework'],f['name'])+' — '+rd.text(f.get('decision_question') or f.get('shared_structure'))]
    add('Framework Library.md','\n\n'.join(library)+'\n')
    grouped={}
    for fid,(_,_,snapshot) in bundles.items():
        grouped.setdefault(rd.identity(snapshot)['publisher'],[]).append(fid)
    source_index=['# Source Library','按已核实的频道或节目导航；Platform 单独列示。']
    for publisher,fids in sorted(grouped.items()):
        source_index+=['## '+rd.text(publisher)]
        for fid in fids:
            snapshot=bundles[fid][2];ident=rd.identity(snapshot)
            source_index+=['- '+rd.link(info[fid][0]['Source'],snapshot['title'])+' · '+rd.link(info[fid][0]['Analysis'],'Analysis')+' · '+rd.text(ident.get('platform'))]
    add('Source Library.md','\n\n'.join(source_index)+'\n')

    add('Home.md','# Personal Insight · v0.7 Reading Closure\n\nTEST_ONLY · 四种决策问题，先读框架，再选择是否核对证据。\n\n[[Framework Library|阅读 Framework]] · [[Source Library|按来源阅读]] · [[Relationship Review Queue|审核关系]] · [[My Notes/Start Here|我的笔记]] · [[Guide|使用说明]]\n\n关系审核不等于确认框架观点。没有人工 Reviewed 的关系时，不会制造跨框架语义边。\n')
    add('Guide.md','# 使用说明\n\nHome → Framework Library → Framework → Analysis → Source。打开 Backlinks 返回来源链。个人思考写在 My Notes。\n\n## Local Graph\n\n打开任一知识笔记，命令面板选择 Open local graph，深度设为 2。过滤器输入 `path:"Library/"`，关闭 Tags 和 Attachments，排除 Home、Library 索引、审核队列与用户笔记等导航节点。\n\n图谱线只表示笔记链接；provenance 与 Reviewed semantic 的类型和理由要在页面上查看。Home/Library 的导航不能证明框架关系。\n\n## 审核与发布\n\n在 Relationship Review Queue 阅读理由、引文、范围和反例，复制该项命令并填写你的姓名和审核说明。首次状态是 Candidate，没有任何真实关系被代替接受。Reviewed 只认可特定版本的关系，不表示事实认证。版本不匹配会拒绝发布并要求复审。\n\n审核后执行命令 `python3 knowledge_publisher.py preview --projection reading-v2 --destination "本Vault完整路径"`，检查更新清单，再将 preview 换成 publish，最后换成 verify。无需编辑 JSON。\n\n生成区人工修改会阻止发布；不得删除 Manifest 绕过冲突。My Notes 独立拥有，不被 Publisher 覆盖。旧版本与发布回执存于此试点的 control/publications 历史中。正式 Vault 发布未授权。\n')
    expected={p:kp.sha(body) for p,body in files.items()};normalized=[unicodedata.normalize('NFC',p).casefold() for p in files]
    if len(normalized)!=len(set(normalized)) or any(len(Path(p).name.encode())>255 for p in files):raise kp.PublicationError('Case/Unicode/path collision')
    return {'schema_version':VERSION,'projection_version':rd.VERSION,'destination':str(destination),'destination_id':kp.sha(str(destination)),'framework_ids':c['framework_ids'],'relations':relations,'nodes':nodes,'edges':edges,'files':files,'expected':expected,'user_seed':{'.obsidian/app.json':json.dumps({'showInlineTitle':False,'propertiesInDocument':'hidden','defaultViewMode':'preview'},indent=2)+'\n','.obsidian/appearance.json':json.dumps({'enabledCssSnippets':['personal-insight-reading']})+'\n','.obsidian/snippets/personal-insight-reading.css':'.pi-reading {line-height:1.7} .pi-source p {margin-block:0.4em} .pi-reading h1 {line-height:1.3} .pi-reading h2 {margin-block:1.2em 0.5em}\n','My Notes/Start Here.md':'# My Notes\n\n此目录由你拥有。新建笔记，键入双中括号选择 Library 中的框架。Publisher 不覆盖个人笔记。\n'}}

def state_path(data,p):return kp.child(kr.base(data),'control/publications/'+p['destination_id'])

def manifest_for(p):
    m={k:p[k] for k in ('schema_version','projection_version','destination','destination_id','framework_ids','nodes','edges','expected')}
    m.update(status='COMMITTED',plan_sha256=kp.objhash(p),relation_versions={r['id']:r['review_revision'] for r in p['relations']})
    return m


def inspect(data,p):
    state=state_path(data,p);manifest=kp.child(state,'manifest.json');wal=kp.child(state,'wal.json');m=kp.read_json(manifest) if manifest.exists() else None;w=kp.read_json(wal) if wal.exists() else None;found={name:h for name,h in kp.inventory(Path(p['destination'])).items() if Path(name).name!='.DS_Store'};base={}
    if state.exists():
        for x in state.iterdir():
            kp.guard(x)
            if x.name=='.DS_Store':continue
            if x.name not in ('manifest.json','manifest.json.pending','wal.json','wal.json.pending','archive','receipts'):raise kp.PublicationError('Unknown publication metadata')
    if m:
        if m.get('schema_version')!=VERSION or m.get('projection_version')!=rd.VERSION or m.get('destination')!=p['destination'] or m.get('framework_ids')!=p['framework_ids'] or m.get('status')!='COMMITTED':raise kp.PublicationError('Manifest identity/scope inconsistent')
        receipt=kp.read_json(kp.child(state,'receipts/'+m['plan_sha256']+'.json'))
        if receipt!=m:raise kp.PublicationError('Receipt inconsistent')
        base=m['expected']
    elif found and not (w and w.get('status')=='PREPARED'):raise kp.PublicationError('Missing manifest; unknown files cannot be claimed')
    if m and not kp.child(p['destination'],'My Notes/Start Here.md').is_file():raise kp.PublicationError('User-owned entry was removed; Publisher will not recreate it')
    planhash=kp.objhash(p)
    if m and not w:raise kp.PublicationError('Missing WAL')
    pending_manifest=state/'manifest.json.pending'
    if pending_manifest.exists() and kp.read_json(pending_manifest)!=manifest_for(p):raise kp.PublicationError('Pending manifest inconsistent')
    pending_wal=state/'wal.json.pending'
    if pending_wal.exists():
        b=w['base'] if w and w.get('plan_sha256')==planhash else base
        expected_wal={'schema_version':VERSION,'destination':p['destination'],'plan_sha256':planhash,'base':b,'expected':p['expected'],'status':'PREPARED'}
        if kp.read_json(pending_wal) not in (expected_wal,dict(expected_wal,status='COMMITTED')):raise kp.PublicationError('Pending WAL inconsistent')
    pending=w and w.get('status')=='PREPARED'
    if pending:
        if w.get('schema_version')!=VERSION or w.get('destination')!=p['destination'] or w.get('plan_sha256')!=planhash or w.get('expected')!=p['expected'] or (w.get('base')!=base and not (m and m['plan_sha256']==planhash)):raise kp.PublicationError('Pending WAL differs; restore exact selection/review revision')
    elif w and (not m or w.get('schema_version')!=VERSION or w.get('destination')!=p['destination'] or w.get('expected')!=m.get('expected') or w.get('plan_sha256')!=m.get('plan_sha256') or w.get('status')!='COMMITTED'):raise kp.PublicationError('WAL inconsistent')
    reserved={unicodedata.normalize('NFC',x).casefold():x for x in set(base)|set(p['expected'])}
    for path,h in found.items():
        key=unicodedata.normalize('NFC',path).casefold()
        if key in reserved and reserved[key]!=path:raise kp.PublicationError('Case/Unicode target collision')
        if path.startswith('My Notes/') or path.startswith('.obsidian/'):
            if not m and not pending:raise kp.PublicationError('Unknown destination')
            continue
        if path.endswith('.publisher-pending') and pending:
            original=path[:-len('.publisher-pending')]
            if original in p['expected'] and h==p['expected'][original]:continue
        if path not in base and not pending:raise kp.PublicationError('Unknown file; refusing adoption')
        if path not in base and path not in p['expected']:raise kp.PublicationError('Unknown file')
        acceptable={base.get(path)}|({p['expected'].get(path)} if pending else set())
        if h not in acceptable:raise kp.PublicationError('Manual edit conflict: '+path)
    for path in base:
        if path not in found:raise kp.PublicationError('Generated file deleted/moved')
    return state,m,w,found

def preview(data,destination):
    p=build_plan(data,destination);_,m,w,found=inspect(data,p)
    return {'mode':'PREVIEW','writes':0,'projection_version':rd.VERSION,'framework_ids':p['framework_ids'],'nodes':p['nodes'],'semantic_edges':[e for e in p['edges'] if e['kind']=='semantic'],'create':[x for x in p['expected'] if x not in found],'update':[x for x in p['expected'] if x in found and p['expected'][x]!=found[x]],'skip':[x for x in p['expected'] if found.get(x)==p['expected'][x]],'destination':p['destination']}

def publish(data,destination,fail_after=None):
    p=build_plan(data,destination);inspect(data,p);directory=kp.child(kr.base(data),'control/publications');directory.mkdir(parents=True,exist_ok=True)
    with kp.child(directory,p['destination_id']+'.lock').open('a+') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:raise kp.PublicationError('Publisher busy') from exc
        if build_plan(data,destination)!=p:raise kp.PublicationError('Selection/review changed')
        state,m,w,found=inspect(data,p);planhash=kp.objhash(p)
        if m and m['plan_sha256']==planhash:
            if w and w['status']=='PREPARED':
                w['status']='COMMITTED';kp.atomic(kp.child(state,'wal.json'),(kp.encoded(w)+'\n').encode())
            return {'status':'UNCHANGED','created':[],'updated':[],'destination':p['destination']}
        state.mkdir(parents=True,exist_ok=True);base=m['expected'] if m else {}
        wal={'schema_version':VERSION,'destination':p['destination'],'plan_sha256':planhash,'base':base,'expected':p['expected'],'status':'PREPARED'}
        kp.atomic(kp.child(state,'wal.json'),(kp.encoded(wal)+'\n').encode())
        if fail_after==0:raise RuntimeError('TEST_ONLY interruption after WAL')
        target=kp.guard(destination);target.mkdir(parents=True,exist_ok=True);created=[];updated=[]
        if m:
            kp.exclusive_note(kp.child(state,'archive/'+m['plan_sha256']+'/manifest.json'),kp.encoded(m)+'\n')
            for rel,oldhash in base.items():
                archived=kp.child(state,'archive/'+m['plan_sha256']+'/'+rel)
                if archived.exists():
                    if kp.file_hash(archived)!=oldhash:raise kp.PublicationError('Archived version changed')
                else:
                    if kp.file_hash(kp.child(target,rel))!=oldhash:raise kp.PublicationError('Missing prior version archive')
                    kp.exclusive_note(archived,kp.child(target,rel).read_text())
        for rel,body in p['files'].items():
            path=kp.child(target,rel);temporary=path.with_suffix(path.suffix+'.publisher-pending')
            if path.exists() and kp.file_hash(path)==p['expected'][rel]:
                if temporary.exists():
                    if kp.file_hash(temporary)!=p['expected'][rel]:raise kp.PublicationError('Unknown pending note')
                    temporary.unlink();kp.sync_dir(path.parent)
                continue
            if path.exists():
                if kp.file_hash(path)!=base.get(rel):raise kp.PublicationError('Manual edit during publication')
                old=path.read_bytes()
                kp.guard(temporary)
                if temporary.exists() and temporary.read_bytes()!=body.encode():raise kp.PublicationError('Corrupt pending view')
                if not temporary.exists():
                    with temporary.open('xb') as out:out.write(body.encode());out.flush();kp.os.fsync(out.fileno())
                if kp.file_hash(path)!=base[rel]:raise kp.PublicationError('Concurrent manual edit')
                kp.os.replace(temporary,path);kp.sync_dir(path.parent);updated.append(rel)
            else:kp.exclusive_note(path,body);created.append(rel)
            if fail_after==len(created)+len(updated):raise RuntimeError('TEST_ONLY interruption after view')
        for rel,body in p['user_seed'].items():
            path=kp.child(target,rel);temporary=path.with_suffix(path.suffix+'.publisher-pending')
            if path.exists() and temporary.exists():
                if temporary.read_bytes()!=body.encode():raise kp.PublicationError('Unknown pending seed')
                temporary.unlink();kp.sync_dir(path.parent)
            if not path.exists() and not m:kp.exclusive_note(path,body)
        inspect(data,p)
        manifest=manifest_for(p)
        kp.exclusive_note(kp.child(state,'receipts/'+planhash+'.json'),kp.encoded(manifest)+'\n')
        if fail_after=='receipt':raise RuntimeError('TEST_ONLY interruption before manifest')
        kp.atomic(kp.child(state,'manifest.json'),(kp.encoded(manifest)+'\n').encode())
        wal['status']='COMMITTED';kp.atomic(kp.child(state,'wal.json'),(kp.encoded(wal)+'\n').encode())
        return {'status':'COMMITTED','created':created,'updated':updated,'destination':p['destination'],'manifest':str(state/'manifest.json')}

def verify(data,destination):
    p=build_plan(data,destination);_,m,w,found=inspect(data,p)
    if not m or m['plan_sha256']!=kp.objhash(p) or not w or w['status']!='COMMITTED':raise kp.PublicationError('Current review has not been published completely')
    state=state_path(data,p)
    for folder in kp.child(state,'archive').glob('*'):
        kp.guard(folder)
        if folder.name=='.DS_Store' and folder.is_file():continue
        historical=kp.read_json(kp.child(folder,'manifest.json'))
        receipt=kp.read_json(kp.child(state,'receipts/'+folder.name+'.json'))
        if historical!=receipt or historical['plan_sha256']!=folder.name:raise kp.PublicationError('History/receipt mismatch')
        for name,h in historical['expected'].items():
            if kp.file_hash(kp.child(folder,name))!=h:raise kp.PublicationError('Archived view hash changed')
    allowed={(e['from'],e['to']) for e in p['edges']};links=[]
    for path in p['expected']:
        if not path.endswith('.md'):continue
        raw=kp.child(destination,path).read_text()
        for target in re.findall(r'\[\[([^]|]+)(?:\|[^]]*)?\]\]',raw):
            note,_,anchor=target.partition('#');other=note+'.md';dest=kp.child(destination,other)
            if not dest.is_file():raise kp.PublicationError('Broken link: '+target)
            if path in p['nodes'] and other in p['nodes'] and (path,other) not in allowed:raise kp.PublicationError('Unreviewed knowledge edge')
            if path=='Relationship Review Queue.md' and other in p['nodes']:raise kp.PublicationError('Review queue leaks an endpoint edge')
            if anchor and not re.search(r'(?m)(?:^| )'+re.escape(anchor)+r'$',dest.read_text()):raise kp.PublicationError('Broken evidence anchor')
            links.append({'from':path,'to':other,'anchor':anchor,'kind':'knowledge' if path in p['nodes'] and other in p['nodes'] else 'navigation'})
    return {'status':'VERIFIED','writes':0,'frameworks':len(p['framework_ids']),'knowledge_nodes':len(p['nodes']),'links':links,'semantic_edges':[e for e in p['edges'] if e['kind']=='semantic'],'projection_version':rd.VERSION,'obsidian_gui':'PENDING; static verification is not Obsidian acceptance'}
