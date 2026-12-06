# Architecture

```mermaid
flowchart LR
    subgraph Clients
        D[Streamlit dashboard<br/>port 7860]
        X[Chrome extension]
        W[Weekly report<br/>GitHub Action]
    end
    subgraph API[FastAPI /v1]
        G[guard: API key, per-IP limits, ID checks]
        J[JobManager<br/>thread pool, 2 workers]
        S[audience summary]
        A[Creator Assistant]
    end
    D --> G
    X --> G
    G --> J
    G --> S
    G --> A
    J -->|demo| F[(bundled fixtures)]
    J -->|live| Y[YouTube Data API v3]
    J --> P[dedup, rules, topics, ranking]
    P --> DB[(SQLite: jobs, comments,<br/>results, cache)]
    S -.optional.-> L[LLM: Groq / Gemini / Ollama]
    A -.optional.-> L
    W --> P
```

A submission returns a job id at once. A thread runs collection and analysis, saving partial results as it goes; clients poll `/v1/jobs/{id}`. Repeating the same request returns the same job (a partial unique index allows one active job per request). Collected pages are saved, so a restarted job continues instead of starting over.

Jobs live in their own table; comments, API cache, quota counts and results stay in the older generic `records` table. Schema changes are numbered SQL files in `src/migrations/`. Why a thread pool and SQLite rather than Celery and PostgreSQL: [ADR 0001](adr/0001-background-jobs-without-celery.md), [ADR 0002](adr/0002-sqlite-not-postgresql.md). Why one container: [ADR 0003](adr/0003-one-container-for-the-space.md).

The LLM is optional everywhere. Without a key, the summary uses a template and the assistant follows a fixed plan. With a key, every number in an LLM answer is checked against the computed counts, and the assistant may only cite comment ids its tools returned.

Limits: one uvicorn worker (the thread pool and lock are per process); results are stored as one JSON blob per analysis and paged in memory, which has been measured to 5,000 comments, not 50,000. YouTube references: [commentThreads.list](https://developers.google.com/youtube/v3/docs/commentThreads/list), [comments.list](https://developers.google.com/youtube/v3/docs/comments/list). Thread responses can omit replies, so replies are fetched separately.
