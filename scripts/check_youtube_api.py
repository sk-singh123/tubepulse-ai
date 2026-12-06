"""Weekly live check: does YouTube still return the fields the collector reads?

Costs about 3 quota units. Uses a throwaway in-memory database and a random salt.
"""

import os
import secrets
import sys
from src.collection import YouTubeCollector, CollectionError
from src.database import Store

# "Me at the zoo": old, public, comments on. Override with CHECK_VIDEO_ID.
VIDEO_ID = os.getenv("CHECK_VIDEO_ID", "jNQXAC9IVRw")

if __name__ == "__main__":
    store = Store("sqlite://")
    collector = YouTubeCollector(os.environ["YOUTUBE_API_KEY"], secrets.token_hex(16), store)
    try:
        info = collector.video(VIDEO_ID)
        rows = collector.comments(VIDEO_ID, info.get("channelId", ""), 20, lambda _: None)
    except CollectionError as exc:
        sys.exit(f"YouTube check failed ({exc.code}): {exc}")
    finally:
        collector.close()
    missing = [
        field
        for field in ("comment_id", "comment_text", "author_hash", "published_at")
        if not rows or not rows[0].get(field)
    ]
    if missing:
        sys.exit(f"Comment rows are missing {missing}; the API response shape may have changed.")
    print(f"ok: {info.get('title')!r}, {len(rows)} comments, quota units used {collector.quota}")
