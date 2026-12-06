# TubePulse AI — Project Summary and Verified Results

*Compiled 24 Nov 2026 from this folder's code, docs (`docs/`) and the app database (`data/tubepulse.db`). Every number below was checked against those files.*

## What the project is

TubePulse AI turns the comments on a YouTube video into audience insight: what viewers feel (sentiment), what they want (viewer intent), and which next-video topics they are asking for. It handles **English, Hindi and Hinglish** comments.

Three ways to use it:
- **FastAPI backend** that runs collection and analysis as background jobs, with partial results, caching and CSV export
- **Streamlit dashboard** with charts, counts and an uncertainty notice
- **Chrome extension (Manifest V3)** that sends the current video to the API

## Tech stack

Python 3.12 · FastAPI · Streamlit · SQLite · YouTube Data API v3 · scikit-learn (TF-IDF baselines) · PyTorch + Hugging Face Transformers (multilingual DistilBERT) · Chrome MV3 (JavaScript) · pytest, ruff, mypy · Docker files included

## How it works

1. **Collect:** the official YouTube Data API v3 with pagination, retries, quota tracking and resumable checkpoints (an interrupted collection picks up where it stopped). Author IDs are salted and hashed for privacy.
2. **Clean:** deduplication before analysis.
3. **Analyse (default deployment):** rule-based sentiment and multi-label intent, heuristic language detection, extraction of requested topics and lexical clustering.
4. **Rank:** next-video topic ideas ranked from what viewers ask for.
5. **Model training pipeline (built, not yet trained on real labels):**
   - 3 TF-IDF baselines: logistic regression, linear SVM, naive Bayes
   - multilingual DistilBERT multitask model: shared encoder, 4-class sentiment head and 8 independent intent outputs
   - video-level train/validation/test splits to prevent leakage, early stopping, and GPU-to-CPU fallback

## Verified results — real data (`data/tubepulse.db`, collected 4–18 Oct 2026)

| Metric | Value |
|---|---|
| Real comments collected | **1,549** (including **261 replies**) |
| Videos analysed | **5** |
| Duplicates removed | **69** |
| Comments analysed | **1,480** |
| Ranked next-video topic ideas | **179** |
| Languages detected | English 1,220 · **Hinglish 117** · Hindi 33 · Unknown 110 |
| Intents found | General discussion 675 · Praise 667 · **Questions 169** · **Next-video requests 40** · Suggestions 21 · Criticism 3 · Problem/confusion 2 |
| Sentiment | Neutral 811 · Positive 666 · Negative 2 · Mixed 1 |
| Cached API responses | 248 |

Videos covered: an AI engineering project tutorial, a Tableau tutorial, a Neo4j tutorial, a film trailer and a music video. The mix spans education and entertainment.

## Verified results — engineering checks (`docs/TEST_RESULTS.md`, 29 Sep 2026)

- `pytest`: **29 passed** in 11.6 s, plus **2** Chrome-extension JavaScript tests passed
- `ruff` lint and format check: passed
- `mypy`: no issues in 15 source files
- GPU (RTX 4060 Laptop) and CPU-only inference paths both passed on a tiny test transformer
- Mocked API collection passed for pagination, replies, retries, error handling, privacy filtering and interrupted-page resume
- End-to-end HTTP API passed: submit a video, get results, export CSV

## Resume bullets (as on the AiSensy resume)

- Built **FastAPI backend**, Streamlit dashboard and **Chrome extension (MV3)** that turn YouTube comments in **English, Hindi and Hinglish** into sentiment, **8 viewer intents** and ranked next-video ideas, with background jobs and caching;
- Collected **1,549 real comments from 5 videos** via **YouTube Data API v3** with pagination, retries, quota tracking and resumable checkpoints; salted author IDs, removed **69 duplicates** and ranked **179 topic ideas**;
- Built training pipeline for **3 TF-IDF baselines** and a **multilingual DistilBERT multitask model** (4 sentiment, 8 intent heads) with video-level splits to prevent leakage and GPU-to-CPU fallback;

Optional outcome bullet: *Surfaced 179 ranked topic ideas, 169 viewer questions and 40 explicit video requests from 1,480 comments.*

## Be honest about this in interviews

- **The real-data results come from the rule-based analyser, not DistilBERT.** The DistilBERT and TF-IDF training pipelines run end to end, but only on **288 synthetic examples** as a smoke test. There is **no real accuracy or F1 score** yet, because no human-reviewed labels exist. Don't claim the deep-learning model beats the rules.
- The language and intent labels are unvalidated rule outputs. Treat the counts as indicative, not measured accuracy.
- The rule pipeline's speed was measured only on 24 synthetic comments: about **3 ms median** over 10 warmed runs.
- Not verified: Docker, PostgreSQL or Redis in production, BERTopic, an installed-Chrome popup test, or 50,000-comment scale.

**Good next step to strengthen the project:** label about 500 real comments using `docs/ANNOTATION_GUIDE.md`, fine-tune DistilBERT, and report macro-F1 against the best TF-IDF baseline on held-out videos. That gives you a real model result for the resume.
