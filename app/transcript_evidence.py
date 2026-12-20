"""Derived transcript integrity, distinct from speech accuracy or factual validity.

Only the v0.6 provenance contract can open full-transcript analysis. A duration
span alone cannot establish coverage: gaps, repeated text and empty/invalid
segments fail closed. This is a conservative structural gate, not ASR scoring.
"""
import hashlib
import math
import re
import json


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def transcript_identity(item):
    t = (item.get('transcript') or {})
    if t.get('coverage') not in ('FULL_ASR_UNREVIEWED', 'INCOMPLETE'):
        return None
    return sha(json.dumps(t, sort_keys=True, ensure_ascii=False))


def description_evidence(text, lines=False):
    """Paragraph evidence over show-notes text: one 'text' unit per non-empty \\n\\n block, offsets into text itself.

    lines=True splits single-newline notes (a page's notes, unlike publisher RSS, have no blank lines): one block for the
    whole page made a model cite paragraphs it could see but that did not exist. RSS ids stay as they were."""
    h = sha(text)
    sep = '\n' if lines and '\n\n' not in text else '\n\n'
    out = []
    offset = 0
    for i, para in enumerate(text.split(sep)):
        if para.strip():
            out.append({'id': f'p{i:04}', 'kind': 'text', 'content_sha256': h, 'locator': {'start': offset, 'end': offset + len(para)}})
        offset += len(para) + len(sep)
    return out


def quick_source(item):
    """Quick remains description-only; the immutable original description survives ASR."""
    d = item.get('description_source')
    if item.get('kind') == 'episode' and d:
        evidence = d['evidence']
        text = d['content'].get('text') or ''
        # Manually imported shows stored notes without evidence; derive it on read, never from the transcript. One block,
        # as first derived: the Quick input identity includes these ids, so re-splitting would orphan existing Quicks.
        if not evidence and text.strip():
            evidence = description_evidence(text)
        return {**item, 'content': d['content'], 'evidence': evidence}
    return item


# whisper.cpp decodes in 30 s windows; its final segment may end at the window edge, past the decoded PCM.
WHISPER_WINDOW_MS = 30000


def bound_final_segment(segments, duration_ms):
    """Bound only the last segment's end to the measured duration when whisper.cpp padded the final window.

    Returns (segments, record). The record must travel with the transcript; every other
    out-of-range timestamp is left unchanged for coverage_report to reject.
    """
    if not segments or type(duration_ms) is not int or duration_ms <= 0:
        return segments, None
    last = segments[-1]
    a, b = last.get('start_ms'), last.get('end_ms')
    if type(a) is not int or type(b) is not int or not a < duration_ms < b <= duration_ms + WHISPER_WINDOW_MS:
        return segments, None
    if any(type(s.get('end_ms')) is not int or s['end_ms'] > duration_ms for s in segments[:-1]):
        return segments, None
    record = {'rule': 'whisper-final-window-v1', 'segment_id': last.get('id'), 'raw_end_ms': b, 'bounded_end_ms': duration_ms}
    return segments[:-1] + [{**last, 'end_ms': duration_ms}], record


# whisper.cpp occasionally emits a word with start == end; a few of these do not make a transcript incomplete.
ZERO_DURATION_MAX = 5
ZERO_DURATION_MAX_RATIO = .005


def exclude_zero_duration(segments):
    """Leave out zero-length segments (start == end) when they are rare; keep each one's words in the record.

    Returns (segments, record). Ids keep their raw positions, so the record names exactly what is
    missing. Above the limit nothing is excluded and coverage_report rejects the transcript.
    """
    zero = [s for s in segments if type(s.get('start_ms')) is int and s.get('start_ms') == s.get('end_ms')]
    if not zero or len(zero) > ZERO_DURATION_MAX or len(zero) > len(segments) * ZERO_DURATION_MAX_RATIO:
        return segments, None
    record = {'rule': 'whisper-zero-duration-v1',
              'excluded': [{'segment_id': s.get('id'), 'at_ms': s['start_ms'], 'text': s.get('text')} for s in zero]}
    return [s for s in segments if s not in zero], record


