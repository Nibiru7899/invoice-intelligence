"""`make eval`: B0 metrics + OCR alignment coverage on the VAL split only -> eval/results_val.csv.

Never reads the test split (CONTEXT 6.4).
"""

from __future__ import annotations

import csv
import statistics
from pathlib import Path

from src.config import load_config
from src.data.loader import iter_split, to_receipt
from src.extraction.align import align, gt_words, ocr_words
from src.extraction.rules_baseline import extract
from src.extraction.schema import Decision, Receipt
from src.ocr.base import OcrResult, cache_path
from src.validation.gate import GateConfig, run_gate

SPLIT = "val"
FIELDS = ("subtotal", "discount", "service", "tax", "total")
OUT = Path("eval/results_val.csv")


def _wrong(pred: Receipt, gt: Receipt) -> bool:
    """Any money field differs from ground truth (None vs None counts as equal)."""
    return any(abs(getattr(pred, f) or 0) != abs(getattr(gt, f) or 0) for f in FIELDS) or (
        (pred.total is None) != (gt.total is None)
    )


def main() -> None:
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    variant = cfg["ocr"]["variant"]
    gate_cfg = GateConfig.from_dict(cfg["gate"])
    hit = dict.fromkeys(FIELDS, 0)
    present = dict.fromkeys(FIELDS, 0)
    n = n_exact = n_auto = n_auto_wrong = n_wrong = n_wrong_caught = 0
    coverages: list[float] = []
    missing = 0
    for row in iter_split(root, SPLIT):
        p = cache_path(Path(cfg["ocr"]["cache_dir"]), variant, row["sha256"])
        if not p.exists():
            missing += 1
            continue
        res = OcrResult.model_validate_json(p.read_text(encoding="utf-8"))
        gt = to_receipt(row["id"], row["ground_truth"]["gt_parse"])
        pred = extract(res, row["id"])
        n += 1
        for f in FIELDS:
            if getattr(gt, f) is not None:
                present[f] += 1
                hit[f] += abs(getattr(pred, f) or 0) == abs(getattr(gt, f))
        wrong = _wrong(pred, gt)
        n_exact += not wrong
        decision = run_gate(pred, gate_cfg).decision
        if wrong:
            n_wrong += 1
            n_wrong_caught += decision == Decision.NEEDS_REVIEW
        if decision == Decision.AUTO_APPROVED:
            n_auto += 1
            n_auto_wrong += wrong
        a = align(
            ocr_words(res),
            gt_words(row["ground_truth"]),
            cfg["alignment"]["iou_min"],
            cfg["alignment"]["text_sim_min"],
        )
        coverages.append(a.coverage)
    if n == 0:
        raise SystemExit(f"no OCR cache for {SPLIT} (variant={variant}); run `make ocr` first")
    rows: list[tuple[str, str, float, int]] = []
    for f in FIELDS:
        rows.append(
            ("B0", f"{f}_exact_match_when_present", hit[f] / max(present[f], 1), present[f])
        )
    rows += [
        ("B0", "receipt_exact_match", n_exact / n, n),
        ("B0", "auto_approval_rate", n_auto / n, n),
        ("B0", "false_accept_rate", (n_auto_wrong / n_auto) if n_auto else float("nan"), n_auto),
        (
            "B0",
            "error_catch_rate",
            (n_wrong_caught / n_wrong) if n_wrong else float("nan"),
            n_wrong,
        ),
        ("align", "gt_word_coverage_mean", statistics.fmean(coverages), n),
        ("align", "receipts_below_85pct_coverage", sum(c < 0.85 for c in coverages) / n, n),
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["system", "metric", "value", "n"])
        for r in rows:
            w.writerow([r[0], r[1], f"{r[2]:.4f}", r[3]])
    print(f"split={SPLIT} ocr_variant={variant} receipts={n} (missing OCR cache: {missing})")
    for r in rows:
        print(f"{r[0]:6s} {r[1]:42s} {r[2]:.4f}  (n={r[3]})")


if __name__ == "__main__":
    main()
