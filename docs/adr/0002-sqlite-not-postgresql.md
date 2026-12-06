# 2. SQLite, not PostgreSQL

Date: 6 Dec 2026. Status: accepted.

## Context

The app stores collected comments, API response cache, quota counts, results and jobs. Writes come from at most two worker threads; reads come from polling clients. The Space has no database service and its disk resets on restart.

## Decision

SQLite in WAL mode, one file under `data/`. Schema changes go through numbered SQL files in `src/migrations/`. Each runs once inside a transaction and is recorded in `schema_migrations`. If a file fails, the database stays at the previous version (there's a test for that).

I chose plain SQL files over Alembic because there is one table to migrate and one database engine. Alembic's autogenerate and branching would be more machinery than the two migrations need.

## What I didn't choose

PostgreSQL. It would be the right call with several API workers, several machines, or data that must survive a Space restart. It isn't needed for one process. The SQLAlchemy URL is configurable and `psycopg` is in the `production` extra, but **I haven't run this app against PostgreSQL**, and the migrations use SQLite-only bits (`json_extract`, partial index syntax), so they would need porting.

## Consequences

- One file to back up or delete; `scripts/purge_data.py` removes records and finished jobs older than 30 days.
- I tested the migration on a copy of my October database (1,549 comments, 10 old jobs). It moved the jobs and left everything else alone in 0.03 s.
- On the Space, the database is lost on restart. That's fine for demo mode; live users should export their CSV.
