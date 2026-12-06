"""Convert reviewed Label Studio exports; disagreement stays out of training."""

import argparse
import json
from pathlib import Path
from src.config import SENTIMENTS, INTENTS


def convert(tasks: list[dict]) -> tuple[list[dict], list[dict]]:
    accepted, review = [], []
    for task in tasks:
        labels = []
        for annotation in task.get("annotations", []):
            if annotation.get("was_cancelled"):
                continue
            values = {}
            for result in annotation.get("result", []):
                name, value = result.get("from_name"), result.get("value", {})
                values[name] = value.get("choices", []) if "choices" in value else value.get("text")
            sentiment = values.get("sentiment", [])
            intents = values.get("intent_labels", [])
            if (
                len(sentiment) != 1
                or sentiment[0] not in SENTIMENTS
                or not set(intents) <= set(INTENTS)
            ):
                continue
            if values.get("annotation_status") != ["human_reviewed"]:
                continue
            labels.append(
                {
                    "sentiment": sentiment[0],
                    "intent_labels": sorted(intents),
                    "requested_topic": values.get("requested_topic"),
                    "detected_language": (values.get("detected_language") or ["Unknown"])[0],
                    "annotator": str(annotation.get("completed_by", "unknown")),
                    "annotation_timestamp": annotation.get(
                        "updated_at", annotation.get("created_at", "")
                    ),
                }
            )

        def identity(row):
            return (
                row["sentiment"],
                tuple(row["intent_labels"]),
                row["requested_topic"],
                row["detected_language"],
            )

        if (
            len(labels) >= 2
            and len({r["annotator"] for r in labels}) >= 2
            and len({identity(r) for r in labels}) == 1
        ):
            accepted.append(
                {
                    **task["data"],
                    **labels[0],
                    "annotator": "+".join(r["annotator"] for r in labels),
                    "annotation_status": "human_reviewed",
                }
            )
        else:
            review.append(task)
    return accepted, review


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("input")
    p.add_argument("--output", default="data/processed/reviewed.json")
    args = p.parse_args()
    accepted, pending = convert(json.loads(Path(args.input).read_text(encoding="utf-8")))
    target = Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(accepted, ensure_ascii=False, indent=2), encoding="utf-8")
    target.with_suffix(".needs-review.json").write_text(
        json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Accepted {len(accepted)} independently agreed comments; {len(pending)} need review.")
