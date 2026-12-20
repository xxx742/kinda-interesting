"""Schema checks using an in-memory synthetic database."""

from contextlib import closing
import sqlite3

import pytest

from storage.schema import SCHEMA_VERSION, create_schema


def test_storage_tables():
    expected = {
        "sources", "items", "item_bodies", "screenings", "previews", "focus_selections",
        "reading_records", "questions", "points", "question_points", "cards", "events",
        "view_log", "update_runs", "model_usage", "saved", "settings", "meta", "search",
    }
    with closing(sqlite3.connect(":memory:")) as db:
        create_schema(db)
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        assert expected <= names
        assert db.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)


def test_storage_knowledge_state_check():
    with closing(sqlite3.connect(":memory:")) as db:
        create_schema(db)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"):
            db.execute("""
                INSERT INTO questions(question_id,text,state,raw_json,raw_sha256,source_path,source_record)
                VALUES ('M04','Synthetic question','NOT_A_STATE','{}',?,'synthetic.json','$')
            """, ("0" * 64,))
