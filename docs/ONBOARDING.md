# Onboarding: zero to a first report

Goal: a new user sees a useful result in under 15 minutes, first with no keys, then on their own channel.

## 1. Demo, no keys (about 2 minutes)

```bash
git clone https://github.com/sk-singh123/tubepulse-ai.git
cd tubepulse-ai
python3.12 -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.lock
python scripts/weekly_report.py --config configs/channels/demo.yaml
```

Open `reports/demo/<today>/report.md`. On a cloud machine with a fast link, the venv, install and this first report took 24 s in total (19 s install, 5 s report; measured 6 Dec 2026). On a home connection the install will take longer; I haven't timed that.

For the dashboard instead: `docker compose up --build` and open http://127.0.0.1:7860, or run the two processes as in the README.

## 2. Your own channel (about 10 minutes)

1. **Get a YouTube key (5 min).** Google Cloud Console → new project → enable "YouTube Data API v3" → Credentials → API key → restrict it to that API.
2. **Fill `.env` (1 min).** `cp .env.example .env`, paste the key into `YOUTUBE_API_KEY`, and set `AUTHOR_SALT` to the output of `python -c "import secrets; print(secrets.token_hex(32))"`.
3. **Describe the channel (2 min).** `cp configs/channels/campusx.yaml configs/channels/mychannel.yaml` and change `name`, `label` and `channel` (your `@handle`). Leave the rest as is for the first run.
4. **Run it (1–2 min).** `python scripts/weekly_report.py --config configs/channels/mychannel.yaml`. It prints the quota units it used; 5 videos × 300 comments is roughly 100 of your 10,000 daily units.

## 3. Every week, automatically

Push the repo to GitHub, add `YOUTUBE_API_KEY` and `AUTHOR_SALT` as repository secrets, and the "Weekly channel report" workflow builds a report for every file in `configs/channels/` on Monday morning. Download it from the run's artifacts.

If something fails, the error message names the fix. The longer list is in [RUNBOOK.md](RUNBOOK.md).
