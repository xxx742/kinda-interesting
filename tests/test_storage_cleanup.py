"""Synthetic unit & endpoint tests for Package C (C1-C5). Real private-data is never touched."""
import copy
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import Mock, patch


import candidate_clicks
import candidate_media
import codex_backend
import connection_semantic
import deep_reader_v2
import insight_view
import model_routes
import podcast_derivative as pd
import podcast_jobs as pj
import podcast_processing as pp
import podcast_quick
import podcast_reading
import refresh
import storage_cleanup as sc
from source_locations import revision
from server import Store, make_server, validate_item


def _make_episode(root: Path, eid: str, *, adopt: bool = True, audio_bytes: bytes = b'SYNTHETIC MP3 DATA', ext: str = '.mp3', url: str = 'https://example.org/ep.mp3'):
    audio_dir = root / 'imports/podcast/audio'
    audio_dir.mkdir(parents=True, exist_ok=True)
    asha = hashlib.sha256(audio_bytes).hexdigest()
    apath = audio_dir / f'{asha}{ext}'
    apath.write_bytes(audio_bytes)

    desc = 'SYNTHETIC show description'
    dsha = hashlib.sha256(desc.encode()).hexdigest()
    base_item = {
        'schema_version': '1.0',
        'id': eid,
        'kind': 'episode',
        'title': 'SYNTHETIC ' + eid,
        'source': {'system': 'PublisherRSS', 'name': 'SYNTHETIC Show', 'url': 'https://example.org/' + eid,
                   'record_id': eid, 'published_at': '2026-12-01T00:00:00Z', 'captured_at': '2026-12-01T00:00:00Z'},
        'access': {'status': 'partial', 'reason': 'SYNTHETIC'},
        'content': {'text': desc, 'sha256': dsha},
        'evidence': [{'id': 'p0', 'kind': 'text', 'content_sha256': dsha, 'locator': {'start': 0, 'end': len(desc)}}],
        'recommendation': {'priority': 'CANNOT_ASSESS', 'reasons': ['SYNTHETIC'], 'evidence_ids': [], 'method': 'SYNTHETIC'},
        'processing': {'status': 'pending', 'is_fixture': False, 'limitations': ['SYNTHETIC']},
        'podcast': {'audio_url': url, 'duration': '00:10'},
    }
    if not adopt:
        base_item['audio'] = {'path': f'imports/podcast/audio/{asha}{ext}', 'sha256': asha, 'duration_ms': 10000}
        dest = root / 'imports/podcast' / f'{eid}--plain.json'
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(base_item, ensure_ascii=False))
        return base_item, apath, asha

    model = root / 'model.bin'
    if not model.exists():
        model.write_bytes(b'SYNTHETIC MODEL')
    workdir = root / 'podcast-work' / eid
    workdir.mkdir(parents=True, exist_ok=True)
    raw_doc = {'transcription': [{'offsets': {'from': 0, 'to': 5000}, 'text': 'SYNTHETIC first'},
                                 {'offsets': {'from': 5000, 'to': 10000}, 'text': 'SYNTHETIC second'}]}
    raw_bytes = json.dumps(raw_doc).encode()
    raw_path = workdir / f'asr-raw-{hashlib.sha256(raw_bytes).hexdigest()}.json'
    raw_path.write_bytes(raw_bytes)
    prov = {
        'audio_sha256': asha,
        'raw_asr_sha256': hashlib.sha256(raw_bytes).hexdigest(),
        'model_sha256': hashlib.sha256(model.read_bytes()).hexdigest(),
        'raw_asr_filename': raw_path.name,
        'tool_version': 'TEST',
        'ffmpeg_version': 'TEST',
        'model_name': model.name,
        'completed_at': '2026-12-01T00:00:00Z',
        'processing_seconds': 1,
        'duration_ms': 10000,
    }
    published, _ = pd.attach_transcript(base_item, raw_path, apath, model, prov, root, machine_checked=True)
    export = pd.publish_revision(published, root)
    published['_key'] = f"PublisherRSS:{eid}"
    published['_revision'] = revision(published)
    return published, apath, asha


