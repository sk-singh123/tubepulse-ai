"""Statistics on the October real comments (rule-analyser labels), or any rule-output file.

Usage: python scripts/quant_report.py [--input data/raw/real_oct2026_rule_outputs.json]

The labels are the rule analyser's, not human-reviewed, so these are statistics of
what the rules matched. Writes docs/results/stats_october.json (aggregates only).
"""

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.stats import chi_square, holm, shares, topic_stability, weekly_trend  # noqa: E402

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/raw/real_oct2026_rule_outputs.json")
    p.add_argument("--min-comments", type=int, default=50)
    p.add_argument("--boot", type=int, default=200)
    p.add_argument("--out", default="docs/results/stats_october.json")
    a = p.parse_args()
    rows = json.loads(Path(a.input).read_text(encoding="utf-8"))
    by_video: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_video[r["video_title"][:40] or r["video_id"]].append(r)
    videos = {k: v for k, v in by_video.items() if len(v) >= a.min_comments}
    tests = {
        "questions": chi_square(videos, lambda r: "question" in r["intent_labels"]),
        "next_video_requests": chi_square(
            videos, lambda r: "next_video_request" in r["intent_labels"]
        ),
        "hinglish": chi_square(videos, lambda r: r["detected_language"] == "Hinglish"),
    }
    adjusted = holm({k: t["p_value"] for k, t in tests.items() if t["p_value"] is not None})
    for k, t in tests.items():
        t["p_holm"] = adjusted.get(k)
    biggest = max(videos, key=lambda k: len(videos[k]))
    began = time.perf_counter()
    stability = topic_stability(videos[biggest], n_boot=a.boot)
    stability["seconds"] = round(time.perf_counter() - began, 1)
    report = {
        "date": time.strftime("%Y-%m-%d"),
        "input": a.input,
        "labels": "rule analyser output, not human-reviewed",
        "comments": len(rows),
        "overall_shares": shares(rows),
        "per_video_shares": {k: shares(v) for k, v in videos.items()},
        "chi_square_across_videos": tests,
        "topic_stability_video": biggest,
        "topic_stability": stability,
        "trend_requests": {
            k: weekly_trend(v, lambda r: "next_video_request" in r["intent_labels"])
            for k, v in videos.items()
        },
        "trend_positive": {
            k: weekly_trend(v, lambda r: r["sentiment"] == "positive") for k, v in videos.items()
        },
    }
    Path(a.out).write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(
        json.dumps({k: report[k] for k in ("overall_shares", "chi_square_across_videos")}, indent=1)
    )
    print(
        "stability:",
        {k: stability[k] for k in ("mean_overlap_with_original_top_k", "overlap_ci95", "seconds")},
    )
    for name in ("trend_requests", "trend_positive"):
        print(
            name,
            {
                k[:20]: (v["weeks_used"], v["tau"], v["p_value"] and round(v["p_value"], 4))
                for k, v in report[name].items()
            },
        )
