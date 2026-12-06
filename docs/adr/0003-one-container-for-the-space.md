# 3. One container: Streamlit public, API internal

Date: 6 Dec 2026. Status: accepted.

## Context

A Docker Space exposes exactly one port (7860). The dashboard needs the API, and I wanted the Space to work with no secrets set.

## Decision

The Dockerfile starts uvicorn on `127.0.0.1:8000` and Streamlit on `0.0.0.0:7860` from one shell script. If either process exits, the script exits too, so the Space restarts instead of showing a dashboard with no backend. The health check calls both. The dashboard downloads exports server-side, because a visitor's browser can't reach the internal port.

## What I didn't choose

- Importing the FastAPI app into Streamlit directly. That's simpler on paper, but the dashboard would then bypass the HTTP layer (auth, limits, validation) that the extension uses, and I'd be testing two code paths.
- nginx in front of both so the API is public on the Space too. It's more config and another process. The extension talks to a local backend anyway.

## Consequences

- On the Space, only the dashboard is public. People who want the API (or the extension) run `docker compose up`, which publishes port 8000 on localhost.
- Rate limiting and the API key matter mostly for that self-hosted case. On the Space, the dashboard is the only client.
