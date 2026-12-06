"""Gold set for audience summaries: build a review sheet, then score against it.

Usage:
  python scripts/summary_gold.py build [--db sqlite:///data/tubepulse.db] [--min-comments 20]
  (review data/labels/summary_gold.csv: fill gold_next_video, set reviewed=yes)
  python scripts/summary_gold.py eval

The sheet holds one row per analysed video. 'eval' reports how often summaries pass
the number check, how often the suggested next video matches the one you chose,
and the token/cost/latency totals of the LLM calls.
"""

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import DATA, setting  # noqa: E402
from src.database import Store  # noqa: E402
from src.summary import audience_summary  # noqa: E402

SHEET = Path("data/labels/summary_gold.csv")
FIELDS = [
    "result_source",
    "title",
    "comments",
    "summary_source",
    "faithful",
    "numbers_checked",
    "headline",
    "suggested_next_video",
    "top_requests",
    "gold_next_video",
    "gold_notes",
    "reviewed",
    "input_tokens",
    "output_tokens",
    "cost_usd",
    "latency_ms",
]


def build(db: str, min_comments: int) -> None:
    store = Store(db)
    rows = []
    seen = set()
    for result in store.list("result"):
        # Re-runs of the same video leave several saved results; keep the newest.
        key = (
            result.get("metadata", {}).get("title"),
            result["analysed_count"],
            result.get("demo"),
        )
        if key in seen or result["analysed_count"] < min_comments:
            continue
        seen.add(key)
        out = audience_summary(result)
        s = out["summary"]
        rows.append(
            {
                "result_source": "demo" if result.get("demo") else "live",
                "title": result.get("metadata", {}).get("title", "")[:90],
                "comments": result["analysed_count"],
                "summary_source": out["source"],
                "faithful": out["faithfulness"]["faithful"],
                "numbers_checked": out["faithfulness"]["numbers_checked"],
                "headline": s["headline"],
                "suggested_next_video": s["next_video"]["idea"],
                "top_requests": "; ".join(
                    f"{t['topic']} ({t['comments']})" for t in s["top_requests"]
                ),
                "gold_next_video": "",
                "gold_notes": "",
                "reviewed": "",
                **{
                    k: out.get(k, "")
                    for k in ("input_tokens", "output_tokens", "cost_usd", "latency_ms")
                },
            }
        )
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    with SHEET.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} videos to {SHEET}; fill gold_next_video and set reviewed=yes")


def evaluate() -> dict:
    with SHEET.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    reviewed = [r for r in rows if r["reviewed"].strip().lower() in {"yes", "y"}]

    def same(a: str, b: str) -> bool:
        a, b = a.strip().lower(), b.strip().lower()
        return bool(a and b) and (a in b or b in a)

    llm = [r for r in rows if r["summary_source"] == "llm"]
    report = {
        "videos_in_sheet": len(rows),
        "faithful_share": round(sum(r["faithful"] == "True" for r in rows) / max(1, len(rows)), 3),
        "reviewed": len(reviewed),
        "next_video_matches_gold": sum(
            same(r["suggested_next_video"], r["gold_next_video"]) for r in reviewed
        ),
        "llm_summaries": len(llm),
        "llm_tokens_in": sum(int(r["input_tokens"] or 0) for r in llm),
        "llm_tokens_out": sum(int(r["output_tokens"] or 0) for r in llm),
        "llm_cost_usd": round(sum(float(r["cost_usd"] or 0) for r in llm), 6),
        "llm_latency_ms_median": statistics.median([float(r["latency_ms"]) for r in llm])
        if llm
        else None,
    }
    print(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["build", "eval"])
    p.add_argument(
        "--db", default=setting("DATABASE_URL", "sqlite:///" + str(DATA / "tubepulse.db"))
    )
    p.add_argument("--min-comments", type=int, default=20)
    a = p.parse_args()
    build(a.db, a.min_comments) if a.command == "build" else evaluate()
