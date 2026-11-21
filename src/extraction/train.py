"""Fine-tune LayoutLMv3 for CORD KIE. Run in the train env:

  python -m src.extraction.train --run v1-gt  --source gt
  python -m src.extraction.train --run v2-ocr --source ocr

Trains on TRAIN, selects the best epoch on VAL (word-level seqeval F1). Never reads test.
Log: runs/<run>/log.txt; checkpoint: runs/<run>/best (gitignored).
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch
from seqeval.metrics import f1_score
from torch.utils.data import DataLoader

from src.config import load_config
from src.data.loader import iter_split
from src.extraction.dataset import Example, build_example
from src.extraction.kie_model import KieDataset, collate, load_model, load_processor, predict


def examples(split: str, source: str, cfg: dict) -> list[Example]:  # type: ignore[type-arg]
    root = Path(cfg["data"]["root"])
    out = [build_example(r, split, root, source, cfg) for r in iter_split(root, split)]
    return [e for e in out if e is not None]


def val_f1(model, proc, val: list[Example], device: str) -> float:  # type: ignore[no-untyped-def]
    preds = predict(model, proc, val, device)
    y_true = [e.tags for e in val]
    y_pred = [p["tags"] for p in preds]
    return float(f1_score(y_true, y_pred))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--source", choices=["gt", "ocr"], required=True)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--bs", type=int, default=4)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--limit", type=int, default=None, help="debug: cap train/val examples")
    a = ap.parse_args()

    random.seed(a.seed)
    np.random.seed(a.seed)
    torch.manual_seed(a.seed)
    cfg = load_config()
    run_dir = Path("runs") / a.run
    run_dir.mkdir(parents=True, exist_ok=True)
    log = (run_dir / "log.txt").open("a", encoding="utf-8")

    def say(msg: str) -> None:
        line = f"[{time.strftime('%H:%M:%S')}] {msg}"
        print(line, flush=True)
        log.write(line + "\n")
        log.flush()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    say(f"args={vars(a)} device={device}")
    train, val = examples("train", a.source, cfg), examples("val", a.source, cfg)
    if a.limit:
        train, val = train[: a.limit], val[: a.limit]
    say(f"train={len(train)} val={len(val)} source={a.source}")

    proc = load_processor()
    model = load_model().to(device)
    loader = DataLoader(
        KieDataset(train, proc, labels=True),
        batch_size=a.bs,
        shuffle=True,
        collate_fn=collate,
        num_workers=0,
    )
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=0.01)
    total_steps = a.epochs * ((len(loader) + a.accum - 1) // a.accum)
    warm = max(1, int(0.1 * total_steps))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min((s + 1) / warm, max(0.0, (total_steps - s) / max(1, total_steps - warm)))
    )
    scaler = torch.amp.GradScaler(enabled=device == "cuda")
    best, step = -1.0, 0
    for epoch in range(1, a.epochs + 1):
        model.train()
        t0, losses = time.time(), []
        for i, batch in enumerate(loader):
            batch = {k: v.to(device) for k, v in batch.items()}
            with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=device == "cuda"):
                loss = model(**batch).loss / a.accum
            scaler.scale(loss).backward()
            losses.append(loss.item() * a.accum)
            if (i + 1) % a.accum == 0 or i + 1 == len(loader):
                scaler.unscale_(opt)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(opt)
                scaler.update()
                opt.zero_grad(set_to_none=True)
                sched.step()
                step += 1
        msg = f"epoch {epoch}/{a.epochs} loss={np.mean(losses):.4f} time={time.time() - t0:.0f}s"
        if epoch % 2 == 0 or epoch == a.epochs:
            f1 = val_f1(model, proc, val, device)
            msg += f" val_f1={f1:.4f}"
            if f1 > best:
                best = f1
                model.save_pretrained(run_dir / "best")
                proc.save_pretrained(run_dir / "best")
                msg += " *saved*"
        say(msg)
    (run_dir / "result.json").write_text(
        json.dumps({"best_val_f1_word_seqeval": best, "args": vars(a)}), encoding="utf-8"
    )
    say(f"done best_val_f1={best:.4f} peak_vram_mb={torch.cuda.max_memory_allocated() / 2**20:.0f}")


if __name__ == "__main__":
    main()
