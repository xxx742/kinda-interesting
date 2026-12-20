"""Who speaks when, for an adopted machine transcript (12-07). Local, 0 Token, never a model.

A sidecar `podcast-speakers/<transcript text sha>.json` sits next to the adopted transcript and is bound to it by the transcript's text
sha and its segment count; if either differs the sidecar is ignored and the transcript shows exactly as before. The sidecar is served
read-only inside the item payload (`_speakers`); nothing here edits the transcript or its segment ids.

Pipeline for a future transcription: after a user-started job reaches ADOPTED, `start_background` runs diarization in one background
subprocess (sherpa-onnx pyannote segmentation 3.0 + 3D-Speaker CAM++ from `.tools/diar`), aligns it to the segments by maximum overlap,
folds uncertain lines, merges tiny clusters into uncertain and writes the sidecar. Any failure writes nothing. Names start null.
Then ONE model call (12-07 r3, a consequence of the user's 转录 click; ledger source `speakers:names`, not part of the 有点意思 daily cap)
reads the title, the show notes and the first ~10 minutes of speaker-labelled lines and proposes who is who. A name is kept only when it
appears verbatim in a cited transcript line (basis self_intro) or in the show notes (basis show_notes); a name given to two keys is
dropped. Any failure keeps the nulls and is recorded as `names_state` (DONE | FAILED | SKIPPED); it never blocks the job.

Importer for a finished experiment:  python podcast_speakers.py --import-aligned ALIGNED.json --item ITEM.json --root PRIVATE_DATA --names 0=A,1=B
Names for an existing sidecar:  python podcast_speakers.py --infer-names --item KEY_OR_ITEM.json --root PRIVATE_DATA [--dry-run] [--force]
Worker (runs inside the diar venv, stdlib + numpy + sherpa_onnx only):  python podcast_speakers.py --worker WAV OUT.json MODELS
"""
from paths import REPO_ROOT
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import datetime as dt
from pathlib import Path

FOLDER = 'podcast-speakers'
METHOD = 'sherpa-onnx local'
MIN_OVERLAP = 0.5      # an aligned line covered less than this by its speaker is uncertain
MIN_SHARE = 0.02       # clusters under this share of the speaking time become uncertain
WORKER_TIMEOUT = 4 * 3600
NAMES_SOURCE = 'speakers:names'   # ledger source for identifying speakers
NAMES_WINDOW_MS = 10 * 60 * 1000  # the opening of the episode, where people introduce themselves
NAMES_MAX_CHARS = 6000
NAMES_MAX_LEN = 30
_LOCK = threading.Lock()
_RUNNING = False


# ---- pure rules -------------------------------------------------------------------------------------------------------------------

def uncertain_codes(aligned):
    """One code per aligned line: the speaker key as a string, or None when speaker is None or the overlap ratio is below 0.5."""
    return [None if (x.get('speaker') is None or x.get('overlap_ratio', 0) < MIN_OVERLAP) else str(x['speaker']) for x in aligned]


def fold(codes):
    """Round-2 rule: an uncertain line takes the surrounding speaker when both neighbours agree, or at either end next to a known one.
    It stays uncertain only where the speaker really changes. Earlier folded lines count as known for later ones (same as the prototype)."""
    c = list(codes)
    for i, v in enumerate(c):
        if v is not None:
            continue
        prev = next((c[j] for j in range(i - 1, -1, -1) if c[j] is not None), None)
        nxt = next((c[j] for j in range(i + 1, len(c)) if c[j] is not None), None)
        if prev == nxt or prev is None or nxt is None:
            c[i] = prev if prev is not None else nxt
    return c


def shares(rows, codes):
    """Share of speaking time (by segment duration) per key among lines that have a speaker."""
    t = {}
    for r, k in zip(rows, codes):
        if k is not None:
            t[k] = t.get(k, 0) + max(0, r['end_ms'] - r['start_ms'])
    total = sum(t.values()) or 1
    return {k: v / total for k, v in t.items()}


def build(rows, codes, transcript_sha, names=None, name_basis='self_intro', created_at=None):
    """The sidecar document. `rows` are transcript segments (id,start_ms,end_ms); `codes` the raw per-line codes (None = uncertain).
    Clusters under 2% are made uncertain first, then the fold runs, so a sliver cluster never shows as a speaker."""
    names = names or {}
    sh = shares(rows, codes)
    small = {k for k, v in sh.items() if v < MIN_SHARE}
    codes = fold([None if k in small else k for k in codes])
    sh = shares(rows, codes)
    keys = sorted(sh, key=lambda k: -sh[k])
    speakers = [{'key': k, 'name': names.get(k) or None, 'name_basis': name_basis if names.get(k) else None, 'share': round(sh[k], 3)} for k in keys]
    return {'schema': 'podcast-speakers-v1', 'transcript_sha': transcript_sha, 'segment_count': len(rows), 'method': METHOD,
            'speakers': speakers, 'segments': {r['id']: k for r, k in zip(rows, codes)},
            'created_at': created_at or dt.datetime.now(dt.timezone.utc).isoformat()}


