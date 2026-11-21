"""Fill DynamoDB (Local) with val receipts so the review UI has something to show.

  python scripts/seed_ledger.py --pred runs/v2-ocr/pred_val_ocr.jsonl --limit 40  # real output
  python scripts/seed_ledger.py --demo --limit 40                                 # SYNTHETIC

--demo builds predictions from ground-truth words and deliberately corrupts some totals/subtotals,
so the UI can be developed before a model exists. Those rows are synthetic: never quote metrics
from them. Idempotent: existing doc_ids are skipped. VAL split only.
"""

from __future__ import annotations

import argparse
import json
import os
import random
from pathlib import Path
from typing import Any

from src.config import load_config
from src.data.loader import iter_split
from src.extraction.dataset import build_example, image_file
from src.pipeline import finalize
from src.storage.ledger import LedgerRepository
from src.validation.gate import GateConfig


def demo_predictions(cfg: dict[str, Any], limit: int, rng: random.Random) -> list[dict[str, Any]]:
    root = Path(cfg["data"]["root"])
    out = []
    for row in iter_split(root, "val"):
        ex = build_example(row, "val", root, "gt", cfg)
        if ex is None:
            continue
        words = list(ex.words)
        tags = list(ex.tags)
        confs = [round(rng.uniform(0.9, 0.995), 4) for _ in words]
        if rng.random() < 0.45:  # corrupt one money value: swap two digits or drop one
            idx = [
                i
                for i, t in enumerate(tags)
                if t in ("B-total.total_price", "B-sub_total.subtotal_price")
            ]
            if idx:
                i = rng.choice(idx)
                digits = [c for c in words[i] if c.isdigit()]
                if len(digits) >= 3:
                    j = words[i].index(digits[0])
                    words[i] = words[i][:j] + str((int(digits[0]) % 8) + 1) + words[i][j + 1 :]
                    confs[i] = round(rng.uniform(0.55, 0.8), 4)
        out.append(
            {
                "doc_id": ex.doc_id,
                "words": words,
                "tags": tags,
                "confs": confs,
                "boxes": ex.boxes,
                "truncated": False,
            }
        )
        if len(out) >= limit:
            break
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pred", help="prediction JSONL from predict_cli (val)")
    ap.add_argument("--demo", action="store_true", help="SYNTHETIC rows for UI development")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    if bool(a.pred) == bool(a.demo):
        raise SystemExit("choose exactly one of --pred or --demo")

    cfg = load_config()
    root = Path(cfg["data"]["root"])
    gate_cfg = GateConfig.from_dict(cfg["gate"])
    repo = LedgerRepository(
        endpoint_url=os.environ.get("DYNAMODB_ENDPOINT") or "http://localhost:8001",
        region=os.environ.get("AWS_REGION", "ap-south-1"),
    )
    repo.ensure_tables()

    if a.demo:
        preds = demo_predictions(cfg, a.limit, random.Random(a.seed))
        version = "demo-synthetic"
    else:
        preds = [json.loads(line) for line in Path(a.pred).read_text(encoding="utf-8").splitlines()]
        preds = preds[: a.limit]
        version = f"kie-layoutlmv3-{Path(a.pred).parent.name}"

    added = skipped = 0
    for p in preds:
        out = finalize(p["doc_id"], p, gate_cfg, version)
        ok = repo.put_new(
            p["doc_id"],
            out.receipt,
            out.gate,
            str(image_file(root, "val", p["doc_id"]).resolve()),
            version,
            prediction=p,
        )
        added += ok
        skipped += not ok
    print(f"seeded {added} receipts, skipped {skipped} existing; counts: {repo.counts()}")


if __name__ == "__main__":
    main()
