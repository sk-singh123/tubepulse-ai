import json
import httpx
import pytest
import src.llm as llm
from src.llm import LLMUnavailable, Provider, get_provider, redact

SCHEMA = {
    "type": "object",
    "required": ["labels"],
    "properties": {"labels": {"type": "array"}},
}


class Scripted(Provider):
    """Returns the queued replies in order; an Exception in the queue is raised."""

    name = "scripted"

    def __init__(self, replies, model="llama-3.1-8b-instant"):
        super().__init__(model=model, retries=2)
        self.replies = list(replies)
        self.calls = 0

    def _send(self, prompt):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply, 1000, 200


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "CACHE", tmp_path / "cache")
    monkeypatch.setattr(llm, "CALL_LOG", tmp_path / "calls.jsonl")
    monkeypatch.setattr(llm.time, "sleep", lambda _: None)
    for name in ["LLM_PROVIDER", "GROQ_API_KEY", "GEMINI_API_KEY", "LLM_PRICE_IN", "LLM_PRICE_OUT"]:
        monkeypatch.delenv(name, raising=False)


def http_error(status):
    request = httpx.Request("POST", "https://example.test")
    return httpx.HTTPStatusError(
        "x", request=request, response=httpx.Response(status, request=request)
    )


def test_bad_json_is_retried_then_accepted(tmp_path):
    p = Scripted(["not json", '{"labels": []}'])
    r = p.complete_json("prelabel", {"comments": "a\tHello"}, SCHEMA)
    assert r.data == {"labels": []} and p.calls == 2
    assert r.cost_usd == pytest.approx((1000 * 0.05 + 200 * 0.08) / 1e6)
    logged = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert logged[-1]["outcome"] == "ok" and logged[-1]["input_tokens"] == 1000


def test_schema_violations_end_in_llm_unavailable():
    p = Scripted(['{"oops": 1}'] * 3)
    with pytest.raises(LLMUnavailable):
        p.complete_json("prelabel", {"comments": "a\tHello"}, SCHEMA)
    assert p.calls == 3


def test_a_rejected_key_is_not_retried():
    p = Scripted([http_error(401), '{"labels": []}'])
    with pytest.raises(LLMUnavailable, match="HTTPStatusError"):
        p.complete_json("prelabel", {"comments": "a\tHello"}, SCHEMA)
    assert p.calls == 1


def test_rate_limits_are_retried():
    p = Scripted([http_error(429), '{"labels": []}'])
    assert p.complete_json("prelabel", {"comments": "a\tHello"}, SCHEMA).data == {"labels": []}


def test_identical_prompt_is_served_from_cache():
    p = Scripted(['{"labels": []}'])
    p.complete_json("prelabel", {"comments": "a\tHello"}, SCHEMA)
    second = p.complete_json("prelabel", {"comments": "a\tHello"}, SCHEMA)
    assert second.cached and p.calls == 1


def test_unknown_model_cost_is_null_unless_priced(monkeypatch):
    p = Scripted(['{"labels": []}', '{"labels": [1]}'], model="some-new-model")
    assert p.complete_json("prelabel", {"comments": "x"}, SCHEMA).cost_usd is None
    monkeypatch.setenv("LLM_PRICE_IN", "1")
    monkeypatch.setenv("LLM_PRICE_OUT", "2")
    assert p.complete_json("prelabel", {"comments": "y"}, SCHEMA).cost_usd == pytest.approx(0.0014)


def test_provider_without_key_behaves_as_none(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    provider = get_provider()
    assert provider.name == "none"
    with pytest.raises(LLMUnavailable):
        provider.complete_json("prelabel", {"comments": "x"}, SCHEMA)


def test_contact_details_are_redacted_before_prompting():
    text = "mail me at asha.k@example.com or +91 98765 43210, notes at https://bit.ly/x"
    assert redact(text) == "mail me at [email] or [phone], notes at [link]"


def test_prompt_version_can_be_pinned(tmp_path, monkeypatch):
    (tmp_path / "demo_v1.md").write_text("one $x")
    (tmp_path / "demo_v2.md").write_text("two $x")
    monkeypatch.setattr(llm, "PROMPTS", tmp_path)
    assert llm.load_prompt("demo")[0] == "demo_v2"
    monkeypatch.setenv("LLM_PROMPT_DEMO", "demo_v1")
    version, template = llm.load_prompt("demo")
    assert version == "demo_v1" and template.substitute(x="a") == "one a"
