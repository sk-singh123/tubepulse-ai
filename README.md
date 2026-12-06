# TubePulse AI

**Restored 3 October 2026:** source and fixtures were recovered after deletion. Recreate `.venv` using the installation commands below; the previous environment and exact transitive dependency lock no longer exist. Test/benchmark reports describe the earlier build unless stated otherwise. See [recovery details](docs/RECOVERY.md).

Audience intelligence and next-video ideas from public YouTube comments.

TubePulse collects comments through the official YouTube Data API, groups requests, and explains why an idea ranks highly. Sentiment alone cannot tell a creator what to teach next: a positive comment can still contain a question, a complaint, or a request.

## What works now

This is a runnable local application with a FastAPI backend, Streamlit dashboard, Manifest V3 extension, SQLite persistence, official-API collection, page checkpoints, partial results, result caching, CSV/JSON/Parquet export, anonymized evidence, and a no-key synthetic demo. The default analysis uses **unvalidated language rules and lexical clustering**. It is useful for exploring the workflow, not for claiming research accuracy.

Training code supports TF-IDF logistic regression, linear SVM and naive Bayes, plus multilingual single-task sentiment and multitask transformers. Synthetic baseline training is a smoke test only. No completed human-labelled experiment, trained real-audience model or proof of transformer superiority is supplied.

## Quick start on Windows

Use Python 3.11 or 3.12. Run all commands from this project folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
.\.venv\Scripts\python.exe scripts/check_environment.py
.\.venv\Scripts\python.exe -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

Open a second terminal:

```powershell
.\.venv\Scripts\python.exe -m streamlit run apps/dashboard/app.py
```

Open <http://127.0.0.1:8501>, leave **Use synthetic demo comments** enabled, and select **Explore audience signals**. The API documentation is at <http://127.0.0.1:8000/docs>.

After creating `.venv`, `./start.ps1` starts both services in the background and writes logs under `data/`. A virtual environment is not portable; recreate it on another computer.

## Linux / WSL2

