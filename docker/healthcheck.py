"""Container health: both the dashboard and the internal API must answer."""

import os
import sys
import urllib.request

port = os.getenv("PORT", "7860")
for url in (f"http://127.0.0.1:{port}/_stcore/health", "http://127.0.0.1:8000/health"):
    try:
        with urllib.request.urlopen(url, timeout=3) as response:
            if response.status != 200:
                sys.exit(f"{url} answered {response.status}")
    except OSError as exc:
        sys.exit(f"{url} unreachable: {exc}")