class C1PodcastAudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_deletes_adopted_writes_tombstone_and_keeps_untranscribed_orphan_and_pending(self):
        ep_ok, p_ok, sha_ok = _make_episode(self.root, 'ep-ok', adopt=True, audio_bytes=b'AUDIO OK')
        _, p_plain, _ = _make_episode(self.root, 'ep-plain', adopt=False, audio_bytes=b'AUDIO PLAIN')
        _, p_pend, sha_pend = _make_episode(self.root, 'ep-pend', adopt=True, audio_bytes=b'AUDIO PEND')
        orphan = self.root / 'imports/podcast/audio/orphan.wav'
        orphan.write_bytes(b'ORPHAN')

        # Pending/running job blocks deletion of ep-pend's audio
        jdir = self.root / 'workspace/podcast-processing'
        jdir.mkdir(parents=True, exist_ok=True)
        (jdir / ('a' * 64 + '.json')).write_text(json.dumps({
            'id': 'a' * 64, 'item': ep_ok['_key'].replace('ep-ok', 'ep-pend'),
            'status': 'RUNNING', 'audio': {'sha256': sha_pend, 'path': str(p_pend.relative_to(self.root))},
        }))

        # Symlink inside audio dir is never followed or deleted
        outside = self.root / 'outside.mp3'
        outside.write_bytes(b'OUTSIDE')
        sym = self.root / 'imports/podcast/audio' / (hashlib.sha256(b'OUTSIDE').hexdigest() + '.mp3')
        sym.symlink_to(outside)

        prev = sc.clean_podcast_audio(self.root, preview=True)
        self.assertEqual(prev['removed'], 1)
        self.assertEqual(prev['bytes'], len(b'AUDIO OK'))

        res = sc.clean_podcast_audio(self.root, preview=False)
        self.assertEqual(res['removed'], 1)
        self.assertEqual(res['bytes'], len(b'AUDIO OK'))
        self.assertFalse(p_ok.exists())
        self.assertTrue(p_plain.exists())
        self.assertTrue(p_pend.exists())
        self.assertTrue(orphan.exists())
        self.assertTrue(sym.is_symlink() and outside.exists())

        tomb = sc.tombstone_path(self.root, sha_ok)
        self.assertTrue(tomb.is_file())
        t = json.loads(tomb.read_text())
        self.assertEqual(t['url'], 'https://example.org/ep.mp3')
        self.assertEqual(t['sha256'], sha_ok)
        self.assertEqual(t['bytes'], len(b'AUDIO OK'))
        self.assertTrue(t['deleted_at'])

        # Store.imports() + validate_item() + presentation() + add_context() do not break when tombstoned
        # Also test warm _import_cache BEFORE cleanup -> cleanup -> Store.imports() AFTER cleanup!
        store = Store(self.root)
        self.addCleanup(store.close)
        # Re-create audio temporarily? Use ep_pend's warm cache pattern on a fresh store with another episode:
        ep_warm, p_warm, _ = _make_episode(self.root, 'ep-warm', adopt=True, audio_bytes=b'AUDIO WARM')
        items_before, q_before, _ = store.imports()
        self.assertEqual(q_before, [])
        self.assertTrue(any(i['id'] == 'ep-warm' for i in items_before))
        sc.clean_podcast_audio(self.root, preview=False)
        self.assertFalse(p_warm.exists())

        items, q, _ = store.imports()
        self.assertEqual(q, [])
        ok_item = next(i for i in items if i['id'] == 'ep-ok')
        self.assertTrue(any(i['id'] == 'ep-warm' for i in items))
        ctx = insight_view.add_context([copy.deepcopy(ok_item)], self.root)[0]
        self.assertFalse(ctx.get('_audio_available', True))
        self.assertTrue(ctx.get('_audio_cleaned'))
        pres = podcast_reading.presentation(ok_item, self.root)
        self.assertFalse(pres.get('_audio_available', True))
        self.assertTrue(pres.get('_audio_cleaned'))

        # Untombstoned missing audio still fails validation
        tomb.unlink()
        with self.assertRaises(ValueError):
            validate_item(ok_item, self.root)

    def test_auto_cleanup_runs_after_podcast_job_adoption(self):
        audio_dir = self.root / 'imports/podcast/audio'
        audio_dir.mkdir(parents=True, exist_ok=True)
        audio_bytes = b'AUTO ADOPT AUDIO'
        asha = hashlib.sha256(audio_bytes).hexdigest()
        apath = audio_dir / f'{asha}.mp3'
        apath.write_bytes(audio_bytes)
        model = self.root / 'model.bin'
        model.write_bytes(b'SYNTHETIC MODEL')
        desc = 'SYNTHETIC show'
        dsha = hashlib.sha256(desc.encode()).hexdigest()
        item = {
            'schema_version': '1.0', 'id': 'ep-auto', 'kind': 'episode', 'title': 'SYNTHETIC auto',
            'source': {'system': 'PublisherRSS', 'name': 'SYNTHETIC', 'url': 'https://example.org/ep-auto',
                       'record_id': 'ep-auto', 'published_at': None, 'captured_at': '2026-12-01T00:00:00Z'},
            'content': {'text': desc, 'sha256': dsha},
            'evidence': [{'id': 'p0', 'kind': 'text', 'content_sha256': dsha, 'locator': {'start': 0, 'end': len(desc)}}],
            'processing': {'is_fixture': False},
            'podcast': {'audio_url': 'https://example.org/auto.mp3'},
        }
        item['_key'] = 'PublisherRSS:ep-auto'
        item['_revision'] = revision(item)
        params = {'engine': 'SYNTHETIC', 'model_sha256': pp.sha256_file(model), 'model': model.name,
                  'language': 'zh', 'gpu': True, 'whisper_version': 'T', 'ffmpeg_version': 'T'}

        def fake_asr(audio, m, workdir, *a, provenance_out=None, **kw):
            doc = {'transcription': [{'offsets': {'from': 0, 'to': 5000}, 'text': 'a'},
                                     {'offsets': {'from': 5000, 'to': 10000}, 'text': 'b'}]}
            raw = json.dumps(doc).encode()
            h = pp.sha256_bytes(raw)
            rp = workdir / f'asr-raw-{h}.json'
            rp.write_bytes(raw)
            prov = {'audio_sha256': pp.sha256_file(audio), 'raw_asr_sha256': h, 'model_sha256': pp.sha256_file(m),
                    'raw_asr_filename': rp.name, 'tool_version': 'T', 'ffmpeg_version': 'T', 'model_name': m.name,
                    'completed_at': '2026-12-01T00:00:00Z', 'processing_seconds': 1, 'duration_ms': 10000}
            provenance_out.update(prov)
            return pp.parse_whisper_json(doc), 'T'

        with patch.object(pj, 'config', return_value=(model, params)), patch.object(pj, 'missing_tools', return_value=[]), \
             patch.object(pj, 'measure_audio', return_value=10000), \
             patch.object(pj, '_publisher_draft', return_value=None), \
             patch.object(pj.shutil, 'disk_usage', return_value=Mock(free=10 * 1024**3)), \
             patch.object(pp, 'download_audio', return_value=(apath, asha, 'audio/mpeg')), \
             patch.object(pp, 'transcribe', side_effect=fake_asr), \
             patch.object(pj.podcast_speakers, 'start_background', return_value=False):
            job = pj.start(self.root, item)
            for _ in range(200):
                cur = pj.read(self.root, job['id'])
                if cur['status'] != 'RUNNING' and job['id'] not in pj._ACTIVE:
                    break
                time.sleep(0.01)
            self.assertEqual(cur['status'], 'ADOPTED')
            self.assertFalse(apath.exists())
            self.assertTrue(sc.tombstone_path(self.root, asha).is_file())


