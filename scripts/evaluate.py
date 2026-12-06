import argparse
import json
from pathlib import Path
from src.inference import BaselineModel
from src.training import metrics, intent_matrix

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="models/baseline.test.json")
    p.add_argument("--model", default="models/baseline.joblib")
    p.add_argument("--transformer", action="store_true")
    a = p.parse_args()
    rows = json.loads(Path(a.data).read_text(encoding="utf-8"))
    if a.transformer:
        from src.transformer import TransformerPredictor

        model = TransformerPredictor(a.model)
    else:
        model = BaselineModel(a.model)
    pred = model.predict([r["comment_text"] for r in rows])
    print(json.dumps(metrics(rows, [r["sentiment"] for r in pred], intent_matrix(pred)), indent=2))