def align(rows, diar):
    """Per transcript line: the diarization speaker with the largest overlap and that overlap as a share of the line."""
    out = []
    for r in rows:
        a, b = r['start_ms'] / 1000, r['end_ms'] / 1000
        ov = {}
        for s in diar:
            if s['e'] < a:
                continue
            if s['s'] > b:
                break
            o = min(b, s['e']) - max(a, s['s'])
            if o > 0:
                ov[s['spk']] = ov.get(s['spk'], 0) + o
        dur = max(b - a, 1e-6)
        if ov:
            sp = max(ov, key=ov.get)
            out.append({'speaker': sp, 'overlap_ratio': round(ov[sp] / dur, 3)})
        else:
            out.append({'speaker': None, 'overlap_ratio': 0})
    return out


# ---- sidecar binding and serving ----------------------------------------------------------------------------------------------------

def sidecar_path(root, transcript_sha):
    return Path(root) / FOLDER / (transcript_sha + '.json')


def load(root, item):
    """The speakers payload for an item, or None. Ignored (None) unless the sidecar is bound to this exact transcript: same text sha,
    same segment count, and one entry for every segment id. Returns {method, speakers, codes} with `codes` aligned to transcript order."""
    t = (item or {}).get('transcript') or {}
    segs, sha = t.get('segments') or [], t.get('text_sha256')
    if not segs or not isinstance(sha, str) or len(sha) != 64 or any(c not in '0123456789abcdef' for c in sha):
        return None
    try:
        doc = json.loads(sidecar_path(root, sha).read_text())
    except (OSError, ValueError):
        return None
    try:
        if doc.get('transcript_sha') != sha or doc.get('segment_count') != len(segs) or doc.get('method') != METHOD:
            return None
        m = doc['segments']
        speakers = doc['speakers']
        keys = {s['key'] for s in speakers}
        if not isinstance(m, dict) or len(m) != len(segs) or any(s['id'] not in m for s in segs):
            return None
        codes = [m[s['id']] for s in segs]
        if any(c is not None and c not in keys for c in codes):
            return None
        return {'method': doc['method'],
                'speakers': [{'key': s['key'], 'name': s.get('name') or None, 'name_basis': s.get('name_basis') if s.get('name') else None, 'share': s['share']} for s in speakers],
                'codes': codes}
    except (KeyError, TypeError, AttributeError):
        return None


def write(root, doc):
    path = sidecar_path(root, doc['transcript_sha'])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
    os.replace(tmp, path)
    return path


# ---- speaker names (one model call after diarization) ------------------------------------------------------------------------------------

NAMES_PROMPT = """下面是一期播客的标题、发布方的节目简介，以及节目开头约 10 分钟里按说话人分好的转录行。每行格式：行编号 [说话人代号] 文字。说话人代号只是本机区分出的 {keys}，不是名字。

请为每个说话人代号判断：这个人在节目里被介绍的名字，或他自己介绍的名字（也可以是节目简介里明确写到、并能和这个人对上的名字）。
规则：
- 名字必须逐字出现在你引用的转录行里，或逐字出现在节目简介里；不要推测、不要用别名、不要补全。
- 引用 evidence：写出支持这个名字的转录行编号（可多条）；名字只来自节目简介时 evidence 可为空数组。
- 节目里没有说清楚的说话人，name 写 null。
- 同一个名字不要给两个代号。

标题：{title}

节目简介：
{notes}

转录行：
{lines}
"""
NAMES_SCHEMA = {'type': 'object', 'additionalProperties': False, 'required': ['speakers'], 'properties': {'speakers': {'type': 'array', 'items': {
    'type': 'object', 'additionalProperties': False, 'required': ['key', 'name', 'evidence'], 'properties': {
        'key': {'type': 'string'}, 'name': {'type': ['string', 'null']}, 'evidence': {'type': 'array', 'items': {'type': 'string'}}}}}}}


def show_notes(item):
    return ((item.get('description_source') or {}).get('content') or {}).get('text') or (item.get('podcast') or {}).get('description') or ''