class C2ImageCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_lru_eviction_updates_manifest_respects_atime_and_symlinks(self):
        cache = self.root / 'candidate/media/cache'
        cache.mkdir(parents=True)
        ids = []
        for idx, age_s in enumerate((300, 200, 100)):
            b = bytes([idx + 1]) * 60
            h = hashlib.sha256(f'img-{idx}'.encode()).hexdigest()
            ids.append(h)
            bp = cache / f'{h}.bin'
            mp = cache / f'{h}.json'
            bp.write_bytes(b)
            mp.write_text(json.dumps({'sha256': hashlib.sha256(b).hexdigest(), 'mime': 'image/png', 'bytes': len(b)}))
            t = time.time() - age_s
            os.utime(bp, (t, t))
            os.utime(mp, (t, t))

        # Serve oldest (ids[0]) via candidate_media.fetch -> updates its atime so ids[1] becomes LRU
        manifest_path = self.root / 'candidate/media/manifest.json'
        manifest_path.write_text(json.dumps({
            'items': {'rev1': {'images': [{'id': ids[0], 'url': 'https://mmbiz.qpic.cn/a.png'}]}},
            'cache': {i: {'bytes': 60} for i in ids},
        }))
        candidate_media.fetch(self.root, 'rev1', ids[0])

        # Symlink inside cache must never be followed or deleted
        outside = self.root / 'outside.bin'
        outside.write_bytes(b'X' * 500)
        (cache / ('f' * 64 + '.bin')).symlink_to(outside)

        # Cap allows ~2 entries (e.g. 320 bytes total -> keep ids[0] and ids[2], evict ids[1])
        one_sz = (cache / f'{ids[0]}.bin').stat().st_size + (cache / f'{ids[0]}.json').stat().st_size
        res = sc.prune_image_cache(self.root, cap_bytes=one_sz * 2 + 10)
        self.assertEqual(res['removed'], 2)  # bin + json of ids[1]
        self.assertTrue((cache / f'{ids[0]}.bin').exists())
        self.assertFalse((cache / f'{ids[1]}.bin').exists())
        self.assertFalse((cache / f'{ids[1]}.json').exists())
        self.assertTrue((cache / f'{ids[2]}.bin').exists())
        self.assertTrue(outside.exists())

        updated_manifest = json.loads(manifest_path.read_text())
        self.assertNotIn(ids[1], updated_manifest['cache'])
        self.assertIn(ids[0], updated_manifest['cache'])
        self.assertIn('rev1', updated_manifest['items'])

    def test_never_raises_on_symlinked_cache_dir(self):
        target = self.root / 'real'
        target.mkdir()
        (self.root / 'candidate/media').mkdir(parents=True)
        (self.root / 'candidate/media/cache').symlink_to(target)
        res = sc.prune_image_cache(self.root, cap_bytes=10)
        self.assertEqual(res['removed'], 0)


