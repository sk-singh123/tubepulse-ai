# Evidence per role

Status: **measured** = ran in this repo with the number recorded in RESULTS.md; **implemented, not run** = code and tests exist but the real run needs a key or data I don't have yet; **planned** = not built.

| Role | Feature built | File(s) | Test / command | Measured result | Status |
|---|---|---|---|---|---|
| SDE | Versioned API, auth, per-IP limits, strict IDs | `apps/api/main.py`, `apps/api/security.py` | `pytest tests/test_security.py` | 401 without key, 429 with `Retry-After`, 422 on bad IDs, all tested | measured |
| SDE | Jobs table, SQL migrations, idempotent submit, pagination | `src/repository.py`, `src/migrations/` | `pytest tests/test_jobs_repository.py` | upgraded a copy of the October db: 10 jobs moved, 1,549 comments untouched, 0.03 s | measured |
| SDE | Load test | `loadtest/locustfile.py` | `locust ... -u 50` | p95 17 ms at 50 users; about 266 req/s when saturated | measured |
| SDE | Dedup speed-up | `src/preprocessing.py` | `python scripts/measure_pipeline.py` | 5,000 comments 53.0 s → 5.0 s, same output | measured |
| SDE | Container, CI, ADRs | `Dockerfile`, `.github/workflows/ci.yml`, `docs/adr/` | `bash docker/start.sh` + `docker/healthcheck.py` | healthy in about 8 s; image build itself only in CI | measured (image build: implemented, not run) |
| AI/ML | Labelling sheet, review-only import, model comparison with bootstrap CIs, MLflow | `src/labelling.py`, `src/evaluation.py`, `scripts/run_experiment.py` | `python scripts/run_experiment.py --allow-synthetic` | pipeline runs; synthetic scores are 1.0 for all models and mean nothing; CPU latency 0.013 ms (rules), 0.96 ms (TF-IDF LR) per comment | implemented, not run on real labels |
| AI/ML | DistilBERT multitask | `scripts/train_transformer.py`, `src/transformer.py` | needs GPU + reviewed labels | none | implemented, not run |
| GenAI | Provider interface, versioned prompts, cache, cost/latency log | `src/llm.py`, `prompts/` | `pytest tests/test_llm.py` | retries, schema checks, no retry on 401, cache hit, cost, redaction: 9 tests | measured (with a fake provider) |
| GenAI | Fact-checked audience summary | `src/summary.py` | `pytest tests/test_summary.py`; `scripts/summary_gold.py` | catches invented and injected numbers; rule summaries on 5 real/demo videos all faithful | measured (rules); LLM not run |
| Agentic AI | Creator Assistant: typed tools, step limit, approval, traces | `src/agent.py` | `python scripts/eval_agent.py` | 22/25 tasks, tool selection 0.88, 2.56 steps, 0 invalid citations (rule planner) | measured (LLM planner not run) |
| FDE | Discovery, per-channel config, weekly report, runbook, onboarding, demo script | `docs/DISCOVERY.md`, `configs/channels/`, `scripts/weekly_report.py` | `python scripts/weekly_report.py --config configs/channels/demo.yaml` | report in 0.01 s; onboarding 24 s; time saved ~177 min/week at October volume (stated assumptions) | measured (demo); CampusX live not run |
| Quant | Wilson CIs, chi-square + Holm, ranking bootstrap, trend test | `src/stats.py`, `scripts/quant_report.py`, `notebooks/case_study.ipynb` | `python scripts/quant_report.py` | questions 11.4% (9.9–13.1); χ² 38.9; top-10 overlap 0.19; Tableau requests trend τ −0.37, p 0.008 | measured (on rule labels) |
