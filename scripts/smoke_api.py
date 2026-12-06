"""Drive a running backend through submit -> poll -> results -> CSV export.

    python scripts/smoke_api.py                      # local demo-mode server
    python scripts/smoke_api.py --base-url http://127.0.0.1:8000 --api-key KEY
"""

import argparse
import csv
import io
import json
import time
from pathlib import Path
import httpx

parser = argparse.ArgumentParser()
parser.add_argument("--base-url", default="http://127.0.0.1:8000")
parser.add_argument("--api-key", default="")
parser.add_argument("--video-id", default="abcdefghijk")
parser.add_argument("--out", default="docs/e2e-result.json")

if __name__ == "__main__":
    args = parser.parse_args()
    headers = {"X-API-Key": args.api_key} if args.api_key else {}
    with httpx.Client(base_url=args.base_url, timeout=20, headers=headers) as client:
        health = client.get("/health").json()
        assert health["status"] == "ok", health
        began = time.perf_counter()
        # No demo flag: the server decides (demo when it has no YouTube key).
        r = client.post("/v1/analyze/video", json={"video_id": args.video_id})
        r.raise_for_status()
        submit_ms = (time.perf_counter() - began) * 1000
        job_id = r.json()["id"]
        deadline = time.monotonic() + 120
        polls = 0
        while time.monotonic() < deadline:
            job = client.get(f"/v1/jobs/{job_id}").json()
            polls += 1
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.1)
        total_ms = (time.perf_counter() - began) * 1000
        assert job["status"] == "complete", job
        saved = client.get(
            f"/v1/results/video/{args.video_id}", params={"demo": str(job["demo"]).lower()}
        )
        assert saved.status_code == 200, saved.text
        export = client.get(f"/v1/export/{job_id}", params={"format": "csv"})
        assert export.status_code == 200
        rows = list(csv.DictReader(io.StringIO(export.content.decode("utf-8-sig"))))
        assert len(rows) == job["result"]["analysed_count"]
        report = {
            "date": time.strftime("%Y-%m-%d %H:%M %Z"),
            "base_url": args.base_url,
            "server_mode": health["mode"],
            "job_demo": job["demo"],
            "submit_ms": round(submit_ms, 1),
            "submit_to_complete_ms": round(total_ms, 1),
            "polls": polls,
            "analysed_comments": job["result"]["analysed_count"],
            "topics": len(job["result"]["recommendations"]),
            "csv_rows": len(rows),
            "csv_columns": list(rows[0].keys()) if rows else [],
            "saved_result_lookup": "passed",
        }
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
