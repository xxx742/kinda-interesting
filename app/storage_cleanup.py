"""Automatic data retention and Storage page backend (D2 / Package C).

Pure Python 3.13 standard library. Never follows symlinks, never touches token ledgers,
and never raises into caller pipelines (refresh / podcast adoption).
"""
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import tarfile
import time
from pathlib import Path

from transcript_evidence import has_full_transcript, select_revision

IMAGE_CACHE_CAP_BYTES = 100 * 1024 * 1024
MODEL_RUN_MAX_AGE_DAYS = 30
AUDIO_EXTS = {'.mp3', '.wav', '.m4a', '.ogg', '.flac', '.aac', '.opus', '.mp4', '.webm', '.audio'}
RUN_ROOTS = ('model-runs', 'focus-brief/runs', 'reading-records/runs', 'connection-semantic')
PROTECTED_LEDGERS = {'model-usage.jsonl', 'focus-brief/usage-ledger.jsonl'}

RULE_DEFAULTS = {
    'auto_clean_podcast_audio': True,
    'auto_cap_image_cache': True,
    'auto_prune_snapshots': True,
    'auto_clean_refresh_steps': True,
    'auto_compress_model_runs': True,
    'auto_prune_library_text': False,
}


def _now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def _is_under(path: Path, root: Path) -> bool:
    try:
        r_root = root.resolve()
        for p in (path, *path.parents):
            if p == r_root:
                return True
            if p.is_symlink():
                return False
        return path.resolve().is_relative_to(r_root)
    except OSError:
        return False


def _atomic_write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'.{path.name}.{secrets.token_hex(6)}.tmp')
    data = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    with open(tmp, 'x', encoding='utf-8') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _dir_stats(path: Path) -> tuple[int, int]:
    """Return (bytes, file_count) under `path`, ignoring symlinks."""
    total_bytes = 0
    total_files = 0
    if not path.exists() or path.is_symlink():
        return 0, 0
    if path.is_file():
        try:
            return path.stat().st_size, 1
        except OSError:
            return 0, 0
    stack = [path]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                            total_files += 1
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    return total_bytes, total_files


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


# ---------------- Run archive reader helper (C4) ----------------

def read_run_file(run_path: Path | str, filename: str) -> bytes | None:
    """Read `filename` from `run_path/` or its `<run_path>.tar.gz` archive. Never follows symlinks."""
    if not filename or '/' in filename or '\\' in filename or filename in ('.', '..'):
        return None
    p = Path(run_path)
    if p.is_symlink():
        return None
    target = p / filename
    if target.is_file() and not target.is_symlink():
        try:
            return target.read_bytes()
        except OSError:
            return None
    archive = p.with_name(p.name + '.tar.gz')
    if not archive.is_file() or archive.is_symlink():
        return None
    wanted = {filename, f'{p.name}/{filename}', f'./{p.name}/{filename}'}
    try:
        with tarfile.open(archive, 'r:gz') as tf:
            for member in tf.getmembers():
                if not member.isfile():
                    continue
                norm = member.name.lstrip('./')
                if norm in wanted or norm == f'{p.name}/{filename}':
                    f = tf.extractfile(member)
                    return f.read() if f is not None else None
    except (OSError, tarfile.TarError, EOFError, ValueError):
        return None
    return None


def iter_run_entries(folder: Path, pattern: str = '*'):
    """Yield (run_name, run_path_or_dir_stem_path, is_archived) for dirs and *.tar.gz under `folder`."""
    if not folder.is_dir() or folder.is_symlink():
        return
    seen = set()
    for p in sorted(folder.glob(pattern)):
        if p.is_symlink():
            continue
        if p.is_dir():
            seen.add(p.name)
            yield p.name, p, False
    for p in sorted(folder.glob(pattern + '.tar.gz' if pattern != '*' else '*.tar.gz')):
        if p.is_symlink() or not p.is_file():
            continue
        stem = p.name[:-7]
        if stem not in seen:
            seen.add(stem)
            yield stem, folder / stem, True


# ---------------- C1: Podcast audio cleanup ----------------

def tombstone_path(root: Path, sha256: str) -> Path:
    return Path(root) / 'imports/podcast/audio' / f'{sha256}.deleted.json'


def has_valid_tombstone(root: Path, audio: dict) -> bool:
    sha = (audio or {}).get('sha256')
    rel = (audio or {}).get('path')
    if not isinstance(sha, str) or not re.fullmatch(r'[a-f0-9]{64}', sha) or not isinstance(rel, str):
        return False
    p = tombstone_path(root, sha)
    if not p.is_file() or p.is_symlink():
        return False
    try:
        doc = json.loads(p.read_text(encoding='utf-8'))
        return doc.get('sha256') == sha and doc.get('path') == rel
    except (OSError, ValueError, TypeError):
        return False


