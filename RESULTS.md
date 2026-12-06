# Results

Every number in this file came from a command I ran, with the date and machine next to it. If a check was not run, it says so. Raw outputs live in [`docs/results/`](docs/results/).

**Where I ran things.** Unless a row says otherwise: a cloud Linux workspace, Intel Xeon @ 2.30 GHz, 2 vCPU, 7 GB RAM, Python 3.12.3, 6 Dec 2026. This is not my laptop. The October data was collected on my laptop (Windows 11, RTX 4060).

## 1. Engineering checks

| Check | Command | Result |
|---|---|---|
| Tests | `pytest -q --cov=src --cov=apps` | 45 passed, 5 skipped (the 5 need `torch`, which the CPU image doesn't install). Line coverage 78% |
| Lint | `ruff check .` and `ruff format --check .` | clean |
| Types | `mypy src apps/api` | no issues in 18 files |
| Extension | `node --test apps/chrome-extension/*.test.js` | 2 passed |
| End to end, demo mode | `python scripts/smoke_api.py` against the Space-style process | submit 14 ms, submit to complete 132 ms, 24 comments, 14 topics, 24 CSV rows ([e2e-result.json](docs/e2e-result.json)) |
| Space-style start on port 7860 | `bash docker/start.sh` from a clean env built only from `requirements.lock`, then `python docker/healthcheck.py` | healthy after about 8 s; `/health` says `mode: demo`; dashboard returned 200 and completed a demo in headless Chrome with no console errors |
| Docker image build | `docker build .` | **not run here.** Docker Hub is blocked by this workspace's network policy. The CI `docker` job builds the image and waits for `healthy` on every push |

What I found when I started: the restored code gave 24 passed and 5 skipped (not the 29 passed recorded in September), 39 ruff errors and 28 unformatted files. The ruff issues were all one-line statements and unused imports; one commit fixed them with no behaviour change.

## 2. Pipeline speed

Command: `python scripts/measure_pipeline.py` (default rule model). The "scale" sets are synthetic comments made by joining two fixture comments, so they don't get removed as duplicates. They test speed, not accuracy.

### Before and after the dedup fix

The first run showed dedup taking almost all the time on larger inputs. Comments that start the same way ("please make a video on…") land in the same bucket, and each one was compared to every earlier one with `SequenceMatcher.ratio()`. I added cheap upper-bound checks before that call. The kept comments are identical on all four sets I checked.

| Input | Before: median | Before: comments/s | After: median | After: comments/s | Dedup share after |
|---|---|---|---|---|---|
| 24 fixture comments | 2.9 ms | 8,304 | 4.3 ms | 5,546 | 7% |
| 288 fixture comments (4 channels) | 116.5 ms | 2,473 | 25.1 ms | 11,490 | 20% |
| 1,000 synthetic | 2.36 s | 423 | 0.42 s | 2,408 | 31% |
| 5,000 synthetic | 53.0 s | 94 | 5.0 s | 1,002 | 57% |

The 24-comment row moved by about a millisecond in both directions between runs; at that size it is noise. Dedup is still the largest stage at 5,000 comments, so it's the next thing to look at if real channels get that big.

Sources: [pipeline_before_dedup_fix.json](docs/results/pipeline_before_dedup_fix.json), [pipeline.json](docs/results/pipeline.json).

### Time per job through the running API

A real uvicorn server with result caching turned off, 30 jobs each after 2 warm-up jobs. "Server" is the job's own `created_at` to `completed_at`. "Client" includes HTTP and polling every 10 ms.

| Job | Comments | Server p50 | Server p95 | Client p50 | Client p95 |
|---|---|---|---|---|---|
| Demo video | 24 | 15.3 ms | 20.8 ms | 40.3 ms | 42.8 ms |
| Demo channel | 288 | 119.5 ms | 157.7 ms | 161.4 ms | 202.6 ms |
| Demo channel, before the dedup fix | 288 | 318.1 ms | 364.2 ms | 359.9 ms | 419.5 ms |

**One real video: not run.** It needs a YouTube key. The command is `python scripts/measure_pipeline.py --video-id <id>` with `YOUTUBE_API_KEY` in `.env`.

## 3. Real data from October (rule-based analyser)

Checked again today by reading a copy of the original `data/tubepulse.db` (the copy, not the original file, so nothing in the original folder was written).

| | Value |
|---|---|
| Comments collected (4–18 Oct 2026) | 1,549, of which 261 are replies |
| Videos | 5 (AI engineering tutorial, Tableau tutorial, Neo4j tutorial with 1 comment, a film trailer, a music video) |
| Duplicates removed | 69 |
| Comments analysed | 1,480 |
| Ranked topic ideas | 179 |
| Languages | English 1,220, Hinglish 117, Hindi 33, Unknown 110 |
| Intents | general 675, praise 667, questions 169, next-video requests 40, suggestions 21, criticism 3, confusion 2 |
| Sentiment | neutral 811, positive 666, negative 2, mixed 1 |

These labels are the rule analyser's output. Nobody has checked them by hand, so they are counts of what the rules matched, not measured accuracy. There is no real model accuracy in this project yet.
