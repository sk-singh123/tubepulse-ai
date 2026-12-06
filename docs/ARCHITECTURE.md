# Architecture

Streamlit and the Chrome popup send requests to one local FastAPI process. The API validates the source, limits submissions, deduplicates active jobs and returns a job ID. A bounded thread pool collects official API pages and stores privacy-filtered responses, normalized comments and checkpoints through SQLAlchemy. SQLite WAL is the local default; a PostgreSQL SQLAlchemy URL can be configured with its optional driver, but has not been exercised.

Each worker analyses early batches and publishes partial snapshots. The default singleton rule model needs no network model download. Optional local baseline/transformer adapters load trusted model files once at process startup. Topic grouping feeds normalized evidence-based ranking. Completed results are cached separately for demo and live requests. Clients poll job state and page comments; exports retrieve the entire saved analysis.

The result model includes provenance, collection cap, partial state, model identity and limitations. Hashes remain internal; no author names or hashes appear in dashboard comments. SQL records are indexed by kind/source/update time. CORS allows only local dashboard origins; the extension uses its declared local host permission.

Limits: result JSON is stored as one record and is materialized for pagination; this is not a streaming 50k-comment implementation. Deduplication and job locks are per process. Redis production queue, shared locks, automatic retries after process crash and distributed workers are not implemented. Restart marks interrupted jobs explicitly and resubmission resumes saved pages. Do not increase Uvicorn worker count until an external queue is introduced.

Official API references: https://developers.google.com/youtube/v3/docs/commentThreads/list and https://developers.google.com/youtube/v3/docs/comments/list. Thread responses can omit replies, so the collector requests replies separately.