class C3RefreshStepsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def test_promotes_newer_checkpoint_to_receipt_and_keeps_active_and_crashed(self):
        ref = self.root / 'workspace/refresh'
        done = ref / '20261210T100000000000-aaaaaa'
        done.mkdir(parents=True)
        (done / '2026-12-10T100001+0000-111111.json').write_text(json.dumps({
            'id': done.name, 'started_at': '2026-12-10T10:00:00Z', 'updated_at': '2026-12-10T10:00:01Z',
            'status': 'RUNNING', 'model_calls': [{'run': 'r1', 'identity': 'id1', 'state': 'RESERVED'}],
        }))
        (done / 'receipt.json').write_text(json.dumps({
            'id': done.name, 'started_at': '2026-12-10T10:00:00Z', 'updated_at': '2026-12-10T10:00:05Z',
            'status': 'PARTIAL', 'youdianyisi': {'state': 'RUNNING'},
            'model_calls': [{'run': 'r1', 'identity': 'id1', 'state': 'FAILED'}],
        }))
        # Post-receipt background update (like _youdianyisi_background)
        (done / '2026-12-10T100100+0000-222222.json').write_text(json.dumps({
            'id': done.name, 'started_at': '2026-12-10T10:00:00Z', 'updated_at': '2026-12-10T10:01:00Z',
            'status': 'PARTIAL', 'youdianyisi': {'state': 'DONE'},
            'model_calls': [{'run': 'r1', 'identity': 'id1', 'state': 'FAILED'}],
        }))

        # Active run stays untouched
        active = ref / '20261211T100000000000-bbbbbb'
        active.mkdir()
        (active / '2026-12-11T100001+0000-333333.json').write_text(json.dumps({
            'id': active.name, 'started_at': '2026-12-11T10:00:00Z', 'updated_at': '2026-12-11T10:00:01Z', 'status': 'RUNNING',
        }))

        # Symlink step file is never deleted
        outside = self.root / 'keep.json'
        outside.write_text('{}')
        (done / 'sym.json').symlink_to(outside)

        res = sc.prune_refresh_steps(self.root, active_id=active.name)
        self.assertEqual(res['removed'], 2)
        self.assertTrue((done / 'receipt.json').is_file())
        self.assertEqual(sorted(p.name for p in done.iterdir()), ['receipt.json', 'sym.json'])
        self.assertTrue(outside.exists())
        receipt = json.loads((done / 'receipt.json').read_text())
        self.assertEqual(receipt['youdianyisi']['state'], 'DONE')
        self.assertTrue((active / '2026-12-11T100001+0000-333333.json').is_file())

        # Refresh._previous_calls() still reads model_calls from receipt.json
        store = Store(self.root)
        self.addCleanup(store.close)
        prev = store.refresh._previous_calls('id1')
        self.assertEqual(len(prev), 1)
        self.assertEqual(prev[0]['run'], 'r1')


