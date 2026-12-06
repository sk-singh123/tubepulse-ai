-- The original generic store: comments, API cache, quota counter, results.
CREATE TABLE IF NOT EXISTS records (
    key VARCHAR NOT NULL PRIMARY KEY,
    kind VARCHAR NOT NULL,
    source VARCHAR NOT NULL,
    updated FLOAT NOT NULL,
    payload JSON NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_records_kind ON records (kind);
CREATE INDEX IF NOT EXISTS ix_records_source ON records (source);
CREATE INDEX IF NOT EXISTS ix_records_updated ON records (updated);
