"""Transparent rule fallback plus optional trained model adapters."""

import re
from functools import lru_cache
from src.config import setting, INTENTS

PATTERNS = {
    "praise": r"\b(great|excellent|love|thanks|thank|helpful|amazing|best|awesome|achha|acha|bahut)\b|अच्छ|धन्यवाद|बहुत बढ़िया|❤️|❤|😍|👍",
    "criticism": r"\b(bad|wrong|boring|terrible|useless|disappoint|poor|hate)\b|गलत|बेकार|👎",
    "next_video_request": r"\b(please|pls|plz|next video|make.*video|tutorial on|banao|bnao|chahiye|cover)\b|बनाइए|बनाओ|वीडियो बन",
    "question": r"\?|\b(how|why|what|where|kaise|can you|could you)\b|कैसे|क्यों|क्या",
    "problem_or_confusion": r"\b(error|confus|stuck|not working|don't understand|samajh nahi|nahi samajh)\b|समझ नहीं|नहीं चल",
    "suggestion": r"\b(should|suggest|try|consider|better if)\b|चाहिए",
    "spam": r"\b(whatsapp|telegram|earn money|giveaway|subscribe to my|crypto profit)\b",
}


def requested_topic(text: str) -> str | None:
    patterns = [
        r"(?:video|tutorial|course|explain|cover)\s+(?:on|about|for)?\s*(.+)",
        r"(?:please|pls|plz)\s+(?:make|teach|explain)?\s*(.+)",
        r"(.+?)\s+(?:par|pe)\s+(?:video|tutorial)",
        r"(.+?)\s+(?:पर|पे)\s+वीडियो",
    ]
    for pattern in patterns:
        m = re.search(pattern, text, re.I)
        if m:
            return re.sub(r"[.!?]+$", "", m[1]).strip()[:140] or None
    return None


class RuleModel:
    name = "Unvalidated language rules"

    def predict(self, texts: list[str]) -> list[dict]:
        result = []
        for text in texts:
            intents = [
                label for label, pattern in PATTERNS.items() if re.search(pattern, text, re.I)
            ]
            pos, neg = "praise" in intents, "criticism" in intents
            sentiment = (
                "mixed" if pos and neg else "positive" if pos else "negative" if neg else "neutral"
            )
            result.append(
                {
                    "sentiment": sentiment,
                    "intent_labels": intents or ["general_discussion"],
                    "confidence": None,
                    "request_probability": None,
                    "requested_topic": requested_topic(text)
                    if "next_video_request" in intents
                    else None,
                }
            )
        return result


class BaselineModel:
    name = "Trained TF-IDF baseline (uncalibrated)"

    def __init__(self, path: str):
        import joblib

        self.bundle = joblib.load(path)  # Only load trusted locally trained files.

    def predict(self, texts: list[str]) -> list[dict]:
        b = self.bundle
        x = b["vectorizer"].transform(texts)
        sentiments = b["sentiment"].predict(x)
        intents = b["intent"].predict(x)
        return [
            {
                "sentiment": str(s),
                "intent_labels": [label for label, selected in zip(INTENTS, row) if selected]
                or ["general_discussion"],
                "requested_topic": requested_topic(t),
                "confidence": None,
                "request_probability": None,
            }
            for t, s, row in zip(texts, sentiments, intents)
        ]


@lru_cache(maxsize=1)
def get_model():
    backend = setting("MODEL_BACKEND", "rules")
    if backend == "baseline":
        return BaselineModel(setting("MODEL_PATH", "models/baseline.joblib"))
    if backend == "transformer":
        from src.transformer import TransformerPredictor

        return TransformerPredictor(setting("MODEL_PATH", "models/transformer"))
    if backend != "rules":
        raise ValueError("MODEL_BACKEND must be rules, baseline or transformer")
    return RuleModel()
