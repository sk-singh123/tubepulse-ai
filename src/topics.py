from collections import Counter
from datetime import datetime, timezone
import math
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.cluster import AgglomerativeClustering
from src.config import setting

ELIGIBLE = {"next_video_request", "question", "problem_or_confusion", "suggestion", "criticism"}


def group_topics(rows: list[dict]) -> list[dict]:
    candidates = [
        r
        for r in rows
        if ELIGIBLE.intersection(r["intent_labels"]) and "spam" not in r["intent_labels"]
    ]
    if not candidates:
        return []
    texts = [r.get("requested_topic") or r["comment_text"] for r in candidates]
    method = setting("TOPIC_BACKEND", "lexical")
    if method == "semantic" and len(texts) >= 5:
        from src.semantic import cluster

        labels = cluster(texts)
    elif len(texts) > 1:
        try:
            x = TfidfVectorizer(
                analyzer="char_wb", ngram_range=(3, 5), max_features=12000
            ).fit_transform(texts)
            # Bounded sample avoids quadratic clustering memory for large datasets.
            from sklearn.cluster import MiniBatchKMeans

            if len(texts) > 1500:
                labels = MiniBatchKMeans(
                    n_clusters=min(80, max(2, len(texts) // 40)), random_state=42, n_init=3
                ).fit_predict(x)
            else:
                labels = AgglomerativeClustering(
                    n_clusters=None, distance_threshold=0.7, metric="cosine", linkage="average"
                ).fit_predict(x.toarray())
        except ValueError:
            labels = np.arange(len(texts))
    else:
        labels = [0]
    groups: dict[int, list[dict]] = {}
    for i, (r, label) in enumerate(zip(candidates, labels)):
        # HDBSCAN outliers remain separate, never one fabricated topic.
        key = int(label) if label >= 0 else -(i + 1)
        groups.setdefault(key, []).append(r)
    now = datetime.now(timezone.utc)
    result = []
    for label, members in groups.items():
        recent, previous, recency = 0, 0, []
        for r in members:
            try:
                date = datetime.fromisoformat(r["published_at"].replace("Z", "+00:00"))
                days = max(0, (now - date).days)
                recency.append(math.exp(-days / 90))
                recent += days < 30
                previous += 30 <= days < 60
            except (ValueError, KeyError, TypeError):
                recency.append(0)
        viewers = {r.get("author_hash") for r in members if r.get("author_hash")}
        requests = sum("next_video_request" in r["intent_labels"] for r in members)
        probabilities = [
            r["request_probability"] for r in members if r.get("request_probability") is not None
        ]
        confidences = [r["confidence"] for r in members if r.get("confidence") is not None]
        name = Counter(
            r.get("requested_topic") or r["comment_text"][:90] for r in members
        ).most_common(1)[0][0]
        result.append(
            {
                "topic_id": str(label),
                "name": name,
                "support": len(members),
                "unique_viewers": len(viewers),
                "requests": requests,
                "likes": sum(min(25, r.get("likes", 0)) for r in members),
                "replies": sum(min(10, r.get("replies", 0)) for r in members),
                "questions": sum("question" in r["intent_labels"] for r in members),
                "confusion": sum("problem_or_confusion" in r["intent_labels"] for r in members),
                "recency": float(np.mean(recency)),
                "recent_comments": recent,
                "previous_comments": previous,
                "growth": (recent - previous) / previous if previous else None,
                "request_probability": float(np.mean(probabilities)) if probabilities else None,
                "confidence": float(np.mean(confidences)) if confidences else None,
                "examples": [
                    {"text": r["comment_text"], "comment_id": r["comment_id"]} for r in members[:3]
                ],
                "timeline": dict(Counter(r.get("published_at", "")[:7] for r in members)),
            }
        )
    return rank_topics(result)


def rank_topics(topics: list[dict], weights: dict | None = None) -> list[dict]:
    weights = weights or {
        "support": 0.20,
        "requests": 0.20,
        "unique_viewers": 0.15,
        "likes": 0.05,
        "replies": 0.05,
        "recency": 0.10,
        "questions": 0.07,
        "confusion": 0.06,
        "growth": 0.04,
        "request_probability": 0.04,
        "confidence": 0.04,
    }
    maxima = {k: max([max(0, t.get(k) or 0) for t in topics] + [1]) for k in weights}
    for t in topics:
        available = {k: w for k, w in weights.items() if t.get(k) is not None}
        denom = sum(available.values()) or 1
        t["score"] = round(
            100 * sum(w * max(0, t[k]) / maxima[k] for k, w in available.items()) / denom, 2
        )
        t["score_components"] = {k: round(max(0, t[k]) / maxima[k], 4) for k in available}
        t["explanation"] = (
            f"Supported by {t['support']} analysed comments from {t['unique_viewers']} identifiable anonymous viewers, including {t['requests']} requests and {t['questions']} questions. Likes are capped per comment."
        )
        t["caution"] = (
            "Small sample: treat this as an idea to investigate."
            if t["support"] < 5
            else "This is evidence from commenters, not a prediction of views."
        )
    return sorted(topics, key=lambda t: t["score"], reverse=True)