class C4ModelRunsArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()

    def _make_run(self, rel: str, name: str, files: dict, age_days: int):
        d = self.root / rel / name
        d.mkdir(parents=True, exist_ok=True)
        ts = time.time() - age_days * 86400
        for fname, content in files.items():
            fp = d / fname
            fp.write_text(content if isinstance(content, str) else json.dumps(content))
            os.utime(fp, (ts, ts))
        # Reset directory mtime to "now" (simulating APFS clone) to verify file mtimes are checked
        now = time.time()
        os.utime(d, (now, now))
        return d

    def test_compresses_old_unreferenced_runs_protects_retry_ledgers_and_symlinks_and_readers_work(self):
        # Old unreferenced model-run (Deep v2 run so codex_backend.latest_observation checks it)
        old_deep = self._make_run('model-runs', 'deep-reader-v2-20261015T000000', {
            'execution.json': {'requested': {'model': 'gpt-6.2-sol', 'effort': 'medium'}, 'cli_binary': '/usr/bin/true',
                               'cli_version': '1.0', 'status': 'RETURNED', 'exit_code': 0, 'finished_at': '2026-10-15T00:00:00Z'},
            'prompt.txt': 'SYNTHETIC PROMPT',
        }, age_days=45)

        # Old focus run
        old_focus = self._make_run('focus-brief/runs', 'focus-20261016T000000', {
            'execution.json': {'requested': {'model': 'gpt-5.6-luna', 'effort': 'medium'}, 'status': 'RETURNED'},
        }, age_days=45)

        # Recent run (<30 days)
        new_run = self._make_run('reading-records/runs', 'rec-20261205T000000', {'execution.json': {'status': 'RETURNED'}}, age_days=5)

        # Old run referenced by failed retry state in candidate/user-clicks
        protected_run = self._make_run('model-runs', 'deep-20261017T191050', {
            'execution.json': {'usage': {'input_tokens': 10}},
            'provider-response.json': {'choices': [{'finish_reason': 'length'}]},
        }, age_days=45)
        clicks = self.root / 'candidate/user-clicks'
        clicks.mkdir(parents=True)
        cid = 'b' * 64
        (clicks / f'{cid}.json').write_text(json.dumps({
            'id': cid, 'status': 'ERROR', 'analysis_strategy': 'shared-intelligence-v2',
            'result': {'diagnostic': {'run': 'deep-20261017T191050'}},
        }))

        # Token ledgers stay untouched
        ledger1 = self.root / 'model-usage.jsonl'
        ledger1.write_text('{"tokens":100}\n')
        ledger2 = self.root / 'focus-brief/usage-ledger.jsonl'
        ledger2.parent.mkdir(parents=True, exist_ok=True)
        ledger2.write_text('{"call_id":"done1","status":"RETURNED"}\n')

        # Symlink run folder is skipped
        outside = self.root / 'outside_run'
        outside.mkdir()
        (outside / 'x.txt').write_text('keep')
        (self.root / 'model-runs/sym-run').symlink_to(outside)

        prev = sc.compress_old_model_runs(self.root, preview=True)
        self.assertEqual(prev['compressed'], 2)

        res = sc.compress_old_model_runs(self.root, preview=False)
        self.assertEqual(res['compressed'], 2)
        self.assertFalse(old_deep.exists())
        self.assertTrue((self.root / 'model-runs/deep-reader-v2-20261015T000000.tar.gz').is_file())
        self.assertFalse(old_focus.exists())
        self.assertTrue((self.root / 'focus-brief/runs/focus-20261016T000000.tar.gz').is_file())
        self.assertTrue(new_run.is_dir())
        self.assertTrue(protected_run.is_dir())
        self.assertTrue((outside / 'x.txt').exists())
        self.assertEqual(ledger1.read_text(), '{"tokens":100}\n')
        self.assertEqual(ledger2.read_text(), '{"call_id":"done1","status":"RETURNED"}\n')

        # Readers still handle the compressed form!
        self.assertEqual(sc.read_run_file(old_deep, 'prompt.txt'), b'SYNTHETIC PROMPT')
        obs = codex_backend.latest_observation(self.root, 'gpt-6.2-sol', '/usr/bin/true', '1.0')
        self.assertEqual(obs.get('state'), 'VERIFIED')
        self.assertEqual(obs.get('run'), 'deep-reader-v2-20261015T000000')

        # Compressed connection-semantic run still counts in model_routes.evidence
        old_conn = self._make_run('connection-semantic', '20261015T000000Z-abcd1234', {
            'execution.json': {'status': 'RETURNED', 'requested': {'model': 'gpt-6-luna'}},
            'response.json': {'pairs': []},
        }, age_days=45)
        sc.compress_old_model_runs(self.root, preview=False)
        self.assertFalse(old_conn.exists())
        ev = model_routes.evidence(self.root)
        self.assertIn(('gpt-6-luna', 'connection-comparison'), ev)

        # Compressed deep click diagnostic still readable in candidate_clicks.read
        old_click_run = self._make_run('model-runs', 'deep-20261014T000000123456', {
            'execution.json': {'usage': {'prompt_tokens': 10, 'completion_tokens': 5}},
            'provider-response.json': {'choices': [{'finish_reason': 'length'}]},
        }, age_days=45)
        cid2 = 'c' * 64
        (clicks / f'{cid2}.json').write_text(json.dumps({
            'id': cid2, 'status': 'ERROR', 'analysis_strategy': 'deep-v1',
            'result': {'diagnostic': {'run': 'deep-20261014T000000123456'}},
        }))
        # Remove click file temporarily to compress old_click_run, then restore click file and read
        saved_click = (clicks / f'{cid2}.json').read_text()
        (clicks / f'{cid2}.json').unlink()
        sc.compress_old_model_runs(self.root, preview=False)
        self.assertFalse(old_click_run.exists())
        (clicks / f'{cid2}.json').write_text(saved_click)
        read_click = candidate_clicks.read(self.root, cid2)
        self.assertEqual(read_click.get('finish_reason'), 'length')


