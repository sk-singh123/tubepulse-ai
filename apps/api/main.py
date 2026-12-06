from contextlib import asynccontextmanager
from collections import defaultdict, deque
import io
import time
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from pydantic import BaseModel, Field, model_validator
from src.config import DATA, setting
from src.database import Store
from src.collection import parse_source, CollectionError
from src.jobs import JobManager
from src.gpu import gpu_info


class AnalysisRequest(BaseModel):
    url: str | None = Field(default=None, max_length=500)
    video_id: str | None = Field(default=None, max_length=11)
    demo: bool = False
    max_comments: int = Field(default=500, ge=1, le=50000)
    max_videos: int = Field(default=10, ge=1, le=200)

    @model_validator(mode="after")
    def source_required(self):
        if not self.url and not self.video_id and not self.demo:
            raise ValueError("Enter a YouTube URL or choose demo mode.")
        return self


def create_app(database_url: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app):
        app.state.store = Store(
            database_url or setting("DATABASE_URL", "sqlite:///" + str(DATA / "tubepulse.db"))
        )
        app.state.jobs = JobManager(app.state.store)
        yield
        app.state.jobs.close()
        app.state.store.engine.dispose()

    app = FastAPI(title="TubePulse AI", lifespan=lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=1000)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type"],
    )
    limits: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        if request.method == "POST":
            key = request.client.host if request.client else "local"
            q = limits[key]
            while q and q[0] < time.monotonic() - 60:
                q.popleft()
            if len(q) >= 20:
                return JSONResponse(
                    {"detail": "Please wait a minute before starting another analysis."},
                    status_code=429,
                )
            q.append(time.monotonic())
        return await call_next(request)

    @app.get("/health")
    def health():
        return {
            "status": "ok",
            "live_configured": bool(setting("YOUTUBE_API_KEY")),
            "model": app.state.jobs.model.name,
        }

    @app.get("/gpu")
    def gpu():
        return gpu_info()

    def submit(body, kind):
        try:
            source = (
                parse_source(body.video_id or body.url, kind)
                if body.video_id or body.url
                else "demo-video"
                if kind == "video"
                else "demo-channel"
            )
            if not body.demo and not setting("YOUTUBE_API_KEY"):
                raise CollectionError(
                    "missing_key",
                    "Add your YouTube API key to the backend .env file, or choose demo mode.",
                )
            job = app.state.jobs.submit(kind, source, body.demo, body.max_comments, body.max_videos)
            return {k: v for k, v in job.items() if k != "result"}
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except CollectionError as exc:
            raise HTTPException(
                503 if exc.code == "busy" else 400, {"code": exc.code, "message": str(exc)}
            ) from None

    @app.post("/api/analyze/video", status_code=202)
    def video(body: AnalysisRequest):
        return submit(body, "video")

    @app.post("/api/analyze/channel", status_code=202)
    def channel(body: AnalysisRequest):
        return submit(body, "channel")

    @app.get("/api/jobs/{job_id}")
    def job(job_id: str, offset: int = 0, limit: int = 100):
        value = app.state.store.get("job:" + job_id)
        if not value:
            raise HTTPException(404, "That analysis was not found.")
        if value.get("result"):
            value["result"]["comments"] = value["result"]["comments"][
                max(0, offset) : max(0, offset) + min(500, max(1, limit))
            ]
        return value

    def result(kind, source, demo=False):
        results = app.state.store.list("result", ("demo:" if demo else "live:") + source)
        if not results:
            raise HTTPException(404, "No saved analysis exists yet. Start an analysis first.")
        value = results[0]
        value["comments"] = value["comments"][:100]
        return value

    @app.get("/api/results/video/{video_id}")
    def video_result(video_id: str, demo: bool = False):
        return result("video", video_id, demo)

    @app.get("/api/results/channel/{channel_id}")
    def channel_result(channel_id: str, demo: bool = False):
        return result("channel", channel_id, demo)

    @app.get("/api/recommendations/{channel_id}")
    def recommendations(channel_id: str, demo: bool = False):
        return result("channel", channel_id, demo)["recommendations"]

    @app.patch("/api/topics/{job_id}/{topic_id}")
    def rename(job_id: str, topic_id: str, body: dict):
        name = str(body.get("name", "")).strip()
        if not 1 <= len(name) <= 140:
            raise HTTPException(422, "Choose a topic name between 1 and 140 characters.")
        value = app.state.store.get("job:" + job_id)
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

    @app.get("/api/export/{analysis_id}")
    def export(analysis_id: str, format: str = "json"):
        value = app.state.store.get("job:" + analysis_id)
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
        elif format == "parquet":
            buffer = io.BytesIO()
            frame.to_parquet(buffer, index=False)
            content, mime = buffer.getvalue(), "application/octet-stream"
        else:
            raise HTTPException(422, "Choose json, csv or parquet.")
        return Response(
            content,
            media_type=mime,
            headers={"Content-Disposition": f"attachment; filename=tubepulse.{format}"},
        )

    return app


app = create_app()
