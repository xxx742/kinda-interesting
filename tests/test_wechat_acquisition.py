import hashlib
import json
import tempfile
import unittest
from types import SimpleNamespace
import urllib.request
from unittest.mock import patch
from pathlib import Path

from wechat_acquisition import (AcquisitionError, SafeRedirectHandler, apply_reviewed_recommendations,
                                CONTENT_PRIVATE_ROOT, codex_analysis, export_items, fetch, make_item,
                                contains_tool_execution, observed_runtime_and_usage, parse_feed, recommend,
                                validate_cli_data_root)


class FeedTests(unittest.TestCase):
    def test_dates_unknown_and_atom_link(self):
        raw = b'''<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>T</title><id>urn:x</id>
        <link href="https://example.test/a"/><updated>2026-10-15T10:00:00Z</updated><summary>Brief</summary></entry>
        <entry><title>Undated</title><id>urn:y</id><summary>More</summary></entry></feed>'''
        got = parse_feed(raw, "https://rss.local/feed")
        self.assertEqual(got[0]["published_at"], "2026-10-15T10:00:00+00:00")
        self.assertIsNone(got[1]["published_at"])
        self.assertEqual(got[0]["access"], "partial")

    def test_missing_body_is_metadata_only(self):
        got = parse_feed(b"<rss><channel><item><title>x</title><guid>1</guid></item></channel></rss>", "https://x")
        self.assertEqual(got[0]["access"], "metadata_only")
        item = make_item({"id": "a"}, got[0], "2026-10-15T00:00:00+00:00")
        self.assertEqual(item["recommendation"]["priority"], "CANNOT_ASSESS")
        self.assertEqual(item["evidence"], [])

    def test_only_verified_complete_marker_is_full_and_login_failure_unavailable(self):
        xml = b'''<rss><channel><item><title>Full</title><guid>1</guid><content:encoded xmlns:content="urn:c">Body</content:encoded><content_complete>true</content_complete></item>
        <item><title>Truncated</title><guid>2</guid><content:encoded xmlns:content="urn:c">Body</content:encoded></item>
        <item><title>Login failed</title><guid>3</guid><description>Please log in to continue</description></item></channel></rss>'''
        got = parse_feed(xml, "https://x")
        self.assertEqual([item["access"] for item in got], ["full", "partial", "unavailable"])
        self.assertEqual(got[2]["text"], "")

    def test_xml_with_unrelated_root_is_not_a_valid_empty_feed(self):
        with self.assertRaisesRegex(AcquisitionError, "neither RSS nor Atom"):
            parse_feed(b"<html/>", "https://x")

    def test_xml_entities_are_rejected(self):
        with self.assertRaisesRegex(AcquisitionError, "DTD/entity"):
            parse_feed(b'<!DOCTYPE rss [<!ENTITY x "expanded">]><rss><channel/></rss>', "https://x")

    def test_malformed_feed_fails_clearly(self):
        with self.assertRaisesRegex(AcquisitionError, "valid RSS/Atom"):
            parse_feed(b"<nope", "https://x")

    def test_records_without_guid_or_link_get_distinct_derived_identity(self):
        raw = b"<rss><channel><item><title>A</title><description>One</description></item><item><title>B</title><description>Two</description></item></channel></rss>"
        got = parse_feed(raw, "https://feed.example/rss")
        self.assertNotEqual(got[0]["record_id"], got[1]["record_id"])
        self.assertTrue(got[0]["record_id"].startswith("derived-"))


