from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
SENTIMENTS = ["positive", "negative", "neutral", "mixed"]
INTENTS = [
    "next_video_request",
    "question",
    "problem_or_confusion",
    "suggestion",
    "praise",
    "criticism",
    "general_discussion",
    "spam",
]
LABELS = {
    "next_video_request": "Next-video requests",
    "question": "Questions",
    "problem_or_confusion": "Points of confusion",
    "suggestion": "Suggestions",
    "praise": "Praise",
    "criticism": "Complaints",
    "general_discussion": "General discussion",
    "spam": "Possible spam",
}


def setting(name: str, default: str = "") -> str:
    return os.getenv(name, default)
