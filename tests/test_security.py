import time
import pytest
from fastapi.testclient import TestClient
from apps.api.main import create_app
from apps.api.security import SlidingWindowLimiter


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("API_KEY", raising=False)
    with TestClient(create_app("sqlite:///" + str(tmp_path / "api.db"))) as c:
        yield c


def wait_for(client, job_id, prefix="/v1"):
    for _ in range(300):
        job = client.get(f"{prefix}/jobs/{job_id}").json()
        if job["status"] in {"complete", "failed"}:
            return job
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def test_no_key_means_demo_by_default(client):
    assert client.get("/health").json()["mode"] == "demo"
    r = client.post("/v1/analyze/video", json={"video_id": "dQw4w9WgXcQ"})
    assert r.status_code == 202 and r.json()["demo"] is True
    job = wait_for(client, r.json()["id"])
    assert job["status"] == "complete" and job["result"]["demo"]


def test_demo_channel_uses_the_larger_fixture(client):
    r = client.post("/v1/analyze/channel", json={"max_comments": 1000})
    job = wait_for(client, r.json()["id"])
    assert job["result"]["analysed_count"] > 200
    assert len({c["video_id"] for c in job["result"]["comments"]}) > 1


def test_api_key_is_required_when_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("API_KEY", "a-long-local-test-key")
    with TestClient(create_app("sqlite:///" + str(tmp_path / "auth.db"))) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/openapi.json").status_code == 200
        assert c.post("/v1/analyze/video", json={"demo": True}).status_code == 401
        wrong = c.post("/v1/analyze/video", json={"demo": True}, headers={"X-API-Key": "nope"})
        assert wrong.status_code == 401
        ok = c.post(
            "/v1/analyze/video", json={"demo": True}, headers={"X-API-Key": "a-long-local-test-key"}
        )
        assert ok.status_code == 202


def test_rate_limit_answers_429_with_retry_after(tmp_path, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_PER_MINUTE", "5")
    with TestClient(create_app("sqlite:///" + str(tmp_path / "rl.db"))) as c:
        codes = [c.get("/health").status_code for _ in range(7)]
        assert codes[:5] == [200] * 5 and codes[5:] == [429, 429]
        r = c.get("/health")
        assert int(r.headers["Retry-After"]) >= 1


def test_submissions_have_their_own_tighter_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("SUBMIT_LIMIT_PER_MINUTE", "2")
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    with TestClient(create_app("sqlite:///" + str(tmp_path / "sub.db"))) as c:
        codes = [c.post("/v1/analyze/video", json={"demo": True}).status_code for _ in range(3)]
        assert codes == [202, 202, 429]
        assert c.get("/health").status_code == 200


def test_limiter_window_slides():
    limiter = SlidingWindowLimiter(2, window=10)
    assert limiter.retry_after("ip", now=0) is None
    assert limiter.retry_after("ip", now=1) is None
    assert limiter.retry_after("ip", now=2) == 9
    assert limiter.retry_after("ip", now=10.5) is None


@pytest.mark.parametrize(
    "path",
    [
        "/v1/jobs/not-a-job-id",
        "/v1/jobs/../../etc/passwd",
        "/v1/results/video/short",
        "/v1/results/video/abcdefghijk%27--",
        "/v1/results/channel/robert);drop",
        "/v1/export/0123456789abcdef0123456789abcdef?format=xlsx",
        "/v1/jobs/0123456789abcdef0123456789abcdef?limit=100000",
    ],
)
def test_bad_ids_and_params_are_rejected_before_any_lookup(client, path):
    assert client.get(path).status_code in {404, 422}
    assert client.get(path).status_code != 500


@pytest.mark.parametrize(
    "body",
    [
        {"url": "https://youtube.com.evil.com/watch?v=abcdefghijk", "demo": False},
        {"url": "javascript:alert(1)", "demo": False},
        {"video_id": "abc"},
        {"video_id": "abcdefghijk", "max_comments": 0},
        {"video_id": "abcdefghijk", "max_comments": 10**9},
    ],
)
def test_bad_submissions_are_422(client, body):
    assert client.post("/v1/analyze/video", json=body).status_code == 422


def test_cors_allows_dashboard_and_configured_extension_only(tmp_path, monkeypatch):
    monkeypatch.setenv("EXTENSION_ID", "abcdefghijklmnopabcdefghijklmnop")
    with TestClient(create_app("sqlite:///" + str(tmp_path / "cors.db"))) as c:

        def preflight(origin):
            return c.options(
                "/v1/analyze/video",
                headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
            ).headers.get("access-control-allow-origin")

        assert preflight("http://localhost:8501") == "http://localhost:8501"
        ext = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
        assert preflight(ext) == ext
        assert preflight("https://evil.example") is None


def test_old_api_prefix_still_works_for_the_extension(client):
    r = client.post("/api/analyze/video", json={"video_id": "abcdefghijk", "demo": True})
    assert r.status_code == 202
    assert wait_for(client, r.json()["id"], prefix="/api")["status"] == "complete"
