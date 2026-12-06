"""Exercise a running local server, including the extension's video-ID payload."""

import json
import time
from pathlib import Path
import httpx

if __name__ == "__main__":
    with httpx.Client(base_url="http://127.0.0.1:8000", timeout=20) as client:
        assert client.get("/health").json()["status"] == "ok"
        began = time.perf_counter()
        r = client.post("/api/analyze/video", json={"video_id": "abcdefghijk", "demo": True})
        r.raise_for_status()
        submit_seconds = time.perf_counter() - began
        job_id = r.json()["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            job = client.get("/api/jobs/" + job_id).json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.1)
        assert job["status"] == "complete", job
        csv = client.get("/api/export/" + job_id + "?format=csv")
        assert csv.status_code == 200 and "comment_text" in csv.text
        report = {
            "mode": "synthetic demo",
            "job_id": job_id,
            "submit_seconds": submit_seconds,
            "cached": r.json()["cached"],
            "analysed_comments": job["result"]["analysed_count"],
            "export_csv": "passed",
            "extension_payload_contract": "passed (video_id with demo flag for no-key verification)",
        }
        Path("docs/e2e-result.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report, indent=2))
