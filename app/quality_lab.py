"""Offline evidence/review validation; never generates, scores prose or promotes policy.

Reuse quality_baseline for the historical set. All paths are relative to private
data. Findings are operator annotations; valid locators do not certify semantics.
"""
from paths import ARCHIVE_ROOT, DATA_ROOT
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import editorial as ed
from quality_baseline import bounded, evaluate as historical_evaluate

DIMENSIONS = {
    'recommendation': ('selection_relevance', 'incremental_value', 'topic_diversity',
                       'personal_interest_alignment', 'reason_grounding',
                       'cross_domain_transfer', 'abstention'),
    'thinking': ('source_fidelity', 'central_judgment', 'attribution_causality',
                 'argument_depth', 'competing_explanations', 'reversal_conditions',
                 'framework_reusability', 'evidence_uncertainty', 'reading_value'),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def pointer(value, path):
    if not path.startswith('/'):
        raise ValueError('JSON pointer required')
    for key in path[1:].split('/'):
        key = key.replace('~1', '/').replace('~0', '~')
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def quote_error(item, ref):
    e = next((e for e in item['evidence'] if e['id'] == ref['id']), None)
    if not e or e['kind'] != 'text' or e['content_sha256'] != item['content']['sha256']:
        return 'Non-text/unread media or unbound source evidence'
    loc = e['locator']
    if not (type(loc['start']) is int and type(loc['end']) is int and
            0 <= loc['start'] < loc['end'] <= len(item['content']['text'])):
        return 'Invalid source locator'
    if not ref.get('quote') or ref['quote'] not in item['content']['text'][loc['start']:loc['end']]:
        return 'Source quote mismatch'
    return None


def check_artifact(root, sample, artifact):
    item = json.loads(bounded(root, sample['source_path']).read_text())
    path = bounded(root, artifact['path'])
    raw = json.loads(path.read_text()) if path.suffix == '.json' else path.read_text()
    value = pointer(raw, artifact['pointer']) if artifact.get('pointer') else raw
    errors = []
    for dependency in artifact.get('dependencies', []):
        if sha(bounded(root, dependency['path'])) != dependency['sha256']:
            errors.append('Generation/review dependency changed: review invalidated')
    if sha(bounded(root, sample['source_path'])) != sample['source_file_sha256']:
        errors.append('Source file changed: review invalidated')
    if ed.revision(item) != sample['source_revision'] or item['source']['record_id'] != sample['record_id'] or ed.item_key(item) != sample['item_key']:
        errors.append('Source identity/revision changed: review invalidated')
    if hashlib.sha256(item['content']['text'].encode()).hexdigest() != sample['content_sha256'] or item['content']['sha256'] != sample['content_sha256']:
        errors.append('Source body changed: review invalidated')
    if sha(path) != artifact['file_sha256'] or ed.digest(value) != artifact['output_version']:
        errors.append('Output changed: review invalidated')
    if artifact['kind'] == 'editorial':
        q = json.loads(bounded(root, sample['quick_path']).read_text())
        if ed.digest(q) != sample['quick_version'] or ed.quick_error(item, q):
            errors.append('Quick changed or unbound: review invalidated')
        if value.get('record_id') != sample['record_id'] or value.get('item_key', sample['item_key']) != sample['item_key']:
            errors.append('Cross-item output binding')
    if artifact['kind'] in ('quick', 'deep'):
        if value.get('record_id', value.get('source_id')) != sample['record_id'] or value.get('content_sha256') != sample['content_sha256']:
            errors.append('Cross-item output binding')
    for ref in artifact.get('source_evidence', []):
        error = quote_error(item, ref)
        if error:
            errors.append(error)
    expected = set(DIMENSIONS[artifact['track']])
    reviews = artifact['reviews']
    if len(reviews) != len(expected) or {r['dimension'] for r in reviews} != expected:
        errors.append('Missing/duplicate/foreign evaluation dimensions')
    for review in reviews:
        if review['review_status'] not in ('OPERATOR_REVIEWED', 'PENDING_HUMAN', 'PENDING') or review['epistemic_status'] not in ('Verified', 'Inferred', 'Unknown') or review['verdict'] not in ('SUPPORTED', 'CONCERN', 'FAIL', 'PENDING', 'NOT_APPLICABLE'):
            errors.append('Invalid review state')
        if not review.get('reviewer') or not review.get('rationale'):
            errors.append('Missing review provenance')
        if review['review_status'] == 'PENDING_HUMAN' and review['epistemic_status'] == 'Verified':
            errors.append('Pending human judgment cannot be verified')
        refs = review.get('evidence', [])
        if review['verdict'] not in ('PENDING', 'NOT_APPLICABLE') and not refs:
            errors.append('Judgment lacks source locators')
        for ref in refs:
            error = quote_error(item, ref)
            if error:
                errors.append(error)
        for ref in review.get('output_evidence', []):
            target = pointer(value, ref['pointer']) if ref.get('pointer') else value
            if not isinstance(target, str) or not ref.get('quote') or ref['quote'] not in target:
                errors.append('Output finding locator mismatch')
    return {'sample': sample['sample'], 'artifact': artifact['id'], 'split': sample['split'],
            'status': 'INVALID' if errors else 'VALID_BINDINGS', 'errors': errors}


def evaluate(root, manifest):
    historical = json.loads(bounded(root, manifest['historical_manifest']).read_text())
    historical_ids = {r['record_id'] for r in historical['samples']}
    lock = json.loads(bounded(root, manifest['holdout_lock']).read_text())
    locked = {r['record_id']: r for r in lock['samples']}
    errors = []
    if manifest.get('candidate_policy_path') and sha(bounded(root, manifest['candidate_policy_path'])) != manifest['candidate_policy_sha256']:
        errors.append('Candidate policy changed: comparison needs review')
    protocol = ARCHIVE_ROOT / 'QUALITY_EVALUATION.md'
    if manifest.get('protocol_sha256') and (not protocol.is_file() or sha(protocol) != manifest['protocol_sha256']):
        errors.append('Evaluation protocol missing or changed: findings need review')
    if sha(bounded(root, manifest['historical_manifest'])) != manifest['historical_manifest_sha256'] or sha(bounded(root, manifest['holdout_lock'])) != manifest['holdout_lock_sha256']:
        errors.append('Split lock/manifest changed')
    if lock['historical_manifest_sha256'] != manifest['historical_manifest_sha256']:
        errors.append('Holdout references another historical baseline')
    samples = manifest['samples']
    ids = [s['record_id'] for s in samples]
    if len(ids) != len(set(ids)) or len({s['sample'] for s in samples}) != len(samples):
        errors.append('Duplicate sample identity')
    for sample in samples:
        rid = sample['record_id']
        if sample['split'] == 'historical':
            if rid not in historical_ids:
                errors.append('Unknown historical sample')
        elif sample['split'] == 'holdout':
            row = locked.get(rid)
            if rid in historical_ids or not row:
                errors.append('Historical/holdout overlap or unlocked holdout')
            elif (sample['source_path'], sample['source_file_sha256'], sample['quick_path']) != (row['source_path'], row['source_sha256'], row['quick_path']) or sha(bounded(root, row['quick_path'])) != row['quick_sha256']:
                errors.append('Holdout input changed after lock')
        else:
            errors.append('Invalid sample split')
    if {s['record_id'] for s in samples if s['split'] == 'historical'} != historical_ids or {s['record_id'] for s in samples if s['split'] == 'holdout'} != set(locked):
        errors.append('Missing locked samples')
    checks = []
    for sample in samples:
        for artifact in sample['artifacts']:
            try:
                checks.append(check_artifact(root, sample, artifact))
            except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
                checks.append({'sample': sample['sample'], 'artifact': artifact.get('id'), 'split': sample['split'], 'status': 'INVALID', 'errors': [str(exc)]})
    findings = [{'sample': s['sample'], 'artifact': a['id'], **r}
                for s in samples for a in s['artifacts'] for r in a['reviews']
                if r['verdict'] in ('FAIL', 'CONCERN')]
    baseline = historical_evaluate(root, historical)
    return {'schema_version': 'quality-lab-result-v1', 'scope': 'Binding validation and operator findings only; no semantic accuracy/win rate or automatic policy promotion.',
            'manifest_sha256': ed.digest(manifest), 'errors': errors,
            'split_counts': dict(Counter(s['split'] for s in samples)),
            'artifacts': len(checks), 'invalid': sum(c['status'] == 'INVALID' for c in checks),
            'historical_technical_pass': baseline['technical_pass'],
            'historical_technical_fail': baseline['technical_fail'],
            'human_blind_review': 'PENDING', 'findings': findings, 'checks': checks}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-root', type=Path, default=DATA_ROOT)
    parser.add_argument('--manifest', type=Path, required=True)
    args = parser.parse_args()
    result = evaluate(args.data_root, json.loads(args.manifest.read_text()))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(bool(result['errors'] or result['invalid'] or result['historical_technical_fail']))
