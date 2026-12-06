# 1. Background jobs in a thread pool, not Celery

Date: 6 Dec 2026. Status: accepted.

## Context

An analysis can take a few seconds (demo) or a few minutes (a channel with thousands of comments and YouTube paging). The HTTP request has to return at once with a job ID, and the dashboard and the extension poll for progress and partial results.

The app runs as one container on a free Hugging Face Space: 2 vCPU, no extra services, and storage that resets when the Space restarts.

## Decision

I kept the `ThreadPoolExecutor` inside the API process (2 workers by default) and moved job state into a real `jobs` table in SQLite. A partial unique index allows only one queued or running job per request, so a repeat submission joins the existing job instead of starting a second one. When the process starts, any job still marked queued or running is set to `interrupted`, because no thread is working on it any more. Resubmitting continues from the saved YouTube pages.

## What I didn't choose

Celery or RQ with Redis. Both would give retries and multiple workers, but they need a broker running next to the app. A free Space can't run that without paying for a second service, and for one user at a time it would mostly add moving parts. The `production` extra in `pyproject.toml` still lists `redis` and `rq` for a later move.

## Consequences

- Run one uvicorn worker. Two workers would each have their own pool, and the in-process lock wouldn't cover both. The unique index would still stop duplicate active jobs, but the second worker couldn't see the first one's threads.
- A crash loses the job's progress, not the collected comments. Pages are saved as they arrive.
- Measured on one worker: 266 requests/s with no think time before it saturates (p95 300 ms), and p95 17 ms at 50 dashboard-like users. See [RESULTS.md](../../RESULTS.md).