Prefer a working WSL2/Linux installation for longer training jobs. WSL enumeration was denied in this build environment, so it was not used or verified.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
python scripts/check_environment.py
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
# second terminal, same environment:
streamlit run apps/dashboard/app.py
```

## API key and privacy

Create a Google Cloud project, enable YouTube Data API v3, create an API key, and restrict it to that API. Put it in `YOUTUBE_API_KEY` in `.env`, never in the extension. Generate `AUTHOR_SALT` with `python -c "import secrets; print(secrets.token_hex(32))"`. Keep the salt private and stable for a dataset. Restart the backend after changing configuration. No paid model service is required. Live analysis is not verified until a valid key is supplied.

The collector strips author names, profile pictures and channel URLs before saving API responses. Author IDs are salted hashes. Comment text may still contain personal information supplied by the commenter; inspect and redact it before sharing. Raw preservation means **privacy-filtered API JSON**, not an untouched copy of identifying fields. Cached API JSON is stored in the local database. Run `python scripts/purge_data.py` regularly to remove records older than 30 days; review exports separately. See [privacy guidance](docs/PRIVACY_ETHICS.md).

## Collection

Video forms include watch, Shorts, live, embed and youtu.be URLs. Channel forms support `/channel/UC…` and `/@handle`; legacy custom channel URLs are not supported. Channel collection follows the uploads playlist. The dashboard's comment cap is total per job; the CLI's cap is per video.

```bash
python scripts/collect_channel.py --channel-url "https://www.youtube.com/@freecodecamp" --max-videos 10 --max-comments 500
python scripts/collect_channel.py --channel-url "URL" --incremental
```

Configure suggested initial sources in `configs/profiles.json`. The proposed 150–200 videos, 50,000 comments and 5,000 reviewed labels are **research targets**, not data already collected. Requests fetch full reply pages up to the selected cap. Retryable failures use backoff; saved pages survive restarts. A new completed collection starts at newest comments. Incremental mode stops at a page without new IDs, so edits to older comments and older-thread replies require periodic full refreshes.

YouTube's duration metadata does not reliably identify Shorts. Content type is recorded as unknown instead of pretending every short-duration video is a Short; verified content-type separation remains a research-data curation step.

## Annotation and experiments

```bash
python scripts/prepare_annotation.py --input data/raw/comments.json
python scripts/train_baseline.py --data data/processed/reviewed.json --holdout-channel CHANNEL_ID
python scripts/evaluate.py
```

Import the annotation tasks and `configs/label_studio.xml` into Label Studio. Use two annotators and adjudicate disagreements. See [annotation guide](docs/ANNOTATION_GUIDE.md) for the training JSON schema and workflow. Active sampling combines uncertain examples with lexical diversity. Pseudo-labels are not automatically accepted; the experiment scripts require reviewed labels for validation and test.

Baseline training reserves recent videos as a temporal test, then splits remaining videos approximately 70/15/15. An optional whole-channel holdout is separate. Preprocessing is fitted only on training data. Exact/near-text duplicates are removed first; semantic duplicate review is still required before real research. Model selection uses validation macro F1; heldout tests are reported afterward. Reports include per-class precision/recall/F1, weighted F1, confusion matrix, intent micro/macro F1, Hamming loss, timing, split sizes, model size and dataset hash.

The default `train_baseline.py` input is synthetic and reports that fact. **Do not present its scores as real-world accuracy.** For deployment set `MODEL_BACKEND=baseline` and a trusted local `MODEL_PATH`. Joblib can execute code; do not load model files from strangers.

## Transformers and GPU

```bash
pip install torch==2.7.1 --index-url https://download.pytorch.org/whl/cu126
pip install '.[deep]'
python scripts/check_environment.py
python scripts/train_transformer.py --profile balanced
python scripts/train_transformer.py --model google-bert/bert-base-multilingual-cased --output models/mbert --profile low_vram
python scripts/train_transformer.py --single-task --output models/single-task
python scripts/evaluate.py --transformer --model models/transformer
```

These commands require human-reviewed train/validation splits and model downloads. See [model card](docs/MODEL_CARD.md) for candidates, licences and experimental gaps. The shared encoder has sentiment and intent heads. Training uses weighted CE/BCE losses, dynamic padding, gradient accumulation, clipping, early stopping, a learning-rate schedule, validation-only thresholds, and checkpoints. Resume with `--resume`. Single-task mode trains sentiment only and must not be deployed as an intent model.

Profiles: `low_vram`, `balanced`, `maximum_speed`, `cpu_fallback`. Initial batch size is conservatively bounded by free VRAM, not guaranteed safe for every encoder. Inference retries CUDA out-of-memory with smaller batches and ultimately CPU. Training OOM currently requires restarting with `low_vram`; automatic training OOM recovery, calibration and DataLoader tuning are unfinished. BF16 is preferred when CUDA supports it; FP16 otherwise. CPU uses FP32. Inspect `nvidia-smi -l 1`. No torch.compile, quantization or ONNX speedup is claimed without a benchmark.

## Topics and recommendations

Default lexical grouping works without model downloads. Set `TOPIC_BACKEND=semantic` after installing `.[deep]` for multilingual Sentence Transformers plus BERTopic/UMAP/HDBSCAN. This optional pipeline needs downloaded weights and was not exercised on a real research corpus.

Ranking normalizes evidence relative to the current set of topics: support, explicit requests, unique hashed authors, capped likes/replies, recency, questions, confusion, growth and model probabilities when available. Missing confidence is omitted and weights are renormalized. Scores are **relative rankings, not probabilities of success**. Growth compares comments in the two most recent 30-day windows, within the collected sample. Topic names are extractive and can be corrected through `PATCH /api/topics/{job_id}/{topic_id}`.

## Near-real-time architecture

Submitting a job does not wait for collection. A bounded thread pool runs background work, prevents equivalent active jobs, saves partial snapshots, and reuses fresh results. The model loads once per backend process. Partial snapshots are less frequent as collections grow. SQLite uses WAL mode and indexed records. API comment responses are paginated; result payloads are currently materialized in memory and are not validated for 50,000-comment throughput. Use **one Uvicorn worker** locally. Redis production queuing is not implemented; do not run this in-process queue across multiple web workers.

## Chrome extension

Go to `chrome://extensions`, enable Developer mode, choose **Load unpacked**, and select `apps/chrome-extension`. Start the local backend, configure your API key, open a YouTube video, then click the extension. It requests `activeTab` and local-backend access only. It checks the current URL while open, including YouTube navigation changes; it does not scrape comments or inject page content. Popup work stops when it closes; reopening can retrieve cached results. Full Chrome installation and live-key behavior need manual verification.