def _active_podcast_jobs(root: Path) -> tuple[set[str], set[str], set[str]]:
    """Return (active_shas, active_paths, active_item_keys) from pending/running/interrupted/draft jobs."""
    shas, paths, keys = set(), set(), set()
    try:
        import podcast_jobs as pj
        with pj._LOCK:
            in_mem = set(pj._ACTIVE)
    except Exception:
        in_mem = set()
    job_dir = Path(root) / 'workspace/podcast-processing'
    if not job_dir.is_dir() or job_dir.is_symlink():
        return shas, paths, keys
    for p in job_dir.glob('*.json'):
        if p.is_symlink():
            continue
        try:
            job = json.loads(p.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        status = job.get('status')
        if (p.stem in in_mem and status not in ('ADOPTED', 'ERROR')) or status in ('RUNNING', 'INTERRUPTED', 'DRAFT_READY', 'PENDING'):
            if job.get('item'):
                keys.add(job['item'])
            aud = job.get('audio') or {}
            if aud.get('sha256'):
                shas.add(aud['sha256'])
            if aud.get('path'):
                paths.add(aud['path'])
    return shas, paths, keys


def _diarization_running() -> bool:
    try:
        import podcast_speakers as ps
        with ps._LOCK:
            return bool(ps._RUNNING)
    except Exception:
        return False


def _podcast_audio_candidates(root: Path) -> list[dict]:
    root = Path(root)
    audio_dir = root / 'imports/podcast/audio'
    if not audio_dir.is_dir() or audio_dir.is_symlink():
        return []
    episodes_dir = root / 'imports/podcast'
    by_key: dict[str, list[dict]] = {}
    all_docs: list[dict] = []
    if episodes_dir.is_dir() and not episodes_dir.is_symlink():
        for p in sorted(episodes_dir.glob('*.json')):
            if p.is_symlink():
                continue
            try:
                doc = json.loads(p.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            src = doc.get('source') or {}
            if not src.get('system') or not doc.get('id'):
                continue
            key = f"{src['system']}:{doc['id']}"
            doc['_key'] = key
            doc['_revision'] = hashlib.sha256(json.dumps(doc, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
            by_key.setdefault(key, []).append(doc)
            all_docs.append(doc)

    selected = {k: select_revision(rows) for k, rows in by_key.items()}
    active_shas, active_paths, active_keys = _active_podcast_jobs(root)
    diar_busy = _diarization_running()

    candidates = []
    for p in sorted(audio_dir.iterdir()):
        if p.is_symlink() or not p.is_file():
            continue
        if p.name.startswith('.') or p.name.endswith('.deleted.json') or p.suffix.lower() not in AUDIO_EXTS:
            continue
        rel = f'imports/podcast/audio/{p.name}'
        # Find episodes referencing this path (or sha256 stem)
        refs = [d for d in all_docs if (d.get('audio') or {}).get('path') == rel]
        if not refs:
            continue
        # Ensure every selected revision of referencing keys has an adopted, valid transcript,
        # and at least one referencing doc has an adopted, valid transcript.
        adopted_refs = [d for d in refs if has_full_transcript(d) and not (d.get('processing') or {}).get('is_fixture')]
        if not adopted_refs:
            continue
        ref_keys = {d['_key'] for d in refs}
        if any(not has_full_transcript(selected[k]) for k in ref_keys if k in selected):
            continue
        if ref_keys & active_keys or rel in active_paths:
            continue
        rep = adopted_refs[0]
        sha = (rep.get('audio') or {}).get('sha256') or ''
        if not re.fullmatch(r'[a-f0-9]{64}', sha) or sha in active_shas:
            continue
        # Verify file sha matches before deleting/tombstoning
        try:
            actual_sha = _sha256_file(p)
            size = p.stat(follow_symlinks=False).st_size
        except OSError:
            continue
        if actual_sha != sha:
            continue
        if diar_busy:
            continue
        url = (rep.get('podcast') or {}).get('audio_url')
        candidates.append({
            'path': p,
            'rel': rel,
            'sha256': sha,
            'bytes': size,
            'url': url,
            'item_key': rep['_key'],
        })
    return candidates


def clean_podcast_audio(root: Path, *, preview: bool = False) -> dict:
    """Delete adopted podcast audio files (not referenced by pending/running jobs) and write tombstones."""
    out = {'removed': 0, 'bytes': 0, 'kept': 0, 'tombstones': 0, 'recoverable': True}
    try:
        root = Path(root)
        candidates = _podcast_audio_candidates(root)
        audio_dir = root / 'imports/podcast/audio'
        total_audio_files = 0
        if audio_dir.is_dir() and not audio_dir.is_symlink():
            total_audio_files = sum(
                1 for p in audio_dir.iterdir()
                if not p.is_symlink() and p.is_file() and not p.name.startswith('.') and p.suffix.lower() in AUDIO_EXTS
            )
        if preview:
            out['removed'] = len(candidates)
            out['bytes'] = sum(c['bytes'] for c in candidates)
            out['kept'] = max(0, total_audio_files - len(candidates))
            return out
        for c in candidates:
            tomb = tombstone_path(root, c['sha256'])
            record = {
                'schema_version': 'podcast-audio-tombstone-v1',
                'url': c['url'],
                'sha256': c['sha256'],
                'bytes': c['bytes'],
                'path': c['rel'],
                'item_key': c['item_key'],
                'deleted_at': _now_iso(),
            }
            _atomic_write_json(tomb, record)
            c['path'].unlink()
            out['removed'] += 1
            out['bytes'] += c['bytes']
            out['tombstones'] += 1
        out['kept'] = max(0, total_audio_files - out['removed'])
    except Exception as ex:
        out['error'] = type(ex).__name__
    return out


# ---------------- C2: Image cache LRU cap ----------------

def _image_cache_entries(root: Path) -> tuple[list[dict], list[Path], int]:
    """Return (entries, orphan_paths, total_bytes) in candidate/media/cache."""
    cache = Path(root) / 'candidate/media/cache'
    if not cache.is_dir() or cache.is_symlink():
        return [], [], 0
    bins: dict[str, Path] = {}
    metas: dict[str, Path] = {}
    for p in cache.iterdir():
        if p.is_symlink() or not p.is_file():
            continue
        if p.suffix == '.bin':
            bins[p.stem] = p
        elif p.suffix == '.json':
            metas[p.stem] = p
    orphans: list[Path] = []
    entries: list[dict] = []
    total_bytes = 0
    for stem, bp in bins.items():
        mp = metas.get(stem)
        try:
            bst = bp.stat(follow_symlinks=False)
            bsize = bst.st_size
            msize = mp.stat(follow_symlinks=False).st_size if mp else 0
            last_used = max(bst.st_atime_ns, bst.st_mtime_ns)
            if mp:
                mst = mp.stat(follow_symlinks=False)
                last_used = max(last_used, mst.st_atime_ns)
        except OSError:
            continue
        total_bytes += bsize + msize
        entries.append({
            'id': stem,
            'bin': bp,
            'meta': mp,
            'bytes': bsize + msize,
            'last_used_ns': last_used,
        })
    for stem, mp in metas.items():
        if stem not in bins:
            try:
                total_bytes += mp.stat(follow_symlinks=False).st_size
                orphans.append(mp)
            except OSError:
                continue
    entries.sort(key=lambda e: (e['last_used_ns'], e['id']))
    return entries, orphans, total_bytes


def _sync_media_manifest(root: Path, removed_ids: set[str]) -> None:
    """Keep candidate/media/manifest.json consistent if it carries cache entries; never strip source URL rows."""
    if not removed_ids:
        return
    p = Path(root) / 'candidate/media/manifest.json'
    if not p.is_file() or p.is_symlink():
        return
    try:
        doc = json.loads(p.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return
    if not isinstance(doc, dict):
        return
    changed = False
    for key in ('cache', 'files'):
        if isinstance(doc.get(key), dict):
            for rid in list(doc[key]):
                if rid in removed_ids:
                    doc[key].pop(rid, None)
                    changed = True
    if changed:
        _atomic_write_json(p, doc)


def prune_image_cache(root: Path, cap_bytes: int = IMAGE_CACHE_CAP_BYTES, *, preview: bool = False) -> dict:
    """Evict least-recently-used cached images until total cache size <= cap_bytes."""
    out = {'removed': 0, 'bytes': 0, 'kept': 0, 'total_before': 0, 'total_after': 0, 'cap_bytes': cap_bytes, 'recoverable': True}
    try:
        root = Path(root)
        entries, orphans, total = _image_cache_entries(root)
        out['total_before'] = total
        remaining = total
        to_delete_files: list[Path] = []
        removed_ids: set[str] = set()
        evicted_entries = 0
        for op in orphans:
            try:
                sz = op.stat(follow_symlinks=False).st_size
            except OSError:
                sz = 0
            to_delete_files.append(op)
            remaining -= sz
        for e in entries:
            if remaining <= cap_bytes:
                break
            to_delete_files.append(e['bin'])
            if e['meta']:
                to_delete_files.append(e['meta'])
            removed_ids.add(e['id'])
            remaining -= e['bytes']
            evicted_entries += 1
        freed = max(0, total - remaining)
        if preview:
            out['removed'] = len(to_delete_files)
            out['bytes'] = freed
            out['kept'] = len(entries) - evicted_entries
            out['total_after'] = max(0, remaining)
            return out
        deleted_count = 0
        actual_freed = 0
        for f in to_delete_files:
            try:
                sz = f.stat(follow_symlinks=False).st_size
                f.unlink()
                deleted_count += 1
                actual_freed += sz
            except OSError:
                continue
        _sync_media_manifest(root, removed_ids)
        out['removed'] = deleted_count
        out['bytes'] = actual_freed
        out['kept'] = len(entries) - evicted_entries
        out['total_after'] = max(0, total - actual_freed)
    except Exception as ex:
        out['error'] = type(ex).__name__
    return out


# ---------------- C3: Update step snapshots cleanup ----------------

def _newest_refresh_record(run_dir: Path) -> tuple[dict | None, list[Path]]:
    """Return (newest_record, step_files_excluding_receipt) for one refresh run folder."""
    step_files = []
    rows = []
    for p in sorted(run_dir.glob('*.json')):
        if p.is_symlink():
            continue
        if p.name != 'receipt.json':
            step_files.append(p)
        try:
            r = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(r, dict) and r.get('started_at'):
                rows.append((p.name == 'receipt.json', r))
        except (OSError, ValueError):
            continue
    if not rows:
        return None, step_files
    # On equal timestamps, prefer receipt.json if present
    _, newest = max(rows, key=lambda item: (item[1].get('updated_at') or item[1].get('finished_at') or item[1]['started_at'], item[0]))
    return newest, step_files


def prune_refresh_steps(root: Path, *, active_id: str | None = None, only_run_id: str | None = None, exclude_ids: set[str] | None = None, preview: bool = False) -> dict:
    """Keep only receipt.json (updated to the newest state) for finished Update runs and delete step files."""
    out = {'removed': 0, 'bytes': 0, 'runs_cleaned': 0, 'kept': 0, 'recoverable': False}
    try:
        ref = Path(root) / 'workspace/refresh'
        if not ref.is_dir() or ref.is_symlink():
            return out
        skip = set(exclude_ids or ())
        if active_id:
            skip.add(active_id)
        folders = [ref / only_run_id] if only_run_id else sorted(ref.iterdir())
        for d in folders:
            if not d.is_dir() or d.is_symlink():
                continue
            if d.name in skip:
                out['kept'] += 1
                continue
            receipt_path = d / 'receipt.json'
            if receipt_path.is_symlink():
                out['kept'] += 1
                continue
            newest, step_files = _newest_refresh_record(d)
            if not newest or not step_files:
                out['kept'] += 1
                continue
            # Never remove checkpoints of an unfinished run that has no receipt.json and is still RUNNING
            if not receipt_path.is_file() and newest.get('status') == 'RUNNING':
                out['kept'] += 1
                continue
            step_bytes = 0
            valid_steps = []
            for sf in step_files:
                try:
                    step_bytes += sf.stat(follow_symlinks=False).st_size
                    valid_steps.append(sf)
                except OSError:
                    continue
            if not valid_steps:
                out['kept'] += 1
                continue
            if preview:
                out['removed'] += len(valid_steps)
                out['bytes'] += step_bytes
                out['runs_cleaned'] += 1
                continue
            # Ensure receipt.json holds the newest record (so post-receipt background updates are never lost)
            current_receipt = None
            if receipt_path.is_file():
                try:
                    current_receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    current_receipt = None
            cur_ts = (current_receipt or {}).get('updated_at') or (current_receipt or {}).get('finished_at') or (current_receipt or {}).get('started_at') or ''
            new_ts = newest.get('updated_at') or newest.get('finished_at') or newest.get('started_at') or ''
            if current_receipt is None or new_ts > cur_ts or newest != current_receipt:
                _atomic_write_json(receipt_path, newest)
            deleted_here = 0
            freed_here = 0
            for sf in valid_steps:
                try:
                    sz = sf.stat(follow_symlinks=False).st_size
                    sf.unlink()
                    deleted_here += 1
                    freed_here += sz
                except OSError:
                    continue
            if deleted_here:
                out['removed'] += deleted_here
                out['bytes'] += freed_here
                out['runs_cleaned'] += 1
            out['kept'] += 1
    except Exception as ex:
        out['error'] = type(ex).__name__
    return out


# ---------------- C4: Compress old model-call records ----------------

def _protected_run_names(root: Path) -> set[str]:
    """Run folder names referenced by a pending, active, or failed retry state."""
    root = Path(root)
    protected: set[str] = set()

    # 1. workspace/refresh non-SUCCESS model calls on unfinished/partial/failed runs
    ref = root / 'workspace/refresh'
    if ref.is_dir() and not ref.is_symlink():
        for d in ref.iterdir():
            if not d.is_dir() or d.is_symlink():
                continue
            newest, _ = _newest_refresh_record(d)
            if not newest:
                continue
            if newest.get('status') in ('RUNNING', 'WAITING', 'INTERRUPTED', 'PARTIAL', 'FAILED'):
                for c in newest.get('model_calls') or []:
                    if c.get('state') != 'SUCCESS' and c.get('run'):
                        protected.add(Path(c['run']).name)

    # 2. candidate/user-clicks running/interrupted/error jobs
    clicks = root / 'candidate/user-clicks'
    if clicks.is_dir() and not clicks.is_symlink():
        for f in clicks.glob('*.json'):
            if f.is_symlink():
                continue
            try:
                doc = json.loads(f.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if doc.get('status') in ('RUNNING', 'INTERRUPTED', 'ERROR'):
                res = doc.get('result') or {}
                diag = res.get('diagnostic')
                if isinstance(diag, dict) and diag.get('run'):
                    protected.add(Path(diag['run']).name)
                elif res.get('run'):
                    protected.add(Path(res['run']).name)

    # 3. insight-failures
    fails = root / 'insight-failures'
    if fails.is_dir() and not fails.is_symlink():
        for f in fails.rglob('*.json'):
            if f.is_symlink():
                continue
            try:
                doc = json.loads(f.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            run_name = (doc.get('diagnostic') or {}).get('run')
            if run_name:
                protected.add(Path(run_name).name)

    # 4. focus-brief/usage-ledger.jsonl IN_FLIGHT without completion
    ledger = root / 'focus-brief/usage-ledger.jsonl'
    if ledger.is_file() and not ledger.is_symlink():
        try:
            rows = []
            for line in ledger.read_text(encoding='utf-8').splitlines():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    continue
            done_ids = {r.get('call_id') for r in rows if r.get('status') != 'IN_FLIGHT' and r.get('call_id')}
            for r in rows:
                if r.get('status') == 'IN_FLIGHT' and r.get('call_id') not in done_ids and r.get('run'):
                    protected.add(Path(r['run']).name)
        except OSError:
            pass

    return protected


def _run_folder_mtime(folder: Path) -> float:
    """Use newest file mtime inside `folder` (fallback folder mtime) so APFS clones retain true age."""
    newest = None
    stack = [folder]
    while stack:
        cur = stack.pop()
        try:
            with os.scandir(cur) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            mt = entry.stat(follow_symlinks=False).st_mtime
                            newest = mt if newest is None else max(newest, mt)
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    if newest is not None:
        return newest
    return folder.stat(follow_symlinks=False).st_mtime


def _compress_dir_to_targz(folder: Path) -> Path:
    archive = folder.with_name(folder.name + '.tar.gz')
    tmp = folder.with_name(f'.{folder.name}.{secrets.token_hex(6)}.tar.gz.tmp')
    try:
        with tarfile.open(tmp, 'w:gz') as tf:
            def _filter(ti: tarfile.TarInfo) -> tarfile.TarInfo | None:
                if ti.issym() or ti.islnk():
                    return None
                return ti
            tf.add(folder, arcname=folder.name, recursive=True, filter=_filter)
        with tarfile.open(tmp, 'r:gz') as tf:
            tf.getmembers()
        os.replace(tmp, archive)
        return archive
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def compress_old_model_runs(root: Path, max_age_days: int = MODEL_RUN_MAX_AGE_DAYS, *, now_ts: float | None = None, preview: bool = False) -> dict:
    """Compress run folders older than `max_age_days` and not referenced by retry/pending state into `<folder>.tar.gz`."""
    out = {'compressed': 0, 'removed': 0, 'bytes': 0, 'archive_bytes': 0, 'kept': 0, 'recoverable': True}
    try:
        root = Path(root)
        now_val = time.time() if now_ts is None else now_ts
        cutoff = now_val - max_age_days * 86400
        protected = _protected_run_names(root)
        candidates: list[tuple[Path, int, int]] = []
        kept = 0
        for rel in RUN_ROOTS:
            base = root / rel
            if not base.is_dir() or base.is_symlink():
                continue
            for p in sorted(base.iterdir()):
                if p.is_symlink() or not p.is_dir():
                    continue
                archive = p.with_name(p.name + '.tar.gz')
                # Failed drafts (*-failed-preview.json) are still listed in the reader by globbing these folders; keep them as folders.
                if archive.exists() or p.name in protected or any(p.glob('*failed-preview.json')):
                    kept += 1
                    continue
                try:
                    mtime = _run_folder_mtime(p)
                except OSError:
                    kept += 1
                    continue
                if mtime >= cutoff:
                    kept += 1
                    continue
                sz, fcount = _dir_stats(p)
                candidates.append((p, sz, fcount))

        if preview:
            out['compressed'] = len(candidates)
            out['removed'] = len(candidates)
            out['bytes'] = sum(sz for _, sz, _ in candidates)
            out['kept'] = kept
            return out

        for folder, sz, _fcount in candidates:
            try:
                archive = _compress_dir_to_targz(folder)
                arch_sz = archive.stat(follow_symlinks=False).st_size
                shutil.rmtree(folder)
                out['compressed'] += 1
                out['removed'] += 1
                out['bytes'] += sz
                out['archive_bytes'] += arch_sz
            except Exception:
                kept += 1
        out['kept'] = kept
    except Exception as ex:
        out['error'] = type(ex).__name__
    return out


# ---------------- C5: Storage summary & clean API ----------------

CATEGORIES = [
    ('library_text', '资料库旧全文', '清理前自动备份，30 天后删除备份。', True),
    ('content', '原文与读透', '导入的文章、播客转录、速览、读透记录、书籍与已保存条目', False),
    ('podcast_audio', '播客音频', '本机下载的播客录音；完成转录后可安全清理，需要时可重新下载', True),
    ('image_cache', '图片缓存', '阅读器按需缓存的原文配图与封面，超出 100 MB 上限可按最近使用清理', True),
    ('snapshots', '订阅源快照', '抓取 RSS 时保留的原始 XML 快照，自动只留最近 3 次更新', True),
    ('refresh_records', '更新记录', '每次更新的过程快照；清理后只保留每轮最终结果回执', True),
    ('model_runs', '模型调用记录', '每次模型调用的提示词与输出明细；30 天前且不再用于重试的可压缩归档（不动 Token 账本）', True),
    ('backups', '备份', '历史版本或迁移时留下的备份目录', False),
    ('other', '其他', '工作区其余记录、索引与辅助文件', False),
]


def _classify_top(rel_parts: tuple[str, ...]) -> str:
    if not rel_parts:
        return 'other'
    top = rel_parts[0]
    sub = rel_parts[1] if len(rel_parts) > 1 else ''
    if top == 'imports':
        return 'podcast_audio' if sub == 'podcast' and len(rel_parts) > 2 and rel_parts[2] == 'audio' else 'content'
    if top == 'reading-records':
        return 'model_runs' if sub == 'runs' else 'content'
    if top == 'focus-brief':
        return 'model_runs' if sub == 'runs' else 'content'
    if top in ('insight-results', 'youdianyisi', 'books'):
        return 'content'
    if top == 'model-runs' or top == 'connection-semantic':
        return 'model_runs'
    if top == 'candidate':
        return 'image_cache' if sub == 'media' else 'other'
    if top in ('publisher', 'wechat', 'rss'):
        return 'snapshots' if sub == 'acquisitions' else 'other'
    if top == 'workspace':
        if sub == 'refresh':
            return 'refresh_records'
        if sub.startswith('saved-'):
            return 'content'
        return 'other'
    if top == 'backups':
        return 'backups'
    return 'other'


def storage_rule_state(root: Path) -> tuple[dict, bool]:
    from reader_settings import load as load_settings
    settings = load_settings(root)
    saved = settings.get('storage_rules') or {}
    confirmed = settings.get('library_retention_confirmed') is True
    rules = {k: saved[k] if isinstance(saved.get(k), bool) else default for k, default in RULE_DEFAULTS.items()}
    rules['auto_prune_library_text'] &= confirmed
    return rules, confirmed


def storage_rules(root: Path) -> dict:
    return storage_rule_state(root)[0]


def storage_summary(root: Path) -> dict:
    """Compute mutually exclusive byte and file counts across all storage categories."""
    root = Path(root)
    counts = {cid: {'bytes': 0, 'files': 0} for cid, _, _, _ in CATEGORIES}
    if root.is_dir() and not root.is_symlink():
        root_len = len(root.parts)
        stack = [root]
        while stack:
            cur = stack.pop()
            try:
                with os.scandir(cur) as it:
                    for entry in it:
                        try:
                            if entry.is_symlink():
                                continue
                            ep = Path(entry.path)
                            if entry.is_file(follow_symlinks=False):
                                cat = _classify_top(ep.parts[root_len:])
                                counts[cat]['bytes'] += entry.stat(follow_symlinks=False).st_size
                                counts[cat]['files'] += 1
                            elif entry.is_dir(follow_symlinks=False):
                                stack.append(ep)
                        except OSError:
                            continue
            except OSError:
                continue
    from library_retention import prune as _prune_library
    cleanable_by_id = {
        'library_text': int(_prune_library(root, preview=True).get('bytes') or 0),
        'podcast_audio': int(clean_podcast_audio(root, preview=True).get('bytes') or 0),
        'image_cache': int(prune_image_cache(root, preview=True).get('bytes') or 0),
        'snapshots': int(_preview_snapshots(root).get('bytes') or 0),
        'refresh_records': int(prune_refresh_steps(root, preview=True).get('bytes') or 0),
        'model_runs': int(compress_old_model_runs(root, preview=True).get('bytes') or 0),
    }
    rows = []
    total_bytes = 0
    total_files = 0
    cleanable_bytes = 0
    for cid, name, desc, cleanable in CATEGORIES:
        b = counts[cid]['bytes']
        f = counts[cid]['files']
        cb = cleanable_by_id.get(cid, 0) if cleanable else 0
        total_bytes += b
        total_files += f
        cleanable_bytes += cb
        rows.append({
            'id': cid,
            'name': name,
            'description': desc,
            'bytes': b,
            'cleanable_bytes': cb,
            'files': f,
            'cleanable': cleanable,
        })
    rules, confirmed = storage_rule_state(root)
    return {
        'total_bytes': total_bytes,
        'total_files': total_files,
        'cleanable_bytes': cleanable_bytes,
        'computed_at': _now_iso(),
        'rules': rules,
        'library_retention_confirmed': confirmed,
        'categories': rows,
    }


def _preview_snapshots(root: Path, keep_updates: int = 3) -> dict:
    import snapshot_retention as sr
    out = {'removed': 0, 'bytes': 0, 'kept': 0, 'recoverable': False}
    root = Path(root)
    ref = root / 'workspace/refresh'
    runs = sorted((p.name[:15] for p in ref.iterdir() if p.is_dir() and not p.is_symlink() and p.name[:1].isdigit()), reverse=True) if ref.is_dir() else []
    if keep_updates < 1 or len(runs) < keep_updates:
        return out
    cut = runs[keep_updates - 1]
    logos = set()
    for rel in sr.DIRS:
        base = root / rel
        if not base.is_dir() or base.is_symlink():
            continue
        folders = sorted((p for p in base.iterdir() if p.is_dir() and not p.is_symlink() and sr.STAMP.match(p.name)), key=lambda p: sr._norm(p.name), reverse=True)
        for p in folders:
            keep = sr._norm(p.name) >= cut
            if rel.startswith('wechat'):
                try:
                    xml = {x.name for x in p.glob('*.sanitized.xml')}
                except OSError:
                    xml = set()
                if xml - logos:
                    keep = True
                if keep:
                    logos |= xml
            if keep:
                out['kept'] += 1
                continue
            b, f = _dir_stats(p)
            out['removed'] += f
            out['bytes'] += b
    return out


def _format_mb(b: int) -> str:
    mb = b / (1024 * 1024)
    if mb >= 10:
        return f'{mb:.0f} MB'
    if mb >= 0.1 or b == 0:
        return f'{mb:.1f} MB'
    return f'{max(1, round(b / 1024))} KB'


def clean_category(root: Path, category: str, *, confirm: bool = False, active_refresh_id: str | None = None, preview_id: str | None = None) -> dict:
    """Preview (`confirm=False`) or execute (`confirm=True`) safe cleanup for one cleanable category."""
    root = Path(root)
    valid = {cid for cid, _, _, cleanable in CATEGORIES if cleanable}
    if category not in valid:
        raise ValueError('该分类不支持在这里清理')

    if category == 'library_text':
        from library_retention import prune
        from reader_settings import enable_library_retention
        if confirm and not preview_id:
            raise ValueError('请先预览可清理的全文。')
        res = prune(root, preview=not confirm, expected=preview_id if confirm else None)
        note = '清理前自动备份，备份保留 30 天'
        if res.get('error') == 'PreviewChanged':
            raise ValueError('可清理的条目已变化，请重新预览。')
        if res.get('error') and not res['items']:
            raise ValueError('暂时无法安全清理资料库旧全文。')
        size = f"{res['bytes'] / (1024 * 1024):.2f} MB"
        if confirm:
            message = f"已清理 {res['items']} 条旧全文，正文减少 {size}"
            if res.get('error'):
                message += '，部分条目未能清理'
            elif res['items']:
                enable_library_retention(root)
        else:
            message = f"将清理 {res['items']} 条旧全文，共 {size}。{note}"
        return {'category': category, 'confirm': confirm, 'files': res['items'], 'bytes': res['bytes'],
                'preview_id': res['preview_id'], 'recoverable': True, 'recovery_note': note,
                'preview_text': message}

    if category == 'podcast_audio':
        res = clean_podcast_audio(root, preview=not confirm)
        recovery_note = '可以重新下载'
        if not confirm:
            preview_text = '当前没有可清理的已转录音频' if res['removed'] == 0 else f"将删除 {res['removed']} 个文件，共 {_format_mb(res['bytes'])}；{recovery_note}"
        else:
            preview_text = f"已清理 {res['removed']} 个音频文件，释放 {_format_mb(res['bytes'])}"
        return {'category': category, 'confirm': confirm, 'files': res['removed'], 'bytes': res['bytes'],
                'recoverable': True, 'recovery_note': recovery_note, 'preview_text': preview_text, 'detail': res}

    if category == 'image_cache':
        res = prune_image_cache(root, preview=not confirm)
        recovery_note = '可以重新下载'
        if not confirm:
            preview_text = '图片缓存未超过 100 MB 上限，无需清理' if res['removed'] == 0 else f"将删除 {res['removed']} 个文件，共 {_format_mb(res['bytes'])}；{recovery_note}"
        else:
            preview_text = f"已清理 {res['removed']} 个缓存文件，释放 {_format_mb(res['bytes'])}"
        return {'category': category, 'confirm': confirm, 'files': res['removed'], 'bytes': res['bytes'],
                'recoverable': True, 'recovery_note': recovery_note, 'preview_text': preview_text, 'detail': res}

    if category == 'snapshots':
        import snapshot_retention as sr
        if not confirm:
            res = _preview_snapshots(root)
            recovery_note = '不可恢复'
            preview_text = '当前只保留最近 3 次更新的快照，无需清理' if res['removed'] == 0 else f"将删除 {res['removed']} 个文件，共 {_format_mb(res['bytes'])}；{recovery_note}"
            return {'category': category, 'confirm': confirm, 'files': res['removed'], 'bytes': res['bytes'],
                    'recoverable': False, 'recovery_note': recovery_note, 'preview_text': preview_text, 'detail': res}
        before = _preview_snapshots(root)
        res = sr.prune(root)
        freed = res.get('bytes', 0)
        return {'category': category, 'confirm': True, 'files': before['removed'], 'bytes': freed,
                'recoverable': False, 'recovery_note': '不可恢复',
                'preview_text': f"已清理 {res.get('removed', 0)} 个旧快照目录（{before['removed']} 个文件），释放 {_format_mb(freed)}",
                'detail': res}

    if category == 'refresh_records':
        res = prune_refresh_steps(root, active_id=active_refresh_id, preview=not confirm)
        recovery_note = '不可恢复'
        if not confirm:
            preview_text = '当前没有多余的过程快照' if res['removed'] == 0 else f"将删除 {res['removed']} 个文件，共 {_format_mb(res['bytes'])}；{recovery_note}"
        else:
            preview_text = f"已清理 {res['removed']} 个过程快照（保留每轮最终回执），释放 {_format_mb(res['bytes'])}"
        return {'category': category, 'confirm': confirm, 'files': res['removed'], 'bytes': res['bytes'],
                'recoverable': False, 'recovery_note': recovery_note, 'preview_text': preview_text, 'detail': res}

    if category == 'model_runs':
        res = compress_old_model_runs(root, preview=not confirm)
        recovery_note = '可解压查看，Token 账本不受影响'
        if not confirm:
            preview_text = '当前没有 30 天前需要压缩的记录' if res['compressed'] == 0 else f"将压缩 {res['compressed']} 个旧记录目录（原大小 {_format_mb(res['bytes'])}）；{recovery_note}"
        else:
            saved = max(0, res['bytes'] - res['archive_bytes'])
            preview_text = f"已压缩 {res['compressed']} 个旧记录目录，从 {_format_mb(res['bytes'])} 减至 {_format_mb(res['archive_bytes'])}（节省 {_format_mb(saved)}）"
        return {'category': category, 'confirm': confirm, 'files': res['compressed'], 'bytes': res['bytes'],
                'recoverable': True, 'recovery_note': recovery_note, 'preview_text': preview_text, 'detail': res}

    raise ValueError('未知清理分类')
