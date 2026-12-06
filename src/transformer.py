"""Multitask encoder with batched inference and CUDA OOM recovery."""

from pathlib import Path
import json
import torch
from torch import nn
from transformers import AutoModel, AutoTokenizer
from src.config import INTENTS, SENTIMENTS
from src.inference import requested_topic


class MultiTaskModel(nn.Module):
    def __init__(self, encoder):
        super().__init__()
        self.encoder = encoder
        hidden = encoder.config.hidden_size
        self.sentiment = nn.Linear(hidden, len(SENTIMENTS))
        self.intent = nn.Linear(hidden, len(INTENTS))
        self.dropout = nn.Dropout(0.1)

    def forward(self, **tokens):
        h = self.encoder(**tokens).last_hidden_state
        mask = tokens["attention_mask"].unsqueeze(-1)
        pooled = self.dropout((h * mask).sum(1) / mask.sum(1).clamp(min=1))
        return self.sentiment(pooled), self.intent(pooled)


class TransformerPredictor:
    name = "Fine-tuned multilingual transformer (uncalibrated)"

    def __init__(self, path: str):
        root = Path(path)
        self.tokenizer = AutoTokenizer.from_pretrained(root / "encoder", local_files_only=True)
        self.model = MultiTaskModel(
            AutoModel.from_pretrained(root / "encoder", local_files_only=True)
        )
        self.model.load_state_dict(
            torch.load(root / "heads.pt", map_location="cpu", weights_only=True)
        )
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model.to(self.device).eval()
        self.thresholds = (
            json.loads((root / "thresholds.json").read_text())
            if (root / "thresholds.json").exists()
            else [0.5] * len(INTENTS)
        )
        self.batch_size = 16 if self.device == "cuda" else 4

    def predict(self, texts: list[str]) -> list[dict]:
        output: list[dict] = [{} for _ in texts]
        ordered = sorted(enumerate(texts), key=lambda pair: len(pair[1]))
        offset = 0
        while offset < len(ordered):
            batch = ordered[offset : offset + self.batch_size]
            try:
                tokens = self.tokenizer(
                    [t for _, t in batch],
                    padding=True,
                    truncation=True,
                    max_length=256,
                    return_tensors="pt",
                )
                tokens = {k: v.to(self.device, non_blocking=True) for k, v in tokens.items()}
                dtype = (
                    torch.bfloat16
                    if self.device == "cuda" and torch.cuda.is_bf16_supported()
                    else torch.float16
                )
                with (
                    torch.inference_mode(),
                    torch.autocast(
                        device_type=self.device, dtype=dtype, enabled=self.device == "cuda"
                    ),
                ):
                    s, i = self.model(**tokens)
                sp, ip = s.float().softmax(-1).cpu(), i.float().sigmoid().cpu()
                for (index, text), sentiment, intent in zip(batch, sp, ip):
                    output[index] = {
                        "sentiment": SENTIMENTS[int(sentiment.argmax())],
                        "intent_labels": [
                            label
                            for label, p, threshold in zip(INTENTS, intent, self.thresholds)
                            if p >= threshold
                        ]
                        or ["general_discussion"],
                        "confidence": float(sentiment.max()),
                        "request_probability": float(intent[0]),
                        "requested_topic": requested_topic(text),
                    }
                offset += len(batch)
            except torch.cuda.OutOfMemoryError:
                torch.cuda.empty_cache()
                if self.batch_size > 1:
                    self.batch_size = max(1, self.batch_size // 2)
                else:
                    self.device = "cpu"
                    self.model.to("cpu")
        return output
