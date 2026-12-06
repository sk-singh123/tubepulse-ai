"""Audience summary: LLM when configured, rule template otherwise, always fact-checked.

Only aggregated counts and up to 8 sample comments (contact details redacted,
no author IDs) are sent to the LLM. Every number in the reply must match a
computed count, or the summary is marked unfaithful.
"""

from __future__ import annotations
import json
import re
from src.config import LABELS
from src.llm import LLMUnavailable, get_provider, redact

SCHEMA = {
    "type": "object",
    "required": [
        "headline",
        "viewers_like",
        "viewers_struggle_with",
        "top_requests",
        "next_video",
        "cited_comment_ids",
    ],
    "additionalProperties": False,
    "properties": {
        "headline": {"type": "string", "maxLength": 300},
        "viewers_like": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
        "viewers_struggle_with": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
        "top_requests": {
            "type": "array",
            "maxItems": 3,
            "items": {
                "type": "object",
                "required": ["topic", "comments"],
                "properties": {"topic": {"type": "string"}, "comments": {"type": "integer"}},
            },
        },
        "next_video": {
            "type": "object",
            "required": ["idea", "why"],
            "properties": {"idea": {"type": "string"}, "why": {"type": "string"}},
        },
        "cited_comment_ids": {"type": "array", "items": {"type": "string"}},
    },
}
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?")


def facts(result: dict) -> dict:
    n = result["analysed_count"] or 1
    intents = result["intents"]
    return {
        "comments_analysed": result["analysed_count"],
        "sentiment": result["sentiment"],
        "languages": result["languages"],
        "intents": {LABELS.get(k, k): v for k, v in intents.items()},
        "question_share_pct": round(100 * intents.get("question", 0) / n),
        "request_share_pct": round(100 * intents.get("next_video_request", 0) / n),
        "top_topics": [
            {"topic": t["name"], "support": t["support"], "requests": t["requests"]}
            for t in result["recommendations"][:5]
        ],
    }


def samples(result: dict, k: int = 8) -> list[dict]:
    """Prefer questions and requests; they say the most about what to make next."""
    useful = {"question", "next_video_request", "problem_or_confusion", "criticism"}
    ranked = sorted(result["comments"], key=lambda c: not useful.intersection(c["intent_labels"]))
    return [{"id": c["comment_id"], "text": redact(c["comment_text"])[:280]} for c in ranked[:k]]


def allowed_numbers(f: dict, sample: list[dict]) -> set[str]:
    """Numbers a faithful summary may contain: every computed count, and digits that
    appear in topic names or quoted comments (e.g. 'Python 3' or 'part 2')."""
    found = set(NUMBER.findall(json.dumps(f)))
    found |= {x + "%" for x in (str(f["question_share_pct"]), str(f["request_share_pct"]))}
    for s in sample:
        found |= set(NUMBER.findall(s["text"]))
    return {x.rstrip("%") for x in found} | found


def check_faithfulness(summary: dict, f: dict, sample: list[dict]) -> dict:
    allowed = allowed_numbers(f, sample)
    text = json.dumps({k: v for k, v in summary.items() if k != "cited_comment_ids"})
    numbers = NUMBER.findall(text)
    bad = [x for x in numbers if x not in allowed and x.rstrip("%") not in allowed]
    ids = {s["id"] for s in sample}
    bad_ids = [i for i in summary.get("cited_comment_ids", []) if i not in ids]
    return {
        "numbers_checked": len(numbers),
        "numbers_not_in_facts": bad,
        "unknown_comment_ids": bad_ids,
        "faithful": not bad and not bad_ids,
        "score": round(1 - len(bad) / len(numbers), 3) if numbers else 1.0,
    }


def rule_summary(f: dict, sample: list[dict]) -> dict:
    top = f["top_topics"][:3]
    likes = (
        []
        if not f["intents"].get("Praise")
        else [f"{f['intents']['Praise']} comments praise the video"]
    )
    struggles = []
    if f["intents"].get("Questions"):
        struggles.append(f"{f['intents']['Questions']} comments ask a question")
    if f["intents"].get("Points of confusion"):
        struggles.append(f"{f['intents']['Points of confusion']} comments say they are stuck")
    idea = top[0] if top else None
    return {
        "headline": f"{f['comments_analysed']} comments analysed; {f['question_share_pct']}% ask "
        f"questions and {f['request_share_pct']}% ask for a next video.",
        "viewers_like": likes,
        "viewers_struggle_with": struggles,
        "top_requests": [{"topic": t["topic"], "comments": t["support"]} for t in top],
        "next_video": {
            "idea": idea["topic"] if idea else "Not enough requests yet",
            "why": f"It ranks first on the demand score, backed by {idea['support']} comments."
            if idea
            else "No topic has more than a handful of comments.",
        },
        "cited_comment_ids": [],
    }


def audience_summary(result: dict, provider=None) -> dict:
    f = facts(result)
    sample = samples(result)
    provider = provider or get_provider()
    meta: dict = {"source": "rules", "provider": provider.name}
    try:
        if provider.name == "none":
            raise LLMUnavailable("no provider")
        reply = provider.complete_json(
            "audience_summary",
            {
                "facts": json.dumps(f, ensure_ascii=False),
                "comments": "\n".join(f"{s['id']}\t{s['text']}" for s in sample),
            },
            SCHEMA,
        )
        summary = reply.data
        meta.update(
            source="llm",
            model=reply.model,
            prompt_version=reply.prompt_version,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            cost_usd=reply.cost_usd,
            latency_ms=reply.latency_ms,
            cached=reply.cached,
        )
        check = check_faithfulness(summary, f, sample)
        if not check["faithful"]:
            # An LLM summary with made-up numbers is worse than none; fall back.
            meta.update(rejected_llm_summary=summary, rejected_because=check)
            summary = rule_summary(f, sample)
            meta["source"] = "rules (llm summary failed the number check)"
    except LLMUnavailable as exc:
        meta["fallback_reason"] = str(exc)
        summary = rule_summary(f, sample)
    return {"summary": summary, "faithfulness": check_faithfulness(summary, f, sample), **meta}
