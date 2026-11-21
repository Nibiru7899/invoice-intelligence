"""Write per-word predictions to JSONL (the contract between the train env and the eval env).

  python -m src.extraction.predict_cli --model runs/v2-ocr/best --split val --source ocr \
      --out runs/v2-ocr/pred_val_ocr.jsonl

The test split is refused unless --allow-test is passed (only `make eval-final` does that).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch

from src.config import load_config
from src.data.loader import iter_split
from src.extraction.dataset import build_example
from src.extraction.kie_model import load_model, load_processor, predict


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--split", choices=["train", "val", "test"], default="val")
    ap.add_argument("--source", choices=["gt", "ocr"], required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--allow-test", action="store_true")
    a = ap.parse_args()
    if a.split == "test" and not a.allow_test:
        raise SystemExit("refusing to touch the test split (use make eval-final)")
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    device = "cuda" if torch.cuda.is_available() else "cpu"
    exs = [build_example(r, a.split, root, a.source, cfg) for r in iter_split(root, a.split)]
    exs = [e for e in exs if e is not None]
    model = load_model(a.model).to(device)
    preds = predict(model, load_processor(a.model), exs, device)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as f:
        for p in preds:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")
    print(f"wrote {len(preds)} predictions to {out} (device={device})")


if __name__ == "__main__":
    main()