def coverage_report(segments, duration_ms, tail_exclusion=None):
    issues = []
    duration_ok = type(duration_ms) is int and duration_ms > 0
    if not duration_ok:
        issues.append('unknown audio duration')
    previous = 0
    covered = 0
    max_gap = 0
    texts = []
    ids = set()
    for s in segments:
        a, b = s.get('start_ms'), s.get('end_ms')
        text = s.get('text')
        if (not isinstance(s.get('id'), str) or s['id'] in ids or
                type(a) is not int or type(b) is not int or
                not 0 <= a < b or (duration_ok and b > duration_ms)):
            issues.append('invalid segment identity or timestamp')
            continue
        ids.add(s['id'])
        if a < previous:
            issues.append('overlapping or out-of-order segments')
        max_gap = max(max_gap, a - previous)
        covered += max(0, b - max(a, previous))
        previous = max(previous, b)
        if not isinstance(text, str) or not text.strip():
            issues.append('empty segment text')
        else:
            texts.append(text.strip())
    first = segments[0].get('start_ms', 0) if segments else 0
    if duration_ok:
        max_gap = max(max_gap, duration_ms - previous)
    ratio = covered / duration_ms if duration_ok else 0
    if not segments:
        issues.append('no segments')
    tail_supported = bool(tail_exclusion and duration_ok and
                          tail_exclusion.get('start_ms') == previous and
                          tail_exclusion.get('end_ms') == duration_ms and
                          0 < duration_ms - previous <= 30000 and
                          tail_exclusion.get('status') == 'MACHINE_CROSSCHECK_PENDING_HUMAN' and
                          tail_exclusion.get('excluded_segment_ids') and
                          re.fullmatch('[a-f0-9]{64}', str(tail_exclusion.get('audit_sha256', ''))))
    if tail_exclusion and not tail_supported:
        issues.append('invalid tail isolation record')
    if not duration_ok or first > 15000 or (previous < duration_ms - 15000 and not tail_supported):
        issues.append('audio beginning or end missing')
    if ratio < .90 or max_gap > 30000:
        issues.append('incomplete timing coverage')
    # Catch gross silence hallucination loops; lexical correctness still needs listening.
    if len(texts) >= 10 and len(set(texts)) / len(texts) < .35:
        issues.append('excessive repeated segments')
    issues = list(dict.fromkeys(issues))
    result = {'complete': not issues, 'status': 'incomplete' if issues else 'complete',
            'duration_ms': duration_ms, 'first_ms': first, 'last_ms': previous,
            'covered_ms': covered, 'coverage_ratio': ratio,
            'max_gap_ms': max_gap, 'issues': issues}
    if tail_exclusion:
        result['isolated_tail'] = tail_exclusion
    return result


def validate_transcript_binding(item):
    t, audio = (item.get('transcript') or {}), (item.get('audio') or {})
    if t.get('coverage') not in ('FULL_ASR_UNREVIEWED', 'INCOMPLETE'):
        raise ValueError('Transcript lacks v0.6 provenance/coverage contract')
    if not audio or t.get('audio_sha256') != audio.get('sha256'):
        raise ValueError('Transcript audio identity mismatch')
    segs = t.get('segments', [])
    text = '\n'.join(s['text'] for s in segs)
    if text != item['content']['text'] or sha(text) != item['content']['sha256'] or sha(text) != t.get('text_sha256'):
        raise ValueError('Transcript text identity mismatch')
    p = t.get('provenance', {})
    for name in ('raw_asr_sha256', 'model_sha256'):
        if not re.fullmatch('[a-f0-9]{64}', str(p.get(name, ''))):
            raise ValueError('Missing transcript provenance hash: ' + name)
    if p.get('audio_sha256') != audio['sha256']:
        raise ValueError('ASR provenance audio mismatch')
    for name in ('tool_version', 'processed_at', 'raw_asr_path', 'model_name'):
        if not isinstance(p.get(name), str) or not p[name].strip():
            raise ValueError('Missing transcript provenance: ' + name)
    seconds = p.get('processing_seconds')
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError('Invalid ASR processing duration')
    report = coverage_report(segs, audio.get('duration_ms'), t.get('tail_exclusion'))
    if t.get('quality_report') != report:
        raise ValueError('Transcript coverage report mismatch')
    if t['coverage'] == 'FULL_ASR_UNREVIEWED' and not report['complete']:
        raise ValueError('Incomplete transcript cannot open full analysis')
    ev = {e['id']: e for e in item['evidence']}
    by_segment = {}
    for e in ev.values():
        if e['kind'] == 'text':
            by_segment.setdefault(e['locator'].get('segment_id'), []).append(e)
    offset = 0
    for s in segs:
        matches = by_segment.get(s['id'], [])
        if len(matches) != 1:
            raise ValueError('Transcript segment needs exactly one text binding')
        e = matches[0]
        expected = {'start': offset, 'end': offset + len(s['text']), 'segment_id': s['id'],
                    'start_ms': s['start_ms'], 'end_ms': s['end_ms']}
        if e['locator'] != expected or e['content_sha256'] != item['content']['sha256']:
            raise ValueError('Transcript segment text/time binding mismatch')
        offset += len(s['text']) + 1
    if len([e for e in item['evidence'] if e['kind'] == 'text']) != len(segs):
        raise ValueError('Unbound transcript text evidence')
    return report


