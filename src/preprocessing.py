import html
import re
import unicodedata
from difflib import SequenceMatcher


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", html.unescape(text))).strip()


def language(text: str) -> str:
    devanagari = bool(re.search(r"[\u0900-\u097f]", text))
    latin = bool(re.search(r"[a-zA-Z]", text))
    hinglish = bool(
        re.search(
            r"\b(bhai|bahut|achha|acha|samajh|nahi|karo|banao|kaise|hai|hindi|chahiye|samjh|krdo|bnao)\b",
            text.lower(),
        )
    )
    return (
        "Hinglish"
        if (devanagari and latin) or hinglish
        else "Hindi"
        if devanagari
        else "English"
        if latin
        else "Unknown"
    )


def deduplicate(rows: list[dict], threshold: float = 0.94) -> list[dict]:
    kept: list[dict] = []
    seen: set[str] = set()
    buckets: dict[str, list[str]] = {}
    for r in rows:
        text = clean(r["comment_text"]).lower()
        if not text or r["comment_id"] in seen:
            continue
        seen.add(r["comment_id"])
        key = text[:12]
        if any(
            SequenceMatcher(None, text, previous).ratio() >= threshold
            for previous in buckets.get(key, [])
        ):
            continue
        buckets.setdefault(key, []).append(text)
        kept.append(
            {**r, "comment_text": clean(r["comment_text"]), "detected_language": language(text)}
        )
    return kept