def opening_lines(item, codes):
    """[(segment id, key, text)] for the first ~10 minutes, speaker-known lines only, stopped at the character cap (counted on the rendered lines)."""
    out, used = [], 0
    for seg, key in zip(item['transcript']['segments'], codes):
        if seg['start_ms'] >= NAMES_WINDOW_MS:
            break
        if key is None:
            continue
        line = '%s [%s] %s' % (seg['id'], key, seg['text'])
        if used + len(line) + 1 > NAMES_MAX_CHARS:
            break
        out.append((seg['id'], key, seg['text']))
        used += len(line) + 1
    return out


def names_prompt(item, keys, lines):
    return NAMES_PROMPT.format(keys='、'.join(keys), title=item.get('title') or '', notes=show_notes(item).strip() or '（没有）',
                               lines='\n'.join('%s [%s] %s' % l for l in lines))


def validate_names(out, keys, lines, notes):
    """{key: (name, basis)} for names that pass: known key, a plain string, verbatim in a cited line the model was shown
    (basis self_intro) or in the show notes (basis show_notes), and given to exactly one key. Everything else stays null."""
    shown = {i: t for i, _, t in lines}
    found = {}
    for row in (out or {}).get('speakers') or []:
        try:
            key, name = row['key'], row['name']
            cited = [shown[e] for e in row.get('evidence') or [] if e in shown]
        except (KeyError, TypeError):
            continue
        if key not in keys or key in found or not isinstance(name, str):
            continue
        name = name.strip()
        if not name or len(name) > NAMES_MAX_LEN:
            continue
        if any(name in t for t in cited):
            found[key] = (name, 'self_intro')
        elif name in notes:
            found[key] = (name, 'show_notes')
    count = {}
    for name, _ in found.values():
        count[name] = count.get(name, 0) + 1
    return {k: v for k, v in found.items() if count[v[0]] == 1}


def infer_names(root, item, call=None, dry_run=False, force=False):
    """One model call that fills null names in this transcript's sidecar. Never raises. Returns {state, ...}; with dry_run nothing is
    called or written and the payload size is reported. Names already set (importer or a person) are kept unless force."""
    try:
        sp = load(root, item)
        if sp is None:
            return {'state': 'SKIPPED', 'why': 'no sidecar bound to this transcript'}
        keys = [s['key'] for s in sp['speakers'] if force or not s['name']]
        lines = opening_lines(item, sp['codes'])
        if not keys or not lines:
            result = {'state': 'SKIPPED', 'why': 'every speaker is named' if not keys else 'no speaker-labelled lines in the opening'}
            if dry_run:
                return result
        else:
            prompt = names_prompt(item, keys, lines)
            if dry_run:
                return {'state': 'DRY_RUN', 'lines': len(lines), 'speakers': len(keys), 'prompt_chars': len(prompt)}
            result = None
    except Exception as ex:
        return {'state': 'SKIPPED', 'why': str(ex)[:200]}
    names, state = {}, None
    if result is None:
        try:
            if call is None:
                import youdianyisi_store as st
                call = st.default_call
            out, _model = call(Path(root), NAMES_SOURCE, 'names', prompt, NAMES_SCHEMA)
            names, state = validate_names(out, set(keys), lines, show_notes(item)), 'DONE'
        except Exception as ex:
            state, result = 'FAILED', {'state': 'FAILED', 'why': str(ex)[:200]}
    else:
        state = result['state']
    try:
        path = sidecar_path(root, item['transcript']['text_sha256'])
        doc = json.loads(path.read_text())
        for s in doc['speakers']:
            if s['key'] in names:
                s['name'], s['name_basis'] = names[s['key']]
        doc['names_state'] = state
        write(root, doc)
    except Exception as ex:
        return {'state': 'FAILED', 'why': 'sidecar not updated: ' + str(ex)[:150]}
    return result or {'state': 'DONE', 'named': {k: v[0] for k, v in names.items()}}


# ---- importer for a finished experiment --------------------------------------------------------------------------------------------------

def import_aligned(root, item, aligned, names=None):
    """Build and write the sidecar from an aligned diarization (list of {id,start_ms,end_ms,speaker,overlap_ratio}) for this item's transcript."""
    t = item['transcript']
    segs = t['segments']
    if len(aligned) != len(segs) or any(a['id'] != s['id'] for a, s in zip(aligned, segs)):
        raise ValueError('aligned diarization does not match this transcript\'s segments')
    doc = build(segs, uncertain_codes(aligned), t['text_sha256'], names)
    return write(root, doc), doc


# ---- background diarization after ADOPTED -----------------------------------------------------------------------------------------------

