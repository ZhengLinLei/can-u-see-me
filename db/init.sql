CREATE TABLE people (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_seen_at TEXT
);

CREATE TABLE face_embeddings (
    id INTEGER PRIMARY KEY,
    person_id INTEGER NOT NULL REFERENCES people(id),
    embedding BLOB NOT NULL          -- 128 float32 from SFace
);

CREATE VIRTUAL TABLE facts USING fts5(
    person_id UNINDEXED,
    text,
    created_at UNINDEXED
);

CREATE TABLE summaries (
    id INTEGER PRIMARY KEY,
    person_id INTEGER REFERENCES people(id),
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);