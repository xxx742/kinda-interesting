"""Synthetic TEST_ONLY dependency fixtures; no accepted user knowledge."""
import copy
import json
from pathlib import Path
import re
import unicodedata
import pytest
import knowledge_publisher as kp


@pytest.fixture
def bundle(tmp_path):
    data = tmp_path / 'private-data'
    text = 'TEST_ONLY synthetic source. This observation is a fixture.'
    source = dict(schema_version='1.0', id='synthetic-test', kind='article', title='TEST_ONLY synthetic source',
                  source=dict(system='Synthetic', name='Synthetic', url='https://example.com/test', record_id='test-id', published_at=None),
                  content=dict(text=text, sha256=kp.sha(text)), evidence=[dict(id='e1', kind='text', content_sha256=kp.sha(text), locator=dict(start=0, end=len(text)))],
                  processing=dict(is_fixture=True), candidates=[])
    framework = dict(status='PROPOSED', name='TEST_ONLY synthetic framework', shared_structure='A fixture', decision_steps=['Observe'], boundary='Not real knowledge')
    aid = kp.sha('synthetic-analysis-version')
    analysis = dict(analysis_id=aid, schema_version='legacy-text-v1', source_id='test-id', content_sha256=kp.sha(text), text='TEST_ONLY unconfirmed analysis.', transferable_framework=framework)
    fid = kp.objhash([aid, framework])
    saved = dict(schema_version='saved-analysis-v1', status='SAVED', user_confirmed=False, saved_at='2026-10-18T00:00:00Z', item='Synthetic:synthetic-test', source_revision=kp.objhash(source), source_snapshot=source, analysis=analysis, analysis_sha256=kp.objhash(analysis))
    f = dict(schema_version='saved-framework-v1', framework_id=fid, parent_analysis_id=aid, parent_analysis=analysis, framework=framework, framework_sha256=kp.objhash(framework), source_snapshot=source, item=saved['item'], saved_at=saved['saved_at'], status='SAVED', user_confirmed=False)
    for rel, value in [(f'workspace/saved-frameworks/{fid}.json', f), (f'workspace/saved-analyses/{aid}.json', saved), ('imports/wechat/synthetic-test--original.json', source)]:
        path = data / rel; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(value))
    return data, data / 'release-v07/20261018/TEST_ONLY-vault', fid


def snapshot(root):
    return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob('*') if p.is_file()}


def mutate(bundle, rel, callback):
    data, _, fid = bundle
    f = json.loads((data / f'workspace/saved-frameworks/{fid}.json').read_text())
    aid = f['parent_analysis_id']
    path = data / rel.format(fid=fid, aid=aid)
    row = json.loads(path.read_text()); callback(row); path.write_text(json.dumps(row))


def test_preview_genuinely_zero_writes(bundle):
    data, dest, fid = bundle
    before = snapshot(data)
    p = kp.preview(*bundle)
    assert snapshot(data) == before and not dest.exists()
    assert p['writes'] == 0 and len(p['dependencies']) == 3
    assert not (data / 'workspace/publications').exists()


def test_publish_repeat_and_user_notes(bundle):
    data, dest, fid = bundle
    original = snapshot(data)
    first = kp.publish(*bundle)
    assert first['status'] == 'COMMITTED' and len(first['created']) == 6
    user = dest / 'My Notes/Start Here.md'; user.write_text('My original personal thought [[outside]]')
    before = snapshot(data)
    assert kp.publish(*bundle)['status'] == 'UNCHANGED'
    # Persistent lock may acquire metadata but no file content changes.
    after = snapshot(data)
    assert {k:v[0] for k,v in before.items()} == {k:v[0] for k,v in after.items()}
    for rel, contents in original.items():
        assert snapshot(data)[rel] == contents
    assert user.read_text() == 'My original personal thought [[outside]]'
    assert kp.preview(*bundle)['create'] == []


