"""Model comparison on held-out videos and an unseen channel, with bootstrap intervals."""

from __future__ import annotations
import time
from collections import Counter
import numpy as np
from sklearn.base import clone
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.multiclass import OneVsRestClassifier
from sklearn.naive_bayes import MultinomialNB
from sklearn.svm import LinearSVC
from src.config import INTENTS, SENTIMENTS
from src.inference import RuleModel
from src.training import intent_matrix


def sentiment_f1(true: list[str], pred: list[str]) -> float:
    return float(f1_score(true, pred, labels=SENTIMENTS, average="macro", zero_division=0))


def intent_f1(true: np.ndarray, pred: np.ndarray) -> float:
    # Only intents that occur in this sample count; otherwise absent labels add free zeros.
    present = [i for i in range(true.shape[1]) if true[:, i].any() or pred[:, i].any()]
    if not present:
        return 0.0
    return float(f1_score(true[:, present], pred[:, present], average="macro", zero_division=0))


def bootstrap(metric, true, pred, n: int = 1000, seed: int = 42) -> tuple[float, float, float]:
    """Point estimate and 95% percentile interval, resampling comments with replacement."""
    rng = np.random.default_rng(seed)
    true, pred = np.asarray(true), np.asarray(pred)
    size = len(true)
    scores = [metric(true[idx], pred[idx]) for idx in rng.integers(0, size, (n, size))]
    low, high = np.percentile(scores, [2.5, 97.5])
    return round(metric(true, pred), 4), round(float(low), 4), round(float(high), 4)


class TfidfBaseline:
    def __init__(self, name: str, estimator):
        self.name = name
        self.estimator = estimator

    def fit(self, rows: list[dict]) -> "TfidfBaseline":
        self.vectorizer = TfidfVectorizer(
            analyzer="char_wb", ngram_range=(2, 5), max_features=30000, sublinear_tf=True
        )
        x = self.vectorizer.fit_transform([r["comment_text"] for r in rows])
        self.sentiment = clone(self.estimator).fit(x, [r["sentiment"] for r in rows])
        y = intent_matrix(rows)
        # An intent with no positive training example can't be learned; predict 0 for it.
        self.columns = [i for i in range(y.shape[1]) if 0 < y[:, i].sum() < len(rows)]
        self.intent = OneVsRestClassifier(clone(self.estimator)).fit(x, y[:, self.columns])
        return self

    def predict(self, texts: list[str]) -> tuple[list[str], np.ndarray]:
        x = self.vectorizer.transform(texts)
        intents = np.zeros((len(texts), len(INTENTS)), dtype=int)
        if self.columns:
            intents[:, self.columns] = self.intent.predict(x)
        return list(self.sentiment.predict(x)), intents


class RuleBaseline:
    name = "rules (current default)"

    def fit(self, rows):
        return self

    def predict(self, texts):
        out = RuleModel().predict(texts)
        return [o["sentiment"] for o in out], intent_matrix(out)


class TransformerBaseline:
    name = "distilbert multitask"

    def __init__(self, path: str):
        from src.transformer import TransformerPredictor

        self.model = TransformerPredictor(path)

    def fit(self, rows):
        return self

    def predict(self, texts):
        out = self.model.predict(texts)
        return [o["sentiment"] for o in out], intent_matrix(out)


def baselines() -> list:
    return [
        RuleBaseline(),
        TfidfBaseline(
            "tfidf + logistic regression",
            LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42),
        ),
        TfidfBaseline("tfidf + linear svm", LinearSVC(class_weight="balanced", random_state=42)),
        TfidfBaseline("tfidf + naive bayes", MultinomialNB()),
    ]


def latency_ms_per_comment(model, texts: list[str], repeats: int = 3) -> dict:
    """CPU time per comment, one at a time (extension-like) and as one batch (job-like)."""
    sample = texts[:50]
    single = []
    for _ in range(repeats):
        start = time.perf_counter()
        for t in sample:
            model.predict([t])
        single.append((time.perf_counter() - start) / len(sample))
    start = time.perf_counter()
    model.predict(texts)
    batch = (time.perf_counter() - start) / max(1, len(texts))
    return {"single_ms": round(min(single) * 1000, 3), "batch_ms": round(batch * 1000, 4)}


def score(model, rows: list[dict], n_boot: int = 1000) -> dict:
    texts = [r["comment_text"] for r in rows]
    pred_s, pred_i = model.predict(texts)
    true_s, true_i = [r["sentiment"] for r in rows], intent_matrix(rows)
    by_language = {}
    for lang, count in Counter(r.get("detected_language", "Unknown") for r in rows).items():
        idx = [i for i, r in enumerate(rows) if r.get("detected_language", "Unknown") == lang]
        by_language[lang] = {
            "comments": count,
            "sentiment_macro_f1": round(
                sentiment_f1([true_s[i] for i in idx], [pred_s[i] for i in idx]), 4
            ),
            "intent_macro_f1": round(intent_f1(true_i[idx], pred_i[idx]), 4),
        }
    s_point, s_low, s_high = bootstrap(sentiment_f1, true_s, pred_s, n_boot)
    i_point, i_low, i_high = bootstrap(intent_f1, true_i, pred_i, n_boot)
    errors = [
        {
            "comment_id": r["comment_id"],
            "language": r.get("detected_language", "Unknown"),
            "text": r["comment_text"],
            "true_sentiment": true_s[k],
            "pred_sentiment": pred_s[k],
            "true_intents": [INTENTS[j] for j in np.flatnonzero(true_i[k])],
            "pred_intents": [INTENTS[j] for j in np.flatnonzero(pred_i[k])],
        }
        for k, r in enumerate(rows)
        if true_s[k] != pred_s[k] or not np.array_equal(true_i[k], pred_i[k])
    ]
    return {
        "comments": len(rows),
        "sentiment_macro_f1": {"value": s_point, "ci95": [s_low, s_high]},
        "intent_macro_f1": {"value": i_point, "ci95": [i_low, i_high]},
        "sentiment_confusion": {
            "labels": SENTIMENTS,
            "matrix": confusion_matrix(true_s, pred_s, labels=SENTIMENTS).tolist(),
        },
        "by_language": by_language,
        "errors": errors,
    }
