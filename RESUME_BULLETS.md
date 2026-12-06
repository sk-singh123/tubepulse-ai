# Resume bullets

Every number comes from [RESULTS.md](RESULTS.md). The labels in the October data come from rules, not human review; don't describe them as model accuracy.

## SDE

*Title:* TubePulse AI: FastAPI service for YouTube comment analysis, deployed as a Docker Space

- Built a versioned FastAPI service (/v1) with API-key auth, per-IP rate limits, idempotent job submission and paginated results, covered by 97 pytest tests at 82% line coverage.
- Cut comment deduplication on 5,000 comments from 53 s to 5 s by adding upper-bound checks before difflib's quadratic match, after timing each stage showed dedup took almost all of it.
- Moved job state into SQLite with versioned SQL migrations and a one-active-job index; load-tested with Locust at p95 17 ms for 50 users on one worker.

## AI/ML

*Title:* TubePulse AI: multilingual comment classification with a leakage-safe evaluation pipeline

- Built a labelling and evaluation pipeline for English/Hindi/Hinglish YouTube comments: video-level splits, an unseen-channel test, bootstrap 95% CIs on macro-F1 and MLflow tracking.
- Analysed 1,480 real comments from 5 videos with a rule-based classifier (sentiment plus 8 intents), finding 11.4% questions (95% CI 9.9–13.1%) and 2.7% next-video requests.

*Weak spot, said honestly:* no trained model has a real score yet. A third bullet waits on the reviewed-label experiment.

## GenAI

*Title:* TubePulse AI: fact-checked LLM audience summaries with a rule fallback

- Built one provider interface for Groq, Gemini and Ollama with timeouts, retries, JSON-schema output, a response cache and per-call token, cost and latency logs.
- Added a faithfulness check that rejects any summary number not found in the computed counts; a test shows it catches a figure planted by a prompt-injection comment.
- Kept author IDs out of prompts and redacted emails, phones and links from comment text before any LLM call.

*Weak spot:* the LLM path has run only against test doubles, not a live provider, so there are no real token or cost numbers yet.

## Agentic AI

*Title:* TubePulse AI: Creator Assistant agent with typed tools and saved traces

- Built a 5-tool agent (Pydantic-typed arguments, 6-step limit, JSON trace per run) that answers questions like "what should my next video be?" from comment data.
- Measured it on 25 scripted tasks: 22 succeeded with 0 invalid citations and 2.6 steps on average, using a rule planner as the no-LLM fallback.
- Gated live YouTube fetches behind human approval, since they spend API quota, and limited citations to comment IDs that a tool actually returned.

## FDE

*Title:* TubePulse AI: weekly comment report for a YouTube channel, set up from one YAML file

- Wrote discovery notes, a runbook covering quota exhaustion and revoked keys, and onboarding for a Hinglish teaching channel, with each customer described by one YAML file.
- Built a scheduled weekly report (Markdown plus CSVs) with week-over-week change, and estimated 177 minutes a week saved at 1,480 comments under stated reading-speed assumptions.
- Measured onboarding from a clean environment to a first report at 24 seconds, and shipped the app as a single container that starts in demo mode with no secrets.

## Quant

*Title:* TubePulse AI: statistical analysis of audience comment shares

This project uses statistics, not trading, so I keep this section short.

- Put Wilson 95% intervals on every reported share and ran Holm-corrected chi-square tests across 4 real videos (question share χ² = 38.9, Cramér's V = 0.16).
- Bootstrapped the topic ranking and found only 19% of the top-10 ideas stable, so the report now shows the top 5 with evidence instead of a long ranked list.
