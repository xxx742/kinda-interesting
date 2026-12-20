"""Explicit single-episode local ASR, recoverable artifacts and immutable adoption.

No batch, model download, provider call, automatic retry or backend substitution.
"""
from paths import PODCAST_ROOT
import copy
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from candidate_clicks import save, now, public
sys.path.insert(0, str(PODCAST_ROOT))
import podcast_processing as pp
import podcast_derivative as pd
import podcast_speakers
from transcript_evidence import has_full_transcript, machine_quality, bound_final_segment, exclude_zero_duration
_LOCK = threading.RLock()
_ACTIVE = set()
MODEL_SHA = '394221709cd5ad1f40c46e6031ca61bce88931e6e088c188294c6d5a55ffa7e2'
# Manual, single-episode ASR budget. Measured local runs take ~0.09-0.15x real time (4-9.5 min of compute for 40-65 min
# episodes), so a 240-minute episode needs roughly 22-36 minutes: the ASR timeout is 60 minutes to keep that margin.
# 12-06 (user): raised from 150 min / 250 MB / 30 min so long interviews (e.g. 2:34) are transcribed rather than refused.
LIMITS = {'max_audio_bytes': 500 * 1024 * 1024, 'max_duration_ms': 240 * 60 * 1000,
          'min_free_bytes': 2 * 1024**3, 'asr_timeout_seconds': 3600, 'max_full_asr_attempts': 1}


def folder(root):
    p = Path(root) / 'workspace/podcast-processing'
    p.mkdir(parents=True, exist_ok=True)
    return p


def read(root, id):
    if len(id) != 64 or any(c not in '0123456789abcdef' for c in id):
        raise ValueError('Invalid processing identity')
    v = json.loads((folder(root) / (id + '.json')).read_text())
    with _LOCK:
        active = id in _ACTIVE
    if v['status'] == 'RUNNING' and not active:
        v = {**v, 'status': 'INTERRUPTED', 'phase': '处理曾中断；可显式继续，优先复用音频和原稿；未自动重启。'}
    return v


def statuses(root):
    return [public(read(root, p.stem)) for p in folder(root).glob('*.json')]


def config():
    model = PODCAST_ROOT / '.tools/models/ggml-large-v3-turbo-q5_0.bin'
    return model, {'engine': 'whisper.cpp', 'model': model.name, 'model_sha256': MODEL_SHA,
                   'language': 'zh', 'gpu': True, 'params': '16k mono; default decoder; full audio; no LLM',
                   'whisper_version': pp._tool_version(pp._resolve_tool('whisper-cli', 'whisper')),
                   'ffmpeg_version': pp._tool_version(pp._resolve_tool('ffmpeg', 'ffmpeg'))}


TOOLS_MISSING = '本机还没装好转录需要的{}，所以不能转录这一集。安装方法见安装指南「可选工具」一节，装好后再点转录'


def missing_tools(model=None):
    """What local transcription still lacks, in user words (12-19). Checked before any download."""
    model = model or config()[0]
    out = [label for exe, name, label in (('whisper-cli', 'whisper', 'whisper.cpp'), ('ffmpeg', 'ffmpeg', 'ffmpeg'))
           if not (shutil.which(r := pp._resolve_tool(exe, name)) or Path(r).is_file())]
    if not model.is_file():
        out.append('转录模型文件')
    return out


def _artifact(root, relative, sha):
    path = Path(root) / relative
    pp._safe_relative(path, Path(root))
    if not path.is_file() or pp.sha256_file(path) != sha:
        raise ValueError('阶段产物不存在或 SHA 不匹配：' + relative)
    return path


