"""TEST_ONLY synthetic evidence; mutation tests exercise review invalidation."""
import copy
import json

import pytest
import editorial as ed
import quality_lab as lab


@pytest.fixture
def case(tmp_path):
    text = 'TEST_ONLY: producers gain bargaining power when a second channel opens.'
    h = ed.hashlib.sha256(text.encode()).hexdigest()
    ev = {'id': 'p0', 'kind': 'text', 'content_sha256': h,
          'locator': {'start': 0, 'end': len(text)}}
    item = {'id': 'one', 'source': {'record_id': 'one', 'system': 'TEST_ONLY'},
            'content': {'text': text, 'sha256': h}, 'evidence': [ev]}
    q = {'record_id': 'one', 'content_sha256': h, 'quick_insight': text,
         'status': 'SUCCESS', 'evidence': [ev]}
    for name, value in [('source.json', item), ('quick.json', q)]:
        (tmp_path / name).write_text(json.dumps(value))
    refs = [{'id': 'p0', 'quote': text}]
    artifact = {'id': 'TEST_ONLY-quick', 'kind': 'quick', 'track': 'recommendation',
                'path': 'quick.json', 'file_sha256': lab.sha(tmp_path / 'quick.json'),
                'output_version': ed.digest(q), 'source_evidence': refs,
                'reviews': [{'dimension': d, 'verdict': 'PENDING',
                             'epistemic_status': 'Unknown', 'reviewer': 'TEST_ONLY operator',
                             'review_status': 'PENDING_HUMAN', 'rationale': 'No human review yet',
                             'evidence': [], 'output_evidence': [], 'score': None}
                            for d in lab.DIMENSIONS['recommendation']]}
    sample = {'sample': 'T1', 'split': 'historical', 'source_path': 'source.json',
              'record_id': 'one', 'item_key': 'TEST_ONLY:one',
              'source_file_sha256': lab.sha(tmp_path / 'source.json'),
              'source_revision': ed.revision(item), 'content_sha256': h,
              'quick_path': 'quick.json', 'quick_version': ed.digest(q), 'artifacts': [artifact]}
    return tmp_path, item, q, sample, artifact


def test_pending_is_valid_bindings_not_semantic_pass(case):
    root, _, _, sample, artifact = case
    assert lab.check_artifact(root, sample, artifact)['status'] == 'VALID_BINDINGS'
    assert all(r['score'] is None for r in artifact['reviews'])


