from __future__ import annotations
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import threading
import time
import uuid
import logging
from src.config import ROOT, setting
from src.collection import YouTubeCollector, CollectionError
from src.preprocessing import deduplicate
from src.inference import get_model
from src.topics import group_topics

logger = logging.getLogger("tubepulse.jobs")


def analyse(rows: list[dict], model=None) -> dict:
    model = model or get_model()
    unique = deduplicate(rows)
    predictions: list[dict] = []
    for start in range(0, len(unique), 64):
        batch = unique[start : start + 64]
        predictions.extend(
            {**r, **p} for r, p in zip(batch, model.predict([r["comment_text"] for r in batch]))
        )
    public = [{k: v for k, v in r.items() if k != "author_hash"} for r in predictions]
    return {
        "collected_count": len(rows),
        "analysed_count": len(predictions),
        "duplicates_removed": len(rows) - len(predictions),
        "model": model.name,
        "topic_method": setting("TOPIC_BACKEND", "lexical"),
        "sentiment": dict(Counter(r["sentiment"] for r in predictions)),
        "languages": dict(Counter(r["detected_language"] for r in predictions)),
        "intents": dict(Counter(i for r in predictions for i in r["intent_labels"])),
        "recommendations": group_topics(predictions),
        "comments": public,
        "notice": "Commenters do not represent every viewer. Language rules and topic names can be wrong. Small and partial samples can change; recommendations do not guarantee views.",
    }


class JobManager:
    def __init__(self, store):
        self.store = store
        self.pool = ThreadPoolExecutor(max_workers=int(setting("MAX_WORKERS", "2")))
        self.lock = threading.Lock()
        self.active: dict[str, str] = {}
        self.model = get_model()
        self.model.predict(["Model warm-up"])
        for job in store.list("job"):
            if job["status"] in {"queued", "running"}:
                job.update(
                    status="interrupted",
                    error="The backend restarted. Submit the same URL to resume saved collection.",
                )
                store.put("job:" + job["id"], "job", job["source"], job)

    def submit(self, kind: str, source: str, demo: bool, limit: int, max_videos: int) -> dict:
        key = hashlib.sha256(
            json.dumps(
                [
                    kind,
                    source,
                    demo,
                    limit,
                    max_videos,
                    setting("MODEL_BACKEND", "rules"),
                    setting("MODEL_PATH"),
                    setting("TOPIC_BACKEND", "lexical"),
                ]
            ).encode()
        ).hexdigest()
        with self.lock:
            if key in self.active:
                return self.store.get("job:" + self.active[key])
            cached = self.store.get("result:" + key, float(setting("CACHE_SECONDS", "900")))
            if not cached and len(self.active) >= 8:
                raise CollectionError(
                    "busy", "The analysis queue is full. Please try again shortly."
                )
            jid = uuid.uuid4().hex
            job = {
                "id": jid,
                "source": source,
                "kind": kind,
                "demo": demo,
                "status": "complete" if cached else "queued",
                "progress": 100 if cached else 0,
                "created_at": time.time(),
                "cached": bool(cached),
                "result_key": key,
                "result": cached,
                "error": None,
            }
            self.store.put("job:" + jid, "job", source, job)
            if not cached:
                self.active[key] = jid
                self.pool.submit(self.run, job, limit, max_videos)
            return job.copy()

    def run(self, job: dict, limit: int, max_videos: int) -> None:
        metadata: dict = {}
        collector = None
        all_rows: list[dict] = []
        warnings = []
        try:
            job.update(status="running", progress=1)
            self.save(job)
            if job["demo"]:
                fixture = json.loads(
                    (ROOT / "data/fixtures/comments.json").read_text(encoding="utf-8")
                )[:limit]
                metadata = {"title": "Synthetic classroom demo", "channel_id": "demo-channel"}
                for n in range(8, len(fixture) + 8, 8):
                    all_rows = fixture[:n]
                    self.publish(
                        job,
                        all_rows,
                        metadata,
                        min(95, int(100 * len(all_rows) / max(1, len(fixture)))),
                    )
            else:
                collector = YouTubeCollector(
                    setting("YOUTUBE_API_KEY"), setting("AUTHOR_SALT"), self.store
                )
                if job["kind"] == "channel":
                    metadata, ids = collector.channel(job["source"], max_videos)
                else:
                    metadata = collector.video(job["source"])
                    metadata["channel_id"] = metadata.get("channelId", "")
                    ids = [job["source"]]
                videos = []
                for index, vid in enumerate(ids):
                    if len(all_rows) >= limit:
                        break
                    try:
                        info = collector.video(vid)
                        videos.append(info)
                        previous = list(all_rows)
                        rows = collector.comments(
                            vid,
                            info.get("channelId", ""),
                            limit - len(all_rows),
                            lambda batch: self.publish(
                                job,
                                previous + batch,
                                metadata,
                                min(95, int(100 * (index + 0.5) / max(1, len(ids)))),
                            ),
                        )
                        all_rows.extend(rows)
                    except CollectionError as exc:
                        if job["kind"] == "channel" and exc.code in {
                            "commentsDisabled",
                            "videoNotFound",
                        }:
                            warnings.append({"video_id": vid, "message": str(exc)})
                            continue
                        raise
                metadata["videos"] = videos
            result = analyse(all_rows, self.model)
            result.update(
                partial=False,
                demo=job["demo"],
                metadata=metadata,
                warnings=warnings,
                analysis_id=job["id"],
                scope="Complete for the configured collection limit; not necessarily all comments.",
                completed_at=time.time(),
            )
            job.update(status="complete", progress=100, result=result)
            self.store.put(
                "result:" + job["result_key"],
                "result",
                ("demo:" if job["demo"] else "live:") + job["source"],
                result,
            )
            resolved_channel = metadata.get("channel_id")
            if job["kind"] == "channel" and resolved_channel and resolved_channel != job["source"]:
                self.store.put(
                    "channel-result:" + job["result_key"],
                    "result",
                    ("demo:" if job["demo"] else "live:") + resolved_channel,
                    result,
                )
        except CollectionError as exc:
            job.update(status="failed", error=str(exc), error_code=exc.code)
        except Exception:
            # Exception strings can contain URLs with API keys. Never return them.
            job.update(
                status="failed",
                error="Analysis stopped unexpectedly. Saved collection can be resumed. Check your model configuration and available memory.",
                error_code="analysis_error",
            )
        finally:
            if collector:
                collector.close()
            self.save(job)
            with self.lock:
                self.active.pop(job["result_key"], None)

    def publish(self, job: dict, rows: list[dict], metadata: dict, progress: int) -> None:
        # First sample is immediate; subsequent snapshots bounded to avoid quadratic inference.
        count = len(rows)
        last = job.get("last_partial_count", 0)
        if last and count - last < max(100, last):
            return
        result = analyse(rows, self.model)
        result.update(partial=True, demo=job["demo"], metadata=metadata, analysis_id=job["id"])
        job.update(result=result, progress=progress, last_partial_count=count)
        self.save(job)

    def save(self, job: dict) -> None:
        self.store.put("job:" + job["id"], "job", job["source"], job)
        logger.info(
            json.dumps(
                {
                    "event": "analysis_progress",
                    "job_id": job["id"],
                    "status": job["status"],
                    "progress": job["progress"],
                }
            )
        )

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
