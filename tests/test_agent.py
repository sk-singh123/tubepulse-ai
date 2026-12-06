import json
import pytest
from fastapi.testclient import TestClient
import src.agent as agent_mod
from apps.api.main import create_app
from src.agent import MAX_STEPS, CreatorAssistant, Toolbox, ToolError
from src.llm import LLMResult, LLMUnavailable, Provider


class Planner(Provider):
    """Fake LLM planner that replays a script of replies."""

    name = "fake"

    def __init__(self, replies):
        super().__init__(model="fake-1")
        self.replies = list(replies)

    def complete_json(self, prompt_name, variables, schema):
        if not self.replies:
            raise LLMUnavailable("script ran out")
        return LLMResult(self.replies.pop(0), "fake", "fake-1", "agent_step_v1", 10, 5, 0.0001, 3.0)


@pytest.fixture(autouse=True)
def traces_in_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(agent_mod, "TRACES", tmp_path / "traces")


def test_rule_plan_answers_with_citations_from_tool_output(tmp_path):
    trace = CreatorAssistant().run("What should my next video be, and why?", "train-channel-0")
    assert trace["tools_used"] == ["fetch_comments", "top_requests", "quote_examples"]
    assert trace["cited_comment_ids"] and trace["citations_valid"]
    saved = json.loads((tmp_path / "traces" / f"{trace['id']}.json").read_text())
    assert saved["steps"][1]["latency_ms"] >= 0 and saved["answer"] == trace["answer"]


def test_live_channel_is_not_fetched_without_approval():
    called = []
    box = Toolbox(approve_live=lambda reason: False, live_fetch=lambda c, n: called.append(c) or [])
    trace = CreatorAssistant(box).run("What confuses viewers?", "@real_creator")
    assert not called and "approval" in trace["answer"] and trace["steps"][0]["needs_approval"]


def test_approved_live_fetch_goes_through():
    rows = [
        {
            "comment_id": f"c{i}",
            "video_id": f"v{i % 2}",
            "channel_id": "@real",
            "comment_text": "please make a video on docker volumes",
            "published_at": "2026-11-0" + str(i % 9 + 1),
        }
        for i in range(6)
    ]
    box = Toolbox(approve_live=lambda reason: True, live_fetch=lambda c, n: rows)
    trace = CreatorAssistant(box).run("What should my next video be?", "@real")
    assert "docker volumes" in trace["answer"]


def test_a_failing_tool_is_recorded_and_the_run_still_answers(monkeypatch):
    def broken(self, args):
        raise ToolError("compare_videos timed out")

    monkeypatch.setattr(Toolbox, "compare_videos", broken)
    trace = CreatorAssistant().run("What confuses viewers in my last 3 videos?", "train-channel-1")
    failed = [s for s in trace["steps"] if not s["ok"]]
    assert failed[0]["tool"] == "compare_videos" and "timed out" in failed[0]["error"]
    assert "[" in trace["answer"]  # quotes from the other tools still came through


def test_bad_tool_arguments_are_rejected_by_the_schema():
    with pytest.raises(ToolError, match="Bad arguments"):
        Toolbox().call("quote_examples", {"video_ids": ["x"], "intent": "rant"})
    with pytest.raises(ToolError, match="Unknown tool"):
        Toolbox().call("delete_channel", {})


def test_llm_planner_is_stopped_at_the_step_limit():
    looping = Planner([{"tool": "compare_videos", "args": {"video_ids": ["demo-video-0"]}}] * 20)
    trace = CreatorAssistant(provider=looping).run("Compare my videos", "demo-channel")
    assert trace["step_count"] == MAX_STEPS and trace["stopped"] == "step limit"


def test_llm_citations_of_comments_no_tool_returned_are_dropped():
    planner = Planner(
        [
            {
                "tool": "quote_examples",
                "args": {"video_ids": ["demo-video-0"], "intent": "question"},
            },
            {
                "final": "Viewers ask about setup.",
                "cited_comment_ids": ["synthetic-1", "invented-99"],
            },
        ]
    )
    trace = CreatorAssistant(provider=planner).run("What do people ask?", "demo-channel")
    assert "invented-99" in trace["dropped_citations"]
    assert "invented-99" not in trace["cited_comment_ids"] and trace["citations_valid"]


def test_llm_failure_falls_back_to_the_rule_plan():
    trace = CreatorAssistant(provider=Planner([])).run(
        "What should my next video be?", "demo-channel"
    )
    assert trace["planner"].startswith("rules (llm failed")
    assert "top_requests" in trace["tools_used"]


def test_assistant_endpoint_in_demo_mode(tmp_path, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    with TestClient(create_app(f"sqlite:///{tmp_path / 'a.db'}")) as client:
        r = client.post("/v1/assistant", json={"question": "What should my next video be?"})
        assert r.status_code == 200 and r.json()["citations_valid"]
        live = client.post(
            "/v1/assistant", json={"question": "What confuses viewers?", "channel_id": "@someone"}
        ).json()
        assert "approval" in live["answer"]
        assert client.post("/v1/assistant", json={"question": ""}).status_code == 422
