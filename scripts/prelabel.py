"""Fill the suggested_* columns of the review sheet, and pre-fill the answers.

Uses the LLM from LLM_PROVIDER if a key is set, otherwise the rule analyser.
Suggestions are not labels: rows stay unreviewed until a person marks them.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.config import INTENTS, SENTIMENTS  # noqa: E402
from src.inference import RuleModel  # noqa: E402
from src.labelling import read_sheet, write_sheet  # noqa: E402
from src.llm import LLMUnavailable, get_provider, redact  # noqa: E402

SCHEMA = {
    "type": "object",
    "required": ["labels"],
    "properties": {
        "labels": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["id", "sentiment", "intent_labels"],
                "properties": {
                    "id": {"type": "string"},
                    "sentiment": {"enum": SENTIMENTS},
                    "intent_labels": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"enum": INTENTS},
                    },
                    "requested_topic": {"type": ["string", "null"]},
                },
            },
        }
    },
}


def suggest_llm(batch: list[dict], provider) -> tuple[dict, dict]:
    lines = "\n".join(
        f"{r['comment_id']}\t{redact(r['comment_text']).replace(chr(10), ' ')}" for r in batch
    )
    result = provider.complete_json("prelabel", {"comments": lines}, SCHEMA)
    got = {x["id"]: x for x in result.data["labels"]}
    usage = {
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "cost_usd": result.cost_usd or 0.0,
        "latency_ms": result.latency_ms,
    }
    return got, usage


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sheet", default="data/labels/review.csv")
    p.add_argument("--batch", type=int, default=20)
    a = p.parse_args()
    sheet = read_sheet(Path(a.sheet))
    provider = get_provider()
    rules = RuleModel()
    totals = {"input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "llm_rows": 0, "rule_rows": 0}
    for start in range(0, len(sheet), a.batch):
        batch = [r for r in sheet[start : start + a.batch] if r.get("reviewed", "") == ""]
        got: dict = {}
        if provider.name != "none" and batch:
            try:
                got, usage = suggest_llm(batch, provider)
                for k in ("input_tokens", "output_tokens", "cost_usd"):
                    totals[k] += usage[k]
            except LLMUnavailable as exc:
                print(f"rows {start}-{start + len(batch)}: LLM failed, using rules ({exc})")
        for r in batch:
            s = got.get(r["comment_id"])
            source = f"llm:{provider.name}:{provider.model}" if s else "rules"
            if not s:
                pred = rules.predict([r["comment_text"]])[0]
                s = {
                    "sentiment": pred["sentiment"],
                    "intent_labels": pred["intent_labels"],
                    "requested_topic": pred["requested_topic"],
                }
            totals["llm_rows" if source != "rules" else "rule_rows"] += 1
            r.update(
                suggested_sentiment=s["sentiment"],
                suggested_intents=", ".join(sorted(s["intent_labels"])),
                suggested_topic=s.get("requested_topic") or "",
                suggestion_source=source,
                sentiment=r.get("sentiment") or s["sentiment"],
                intent_labels=r.get("intent_labels") or ", ".join(sorted(s["intent_labels"])),
                requested_topic=r.get("requested_topic") or (s.get("requested_topic") or ""),
            )
    write_sheet(sheet, Path(a.sheet))
    print(totals)
    print(
        "Now review every row: fix sentiment / intent_labels / requested_topic and set "
        "reviewed=yes. Rows left blank are never used for training or testing."
    )