def measure_audio(audio):
    exe = pp._resolve_tool('ffmpeg', 'ffmpeg')
    result = subprocess.run([exe, '-nostdin', '-i', str(audio), '-f', 'null', '-'],
                            capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise ValueError('音频不能完整解码：' + result.stderr[-400:])
    match = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', result.stderr)
    if not match:
        raise ValueError('无法测量完整音频时长；未启动 ASR')
    # Full decoder succeeds; the converted PCM sample count is recorded again by ASR.
    return round((int(match[1]) * 3600 + int(match[2]) * 60 + float(match[3])) * 1000)


def _publisher_draft(item, workdir, root):
    """Preserve the existing publisher path; never mislabel it local-ASR qualified."""
    p = item.get('podcast') or {}
    official = None
    token = os.environ.get('XIAOYUZHOU_ACCESS_TOKEN')
    if item['source']['system'] == 'Xiaoyuzhou' and token:
        try:
            official = pp.fetch_official_transcript(item['source']['record_id'], item['source']['url'], token)
        except pp.ProcessingError:
            return None
    elif p.get('transcript_url'):
        from urllib.parse import urlsplit
        url = p['transcript_url']; u = urlsplit(url)
        if u.scheme != 'https' or not u.hostname:
            raise ValueError('Invalid captured transcript URL')
        _, _, raw, _ = pp._request(url, limit=pp.MAX_PAGE_BYTES, allow_hosts={u.hostname})
        decoded = raw.decode('utf-8-sig'); segments = []
        if 'json' in p.get('transcript_type', ''):
            doc = json.loads(decoded)
            segments = pp.parse_whisper_json(doc) if isinstance(doc, dict) else []
        elif '-->' in decoded:
            for block in re.split(r'\n\s*\n', decoded):
                lines = block.strip().splitlines()
                n = next((n for n, v in enumerate(lines) if '-->' in v), None)
                if n is None: continue
                a, b = lines[n].split('-->', 1); text = '\n'.join(lines[n+1:]).strip()
                if text:
                    segments.append({'id': f'publisher-{len(segments)+1:05d}',
                                     'start_ms': pp._timestamp_ms(a.strip()),
                                     'end_ms': pp._timestamp_ms(b.strip().split()[0]), 'text': text})
        official = (segments, raw, 'publisher-transcript')
    if official:
        segments, raw, version = official
        dest = workdir / ('publisher-transcript-' + hashlib.sha256(raw).hexdigest() + '.json')
        pp._write_immutable(dest, raw)
        return {'status': 'DRAFT_READY', 'phase': '发布方原稿已保留；尚未通过来源及质量绑定，不能用于全文 Deep。',
                'transcript_artifact': str(dest.relative_to(root)), 'segments': len(segments),
                'preview_segments': segments[:30], 'transcript_source': version}


def _recover_asr(root, workdir, job, params):
    """Recover completed ASR if the process died between artifact and job commit."""
    for path in sorted(workdir.glob('asr-provenance-*.json')):
        provenance = json.loads(path.read_text())
        if (provenance.get('audio_sha256') == job['audio']['sha256']
                and provenance.get('model_sha256') == params['model_sha256']
                and provenance.get('language') == params['language']
                and provenance.get('gpu_requested') == params['gpu']
                and provenance.get('tool_version') == params['whisper_version']
                and provenance.get('ffmpeg_version') == params['ffmpeg_version']):
            raw = workdir / provenance['raw_asr_filename']
            _artifact(root, str(raw.relative_to(root)), provenance['raw_asr_sha256'])
            job.update(provenance=provenance, transcript_artifact=str(raw.relative_to(root)), asr_reused=True)
            return


def _maybe_clean_audio(root):
    try:
        import storage_cleanup
        if storage_cleanup.storage_rules(root).get('auto_clean_podcast_audio', True):
            return storage_cleanup.clean_podcast_audio(root)
    except Exception:
        pass
    return None


def start(root, item, *, retry=False, current_item=None, limits=None):
    if item.get('kind') != 'episode' or item.get('processing', {}).get('is_fixture'):
        raise ValueError('Only a real podcast episode can be transcribed')
    if has_full_transcript(item):
        return {'status': 'EXISTING', 'phase': '已有来源绑定的可用转录；未重新下载或转录。',
                'segments': len(item['transcript']['segments']), 'llm_tokens': 0,
                'provenance': item['transcript'].get('provenance')}
    root = Path(root).resolve()
    item = copy.deepcopy(item)
    model, params = config()
    budget = {**LIMITS, **(limits or {})}
    audio_ref = (item.get('podcast') or {}).get('audio_url') or (item.get('audio') or {}).get('sha256')
    id = hashlib.sha256(json.dumps([item['_key'], audio_ref, params], sort_keys=True).encode()).hexdigest()
    path = folder(root) / (id + '.json')
    with _LOCK:
        old = read(root, id) if path.exists() else None
        if old and old['status'] == 'RUNNING': return public(old)
        if old and not retry: return public(old)
        if _ACTIVE:
            return {'status': 'BUSY', 'phase': '本机已有转录任务运行；请完成后再提交，未排队或启动第二次 ASR。'}
        if old:
            history = folder(root) / (id + '.attempts')
            history.mkdir(exist_ok=True)
            pp._write_immutable(history / (str(old.get('attempt', 1)) + '.json'), json.dumps(old, sort_keys=True, ensure_ascii=False).encode())
        job = {**(old or {}), 'id': id, 'item': item['_key'], 'source_revision': item['_revision'],
               'source': item['source'], 'audio_url': audio_ref, 'status': 'RUNNING', 'phase': '检查已有来源与阶段产物',
               'attempt': (old or {}).get('attempt', 0) + 1, 'started_at': now(), 'llm_tokens': 0,
               'llm_cost_usd': 0, 'params': params, 'limits': budget,
               'compute_cost': '本机计算；没有 LLM 调用'}
        job.pop('finished_at', None)
        save(path, job); _ACTIVE.add(id)

    def stage(message, **fields):
        job.update(phase=message, **fields)
        save(path, job)

    def work():
        clean_after = False
        try:
            workdir = root / 'podcast-work' / pp.validate_episode_id(item['id'])
            pp._safe_relative(workdir, root); workdir.mkdir(parents=True, exist_ok=True)
            missing = missing_tools(model)
            if missing:
                raise ValueError(TOOLS_MISSING.format('、'.join(missing)))
            if pp.sha256_file(model) != params['model_sha256']:
                raise ValueError('转录模型文件和安装指南指定的版本不一致，请按安装指南重新放置；未下载或替换')
            if not job.get('audio') and not job.get('provenance'):
                official = _publisher_draft(item, workdir, root)
                if official:
                    job.update(official); return
            if shutil.disk_usage(root).free < budget['min_free_bytes']:
                raise ValueError('可用磁盘不足 2 GiB；未开始新下载或 ASR。')
            if job.get('audio'):
                audio = _artifact(root, job['audio']['path'], job['audio']['sha256'])
                job['download_reused'] = True
            elif item.get('audio'):
                job['audio'] = item['audio']
                audio = _artifact(root, job['audio']['path'], job['audio']['sha256'])
                job['download_reused'] = True
            else:
                if not audio_ref: raise ValueError('没有真实音频地址；不能转录。')
                stage('正在下载本集音频；已有 partial 将安全续传')
                audio, ah, mime = pp.download_audio(audio_ref, root, item['id'], limit=budget['max_audio_bytes'])
                job['audio'] = {'path': str(audio.relative_to(root)), 'sha256': ah}
                stage('音频已保留，检查解码与时长', downloaded_bytes=audio.stat().st_size, mime=mime)
            if audio.stat().st_size > budget['max_audio_bytes']:
                raise ValueError('音频超过 250 MiB 预算；未启动 ASR。')
            if not job['audio'].get('duration_ms') or not job.get('decoded'):
                duration = measure_audio(audio)
                job['audio']['duration_ms'] = duration
                stage('真实音频解码通过', decoded=True, downloaded_bytes=audio.stat().st_size)
            duration = job['audio']['duration_ms']
            if not 0 < duration <= budget['max_duration_ms']:
                raise ValueError(f"音频实测时长超过 {budget['max_duration_ms'] // 60000} 分钟或无效；未启动 ASR。")
            if not job.get('provenance'):
                _recover_asr(root, workdir, job, params)
            if not job.get('provenance'):
                if job.get('full_asr_attempts', 0) >= budget['max_full_asr_attempts']:
                    raise ValueError('本集完整 ASR 次数预算已用完；未自动重跑，需新的明确授权。')
                stage('本机 whisper.cpp 转录中 · zh / GPU / large-v3-turbo-q5_0 · 最长30分钟',
                      full_asr_attempts=job.get('full_asr_attempts', 0) + 1, asr_progress=0)
                provenance = {}
                # 12-09: whisper's own percentage goes into the job so the Reader shows a real progress bar.
                pp.transcribe(audio, model, workdir, 'ffmpeg', 'whisper-cli', params['language'], params['gpu'],
                              provenance_out=provenance, timeout_seconds=budget['asr_timeout_seconds'], max_duration_ms=budget['max_duration_ms'],
                              on_progress=lambda value: stage(job['phase'], asr_progress=value))
                # Exact PCM duration from the actual decoder supersedes container duration.
                job['audio']['duration_ms'] = provenance['duration_ms']
                stage('原始 ASR 已保留；正在机器质量检查', provenance=provenance, asr_progress=100,
                      transcript_artifact=str((workdir / provenance['raw_asr_filename']).relative_to(root)))
            provenance = job['provenance']
            job['audio']['duration_ms'] = provenance['duration_ms']
            raw = _artifact(root, job['transcript_artifact'], provenance['raw_asr_sha256'])
            if provenance['audio_sha256'] != job['audio']['sha256'] or provenance['model_sha256'] != params['model_sha256']:
                raise ValueError('ASR 音频或模型绑定不一致')
            raw_doc = json.loads(raw.read_bytes())
            rows = raw_doc.get('transcription', [])
            raw_issues = []
            if not rows: raw_issues.append('raw ASR has no segments')
            for row in rows:
                offsets = row.get('offsets', {})
                a, b = offsets.get('from'), offsets.get('to')
                if type(a) is not int or type(b) is not int or not 0 <= a <= b or not isinstance(row.get('text'), str) or not row['text'].strip():
                    raw_issues.append('invalid raw ASR offsets or text; no clamping permitted')
            segments, zero = exclude_zero_duration(pp.parse_whisper_json(raw_doc))
            segments, bounded = bound_final_segment(segments, job['audio']['duration_ms'])
            quality = machine_quality(segments, job['audio']['duration_ms'])
            if zero:
                quality['zero_duration_excluded'] = zero
            if bounded:
                quality['final_segment_bounded'] = bounded
            if raw_issues:
                quality['status'] = 'DRAFT'
                quality['raw_issues'] = sorted(set(raw_issues))
            stage('机器检查完成；不代表人工听校或字词准确率', quality=quality,
                  segments=len(segments), preview_segments=segments[:30], local_compute_seconds=provenance['processing_seconds'])
            if quality['status'] != 'PASS':
                job.update(status='DRAFT_READY', phase='保留 Draft；未采用：' + '; '.join(quality['coverage']['issues'] + quality.get('raw_issues', [])))
                return
            if current_item is not None:
                latest = current_item()
                if not latest or latest['_revision'] != item['_revision']:
                    if latest and has_full_transcript(latest) and latest['audio']['sha256'] == job['audio']['sha256']:
                        job.update(status='ADOPTED', phase='匹配转录已采用；复用已有修订。', adopted_revision=latest['_revision'])
                        return
                    raise ValueError('来源版本已变化；已保留音频和原稿。请刷新来源后显式继续，未覆盖新版本。')
            original = {k: v for k, v in item.items() if not k.startswith('_')}
            # Deterministic provenance time keeps repeated adoption byte-identical.
            published, derivative = pd.attach_transcript(original, raw, audio, model, provenance, root, machine_checked=True)
            export = pd.publish_revision(published, root)
            stage('已采用机器检查稿 · 未逐字听校 · 可阅读；Deep 需另行主动操作',
                  status='ADOPTED', adopted_path=str(export.relative_to(root)),
                  derivative_path=str(derivative.relative_to(root)),
                  adopted_revision=hashlib.sha256(json.dumps(published, sort_keys=True, ensure_ascii=False).encode()).hexdigest())
            # Who speaks when: local diarization in the background, 0 Token. Never blocks or fails the job; no sidecar on any failure.
            clean_after = not podcast_speakers.start_background(root, root / job['audio']['path'], published['transcript'], item=published, on_done=lambda: _maybe_clean_audio(root))
        except Exception as error:
            job.update(status='ERROR', phase='处理未完成：' + str(error)[:700] + '；有效产物保留，未自动重试。')
        finally:
            job['finished_at'] = now(); save(path, job)
            if clean_after:
                _maybe_clean_audio(root)
            with _LOCK: _ACTIVE.discard(id)
    threading.Thread(target=work, daemon=True, name='podcast-' + id[:8]).start()
    return public(job)
