"""Measure pipeline speed: comments/second per stage, and p50/p95 time per job.

Usage: python scripts/measure_pipeline.py [--video-id ID]
(--video-id also times one live job and needs YOUTUBE_API_KEY.)

Writes docs/results/pipeline.json. Numbers depend on the machine; the report
records CPU, Python version and date next to them.
"""

import argparse
import json
import os
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.demo import demo_rows  # noqa: E402
from src.inference import RuleModel  # noqa: E402
from src.preprocessing import deduplicate  # noqa: E402
from src.topics import group_topics  # noqa: E402
from src.jobs import analyse  # noqa: E402


def scale_set(n: int, seed: int = 7) -> list[dict]:
    """Synthetic comments made by joining two fixture comments, so texts stay varied.

    Plain copies of the fixtures would all be removed as duplicates and the
    'large' run would quietly measure 312 comments.
    """
    pool = [r["comment_text"] for r in demo_rows("channel", 10_000)[1] + demo_rows("video", 100)[1]]
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        a, b = rng.sample(pool, 2)
        rows.append(
            {
                "comment_id": f"scale-{i}",
                "video_id": f"scale-video-{i % 25}",
                "comment_text": f"{a} {b}",
                "author_hash": f"scale-viewer-{rng.randrange(n // 3 + 1)}",
                "likes": rng.choice([0, 0, 0, 1, 2, 5]),
                "replies": 0,
                "published_at": f"2026-{rng.randint(8, 11):02d}-{rng.randint(1, 28):02d}T10:00:00Z",
            }
        )
    return rows


def time_stages(rows: list[dict], runs: int) -> dict:
    model = RuleModel()
    analyse(rows, model)  # warm-up: imports, regex compile, sklearn
    totals, dedup_t, predict_t, topic_t = [], [], [], []
    for _ in range(runs):
        t0 = time.perf_counter()
        unique = deduplicate(rows)
        t1 = time.perf_counter()
        preds = [
            {**r, **p} for r, p in zip(unique, model.predict([r["comment_text"] for r in unique]))
        ]
        t2 = time.perf_counter()
        group_topics(preds)
        t3 = time.perf_counter()
        start = time.perf_counter()
        analyse(rows, model)
        totals.append(time.perf_counter() - start)
        dedup_t.append(t1 - t0)
        predict_t.append(t2 - t1)
        topic_t.append(t3 - t2)
    median = statistics.median(totals)
    return {
        "input_comments": len(rows),
        "after_dedup": len(deduplicate(rows)),
        "runs": runs,
        "analyse_median_s": round(median, 4),
        "comments_per_second": round(len(rows) / median, 1),
        "stage_median_s": {
            "dedup": round(statistics.median(dedup_t), 4),
            "rules": round(statistics.median(predict_t), 4),
            "topics_and_ranking": round(statistics.median(topic_t), 4),
        },
    }


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    k = (len(ordered) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def job_latency(kind: str, jobs: int, body: dict, port: int = 8765) -> dict:
    """Run a real uvicorn server with caching off and time whole jobs."""
    env = {
        **os.environ,
        "CACHE_SECONDS": "0",
        "SUBMIT_LIMIT_PER_MINUTE": "100000",
        "RATE_LIMIT_PER_MINUTE": "100000",
        "LOG_LEVEL": "WARNING",
    }
    with tempfile.TemporaryDirectory() as tmp:
        env["DATABASE_URL"] = f"sqlite:///{tmp}/bench.db"
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "apps.api.main:app",
                "--port",
                str(port),
                "--log-level",
                "warning",
            ],
            env=env,
            cwd=Path(__file__).resolve().parents[1],
        )
        try:
            base = f"http://127.0.0.1:{port}"
            for _ in range(100):
                try:
                    httpx.get(base + "/health", timeout=1)
                    break
                except httpx.HTTPError:
                    time.sleep(0.1)
            client_s, server_s, counts = [], [], []
            with httpx.Client(base_url=base, timeout=60) as client:
                for _ in range(jobs + 2):
                    began = time.perf_counter()
                    job = client.post(f"/v1/analyze/{kind}", json=body).json()
                    while job["status"] not in {"complete", "failed"}:
                        time.sleep(0.01)
                        job = client.get(f"/v1/jobs/{job['id']}", params={"limit": 1}).json()
                    assert job["status"] == "complete", job
                    client_s.append(time.perf_counter() - began)
                    server_s.append(job["result"]["completed_at"] - job["created_at"])
                    counts.append(job["result"]["analysed_count"])
            # The first two jobs pay for model warm-up and SQLite page cache; drop them.
            client_s, server_s = client_s[2:], server_s[2:]
        finally:
            server.terminate()
            server.wait(10)
    return {
        "kind": kind,
        "body": body,
        "jobs": len(client_s),
        "comments_per_job": counts[-1],
        "server_p50_ms": round(percentile(server_s, 0.5) * 1000, 1),
        "server_p95_ms": round(percentile(server_s, 0.95) * 1000, 1),
        "client_p50_ms": round(percentile(client_s, 0.5) * 1000, 1),
        "client_p95_ms": round(percentile(client_s, 0.95) * 1000, 1),
        "comments_per_second_p50": round(counts[-1] / percentile(server_s, 0.5), 1),
    }


def cpu_name() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=int, default=30)
    parser.add_argument("--video-id", help="Also time one live job (needs YOUTUBE_API_KEY).")
    parser.add_argument("--out", default="docs/results/pipeline.json")
    args = parser.parse_args()

    report: dict = {
        "date": time.strftime("%Y-%m-%d %H:%M %z"),
        "python": platform.python_version(),
        "cpu": cpu_name(),
        "cpu_count": os.cpu_count(),
        "model": "rules (default)",
        "in_process": [],
        "per_job": [],
    }
    sets = [
        ("fixture: classroom video", demo_rows("video", 100)[1], 20),
        ("fixture: 4 channels", demo_rows("channel", 10_000)[1], 10),
        ("synthetic scale 1,000", scale_set(1_000), 5),
        ("synthetic scale 5,000", scale_set(5_000), 3),
    ]
    for name, rows, runs in sets:
        result = {"set": name, **time_stages(rows, runs)}
        print(json.dumps(result))
        report["in_process"].append(result)
    for kind, body in [
        ("video", {"demo": True}),
        ("channel", {"demo": True, "max_comments": 1000}),
    ]:
        result = job_latency(kind, args.jobs, body)
        print(json.dumps(result))
        report["per_job"].append(result)
    if args.video_id:
        if not os.getenv("YOUTUBE_API_KEY"):
            sys.exit("--video-id needs YOUTUBE_API_KEY in the environment or .env")
        live = job_latency(
            "video", 1, {"video_id": args.video_id, "demo": False, "max_comments": 500}
        )
        live["note"] = "one live job; includes YouTube API time"
        report["per_job"].append(live)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("wrote", args.out)
