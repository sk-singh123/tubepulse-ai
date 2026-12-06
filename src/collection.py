"""Official API collection. No YouTube page scraping or author names are stored."""

from __future__ import annotations
import hashlib
import random
import re
import time
from urllib.parse import urlparse, parse_qs
from typing import Any, Callable
import httpx


class CollectionError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def parse_source(value: str, kind: str = "video") -> str:
    if kind == "video" and re.fullmatch(r"[\w-]{11}", value, re.ASCII):
        return value
    if kind == "channel" and re.fullmatch(r"UC[\w-]{22}", value, re.ASCII):
        return value
    u = urlparse(value)
    if (
        u.scheme not in ("https", "http")
        or u.hostname not in {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
        or u.username
        or u.port
    ):
        raise ValueError("Enter a valid YouTube video or channel URL.")
    parts = u.path.strip("/").split("/")
    if kind == "video":
        vid = (
            parts[0]
            if u.hostname == "youtu.be"
            else (
                parse_qs(u.query).get("v", [""])[0]
                if u.path == "/watch"
                else parts[1]
                if len(parts) == 2 and parts[0] in {"shorts", "embed", "live"}
                else ""
            )
        )
        if re.fullmatch(r"[\w-]{11}", vid, re.ASCII):
            return vid
    elif len(parts) >= 1:
        if parts[0].startswith("@") and re.fullmatch(r"@[\w.\-\u0900-\u097f]+", parts[0]):
            return parts[0]
        if (
            len(parts) == 2
            and parts[0] == "channel"
            and re.fullmatch(r"UC[\w-]{22}", parts[1], re.ASCII)
        ):
            return parts[1]
    raise ValueError("Use a video URL, /channel/ ID, or /@handle channel URL.")


MESSAGES = {
    "commentsDisabled": "Comments are disabled for this video, so there is nothing available to analyse.",
    "quotaExceeded": "Your YouTube API quota has been used up. Try again after your quota resets.",
    "videoNotFound": "This video is unavailable. It may have been deleted or made private.",
    "keyInvalid": "The YouTube API key was not accepted. Check the key in your backend .env file.",
    "accessNotConfigured": "Enable YouTube Data API v3 for the Google Cloud project that owns your key.",
}


def sanitize_raw(value: Any, salt: str) -> Any:
    if isinstance(value, list):
        return [sanitize_raw(v, salt) for v in value]
    if not isinstance(value, dict):
        return value
    out = {}
    for k, v in value.items():
        if k in {"authorDisplayName", "authorProfileImageUrl", "authorChannelUrl"}:
            continue
        if k == "authorChannelId":
            out["author_hash"] = hashlib.sha256(
                (salt + str(v.get("value", ""))).encode()
            ).hexdigest()
        else:
            out[k] = sanitize_raw(v, salt)
    return out


class YouTubeCollector:
    def __init__(
        self,
        key: str,
        salt: str,
        store: Any,
        client: httpx.Client | None = None,
        sleep: Callable = time.sleep,
    ):
        if not key:
            raise CollectionError(
                "missing_key",
                "Add a YouTube API key to the backend .env file, or choose demo mode.",
            )
        if len(salt) < 16:
            raise CollectionError(
                "missing_salt",
                "Set AUTHOR_SALT to a random secret of at least 16 characters before live collection.",
            )
        self.key, self.salt, self.store = key, salt, store
        self.client = client or httpx.Client(timeout=25)
        self.sleep = sleep
        self.quota = 0

    def close(self) -> None:
        self.client.close()

    def request(self, endpoint: str, params: dict) -> dict:
        cache_key = (
            "api:"
            + hashlib.sha256(
                str(
                    (
                        endpoint,
                        sorted(params.items()),
                        hashlib.sha256(self.salt.encode()).hexdigest(),
                    )
                ).encode()
            ).hexdigest()
        )
        cached = self.store.cache_get(cache_key, 120)
        if cached is not None:
            return cached
        for attempt in range(4):
            self.quota += 1
            self.store.increment_quota()
            try:
                response = self.client.get(
                    "https://www.googleapis.com/youtube/v3/" + endpoint,
                    params={**params, "key": self.key},
                )
            except httpx.TransportError:
                if attempt == 3:
                    raise CollectionError(
                        "network",
                        "YouTube could not be reached. Your collected pages are saved; retry to resume.",
                    ) from None
                self.sleep(2**attempt + random.random())
                continue
            if response.status_code in (429, 500, 502, 503, 504):
                if attempt < 3:
                    self.sleep(2**attempt + random.random())
                    continue
            data = response.json()
            if response.is_error:
                reason = data.get("error", {}).get("errors", [{}])[0].get("reason", "api_error")
                raise CollectionError(
                    reason,
                    MESSAGES.get(
                        reason,
                        "YouTube could not complete the request. Check API permissions and try again.",
                    ),
                )
            safe = sanitize_raw(data, self.salt)
            self.store.cache_put(cache_key, safe)
            return safe
        raise CollectionError("network", "YouTube is temporarily unavailable.")

    def video(self, video_id: str) -> dict:
        items = self.request(
            "videos", {"part": "snippet,statistics,contentDetails", "id": video_id}
        ).get("items", [])
        if not items:
            raise CollectionError("videoNotFound", MESSAGES["videoNotFound"])
        item = items[0]
        duration = item.get("contentDetails", {}).get("duration", "")
        return {
            "video_id": video_id,
            **item.get("snippet", {}),
            "statistics": item.get("statistics", {}),
            "duration": duration,
            "content_type": "unknown (duration alone cannot identify Shorts)",
        }

    def channel(self, source: str, max_videos: int = 10) -> tuple[dict, list[str]]:
        params = {
            "part": "snippet,contentDetails",
            "forHandle" if source.startswith("@") else "id": source,
        }
        items = self.request("channels", params).get("items", [])
        if not items:
            raise CollectionError(
                "channelNotFound", "That channel could not be found. Check its URL."
            )
        c = items[0]
        playlist = c["contentDetails"]["relatedPlaylists"]["uploads"]
        ids: list[str] = []
        token = ""
        while len(ids) < max_videos:
            page = self.request(
                "playlistItems",
                {
                    "part": "contentDetails",
                    "playlistId": playlist,
                    "maxResults": min(50, max_videos - len(ids)),
                    **({"pageToken": token} if token else {}),
                },
            )
            ids.extend(i["contentDetails"]["videoId"] for i in page.get("items", []))
            token = page.get("nextPageToken", "")
            if not token:
                break
        return {"channel_id": c["id"], "title": c["snippet"]["title"]}, ids

    def comments(
        self,
        video_id: str,
        channel_id: str,
        limit: int,
        progress: Callable[[list[dict]], None],
        incremental: bool = False,
    ) -> list[dict]:
        scope = f"comments:{video_id}"
        state = self.store.cache_get(scope, 86400 * 30) or {}
        # Completed collections restart from newest to discover additions and edits.
        token = state.get("token", "") if not state.get("complete", False) else ""
        rows = self.store.comments(video_id)[:limit]
        seen = {r["comment_id"] for r in rows}
        fetched = 0
        while fetched < limit:
            page = self.request(
                "commentThreads",
                {
                    "part": "snippet",
                    "videoId": video_id,
                    "maxResults": 100,
                    "order": "time",
                    "textFormat": "plainText",
                    **({"pageToken": token} if token else {}),
                },
            )
            batch = []
            for thread in page.get("items", []):
                top = thread["snippet"]["topLevelComment"]
                batch.append(
                    self.row(top, video_id, channel_id, thread["snippet"].get("totalReplyCount", 0))
                )
                rt = ""
                if thread["snippet"].get("totalReplyCount", 0):
                    while fetched + len(batch) < limit:
                        replies = self.request(
                            "comments",
                            {
                                "part": "snippet",
                                "parentId": top["id"],
                                "maxResults": 100,
                                "textFormat": "plainText",
                                **({"pageToken": rt} if rt else {}),
                            },
                        )
                        batch.extend(
                            self.row(r, video_id, channel_id) for r in replies.get("items", [])
                        )
                        rt = replies.get("nextPageToken", "")
                        if not rt:
                            break
                if fetched + len(batch) >= limit:
                    break
            batch = batch[: max(0, limit - fetched)]
            fetched += len(batch)
            self.store.save_comments(batch)
            new = [r for r in batch if r["comment_id"] not in seen]
            seen.update(r["comment_id"] for r in batch)
            # Read persisted updates, ensuring edits replace previous comment text.
            rows = self.store.comments(video_id)[:limit]
            progress(rows)
            token = page.get("nextPageToken", "")
            complete = not token or fetched >= limit
            self.store.cache_put(scope, {"token": token, "complete": complete})
            if complete or (incremental and not new):
                break
        return rows

    @staticmethod
    def row(item: dict, video_id: str, channel_id: str, replies: int = 0) -> dict:
        s = item["snippet"]
        return {
            "comment_id": item["id"],
            "video_id": video_id,
            "channel_id": channel_id,
            "comment_text": s.get("textOriginal", s.get("textDisplay", "")),
            "author_hash": s.get("author_hash", ""),
            "likes": s.get("likeCount", 0),
            "replies": replies,
            "published_at": s.get("publishedAt", ""),
            "updated_at": s.get("updatedAt", ""),
            "parent_id": s.get("parentId"),
            "provenance": "youtube_api",
        }
