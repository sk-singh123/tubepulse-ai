> History from September–October 2026, kept for context. Current status and every current number are in [RESULTS.md](../RESULTS.md).

# Development and acceptance status

> Recovery note: see RECOVERY.md. Results below describe the original build. Deleted machine-generated report files and the environment must be regenerated; the restored source passed syntax checks and extension URL tests.

## Delivered and exercised

The local synthetic demo is runnable. A browser submission completed and displayed 24 synthetic comments, sentiment/intent summaries and ranked topics. The running HTTP API accepted the extension-style video-ID payload, returned a job, and exported CSV. GPU availability was verified through PyTorch and actual CUDA operations. Tiny saved transformer inference was exercised on CPU and CUDA; it is a software test, not a trained research model.

Environment: Windows 11, Python 3.12.14, NVIDIA RTX 4060 Laptop GPU, 8188 MiB VRAM, driver 576.40, torch 2.7.1+cu126, CUDA runtime 12.6, BF16 available. WSL inspection returned access denied. Environment details are in environment.json.

## Validation evidence

- Python unit/integration suite: see final TEST_RESULTS.md.
- JavaScript URL tests: 2 passed.
- Ruff formatting and lint: passed.
- Mypy: passed for src and apps/api (15 source files); optional training scripts are not included in that type-check scope.
- Synthetic baseline training: all three estimators trained and validation-selected successfully; output is baseline-smoke-output.json. Metrics are not real-audience accuracy.
- Actual local HTTP end-to-end result: e2e-result.json.
- Rule-pipeline benchmark: PERFORMANCE_BENCHMARKS.md and benchmark.json.
- Browser: Streamlit form submission, completed synthetic result and visible charts checked.

## Phase record

Tests were run in integrated checkpoints, not independently after each of the 22 brief phases. The table records actual evidence rather than claiming unperformed per-phase runs.

| Brief phase | Main files | Implemented / verified | Limitation and next step |
|---|---|---|---|
| 1 environment | scripts/check_environment.py, src/gpu.py | Driver, VRAM, torch CUDA and BF16 checked | WSL unavailable to inspect |
| 2 configuration | pyproject.toml, .env.example, configs | Isolated environment installed; lock saved | Recreate venv on another machine |
| 3 collection | src/collection.py | URL, pagination, replies, retry, quota errors, interruption/resume tests | Live key required to verify real API calls |
| 4 cleaning/storage | src/preprocessing.py, src/database.py | Hindi/Hinglish/emoji checks, dedup, WAL and cache tests | Semantic duplicate audit and periodic remote deletion review remain |
| 5 annotation | src/annotation.py, configs/label_studio.xml, scripts/import_annotations.py | Two-review agreement and import tests; active sample exporter | Human annotators must supply labels |
| 6 baselines | src/training.py, scripts/train_baseline.py | Three classifiers trained on synthetic fixture; group leakage test | Real metrics blocked on reviewed dataset |
| 7 transformers | src/transformer.py, scripts/train_transformer.py | Shared heads and local saved inference tested | Neither multilingual pretrained candidate fine-tuned; needs human labels |
| 8 GPU | src/gpu.py, src/transformer.py | CUDA arithmetic and tiny saved model inference on actual GPU | Full encoder memory/latency comparison, training OOM automation unfinished |
| 9 progressive inference | src/jobs.py | Partial snapshot, duplicate job, cache and restart behavior tested | In-process only; Redis production queue unfinished |
| 10 topics | src/topics.py, src/semantic.py | Lexical clustering exercised | Optional BERTopic downloads/integration not exercised |
| 11 ranking | src/topics.py | Bounded normalized scores and evidence generated | Demand weights not validated against creator outcomes |
| 12 backend | apps/api/main.py | Health, jobs, both source types, exports, rename, demo/live separation tested | Loopback single-process deployment only |
| 13 dashboard | apps/dashboard/app.py | Real browser demo completed | 50k-comment smoothness not verified |
| 14 extension | apps/chrome-extension | URL tests and matching HTTP payload verified | Chrome installation and complete popup lifecycle not exercised |
| 15 limitations | docs/ASSUMPTIONS_LIMITATIONS.md, README.md | 12 assumptions and 28 limitations present | Continue reviewing for real deployments |
| 16 challenges | docs/HUMAN_CHALLENGES.md | 48 difficulties with causes, symptoms, remedies and prevention | Guidance, not a fabricated development diary |
| 17 ethics | docs/PRIVACY_ETHICS.md | Author fields stripped and hashes excluded from reports | Text still needs PII review before sharing |
| 18 tests | tests/ | Integrated suite, formatting, lint and type checks executed | One third-party deprecation warning retained |
| 19 benchmark | scripts/benchmark_inference.py | Ten warm local fixture runs measured | No live/large-scale/real-model latency claim |
| 20 demo | scripts/smoke_api.py | Running backend + browser synthetic demo succeeded | Real API requires key |
| 21 fixes | code and tests | Fixed type errors, environment versions and dashboard theme | See unfinished requirements below |
| 22 setup | README.md, start.ps1, Dockerfile, compose | Local start commands executed | Docker/PostgreSQL not exercised |

## External blockers and unfinished requirements

**The entire research brief is not yet complete.** The live acceptance test needs a valid user-provided YouTube API key. Meaningful experiments need the planned human-reviewed corpus; synthetic data cannot replace it. No real comments, 5,000 reviewed labels, two-model trained comparison, calibrated final model or claimed accuracy gain is supplied.

Engineering requirements still unfinished: Redis-backed production workers, fully streaming 50k storage/aggregation, verified Shorts separation, semantic deduplication before splits, automatic training OOM recovery, calibration/error-analysis reports, richer GPU utilization logging, automatic drift monitoring, and a full installed-Chrome extension test. Existing optional deep/topic/training code must be exercised with real inputs before production use.

No secrets or real viewer data are included in the distributable ZIP. It excludes .venv, caches, local database, logs, trained synthetic weights and raw/interim/processed datasets. Synthetic fixtures and measured reports are included.
