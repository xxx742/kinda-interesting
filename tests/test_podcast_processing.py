from paths import SERVER_FILE
import json
import io
import importlib.util
import tempfile
import gzip
import unittest
from pathlib import Path
from unittest import mock

import podcast_processing as pp


class PodcastProcessingTests(unittest.TestCase):
    def test_official_word_transcript_becomes_timed_paragraphs_without_text_rewrite(self):
        segments = pp.parse_platform_transcript([
            {"startMs": 1000, "durationMs": 250, "text": "我们"},
            {"startMs": 1300, "durationMs": 300, "text": "先做这件事。"},
            {"startMs": 5000, "durationMs": 200, "text": "然后"},
        ])
        self.assertEqual(segments, [
            {"id": "seg-00001", "start_ms": 1000, "end_ms": 1600, "text": "我们先做这件事。", "timing_basis": {"start": "platform_startMs", "end": "platform_durationMs"}},
            {"id": "seg-00002", "start_ms": 5000, "end_ms": 5200, "text": "然后", "timing_basis": {"start": "platform_startMs", "end": "platform_durationMs"}},
        ])
        with self.assertRaisesRegex(pp.ProcessingError, "chronological"):
            pp.parse_platform_transcript([{"startMs": 1000, "durationMs": 100, "text": "a"},
                                          {"startMs": 900, "durationMs": 100, "text": "b"}])

    def test_unreviewed_transcript_never_becomes_fragment_candidates(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio = root / "imports/podcast/audio/episode.wav"
            audio.parent.mkdir(parents=True); audio.write_bytes(b"audio")
            digest = pp.sha256_file(audio)
            transcript = {"version": "xiaoyuzhou-official-platform-transcript", "origin": "xiaoyuzhou_official_transcript",
                          "source_transcript_sha256": "a" * 64,
                          "segments": [{"id": "seg-1", "start_ms": 0, "end_ms": 1000, "text": "完整段落"}]}
            item = pp._make_item("episode-12345678", "title", "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                                 None, root, audio, digest, 1000, transcript, is_fixture=False)
            self.assertEqual(item["candidates"], [])
            self.assertIn("transcript", item)
            self.assertIn("does not create insight claims", " ".join(item["processing"]["limitations"]).lower())

    def test_known_tiny_chinese_asr_is_hidden_from_current_export_and_marked_partial(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio = root / "imports/podcast/audio/episode.wav"
            audio.parent.mkdir(parents=True); audio.write_bytes(b"audio")
            digest = pp.sha256_file(audio)
            transcript = {"version": f"whisper.cpp:test;model_sha256:{pp.TINY_MODEL_SHA256}",
                          "segments": [{"id": "seg-1", "start_ms": 0, "end_ms": 1000, "text": "明显不可靠"}]}
            item = pp._make_item("episode-12345678", "title", "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                                 None, root, audio, digest, 1000, transcript, is_fixture=False)
            self.assertNotIn("transcript", item)
            self.assertEqual(item["candidates"], [])
            self.assertEqual(item["processing"]["status"], "partial")
            self.assertIn("quality gate blocked", " ".join(item["processing"]["limitations"]).lower())
            self.assertEqual(item["access"]["reason"], "现有中文 tiny 转写质量不合格，历史稿已保留；当前仅显示节目简介与原音，逐字稿待恢复。")
            pp._validate_item(item, root)

    def test_single_correction_does_not_unblock_tiny_transcript_export(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            eid = "episode-12345678"
            work_dir = root / "podcast-work" / eid
            work_dir.mkdir(parents=True)
            audio = root / "imports/podcast/audio/episode.m4a"
            audio.parent.mkdir(parents=True)
            audio.write_bytes(b"audio bytes")
            digest = pp.sha256_file(audio)
            first = pp._version_transcript(
                work_dir,
                [{"id": "seg-1", "start_ms": 0, "end_ms": 1000, "text": "明显不可靠原文"}],
                f"whisper.cpp:test;model_sha256:{pp.TINY_MODEL_SHA256}",
                audio_sha256=digest,
            )
            legacy_v001 = json.loads(first.read_text(encoding="utf-8"))
            legacy_v001.pop("source_model_sha256", None)
            legacy_v001.pop("quality_blocked", None)
            first.write_text(json.dumps(legacy_v001, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            original_bytes = first.read_bytes()
            state = {
                "title": "Episode", "url": f"https://www.xiaoyuzhoufm.com/episode/{eid}",
                "published_at": None, "description": "节目简介，不是逐字稿。",
                "audio_relative_path": "imports/podcast/audio/episode.m4a",
                "audio_sha256": digest, "duration_ms": 1000, "is_fixture": False,
            }
            (work_dir / "episode.json").write_text(json.dumps(state), encoding="utf-8")

            with mock.patch.object(pp.sys, "stdout", io.StringIO()):
                pp._cmd_correct(pp.argparse.Namespace(
                    data_root=str(root), episode_id=eid, segment_id="seg-1",
                    text="改正一个词", operator="test",
                ))
                corrected = pp._find_latest_transcript(work_dir)
                corrected_doc = pp._read_transcript(corrected)
                pp._cmd_export(pp.argparse.Namespace(data_root=str(root), episode_id=eid))

            self.assertEqual(first.read_bytes(), original_bytes)
            self.assertEqual(corrected_doc["version"], "human-correction:test")
            self.assertTrue(corrected_doc["quality_blocked"])
            self.assertEqual(corrected_doc["source_model_sha256"], pp.TINY_MODEL_SHA256)
            exports = list((root / "imports/podcast").glob(f"xiaoyuzhou-{eid}-*.json"))
            self.assertEqual(len(exports), 1)
            item = json.loads(exports[0].read_text(encoding="utf-8"))
            self.assertNotIn("transcript", item)
            self.assertEqual(item["content"]["text"], "节目简介，不是逐字稿。")
            self.assertEqual(item["evidence"], [])
            self.assertEqual(item["candidates"], [])
            self.assertEqual(item["access"]["reason"], "现有中文 tiny 转写质量不合格，历史稿已保留；当前仅显示节目简介与原音，逐字稿待恢复。")
            self.assertIn("audio", item)
            pp._validate_item(item, root)

    def test_episode_url_is_strict(self):
        canonical, eid = pp.safe_episode_url("https://www.xiaoyuzhoufm.com/episode/6669a8d5c26e396a365059a8")
        self.assertEqual(eid, "6669a8d5c26e396a365059a8")
        self.assertEqual(canonical, "https://www.xiaoyuzhoufm.com/episode/6669a8d5c26e396a365059a8")
        for url in ("http://www.xiaoyuzhoufm.com/episode/6669a8d5c26e396a365059a8",
                    "https://evil.example/episode/6669a8d5c26e396a365059a8",
                    "https://www.xiaoyuzhoufm.com/episode/short",
                    "https://user@www.xiaoyuzhoufm.com/episode/6669a8d5c26e396a365059a8",
                    "https://www.xiaoyuzhoufm.com:bad/episode/6669a8d5c26e396a365059a8"):
            with self.subTest(url=url), self.assertRaises(pp.ProcessingError):
                pp.safe_episode_url(url)

    def test_page_requires_exact_pageprops_episode_id(self):
        html = b'<script id="__NEXT_DATA__" type="application/json">{"props":{"pageProps":{"episode":{"eid":"other-id"}}}}</script>'
        with mock.patch.object(pp, "_request", return_value=(200, {"content-type": "text/html"}, html, "https://www.xiaoyuzhoufm.com/episode/wanted-id")):
            with self.assertRaisesRegex(pp.ProcessingError, "mismatch"):
                pp.fetch_episode("https://www.xiaoyuzhoufm.com/episode/wanted-id")

    def test_page_extracts_metadata_without_inventing_publish_time(self):
        html = b'<script id="__NEXT_DATA__">{"props":{"pageProps":{"episode":{"eid":"wanted-id","title":"A title","enclosure":{"url":"https://media.example/audio.mp3"}}}}}</script>'
        with mock.patch.object(pp, "_request", return_value=(200, {"content-type": "text/html"}, html, "https://www.xiaoyuzhoufm.com/episode/wanted-id")):
            ep, eid, _ = pp.fetch_episode("https://www.xiaoyuzhoufm.com/episode/wanted-id")
        m = pp.episode_metadata(ep)
        self.assertEqual(eid, "wanted-id")
        self.assertEqual(m["title"], "A title")
        self.assertEqual(m["audio_url"], "https://media.example/audio.mp3")
        self.assertIsNone(m["published_at"])

    def test_page_metadata_prefers_native_transcript_media_id(self):
        self.assertEqual(pp.episode_metadata({"eid": "x", "media": {"id": "external-url"},
                                              "transcriptMediaId": "native/transcript.m4a"})["media_id"],
                         "native/transcript.m4a")

    def test_official_fetch_uses_episode_media_id_and_keeps_token_off_cdn_request(self):
        token = "private-test-token"
        page = {"eid": "wanted-id", "media": {"id": "https://external.example/audio.mp3"}}
        calls = []
        def fake_request(url, **kwargs):
            calls.append((url, kwargs))
            if "/v1/episode/get" in url:
                return 200, {}, b'{"data":{"eid":"wanted-id","transcriptMediaId":"native-media"}}', url
            if "episode-transcript/get" in url:
                return 200, {}, b'{"data":{"transcriptUrl":"https://cdn.example/signed.json"}}', url
            return 200, {}, '[{"startMs":0,"durationMs":1000,"text":"完整原句。"}]'.encode(), url
        with mock.patch.object(pp, "fetch_episode", return_value=(page, "wanted-id", "https://www.xiaoyuzhoufm.com/episode/wanted-id")), \
             mock.patch.object(pp, "_request", side_effect=fake_request):
            segments, raw, media_id = pp.fetch_official_transcript("wanted-id",
                "https://www.xiaoyuzhoufm.com/episode/wanted-id", token)
        self.assertEqual(media_id, "native-media")
        self.assertEqual(segments[0]["text"], "完整原句。")
        self.assertEqual(json.loads(calls[1][1]["body"]), {"eid": "wanted-id", "mediaId": "native-media"})
        self.assertEqual(calls[1][1]["headers"]["x-jike-access-token"], token)
        self.assertNotIn("x-jike-access-token", calls[2][1]["headers"])
        self.assertNotIn(token.encode(), raw)

    def test_sms_login_is_explicit_and_keeps_access_token_in_memory_only(self):
        calls = []
        token = "local-memory-test-token"
        def fake_request(url, **kwargs):
            calls.append((url, kwargs))
            if url.endswith("/login-with-sms"):
                return 200, {"x-jike-access-token": token}, b"", url
            return 200, {}, b"{}", url
        class TTY(io.StringIO):
            def isatty(self): return True
        with mock.patch.object(pp.sys, "stdin", TTY("+33\ny\n")), \
             mock.patch.object(pp.getpass, "getpass", side_effect=["+33123456789", "123456"]), \
             mock.patch.object(pp, "_request", side_effect=fake_request):
            self.assertEqual(pp.login_for_one_transcript(), token)
        self.assertEqual([url.rsplit("/", 1)[-1] for url, _ in calls], ["send-code", "login-with-sms"])
        self.assertEqual(json.loads(calls[0][1]["body"]), {"mobilePhoneNumber": "+33123456789", "areaCode": "+33"})
        self.assertEqual(json.loads(calls[1][1]["body"]), {"areaCode": "+33", "verifyCode": "123456", "mobilePhoneNumber": "+33123456789"})
        self.assertEqual(calls[0][0], "https://podcaster-api.xiaoyuzhoufm.com/v1/auth/send-code")
        self.assertEqual(calls[0][1]["headers"]["User-Agent"], "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/146.0.0.0 Safari/537.36")
        self.assertTrue(all(args["redact_error_body"] for _, args in calls))
        self.assertTrue(all("token" not in str(args) for _, args in calls))

    def test_sms_confirmation_n_sends_no_request(self):
        class TTY(io.StringIO):
            def isatty(self): return True
        with (mock.patch.object(pp.sys, "stdin", TTY("+86\nN\n")),
              mock.patch.object(pp.getpass, "getpass", return_value="13800138000"),
              mock.patch.object(pp, "_request") as request):
            with self.assertRaisesRegex(pp.ProcessingError, "cancelled; no message was sent"):
                pp.login_for_one_transcript()
        request.assert_not_called()

    def test_sms_error_diagnostic_allows_structured_code_only(self):
        phone = "13800138000"
        token = "private-token-value"
        body = json.dumps({"code": "BAD_REQUEST", "message": f"phone={phone} token={token}"}).encode()
        class Response:
            status = 400
            def getheaders(self): return []
            def read(self, n=-1): return body
        class Conn:
            def __init__(self, *a, **kw): pass
            def request(self, *a, **kw): pass
            def getresponse(self): return Response()
            def close(self): pass
        with mock.patch.object(pp, "_resolve_public", return_value=["8.8.8.8"]), mock.patch.object(pp, "_PinnedHTTPS", Conn):
            with self.assertRaises(pp.ProcessingError) as caught:
                pp._request("https://podcaster-api.xiaoyuzhoufm.com/v1/auth/send-code", limit=1000,
                            allow_hosts={"podcaster-api.xiaoyuzhoufm.com"}, redact_error_body=True,
                            safe_provider_error_code=True, redact_values=(phone,))
        message = str(caught.exception)
        self.assertIn("provider code BAD_REQUEST", message)
        self.assertNotIn(phone, message)
        self.assertNotIn(token, message)
        self.assertNotIn("message=", message)
        self.assertIsNone(pp._safe_provider_error_code(json.dumps({"code": phone}).encode(), (phone,)))

    def test_authenticated_http_errors_suppress_echoed_credentials(self):
        token = "do-not-print-this-token"
        class Response:
            status = 401
            def getheaders(self): return []
            def read(self, n=-1): return f"invalid token {token}".encode()
        class Conn:
            def __init__(self, *a, **kw): pass
            def request(self, *a, **kw): pass
            def getresponse(self): return Response()
            def close(self): pass
        with mock.patch.object(pp, "_resolve_public", return_value=["8.8.8.8"]), mock.patch.object(pp, "_PinnedHTTPS", Conn):
            with self.assertRaises(pp.ProcessingError) as caught:
                pp._request("https://api.xiaoyuzhoufm.com/private", limit=100,
                            allow_hosts={"api.xiaoyuzhoufm.com"}, headers={"x-jike-access-token": token},
                            redact_error_body=True)
        self.assertNotIn(token, str(caught.exception))
        self.assertIn("response body suppressed", str(caught.exception))

    def test_platform_schema_without_duration_and_bounded_gzip(self):
        segments = pp.parse_platform_transcript([
            {"text": "甲", "startMs": 1000}, {"text": "乙。", "startMs": 1300},
            {"text": "丙", "startMs": 5000},
        ])
        self.assertEqual(segments, [
            {"id": "seg-00001", "start_ms": 1000, "end_ms": 5000, "text": "甲乙。", "timing_basis": {"start": "platform_startMs", "end": "next_paragraph_startMs"}},
            {"id": "seg-00002", "start_ms": 5000, "end_ms": 5000, "text": "丙", "timing_basis": {"start": "platform_startMs", "end": "unknown_final_end"}},
        ])
        compressed = gzip.compress(b'{"ok":true}')
        self.assertEqual(pp._decode_bounded_payload(compressed, "gzip", 20), b'{"ok":true}')
        with self.assertRaisesRegex(pp.ProcessingError, "exceeds configured"):
            pp._decode_bounded_payload(gzip.compress(b"x" * 1000), "gzip", 100)

    def test_platform_end_ms_is_preserved_as_source_timing(self):
        self.assertEqual(pp.parse_platform_transcript([
            {"text": "带源结束时间。", "startMs": 1000, "endMs": 1800},
            {"text": "下句。", "startMs": 3000, "endMs": 4000},
        ]), [
            {"id": "seg-00001", "start_ms": 1000, "end_ms": 1800, "text": "带源结束时间。", "timing_basis": {"start": "platform_startMs", "end": "platform_endMs"}},
            {"id": "seg-00002", "start_ms": 3000, "end_ms": 4000, "text": "下句。", "timing_basis": {"start": "platform_startMs", "end": "platform_endMs"}},
        ])

    def test_ssrf_ip_policy_rejects_private_and_ip_literals(self):
        with mock.patch.object(pp.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 443))]):
            with self.assertRaisesRegex(pp.ProcessingError, "globally routable"):
                pp._resolve_public("metadata.example", 443)
        with self.assertRaisesRegex(pp.ProcessingError, "IP-literal"):
            pp._resolve_public("8.8.8.8", 443)

    def test_rejects_redirect_to_http(self):
        class Response:
            status = 302
            def getheaders(self): return [("Location", "http://127.0.0.1/private")]
            def read(self, n=-1): return b""
        class Conn:
            def __init__(self, *a, **kw): pass
            def request(self, *a, **kw): pass
            def getresponse(self): return Response()
            def close(self): pass
        with mock.patch.object(pp, "_resolve_public", return_value=["8.8.8.8"]), mock.patch.object(pp, "_PinnedHTTPS", Conn):
            with self.assertRaisesRegex(pp.ProcessingError, "non-HTTPS"):
                pp._request("https://public.example/page", limit=100)

    def test_partial_audio_recovers_only_with_matching_validator(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio_dir = root / "imports/podcast/audio"
            audio_dir.mkdir(parents=True)
            url = "https://media.example/file.mp3"
            (audio_dir / ".episode-12345678.part").write_bytes(b"first-")
            (audio_dir / ".episode-12345678.part.json").write_text(json.dumps({"url": url, "etag": '"rev-1"'}))
            calls = []
            def fake_request(request_url, **kwargs):
                calls.append(kwargs["resume_at"])
                self.assertEqual(kwargs["headers"]["If-Range"], '"rev-1"')
                kwargs["sink"].write(b"abc" if kwargs["resume_at"] == 6 else b"def")
                kwargs["on_headers"]({"etag": '"rev-1"'})
                start, end = kwargs["resume_at"], kwargs["resume_at"] + 2
                return 206, {"etag": '"rev-1"', "content-range": f"bytes {start}-{end}/12",
                             "content-length": "3", "content-type": "audio/mpeg"}, None, request_url
            with mock.patch.object(pp, "_request", side_effect=fake_request):
                path, digest, _ = pp.download_audio(url, root, "episode-12345678")
            self.assertEqual(path.read_bytes(), b"first-abcdef")
            self.assertEqual(calls, [6, 9])
            self.assertEqual(digest, pp.sha256_bytes(b"first-abcdef"))
            self.assertEqual(path.name, f"{digest}.mp3")

    def test_download_rejects_non_audio_mime_and_removes_partial(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            def fake_request(url, **kwargs):
                kwargs["sink"].write(b"html response")
                kwargs["on_headers"]({})
                return 200, {"content-type": "text/html"}, None, url
            with mock.patch.object(pp, "_request", side_effect=fake_request):
                with self.assertRaisesRegex(pp.ProcessingError, "non-audio MIME"):
                    pp.download_audio("https://media.example/file.mp3", root, "episode-12345678")
            self.assertEqual(list((root / "imports/podcast/audio").iterdir()), [])

    def test_incomplete_range_never_promotes_partial_audio(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); audio_dir = root / "imports/podcast/audio"; audio_dir.mkdir(parents=True)
            url = "https://media.example/file.mp3"
            part = audio_dir / ".episode-12345678.part"
            part.write_bytes(b"prefix")
            (audio_dir / ".episode-12345678.part.json").write_text(json.dumps({"url": url, "etag": '"v1"'}))
            calls = 0
            def fake_request(request_url, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 1:
                    kwargs["sink"].write(b"abc")
                    kwargs["on_headers"]({"etag": '"v1"'})
                    return 206, {"etag": '"v1"', "content-range": "bytes 6-8/12", "content-length": "3",
                                 "content-type": "audio/mpeg"}, None, request_url
                raise pp.ProcessingError("simulated interruption")
            with mock.patch.object(pp, "_request", side_effect=fake_request):
                with self.assertRaisesRegex(pp.ProcessingError, "simulated interruption"):
                    pp.download_audio(url, root, "episode-12345678")
            self.assertTrue(part.exists())
            self.assertFalse(any(p.name.endswith(".mp3") and not p.name.startswith(".") for p in audio_dir.iterdir()))

    def test_whisper_cpp_json_timestamp_shapes(self):
        segs = pp.parse_whisper_json({"transcription": [
            {"offsets": {"from": 1250, "to": 2400}, "text": " hello "},
            {"timestamps": {"from": "00:00:02,500", "to": "00:00:03,100"}, "text": "world"},
        ]})
        self.assertEqual([(s["start_ms"], s["end_ms"]) for s in segs], [(1250, 2400), (2500, 3100)])
        self.assertEqual(segs[0]["text"], "hello")

    def test_demo_is_marked_synthetic_and_has_no_synthetic_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = pp.run_demo(root)
            item = json.loads(path.read_text())
            self.assertTrue(item["processing"]["is_fixture"])
            self.assertEqual(item["evidence"], [])
            self.assertTrue(item["transcript"]["segments"][0]["text"].startswith("[SYNTHETIC UI FIXTURE]"))
            pp._validate_item(item, root)

    def test_audio_evidence_binds_hash_segment_and_timestamps(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio = root / "imports/podcast/audio" / "abc.wav"
            audio.parent.mkdir(parents=True)
            audio.write_bytes(b"audio bytes")
            digest = pp.sha256_file(audio)
            transcript = {"version": "whisper.cpp smoke", "segments": [{"id": "seg-1", "start_ms": 20, "end_ms": 80, "text": "recognized text"}]}
            item = pp._make_item("episode-12345678", "title", "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                                 None, root, audio, digest, 60, transcript, is_fixture=False)
            pp._validate_item(item, root)
            first_export = pp.export_item(item, root, "episode-12345678")
            first_capture = json.loads(first_export.read_text())["source"]["captured_at"]
            item["source"]["captured_at"] = "2030-01-01T00:00:00Z"
            second_export = pp.export_item(item, root, "episode-12345678")
            self.assertEqual(first_export, second_export)
            self.assertEqual(json.loads(second_export.read_text())["source"]["captured_at"], first_capture)
            evidence = item["evidence"][0]
            self.assertEqual(evidence["content_sha256"], digest)
            self.assertEqual(evidence["locator"], {"segment_id": "seg-1", "start_ms": 20, "end_ms": 80})
            item["evidence"][0]["locator"]["end_ms"] = 90
            with self.assertRaisesRegex(pp.ProcessingError, "locator"):
                pp._validate_item(item, root)

    def test_symlink_export_audio_is_rejected(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            root = Path(d)
            target = Path(outside) / "audio.wav"
            target.write_bytes(b"data")
            (root / "outside.wav").symlink_to(target)
            with self.assertRaises(pp.ProcessingError):
                pp._safe_relative(root / "outside.wav", root)

    def test_cli_data_root_is_bounded_and_test_mode_is_temp_only(self):
        canonical = pp.resolve_cli_data_root(str(pp.DEFAULT_DATA_ROOT))
        self.assertEqual(canonical, pp.DEFAULT_DATA_ROOT.resolve())
        with tempfile.TemporaryDirectory() as d:
            temp_root = Path(d) / "test-private-data"
            with self.assertRaisesRegex(pp.ProcessingError, "Production --data-root"):
                pp.resolve_cli_data_root(str(temp_root))
            self.assertEqual(pp.resolve_cli_data_root(str(temp_root), test_mode=True), temp_root.resolve())
            outside = Path.home() / "outside-data"
            with self.assertRaisesRegex(pp.ProcessingError, "system temporary"):
                pp.resolve_cli_data_root(str(outside), test_mode=True)

    def test_episode_ids_and_data_child_symlinks_are_rejected(self):
        for value in ("../escape", "", ".hidden", "bad/slash"):
            with self.subTest(value=value), self.assertRaises(pp.ProcessingError):
                pp.validate_episode_id(value)
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            root = Path(d)
            (root / "nested").symlink_to(Path(outside), target_is_directory=True)
            with self.assertRaisesRegex(pp.ProcessingError, "Symlinks"):
                pp._safe_relative(root / "nested" / "out.json", root)

    def test_cli_rejects_symlink_data_root(self):
        with tempfile.TemporaryDirectory() as d:
            actual = Path(d) / "actual"
            actual.mkdir()
            link = Path(d) / "private-data"
            link.symlink_to(actual, target_is_directory=True)
            with self.assertRaisesRegex(pp.ProcessingError, "cannot be a symlink"):
                pp.resolve_cli_data_root(str(link), test_mode=True)

    def test_cli_requires_test_mode_for_temporary_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d) / "private-data"
            stderr = io.StringIO()
            with mock.patch.object(pp.sys, "stderr", stderr):
                status = pp.main(["demo", "--data-root", str(root)])
            self.assertEqual(status, 2)
            self.assertFalse(root.exists())
            stdout = io.StringIO()
            with mock.patch.object(pp.sys, "stdout", stdout):
                status = pp.main(["demo", "--data-root", str(root), "--test-mode"])
            self.assertEqual(status, 0)
            self.assertTrue(root.joinpath("imports/podcast").is_dir())

    def test_versions_and_corrections_are_append_only_with_srt_markdown(self):
        with tempfile.TemporaryDirectory() as d:
            wd = Path(d)
            digest = "a" * 64
            first = pp._version_transcript(wd, [{"id": "seg-1", "start_ms": 0, "end_ms": 1200, "text": "initial"}], "whisper.cpp:test", audio_sha256=digest)
            original = first.read_bytes()
            corrected = pp._version_transcript(wd, [{"id": "seg-1", "start_ms": 0, "end_ms": 1200, "text": "corrected"}],
                                               "human-correction:test", first.name,
                                               {"segment_id": "seg-1", "before": "initial", "after": "corrected"}, audio_sha256=digest)
            self.assertEqual(first.read_bytes(), original)
            self.assertTrue((wd / "transcript-v001.srt").is_file())
            self.assertTrue((wd / "transcript-v001.md").is_file())
            self.assertIn("corrected", corrected.read_text())
            self.assertIn("initial", corrected.read_text())
            self.assertEqual(json.loads(corrected.read_text())["audio_sha256"], digest)

    def test_transcript_parent_cannot_cross_audio_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            wd = Path(d)
            first = pp._version_transcript(wd, [], "asr", audio_sha256="a" * 64)
            with self.assertRaisesRegex(pp.ProcessingError, "different audio hash"):
                pp._version_transcript(wd, [], "human-correction", first.name, audio_sha256="b" * 64)

    def test_export_rejects_stale_transcript_audio_binding(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); wd = root / "podcast-work/episode-12345678"; wd.mkdir(parents=True)
            pp._version_transcript(wd, [{"id": "s1", "start_ms": 0, "end_ms": 1, "text": "old"}], "asr", audio_sha256="a" * 64)
            audio = root / "audio.wav"; audio.write_bytes(b"new audio")
            state = {"title": "x", "url": "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                     "audio_relative_path": "audio.wav", "audio_sha256": pp.sha256_file(audio), "duration_ms": 1}
            (wd / "episode.json").write_text(json.dumps(state))
            args = type("Args", (), {"data_root": str(root), "episode_id": "episode-12345678"})()
            with mock.patch("builtins.print"), self.assertRaisesRegex(pp.ProcessingError, "different or unknown audio hash"):
                pp._cmd_export(args)

    def test_zero_length_transcript_segments_are_text_only_and_workspace_valid(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio = root / "imports/podcast/audio/hash.wav"
            audio.parent.mkdir(parents=True); audio.write_bytes(b"audio")
            digest = pp.sha256_file(audio)
            segments = [
                {"id": "seg-timed", "start_ms": 10, "end_ms": 40, "text": "timed text"},
                {"id": "seg-untimed", "start_ms": 40, "end_ms": 40, "text": "我是七月份的尾巴"},
            ]
            transcript = {"version": "whisper.cpp:test", "audio_sha256": digest, "segments": segments}
            item = pp._make_item("episode-12345678", "Title", "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                                 None, root, audio, digest, 100, transcript, is_fixture=False)
            self.assertEqual(len(item["transcript"]["segments"]), 2)
            self.assertEqual([e["locator"]["segment_id"] for e in item["evidence"]], ["seg-timed"])
            self.assertEqual(item["candidates"], [])
            self.assertTrue(any("1 transcript segment(s) have zero-length" in x for x in item["processing"]["limitations"]))
            pp._validate_item(item, root)
            out = pp.export_item(item, root, "episode-12345678")

            server_path = SERVER_FILE
            spec = importlib.util.spec_from_file_location("content_intelligence_workspace_server", server_path)
            server = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(server)
            server.validate_item(json.loads(out.read_text(encoding="utf-8")), root)

    def test_zero_length_audio_evidence_is_rejected_locally(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); audio = root / "audio.wav"; audio.write_bytes(b"audio")
            digest = pp.sha256_file(audio)
            item = pp._make_item("episode-12345678", "Title", "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                                 None, root, audio, digest, 100,
                                 {"version": "whisper.cpp:test", "segments": [{"id": "z", "start_ms": 5, "end_ms": 5, "text": "text"}]}, is_fixture=False)
            item["evidence"] = [{"id": "audio-z", "kind": "audio", "content_sha256": digest,
                                 "locator": {"segment_id": "z", "start_ms": 5, "end_ms": 5}}]
            with self.assertRaisesRegex(pp.ProcessingError, "segment/time locator"):
                pp._validate_item(item, root)

    def test_demo_and_transcribe_reject_symlink_targets(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            root = Path(d); audio = root / "imports/podcast/audio"; audio.mkdir(parents=True)
            target = Path(outside) / "keep.wav"; target.write_bytes(b"preserve")
            # A symlinked work/output directory must be rejected before invoking either tool.
            linked = root / "linked"; linked.symlink_to(Path(outside), target_is_directory=True)
            with self.assertRaises(pp.ProcessingError):
                pp.transcribe(target, Path(outside) / "model.bin", linked, "ffmpeg", "whisper-cli")
            # Generic atomic publishing refuses a symlink leaf without following it.
            link = audio / "transcript-v001.json"; link.symlink_to(target)
            with self.assertRaises(pp.ProcessingError):
                pp._write_atomic(link, b"overwrite")
            self.assertEqual(target.read_bytes(), b"preserve")

    def test_demo_ignores_old_deterministic_temp_symlink(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as outside:
            root = Path(d); pp.run_demo(root)
            target = Path(outside) / "keep.wav"; target.write_bytes(b"preserve")
            legacy_temp = root / "imports/podcast/audio/.demo-synthetic-0001.tmp.wav"
            legacy_temp.symlink_to(target)
            out = pp.run_demo(root)
            item = json.loads(out.read_text())
            self.assertEqual(item["evidence"], [])
            self.assertEqual(target.read_bytes(), b"preserve")

    def test_export_preserves_correction_lineage(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            audio = root / "audio.wav"
            audio.write_bytes(b"wav bytes")
            digest = pp.sha256_file(audio)
            transcript = {"version": "human-correction:local", "parent": "transcript-v001.json", "audio_sha256": digest,
                          "corrections": [{"segment_id": "seg-1", "before": "old", "after": "new"}],
                          "segments": [{"id": "seg-1", "start_ms": 0, "end_ms": 1, "text": "new"}]}
            item = pp._make_item("episode-12345678", "Title", "https://www.xiaoyuzhoufm.com/episode/episode-12345678",
                                 None, root, audio, digest, 1, transcript, is_fixture=False)
            self.assertEqual(item["transcript"]["parent"], "transcript-v001.json")
            self.assertEqual(item["transcript"]["corrections"][0]["before"], "old")


if __name__ == "__main__":
    unittest.main()