class C5StorageEndpointTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'workspace/events').mkdir(parents=True)
        (self.root / 'publisher/acquisitions/2026-10-01T000000+0000').mkdir(parents=True)
        (self.root / 'publisher/acquisitions/2026-10-01T000000+0000/a.xml').write_text('old snapshot')
        for r in ('20261209T080000-aaa', '20261210T080000-bbb', '20261211T080000-ccc'):
            d = self.root / 'workspace/refresh' / r
            d.mkdir(parents=True)
            (d / 'receipt.json').write_text(json.dumps({'id': r, 'started_at': '2026-12-10T00:00:00Z', 'status': 'SUCCESS'}))
        (self.root / 'backups/b1').mkdir(parents=True)
        (self.root / 'backups/b1/x.txt').write_text('backup')
        self.srv = make_server(self.root, port=0)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.store.close)
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.srv.server_port}'

    def _req(self, method, path, body=None, csrf=True, agent_test=False):
        headers = {}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            headers['Content-Type'] = 'application/json'
        if method == 'POST':
            headers['Origin'] = self.base
            if csrf:
                headers['X-Workspace-CSRF'] = self.srv.token
        if agent_test:
            headers['X-Agent-Test'] = '1'
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_storage_get_cache_and_clean_preview_confirm_and_rules(self):
        status, st = self._req('GET', '/api/storage')
        self.assertEqual(status, 200)
        self.assertEqual(len(st['categories']), 9)
        self.assertIs(st['rules']['auto_prune_library_text'], False)
        self.assertIs(st['library_retention_confirmed'], False)
        self.assertTrue(all(v for k, v in st['rules'].items() if k != 'auto_prune_library_text'))
        by_id = {c['id']: c for c in st['categories']}
        self.assertFalse(by_id['content']['cleanable'])
        self.assertFalse(by_id['backups']['cleanable'])
        self.assertTrue(by_id['snapshots']['cleanable'])
        self.assertTrue(by_id['library_text']['cleanable'])
        self.assertGreater(by_id['snapshots']['bytes'], 0)

        # Cached across GETs; /api/state never touches _storage_cache
        first_ts = st['computed_at']
        _, st2 = self._req('GET', '/api/storage')
        self.assertEqual(st2['computed_at'], first_ts)

        # CSRF check on POST
        code, _ = self._req('POST', '/api/storage/clean', {'category': 'snapshots', 'confirm': False}, csrf=False)
        self.assertEqual(code, 403)

        # Non-cleanable refused
        code, _ = self._req('POST', '/api/storage/clean', {'category': 'content', 'confirm': True})
        self.assertEqual(code, 400)

        # Preview does not delete
        code, prev = self._req('POST', '/api/storage/clean', {'category': 'snapshots', 'confirm': False}, agent_test=True)
        self.assertEqual(code, 200)
        self.assertFalse(prev['confirm'])
        self.assertEqual(prev['files'], 1)
        self.assertTrue((self.root / 'publisher/acquisitions/2026-10-01T000000+0000/a.xml').exists())

        # Confirm executes and updates cached storage
        code, done = self._req('POST', '/api/storage/clean', {'category': 'snapshots', 'confirm': True}, agent_test=True)
        self.assertEqual(code, 200)
        self.assertTrue(done['confirm'])
        self.assertFalse((self.root / 'publisher/acquisitions/2026-10-01T000000+0000').exists())
        new_by_id = {c['id']: c for c in done['storage']['categories']}
        self.assertEqual(new_by_id['snapshots']['bytes'], 0)

        # Rules persist via /api/settings
        with patch.dict('os.environ', {'PERSONAL_INSIGHT_MAIN': '1'}):
            code, saved = self._req('POST', '/api/settings', {'action': 'storage_rules', 'auto_clean_podcast_audio': False})
            self.assertEqual(code, 200)
            self.assertFalse(saved['settings']['storage_rules']['auto_clean_podcast_audio'])
            _, st3 = self._req('GET', '/api/storage?refresh=1')
            self.assertFalse(st3['rules']['auto_clean_podcast_audio'])

    def test_audio_endpoint_returns_404_when_tombstoned_and_refresh_hooks_never_raise(self):
        ep, apath, asha = _make_episode(self.root, 'ep-404', adopt=True, audio_bytes=b'AUDIO 404')
        sc.clean_podcast_audio(self.root, preview=False)
        self.assertFalse(apath.exists())
        code, body = self._req('GET', '/api/audio/PublisherRSS:ep-404')
        self.assertEqual(code, 404)
        self.assertIn('音频', body['error'])

        # Refresh pipeline never fails even if cleanup hooks raise
        item_file = next((self.root / 'imports').glob('*/*.json')) if list((self.root / 'imports').glob('wechat/*.json')) else None
        mgr = self.srv.store.refresh
        with patch.object(mgr, 'check_brief_models'), \
             patch.object(mgr, '_acquire', return_value=[{'name': 'test', 'status': 'SUCCESS'}]), \
             patch('snapshot_retention.prune', side_effect=RuntimeError('boom1')), \
             patch('storage_cleanup.prune_image_cache', side_effect=RuntimeError('boom2')), \
             patch('storage_cleanup.compress_old_model_runs', side_effect=RuntimeError('boom3')), \
             patch('storage_cleanup.prune_refresh_steps', side_effect=RuntimeError('boom4')):
            mgr.start(mode='brief')
            mgr.thread.join(5)
            st = mgr.status()['latest']
            self.assertEqual(st['status'], 'SUCCESS')

    def test_compressed_run_recovery_for_deep_v2_and_quick(self):
        # Verify deep_reader_v2.recover & podcast_quick.generate can read from .tar.gz
        ep, _, _ = _make_episode(self.root, 'ep-rec', adopt=True, audio_bytes=b'AUDIO REC')
        run_name = 'deep-reader-v2-20261010T000000'
        run_dir = self.root / 'model-runs' / run_name
        run_dir.mkdir(parents=True)
        (run_dir / 'prompt.txt').write_text('p')
        (run_dir / 'execution.json').write_text(json.dumps({'exit_code': 1}))
        ts = time.time() - 45 * 86400
        for f in run_dir.iterdir():
            os.utime(f, (ts, ts))
        sc.compress_old_model_runs(self.root, preview=False)
        self.assertFalse(run_dir.exists())
        self.assertTrue(run_dir.with_name(run_name + '.tar.gz').is_file())
        # Degrades gracefully with clear error when prompt/exit_code doesn't match (never FileNotFoundError)
        with self.assertRaises(ValueError):
            deep_reader_v2.recover(ep, {'provider': 'codex-cli', 'model': 'gpt-6.2-sol', 'effort': 'medium'}, self.root, {'objective': 'open_discovery', 'decision_context': {}}, run_name)
        with self.assertRaises(ValueError):
            podcast_quick.generate(ep, {'model': 'gpt-5.6-luna', 'effort': 'medium'}, self.root, run_dir, recovered_run=run_dir)


