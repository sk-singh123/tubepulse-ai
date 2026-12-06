# Runbook

For whoever runs TubePulse for a channel (including future me). Commands assume the project folder and an activated virtualenv, or the Docker image.

## Install

```bash
python3.12 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.lock
cp .env.example .env        # leave YOUTUBE_API_KEY empty for demo mode
```

Or with Docker: `docker compose up --build`, then open http://127.0.0.1:7860.

## Configure

- `.env` holds keys and limits. The full list with comments is in `.env.example`.
- A new customer channel is a new file in `configs/channels/` (copy `campusx.yaml`). No code change.
- For a live channel, set `YOUTUBE_API_KEY` and `AUTHOR_SALT` (`python -c "import secrets; print(secrets.token_hex(32))"`). Keep the salt stable; changing it changes every author hash.
- For the scheduled report, add the same two values as GitHub repository secrets.

## Upgrade

1. Back up the database: copy `data/tubepulse.db` (and `-wal`, `-shm` if present) while the app is stopped.
2. `git pull` (or pull the new image), then `pip install -r requirements.lock`.
3. Start the app. Pending migrations in `src/migrations/` run on startup; check the log for `schema_migrations` errors.

## Roll back

Migrations only go forward. To roll back:

1. Stop the app.
2. Restore the database copy from step 1 of the upgrade.
3. Check out the previous tag (`git checkout v1.0.0`) or run the previous image tag.

Restoring only the code against a database that a newer version already migrated may leave tables the old code doesn't use. Old code ignores them, but don't rely on that across more than one release.

## Common failures

| What you see | Cause | Fix |
|---|---|---|
| "Your YouTube API quota has been used up" | 10,000 units/day spent | Wait for the reset at midnight Pacific time (13:30 IST), or lower `comments_per_video` in the channel config. Collected pages are saved, so a rerun continues where it stopped. |
| "The YouTube API key was not accepted" | Key revoked, deleted or restricted to another API | Create a new key in Google Cloud, restrict it to YouTube Data API v3, update `.env` and the GitHub secret, restart. |
| "Enable YouTube Data API v3 for the Google Cloud project" | API not enabled on the key's project | Enable it in Google Cloud → APIs & Services. |
| "Comments are disabled for this video" | Creator setting | Nothing to fix; channel runs skip that video and say so in `warnings`. |
| 401 "Missing or wrong X-API-Key header" | `API_KEY` is set on the server | Send the header, or unset `API_KEY` for local use. The dashboard reads the same `API_KEY` from its environment. |
| 429 "Too many requests from your address" | Per-IP limit hit | Wait for the `Retry-After` seconds. Behind a proxy, set `TRUST_PROXY_HEADERS=1` so clients aren't all one IP. |
| Dashboard says it can't reach the backend | API not running, or `API_BASE` wrong | `curl http://127.0.0.1:8000/health`. In the container the start script exits if either process dies, so check `docker logs`. |
| Space shows "Building" or sleeps | Free hardware sleeps when idle | Open it and wait about a minute. Its disk resets, so a live analysis there is temporary; export CSVs. |
| Job stays `interrupted` | Backend restarted mid-job | Submit the same video again; saved pages are reused. |
| `database is locked` in logs | Two app processes on one SQLite file | Run one uvicorn worker (see ADR 0001). |
| `scripts/check_environment.py` shows no GPU | CPU-only torch, or driver without CUDA torch | Install the CUDA wheel (`pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cu126`); `torch.cuda.is_available()` must be true. For a large model use `--profile low_vram`. |
| Topics look split into many small groups | Lexical grouping is the no-download fallback | Rename topics through `PATCH /v1/topics/{job}/{topic}`, or try `TOPIC_BACKEND=semantic` after `pip install ".[deep]"` (not tested on real data). |
| A resumed collection fails on a page token | YouTube expired the saved token | Delete that video's checkpoint (`cache:comments:<video_id>` in the records table) and rerun; automatic reset isn't implemented. |
| Odd import or version errors | A venv reused across Windows and WSL, or packages outside the lock | Make a fresh venv and `pip install -r requirements.lock`. |
| Summary says `source: rules` with an LLM configured | LLM failed, timed out or invented a number | Look at `fallback_reason` or `rejected_because` in the response, and at `data/llm_calls.jsonl`. |

## Routine

- Weekly: check the GitHub Action "Weekly channel report" ran; download the artifact.
- Monthly: `python scripts/purge_data.py` (removes records and finished jobs older than 30 days).