def test_navigation_and_unconfirmed_provenance(bundle):
    kp.publish(*bundle)
    data, dest, _ = bundle
    p = kp.plan(*bundle)
    for kind, rel in p['dependencies'].items():
        raw = (dest / rel).read_text()
        assert 'user_confirmed: false' in raw
        assert 'version_id: ' in raw and 'note_id: ' in raw
        if kind != 'Source':
            assert 'AI 候选' in raw and 'derived_from' in raw
        for target in re.findall(r'\[\[([^]|]+)(?:\|[^]]*)?\]\]', raw):
            note, _, anchor = target.partition('#')
            assert (dest / (note + '.md')).exists()
            if anchor:
                assert '\n' + anchor + '\n' in (dest / (note + '.md')).read_text()
    fw = (dest / p['dependencies']['Framework']).read_text()
    analysis = (dest / p['dependencies']['Analysis']).read_text()
    assert p['dependencies']['Analysis'][:-3] in fw
    assert p['dependencies']['Source'][:-3] in analysis
    assert 'supports' not in fw and 'challenges' not in fw


@pytest.mark.parametrize('position', [0, 1, 2, 3, 4, 5, 6, 'receipt'])
def test_interrupted_commit_resumes(bundle, position):
    with pytest.raises(RuntimeError, match='simulated interruption'):
        kp.publish(*bundle, fail_after=position)
    kp.preview(*bundle)
    assert kp.publish(*bundle)['status'] == 'COMMITTED'
    assert kp.publish(*bundle)['created'] == []


def test_mid_note_atomic_interruption(bundle, monkeypatch):
    real = kp.os.link
    def broken(*args):
        raise RuntimeError('power loss')
    monkeypatch.setattr(kp.os, 'link', broken)
    with pytest.raises(RuntimeError):
        kp.publish(*bundle)
    monkeypatch.setattr(kp.os, 'link', real)
    assert kp.publish(*bundle)['status'] == 'COMMITTED'
    assert not list(bundle[1].rglob('*.publisher-pending'))


def test_initial_wal_atomic_interruption(bundle, monkeypatch):
    real = kp.os.replace
    monkeypatch.setattr(kp.os, 'replace', lambda *a: (_ for _ in ()).throw(RuntimeError('power loss')))
    with pytest.raises(RuntimeError):
        kp.publish(*bundle)
    monkeypatch.setattr(kp.os, 'replace', real)
    assert kp.publish(*bundle)['status'] == 'COMMITTED'


@pytest.mark.parametrize('name', ['Home.md', 'Library.md', 'framework'])
def test_manual_edit_refused_without_changes(bundle, name):
    kp.publish(*bundle)
    p = kp.plan(*bundle)
    path = bundle[1] / (p['dependencies']['Framework'] if name == 'framework' else name)
    path.write_text(path.read_text() + '\nUser edit')
    before = snapshot(bundle[0])
    with pytest.raises(kp.PublicationError, match='Manual edit'):
        kp.publish(*bundle)
    assert snapshot(bundle[0]) == before


@pytest.mark.parametrize('case', ['missing', 'destination', 'expected', 'scope', 'deleted'])
def test_manifest_missing_or_inconsistent(bundle, case):
    result = kp.publish(*bundle)
    path = Path(result['manifest'])
    if case == 'missing':
        path.unlink()
    elif case == 'deleted':
        (bundle[1] / 'Home.md').unlink()
    else:
        m = json.loads(path.read_text()); m[{'destination':'destination', 'expected':'expected', 'scope':'framework_id'}[case]] = 'wrong'; path.write_text(json.dumps(m))
    before = snapshot(bundle[0])
    with pytest.raises(kp.PublicationError):
        kp.publish(*bundle)
    assert snapshot(bundle[0]) == before


@pytest.mark.parametrize('before', [True, False])
def test_unknown_files_never_adopted(bundle, before):
    if not before:
        kp.publish(*bundle)
    dest = bundle[1]; dest.mkdir(parents=True, exist_ok=True); (dest / 'unknown.md').write_text('do not touch')
    snap = snapshot(bundle[0])
    with pytest.raises(kp.PublicationError):
        kp.publish(*bundle)
    assert snapshot(bundle[0]) == snap


