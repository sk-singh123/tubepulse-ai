from contextlib import asynccontextmanager
import io
import logging
import json
import time
from typing import Literal
import pandas as pd
from fastapi import APIRouter, FastAPI, HTTPException, Path, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field, model_validator
from src.config import DATA, setting
from src.database import Store
from src.collection import parse_source, CollectionError
from src.jobs import JobManager
from src.gpu import gpu_info
from src.logs import configure_logging
from src.summary import audience_summary
from src.agent import CreatorAssistant, Toolbox, youtube_fetcher
from apps.api.security import SlidingWindowLimiter, client_ip, cors_origins, key_is_valid

logger = logging.getLogger("tubepulse.api")

VIDEO_ID = r"^([A-Za-z0-9_-]{11}|demo-video)$"
CHANNEL_ID = r"^(UC[A-Za-z0-9_-]{22}|@[\w.\-ऀ-ॿ]{1,100}|demo-channel)$"
JOB_ID = r"^[0-9a-f]{32}$"


class AnalysisRequest(BaseModel):
    url: str | None = Field(default=None, max_length=500)
    video_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{11}$")
    # None means "demo if no YouTube key is configured", so a fresh install works.
    demo: bool | None = None
    max_comments: int = Field(default=500, ge=1, le=50000)
    max_videos: int = Field(default=10, ge=1, le=200)

    @model_validator(mode="after")
    def source_required(self):
        if not self.url and not self.video_id and self.demo is False:
            raise ValueError("Enter a YouTube URL or choose demo mode.")
        return self


