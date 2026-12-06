"""Creator Assistant: answers questions like "What should my next video be, and why?"

The agent plans with an LLM when one is configured, or with a fixed rule-based
plan when LLM_PROVIDER=none or the LLM fails. Tools have typed arguments
(pydantic), runs stop after MAX_STEPS, tool errors become observations instead
of crashes, live YouTube fetches need explicit approval because they spend
quota, and the final answer may only cite comment ids that a tool returned.
Every run is saved as a JSON trace.
"""

from __future__ import annotations
import json
import re
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, ClassVar, Literal
from pydantic import BaseModel, Field, ValidationError
from src.config import DATA, LABELS
from src.demo import load_fixture
from src.jobs import analyse
from src.llm import LLMUnavailable, get_provider, redact

MAX_STEPS = 6
TRACES = DATA / "traces"
Intent = Literal[
    "question", "problem_or_confusion", "next_video_request", "praise", "criticism", "suggestion"
]


class FetchArgs(BaseModel):
    channel_id: str = Field(min_length=1, max_length=64)
    last_n_videos: int = Field(default=3, ge=1, le=10)


class VideoArgs(BaseModel):
    video_ids: list[str] = Field(min_length=1, max_length=10)


class TopArgs(VideoArgs):
    k: int = Field(default=5, ge=1, le=10)


class QuoteArgs(VideoArgs):
    intent: Intent
    k: int = Field(default=3, ge=1, le=5)


class ToolError(Exception):
    pass


class NeedsApproval(ToolError):
    pass


def demo_comments() -> list[dict]:
    rows = [dict(r) for r in load_fixture("training.json")] + [
        dict(r) for r in load_fixture("comments.json")
    ]
    for r in rows:
        for label_field in ("sentiment", "intent_labels", "requested_topic"):
            r.pop(label_field, None)
    return rows


