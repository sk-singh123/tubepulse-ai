"""Turn the reviewed sheet into data/processed/reviewed.json. Unreviewed rows are dropped."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.labelling import import_reviewed, read_sheet  # noqa: E402

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--sheet", default="data/labels/review.csv")
    p.add_argument("--reviewer", required=True, help="Your name or initials, stored per row")
    p.add_argument("--out", default="data/processed/reviewed.json")
    a = p.parse_args()
    rows, summary = import_reviewed(read_sheet(Path(a.sheet)), a.reviewer)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(a.out).with_suffix(".summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
