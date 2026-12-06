# Release notes

## v1.0.0: demo you can run anywhere

The first public version. It runs with no keys: the API and dashboard fall back to bundled synthetic comments, and the Space starts in demo mode.

- One container for Hugging Face Spaces: dashboard on 7860, API inside.
- Versioned API (`/v1`) with optional key auth, per-IP rate limits, strict IDs, idempotent job submission and paginated results.
- Jobs in their own SQLite table with versioned migrations.
- Dedup on 5,000 comments: 53 s → 5 s, with identical output.
- Fact-checked audience summary (LLM optional), the Creator Assistant agent, a weekly channel report, and statistics with intervals on every share.
- CI on every push, plus a weekly run.

Not in this release: a measured model accuracy. The labelling workflow is in place and waits on reviewed labels. Every number is in [RESULTS.md](../RESULTS.md).

### Chrome extension

Attach `dist/tubepulse-extension-1.0.0.zip` (built by `python scripts/package_extension.py`).

1. Start a local backend: `docker compose up --build` (or uvicorn on port 8000).
2. Unzip the file into a folder.
3. Open `chrome://extensions`, turn on **Developer mode**, click **Load unpacked**, and pick that folder.
4. Open a YouTube video and click the TubePulse icon.

The extension only talks to `http://127.0.0.1:8000`. It reads the tab's URL, never the page. If you set `API_KEY` on the backend, the extension can't send it yet; leave `API_KEY` unset for local use.
