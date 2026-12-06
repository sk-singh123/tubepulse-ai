# Results

Every number in this file came from a command I ran, with the date and machine next to it. If a check was not run, it says so. Raw outputs live in [`docs/results/`](docs/results/).

**Where I ran things.** Unless a row says otherwise: a cloud Linux workspace, Intel Xeon @ 2.30 GHz, 2 vCPU, 7 GB RAM, Python 3.12.3, 6 Dec 2026. This is not my laptop. The October data was collected on my laptop (Windows 11, RTX 4060).

## 1. Engineering checks

| Check | Command | Result |
|---|---|---|
| Tests | `pytest -q --cov=src --cov=apps` | 97 passed, 5 skipped (the 5 need `torch`, which the CPU image doesn't install). Line coverage 82%. (After the MUST stage alone: 45 passed, 78%.) |
| Lint | `ruff check .` and `ruff format --check .` | clean |
| Types | `mypy src apps/api` | no issues in 26 files |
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

## 4. SDE extras (R1)

| What | Command | Result |
|---|---|---|
| Versioned API | `GET /openapi.json` (test `test_openapi_lists_only_the_versioned_routes`) | all public routes under `/v1`; `/api` kept for the extension but hidden from the docs |
| Migrations | `pytest tests/test_jobs_repository.py` | run once each; a broken file leaves the db at the previous version; an old single-table db upgrades in place |
| Migration on real data | upgrade a copy of the October db ([migration_october_db.json](docs/results/migration_october_db.json)) | 10 old job blobs moved to `jobs`; 1,549 comments, 248 cache rows, 8 results untouched; 0.03 s |
| Idempotent submit | `test_same_request_returns_the_same_job` | same video and settings give the same job id while running and after finishing; a different cap gives a new job |
| Pagination | `test_results_are_paginated_with_totals` | 288 comments read back in pages of 100 with no repeats; `page.total` matches |

### Load test

One uvicorn worker on the same 2 vCPU as Locust, demo mode, rate limits raised because every simulated user comes from 127.0.0.1. Users poll a job, read saved results, resubmit and check health, with 0.5–2 s think time like the dashboard. Command: `locust -f loadtest/locustfile.py --headless -u <N> -r 10 -t 60s`.

| Users | Requests | Failures | p50 | p95 | p99 | Requests/s |
|---|---|---|---|---|---|---|
| 10 | 479 | 1 | 6 ms | 12 ms | 67 ms | 8.1 |
| 50 | 2,335 | 0 | 6 ms | 17 ms | 41 ms | 39.6 |
| 50, no think time (`NO_WAIT=1`, 45 s) | 11,716 | 0 | 170 ms | 300 ms | 400 ms | 265.9 |

The one failure at 10 users was a 404 on `/v1/results/video` in the first second, before any job had finished, which is the expected answer. With think time, requests per second is set by the users, not the server; the no-wait row is where one worker saturates on this machine. CSVs: `docs/results/locust_*`.

## 5. Model comparison workflow (R2)

**There is no real model score yet.** The labelling sheet, LLM pre-labelling, the import that refuses unreviewed rows, and the comparison script are built and tested. The real run is waiting on a YouTube key (to collect ~500 comments from the 10 channels in `configs/labelling_channels.yaml`) and then on my review of every row.

| What | Command | Result |
|---|---|---|
| Pipeline smoke test on synthetic fixtures | `python scripts/run_experiment.py --data data/fixtures/training.json --allow-synthetic --tag synthetic_smoke` | 153 train comments (17 videos), 63 on 7 held-out videos, 72 on the unseen channel. **Every model, including the rules, scores macro-F1 1.000.** The fixtures were written from the same phrase templates the rules match, so they can't rank models. This is why the real labelled set matters. |
| CPU latency per comment (from the same run) | measured inside `run_experiment.py` | rules 0.013 ms one at a time; TF-IDF + logistic regression 0.957 ms one at a time, 0.063 ms in a batch |
| DistilBERT | `scripts/train_transformer.py` | **not run.** This workspace blocks the PyTorch wheel index and the Hugging Face Hub. It needs to run on my laptop's RTX 4060 after the labels are reviewed |
| MLflow | `mlruns/` (local file store, git-ignored) | one run per model per experiment, with params, metrics and the JSON report |

## 6. Audience summary (R3)

| What | Command | Result |
|---|---|---|
| Faithfulness checker | `pytest tests/test_summary.py` | catches invented numbers ("73%", "14 days"), a number pushed in by a prompt-injection comment ("99.5%"), and citations of comment ids that weren't provided; schema failures fall back to rules |
| Rule summaries on real October results | `python scripts/summary_gold.py build --db <copy of October db>` then `eval` | 5 videos (4 real, 1 demo), 10–13 numbers checked per summary, all faithful (share 1.0) |
| LLM summaries | same, with `LLM_PROVIDER` and a key | **not run**: no LLM key in this session. Token, cost and latency columns are filled per call when it runs |
| 30-video gold set | `summary_gold.py build`, then my review | **not done**: needs 30 analysed videos (YouTube key) and my review |

What the October sheet already shows: the rule summary's "next video" pick is weak on real comments. It picked "keep making more videos" for the Tableau tutorial and a date question for the music video. The gold set will measure that properly.

## 7. Creator Assistant agent (R4)

Command: `LLM_PROVIDER=none python scripts/eval_agent.py`, 25 scripted tasks in `evals/agent_tasks.yaml`, demo data, live fetches denied.

| Planner | Success | Tool selection accuracy | Avg steps | Median time | Invalid citations |
|---|---|---|---|---|---|
| Rule plan (no LLM) | 22 / 25 (0.88) | 0.88 | 2.56 | 5.3 ms | 0 |
| LLM planner | not run (no key) | | | | |

The 3 misses are keyword routing mistakes: "Which topic are viewers *asking* me to cover next?" goes to the questions plan, "Which *of my videos* had the most *doubts*?" goes to questions instead of compare, and "Tell me something useful" falls through to the next-video plan. I left the rules alone rather than tune them to the eval. Traces for every run are in `data/traces/` (git-ignored); the scored rows are in [agent_eval_rules.json](docs/results/agent_eval_rules.json).

## 8. Customer setup (R5)

| What | Command | Result |
|---|---|---|
| Weekly report, demo channel | `python scripts/weekly_report.py --config configs/channels/demo.yaml` | 32 comments from 4 videos, 4 removed by the spam patterns, Markdown + 2 CSVs, week-over-week change shown; 0.01 s |
| Weekly report, CampusX | same with `configs/channels/campusx.yaml` | **not run**: needs a YouTube key |
| Onboarding, fresh machine path | new venv, `pip install -r requirements.lock`, first demo report | 24 s total (19 s install, 5 s report) on this cloud machine; a home connection will be slower |
| Time saved, October volume | `minutes_saved()` on the 1,480 real comments | about 182 min by hand vs 5 min with the report, **about 177 min a week**. Assumes 200 words/min reading, 4 s to note each comment, 5 min to read the report. Collection time not included. It's an estimate, not a timed study |
| Time saved, tiny channel | demo report | −1.8 min: at 32 comments, reading them yourself is quicker |

## 9. Statistics on the October comments (R6)

Command: `python scripts/quant_report.py` ([stats_october.json](docs/results/stats_october.json)). Labels are the rule analyser's, so these describe what the rules matched. This is descriptive statistics, not trading.

| Share (all 1,480 comments) | Value | 95% Wilson interval |
|---|---|---|
| Questions | 11.4% | 9.9–13.1% |
| Next-video requests | 2.7% | 2.0–3.7% |
| Hinglish | 7.9% | 6.6–9.4% |

Chi-square tests across the 4 videos with 50+ comments, Holm-adjusted for the 3 tests:

| Share | χ² (3 dof) | Holm p | Cramér's V | Note |
|---|---|---|---|---|
| Questions | 38.9 | 3.7e-8 | 0.16 | the AI engineering tutorial: 18 of 55 comments are questions |
| Next-video requests | 27.0 | 6.0e-6 | 0.14 | smallest expected count 1.5, so the chi-square approximation is shaky here |
| Hinglish | 77.0 | 4.1e-16 | 0.23 | the Tableau tutorial has 0 Hinglish comments; the film trailer has 71 |

**Ranking stability.** On the Tableau video (487 comments), 200 bootstrap resamples: on average 19% of the original top-10 ideas stay in the top 10 (95% interval 0–40%). The ranking past the first one or two ideas is not stable, so the weekly report shows the top 5 with example comments rather than a long ranked list. Resampling duplicates some comments, which can itself shuffle the clustering, so treat this as a rough check.

**Trend.** Kendall's τ of the weekly share against week number, weeks with at least 5 comments. Tableau video, 34 weeks: request share falls (τ = −0.37, p = 0.008); positive-sentiment share shows no trend (τ = 0.07, p = 0.60). The other videos had too few usable weeks (1, 3 and 15 weeks; the 15-week one shows no trend).