def has_full_transcript(item):
    try:
        return (item.get('transcript') or {}).get('coverage') == 'FULL_ASR_UNREVIEWED' and validate_transcript_binding(item)['complete']
    except (KeyError, TypeError, ValueError):
        return False


def validate_raw_binding(item, raw):
    """Prove published words/times are an unchanged prefix of the archived ASR."""
    t = item['transcript']
    rows = raw.get('transcription', [])
    expected = [{'id': f'seg-{n:05d}', 'start_ms': r['offsets']['from'],
                 'end_ms': r['offsets']['to'], 'text': r['text'].strip()}
                for n, r in enumerate(rows, 1)]
    expected, zero = exclude_zero_duration(expected)
    if (t.get('provenance') or {}).get('zero_duration_excluded') != zero:
        raise ValueError('Zero-duration exclusion is not declared exactly')
    expected, bounded = bound_final_segment(expected, (item.get('audio') or {}).get('duration_ms'))
    if (t.get('provenance') or {}).get('final_segment_bounded') != bounded:
        raise ValueError('Final segment bound is not declared exactly')
    tail = t.get('tail_exclusion')
    if tail:
        ids = tail['excluded_segment_ids']
        if not ids or [s['id'] for s in expected[-len(ids):]] != ids:
            raise ValueError('Raw tail exclusion is not the exact suffix')
        expected = expected[:-len(ids)]
    if expected != t['segments']:
        raise ValueError('Published transcript differs from archived ASR segments')


def analysis_evidence(item):
    if (item.get('transcript') or {}).get('coverage') in ('FULL_ASR_UNREVIEWED', 'INCOMPLETE'):
        validate_transcript_binding(item)
    return [e for e in item['evidence'] if e['kind'] == 'text']


def select_revision(versions):
    """Keep an adopted revision visible under a metadata-only update of the same audio.

    Return an existing immutable snapshot, never graft words onto newer media.
    Unknown/changed enclosures fail closed. Saved snapshots are independent.
    """
    rank = lambda v: (v['source']['captured_at'], v['_revision'])
    latest = max(versions, key=rank)
    if latest.get('kind') != 'episode' or latest.get('transcript'):
        return latest
    url = (latest.get('podcast') or {}).get('audio_url')
    if not url:
        return latest
    candidates = [v for v in versions if has_full_transcript(v)
                  and (v.get('podcast') or {}).get('audio_url') == url
                  and (not latest.get('audio') or latest['audio']['sha256'] == v['audio']['sha256'])]
    return max(candidates, key=rank) if candidates else latest


def machine_quality(segments, duration_ms):
    """Structural suitability only; lexical accuracy and speaker identity stay UNKNOWN."""
    report = coverage_report(segments, duration_ms)
    repeated_run = 0
    previous = None
    for segment in segments:
        text = segment.get('text', '').strip()
        repeated_run = repeated_run + 1 if text == previous else 1
        previous = text
        if repeated_run >= 8:
            report['issues'] = list(dict.fromkeys(report['issues'] + ['consecutive repetition anomaly']))
    report['complete'] = not report['issues']
    report['status'] = 'complete' if report['complete'] else 'incomplete'
    return {'policy': 'podcast-machine-check-v1', 'status': 'PASS' if report['complete'] else 'DRAFT',
            'scope': 'MACHINE_CHECKED_NOT_WORD_VERIFIED', 'coverage': report,
            'word_accuracy': 'UNKNOWN', 'speaker_attribution': 'UNKNOWN', 'human_listening': 'NOT_PERFORMED'}