class IntegrityTests(unittest.TestCase):
    def item(self, body="A representative article opening with enough text to cite."):
        article = {"title": "Example", "url": "https://example.test/a", "record_id": "article-1",
                   "published_at": None, "text": body, "access": "full", "reason": "feed supplied content"}
        return make_item({"id": "account"}, article, "2026-10-15T00:00:00+00:00")

    def test_rule_recommendation_offsets_bind_exact_content(self):
        item = self.item()
        text = item["content"]["text"]
        self.assertEqual(item["recommendation"]["priority"], "CANNOT_ASSESS")
        self.assertEqual(item["evidence"], [])
        self.assertEqual(item["content"]["sha256"], hashlib.sha256(text.encode()).hexdigest())
        explicit, evidence = recommend(text, item["content"]["sha256"],
            {"name": "test", "rules": [{"priority": "READ", "phrases": ["representative article"], "reason": "Policy match"}]})
        self.assertEqual(explicit["priority"], "READ")
        ev = evidence[0]
        self.assertEqual(text[ev["locator"]["start"]:ev["locator"]["end"]], "representative article")
        unicode_text = "Straße"
        _, unicode_evidence = recommend(unicode_text, hashlib.sha256(unicode_text.encode()).hexdigest(),
            {"name": "unicode", "rules": [{"priority": "SKIM", "phrases": ["ße"]}]})
        span = unicode_evidence[0]["locator"]
        self.assertEqual(unicode_text[span["start"]:span["end"]], "ße")

    def test_reviewed_evidence_is_validated(self):
        item = self.item()
        text = item["content"]["text"]
        doc = {"recommendations": [{"record_id": "article-1", "content_sha256": item["content"]["sha256"],
                "priority": "READ", "reasons": [{"start": 0, "end": 10, "excerpt": text[:10], "reason": "Reviewed excerpt"}]}]}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            apply_reviewed_recommendations([item], path)
        self.assertEqual(item["recommendation"]["priority"], "READ")
        self.assertEqual(item["evidence"][0]["locator"], {"start": 0, "end": 10})
        doc["recommendations"][0]["reasons"][0]["end"] = 999
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.json"
            path.write_text(json.dumps(doc), encoding="utf-8")
            with self.assertRaisesRegex(AcquisitionError, "outside captured content"):
                apply_reviewed_recommendations([self.item()], path)

    def test_revisions_are_immutable_and_recovery_works(self):
        item = self.item()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(export_items([item], root), (1, 0))
            revised = self.item("A corrected article body with distinct content.")
            self.assertEqual(export_items([revised], root), (1, 0))
            self.assertEqual(export_items([item], root), (0, 1))
            metadata_revision = self.item()
            metadata_revision["source"]["published_at"] = "2026-10-15T10:00:00+00:00"
            self.assertEqual(export_items([metadata_revision], root), (1, 0))
            exports = list((root / "imports" / "wechat").glob("*.json"))
            self.assertEqual(len(exports), 3)
            self.assertEqual(len(list(exports[0].parent.iterdir())), 3)

    def test_safe_id_hash_prevents_slug_collisions(self):
        a = {"title": "x", "url": "https://x", "record_id": "same-long-value-" + "A" * 100,
             "published_at": None, "text": "body", "access": "partial", "reason": "partial"}
        b = dict(a, record_id="same-long-value-" + "B" * 100)
        self.assertNotEqual(make_item({"id": "acct"}, a, "now")["id"], make_item({"id": "acct"}, b, "now")["id"])

    def test_symlinked_export_directory_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as outside:
            root = Path(tmp)
            (root / "imports").symlink_to(outside, target_is_directory=True)
            with self.assertRaisesRegex(AcquisitionError, "symlink"):
                export_items([self.item()], root)

    def test_codex_adapter_validates_model_excerpts_and_runs_isolated(self):
        item = self.item()
        text = item["content"]["text"]
        captured = {}
        def fake_run(command, **kwargs):
            captured["command"] = command
            output_path = Path(command[command.index("--output-last-message") + 1])
            response = {"recommendations": [{"record_id": item["source"]["record_id"],
                "content_sha256": item["content"]["sha256"], "priority": "READ",
                "reasons": [{"start": 0, "end": 10, "excerpt": text[:10], "reason": "Reviewed excerpt"}]}]}
            output_path.write_text(json.dumps(response), encoding="utf-8")
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        with patch("wechat_acquisition.shutil.which", return_value="/usr/bin/codex"), \
             patch("wechat_acquisition.subprocess.run", side_effect=fake_run):
            result = codex_analysis([item], None)
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(item["recommendation"]["priority"], "READ")
        self.assertIn("--ephemeral", captured["command"])
        self.assertIn("--ignore-user-config", captured["command"])
        for disabled in ("shell_tool", "unified_exec", "image_generation"):
            self.assertEqual(captured["command"].count(disabled), 1)
        self.assertIn('web_search="disabled"', captured["command"])
        self.assertEqual(captured["command"][captured["command"].index("--sandbox") + 1], "read-only")
        self.assertEqual(captured["command"][captured["command"].index("-c") + 1], 'model_reasoning_effort="medium"')

    def test_codex_bad_model_excerpt_falls_back_to_cannot_assess(self):
        item = self.item()
        def fake_run(command, **kwargs):
            output_path = Path(command[command.index("--output-last-message") + 1])
            output_path.write_text(json.dumps({"recommendations": [{"record_id": item["source"]["record_id"],
                "content_sha256": item["content"]["sha256"], "priority": "READ",
                "reasons": [{"start": 0, "end": 999, "excerpt": "wrong", "reason": "bad"}]}]}), encoding="utf-8")
            return SimpleNamespace(returncode=0, stderr="", stdout="")
        with patch("wechat_acquisition.shutil.which", return_value="/usr/bin/codex"), \
             patch("wechat_acquisition.subprocess.run", side_effect=fake_run):
            result = codex_analysis([item], None)
        self.assertEqual(result["rejected"], 1)
        self.assertEqual(item["recommendation"]["priority"], "CANNOT_ASSESS")
        self.assertEqual(item["evidence"], [])

    def test_cli_root_is_exact_private_root_or_temp_test_mode(self):
        self.assertEqual(validate_cli_data_root(CONTENT_PRIVATE_ROOT), CONTENT_PRIVATE_ROOT.absolute())
        canonical_tmp = Path(tempfile.gettempdir()).resolve()
        temp_candidate = canonical_tmp / "wechat-cli-test-output"
        self.assertEqual(validate_cli_data_root(temp_candidate, test_mode=True), temp_candidate.absolute())
        with self.assertRaisesRegex(AcquisitionError, "approved Content private-data"):
            validate_cli_data_root(temp_candidate)
        with self.assertRaisesRegex(AcquisitionError, "OS temporary"):
            validate_cli_data_root(Path("/private/etc/wechat-data"), test_mode=True)

    def test_cli_refuses_symlinked_root_ancestor(self):
        canonical_tmp = Path(tempfile.gettempdir()).resolve()
        with tempfile.TemporaryDirectory(dir=canonical_tmp) as tmp:
            base = Path(tmp)
            real = base / "real"
            real.mkdir()
            alias = base / "alias"
            alias.symlink_to(real, target_is_directory=True)
            with self.assertRaisesRegex(AcquisitionError, "ancestors is a symlink"):
                validate_cli_data_root(alias / "data", test_mode=True)

    def test_codex_effective_runtime_requires_turn_context(self):
        self.assertEqual(observed_runtime_and_usage('{"type":"thread.started","model":"gpt-6-luna"}'),
                         ("UNKNOWN (no turn_context observed)", "not exposed by Codex CLI output"))
        effective, usage = observed_runtime_and_usage(
            '{"type":"turn_context","model":"gpt-6-luna","reasoning_effort":"medium"}\n'
            '{"type":"turn.completed","usage":{"input_tokens":10,"output_tokens":3}}')
        self.assertEqual(effective, "gpt-6-luna medium")
        self.assertEqual(usage, {"input_tokens": 10, "output_tokens": 3})

    def test_codex_tool_calls_are_detected_in_nested_output(self):
        self.assertFalse(contains_tool_execution('{"type":"item.completed","item":{"type":"agent_message","text":"safe"}}'))
        self.assertTrue(contains_tool_execution('{"type":"item.started","item":{"type":"command_execution"}}'))


class NetworkSafetyTests(unittest.TestCase):
    def test_url_credentials_and_query_strings_rejected(self):
        with self.assertRaisesRegex(AcquisitionError, "userinfo"):
            fetch("http://user:pass@localhost/feed")
        with self.assertRaisesRegex(AcquisitionError, "query strings"):
            fetch("http://localhost/feed?share_token=abc")

    def test_cross_origin_redirect_rejected_before_target(self):
        request = urllib.request.Request("http://127.0.0.1:8100/feed", headers={"Authorization": "Bearer secret"})
        handler = SafeRedirectHandler()
        with self.assertRaisesRegex(AcquisitionError, "cross-origin"):
            handler.redirect_request(request, None, 302, "Found", {}, "http://127.0.0.1:8101/feed")


if __name__ == "__main__":
    unittest.main()
