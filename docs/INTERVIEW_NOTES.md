# Interview notes

Short answers I'd give out loud. The numbers are in [RESULTS.md](../RESULTS.md).

**One trade-off I made:** I kept a thread pool and SQLite instead of Celery, Redis and PostgreSQL. A free Hugging Face Space is one container with no extra services, and one user at a time doesn't need a broker. The cost: I must run a single uvicorn worker, and a crash loses the job's progress (but not the comments already saved).

**One thing that failed and how I fixed it:** my first speed run took 53 seconds for 5,000 comments. I assumed clustering was the problem, but timing each stage showed deduplication taking almost all of the time. Comments like "please make a video on…" all share an opening, so they landed in one bucket and got compared pairwise with `SequenceMatcher.ratio()`. I added the cheaper upper-bound checks it offers, plus a length check, before the full comparison. It went down to 5 seconds, and I verified the kept comments were identical on four datasets.

## SDE

**How do you stop two identical requests from starting two jobs?** Each request gets a key (video, settings, model). A partial unique index in SQLite allows only one queued or running job per key, so a repeat returns the existing job id, running or recently finished. A test submits the same video twice and checks the id.

**How did you load test it?** With Locust, simulating dashboard polling at 10 and 50 users with think time, then once with no think time to find saturation. On one worker: p95 17 ms at 50 users, about 266 requests/s at saturation. Locust shared the same 2 vCPU, so the ceiling is a bit pessimistic.

**How do schema changes work?** Numbered SQL files, each applied once inside a transaction and recorded in a table. I tested a deliberately broken migration and checked that the database stayed at the previous version, and I ran the real upgrade on a copy of my October data.

## AI/ML

**What's your model's accuracy?** I don't have a real number yet, and I'd rather say that than quote the synthetic score. On my fixtures every model got 1.0 because the fixtures and the rules came from the same phrases. The pipeline is ready: about 500 comments from 10 channels, splits by video, one unseen channel, bootstrap intervals.

**How do you avoid leakage?** I split by video, not by comment, because comments under one video share vocabulary. Near-duplicates are removed before splitting, one channel is held out entirely, and the transformer trainer refuses to run if train and validation share a video.

**Why might DistilBERT not win?** With 500 labels and Hinglish spelling all over the place, character n-gram TF-IDF may hold its own. It costs under 1 ms per comment on CPU in my tests; I haven't measured DistilBERT's latency yet. I only switch the default if DistilBERT wins on held-out videos.

## GenAI

**How do you stop the LLM from making up numbers?** I don't let it compute anything. It gets the counts as facts, and afterwards I pull every number out of its reply and check it exists in those facts. If one doesn't, I fall back to a template summary and return the rejected one for debugging.

**What about prompt injection?** Comment text goes in a fenced block labelled as data, the output must match a schema, and the number check runs after. My test has a comment that tries to make the model say "every viewer loved it"; the made-up percentage gets caught.

**What gets logged per call?** Provider, model, prompt version, tokens in and out, cost when the price is known, latency, and whether it was a cache hit. I haven't got real numbers because I didn't run it against a live provider in this version.

## Agentic AI

**How do you know the agent is any good?** 25 scripted tasks with the expected tools and a check on the answer. The rule planner gets 22. The three misses are keyword routing mistakes, like "which topic are viewers asking for" going to the questions plan. I didn't tune the rules to the eval, because then the number would mean nothing.

**What stops it running forever or doing something expensive?** A 6-step limit, tool errors recorded as observations, and an approval gate on live YouTube fetches because they spend quota. Every run saves a JSON trace with each tool call, its inputs, outputs and latency.

**Can it make up quotes?** It can try, but citations are filtered to comment ids that a tool returned. Anything else is dropped and logged in the trace.

## FDE

**Who's the customer?** I used CampusX, a Hinglish data-science channel, as a practice customer. I haven't talked to them, and the discovery doc says that. It lists what I'd ask in the first call.

**How does a new channel get set up?** One YAML file: handle, number of videos, exclusions, assumptions for time saved. The weekly GitHub Action picks it up. Onboarding from a clean machine to a first demo report took 24 seconds on a fast link.

**How do you know it saves time?** I estimated it: about 182 minutes to read 1,480 comments by hand versus 5 minutes for the report, at 200 words a minute and 4 seconds per comment. It's an estimate with its assumptions written down, not a timed study. For a 32-comment week it actually loses time, and the report says so.

## Quant

**Is this a quant project?** No, there's no trading. It's statistics on comment shares: Wilson intervals, chi-square with Holm correction, a bootstrap and a trend test.

**Why Wilson intervals?** Many shares are small, like 2.7% requests, and some videos have 55 comments. The normal approximation can go below zero there; Wilson can't, and it's close to nominal coverage at small n.

**What surprised you?** The ranking. Only 19% of the top-10 ideas stayed in the top 10 under bootstrap, so I stopped showing long ranked lists. Also, one chi-square test had an expected count of 1.5, so I flagged its p-value as shaky instead of reporting it as clean.