@pytest.mark.parametrize('mutation', ['source_metadata', 'source_body', 'output', 'cross_item'])
def test_review_invalidates_after_identity_or_version_change(case, mutation):
    root, item, q, sample, artifact = case
    if mutation.startswith('source'):
        if mutation == 'source_metadata':
            item['source']['name'] = 'TEST_ONLY changed metadata'
        else:
            item['content']['text'] += ' changed'
        (root / 'source.json').write_text(json.dumps(item))
    else:
        q['quick_insight'] += ' changed'
        if mutation == 'cross_item':
            q['record_id'] = 'another-item'
            artifact['file_sha256'] = lab.sha(root / 'quick.json')
        (root / 'quick.json').write_text(json.dumps(q))
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_semantic_actor_error_record_is_version_bound_not_auto_inferred(case):
    root, _, q, sample, artifact = case
    q['quick_insight'] = 'TEST_ONLY: platform gains bargaining power.'
    (root / 'quick.json').write_text(json.dumps(q))
    artifact.update(file_sha256=lab.sha(root / 'quick.json'), output_version=ed.digest(q))
    review = artifact['reviews'][4]
    review.update(verdict='FAIL', epistemic_status='Inferred', review_status='OPERATOR_REVIEWED',
                  rationale='Operator: source beneficiary is producers; output says platform.',
                  evidence=artifact['source_evidence'],
                  output_evidence=[{'pointer': '/quick_insight', 'quote': 'platform gains bargaining power'}])
    assert lab.check_artifact(root, sample, artifact)['status'] == 'VALID_BINDINGS'
    assert review['verdict'] == 'FAIL'  # The semantic result remains a failure.
    review['output_evidence'][0]['quote'] = 'absent claim'
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_unread_image_and_fabricated_quote_cannot_certify_evidence(case):
    root, _, _, sample, artifact = case
    artifact['source_evidence'] = [{'id': 'image-UNREAD', 'quote': 'claimed graph result'}]
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'
    artifact['source_evidence'] = [{'id': 'p0', 'quote': 'invented measurement'}]
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_human_pending_cannot_claim_verified(case):
    root, _, _, sample, artifact = case
    artifact['reviews'][0]['epistemic_status'] = 'Verified'
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_changed_frozen_skill_or_raw_run_invalidates_review(case):
    root, _, _, sample, artifact = case
    skill = root / 'TEST_ONLY-SKILL.md'
    skill.write_text('TEST_ONLY frozen instructions')
    artifact['dependencies'] = [{'path': skill.name, 'sha256': lab.sha(skill)}]
    assert lab.check_artifact(root, sample, artifact)['status'] == 'VALID_BINDINGS'
    skill.write_text('TEST_ONLY revised instructions')
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_tracks_need_independent_complete_dimensions(case):
    root, _, _, sample, artifact = case
    artifact['track'] = 'thinking'
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_changed_quick_invalidates_editorial_review(case):
    root, _, q, sample, artifact = case
    pick = {'record_id': 'one', 'item_key': sample['item_key']}
    (root / 'batch.json').write_text(json.dumps({'picks': [pick]}))
    artifact.update(kind='editorial', path='batch.json', pointer='/picks/0',
                    file_sha256=lab.sha(root / 'batch.json'), output_version=ed.digest(pick))
    assert lab.check_artifact(root, sample, artifact)['status'] == 'VALID_BINDINGS'
    q['quick_insight'] += ' changed'
    (root / 'quick.json').write_text(json.dumps(q))
    assert lab.check_artifact(root, sample, artifact)['status'] == 'INVALID'


def test_split_overlap_missing_and_lock_mutation_rejected(case, monkeypatch):
    root, _, _, sample, _ = case
    (root / 'historical.json').write_text(json.dumps({'samples': [{'record_id': 'one'}]}))
    lock = {'historical_manifest_sha256': lab.sha(root / 'historical.json'), 'samples': []}
    (root / 'holdout.json').write_text(json.dumps(lock))
    manifest = {'historical_manifest': 'historical.json',
                'historical_manifest_sha256': lab.sha(root / 'historical.json'),
                'holdout_lock': 'holdout.json', 'holdout_lock_sha256': lab.sha(root / 'holdout.json'),
                'samples': [sample]}
    monkeypatch.setattr(lab, 'historical_evaluate', lambda *_: {'technical_pass': 1, 'technical_fail': 0})
    assert not lab.evaluate(root, manifest)['errors']
    (root / 'policy.md').write_text('TEST_ONLY offline candidate')
    manifest.update(candidate_policy_path='policy.md', candidate_policy_sha256=lab.sha(root / 'policy.md'))
    assert not lab.evaluate(root, manifest)['errors']
    (root / 'policy.md').write_text('TEST_ONLY changed candidate')
    assert lab.evaluate(root, manifest)['errors']
    manifest['candidate_policy_sha256'] = lab.sha(root / 'policy.md')
    manifest['protocol_sha256'] = 'TEST_ONLY stale rubric'
    assert lab.evaluate(root, manifest)['errors']
    del manifest['protocol_sha256']
    duplicate = copy.deepcopy(sample)
    duplicate['split'] = 'holdout'
    manifest['samples'].append(duplicate)
    assert lab.evaluate(root, manifest)['errors']
    manifest['samples'] = []
    assert lab.evaluate(root, manifest)['errors']
    manifest['samples'] = [sample]
    (root / 'holdout.json').write_text(json.dumps({**lock, 'changed': True}))
    assert lab.evaluate(root, manifest)['errors']


def test_private_path_boundary(case):
    root, _, _, sample, artifact = case
    artifact['path'] = '../outside.json'
    with pytest.raises(ValueError, match='escapes'):
        lab.check_artifact(root, sample, artifact)
