PRAGMA foreign_keys = ON;

CREATE TABLE sources (
    source_id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL,
    url TEXT, account_id TEXT, enabled INTEGER CHECK (enabled IN (0, 1)), origin TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

CREATE TABLE item_bodies (
    sha256 TEXT PRIMARY KEY, relative_path TEXT NOT NULL, locator TEXT,
    bytes INTEGER NOT NULL CHECK (bytes >= 0), kind TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

CREATE TABLE items (
    item_key TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
    source_id TEXT REFERENCES sources(source_id), published_at TEXT, imported_at TEXT,
    access_status TEXT, content_sha256 TEXT REFERENCES item_bodies(sha256), body_path TEXT,
    body_locator TEXT, source_revision TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    PRIMARY KEY (item_key)
);

CREATE TABLE item_revisions (
    item_key TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
    source_id TEXT REFERENCES sources(source_id), published_at TEXT, imported_at TEXT,
    access_status TEXT, content_sha256 TEXT REFERENCES item_bodies(sha256), body_path TEXT,
    body_locator TEXT, source_revision TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    PRIMARY KEY (item_key, source_revision, source_path)
);

CREATE TABLE screenings (
    item_key TEXT, source_revision TEXT, model TEXT, contract TEXT,
    status TEXT, generated_at TEXT, text TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE previews (
    item_key TEXT, source_revision TEXT, model TEXT, contract TEXT,
    status TEXT, generated_at TEXT, text TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE focus_selections (
    publication_key TEXT NOT NULL, selection_id TEXT NOT NULL, origin_kind TEXT,
    rf_sha256 TEXT, generated_at TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE reading_records (
    item_key TEXT NOT NULL, source_revision TEXT, contract TEXT, model TEXT,
    status TEXT, generated_at TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE questions (
    question_id TEXT PRIMARY KEY, short_name TEXT, text TEXT NOT NULL,
    theme TEXT, type TEXT, qualified INTEGER CHECK (qualified IN (0, 1)), created_at TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

CREATE TABLE points (
    point_id TEXT PRIMARY KEY, item_key TEXT, text TEXT, kind TEXT, tier TEXT,
    status TEXT NOT NULL CHECK (status IN ('active', 'retired')),
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

CREATE TABLE question_points (
    question_id TEXT NOT NULL REFERENCES questions(question_id),
    point_id TEXT NOT NULL REFERENCES points(point_id), support TEXT, fits TEXT,
    added_at TEXT, origin_run TEXT, removed_by_user INTEGER NOT NULL CHECK (removed_by_user IN (0, 1)),
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    PRIMARY KEY (question_id, point_id, source_path, source_record)
);

CREATE TABLE cards (
    item_key TEXT NOT NULL, revision TEXT, model TEXT, generated_at TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE card_points (
    card_point_id TEXT NOT NULL, item_key TEXT NOT NULL, text TEXT NOT NULL, kind TEXT, tier TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE events (
    item_key TEXT NOT NULL, action TEXT NOT NULL, text TEXT, at TEXT NOT NULL, source_revision TEXT,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE view_log (
    at TEXT NOT NULL, surface TEXT NOT NULL, item_key TEXT,
    agent_test INTEGER NOT NULL CHECK (agent_test IN (0, 1)),
    agent_test_unknown INTEGER CHECK (agent_test_unknown IN (0, 1)),
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE update_runs (
    run_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT NOT NULL, status TEXT NOT NULL,
    counts TEXT CHECK (counts IS NULL OR json_valid(counts)),
    usage_totals TEXT CHECK (usage_totals IS NULL OR json_valid(usage_totals)),
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

CREATE TABLE model_usage (
    at TEXT NOT NULL, call TEXT NOT NULL, source TEXT, step TEXT, model TEXT, status TEXT,
    input_tokens INTEGER, cached_input_tokens INTEGER, output_tokens INTEGER, seconds REAL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE saved (
    kind TEXT NOT NULL, status TEXT NOT NULL, user_confirmed INTEGER CHECK (user_confirmed IN (0, 1)),
    saved_at TEXT, archived_at TEXT, item_key TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE settings (
    key TEXT PRIMARY KEY, value_json TEXT NOT NULL CHECK (json_valid(value_json)),
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

CREATE TABLE source_documents (
    kind TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN (
        'PUBLISHER_ORIGINAL', 'ASR', 'AI_INTERPRETATION', 'SAVED',
        'RELATION_ACCEPTED', 'USER_CONFIRMED', 'AGENT_TEST'
    )),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL,
    UNIQUE (source_path, source_record)
);

CREATE TABLE meta (
    key TEXT PRIMARY KEY, value TEXT NOT NULL,
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    raw_sha256 TEXT NOT NULL CHECK (length(raw_sha256) = 64),
    source_path TEXT NOT NULL,
    source_record TEXT NOT NULL
);

-- Historical references can outlive an item. Keep the original key on their rows.
CREATE INDEX points_item ON points(item_key);
CREATE INDEX question_points_point ON question_points(point_id, question_id);
CREATE INDEX questions_theme ON questions(theme);
CREATE INDEX items_published ON items(published_at);
CREATE INDEX items_source ON items(source_id, published_at);

CREATE VIRTUAL TABLE search USING fts5(
    kind UNINDEXED, item_key UNINDEXED, record_id UNINDEXED, text,
    tokenize = 'unicode61'
);
