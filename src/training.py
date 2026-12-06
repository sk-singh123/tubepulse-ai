"""Leakage-aware baseline experiments; never select a model on the test split."""

from pathlib import Path
import hashlib
import json
import time
import joblib
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.svm import LinearSVC
from sklearn.naive_bayes import MultinomialNB
from sklearn.multiclass import OneVsRestClassifier
from sklearn.model_selection import GroupShuffleSplit
from sklearn.metrics import (
    classification_report,
    confusion_matrix,
    hamming_loss,
    f1_score,
    accuracy_score,
)
from src.config import INTENTS, SENTIMENTS
from src.preprocessing import deduplicate


def split_dataset(rows: list[dict], seed: int = 42, holdout_channel: str | None = None):
    rows = deduplicate(rows)
    holdout = [r for r in rows if r["channel_id"] == holdout_channel]
    rest = [r for r in rows if r["channel_id"] != holdout_channel]
    videos = sorted(
        {r["video_id"] for r in rest},
        key=lambda v: max(r.get("published_at", "") for r in rest if r["video_id"] == v),
    )
    if len(videos) < 7:
        raise ValueError(
            "At least seven distinct videos are needed for grouped training, validation, test and temporal splits."
        )
    temporal_ids = set(videos[-max(1, round(len(videos) * 0.15)) :])
    temporal = [r for r in rest if r["video_id"] in temporal_ids]
    rest = [r for r in rest if r["video_id"] not in temporal_ids]
    groups = [r["video_id"] for r in rest]
    train, other = next(
        GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=seed).split(rest, groups=groups)
    )
    val_idx, test_idx = next(
        GroupShuffleSplit(n_splits=1, test_size=0.5, random_state=seed).split(
            other, groups=[groups[i] for i in other]
        )
    )
    return {
        "train": [rest[i] for i in train],
        "validation": [rest[other[i]] for i in val_idx],
        "test": [rest[other[i]] for i in test_idx],
        "temporal": temporal,
        "heldout_channel": holdout,
    }


def intent_matrix(rows):
    return np.array([[int(label in r["intent_labels"]) for label in INTENTS] for r in rows])


def metrics(rows, sentiment, intent):
    ys = [r["sentiment"] for r in rows]
    yi = intent_matrix(rows)
    return {
        "sentiment": classification_report(
            ys, sentiment, labels=SENTIMENTS, output_dict=True, zero_division=0
        ),
        "accuracy": accuracy_score(ys, sentiment),
        "confusion_matrix": confusion_matrix(ys, sentiment, labels=SENTIMENTS).tolist(),
        "sentiment_label_order": SENTIMENTS,
        "intent_micro_f1": f1_score(yi, intent, average="micro", zero_division=0),
        "intent_macro_f1": f1_score(yi, intent, average="macro", zero_division=0),
        "intent_per_label": classification_report(
            yi, intent, target_names=INTENTS, output_dict=True, zero_division=0
        ),
        "hamming_loss": hamming_loss(yi, intent),
    }


def train_baseline(rows, output: Path, holdout_channel=None):
    if any(r.get("annotation_status") not in {"human_reviewed", "synthetic_fixture"} for r in rows):
        raise ValueError("Use reviewed labels; validation and test must not contain pseudo-labels.")
    splits = split_dataset(rows, holdout_channel=holdout_channel)
    train, val = splits["train"], splits["validation"]
    v = TfidfVectorizer(
        analyzer="char_wb", ngram_range=(2, 5), min_df=1, max_features=30000, sublinear_tf=True
    )
    x = v.fit_transform([r["comment_text"] for r in train])
    xv = v.transform([r["comment_text"] for r in val])
    results, best, best_score = {}, None, -1.0
    for name, estimator in [
        ("logistic", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
        ("svm", LinearSVC(class_weight="balanced", random_state=42)),
        ("naive_bayes", MultinomialNB()),
    ]:
        from sklearn.base import clone

        start = time.perf_counter()
        sentiment = clone(estimator).fit(x, [r["sentiment"] for r in train])
        intent = OneVsRestClassifier(clone(estimator)).fit(x, intent_matrix(train))
        report = metrics(val, sentiment.predict(xv), intent.predict(xv))
        report["training_seconds"] = time.perf_counter() - start
        results[name] = report
        score = (report["sentiment"]["macro avg"]["f1-score"] + report["intent_macro_f1"]) / 2
        if score > best_score:
            best_score = score
            best = {"vectorizer": v, "sentiment": sentiment, "intent": intent, "name": name}
    output.parent.mkdir(parents=True, exist_ok=True)
    assert best is not None
    joblib.dump(best, output)
    report = {
        "provenance": "synthetic smoke test"
        if all(r.get("provenance") == "synthetic" for r in rows)
        else "human-reviewed experiment",
        "dataset_sha256": hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        "seed": 42,
        "selected_on": "validation",
        "selected": best["name"],
        "validation": results,
        "splits": {
            k: {"comments": len(vv), "videos": len({r["video_id"] for r in vv})}
            for k, vv in splits.items()
        },
        "model_bytes": output.stat().st_size,
    }
    for name in ["test", "temporal", "heldout_channel"]:
        sample = splits[name]
        if sample:
            xx = v.transform([r["comment_text"] for r in sample])
            start = time.perf_counter()
            report[name] = metrics(
                sample, best["sentiment"].predict(xx), best["intent"].predict(xx)
            )
            report[name]["inference_seconds"] = time.perf_counter() - start
    output.with_suffix(".metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, sample in splits.items():
        output.with_suffix(f".{name}.json").write_text(
            json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return report
