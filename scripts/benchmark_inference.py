import json
import platform
import statistics
import time
from pathlib import Path
from src.jobs import analyse
from src.inference import get_model
from src.gpu import gpu_info

if __name__ == "__main__":
    rows = json.loads(Path("data/fixtures/comments.json").read_text(encoding="utf-8"))
    model = get_model()
    analyse(rows, model)
    times = []
    for _ in range(10):
        start = time.perf_counter()
        result = analyse(rows, model)
        times.append(time.perf_counter() - start)
    report = {
        "hardware": gpu_info(),
        "cpu": platform.processor(),
        "model": model.name,
        "dataset": "bundled synthetic fixtures",
        "comments": len(rows),
        "precision": "not applicable to rules",
        "batch_size": 64,
        "runs": len(times),
        "median_seconds": statistics.median(times),
        "max_seconds": max(times),
        "comments_per_second": len(rows) / statistics.median(times),
    }
    Path("docs/benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    Path("docs/PERFORMANCE_BENCHMARKS.md").write_text(
        "# Measured local performance\n\nSynthetic fixture benchmark; these numbers do not measure live YouTube latency or transformer accuracy. Includes deduplication, rule prediction, lexical clustering and ranking.\n\n```json\n"
        + json.dumps(report, indent=2)
        + "\n```\n\n50,000-comment dashboard load, live API latency, transformer throughput and production Redis remain unverified. No speed target is claimed as guaranteed.\n",
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2))
