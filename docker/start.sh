#!/usr/bin/env bash
# Start the API and the dashboard; if either dies, exit so the platform restarts us
# instead of serving a dashboard that can't reach its backend.
set -euo pipefail

API_HOST="${API_HOST:-127.0.0.1}"
PORT="${PORT:-7860}"

uvicorn apps.api.main:app --host "$API_HOST" --port 8000 --no-access-log &
streamlit run apps/dashboard/app.py \
    --server.address 0.0.0.0 \
    --server.port "$PORT" \
    --server.headless true \
    --client.toolbarMode viewer &

wait -n
status=$?
echo "{\"level\": \"error\", \"event\": \"process_exited\", \"status\": $status}" >&2
exit "$status"
