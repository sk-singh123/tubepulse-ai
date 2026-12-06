# Troubleshooting

**Python is not found.** Install Python 3.11/3.12 or use the existing `.venv/Scripts/python.exe` on the build machine. Activate your environment before following short commands.

**The dashboard cannot reach the backend.** Start Uvicorn first and open `/health`. API_BASE defaults to `http://127.0.0.1:8000`. Do not confuse the API port with Streamlit's 8501 port.

**Live mode asks for a key or salt.** Copy .env.example to .env, set both values, enable the YouTube Data API in Google Cloud, and restart. Never paste your key into the extension.

**Quota exceeded, disabled comments or deleted video.** These are normal API outcomes. The app explains them. For quota, inspect the Google Cloud console; the local request counter does not know other applications' usage. Channel jobs skip disabled/unavailable videos with warnings.

**A job stopped.** Restarting the backend marks it interrupted. Submit the same URL again to resume persisted pages. Short-lived response caching can briefly return older comments. Invalid/stale page tokens may require clearing only that collection checkpoint; an automatic stale-token reset is not implemented.

**GPU is not detected.** Run scripts/check_environment.py. NVIDIA driver presence alone is insufficient: `torch.cuda.is_available()` must be true. Install the CUDA wheel, not CPU-only torch. This machine used torch 2.7.1+cu126 with driver 576.40. If a model is too large, use low_vram, shorter inputs or CPU. Inference reduces batches automatically; training currently needs an explicit retry with a smaller profile.

**Topics look fragmented.** Lexical grouping is intentionally the no-download fallback. Try semantic mode with its dependencies and downloaded weights, or manually correct names using the topic endpoint. Even semantic clusters require review.

**Extension errors.** Load the unpacked folder, run the local backend, configure the key, and open a supported YouTube URL. Keep scripts local; Manifest V3 disallows remote executable code. The popup reads the current tab URL, not page comments.

**SQLite locking.** Keep one backend process, use the configured timeout and WAL. Move to a tested database/queue design before multi-worker deployment. Redis is not part of the local implementation.

**Package conflicts.** Recreate a clean virtual environment. Consult the pinned pyproject and tested requirements lock. WSL and Windows environments are separate; do not reuse a Windows .venv inside WSL.
