from __future__ import annotations
from datetime import datetime, timezone
import time
from sqlalchemy import create_engine, String, Float, JSON, select, delete
from sqlalchemy.orm import DeclarativeBase, Session, Mapped, mapped_column
import builtins
from sqlalchemy import event
from src.migrations import migrate
from src.repository import JobRepository


class Base(DeclarativeBase):
    pass


class Record(Base):
    __tablename__ = "records"
    key: Mapped[str] = mapped_column(String, primary_key=True)
    kind: Mapped[str] = mapped_column(String, index=True)
    source: Mapped[str] = mapped_column(String, index=True)
    updated: Mapped[float] = mapped_column(Float, index=True)
    payload: Mapped[dict] = mapped_column(JSON)


class Store:
    def __init__(self, url: str):
        self.engine = create_engine(
            url,
            connect_args={"check_same_thread": False, "timeout": 30}
            if url.startswith("sqlite")
            else {},
        )
        if url.startswith("sqlite"):

            @event.listens_for(self.engine, "connect")
            def setup(connection, record):
                connection.execute("PRAGMA journal_mode=WAL")

            raw = self.engine.raw_connection()
            try:
                migrate(raw.driver_connection)  # type: ignore[arg-type]
            finally:
                raw.close()
        else:
            # Only SQLite has versioned migrations; other URLs are untested.
            Base.metadata.create_all(self.engine)
        self.jobs = JobRepository(self.engine)

    def put(self, key: str, kind: str, source: str, payload: dict) -> None:
        with Session(self.engine) as s, s.begin():
            s.merge(Record(key=key, kind=kind, source=source, updated=time.time(), payload=payload))

    def get(self, key: str, age: float | None = None):
        with Session(self.engine) as s:
            row = s.get(Record, key)
            return (
                row.payload
                if row is not None and (age is None or time.time() - row.updated <= age)
                else None
            )

    def list(self, kind: str, source: str | None = None) -> list[dict]:
        with Session(self.engine) as s:
            q = select(Record).where(Record.kind == kind)
            if source is not None:
                q = q.where(Record.source == source)
            return [r.payload for r in s.scalars(q.order_by(Record.updated.desc()))]

    def cache_get(self, key: str, age: float):
        return self.get("cache:" + key, age)

    def cache_put(self, key: str, payload: dict) -> None:
        self.put("cache:" + key, "cache", key, payload)

    def save_comments(self, rows: builtins.list[dict]) -> None:
        with Session(self.engine) as s, s.begin():
            for row in rows:
                s.merge(
                    Record(
                        key="comment:" + row["comment_id"],
                        kind="comment",
                        source=row["video_id"],
                        updated=time.time(),
                        payload=row,
                    )
                )

    def comments(self, video_id: str) -> builtins.list[dict]:
        return sorted(
            self.list("comment", video_id), key=lambda r: r.get("published_at", ""), reverse=True
        )

    def increment_quota(self) -> None:
        # This is a local request counter, not the Google project's authoritative quota.
        day = datetime.now(timezone.utc).date().isoformat()
        self.put("quota:" + str(time.time_ns()), "quota", day, {"units": 1})

    def purge(self, days: int = 30) -> int:
        with Session(self.engine) as s, s.begin():
            result = s.execute(delete(Record).where(Record.updated < time.time() - days * 86400))
        return result.rowcount + self.jobs.delete_finished_before(time.time() - days * 86400)
