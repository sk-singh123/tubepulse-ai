"""Export ~500 comments to a review sheet (data/labels/review.csv).

Usage:
  python scripts/build_labelling_set.py                    # collect live, needs YOUTUBE_API_KEY
  python scripts/build_labelling_set.py --from-json FILE    # reuse comments you already have
"""

import argparse
import json
import sys
from pathlib import Path
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.collection import CollectionError, YouTubeCollector  # noqa: E402
from src.config import DATA, setting  # noqa: E402
from src.database import Store  # noqa: E402
from src.labelling import sample_for_review, write_sheet  # noqa: E402
from src.preprocessing import language  # noqa: E402


def collect(config: dict) -> tuple[list[dict], set[str]]:
    store = Store(setting("DATABASE_URL", "sqlite:///" + str(DATA / "tubepulse.db")))
    collector = YouTubeCollector(setting("YOUTUBE_API_KEY"), setting("AUTHOR_SALT"), store)
    rows, heldout = [], set()
    try:
        for ch in config["channels"]:
            meta, video_ids = collector.channel(ch["handle"], config["videos_per_channel"])
            if ch.get("heldout"):
                heldout.add(meta["channel_id"])
            for vid in video_ids:
                try:
                    got = collector.comments(
                        vid, meta["channel_id"], config["comments_per_video"], lambda _: None
                    )
                except CollectionError as exc:
                    print(f"skipped {vid} on {ch['handle']}: {exc}")
                    continue
                rows += got
            print(f"{ch['handle']}: {len(video_ids)} videos, {len(rows)} comments so far")
    finally:
        print(f"quota units used: {collector.quota}")
        collector.close()
    return rows, heldout


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--config", default="configs/labelling_channels.yaml")
    p.add_argument("--from-json", help="Existing comments (list of dicts) instead of collecting")
    p.add_argument("--heldout-channel", action="append", default=[])
    p.add_argument("--out", default="data/labels/review.csv")
    a = p.parse_args()
    config = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    if a.from_json:
        rows = json.loads(Path(a.from_json).read_text(encoding="utf-8"))
        heldout = set(a.heldout_channel)
    else:
        if not setting("YOUTUBE_API_KEY"):
            sys.exit("Set YOUTUBE_API_KEY in .env, or pass --from-json with comments you have.")
        rows, heldout = collect(config)
    for r in rows:
        r.setdefault("channel_id", r.get("channel_id") or "unknown")
        r["detected_language"] = r.get("detected_language") or language(r["comment_text"])
        r.pop("author_hash", None)
    picked = sample_for_review(rows, config["sample_per_channel"], heldout, config["seed"])
    write_sheet(picked, Path(a.out))
    channels = len({r["channel_id"] for r in picked})
    videos = len({r["video_id"] for r in picked})
    print(f"wrote {len(picked)} comments from {channels} channels / {videos} videos to {a.out}")
    print("next: python scripts/prelabel.py, then review the sheet yourself")
