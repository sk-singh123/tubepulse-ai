import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from src.labelling import import_reviewed, read_sheet, sample_for_review, write_sheet

FIXTURE = json.loads(Path("data/fixtures/training.json").read_text(encoding="utf-8"))


def test_sample_spreads_over_channels_and_marks_the_heldout_one():
    heldout = FIXTURE[0]["channel_id"]
    picked = sample_for_review(FIXTURE, per_channel=20, heldout={heldout})
    per_channel = Counter(r["channel_id"] for r in picked)
    assert set(per_channel.values()) == {20} and len(per_channel) == 4
    assert {r["channel_id"] for r in picked if r["heldout_channel"] == "yes"} == {heldout}
    # More than one video per channel, not 20 comments from the first video.
    assert all(
        len({r["video_id"] for r in picked if r["channel_id"] == c}) > 1 for c in per_channel
    )


def test_prelabel_without_llm_fills_suggestions_but_leaves_rows_unreviewed(tmp_path):
    sheet = tmp_path / "review.csv"
    write_sheet(sample_for_review(FIXTURE, 5, set()), sheet)
    env = {"LLM_PROVIDER": "none", "PATH": "/usr/bin:/bin"}
    out = subprocess.run(
        [sys.executable, "scripts/prelabel.py", "--sheet", str(sheet)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert "'rule_rows': 20" in out.stdout
    rows = read_sheet(sheet)
    assert all(r["suggestion_source"] == "rules" and r["suggested_sentiment"] for r in rows)
    assert all(r["reviewed"] == "" for r in rows)
    accepted, summary = import_reviewed(rows, "sk")
    assert accepted == [] and summary["not_reviewed"] == 20


def test_import_keeps_only_reviewed_valid_rows_and_counts_corrections(tmp_path):
    base = {"channel_id": "c", "video_id": "v", "comment_text": "Bhai RAG pe video banao"}
    rows = [
        {
            **base,
            "comment_id": "1",
            "suggested_sentiment": "neutral",
            "suggested_intents": "next_video_request",
            "sentiment": "positive",
            "intent_labels": "next_video_request, praise",
            "reviewed": "yes",
        },
        {
            **base,
            "comment_id": "2",
            "suggested_sentiment": "neutral",
            "suggested_intents": "question",
            "sentiment": "neutral",
            "intent_labels": "question",
            "reviewed": "Y",
        },
        {
            **base,
            "comment_id": "3",
            "sentiment": "angry",
            "intent_labels": "question",
            "reviewed": "yes",
        },
        {
            **base,
            "comment_id": "4",
            "sentiment": "neutral",
            "intent_labels": "question",
            "reviewed": "",
        },
    ]
    accepted, summary = import_reviewed(rows, "sk")
    assert [r["comment_id"] for r in accepted] == ["1", "2"]
    assert all(r["annotation_status"] == "human_reviewed" for r in accepted)
    assert summary["sentiment_changed_by_reviewer"] == 1
    assert summary["intents_changed_by_reviewer"] == 1
    assert len(summary["invalid"]) == 1 and "row 4" in summary["invalid"][0]
    assert summary["not_reviewed"] == 1


def test_sheet_round_trips_hindi_text(tmp_path):
    path = tmp_path / "s.csv"
    write_sheet([{"comment_id": "x", "comment_text": "बहुत अच्छा, धन्यवाद"}], path)
    with path.open(encoding="utf-8-sig") as f:
        assert next(csv.DictReader(f))["comment_text"] == "बहुत अच्छा, धन्यवाद"
