import json
import time
from pathlib import Path
import httpx
import pytest
from fastapi.testclient import TestClient
from src.collection import parse_source, YouTubeCollector, CollectionError, sanitize_raw
from src.preprocessing import clean, language, deduplicate
from src.database import Store
from src.inference import RuleModel
from src.jobs import analyse
from src.training import split_dataset, train_baseline
from src.annotation import agreement
from apps.api.main import create_app


@pytest.mark.parametrize(
    "url",
    [
        "https://youtube.com/watch?v=abcdefghijk",
        "https://youtu.be/abcdefghijk",
        "https://www.youtube.com/shorts/abcdefghijk",
        "abcdefghijk",
    ],
)
def test_urls(url):
    assert parse_source(url) == "abcdefghijk"


@pytest.mark.parametrize(
    "url",
    [
        "https://youtube.com.evil.com/watch?v=abcdefghijk",
        "file:///etc/passwd",
        "https://youtube.com/watch?v=bad",
        "https://evil@youtube.com/watch?v=abcdefghijk",
    ],
)
def test_invalid_urls(url):
    with pytest.raises(ValueError):
        parse_source(url)


def test_channel():
    assert parse_source("https://youtube.com/@test", "channel") == "@test"


def test_preprocessing():
    assert clean("Hello &amp;  bye") == "Hello & bye"
    assert language("बहुत अच्छा") == "Hindi"
    assert language("bhai samajh nahi aaya") == "Hinglish"
    assert language("❤️") == "Unknown"
    assert (
        len(
            deduplicate(
                [
                    {"comment_id": "1", "comment_text": "Hello"},
                    {"comment_id": "2", "comment_text": "hello"},
                ]
            )
        )
        == 1
    )


def test_rules():
    rows = RuleModel().predict(
        ["Great but wrong", "please make a video on RAG", "samajh nahi", "❤️", "बेकार", ""]
    )
    assert rows[0]["sentiment"] == "mixed"
    assert rows[1]["requested_topic"] == "RAG"
    assert "problem_or_confusion" in rows[2]["intent_labels"]
    assert rows[3]["sentiment"] == "positive"
    assert rows[4]["sentiment"] == "negative"
    assert rows[5]["confidence"] is None


@pytest.fixture
def store(tmp_path):
    s = Store("sqlite:///" + str(tmp_path / "test.db"))
    yield s
    s.engine.dispose()


def item(id="1"):
    return {
        "id": id,
        "snippet": {
            "textOriginal": "Please make a video on RAG",
            "authorDisplayName": "Private Name",
            "authorChannelId": {"value": "secret-id"},
            "publishedAt": "2026-09-01T00:00:00Z",
        },
    }


def test_pagination_replies_retry_and_privacy(store):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(503, json={})
        if request.url.path.endswith("comments"):
            return httpx.Response(200, json={"items": [item("reply")]})
        if request.url.params.get("pageToken"):
            return httpx.Response(
                200,
                json={"items": [{"snippet": {"topLevelComment": item("2"), "totalReplyCount": 0}}]},
            )
        return httpx.Response(
            200,
            json={
                "items": [{"snippet": {"topLevelComment": item(), "totalReplyCount": 1}}],
                "nextPageToken": "next",
            },
        )

    c = YouTubeCollector(
        "test",
        "salt-that-is-long-enough",
        store,
        httpx.Client(transport=httpx.MockTransport(handler)),
        sleep=lambda _: None,
    )
    snapshots = []
    rows = c.comments("abcdefghijk", "channel", 20, snapshots.append)
    assert len(rows) == 3 and len(snapshots) == 2
    assert c.quota == 4
    assert "Private Name" not in json.dumps(store.list("cache"))
    assert rows[0]["author_hash"] and rows[0]["author_hash"] != "secret-id"
    c.close()


