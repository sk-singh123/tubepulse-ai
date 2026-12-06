import argparse
import json
from pathlib import Path
from src.annotation import active_sample

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/raw/comments.json")
    p.add_argument("--output", default="data/interim/annotation.json")
    p.add_argument("--count", type=int, default=100)
    a = p.parse_args()
    rows = json.loads(Path(a.input).read_text(encoding="utf-8"))
    selected = active_sample(rows, a.count)
    target = Path(a.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps([{"data": r} for r in selected], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Exported {len(selected)} tasks. Assign each to two reviewers in Label Studio.")