def tools(root_dir=REPO_ROOT):
    py = Path(root_dir) / '.tools/diar/venv/bin/python'
    models = Path(root_dir) / '.tools/diar/models'
    ok = py.is_file() and (models / '3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx').is_file() and (models / 'sherpa-onnx-pyannote-segmentation-3-0/model.onnx').is_file()
    return (py, models) if ok else None


def _diarize(root, audio, transcript):  # returns the sidecar path or None
    kit = tools()
    if not kit or not Path(audio).is_file():
        return None
    py, models = kit
    segs = transcript['segments']
    with tempfile.TemporaryDirectory(prefix='pi-diar-') as tmp:
        wav, out = Path(tmp) / 'a.wav', Path(tmp) / 'diar.json'
        subprocess.run(['afconvert', '-f', 'WAVE', '-d', 'LEI16@16000', '-c', '1', str(audio), str(wav)], check=True, timeout=1800, capture_output=True)
        subprocess.run([str(py), str(Path(__file__).resolve()), '--worker', str(wav), str(out), str(models)], check=True, timeout=WORKER_TIMEOUT, capture_output=True)
        diar = json.loads(out.read_text())['segments']
    al = align(segs, diar)
    return write(root, build(segs, uncertain_codes(al), transcript['text_sha256']))


def _run(root, audio, transcript, item=None, call=None, on_done=None):
    global _RUNNING
    try:
        if _diarize(root, audio, transcript) and item is not None:
            infer_names(root, item, call=call)  # never raises; failure keeps the nulls
    except Exception:
        pass  # nothing written: the transcript shows as before
    finally:
        with _LOCK:
            _RUNNING = False
        if on_done is not None:
            try:
                on_done()
            except Exception:
                pass


def start_background(root, audio, transcript, wait=False, item=None, call=None, on_done=None):
    """After a user-started transcription is ADOPTED. Never blocks the job, never raises, never runs two diarizations at once, never
    redoes a transcript that already has a sidecar. `item` (the published episode: title, show notes, transcript) turns on the one names call
    after diarization succeeds. Returns True when a run was started."""
    global _RUNNING
    try:
        sha = transcript.get('text_sha256')
        if not sha or sidecar_path(root, sha).is_file() or not tools():
            return False
        with _LOCK:
            if _RUNNING:
                return False
            _RUNNING = True
        th = threading.Thread(target=_run, args=(Path(root), Path(audio), transcript, item, call, on_done), daemon=True, name='diar-' + sha[:8])
        th.start()
        if wait:
            th.join()
        return True
    except Exception:
        with _LOCK:
            _RUNNING = False
        return False


# ---- worker and CLI ------------------------------------------------------------------------------------------------------------------------

def _worker(wav, out, models):
    import wave
    import numpy as np
    import sherpa_onnx
    w = wave.open(wav)
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=models + '/sherpa-onnx-pyannote-segmentation-3-0/model.onnx'), num_threads=4),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=models + '/3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx', num_threads=4),
        clustering=sherpa_onnx.FastClusteringConfig(threshold=0.8), min_duration_on=0.3, min_duration_off=0.5)
    r = sherpa_onnx.OfflineSpeakerDiarization(cfg).process(x).sort_by_start_time()
    Path(out).write_text(json.dumps({'segments': [{'s': round(s.start, 3), 'e': round(s.end, 3), 'spk': s.speaker} for s in r]}))


def main(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('--worker', nargs=3, metavar=('WAV', 'OUT', 'MODELS'))
    ap.add_argument('--import-aligned')
    ap.add_argument('--item')
    ap.add_argument('--root')
    ap.add_argument('--names', default='')
    ap.add_argument('--infer-names', action='store_true')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--force', action='store_true')
    a = ap.parse_args(argv)
    if a.worker:
        return _worker(*a.worker)
    if a.infer_names:
        if Path(a.item).is_file():
            item = json.loads(Path(a.item).read_text())
        else:
            import youdianyisi_store as st
            item = st.load_item(a.root, a.item)
        print(json.dumps(infer_names(a.root, item, dry_run=a.dry_run, force=a.force), ensure_ascii=False))
        return
    if a.import_aligned:
        names = dict(p.split('=', 1) for p in a.names.split(',') if '=' in p)
        path, doc = import_aligned(a.root, json.loads(Path(a.item).read_text()), json.loads(Path(a.import_aligned).read_text()), names)
        print(path, [(s['key'], s['name'], s['share']) for s in doc['speakers']], 'uncertain', sum(v is None for v in doc['segments'].values()))
        return
    ap.error('nothing to do')


if __name__ == '__main__':
    main(sys.argv[1:])
