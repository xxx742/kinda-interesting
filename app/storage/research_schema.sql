-- Live E2 mirror. The versioned JSON documents retain the original ordering and
-- all fields. The existing card/net tables also expose the normalized rows.
CREATE TABLE research_manifest (
    path TEXT PRIMARY KEY, signature TEXT NOT NULL
) STRICT;

CREATE TABLE net_runs (
    source_path TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('attach', 'integrate')),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json))
) STRICT;

CREATE TABLE net_relations (
    source_path TEXT NOT NULL REFERENCES net_runs(source_path),
    ordinal INTEGER NOT NULL, question_a TEXT, question_b TEXT, verdict TEXT,
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json)),
    PRIMARY KEY (source_path, ordinal)
) STRICT;

CREATE TABLE favorites (
    item_key TEXT PRIMARY KEY, raw_json TEXT NOT NULL CHECK (json_valid(raw_json))
) STRICT;

CREATE TABLE retractions (
    item_key TEXT PRIMARY KEY, raw_json TEXT NOT NULL CHECK (json_valid(raw_json))
) STRICT;

CREATE TABLE decision_history (
    source_path TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('favorite', 'retraction')),
    raw_json TEXT NOT NULL CHECK (json_valid(raw_json))
) STRICT;

CREATE INDEX live_cards_path ON cards(source_path);
CREATE INDEX live_records_path ON reading_records(source_path);
CREATE INDEX live_documents_path ON source_documents(source_path);
CREATE INDEX live_card_points_path ON card_points(source_path);