```bash
node --test apps/chrome-extension/url.test.js
```

## Testing, benchmarks and deployment

```bash
pytest -q
ruff check .
ruff format --check .
mypy src apps/api
python scripts/benchmark_inference.py
```

See [measured benchmarks](docs/PERFORMANCE_BENCHMARKS.md), [development status](docs/DEVELOPMENT_STATUS.md), [human challenges](docs/HUMAN_CHALLENGES.md), and [troubleshooting](docs/TROUBLESHOOTING.md). `requirements-lock.txt` records the tested Windows environment. Install CUDA torch separately using the matching wheel index before restoring pinned packages.

`docker compose up --build` supplies a local CPU deployment with API and dashboard. Copy `.env.example` to `.env` first. Containers were not exercised here. For remote access, add TLS, authentication, an external queue, secrets management and retention scheduling. The local API is intentionally bound to loopback and is not a public multi-user service.

## Assumptions and limitations

Read [all twelve working assumptions and twenty-eight limitations](docs/ASSUMPTIONS_LIMITATIONS.md). They apply to every report. The following list is included here so it is not hidden behind a link:

1. Commenters do not represent every viewer.
2. Strong positive and negative opinions may be overrepresented.
3. Deleted, private, unavailable and disabled comments cannot be analysed.
4. API quotas and network failures restrict collection.
5. Sarcasm, humour and indirect meaning can be misclassified.
6. Hindi and Hinglish spelling is inconsistent.
7. One comment may contain several sentiments and intentions.
8. Human annotators may disagree or make mistakes.
9. Praise and general discussion may greatly outnumber requests.
10. Topic-clustering algorithms may merge different topics or separate similar ones.
11. Recommendations cannot guarantee video success.
12. Video success also depends on title, thumbnail, timing, quality, competition and YouTube’s recommendation system.
13. Likes and replies can be manipulated by bots or coordinated activity.
14. Technology-channel models may not generalize to gaming, politics, music, cooking, healthcare or entertainment.
15. Audience interests and language change over time.
16. Transformer training requires more memory, energy and time than traditional ML.
17. Deep learning may provide only a small improvement over a simpler model.
18. Transformer predictions are not completely explainable.
19. Public comments still create privacy and ethical responsibilities.
20. Private metrics such as retention, click-through rate and subscriber conversion are unavailable without creator authorization.
21. The Chrome extension depends on the backend, internet connection, API quota and deployed models.
22. Preliminary partial results can change after full analysis.
23. Very small comment samples should not produce strong recommendations.
24. Topic names generated automatically may require human correction.
25. Spam detection will not identify every bot or coordinated campaign.
26. Model confidence does not prove that a prediction is correct.
27. Cached results may briefly differ from the latest comments.
28. “Real-time” analysis is limited by YouTube API response speed and data availability.

## Future improvements

Collect and review the target dataset; evaluate both multilingual encoders fairly; add calibrated probabilities and semantic duplicate audits; validate 50,000-comment performance; add Redis/RQ execution, streaming aggregate storage, verified Shorts separation, and installed-extension browser tests. These are outstanding work, not completed features.