@pytest.mark.parametrize('mutation', ['framework-hash','parent','analysis-hash','source-hash','missing-source','missing-parent','confirmed','quote','evidence'])
def test_bad_dependencies_refused(bundle, mutation):
    data, dest, fid = bundle
    if mutation == 'missing-source':
        (data / 'imports/wechat/synthetic-test--original.json').unlink()
    elif mutation == 'missing-parent':
        next((data / 'workspace/saved-analyses').glob('*.json')).unlink()
    elif mutation == 'framework-hash':
        mutate(bundle, 'workspace/saved-frameworks/{fid}.json', lambda r: r.update(framework_sha256='0'*64))
    elif mutation == 'parent':
        mutate(bundle, 'workspace/saved-frameworks/{fid}.json', lambda r: r.update(parent_analysis_id='0'*64))
    elif mutation == 'analysis-hash':
        mutate(bundle, 'workspace/saved-analyses/{aid}.json', lambda r: r.update(analysis_sha256='0'*64))
    elif mutation == 'source-hash':
        mutate(bundle, 'workspace/saved-analyses/{aid}.json', lambda r: r['source_snapshot']['content'].update(text='changed'))
    elif mutation == 'confirmed':
        mutate(bundle, 'workspace/saved-frameworks/{fid}.json', lambda r: r.update(user_confirmed=True))
    else:
        mutate(bundle, 'workspace/saved-analyses/{aid}.json', lambda r: r['analysis'].update(test_evidence={'id':'missing','quote':'wrong'} if mutation=='quote' else {'evidence_ids':['missing']}))
    with pytest.raises(kp.PublicationError):
        kp.preview(*bundle)
    assert not dest.exists()


@pytest.mark.parametrize('rel', ['../outside','../../outside','/tmp/outside','a/../../out','a\\..\\out'])
def test_traversal_denied(bundle, rel):
    with pytest.raises(kp.PublicationError):
        kp.child(bundle[0], rel)


def test_production_and_base_target_denied(bundle):
    for dest in [bundle[0].parent / 'private-vault', bundle[0] / 'release-v07/20261018']:
        with pytest.raises(kp.PublicationError):
            kp.preview(bundle[0], dest, bundle[2])


def test_symlinks_denied(bundle, tmp_path):
    data, dest, fid = bundle
    dest.parent.mkdir(parents=True); dest.symlink_to(tmp_path)
    with pytest.raises(kp.PublicationError, match='symlink'):
        kp.publish(*bundle)


def test_symlink_inside_known_vault_denied(bundle, tmp_path):
    kp.publish(*bundle)
    (bundle[1] / 'My Notes/link').symlink_to(tmp_path)
    with pytest.raises(kp.PublicationError, match='symlink'):
        kp.preview(*bundle)


@pytest.mark.parametrize('case', ['case','unicode'])
def test_filename_collisions(bundle, case):
    kp.publish(*bundle)
    dest = bundle[1]
    if case == 'case':
        (dest / 'home.md').write_text('unknown')
    else:
        (dest / 'My Notes/café.md').write_text('one')
        (dest / ('My Notes/' + unicodedata.normalize('NFD', 'café') + '.md')).write_text('two')
        if len(list((dest/'My Notes').glob('caf*.md'))) == 1:
            pytest.skip('Filesystem canonicalizes Unicode names')
    with pytest.raises(kp.PublicationError, match='collision|Manual edit'):
        kp.preview(*bundle)


@pytest.mark.parametrize('value', ['[[Fake]]','![[Embed]]','[run](javascript:alert(1))','<iframe src="file:///bad">','&#91;&#91;Fake&#93;&#93;','[x](obsidian://open?vault=private)','[x][evil]\n[evil]: file:///tmp/bad'])
def test_untrusted_markdown_never_produces_links(value):
    safe = kp.literal(value)
    assert '[[' not in safe and '![' not in safe and '<iframe' not in safe
    assert re.search(r'\]\(|\[[^]]+\]\[', safe) is None
    assert 'javascript:' not in safe and 'file:' not in safe and 'obsidian:' not in safe


