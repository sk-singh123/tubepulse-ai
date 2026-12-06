# TubePulse AI: project summary

*Updated 6 Dec 2026. The first version of this file (24 Nov) covered the October data and the September test run. This one adds the production work. Every number here is also in [RESULTS.md](RESULTS.md), with the command that produced it.*

## What it is

TubePulse turns YouTube comments (English, Hindi, Hinglish) into sentiment, eight viewer intents and ranked next-video ideas. It comes as a FastAPI backend with background jobs, a Streamlit dashboard, a Chrome extension, a weekly channel report and a small agent that answers creator questions. With no keys it runs on bundled synthetic comments.

## Verified results

**Real data, collected 4–18 Oct 2026, rule analyser** (rechecked today against a copy of the database):
1,549 comments (261 replies) from 5 videos; 69 duplicates removed; 1,480 analysed; 179 ranked topic ideas. Languages: English 1,220, Hinglish 117, Hindi 33, Unknown 110. Questions 169 (11.4%, 95% CI 9.9–13.1%), next-video requests 40 (2.7%, 2.0–3.7%).

**Engineering, 6 Dec 2026:**
- 97 tests passed, 5 skipped (need torch), 82% line coverage; ruff and mypy clean; 2 extension tests passed.
- End-to-end demo flow (submit → poll → results → CSV) passed against the Space-style process on port 7860, healthy after about 8 s.
- Dedup on 5,000 comments: 53.0 s → 5.0 s with identical output; demo channel job p50 318 → 120 ms.
- Locust, one worker: p95 17 ms at 50 users; saturates at about 266 requests/s.
- Creator Assistant (rule planner): 22 of 25 scripted tasks, 0 invalid citations.
- Statistics: question share differs across the 4 videos (χ² 38.9, Holm p 3.7e-8); only 19% of the top-10 ideas survive a bootstrap.

## What is still not true

- **No real model accuracy.** The rule analyser produced the October results. DistilBERT and the TF-IDF baselines have only run on synthetic data, where every model scores 1.0 because the data was written from the same phrases as the rules. The labelling workflow is built; it needs about 500 comments that I review myself.
- The Docker image hasn't been built outside CI. LLM features haven't run against a real provider. The CampusX weekly report hasn't run live.

Resume wording per role: [RESUME_BULLETS.md](RESUME_BULLETS.md). Evidence per role: [docs/ROLE_EVIDENCE.md](docs/ROLE_EVIDENCE.md).
