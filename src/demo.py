"""Bundled synthetic comments, used when no YouTube key is set or demo is requested."""

import json
from functools import lru_cache
from src.config import ROOT

LABEL_FIELDS = {"sentiment", "intent_labels", "requested_topic", "annotation_status", "annotator"}


@lru_cache(maxsize=2)
def load_fixture(name: str) -> tuple[dict, ...]:
    rows = json.loads((ROOT / "data/fixtures" / name).read_text(encoding="utf-8"))
    return tuple(rows)


def demo_rows(kind: str, limit: int) -> tuple[dict, list[dict]]:
    """Return (metadata, rows) for a demo job.

    Video demos use the 24-comment classroom fixture. Channel demos use the
    288-comment training fixture (4 synthetic channels, 32 videos) so the
    channel view has more than one video to compare. Fixture labels are
    stripped so the analyser has to predict them like it would on live data.
    """
    if kind == "channel":
        rows = []
        for i, r in enumerate(load_fixture("training.json")):
            row = {k: v for k, v in r.items() if k not in LABEL_FIELDS}
            # Training rows carry no author or engagement fields; give each a
            # stable synthetic viewer so unique-viewer counts are not all zero.
            row.setdefault("author_hash", f"synthetic-viewer-{i % 97}")
            row.setdefault("likes", 0)
            row.setdefault("replies", 0)
            rows.append(row)
        metadata = {
            "title": "Synthetic channel demo (4 channels, 32 videos)",
            "channel_id": "demo-channel",
        }
    else:
        rows = [
            {k: v for k, v in r.items() if k not in LABEL_FIELDS}
            for r in load_fixture("comments.json")
        ]
        metadata = {"title": "Synthetic classroom demo", "channel_id": "demo-channel"}
    return metadata, rows[:limit]
