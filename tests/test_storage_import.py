"""Importer checks built exclusively from synthetic fixtures."""

from contextlib import closing
from hashlib import sha256
import json
import sqlite3

import pytest

from storage.import_json import import_snapshot


def write_json(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(value), encoding="utf-8")
    return target


@pytest.fixture
def snapshot(tmp_path):
    tmp_path = tmp_path.resolve()
    data = tmp_path / "synthetic-data"
    body = "Synthetic publisher text."
    write_json(data, "imports/wechat/article.json", {
        "id": "wechat-example", "kind": "article", "title": "Synthetic source article",
        "source": {"system": "WeChatRSS", "name": "Synthetic source", "record_id": "wechat:abc:1",
                   "captured_at": "2026-01-02T00:00:00Z"},
        "content": {"text": body, "sha256": sha256(body.encode()).hexdigest()},
    })
    write_json(data, "youdianyisi/net.json", {
        "marker": "AI_INTERPRETATION",
        "mechanisms": [{"mid": "M04", "question": "Synthetic question?", "qualified": True,
                        "members": [{"pid": "P123", "support_grade": "DIRECT"}]}],
        "pool_pids": {"P123": {"key": "WeChatRSS:wechat-example", "text": "A synthetic bridge."}},
    })
    return data, tmp_path / "insight.db"


def run(snapshot):
    return json.loads(import_snapshot(*snapshot))


def connect(snapshot):
    return closing(sqlite3.connect(f"{snapshot[1].as_uri()}?mode=ro", uri=True))


def test_storage_import_twice(snapshot):
    first = run(snapshot)
    second = run(snapshot)
    assert first["tables"] == second["tables"]
    assert first["source_fingerprint"] == second["source_fingerprint"]
    assert second == json.loads(snapshot[1].with_suffix(".db.report.json").read_text())
    assert {p.name for p in snapshot[1].parent.iterdir()} == {
        "synthetic-data", "insight.db", "insight.db.report.json",
    }


def test_storage_secret_is_skipped(snapshot):
    data, database = snapshot
    sentinel = "SYNTHETIC_NEVER_IMPORTED_VALUE_8194"
    write_json(data, "imports/wechat/ExAmPlE-CrEdEnTiAl.json", {"private": sentinel})
    write_json(data, "local-auth/private.json", {"private": sentinel})
    report = run(snapshot)
    assert report["skipped_secrets"] == ["imports/wechat/ExAmPlE-CrEdEnTiAl.json", "local-auth"]
    assert sentinel.encode() not in database.read_bytes()
    assert sentinel not in json.dumps(report)


def test_storage_symlinks_are_skipped(snapshot):
    data, database = snapshot
    outside = write_json(database.parent, "external.json", {"outside": "SYNTHETIC_LINK_TARGET"})
    (data / "imports/wechat/link.json").symlink_to(outside)
    (data / "workspace").symlink_to(database.parent, target_is_directory=True)
    assert run(snapshot)["skipped_symlinks"] == ["imports/wechat/link.json", "workspace"]
    assert b"SYNTHETIC_LINK_TARGET" not in database.read_bytes()
    with pytest.raises(OSError):
        import_snapshot(data / "workspace", database)


def test_storage_unknown_record_is_reported(snapshot):
    data, _ = snapshot
    write_json(data, "imports/wechat/unknown.json", {"unexpected": True})
    log = data / "youdianyisi/view-log.jsonl"
    log.write_text('broken\n{"unknown": true}\n{"at":"2026-01-02","surface":"today"}\n', encoding="utf-8")
    report = run(snapshot)
    assert report["tables"]["item_revisions"]["rows_skipped"] == 1
    assert report["tables"]["item_revisions"]["skip_reasons"] == {"unknown_shape": 1}
    assert report["tables"]["view_log"]["skip_reasons"] == {"invalid_json": 1, "unknown_shape": 1}
    assert report["tables"]["view_log"]["rows_imported"] == 1


def test_storage_question_point_item_join(snapshot):
    run(snapshot)
    with connect(snapshot) as db:
        assert db.execute("""
            SELECT q.question_id, p.point_id, i.title
            FROM questions q JOIN question_points qp USING(question_id)
            JOIN points p USING(point_id) JOIN items i ON i.item_key = p.item_key
        """).fetchall() == [("M04", "P123", "Synthetic source article")]


def test_storage_point_full_text_search(snapshot):
    run(snapshot)
    with connect(snapshot) as db:
        assert db.execute("SELECT record_id FROM search WHERE search MATCH ? AND kind = 'point'",
                          ("bridge",)).fetchall() == [("P123",)]


def test_storage_keeps_transcript_revision_and_agent_markers(snapshot):
    data, _ = snapshot
    for date, transcript in (("01", True), ("02", False)):
        text = "Synthetic transcript" if transcript else "Synthetic description"
        row = {
            "id": "example", "kind": "episode", "title": "Synthetic podcast",
            "source": {"system": "PublisherRSS", "name": "Synthetic show",
                       "captured_at": f"2026-01-{date}T00:00:00Z"},
            "podcast": {"audio_url": "https://example.invalid/audio"},
            "content": {"text": text},
        }
        if transcript:
            row["transcript"] = {"coverage": "FULL_ASR_UNREVIEWED"}
        write_json(data, f"imports/podcast/{date}.json", row)
    write_json(data, "workspace/saved-analyses/test.json", {
        "item": "PublisherRSS:example", "status": "SAVED", "user_confirmed": False, "_test_artifact": {},
    })
    (data / "youdianyisi/view-log.jsonl").write_text(
        '{"at":"2026-01-02","surface":"today","agent_test":true,"agent_test_unknown":true}\n')
    run(snapshot)
    with connect(snapshot) as db:
        assert db.execute("SELECT state, body_locator FROM items WHERE kind='episode'").fetchall() == [
            ("ASR", "/content/text")]
        assert db.execute("SELECT COUNT(*) FROM item_revisions WHERE kind='episode'").fetchone() == (2,)
        assert db.execute("SELECT state, user_confirmed FROM saved").fetchone() == ("AGENT_TEST", 0)
        assert db.execute("SELECT state, agent_test, agent_test_unknown FROM view_log").fetchone() == ("AGENT_TEST", 1, 1)


def test_storage_refuses_unsafe_outputs(snapshot):
    data, output = snapshot
    with pytest.raises(ValueError, match="outside"):
        import_snapshot(data, data / "write.db")
    assert not (data / "write.db").exists()
    existing = output.with_name("existing")
    existing.write_bytes(b"untouched")
    output.with_suffix(".db.report.json").symlink_to(existing)
    with pytest.raises(ValueError, match="singly linked"):
        import_snapshot(data, output)
    assert not output.exists()
    assert existing.read_bytes() == b"untouched"