@dataclass
class Toolbox:
    """The five tools. `comments` is the cache of what fetch_comments returned."""

    approve_live: Callable[[str], bool] = lambda reason: False
    live_fetch: Callable[[str, int], list[dict]] | None = None
    comments: dict[str, list[dict]] = field(default_factory=dict)
    returned_ids: set[str] = field(default_factory=set)

    SPECS: ClassVar[dict[str, tuple[type[BaseModel], str]]] = {
        "fetch_comments": (FetchArgs, "Comments from a channel's most recent videos."),
        "analyse_video": (VideoArgs, "Sentiment, intent and language counts per video."),
        "compare_videos": (VideoArgs, "Question, confusion and request share side by side."),
        "top_requests": (TopArgs, "Ranked next-video topics across the given videos."),
        "quote_examples": (QuoteArgs, "Example comments with one intent, with their ids."),
    }

    def schemas(self) -> list[dict]:
        return [
            {"name": n, "description": d, "parameters": m.model_json_schema()}
            for n, (m, d) in self.SPECS.items()
        ]

    def call(self, name: str, raw_args: dict) -> dict:
        if name not in self.SPECS:
            raise ToolError(f"Unknown tool {name!r}.")
        try:
            args = self.SPECS[name][0].model_validate(raw_args)
        except ValidationError as exc:
            raise ToolError(f"Bad arguments for {name}: {exc.errors()[0]['msg']}") from None
        return getattr(self, name)(args)

    def _rows(self, video_ids: list[str]) -> list[dict]:
        missing = [v for v in video_ids if v not in self.comments]
        if missing:
            raise ToolError(f"Fetch comments first; nothing loaded for {missing}.")
        return [r for v in video_ids for r in self.comments[v]]

    def fetch_comments(self, a: FetchArgs) -> dict:
        demo = demo_comments()
        if any(r["channel_id"] == a.channel_id for r in demo):
            rows = [r for r in demo if r["channel_id"] == a.channel_id]
        else:
            # Anything else means a live channel: real quota, so a person must say yes.
            if not self.approve_live(f"Fetch the last {a.last_n_videos} videos of {a.channel_id}"):
                raise NeedsApproval("Live fetch needs approval (it spends YouTube API quota).")
            if self.live_fetch is None:
                raise ToolError("Live fetching is not configured; set YOUTUBE_API_KEY.")
            rows = self.live_fetch(a.channel_id, a.last_n_videos)
        latest: dict[str, str] = {}
        for r in rows:
            latest[r["video_id"]] = max(latest.get(r["video_id"], ""), r.get("published_at", ""))
        videos = sorted(latest, key=lambda v: latest[v], reverse=True)[: a.last_n_videos]
        for v in videos:
            self.comments[v] = [r for r in rows if r["video_id"] == v]
        return {"video_ids": videos, "comments": {v: len(self.comments[v]) for v in videos}}

    def analyse_video(self, a: VideoArgs) -> dict:
        out = {}
        for v in a.video_ids:
            res = analyse(self._rows([v]))
            out[v] = {
                "comments": res["analysed_count"],
                "sentiment": res["sentiment"],
                "intents": res["intents"],
                "languages": res["languages"],
            }
        return out

    def compare_videos(self, a: VideoArgs) -> dict:
        table = {}
        for v in a.video_ids:
            res = analyse(self._rows([v]))
            n = res["analysed_count"] or 1
            i = res["intents"]
            table[v] = {
                "comments": res["analysed_count"],
                "question_pct": round(100 * i.get("question", 0) / n),
                "confusion_pct": round(100 * i.get("problem_or_confusion", 0) / n),
                "request_pct": round(100 * i.get("next_video_request", 0) / n),
                "top_topic": res["recommendations"][0]["name"] if res["recommendations"] else None,
            }
        return table

    def top_requests(self, a: TopArgs) -> dict:
        out = []
        for t in analyse(self._rows(a.video_ids))["recommendations"][: a.k]:
            ids = [e["comment_id"] for e in t["examples"]]
            self.returned_ids.update(ids)
            out.append(
                {
                    "topic": t["name"],
                    "support": t["support"],
                    "requests": t["requests"],
                    "comment_ids": ids,
                }
            )
        return {"topics": out}

    def quote_examples(self, a: QuoteArgs) -> dict:
        res = analyse(self._rows(a.video_ids))
        picked = [c for c in res["comments"] if a.intent in c["intent_labels"]][: a.k]
        self.returned_ids.update(c["comment_id"] for c in picked)
        return {
            "intent": a.intent,
            "quotes": [{"id": c["comment_id"], "text": redact(c["comment_text"])} for c in picked],
        }


def classify(question: str) -> str:
    q = question.lower()
    if re.search(r"confus|stuck|struggl|samajh|don.?t understand|hard to follow|error", q):
        return "confusion"
    if re.search(r"compare|which video|best video|worst video|difference between", q):
        return "compare"
    if re.search(r"question|asking|doubt", q):
        return "questions"
    if re.search(r"language|hinglish|hindi|sentiment|feel|mood|like my", q):
        return "overview"
    return "next_video"


def rule_plan(kind: str) -> list[tuple[str, dict]]:
    """The fixed plan used without an LLM. '$videos' is filled from fetch_comments."""
    v = "$videos"
    plans: dict[str, list[tuple[str, dict]]] = {
        "next_video": [
            ("top_requests", {"video_ids": v, "k": 5}),
            ("quote_examples", {"video_ids": v, "intent": "next_video_request"}),
        ],
        "confusion": [
            ("compare_videos", {"video_ids": v}),
            ("quote_examples", {"video_ids": v, "intent": "problem_or_confusion"}),
            ("quote_examples", {"video_ids": v, "intent": "question"}),
        ],
        "compare": [("compare_videos", {"video_ids": v})],
        "questions": [("quote_examples", {"video_ids": v, "intent": "question", "k": 5})],
        "overview": [("analyse_video", {"video_ids": v})],
    }
    return plans[kind]


PLANNER_SCHEMA = {
    "type": "object",
    "properties": {
        "tool": {"type": "string"},
        "args": {"type": "object"},
        "final": {"type": "string"},
        "cited_comment_ids": {"type": "array", "items": {"type": "string"}},
    },
}


