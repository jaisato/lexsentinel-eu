CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS article_version (
    source text NOT NULL,
    instrument_id text NOT NULL,
    eli text,
    version_id text NOT NULL,
    article_id text NOT NULL,
    article_label text NOT NULL,
    valid_from date,
    valid_to date,
    superseded boolean NOT NULL,
    body text NOT NULL,
    content_hash text NOT NULL,
    official_url text NOT NULL,
    embedding vector(64) NOT NULL,
    PRIMARY KEY (source, instrument_id, article_id, version_id)
);

-- shortcut: sequential vector scan. Add an ANN index past a few thousand rows.
CREATE INDEX IF NOT EXISTS article_version_fts
    ON article_version USING gin (to_tsvector('spanish', body));
