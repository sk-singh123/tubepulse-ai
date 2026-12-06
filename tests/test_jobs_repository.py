import json
import sqlite3
import time
import pytest
from fastapi.testclient import TestClient
import src.migrations as migrations
from apps.api.main import create_app
from src.database import Store
from src.repository import DuplicateActiveJob


def job(job_id="a" * 32, key="request-1", status="queued"):
    return {
        "id": job_id,
        "result_key": key,
        "kind": "video",
        "source": "abcdefghijk",
        "demo": True,
        "status": status,
        "progress": 0,
        "created_at": time.time(),
        "result": None,
        "error": None,
    }


def versions(path):
    with sqlite3.connect(path) as c:
        return [v for (v,) in c.execute("SELECT version FROM schema_migrations ORDER BY version")]


def test_migrations_run_once_and_are_recorded(tmp_path):
    path = tmp_path / "m.db"
    Store(f"sqlite:///{path}").engine.dispose()
    Store(f"sqlite:///{path}").engine.dispose()
    assert versions(path) == ["0001_records", "0002_jobs"]


def test_an_october_database_is_upgraded_in_place(tmp_path):
    # Shape of the pre-migration store: one generic table, jobs stored as JSON blobs.
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as c:
        c.execute(
            "CREATE TABLE records (key VARCHAR PRIMARY KEY, kind VARCHAR, source VARCHAR,"
            " updated FLOAT, payload JSON)"
        )
        for jid, status in [("b" * 32, "complete"), ("c" * 32, "running")]:
            c.execute(
                "INSERT INTO records VALUES (?, 'job', 'abcdefghijk', 1760000000, ?)",
                ("job:" + jid, json.dumps(job(jid, "old-key-" + status, status))),
            )
        c.execute(
            "INSERT INTO records VALUES ('comment:1', 'comment', 'abcdefghijk', 1760000000, '{}')"
        )
    store = Store(f"sqlite:///{path}")
    assert store.jobs.get("b" * 32)["status"] == "complete"
    assert store.jobs.get("c" * 32)["status"] == "interrupted"
    assert store.list("job") == []
    assert len(store.list("comment")) == 1
    store.engine.dispose()


def test_only_one_active_job_per_request(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'u.db'}")
    store.jobs.create(job("d" * 32))
    with pytest.raises(DuplicateActiveJob):
        store.jobs.create(job("e" * 32))
    finished = store.jobs.get("d" * 32)
    finished["status"] = "complete"
    store.jobs.save(finished)
    store.jobs.create(job("f" * 32))  # allowed again once the first one is done
    store.engine.dispose()


def test_a_broken_migration_leaves_the_database_at_the_previous_version(tmp_path, monkeypatch):
    path = tmp_path / "broken.db"
    Store(f"sqlite:///{path}").engine.dispose()
    folder = tmp_path / "migrations"
    folder.mkdir()
    for f in migrations.FOLDER.glob("*.sql"):
        (folder / f.name).write_text(f.read_text())
    (folder / "0003_broken.sql").write_text("CREATE TABLE half_done (x INTEGER);\nTHIS IS NOT SQL;")
    monkeypatch.setattr(migrations, "FOLDER", folder)
    with pytest.raises(RuntimeError, match="0003_broken.sql failed"):
        Store(f"sqlite:///{path}")
    assert versions(path) == ["0001_records", "0002_jobs"]
    with sqlite3.connect(path) as c:
        tables = {t for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "half_done" not in tables


def wait(client, job_id):
    for _ in range(300):
        body = client.get(f"/v1/jobs/{job_id}", params={"limit": 5}).json()
        if body["status"] in {"complete", "failed"}:
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_same_request_returns_the_same_job(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    with TestClient(create_app(f"sqlite:///{tmp_path / 'idem.db'}")) as client:
        body = {"video_id": "abcdefghijk", "max_comments": 200}
        first = client.post("/v1/analyze/video", json=body).json()
        again_while_running = client.post("/v1/analyze/video", json=body).json()
        assert again_while_running["id"] == first["id"]
        wait(client, first["id"])
        again_after = client.post("/v1/analyze/video", json=body).json()
        assert again_after["id"] == first["id"] and again_after["cached"] is True
        other = client.post("/v1/analyze/video", json={**body, "max_comments": 201}).json()
        assert other["id"] != first["id"]


def test_results_are_paginated_with_totals(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    with TestClient(create_app(f"sqlite:///{tmp_path / 'page.db'}")) as client:
        started = client.post("/v1/analyze/channel", json={"max_comments": 1000}).json()
        done = wait(client, started["id"])
        total = done["result"]["page"]["total"]
        assert total == done["result"]["analysed_count"] > 200
        seen = []
        for offset in range(0, total, 100):
            page = client.get(
                "/v1/results/channel/demo-channel",
                params={"demo": "true", "offset": offset, "limit": 100},
            ).json()
            seen += [c["comment_id"] for c in page["comments"]]
        assert len(seen) == len(set(seen)) == total
        past_end = client.get(
            "/v1/results/channel/demo-channel", params={"demo": "true", "offset": total}
        ).json()
        assert past_end["comments"] == [] and past_end["page"]["total"] == total


def test_openapi_lists_only_the_versioned_routes(tmp_path):
    with TestClient(create_app(f"sqlite:///{tmp_path / 'docs.db'}")) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert "/v1/analyze/video" in paths and "/v1/jobs/{job_id}" in paths
    assert not any(p.startswith("/api/") for p in paths)
