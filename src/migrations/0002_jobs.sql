-- Jobs get their own table so status and idempotency lookups are indexed
-- columns instead of a scan over JSON blobs.
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    request_key TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('video', 'channel')),
    source TEXT NOT NULL,
    demo INTEGER NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('queued', 'running', 'complete', 'failed', 'interrupted')),
    progress INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    error_code TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    body JSON NOT NULL
);
CREATE INDEX ix_jobs_request_key ON jobs (request_key, created_at);
CREATE INDEX ix_jobs_status ON jobs (status);

-- At most one queued or running job per request. The repository relies on this
-- when two submissions of the same video race each other.
CREATE UNIQUE INDEX ux_jobs_one_active_per_request
    ON jobs (request_key) WHERE status IN ('queued', 'running');

-- Move jobs saved by older versions out of the generic records table.
-- Unfinished ones are marked interrupted, as the old startup code did.
INSERT INTO jobs (id, request_key, kind, source, demo, status, progress, error, error_code,
                  created_at, updated_at, body)
SELECT json_extract(payload, '$.id'),
       json_extract(payload, '$.result_key'),
       json_extract(payload, '$.kind'),
       json_extract(payload, '$.source'),
       COALESCE(json_extract(payload, '$.demo'), 0),
       CASE WHEN json_extract(payload, '$.status') IN ('queued', 'running')
            THEN 'interrupted' ELSE json_extract(payload, '$.status') END,
       COALESCE(json_extract(payload, '$.progress'), 0),
       json_extract(payload, '$.error'),
       json_extract(payload, '$.error_code'),
       COALESCE(json_extract(payload, '$.created_at'), updated),
       updated,
       CASE WHEN json_extract(payload, '$.status') IN ('queued', 'running')
            THEN json_set(payload, '$.status', 'interrupted',
                          '$.error', 'The backend restarted. Submit the same URL to resume saved collection.')
            ELSE payload END
FROM records WHERE kind = 'job';
DELETE FROM records WHERE kind = 'job';
