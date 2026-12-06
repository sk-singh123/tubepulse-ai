import numpy as np
from sklearn.metrics import cohen_kappa_score
from sklearn.cluster import MiniBatchKMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from src.config import INTENTS


def agreement(first: list[dict], second: list[dict]) -> dict:
    other = {r["comment_id"]: r for r in second}
    pairs = [(r, other[r["comment_id"]]) for r in first if r["comment_id"] in other]
    if not pairs:
        raise ValueError("The annotators have no comments in common.")
    kappa = cohen_kappa_score(
        [a["sentiment"] for a, b in pairs], [b["sentiment"] for a, b in pairs]
    )
    return {
        "comments": len(pairs),
        "sentiment_kappa": float(kappa) if np.isfinite(kappa) else None,
        "intent_agreement": {
            i: sum((i in a["intent_labels"]) == (i in b["intent_labels"]) for a, b in pairs)
            / len(pairs)
            for i in INTENTS
        },
        "topic_exact_agreement": sum(
            a.get("requested_topic") == b.get("requested_topic") for a, b in pairs
        )
        / len(pairs),
    }


def active_sample(rows: list[dict], count: int = 100) -> list[dict]:
    pool = sorted(rows, key=lambda r: float(r.get("confidence") or 0))[: max(count, count * 5)]
    if len(pool) <= count:
        return pool
    x = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 4)).fit_transform(
        [r["comment_text"] for r in pool]
    )
    labels = MiniBatchKMeans(n_clusters=count, n_init=3, random_state=42).fit_predict(x)
    seen, selected = set(), []
    for label, row in zip(labels, pool):
        if label not in seen:
            seen.add(label)
            selected.append(row)
    return selected