@pytest.mark.parametrize("reason", ["quotaExceeded", "commentsDisabled", "keyInvalid"])
def test_errors(store, reason):
    c = YouTubeCollector(
        "test",
        "long-salt-for-test",
        store,
        httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(403, json={"error": {"errors": [{"reason": reason}]}})
            )
        ),
    )
    with pytest.raises(CollectionError) as e:
        c.request("commentThreads", {})
    assert e.value.code == reason
    assert "403" not in str(e.value)
    c.close()


def test_cache(store):
    store.cache_put("x", {"test": 1})
    assert store.cache_get("x", 10) == {"test": 1}
    assert store.cache_get("x", -1) is None


def test_sanitize():
    assert "authorDisplayName" not in sanitize_raw(item(), "salt")["snippet"]


def test_empty_and_topics():
    assert analyse([])["recommendations"] == []
    fixture = json.loads(Path("data/fixtures/comments.json").read_text(encoding="utf-8"))
    result = analyse(fixture)
    assert result["analysed_count"] > 5
    assert result["recommendations"]
    assert all(0 <= t["score"] <= 100 for t in result["recommendations"])
    assert "author_hash" not in result["comments"][0]


def test_split_and_training(tmp_path):
    fixture = json.loads(Path("data/fixtures/training.json").read_text(encoding="utf-8"))
    splits = split_dataset(fixture)
    names = list(splits)
    for i, name in enumerate(names):
        for other in names[i + 1 :]:
            assert not (
                {r["video_id"] for r in splits[name]} & {r["video_id"] for r in splits[other]}
            )
    report = train_baseline(fixture, tmp_path / "baseline.joblib")
    assert report["provenance"] == "synthetic smoke test"
    assert "test" in report


def test_agreement():
    rows = [
        {"comment_id": str(i), "sentiment": s, "intent_labels": []}
        for i, s in enumerate(["positive", "negative"])
    ]
    assert agreement(rows, rows)["sentiment_kappa"] == 1


def test_end_to_end(tmp_path, monkeypatch):
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    with TestClient(create_app("sqlite:///" + str(tmp_path / "api.db"))) as client:
        assert client.get("/health").status_code == 200
        assert (
            client.post(
                "/api/analyze/video", json={"video_id": "abcdefghijk", "demo": False}
            ).status_code
            == 400
        )
        began = time.perf_counter()
        response = client.post("/api/analyze/video", json={"video_id": "abcdefghijk", "demo": True})
        assert response.status_code == 202
        assert time.perf_counter() - began < 2
        jid = response.json()["id"]
        for _ in range(200):
            job = client.get("/api/jobs/" + jid).json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.02)
        assert job["status"] == "complete", job
        assert job["result"]["demo"]
        assert job["result"]["analysed_count"] > 0
        assert client.get("/api/export/" + jid + "?format=csv").status_code == 200
        assert client.get("/api/export/" + jid + "?format=parquet").status_code == 200
        assert client.get("/api/results/video/abcdefghijk").status_code == 404
        assert client.get("/api/results/video/abcdefghijk?demo=true").status_code == 200
        cached = client.post(
            "/api/analyze/video", json={"video_id": "abcdefghijk", "demo": True}
        ).json()
        assert cached["cached"] is True
        topic = job["result"]["recommendations"][0]
        assert (
            client.patch(
                f"/api/topics/{jid}/{topic['topic_id']}", json={"name": "Practical RAG"}
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/analyze/channel", json={"url": "https://youtube.com/@test", "demo": True}
            ).status_code
            == 202
        )


def test_near_duplicates_are_dropped_but_different_requests_survive():
    rows = [
        {"comment_id": "a", "comment_text": "Please make a video on deploying RAG on AWS"},
        {"comment_id": "b", "comment_text": "please make a video on deploying RAG on AWS!"},
        {
            "comment_id": "c",
            "comment_text": "Please make a video on deploying RAG on GCP and Azure too",
        },
        {"comment_id": "d", "comment_text": "Please make a video on LangGraph agents"},
    ]
    assert [r["comment_id"] for r in deduplicate(rows)] == ["a", "c", "d"]