def test_same_title_not_identity_merge(bundle):
    p = kp.plan(*bundle)
    assert len(set(p['logical_ids'].values())) == 3
    assert p['logical_ids']['Framework'] != p['versions']['Framework']
    assert len(set(p['dependencies'].values())) == 3


def test_moved_vault_cannot_reuse_receipt(bundle):
    kp.publish(*bundle)
    data, dest, fid = bundle
    other = dest.with_name('other-TEST_ONLY')
    dest.rename(other)
    with pytest.raises(kp.PublicationError, match='Missing manifest'):
        kp.publish(data, other, fid)


def test_unknown_manifest_schema(bundle):
    result = kp.publish(*bundle)
    path = Path(result['manifest'])
    m = json.loads(path.read_text()); m['schema_version'] = 'future'; path.write_text(json.dumps(m))
    with pytest.raises(kp.PublicationError, match='Manifest'):
        kp.preview(*bundle)


def test_corrupt_pending_note_refused(bundle):
    with pytest.raises(RuntimeError):
        kp.publish(*bundle, fail_after=0)
    p = kp.plan(*bundle); dest = bundle[1]; dest.mkdir(parents=True)
    (dest / 'TEST_ONLY.txt.publisher-pending').write_text('tampered')
    with pytest.raises(kp.PublicationError, match='Unknown'):
        kp.publish(*bundle)


@pytest.mark.parametrize('stage', ['receipt', 'manifest'])
def test_final_metadata_rename_interruption(bundle, monkeypatch, stage):
    real = kp.os.replace
    def interrupt(source, target):
        if target.name == stage + '.json':
            pending = json.loads(source.read_text())
            if pending.get('status') == 'COMMITTED':
                raise RuntimeError('power loss at final rename')
        return real(source, target)
    monkeypatch.setattr(kp.os, 'replace', interrupt)
    with pytest.raises(RuntimeError):
        kp.publish(*bundle)
    monkeypatch.setattr(kp.os, 'replace', real)
    assert kp.publish(*bundle)['status'] == 'COMMITTED'


@pytest.mark.parametrize('case', ['missing','corrupt'])
def test_receipt_missing_or_corrupt(bundle, case):
    result = kp.publish(*bundle)
    receipt = Path(result['manifest']).with_name('receipt.json')
    if case == 'missing':
        receipt.unlink()
    else:
        receipt.write_text('{}')
    with pytest.raises(kp.PublicationError):
        kp.publish(*bundle)


def test_unicode_collision_logic_on_preserving_filesystem(bundle, monkeypatch):
    # APFS normalizes Unicode filenames. Exercise the inventory's comparison
    # with a fake path listing containing the distinct byte spellings.
    class FakePath:
        def __init__(self, text): self.text = text
        def relative_to(self, root): return Path(self.text)
        def is_file(self): return True
    class FakeRoot:
        def exists(self): return True
        def rglob(self, glob): return [FakePath('café.md'), FakePath('cafe\u0301.md')]
    monkeypatch.setattr(kp, 'guard', lambda p: p)
    monkeypatch.setattr(kp, 'file_hash', lambda p: 'sha')
    with pytest.raises(kp.PublicationError, match='collision'):
        kp.inventory(FakeRoot())


def test_verify_read_only_navigation(bundle):
    kp.publish(*bundle)
    before = snapshot(bundle[0])
    result = kp.verify(*bundle)
    assert result['status'] == 'VERIFIED' and result['writes'] == 0
    assert len(result['links']) >= 7
    assert snapshot(bundle[0]) == before


def test_verify_missing_user_entry_refused(bundle):
    kp.publish(*bundle)
    (bundle[1] / 'My Notes/Start Here.md').unlink()
    with pytest.raises(kp.PublicationError, match='Broken wikilink'):
        kp.verify(*bundle)


def test_prepared_missing_note_can_recover_but_edited_note_cannot(bundle):
    with pytest.raises(RuntimeError):
        kp.publish(*bundle, fail_after=2)
    p = kp.plan(*bundle)
    path = bundle[1] / p['dependencies']['Source']
    path.write_text(path.read_text() + 'edit')
    with pytest.raises(kp.PublicationError, match='Manual edit'):
        kp.publish(*bundle)