class AssistantQuestion(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    channel_id: str = Field(default="demo-channel", pattern=r"^[\w@.\-]{1,64}$")
    last_n_videos: int = Field(default=3, ge=1, le=10)
    approve_quota_use: bool = False


class TopicRename(BaseModel):
    name: str = Field(min_length=1, max_length=140)


def page_of(result: dict, offset: int, limit: int) -> dict:
    comments = result.get("comments", [])
    return {
        **result,
        "comments": comments[offset : offset + limit],
        "page": {"offset": offset, "limit": limit, "total": len(comments)},
    }


def demo_by_default(body: AnalysisRequest) -> bool:
    return body.demo if body.demo is not None else not setting("YOUTUBE_API_KEY")


def create_app(database_url: str | None = None) -> FastAPI:
    configure_logging()

    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(
            database_url or setting("DATABASE_URL", "sqlite:///" + str(DATA / "tubepulse.db"))
        )
        app.state.jobs = JobManager(app.state.store)
        logger.info(
            json.dumps(
                {
                    "event": "startup",
                    "mode": "live" if setting("YOUTUBE_API_KEY") else "demo",
                    "auth": bool(setting("API_KEY")),
                }
            )
        )
        yield
        app.state.jobs.close()
        app.state.store.engine.dispose()

    app = FastAPI(
        title="TubePulse AI",
        version="1.0.0",
        description="Turns public YouTube comments into sentiment, viewer intents and ranked "
        "next-video ideas. Runs on bundled synthetic comments when no YouTube key is set.",
        lifespan=lifespan,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    every_request = SlidingWindowLimiter(int(setting("RATE_LIMIT_PER_MINUTE", "120")))
    submissions = SlidingWindowLimiter(int(setting("SUBMIT_LIMIT_PER_MINUTE", "20")))

    @app.middleware("http")
    async def guard(request: Request, call_next):
        began = time.perf_counter()
        ip = client_ip(request)
        if request.method != "OPTIONS" and not key_is_valid(request):
            response: Response = JSONResponse(
                {
                    "detail": "Missing or wrong X-API-Key header. Ask whoever runs this backend for the key."
                },
                status_code=401,
            )
        elif (wait := every_request.retry_after(ip)) or (
            request.method == "POST" and (wait := submissions.retry_after(ip))
        ):
            response = JSONResponse(
                {"detail": f"Too many requests from your address. Try again in {wait} seconds."},
                status_code=429,
                headers={"Retry-After": str(wait)},
            )
        else:
            response = await call_next(request)
        logger.info(
            json.dumps(
                {
                    "event": "request",
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": round((time.perf_counter() - began) * 1000, 1),
                }
            )
        )
        return response

    # Added last so it wraps the guard: 401 and 429 replies still carry CORS headers.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type", "X-API-Key"],
    )

    @app.get("/health", tags=["ops"])
    def health():
        return {
            "status": "ok",
            "mode": "live" if setting("YOUTUBE_API_KEY") else "demo",
            "live_configured": bool(setting("YOUTUBE_API_KEY")),
            "auth_required": bool(setting("API_KEY")),
            "model": app.state.jobs.model.name,
        }

    @app.get("/gpu", tags=["ops"])
    def gpu():
        return gpu_info()

    router = APIRouter()

    def submit(body: AnalysisRequest, kind: str):
        demo = demo_by_default(body)
        try:
            source = (
                parse_source(body.video_id or body.url or "", kind)
                if body.video_id or body.url
                else "demo-video"
                if kind == "video"
                else "demo-channel"
            )
            if not demo and not setting("YOUTUBE_API_KEY"):
                raise CollectionError(
                    "missing_key",
                    "Add your YouTube API key to the backend .env file, or choose demo mode.",
                )
            job = app.state.jobs.submit(kind, source, demo, body.max_comments, body.max_videos)
            return {k: v for k, v in job.items() if k != "result"}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except CollectionError as exc:
            raise HTTPException(
                503 if exc.code == "busy" else 400, {"code": exc.code, "message": str(exc)}
            ) from None

    @router.post("/analyze/video", status_code=202)
    def video(body: AnalysisRequest):
        """Start (or join) an analysis of one video. Returns the job without results."""
        return submit(body, "video")

    @router.post("/analyze/channel", status_code=202)
    def channel(body: AnalysisRequest):
        """Start (or join) an analysis of a channel's most recent uploads."""
        return submit(body, "channel")

    @router.get("/jobs/{job_id}")
    def job(
        job_id: str = Path(pattern=JOB_ID),
        offset: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=500),
    ):
        """Job status plus a page of analysed comments (offset/limit)."""
        value = app.state.store.jobs.get(job_id)
        if not value:
            raise HTTPException(404, "That analysis was not found.")
        if value.get("result"):
            value["result"] = page_of(value["result"], offset, limit)
        return value

    def result(source, demo, offset, limit):
        results = app.state.store.list("result", ("demo:" if demo else "live:") + source)
        if not results:
            raise HTTPException(404, "No saved analysis exists yet. Start an analysis first.")
        return page_of(results[0], offset, limit)

    @router.get("/jobs/{job_id}/summary")
    def summary(job_id: str = Path(pattern=JOB_ID)):
        """Short audience summary. Uses the LLM if one is configured, else a rule template.
        Every number in it is checked against the computed counts."""
        value = app.state.store.jobs.get(job_id)
        if not value or value.get("status") != "complete":
            raise HTTPException(409, "The summary is available once the analysis is complete.")
        return audience_summary(value["result"])

    @router.post("/assistant")
    def assistant(body: AssistantQuestion):
        """Ask the Creator Assistant about a channel's recent videos. Demo channels work
        without a key; a live channel needs approve_quota_use=true because it spends quota."""
        box = Toolbox(
            approve_live=lambda reason: body.approve_quota_use,
            live_fetch=youtube_fetcher(app.state.store),
        )
        return CreatorAssistant(box).run(body.question, body.channel_id, body.last_n_videos)

    @router.get("/results/video/{video_id}")
    def video_result(
        video_id: str = Path(pattern=VIDEO_ID),
        demo: bool = False,
        offset: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=500),
    ):
        """Latest saved analysis for a video, with one page of comments."""
        return result(video_id, demo, offset, limit)

    @router.get("/results/channel/{channel_id}")
    def channel_result(
        channel_id: str = Path(pattern=CHANNEL_ID),
        demo: bool = False,
        offset: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=500),
    ):
        return result(channel_id, demo, offset, limit)

    @router.get("/recommendations/{channel_id}")
    def recommendations(channel_id: str = Path(pattern=CHANNEL_ID), demo: bool = False):
        return result(channel_id, demo, 0, 1)["recommendations"]

    @router.patch("/topics/{job_id}/{topic_id}")
    def rename(
        body: TopicRename,
        job_id: str = Path(pattern=JOB_ID),
        topic_id: str = Path(pattern=r"^-?\d{1,6}$"),
    ):
        name = body.name.strip()
        if not name:
            raise HTTPException(422, "Choose a topic name between 1 and 140 characters.")
        value = app.state.store.jobs.get(job_id)
        if not value or value["status"] != "complete":
            raise HTTPException(409, "Wait for a completed analysis before renaming topics.")
        matched = False
        for topic in value["result"]["recommendations"]:
            if topic["topic_id"] == topic_id:
                topic.update(name=name, manually_named=True)
                matched = True
        if not matched:
            raise HTTPException(404, "That topic was not found.")
        app.state.jobs.save(value)
        app.state.store.put(
            "result:" + value["result_key"],
            "result",
            ("demo:" if value["demo"] else "live:") + value["source"],
            value["result"],
        )
        return {"name": name}

    @router.get("/export/{analysis_id}")
    def export(
        analysis_id: str = Path(pattern=JOB_ID),
        format: Literal["json", "csv", "parquet"] = "json",
    ):
        """Download every analysed comment of a finished job."""
        value = app.state.store.jobs.get(analysis_id)
        if not value or not value.get("result"):
            raise HTTPException(404, "There are no results to export yet.")
        data = value["result"]
        if format == "json":
            return JSONResponse(
                data, headers={"Content-Disposition": "attachment; filename=tubepulse.json"}
            )
        frame = pd.DataFrame(data["comments"])
        if format == "csv":
            # Neutralize spreadsheet formulas in untrusted comment text.
            frame = frame.map(
                lambda x: "'" + x
                if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@"))
                else x
            )
            content = frame.to_csv(index=False).encode("utf-8-sig")
            mime = "text/csv"
        else:
            buffer = io.BytesIO()
            frame.to_parquet(buffer, index=False)
            content, mime = buffer.getvalue(), "application/octet-stream"
        return Response(
            content,
            media_type=mime,
            headers={"Content-Disposition": f"attachment; filename=tubepulse.{format}"},
        )

    app.include_router(router, prefix="/v1", tags=["v1"])
    # /api is the original unversioned path the Chrome extension still calls.
    app.include_router(router, prefix="/api", include_in_schema=False)
    return app


app = create_app()
