import argparse
import json
from pathlib import Path
from src.training import train_baseline

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/fixtures/training.json")
    p.add_argument("--output", default="models/baseline.joblib")
    p.add_argument("--holdout-channel")
    args = p.parse_args()
    report = train_baseline(
        json.loads(Path(args.data).read_text(encoding="utf-8")),
        Path(args.output),
        args.holdout_channel,
    )
    print(json.dumps(report, indent=2))
