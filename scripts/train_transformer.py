"""Train only on reviewed split files; validation tunes thresholds and early stopping."""

import argparse
import json
import random
import time
from pathlib import Path
import numpy as np
import torch
from sklearn.metrics import f1_score
from transformers import AutoModel, AutoTokenizer, get_linear_schedule_with_warmup
from src.transformer import MultiTaskModel
from src.training import intent_matrix
from src.config import SENTIMENTS


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="distilbert/distilbert-base-multilingual-cased")
    p.add_argument("--train", default="models/baseline.train.json")
    p.add_argument("--validation", default="models/baseline.validation.json")
    p.add_argument("--output", default="models/transformer")
    p.add_argument(
        "--profile",
        choices=["low_vram", "balanced", "maximum_speed", "cpu_fallback"],
        default="balanced",
    )
    p.add_argument("--epochs", type=int, default=5)
    p.add_argument("--resume", action="store_true")
    p.add_argument(
        "--single-task",
        action="store_true",
        help="Train sentiment only for the single-task comparison",
    )
    a = p.parse_args()
    random.seed(42)
    np.random.seed(42)
    torch.manual_seed(42)
    train = json.loads(Path(a.train).read_text(encoding="utf-8"))
    val = json.loads(Path(a.validation).read_text(encoding="utf-8"))
    if {r["video_id"] for r in train} & {r["video_id"] for r in val}:
        raise ValueError("Training and validation contain the same video.")
    if any(r.get("annotation_status") != "human_reviewed" for r in train + val):
        raise ValueError(
            "Transformer experiments require human-reviewed labels. Synthetic fixtures are only for unit tests."
        )
    root = Path(a.output)
    root.mkdir(parents=True, exist_ok=True)
    device = "cuda" if torch.cuda.is_available() and a.profile != "cpu_fallback" else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(a.model)
    model = MultiTaskModel(AutoModel.from_pretrained(a.model)).to(device)
    if a.profile == "low_vram":
        model.encoder.gradient_checkpointing_enable()
    free = torch.cuda.mem_get_info()[0] / 2**30 if device == "cuda" else 0
    batch_size = min(
        {"low_vram": 2, "balanced": 8, "maximum_speed": 16, "cpu_fallback": 2}[a.profile],
        max(1, int(free)) if device == "cuda" else 2,
    )
    accumulation = max(1, 16 // batch_size)
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-5, fused=device == "cuda")
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        0,
        a.epochs
        * max(1, (len(train) + batch_size * accumulation - 1) // (batch_size * accumulation)),
    )
    dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else torch.float16
    scaler = torch.amp.GradScaler("cuda", enabled=device == "cuda" and dtype == torch.float16)
    counts = np.bincount([SENTIMENTS.index(r["sentiment"]) for r in train], minlength=4)
    ce = torch.nn.CrossEntropyLoss(
        weight=torch.tensor(
            len(train) / (4 * np.maximum(counts, 1)), dtype=torch.float, device=device
        )
    )
    yi = intent_matrix(train)
    bce = torch.nn.BCEWithLogitsLoss(
        pos_weight=torch.tensor(
            (len(train) - yi.sum(0)) / np.maximum(yi.sum(0), 1), dtype=torch.float, device=device
        )
    )
    start_epoch, best, stale = 0, -1.0, 0
    if a.resume:
        checkpoint = torch.load(root / "resume.pt", map_location=device, weights_only=False)
        model.load_state_dict(checkpoint["model"])
        optimizer.load_state_dict(checkpoint["optimizer"])
        scheduler.load_state_dict(checkpoint["scheduler"])
        start_epoch, best = checkpoint["epoch"] + 1, checkpoint["best"]

    def tokens(rows):
        return {
            k: v.to(device, non_blocking=True)
            for k, v in tokenizer(
                [r["comment_text"] for r in rows],
                padding=True,
                truncation=True,
                max_length=256,
                return_tensors="pt",
            ).items()
        }

    history = []
    for epoch in range(start_epoch, a.epochs):
        began = time.perf_counter()
        model.train()
        random.shuffle(train)
        optimizer.zero_grad(set_to_none=True)
        batches = [train[i : i + batch_size] for i in range(0, len(train), batch_size)]
        for step, rows in enumerate(batches):
            with torch.autocast(device_type=device, dtype=dtype, enabled=device == "cuda"):
                s, i = model(**tokens(rows))
                loss = ce(
                    s, torch.tensor([SENTIMENTS.index(r["sentiment"]) for r in rows], device=device)
                )
                if not a.single_task:
                    loss = loss + bce(
                        i, torch.tensor(intent_matrix(rows), dtype=torch.float, device=device)
                    )
                loss = loss / accumulation
            scaler.scale(loss).backward()
            if (step + 1) % accumulation == 0 or step == len(batches) - 1:
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
                scaler.step(optimizer)
                scaler.update()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
        model.eval()
        sp, ip = [], []
        with torch.inference_mode():
            for offset in range(0, len(val), batch_size):
                s, i = model(**tokens(val[offset : offset + batch_size]))
                sp.extend(s.argmax(-1).cpu().tolist())
                ip.extend(i.sigmoid().cpu().tolist())
        ip = np.asarray(ip)
        truth = intent_matrix(val)
        thresholds = [
            max(
                np.arange(0.2, 0.81, 0.05),
                key=lambda t: f1_score(truth[:, j], ip[:, j] >= t, zero_division=0),
            )
            for j in range(8)
        ]
        sf = f1_score(
            [SENTIMENTS.index(r["sentiment"]) for r in val], sp, average="macro", zero_division=0
        )
        score = (
            sf
            if a.single_task
            else (sf + f1_score(truth, ip >= thresholds, average="macro", zero_division=0)) / 2
        )
        history.append(
            {
                "epoch": epoch,
                "validation_macro_f1": score,
                "seconds": time.perf_counter() - began,
                "batch_size": batch_size,
                "precision": str(dtype) if device == "cuda" else "fp32",
                "peak_vram": torch.cuda.max_memory_allocated() if device == "cuda" else 0,
            }
        )
        if score > best:
            best, stale = score, 0
            model.encoder.save_pretrained(root / "encoder")
            tokenizer.save_pretrained(root / "encoder")
            torch.save(model.state_dict(), root / "heads.pt")
            (root / "thresholds.json").write_text(json.dumps(thresholds))
        else:
            stale += 1
        torch.save(
            {
                "model": model.state_dict(),
                "optimizer": optimizer.state_dict(),
                "scheduler": scheduler.state_dict(),
                "epoch": epoch,
                "best": best,
            },
            root / "resume.pt",
        )
        (root / "training.json").write_text(json.dumps(history, indent=2))
        print(history[-1])
        if stale >= 2:
            break


if __name__ == "__main__":
    main()
