#!/usr/bin/env python3
"""Explicit one-episode local ASR derivative adoption; never starts ASR or downloads."""
from __future__ import annotations
import argparse
import copy
import json
import math
import sys
from pathlib import Path

import podcast_processing as pp
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import SERVER_FILE



def transcribe_with_provenance(*args, **kwargs):
    provenance = {}
    segments, version = pp.transcribe(*args, **kwargs, provenance_out=provenance)
    return segments, version, provenance


def attach_transcript(existing_item, raw_path, audio_path, model_path, provenance,
                      data_root, *, quality_screened=False, tail_review=None, machine_checked=False):
    """Return a new revision and immutable derivative, preserving producer identity.

    quality_screened acknowledges an operator's sample-level suitability check. It
    never marks the transcript or its words as manually verified.
    """
    from transcript_evidence import coverage_report, validate_transcript_binding, machine_quality, bound_final_segment, exclude_zero_duration
    root = Path(data_root).resolve()
    audio_path, raw_path, model_path = map(Path, (audio_path, raw_path, model_path))
    for path in (audio_path, raw_path, model_path):
        pp._assert_no_symlink_path(path)
        if not path.is_file():
            raise pp.ProcessingError("Missing local ASR input artifact.")
    audio_path, raw_path, model_path = (path.resolve() for path in (audio_path, raw_path, model_path))
    if existing_item.get('kind') != 'episode' or existing_item.get('processing', {}).get('is_fixture'):
        raise pp.ProcessingError("Only a real existing episode can receive this derivative.")
    # Refuse metadata substitution: an existing episode's media URL/identity remains owned by its producer.
    audio_hash, raw_hash, model_hash = map(pp.sha256_file, (audio_path, raw_path, model_path))
    if existing_item.get('audio') and existing_item['audio']['sha256'] != audio_hash:
        raise pp.ProcessingError('Existing episode audio identity mismatch.')
    if model_hash == pp.TINY_MODEL_SHA256:
        raise pp.ProcessingError("Historical tiny model quality gate remains blocked.")
    if not quality_screened and not machine_checked:
        raise pp.ProcessingError("Explicit sample quality screening is required before adoption.")
    for key, actual in [('audio_sha256', audio_hash), ('raw_asr_sha256', raw_hash), ('model_sha256', model_hash)]:
        if provenance.get(key) != actual:
            raise pp.ProcessingError(f"ASR provenance {key} mismatch.")
    elapsed = provenance.get('processing_seconds')
    if type(elapsed) not in (int, float) or not math.isfinite(elapsed) or elapsed < 0:
        raise pp.ProcessingError("Actual finite ASR processing time is required.")
    if not provenance.get('tool_version') or not provenance.get('model_name') or not (provenance.get('processed_at') or provenance.get('completed_at')):
        raise pp.ProcessingError("ASR tool/model/time provenance is incomplete.")
    duration = provenance.get('duration_ms')
    if type(duration) is not int or duration <= 0:
        raise pp.ProcessingError("Measured complete audio duration_ms is required.")
    try:
        raw_doc = json.loads(raw_path.read_bytes())
        if not isinstance(raw_doc, dict):
            raise ValueError('ASR root must be an object')
        rows = raw_doc.get('transcription', raw_doc.get('segments'))
        if not isinstance(rows, list) or not rows:
            raise ValueError('ASR requires a nonempty segment array')
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('text'), str) or not row['text'].strip():
                raise ValueError('ASR has invalid or empty segment text')
            offsets = row.get('offsets')
            if isinstance(offsets, dict):
                a, b = offsets.get('from'), offsets.get('to')
                if type(a) is not int or type(b) is not int or not 0 <= a <= b:
                    raise ValueError('ASR has invalid raw millisecond offsets')
            elif 'start' in row or 'end' in row:
                a, b = row.get('start'), row.get('end')
                if (type(a) not in (int, float) or type(b) not in (int, float)
                        or not math.isfinite(a) or not math.isfinite(b) or not 0 <= a < b):
                    raise ValueError('ASR has invalid raw second offsets')
            elif not isinstance(row.get('timestamps'), dict):
                raise ValueError('ASR has missing raw timestamps')
        segments, zero = exclude_zero_duration(pp.parse_whisper_json(raw_doc))
        segments, bounded = bound_final_segment(segments, duration)
    except (TypeError, ValueError, OverflowError) as error:
        raise pp.ProcessingError(f'Invalid raw ASR JSON: {error}') from error
    tail_exclusion = None
    audit_bytes = None
    if tail_review:
        audit_path = Path(tail_review)
        pp._assert_no_symlink_path(audit_path)
        audit_bytes = audit_path.read_bytes()
        audit = json.loads(audit_bytes)
        ids = audit.get('excluded_segment_ids', [])
        if (audit.get('original_raw_sha256') != raw_hash or audit.get('audio_sha256') != audio_hash
                or not ids or ids != [s['id'] for s in segments[-len(ids):]]):
            raise pp.ProcessingError('Tail isolation must bind the original audio and exact raw suffix.')
        kept = segments[:-len(ids)]
        if (not kept or audit.get('start_ms') != kept[-1]['end_ms'] or
                audit.get('end_ms') != duration or audit.get('local_asr_last_absolute_ms') != audit['start_ms'] or
                not audit.get('local_asr_sha256') or audit.get('status') != 'MACHINE_CROSSCHECK_PENDING_HUMAN'):
            raise pp.ProcessingError('Tail isolation needs matching overlapping ASR boundary and measured duration.')
        tail_exclusion = {k: audit[k] for k in ('start_ms','end_ms','excluded_segment_ids','status')}
        tail_exclusion['audit_sha256'] = pp.sha256_bytes(audit_bytes)
        segments = kept
    report = coverage_report(segments, duration, tail_exclusion)
    if machine_checked and (tail_review or machine_quality(segments, duration)['status'] != 'PASS'):
        raise pp.ProcessingError('Machine quality check failed: ' + '; '.join(report['issues']))
    text = pp._transcript_text(segments)
    text_hash = pp.sha256_bytes(text.encode())
    work = root / 'podcast-work' / pp.validate_episode_id(existing_item['id'])
    pp._safe_relative(work, root)
    raw_dest = work / f'asr-raw-{raw_hash}.json'
    pp._write_immutable(raw_dest, raw_path.read_bytes())
    if audit_bytes:
        audit_dest = work / ('tail-isolation-' + tail_exclusion['audit_sha256'] + '.json')
        pp._write_immutable(audit_dest, audit_bytes)
        tail_exclusion['audit_path'] = pp._safe_relative(audit_dest, root)
        report = coverage_report(segments, duration, tail_exclusion)
    recorded = copy.deepcopy(provenance)
    recorded.update(episode_id=existing_item['id'], source=copy.deepcopy(existing_item['source']),
                    quality_screening_scope=('MACHINE_CHECKED_NOT_WORD_VERIFIED' if machine_checked else 'OPERATOR_SAMPLE_SUITABILITY_ONLY_NOT_WORD_VERIFICATION'),
                    raw_asr_path=pp._safe_relative(raw_dest, root),
                    processed_at=provenance.get('processed_at') or provenance['completed_at'])
    recorded.pop('final_segment_bounded', None)
    recorded.pop('zero_duration_excluded', None)
    if zero:
        recorded['zero_duration_excluded'] = zero
    if bounded:
        recorded['final_segment_bounded'] = bounded
    if machine_checked:
        recorded['machine_quality'] = machine_quality(segments, duration)
    transcript = {'version': f'local-asr:{raw_hash[:16]}', 'origin': 'local_machine_transcription',
                  'audio_sha256': audio_hash, 'text_sha256': text_hash,
                  'source_transcript_sha256': raw_hash, 'source_model_sha256': model_hash,
                  'coverage': 'FULL_ASR_UNREVIEWED' if report['complete'] else 'INCOMPLETE',
                  'verification_status': 'MACHINE_CHECKED_NOT_WORD_VERIFIED' if machine_checked else 'UNREVIEWED', 'quality_report': report,
                  'provenance': recorded, 'segments': segments}
    if tail_exclusion:
        transcript['tail_exclusion'] = tail_exclusion
    item = copy.deepcopy(existing_item)
    item.setdefault('description_source', {'content': copy.deepcopy(existing_item['content']),
                                          'evidence': copy.deepcopy(existing_item['evidence'])})
    item.setdefault('podcast', {})['description'] = item['description_source']['content']['text']
    item['podcast']['evidence_scope'] = transcript['coverage']
    item['source']['captured_at'] = recorded['processed_at']
    item['audio'] = {'path': pp._safe_relative(audio_path, root), 'sha256': audio_hash, 'duration_ms': duration}
    item['content'] = {'text': text, 'sha256': text_hash}
    item['transcript'] = transcript
    item['evidence'] = []
    offset = 0
    for segment in segments:
        length = len(segment['text'])
        locator = {'start': offset, 'end': offset + length, 'segment_id': segment['id'],
                   'start_ms': segment['start_ms'], 'end_ms': segment['end_ms']}
        item['evidence'].append({'id': 'text-' + segment['id'], 'kind': 'text',
                                 'content_sha256': text_hash, 'locator': locator})
        if segment['start_ms'] < segment['end_ms']:
            item['evidence'].append({'id': 'audio-' + segment['id'], 'kind': 'audio',
                                     'content_sha256': audio_hash,
                                     'locator': {key: locator[key] for key in ('segment_id', 'start_ms', 'end_ms')}})
        offset += length + 1
    item['access'] = {'status': 'full' if report['complete'] else 'partial',
                      'reason': '本地 ASR 全文（未经人工校核）' if report['complete'] else '本地 ASR 覆盖不完整；不能作为全文分析'}
    item['processing'] = {'status': 'complete' if report['complete'] else 'partial', 'is_fixture': False,
                          'limitations': ['ASR_UNREVIEWED_NOT_VERIFIED_SPEECH', 'Full coverage does not establish word accuracy or factual truth.']}
    item['candidates'] = []
    item['recommendation'] = {'priority': 'CANNOT_ASSESS', 'reasons': ['New unreviewed ASR derivative'],
                              'evidence_ids': [], 'method': 'No model or user judgment is generated by transcription adoption.'}
    validate_transcript_binding(item)
    # Content addressing ensures new versions never overwrite previous transcript derivatives.
    derivative_bytes = (json.dumps(transcript, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
    derivative_path = work / ('transcript-' + pp.sha256_bytes(derivative_bytes) + '.json')
    pp._write_immutable(derivative_path, derivative_bytes)
    return item, derivative_path


def publish_revision(item, root):
    from transcript_evidence import validate_transcript_binding
    validate_transcript_binding(item)
    root = Path(root).resolve()
    provenance = item['transcript']['provenance']
    raw = root / provenance['raw_asr_path']
    pp._safe_relative(raw, root)
    if not raw.is_file() or pp.sha256_file(raw) != provenance['raw_asr_sha256']:
        raise pp.ProcessingError('Archived raw ASR is missing or has changed.')
    # Validate unchanged v1 producer protocol, including actual local audio hash.
    import importlib.util
    spec = importlib.util.spec_from_file_location('podcast_derivative_workspace_validator', SERVER_FILE)
    server = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(server)
    server.validate_item(item, root)
    material = json.dumps(item, ensure_ascii=False, sort_keys=True, indent=2).encode() + b'\n'
    path = root / 'imports/podcast' / f"{pp.validate_episode_id(item['id'])}--{pp.sha256_bytes(material)[:16]}.json"
    pp._safe_relative(path, root)
    pp._write_immutable(path, material)
    from storage.library import sync_revision
    sync_revision(root, path)
    return path


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('item', 'raw-asr', 'audio', 'model', 'provenance', 'data-root'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--quality-screened', action='store_true', help='Actual local sample screening completed; words remain UNREVIEWED.')
    parser.add_argument('--tail-review', type=Path, help='Optional immutable original-ASR suffix isolation audit; no clamping.')
    args = parser.parse_args(argv)
    try:
        # This explicit command accepts an isolated Store copy beneath the established private-data root.
        root = args.data_root.absolute()
        pp._assert_no_symlink_path(root)
        if not root.resolve().is_relative_to(pp.DEFAULT_DATA_ROOT.resolve()):
            raise pp.ProcessingError('Derivative root must remain beneath existing private-data ownership.')
        pp._safe_relative(args.item.absolute(), root)
        item, derivative = attach_transcript(json.loads(args.item.read_text()), args.raw_asr, args.audio,
                                             args.model, json.loads(args.provenance.read_text()), root,
                                             quality_screened=args.quality_screened, tail_review=args.tail_review)
        exported = publish_revision(item, root)
        print(json.dumps({'item': str(exported), 'derivative': str(derivative),
                          'coverage': item['transcript']['coverage']}, ensure_ascii=False))
        return 0
    except (ValueError, pp.ProcessingError, OSError) as error:
        print(f'error: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