class CreatorAssistant:
    def __init__(self, toolbox: Toolbox | None = None, provider=None, save_traces: bool = True):
        self.tools = toolbox or Toolbox()
        self.provider = provider or get_provider()
        self.save_traces = save_traces

    def run(self, question: str, channel_id: str = "demo-channel", last_n_videos: int = 3) -> dict:
        began = time.perf_counter()
        trace: dict = {
            "id": uuid.uuid4().hex,
            "question": question,
            "channel_id": channel_id,
            "planner": "llm" if self.provider.name != "none" else "rules",
            "steps": [],
            "llm_cost_usd": 0.0,
        }
        observations: list[dict] = []

        def step(tool: str, args: dict) -> dict | None:
            if len(trace["steps"]) >= MAX_STEPS:
                trace["stopped"] = "step limit"
                return None
            t0 = time.perf_counter()
            entry: dict = {"n": len(trace["steps"]) + 1, "tool": tool, "args": args}
            try:
                out = self.tools.call(tool, args)
                entry.update(ok=True, output=out)
            except ToolError as exc:
                out = None
                entry.update(
                    ok=False, error=str(exc), needs_approval=isinstance(exc, NeedsApproval)
                )
            entry["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
            trace["steps"].append(entry)
            observations.append(entry)
            return out

        fetched = step("fetch_comments", {"channel_id": channel_id, "last_n_videos": last_n_videos})
        if fetched is None:
            failed = trace["steps"][-1]
            answer = (
                "I need your approval before fetching live comments, because it uses YouTube quota."
                if failed.get("needs_approval")
                else f"I couldn't load comments: {failed.get('error')}"
            )
            return self._finish(trace, answer, [], began)

        videos = fetched["video_ids"]
        kind = classify(question)
        trace["question_type"] = kind
        if self.provider.name != "none":
            try:
                self._llm_loop(question, videos, step, trace)
            except LLMUnavailable as exc:
                trace["planner"] = f"rules (llm failed: {str(exc)[:80]})"
        if trace["planner"] != "llm" or not trace.get("llm_answer"):
            for tool, args in rule_plan(kind):
                filled = {k: (videos if val == "$videos" else val) for k, val in args.items()}
                if step(tool, filled) is None and trace.get("stopped"):
                    break
            answer, cited = compose_answer(kind, observations, videos)
        else:
            answer, cited = trace.pop("llm_answer"), trace.pop("llm_cited")
        return self._finish(trace, answer, cited, began)

    def _llm_loop(self, question, videos, step, trace) -> None:
        tool_list = json.dumps(self.tools.schemas())
        while len(trace["steps"]) < MAX_STEPS:
            history = json.dumps(
                [
                    {
                        "tool": s["tool"],
                        "args": s["args"],
                        "ok": s["ok"],
                        "output": s.get("output") or s.get("error"),
                    }
                    for s in trace["steps"]
                ],
                ensure_ascii=False,
            )[:12000]
            reply = self.provider.complete_json(
                "agent_step",
                {
                    "question": question,
                    "videos": json.dumps(videos),
                    "tools": tool_list,
                    "history": history,
                },
                PLANNER_SCHEMA,
            )
            trace["llm_cost_usd"] += reply.cost_usd or 0.0
            data = reply.data
            if data.get("final"):
                cited = [
                    c for c in data.get("cited_comment_ids", []) if c in self.tools.returned_ids
                ]
                trace["dropped_citations"] = [
                    c for c in data.get("cited_comment_ids", []) if c not in cited
                ]
                trace["llm_answer"], trace["llm_cited"] = data["final"], cited
                return
            if not data.get("tool"):
                raise LLMUnavailable("planner reply had neither a tool nor a final answer")
            step(data["tool"], data.get("args", {}))
        trace["stopped"] = "step limit"

    def _finish(self, trace: dict, answer: str, cited: list[str], began: float) -> dict:
        unknown = [c for c in cited if c not in self.tools.returned_ids]
        trace.update(
            answer=answer,
            cited_comment_ids=cited,
            citations_valid=not unknown,
            step_count=len(trace["steps"]),
            tools_used=[s["tool"] for s in trace["steps"]],
            total_ms=round((time.perf_counter() - began) * 1000, 1),
        )
        if self.save_traces:
            TRACES.mkdir(parents=True, exist_ok=True)
            (TRACES / f"{trace['id']}.json").write_text(
                json.dumps(trace, ensure_ascii=False, indent=1)
            )
        return trace


def compose_answer(kind: str, observations: list[dict], videos: list[str]) -> tuple[str, list[str]]:
    """Rule-based answer built only from tool outputs."""
    out: dict[str, dict] = {
        s["tool"] + str(s["args"].get("intent", "")): s["output"]
        for s in observations
        if s.get("ok") and s.get("output") is not None
    }
    cited: list[str] = []
    lines: list[str] = []
    span = f"your last {len(videos)} videos"
    if kind == "next_video" and out.get("top_requests"):
        topics = out["top_requests"]["topics"]
        if not topics:
            return f"I found no clear requests in {span}. More comments would help.", []
        top = topics[0]
        lines.append(
            f'Make a video on "{top["topic"]}". Across {span} it has {top["support"]} supporting comments, {top["requests"]} of them direct requests.'
        )
        if len(topics) > 1:
            lines.append(
                "Next in line: "
                + "; ".join(f"{t['topic']} ({t['support']})" for t in topics[1:3])
                + "."
            )
        cited += top["comment_ids"][:2]
    if kind in {"confusion", "compare"} and out.get("compare_videos"):
        table = out["compare_videos"]

        def load(v: str) -> tuple[int, int]:
            return table[v]["confusion_pct"], table[v]["question_pct"]

        worst = max(table, key=load)
        tied = [load(v) for v in table].count(load(worst)) > 1
        lines.append(
            "Per video, share of comments that are questions / say they are stuck: "
            + "; ".join(
                f"{v}: {t['question_pct']}% / {t['confusion_pct']}%" for v, t in table.items()
            )
            + (". No single video stands out." if tied else f". {worst} has the most.")
        )
    # The next-video answer quotes requests only; the others quote whatever was fetched.
    quote_intents = (
        ["next_video_request"] if kind == "next_video" else ["problem_or_confusion", "question"]
    )
    for intent in quote_intents:
        quotes = (out.get("quote_examples" + intent) or {}).get("quotes", [])
        if quotes:
            lines.append(
                f"{LABELS[intent]}, for example: "
                + " | ".join(f'"{q["text"]}" [{q["id"]}]' for q in quotes[:2])
            )
            cited += [q["id"] for q in quotes[:2]]
    if kind == "overview" and out.get("analyse_video"):
        totals: Counter = Counter()
        for stats in out["analyse_video"].values():
            totals.update(stats["languages"])
        lines.append(
            f"Languages across {span}: "
            + ", ".join(f"{k} {v}" for k, v in totals.most_common())
            + "."
        )
    if not lines:
        lines.append(f"I couldn't find enough in {span} to answer that.")
    return " ".join(lines), list(dict.fromkeys(cited))


def youtube_fetcher(store) -> Callable[[str, int], list[dict]] | None:
    """Live fetch for an approved channel. Not exercised in tests; needs YOUTUBE_API_KEY."""
    from src.collection import YouTubeCollector
    from src.config import setting

    if not setting("YOUTUBE_API_KEY"):
        return None

    def fetch(channel: str, last_n: int) -> list[dict]:
        collector = YouTubeCollector(setting("YOUTUBE_API_KEY"), setting("AUTHOR_SALT"), store)
        try:
            meta, ids = collector.channel(channel, last_n)
            rows: list[dict] = []
            for vid in ids:
                rows += collector.comments(vid, meta["channel_id"], 300, lambda _: None)
            return rows
        finally:
            collector.close()

    return fetch
