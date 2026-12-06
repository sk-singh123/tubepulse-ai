"""Job storage. Status columns are indexed; the full job (including results) is JSON."""

from __future__ import annotations
import json
import time
from sqlalchemy import Engine, text
from sqlalchemy.exc import IntegrityError

ACTIVE = ("queued", "running")


class DuplicateActiveJob(Exception):
    """Another queued/running job already exists for the same request."""


class JobRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    @staticmethod
    def _row(job: dict) -> dict:
        return {
            "id": job["id"],
            "request_key": job["result_key"],
            "kind": job["kind"],
            "source": job["source"],
            "demo": int(bool(job["demo"])),
            "status": job["status"],
            "progress": int(job.get("progress", 0)),
            "error": job.get("error"),
            "error_code": job.get("error_code"),
            "created_at": job["created_at"],
            "updated_at": time.time(),
            "body": json.dumps(job, ensure_ascii=False),
        }

    def create(self, job: dict) -> None:
        try:
            with self.engine.begin() as c:
                c.execute(
                    text(
                        "INSERT INTO jobs (id, request_key, kind, source, demo, status, progress,"
                        " error, error_code, created_at, updated_at, body) VALUES (:id,"
                        " :request_key, :kind, :source, :demo, :status, :progress, :error,"
                        " :error_code, :created_at, :updated_at, :body)"
                    ),
                    self._row(job),
                )
        except IntegrityError as exc:
            raise DuplicateActiveJob(job["result_key"]) from exc

    def save(self, job: dict) -> None:
        with self.engine.begin() as c:
            c.execute(
                text(
                    "UPDATE jobs SET status = :status, progress = :progress, error = :error,"
                    " error_code = :error_code, updated_at = :updated_at, body = :body"
                    " WHERE id = :id"
                ),
                self._row(job),
            )

    def get(self, job_id: str) -> dict | None:
        with self.engine.connect() as c:
            body = c.execute(text("SELECT body FROM jobs WHERE id = :id"), {"id": job_id}).scalar()
        return json.loads(body) if body else None

    def find_reusable(self, request_key: str, max_age: float) -> dict | None:
        """The active job for this request, else the newest one completed within max_age."""
        with self.engine.connect() as c:
            body = c.execute(
                text(
                    "SELECT body FROM jobs WHERE request_key = :key AND (status IN"
                    " ('queued', 'running') OR (status = 'complete' AND updated_at >= :since))"
                    " ORDER BY status = 'complete', created_at DESC LIMIT 1"
                ),
                {"key": request_key, "since": time.time() - max_age},
            ).scalar()
        return json.loads(body) if body else None

    def count_active(self) -> int:
        with self.engine.connect() as c:
            return int(
                c.execute(
                    text("SELECT COUNT(*) FROM jobs WHERE status IN ('queued', 'running')")
                ).scalar_one()
            )

    def interrupt_unfinished(self, message: str) -> int:
        """Called at startup: no thread from a previous process is still working on these."""
        interrupted = 0
        with self.engine.begin() as c:
            rows = c.execute(
                text("SELECT body FROM jobs WHERE status IN ('queued', 'running')")
            ).scalars()
            for body in list(rows):
                job = json.loads(body)
                job.update(status="interrupted", error=message)
                c.execute(
                    text(
                        "UPDATE jobs SET status = 'interrupted', error = :error,"
                        " updated_at = :now, body = :body WHERE id = :id"
                    ),
                    {
                        "error": message,
                        "now": time.time(),
                        "body": json.dumps(job),
                        "id": job["id"],
                    },
                )
                interrupted += 1
        return interrupted

    def delete_finished_before(self, cutoff: float) -> int:
        with self.engine.begin() as c:
            result = c.execute(
                text(
                    "DELETE FROM jobs WHERE status NOT IN ('queued', 'running') AND updated_at < :t"
                ),
                {"t": cutoff},
            )
            return int(result.rowcount or 0)
