"""Compare the rule analyser, 3 TF-IDF baselines and (optionally) DistilBERT.

Usage:
  python scripts/run_experiment.py --data data/processed/reviewed.json
  python scripts/run_experiment.py --data ... --transformer models/distilbert
  python scripts/run_experiment.py --data data/fixtures/training.json --allow-synthetic --tag smoke

Scores are macro-F1 with bootstrap 95% intervals on held-out videos and on one
channel the models never saw. Aggregates go to docs/results/experiment_<tag>.json;
per-comment errors (real viewer text) go to data/reports/, which git ignores.
"""

import argparse
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
import joblib

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.evaluation import (  # noqa: E402
    TfidfBaseline,
    TransformerBaseline,
    baselines,
    latency_ms_per_comment,
    score,
)
from src.training import split_dataset  # noqa: E402


def error_summary(errors: list[dict], total: int) -> dict:
    pairs = Counter(
        f"{e['true_sentiment']} -> {e['pred_sentiment']}"
        for e in errors
        if e["true_sentiment"] != e["pred_sentiment"]
    )
    missed, extra = Counter(), Counter()
    for e in errors:
        missed.update(set(e["true_intents"]) - set(e["pred_intents"]))
        extra.update(set(e["pred_intents"]) - set(e["true_intents"]))
    langs = Counter(e["language"] for e in errors)
    return {
        "comments_with_any_error": len(errors),
        "share_with_any_error": round(len(errors) / max(1, total), 3),
        "top_sentiment_confusions": pairs.most_common(5),
        "intents_missed": missed.most_common(),
        "intents_added_wrongly": extra.most_common(),
        "errors_by_language": dict(langs),
    }


def log_mlflow(tag: str, name: str, params: dict, metrics: dict, artifact: Path) -> str | None:
    try:
        import mlflow
    except ImportError:
        return None
    mlflow.set_tracking_uri(Path("mlruns").resolve().as_uri())
    mlflow.set_experiment("tubepulse-" + tag)
    with mlflow.start_run(run_name=name) as run:
        mlflow.log_params(params)
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(artifact))
        return run.info.run_id


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/processed/reviewed.json")
    p.add_argument("--heldout-channel")
    p.add_argument("--transformer", help="Folder written by scripts/train_transformer.py")
    p.add_argument("--allow-synthetic", action="store_true")
    p.add_argument("--tag", default="reviewed")
    p.add_argument("--boot", type=int, default=1000)
    a = p.parse_args()

    rows = json.loads(Path(a.data).read_text(encoding="utf-8"))
    synthetic = all(r.get("provenance") == "synthetic" for r in rows)
    if synthetic and not a.allow_synthetic:
        sys.exit("These are synthetic fixtures. Pass --allow-synthetic for a pipeline smoke test.")
    if not synthetic and any(r.get("annotation_status") != "human_reviewed" for r in rows):
        sys.exit("Every row must be human_reviewed. Run scripts/import_reviewed.py first.")
    heldout = a.heldout_channel or next(
        (r["channel_id"] for r in rows if r.get("heldout_channel")), None
    )
    if heldout is None:
        heldout = sorted({r["channel_id"] for r in rows})[-1]
    splits = split_dataset(rows, holdout_channel=heldout)
    train = splits["train"] + splits["validation"]
    held_videos = splits["test"] + splits["temporal"]
    unseen = splits["heldout_channel"]
    sha = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()

    split_dir = Path("models/splits")
    split_dir.mkdir(parents=True, exist_ok=True)
    for name, part in [
        ("train", splits["train"]),
        ("validation", splits["validation"]),
        ("heldout_videos", held_videos),
        ("heldout_channel", unseen),
    ]:
        (split_dir / f"{name}.json").write_text(json.dumps(part, ensure_ascii=False), "utf-8")

    models = baselines()
    if a.transformer:
        models.append(TransformerBaseline(a.transformer))
    report: dict = {
        "date": time.strftime("%Y-%m-%d %H:%M %z"),
        "data": a.data,
        "synthetic": synthetic,
        "dataset_sha256": sha,
        "heldout_channel": heldout,
        "split_sizes": {
            "train": len(train),
            "train_videos": len({r["video_id"] for r in train}),
            "heldout_videos": len(held_videos),
            "heldout_video_count": len({r["video_id"] for r in held_videos}),
            "heldout_channel": len(unseen),
        },
        "languages_in_heldout_videos": dict(
            Counter(r.get("detected_language") for r in held_videos)
        ),
        "models": {},
    }
    Path("data/reports").mkdir(parents=True, exist_ok=True)
    for model in models:
        model.fit(train)
        videos, channel = score(model, held_videos, a.boot), score(model, unseen, a.boot)
        Path(f"data/reports/errors_{a.tag}_{model.name.split()[0]}.json").write_text(
            json.dumps(videos["errors"] + channel["errors"], ensure_ascii=False, indent=1), "utf-8"
        )
        entry = {
            "heldout_videos": {k: v for k, v in videos.items() if k != "errors"},
            "unseen_channel": {k: v for k, v in channel.items() if k != "errors"},
            "error_summary_heldout_videos": error_summary(videos["errors"], len(held_videos)),
            "cpu_latency": latency_ms_per_comment(model, [r["comment_text"] for r in held_videos]),
        }
        if isinstance(model, TfidfBaseline):
            path = Path(f"models/{model.name.split()[-1]}-{sha[:8]}.joblib")
            joblib.dump(model, path)
            entry["artifact"] = str(path)
        report["models"][model.name] = entry
        artifact = Path(f"data/reports/{a.tag}_{model.name.split()[0]}.json")
        artifact.write_text(json.dumps(entry, indent=2))
        entry["mlflow_run_id"] = log_mlflow(
            a.tag,
            model.name,
            {"model": model.name, "dataset_sha256": sha[:16], "train_rows": len(train), "seed": 42},
            {
                "sentiment_f1_videos": videos["sentiment_macro_f1"]["value"],
                "intent_f1_videos": videos["intent_macro_f1"]["value"],
                "sentiment_f1_channel": channel["sentiment_macro_f1"]["value"],
                "intent_f1_channel": channel["intent_macro_f1"]["value"],
                "cpu_ms_single": entry["cpu_latency"]["single_ms"],
            },
            artifact,
        )

    def headline(m):
        e = report["models"][m]
        return (
            e["heldout_videos"]["sentiment_macro_f1"]["value"]
            + e["heldout_videos"]["intent_macro_f1"]["value"]
        )

    best = max(report["models"], key=headline)
    report["best_on_heldout_videos"] = best
    report["make_transformer_default"] = bool(a.transformer) and best == "distilbert multitask"
    out = Path(f"docs/results/experiment_{a.tag}.json")
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(f"{'model':32} {'sent F1 videos':>22} {'intent F1 videos':>22} {'sent F1 channel':>16}")
    for name, e in report["models"].items():
        sv, iv = e["heldout_videos"]["sentiment_macro_f1"], e["heldout_videos"]["intent_macro_f1"]
        sc = e["unseen_channel"]["sentiment_macro_f1"]
        print(
            f"{name:32} {sv['value']:.3f} [{sv['ci95'][0]:.2f}, {sv['ci95'][1]:.2f}]"
            f"   {iv['value']:.3f} [{iv['ci95'][0]:.2f}, {iv['ci95'][1]:.2f}]   {sc['value']:.3f}"
        )
    print("best on held-out videos:", best, "| wrote", out)
