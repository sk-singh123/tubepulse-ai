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


def near_duplicate(a: str, b: str, threshold: float) -> bool:
    # ratio() is quadratic, and similar openings ("please make a video on ...") put
    # hundreds of comments in one bucket. Each check below is an upper bound on
    # ratio(), so skipping on them never changes which comments are kept.
    if 2 * min(len(a), len(b)) / (len(a) + len(b)) < threshold:
        return False
    matcher = SequenceMatcher(None, a, b)
    return (
        matcher.real_quick_ratio() >= threshold
        and matcher.quick_ratio() >= threshold
        and matcher.ratio() >= threshold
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
        if any(near_duplicate(text, previous, threshold) for previous in buckets.get(key, [])):
            continue
        buckets.setdefault(key, []).append(text)
        kept.append(
            {**r, "comment_text": clean(r["comment_text"]), "detected_language": language(text)}
        )
    return kept
