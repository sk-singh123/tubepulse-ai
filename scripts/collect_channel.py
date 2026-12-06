import argparse
import json
from pathlib import Path
from src.collection import YouTubeCollector, parse_source
from src.database import Store
from src.config import setting

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--channel-url", required=True)
    p.add_argument("--max-videos", type=int, default=10)
    p.add_argument("--max-comments", type=int, default=500)
    p.add_argument("--incremental", action="store_true")
    a = p.parse_args()
    store = Store(setting("DATABASE_URL", "sqlite:///data/tubepulse.db"))
    collector = YouTubeCollector(setting("YOUTUBE_API_KEY"), setting("AUTHOR_SALT"), store)
    try:
        channel, ids = collector.channel(parse_source(a.channel_url, "channel"), a.max_videos)
        rows = []
        for vid in ids:
            rows.extend(
                collector.comments(
                    vid,
                    channel["channel_id"],
                    a.max_comments,
                    lambda rs: print(f"Saved {len(rs)} comments"),
                    a.incremental,
                )
            )
        Path("data/raw").mkdir(exist_ok=True)
        Path("data/raw/comments.json").write_text(
            json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    finally:
        collector.close()