def test_unknown_schema_saved_record_refused(bundle):
    mutate(bundle, 'workspace/saved-frameworks/{fid}.json', lambda r: r.update(schema_version='future'))
    with pytest.raises(kp.PublicationError, match='schema'):
        kp.preview(*bundle)

@pytest.mark.parametrize('which', ['generated','user'])
def test_interruption_after_link_before_unlink_recovers(bundle,monkeypatch,which):
    original=Path.unlink
    hit=[]
    def interrupt(path,*a,**kw):
        chosen=path.name=='TEST_ONLY.txt.publisher-pending' if which=='generated' else path.name=='Start Here.md.publisher-pending'
        if chosen and not hit:
            hit.append(True);raise RuntimeError('power loss after link')
        return original(path,*a,**kw)
    monkeypatch.setattr(Path,'unlink',interrupt)
    with pytest.raises(RuntimeError,match='after link'):kp.publish(*bundle)
    monkeypatch.setattr(Path,'unlink',original)
    kp.publish(*bundle)
    assert kp.verify(*bundle)['status']=='VERIFIED'
    assert not list(bundle[1].rglob('*.publisher-pending'))

@pytest.mark.parametrize('name',['receipt.json','receipt.json.pending','manifest.json.pending','unknown.json'])
def test_prepared_metadata_tampering_refused(bundle,name):
    with pytest.raises(RuntimeError):kp.publish(*bundle,fail_after=0)
    p=kp.plan(*bundle);state=bundle[0]/'workspace/publications'/p['destination_id']
    (state/name).write_text('{}')
    before=snapshot(bundle[0])
    with pytest.raises(kp.PublicationError):kp.publish(*bundle)
    assert snapshot(bundle[0])==before


def test_source_version_in_filename_and_table_delimiters_preserved(bundle):
    p=kp.plan(*bundle)
    assert p['versions']['Source'] in p['dependencies']['Source']
    for target in p['dependencies'].values():assert len(Path(target).name.encode())<=255
    row=kp.verify_bundle(bundle[0],bundle[2])[1]
    # Real argument-v2 tables are rendered through the established formatter.
    import knowledge_export
    table='\n'.join(knowledge_export.md_table(['One','Two'],[['[[fake]]','value']]))
    from unittest.mock import patch
    with patch.object(kp,'render',return_value='---\nid: x\n---\n'+table):body=kp.safe_render(row)
    assert '| One | Two |' in body and '| --- | --- |' in body
    assert '[[fake]]' not in body


def test_unsafe_identity_in_yaml_refused(bundle):
    mutate(bundle,'workspace/saved-analyses/{aid}.json',lambda r:r['source_snapshot']['source'].update(system='[[Fake]]'))
    with pytest.raises(kp.PublicationError):kp.preview(*bundle)

@pytest.mark.parametrize('value',['javascript:alert(1)','file:///private','https://user:pass@example.com','https://example.com/\nunsafe'])
def test_dangerous_external_source_never_clickable(value):
    assert kp.original_link(value)==''


def test_property_values_cannot_create_graph_edges_and_provenance_is_kept(bundle):
    assert '[[' not in kp.property_text('[[fake]]')
    p=kp.plan(*bundle);body=p['files'][p['dependencies']['Analysis']]
    assert 'source_id: "test-id"' in body
    assert 'analysis_schema_version: "legacy-text-v1"' in body
    assert 'review_status: "UNREVIEWED"' in body
    assert 'relation_review_status: "VERIFIED"' in body
    assert ']]' not in kp.original_link('https://example.com/[[fake]]')


def test_busy_destination_cannot_have_two_writers(bundle):
    import fcntl
    p=kp.plan(*bundle);directory=bundle[0]/'workspace/publications';directory.mkdir(parents=True)
    with (directory/(p['destination_id']+'.lock')).open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        before=snapshot(bundle[0])
        with pytest.raises(kp.PublicationError,match='busy'):kp.publish(*bundle)
        assert snapshot(bundle[0])==before
    assert kp.publish(*bundle)['status']=='COMMITTED'