if __name__ == '__main__':
    unittest.main()


class FailedPreviewKeptTest(unittest.TestCase):
    """Review fix 12-11: run folders holding a failed draft stay uncompressed, because the reader globs them."""
    def test_failed_preview_folder_not_compressed(self):
        import storage_cleanup as sc, tempfile, os, time
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            run = root / 'model-runs' / 'shared-20261001T000000000000'; run.mkdir(parents=True)
            (run / 'shared-failed-preview.json').write_text('{}'); (run / 'execution.json').write_text('{}')
            old = time.time() - 60 * 86400
            for f in run.iterdir(): os.utime(f, (old, old))
            out = sc.compress_old_model_runs(root)
            self.assertEqual(out['compressed'], 0)
            self.assertTrue(run.is_dir())


class DayOneCleanableSummaryTests(unittest.TestCase):
    """A6: day-one storage summary separates total category bytes from actually cleanable bytes."""
    def test_day_one_snapshots_cache_and_runs_report_zero_cleanable_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            snap = root / 'rss/acquisitions/2026-12-19T100000+0000'
            snap.mkdir(parents=True)
            (snap / 'feed.sanitized.xml').write_bytes(b'x' * 50000)
            cache = root / 'candidate/media/cache'
            cache.mkdir(parents=True)
            (cache / 'a.bin').write_bytes(b'y' * 10000)
            (cache / 'a.json').write_text(json.dumps({'sha256': '0' * 64}))
            run = root / 'model-runs/focus-20261219T100000'
            run.mkdir(parents=True)
            (run / 'execution.json').write_text('{}')
            ref = root / 'workspace/refresh/20261219T100000-aaa'
            ref.mkdir(parents=True)
            (ref / 'receipt.json').write_text(json.dumps({'id': '20261219T100000-aaa', 'started_at': '2026-12-19T10:00:00Z', 'status': 'SUCCESS'}))

            st = sc.storage_summary(root)
            by_id = {c['id']: c for c in st['categories']}
            self.assertGreater(by_id['snapshots']['bytes'], 0)
            self.assertEqual(by_id['snapshots']['cleanable_bytes'], 0)
            self.assertGreater(by_id['image_cache']['bytes'], 0)
            self.assertEqual(by_id['image_cache']['cleanable_bytes'], 0)
            self.assertGreater(by_id['model_runs']['bytes'], 0)
            self.assertEqual(by_id['model_runs']['cleanable_bytes'], 0)
            self.assertEqual(st['cleanable_bytes'], 0)
