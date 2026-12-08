"""`make eval`: all systems on the VAL split only -> eval/results_val.csv.

B0 (regex) reads the OCR cache. M1/M2/M3 read prediction files written by
`python -m src.extraction.predict_cli` (see PROGRESS). Never reads the test split.

Systems (CONTEXT 6.2): M1 = v1 model on GT words, M2 = v1 model on OCR words,
M3 = v2 model (trained on aligned OCR) on OCR words.
"""

from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path
from typing import Any

from src.config import load_config
from src.data.loader import iter_split, to_receipt
from src.extraction.align import align, gt_words, ocr_words
from src.extraction.assemble import assemble
from src.extraction.rules_baseline import extract
from src.extraction.schema import Decision, Receipt
from src.ocr.base import OcrResult, cache_path
from src.validation.gate import GateConfig, run_gate

from eval.metrics import (
    MONEY_FIELDS,
    entity_f1,
    item_grouping_accuracy,
    money_wrong,
    ted_accuracy,
    wilson_ci,
)

SPLIT = "val"
OUT = Path("eval/results_val.csv")
PRED_FILES = {
    "M1": "runs/v1-gt/pred_val_gt.jsonl",
    "M2": "runs/v1-gt/pred_val_ocr.jsonl",
    "M3": "runs/v2-ocr/pred_val_ocr.jsonl",
    # written by `make export` (eval/onnx_parity.py): ONNX fp32 and dynamic int8 on CPU
    "M3-onnx": "runs/onnx/pred_val_ocr_onnx_fp32.jsonl",
    "M3q": "runs/onnx/pred_val_ocr_onnx_int8.jsonl",
}
# latency / size rows for M3-onnx and M3q, measured by eval/onnx_parity.py
EXTRA_ROWS = Path("runs/onnx/parity_rows.csv")
Row = tuple[str, str, float, int]


def gate_rows(system: str, preds: list[Receipt], gts: list[Receipt], gate: GateConfig) -> list[Row]:
    n = len(preds)
    n_auto = n_auto_wrong = n_wrong = n_caught = 0
    for p, g in zip(preds, gts, strict=True):
        wrong = money_wrong(p, g)
        auto = run_gate(p, gate).decision == Decision.AUTO_APPROVED
        n_wrong += wrong
        n_caught += wrong and not auto
        n_auto += auto
        n_auto_wrong += auto and wrong
    lo, hi = wilson_ci(n_auto_wrong, n_auto)
    nan = float("nan")
    return [
        (system, "receipt_exact_match", 1 - n_wrong / n, n),
        (system, "auto_approval_rate", n_auto / n, n),
        (system, "false_accept_rate", n_auto_wrong / n_auto if n_auto else nan, n_auto),
        (system, "false_accept_ci95_lo", lo, n_auto),
        (system, "false_accept_ci95_hi", hi, n_auto),
        (system, "error_catch_rate", n_caught / n_wrong if n_wrong else nan, n_wrong),
    ]


def b0_rows(cfg: dict[str, Any], gate: GateConfig) -> list[Row]:
    root, variant = Path(cfg["data"]["root"]), cfg["ocr"]["variant"]
    hit = dict.fromkeys(MONEY_FIELDS, 0)
    present = dict.fromkeys(MONEY_FIELDS, 0)
    preds: list[Receipt] = []
    gts: list[Receipt] = []
    covs: list[float] = []
    for row in iter_split(root, SPLIT):
        p = cache_path(Path(cfg["ocr"]["cache_dir"]), variant, row["sha256"])
        res = OcrResult.model_validate_json(p.read_text(encoding="utf-8"))
        gt = to_receipt(row["id"], row["ground_truth"]["gt_parse"])
        pred = extract(res, row["id"])
        preds.append(pred)
        gts.append(gt)
        for f in MONEY_FIELDS:
            if getattr(gt, f) is not None:
                present[f] += 1
                hit[f] += abs(getattr(pred, f) or 0) == abs(getattr(gt, f))
        al = align(
            ocr_words(res),
            gt_words(row["ground_truth"]),
            cfg["alignment"]["iou_min"],
            cfg["alignment"]["text_sim_min"],
        )
        covs.append(al.coverage)
    rows: list[Row] = [
        ("B0", f"{f}_exact_match_when_present", hit[f] / max(present[f], 1), present[f])
        for f in MONEY_FIELDS
    ]
    rows += gate_rows("B0", preds, gts, gate)
    rows.append(("align", "gt_word_coverage_mean", statistics.fmean(covs), len(covs)))
    rows.append(
        (
            "align",
            "receipts_below_85pct_coverage",
            sum(c < 0.85 for c in covs) / len(covs),
            len(covs),
        )
    )
    return rows


def model_rows(system: str, pred_path: Path, cfg: dict[str, Any], gate: GateConfig) -> list[Row]:
    gt_rows = {r["id"]: r for r in iter_split(Path(cfg["data"]["root"]), SPLIT)}
    trees: list[dict[str, Any]] = []
    gt_trees: list[dict[str, Any]] = []
    preds: list[Receipt] = []
    gts: list[Receipt] = []
    truncated = 0
    for line in pred_path.read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        gt = gt_rows[p["doc_id"]]["ground_truth"]["gt_parse"]
        tree, receipt = assemble(p["doc_id"], p["words"], p["tags"], p["confs"], p["boxes"])
        trees.append(tree)
        gt_trees.append(gt)
        preds.append(receipt)
        gts.append(to_receipt(p["doc_id"], gt))
        truncated += bool(p.get("truncated"))
    n = len(trees)
    f1 = entity_f1(trees, gt_trees)
    ted = statistics.fmean(ted_accuracy(a, b) for a, b in zip(trees, gt_trees, strict=True))
    rows: list[Row] = [
        (system, "entity_f1", f1["f1"], n),
        (system, "entity_precision", f1["precision"], n),
        (system, "entity_recall", f1["recall"], n),
        (system, "ted_accuracy", ted, n),
        (system, "item_grouping_accuracy", item_grouping_accuracy(trees, gt_trees), n),
        (system, "truncated_receipts", float(truncated), n),
    ]
    return rows + gate_rows(system, preds, gts, gate)


def main() -> None:
    cfg = load_config()
    gate = GateConfig.from_dict(cfg["gate"])
    rows = b0_rows(cfg, gate)
    for system, path in PRED_FILES.items():
        p = Path(path)
        if p.exists():
            rows += model_rows(system, p, cfg, gate)
        else:
            print(f"[skip] {system}: {path} not found")
    if EXTRA_ROWS.exists():
        with EXTRA_ROWS.open(encoding="utf-8", newline="") as f:
            rows += [
                (r["system"], r["metric"], float(r["value"]), int(r["n"]))
                for r in csv.DictReader(f)
            ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["system", "metric", "value", "n"])
        for r in rows:
            w.writerow([r[0], r[1], f"{r[2]:.4f}", r[3]])
    print(f"split={SPLIT} theta={gate.theta} tol_rel={gate.tol_rel}")
    for r in rows:
        print(f"{r[0]:6s} {r[1]:38s} {r[2]:.4f}  (n={r[3]})")


if __name__ == "__main__":
    main()
