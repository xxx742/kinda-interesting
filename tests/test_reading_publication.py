"""RC2 tests use only TEST_ONLY synthetic temporary Stores."""
import copy,json,re
from pathlib import Path
import pytest
import knowledge_publisher as kp
import knowledge_relations as kr
import reading_publication as rp
from test_obsidian_reading import make_store

def snapshot(root):return {str(p.relative_to(root)):(p.read_bytes(),p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}

def candidate(data,ids):
    refs=[]
    for fid in ids[:2]:
        s=kp.verify_bundle(data,fid)[2];e=s['evidence'][0];loc=e['locator'];refs.append({'framework_version':fid,'evidence_id':e['id'],'quote':s['content']['text'][loc['start']:loc['end']]})
    return {'schema_version':'framework-relation-v1','id':'test-complements','from':{'node_id':'framework-'+ids[0],'version_id':ids[0]},'to':{'node_id':'framework-'+ids[1],'version_id':ids[1]},'type':'complements','rationale':'TEST_ONLY complementary decision questions.','evidence':refs,'applicability':'Synthetic scenario only.','counterexample':'Different scope invalidates it.','status':'Candidate','reviewer':None,'review_revision':0,'previous_sha256':None}

@pytest.fixture
def trial(tmp_path):
    data,ids=make_store(tmp_path);rp.initialize(data,ids,[candidate(data,ids)])
    return data,kr.base(data)/'vaults/TEST_ONLY-pilot',ids

def test_multi_bundle_readable_and_preview_zero_writes(trial):
    data,dest,ids=trial;before=snapshot(data);p=kp.plan(data,dest,ids,projection='reading-v2');preview=rp.preview(data,dest)
    assert snapshot(data)==before and not dest.exists() and preview['writes']==0
    assert len(p['nodes'])==6 and p['projection_version']=='obsidian-reading-v2.2'
    assert all(len(Path(x).name)<80 for x in p['nodes'])
    for fid in ids:
        node=next(x for x in p['nodes'].values() if x['note_id']=='framework-'+fid);assert node['version_id']==fid
    rp.publish(data,dest);before=snapshot(data);assert rp.publish(data,dest)['status']=='UNCHANGED';assert snapshot(data)==before
    result=rp.verify(data,dest);assert result['status']=='VERIFIED' and result['semantic_edges']==[]
    assert '[[' not in (dest/'Relationship Review Queue.md').read_text()

@pytest.mark.parametrize('decision',['Candidate','Rejected'])
def test_nonreviewed_never_creates_semantic_edge(trial,decision):
    data,dest,ids=trial;kr.review(data,ids,'test-complements',decision,'TEST_ONLY reviewer',0,'Fixture decision only')
    rp.publish(data,dest);assert rp.verify(data,dest)['semantic_edges']==[]
    assert '[[' not in (dest/'Relationship Review Queue.md').read_text()


def test_reviewed_fixture_updates_protected_views_and_archives(trial):
    data,dest,ids=trial;rp.publish(data,dest);p=rp.build_plan(data,dest);old=rp.inspect(data,p)[1]
    user=dest/'My Notes/Personal.md';user.write_text('Keep this user note.')
    kr.review(data,ids,'test-complements','Reviewed','TEST_ONLY reviewer',0,'Fixture acceptance, not real user knowledge')
    preview=rp.preview(data,dest);assert len(preview['semantic_edges'])==2 and preview['update']
    result=rp.publish(data,dest);assert result['updated'] and not result['created']
    check=rp.verify(data,dest);assert len(check['semantic_edges'])==2
    assert user.read_text()=='Keep this user note.'
    state=rp.state_path(data,rp.build_plan(data,dest));archived=state/'archive'/old['plan_sha256']
    for name,h in old['expected'].items():assert kp.file_hash(archived/name)==h
    assert (archived/'manifest.json').exists()
    assert rp.publish(data,dest)['status']=='UNCHANGED'

@pytest.mark.parametrize('at',[0,1,4,'receipt'])
def test_initial_wal_interruptions_recover(trial,at):
    data,dest,_=trial
    with pytest.raises(RuntimeError):rp.publish(data,dest,fail_after=at)
    rp.publish(data,dest);assert rp.verify(data,dest)['status']=='VERIFIED'

@pytest.mark.parametrize('at',[0,1,2,'receipt'])
def test_update_interruptions_recover(trial,at):
    data,dest,ids=trial;rp.publish(data,dest);kr.review(data,ids,'test-complements','Reviewed','TEST_ONLY',0,'Fixture only')
    with pytest.raises(RuntimeError):rp.publish(data,dest,fail_after=at)
    rp.publish(data,dest);assert len(rp.verify(data,dest)['semantic_edges'])==2

@pytest.mark.parametrize('which',['edit','unknown','missing-manifest','symlink'])
def test_fail_closed_without_changes(trial,tmp_path,which):
    data,dest,_=trial;rp.publish(data,dest);p=rp.build_plan(data,dest)
    if which=='edit':(dest/'Home.md').write_text('USER EDIT')
    elif which=='unknown':(dest/'unknown.md').write_text('unknown')
    elif which=='missing-manifest':(rp.state_path(data,p)/'manifest.json').unlink()
    else:(dest/'My Notes/link').symlink_to(tmp_path)
    before=snapshot(data)
    with pytest.raises(kp.PublicationError):rp.publish(data,dest)
    assert snapshot(data)==before

@pytest.mark.parametrize('field',['type','version','evidence','reviewer'])
def test_bad_relations_refused(trial,field):
    data,dest,ids=trial;row=candidate(data,ids);bundles={fid:kp.verify_bundle(data,fid) for fid in ids}
    if field=='type':row['type']='same-keyword'
    elif field=='version':row['to']['version_id']='0'*64
    elif field=='evidence':row['evidence']=[]
    else:row.update(status='Reviewed',review_revision=1,reviewer=None)
    with pytest.raises(kp.PublicationError):kr.validate(row,bundles)


def test_review_revision_and_history_protection(trial):
    data,dest,ids=trial;kr.review(data,ids,'test-complements','Rejected','TEST_ONLY',0,'No support')
    with pytest.raises(kp.PublicationError,match='revision'):kr.review(data,ids,'test-complements','Reviewed','TEST_ONLY',0,'Stale review')
    path=kr.base(data)/'control/relations/test-complements/000001.json';x=json.loads(path.read_text());x['from']['version_id']='0'*64;path.write_text(json.dumps(x))
    with pytest.raises(kp.PublicationError):rp.preview(data,dest)


def test_production_old_pilot_and_traversal_denied(trial):
    data,dest,_=trial
    for target in [data/'release-v07/20261018/old',data.parent/'private-vault',dest/'../escape']:
        with pytest.raises(kp.PublicationError):rp.preview(data,target)


def test_revoking_review_removes_edge_after_explicit_publish(trial):
    data,dest,ids=trial;kr.review(data,ids,'test-complements','Reviewed','TEST_ONLY',0,'Fixture only');rp.publish(data,dest)
    kr.review(data,ids,'test-complements','Rejected','TEST_ONLY',1,'New counterexample')
    with pytest.raises(kp.PublicationError):rp.verify(data,dest)
    rp.publish(data,dest);assert rp.verify(data,dest)['semantic_edges']==[]

@pytest.mark.parametrize('target',['wal','manifest'])
def test_atomic_metadata_interruptions(trial,monkeypatch,target):
    data,dest,_=trial;original=kp.os.replace;hit=[]
    def interrupt(src,dst):
        if Path(dst).name==target+'.json' and not hit:hit.append(True);raise RuntimeError('TEST_ONLY power loss')
        return original(src,dst)
    monkeypatch.setattr(kp.os,'replace',interrupt)
    with pytest.raises(RuntimeError):rp.publish(data,dest)
    monkeypatch.setattr(kp.os,'replace',original)
    rp.publish(data,dest);assert rp.verify(data,dest)['status']=='VERIFIED'


def test_after_manifest_before_final_wal_recovers(trial,monkeypatch):
    data,dest,_=trial;original=kp.atomic
    def interrupt(path,body):
        if path.name=='wal.json' and json.loads(body)['status']=='COMMITTED':raise RuntimeError('TEST_ONLY final interruption')
        return original(path,body)
    monkeypatch.setattr(kp,'atomic',interrupt)
    with pytest.raises(RuntimeError):rp.publish(data,dest)
    monkeypatch.setattr(kp,'atomic',original)
    rp.publish(data,dest);assert rp.verify(data,dest)['status']=='VERIFIED'

@pytest.mark.parametrize('which',['receipt','wal','pending-wal','pending-manifest','archive'])
def test_metadata_and_archive_corruption_refused(trial,which):
    data,dest,ids=trial;rp.publish(data,dest);p=rp.build_plan(data,dest);state=rp.state_path(data,p)
    if which=='archive':
        kr.review(data,ids,'test-complements','Rejected','TEST_ONLY',0,'Fixture only');rp.publish(data,dest)
        target=next((state/'archive').glob('*/Home.md'));target.write_text('corrupt history')
        with pytest.raises(kp.PublicationError):rp.verify(data,dest)
        return
    if which=='receipt':target=state/'receipts'/(kp.objhash(p)+'.json')
    else:target=state/({'wal':'wal.json','pending-wal':'wal.json.pending','pending-manifest':'manifest.json.pending'}[which])
    target.write_text('{}');before=snapshot(data)
    with pytest.raises(kp.PublicationError):rp.publish(data,dest)
    assert snapshot(data)==before


def test_concurrent_writer_refused(trial):
    import fcntl
    data,dest,_=trial;p=rp.build_plan(data,dest);folder=kr.base(data)/'control/publications';folder.mkdir(parents=True)
    with (folder/(p['destination_id']+'.lock')).open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        with pytest.raises(kp.PublicationError,match='busy'):rp.publish(data,dest)


def test_same_source_dependency_deduplicates_by_identity_version(tmp_path):
    data,ids=make_store(tmp_path);first=kp.verify_bundle(data,ids[0]);other=kp.verify_bundle(data,ids[1]);f,a,s=copy.deepcopy(first)
    a['analysis']['analysis_id']=kp.sha('TEST_ONLY shared-source analysis');a['analysis']['transferable_framework']=other[0]['framework'];a['analysis_sha256']=kp.objhash(a['analysis'])
    f.update(parent_analysis_id=a['analysis']['analysis_id'],parent_analysis=a['analysis'],framework=other[0]['framework'],framework_sha256=kp.objhash(other[0]['framework']))
    fid=kp.objhash([a['analysis']['analysis_id'],f['framework']]);f['framework_id']=fid
    (data/'workspace/saved-analyses'/(a['analysis']['analysis_id']+'.json')).write_text(json.dumps(a));(data/'workspace/saved-frameworks'/(fid+'.json')).write_text(json.dumps(f))
    chosen=sorted([ids[0],fid]);rp.initialize(data,chosen)
    dest=kr.base(data)/'vaults/TEST_ONLY-shared';p=rp.build_plan(data,dest)
    assert len(p['nodes'])==5 and sum(n['kind']=='Source' for n in p['nodes'].values())==1
    rp.publish(data,dest);assert rp.verify(data,dest)['semantic_edges']==[]


def test_injection_in_review_text_does_not_create_edges(trial):
    data,dest,ids=trial;p=kr.base(data)/'control/relations/test-complements/000000.json';r=json.loads(p.read_text());r['rationale']='[[Fake]] ![[Embed]] <script>alert(1)</script> [x](obsidian://open)';p.write_text(json.dumps(r))
    rp.publish(data,dest);queue=(dest/'Relationship Review Queue.md').read_text();assert '[[' not in queue and '<script' not in queue and 'obsidian:' not in queue
    assert rp.verify(data,dest)['semantic_edges']==[]

@pytest.mark.parametrize('kind',['complements','challenges','refines','applies_to'])
def test_relation_types_only_connect_approved_versions(tmp_path,kind):
    data,ids=make_store(tmp_path);row=candidate(data,ids);row['type']=kind;rp.initialize(data,ids,[row])
    kr.review(data,ids,row['id'],'Reviewed','TEST_ONLY',0,'Fixture only');dest=kr.base(data)/'vaults/TEST_ONLY-types';rp.publish(data,dest)
    edges=rp.verify(data,dest)['semantic_edges'];assert len(edges)==(2 if kind=='complements' else 1)
    for e in edges:assert {e['from_version'],e['to_version']}==set(ids) and e['type']==kind


def test_case_collision_refused(trial):
    data,dest,_=trial;rp.publish(data,dest);(dest/'home.md').write_text('Unknown case variant')
    with pytest.raises(kp.PublicationError):rp.publish(data,dest)


def test_relation_quote_and_scope_required(trial):
    data,_,ids=trial;bundles={fid:kp.verify_bundle(data,fid) for fid in ids}
    for field in ('quote','applicability'):
        row=candidate(data,ids)
        if field=='quote':row['evidence'][0]['quote']='not in source'
        else:row['applicability']=''
        with pytest.raises(kp.PublicationError):kr.validate(row,bundles)


def test_deleted_user_entry_is_never_recreated(trial):
    data,dest,ids=trial;rp.publish(data,dest);(dest/'My Notes/Start Here.md').unlink()
    kr.review(data,ids,'test-complements','Rejected','TEST_ONLY',0,'Fixture only')
    before=snapshot(data)
    with pytest.raises(kp.PublicationError,match='will not recreate'):rp.publish(data,dest)
    assert snapshot(data)==before and not (dest/'My Notes/Start Here.md').exists()


def test_finder_metadata_is_preserved_but_never_owned(trial):
    data,dest,_=trial;dest.mkdir(parents=True);osmeta=dest/'.DS_Store';osmeta.write_bytes(b'TEST_ONLY Finder metadata')
    rp.publish(data,dest);before=snapshot(data);assert rp.publish(data,dest)['status']=='UNCHANGED';assert before==snapshot(data)
    assert rp.verify(data,dest)['status']=='VERIFIED' and '.DS_Store' not in rp.build_plan(data,dest)['expected']


def test_obsidian_settings_seed_is_owned_by_user(trial):
    data,dest,ids=trial;rp.publish(data,dest)
    settings=dest/'.obsidian/app.json'
    assert json.loads(settings.read_text())=={'showInlineTitle':False,'propertiesInDocument':'hidden','defaultViewMode':'preview'}
    settings.write_text('{"showInlineTitle":true}')
    rp.publish(data,dest)
    assert settings.read_text()=='{"showInlineTitle":true}'
    settings.unlink();rp.publish(data,dest)
    assert not settings.exists()


def test_natural_paths_and_collision_identity(tmp_path):
    data,ids=make_store(tmp_path)
    bundles={fid:kp.verify_bundle(data,fid) for fid in ids}
    for f,a,s in bundles.values():
        paths,logical,versions,titles=rp.bundle_paths((f,a,s))
        assert paths['Source'].startswith('Library/Source/TEST_ONLY/')
        assert paths['Analysis'].startswith('Library/Analysis/TEST_ONLY/')
        assert f['framework_id'][:12] not in paths['Framework']
        assert paths['Framework'].endswith(f['framework']['name']+'.md')
    assert rp.natural_name('../x/[[bad]]:*?') not in ('..','.')
    assert '/' not in rp.natural_name('../x/[[bad]]:*?')
    assert len(rp.natural_name('中'*200).encode())<=180


def test_title_collisions_receive_only_necessary_stable_suffix(trial,monkeypatch):
    data,dest,ids=trial
    original=rp.bundle_paths
    def same_name(bundle):
        paths,logical,versions,titles=original(bundle)
        paths['Framework']='Library/Framework/相同标题.md'
        return paths,logical,versions,titles
    monkeypatch.setattr(rp,'bundle_paths',same_name)
    p=rp.build_plan(data,dest)
    paths=[x for x in p['nodes'] if x.startswith('Library/Framework/')]
    assert len(paths)==2 and len(set(paths))==2
    assert all(re.fullmatch(r'Library/Framework/相同标题 — [0-9a-f]{4}\.md',x) for x in paths)
    assert rp.build_plan(data,dest)['nodes']==p['nodes']


def test_unknown_source_is_explicit_and_never_invented(tmp_path):
    data,ids=make_store(tmp_path,count=1)
    bundle=list(kp.verify_bundle(data,ids[0]))
    bundle[2]['source']['name']=''
    paths,*_=rp.bundle_paths(bundle)
    assert '/Unknown Source/' in paths['Source']
    assert '/Unknown Source/' in paths['Analysis']
