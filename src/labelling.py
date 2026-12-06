"""Review-sheet workflow: export -> suggest labels -> human review -> import.

Suggested labels (LLM or rules) only ever land in suggested_* columns and in the
pre-filled answer columns. A row becomes ground truth only when the reviewer
sets reviewed=yes. Nothing here trains on suggestions.
"""

from __future__ import annotations
import csv
import random
from collections import defaultdict
from pathlib import Path
from src.config import INTENTS, SENTIMENTS
from src.preprocessing import deduplicate

COLUMNS = [
    "comment_id",
    "channel_id",
    "video_id",
    "heldout_channel",
    "detected_language",
    "comment_text",
    "suggested_sentiment",
    "suggested_intents",
    "suggested_topic",
    "suggestion_source",
    "sentiment",
    "intent_labels",
    "requested_topic",
    "reviewed",
    "note",
]
YES = {"yes", "y", "1", "true"}


def sample_for_review(
    rows: list[dict], per_channel: int, heldout: set[str], seed: int = 42
) -> list[dict]:
    """Even spread across channels, then across videos inside each channel."""
    rng = random.Random(seed)
    by_channel: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for r in deduplicate([r for r in rows if len(r["comment_text"].strip()) >= 2]):
        by_channel[r["channel_id"]][r["video_id"]].append(r)
    picked = []
    for channel in sorted(by_channel):
        videos = [rng.sample(v, len(v)) for _, v in sorted(by_channel[channel].items())]
        taken: list[dict] = []
        while len(taken) < per_channel and any(videos):
            for v in videos:
                if v and len(taken) < per_channel:
                    taken.append(v.pop())
        for r in taken:
            picked.append({**r, "heldout_channel": "yes" if channel in heldout else ""})
    return picked


def write_sheet(rows: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({c: r.get(c, "") for c in COLUMNS})


def read_sheet(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def parse_intents(value: str) -> list[str]:
    return sorted({v.strip() for v in value.replace(";", ",").split(",") if v.strip()})


def import_reviewed(sheet: list[dict], reviewer: str) -> tuple[list[dict], dict]:
    """Keep only rows marked reviewed with valid labels. Also measure how often the
    reviewer changed the suggestion, which says how far the LLM can be trusted."""
    accepted, problems = [], []
    changed_sentiment = changed_intents = compared = 0
    for line, r in enumerate(sheet, start=2):
        if r.get("reviewed", "").strip().lower() not in YES:
            continue
        sentiment = r.get("sentiment", "").strip().lower()
        intents = parse_intents(r.get("intent_labels", ""))
        if sentiment not in SENTIMENTS or not intents or not set(intents) <= set(INTENTS):
            problems.append(f"row {line} ({r.get('comment_id')}): check sentiment/intent spelling")
            continue
        if r.get("suggested_sentiment"):
            compared += 1
            changed_sentiment += sentiment != r["suggested_sentiment"].strip().lower()
            changed_intents += intents != parse_intents(r.get("suggested_intents", ""))
        accepted.append(
            {
                "comment_id": r["comment_id"],
                "channel_id": r["channel_id"],
                "video_id": r["video_id"],
                "comment_text": r["comment_text"],
                "detected_language": r.get("detected_language") or "Unknown",
                "sentiment": sentiment,
                "intent_labels": intents,
                "requested_topic": r.get("requested_topic", "").strip() or None,
                "annotator": reviewer,
                "annotation_status": "human_reviewed",
                "label_suggestion_source": r.get("suggestion_source", ""),
                "heldout_channel": r.get("heldout_channel", "") == "yes",
                "provenance": "youtube_api",
            }
        )
    summary = {
        "rows_in_sheet": len(sheet),
        "accepted": len(accepted),
        "not_reviewed": sum(1 for r in sheet if r.get("reviewed", "").strip().lower() not in YES),
        "invalid": problems,
        "suggestions_compared": compared,
        "sentiment_changed_by_reviewer": changed_sentiment,
        "intents_changed_by_reviewer": changed_intents,
    }
    return accepted, summary
