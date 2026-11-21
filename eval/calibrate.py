"""E6 calibration on VAL only: choose theta (money-field confidence threshold) and tol_rel.

Rule (CONTEXT 6.3): maximise auto-approval subject to val false-accept <= 1%. Ties go to the more
conservative setting (higher theta, then smaller tolerance). Also writes the full trade-off curve.
Input: M3 val predictions (runs/v2-ocr/pred_val_ocr.jsonl).
Outputs: eval/theta_curve.csv, eval/reports/e6_calibration.md (+ figure via eval/plot_tradeoff.py)
This script never edits configs/default.yaml: the chosen values are copied there by hand and
frozen before the test split is run.
"""

from __future__ import annotations

import csv
import json
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from src.config import load_config
from src.data.loader import iter_split, to_receipt
from src.extraction.assemble import assemble
from src.extraction.schema import Decision, Receipt
from src.validation.gate import GateConfig, run_gate

from eval.metrics import money_wrong, wilson_ci

PRED = Path("runs/v2-ocr/pred_val_ocr.jsonl")
CURVE = Path("eval/theta_curve.csv")
REPORT = Path("eval/reports/e6_calibration.md")
FA_MAX = 0.01
THETAS = [round(0.50 + 0.01 * i, 2) for i in range(0, 50)] + [0.995, 0.999, 1.01]
TOLS = [Decimal(s) for s in ("0", "0.0025", "0.005", "0.01")]


@dataclass(frozen=True)
class Point:
    theta: float
    tol_rel: Decimal
    n_auto: int
    n_auto_wrong: int
    n: int

    @property
    def auto_rate(self) -> float:
        return self.n_auto / self.n

    @property
    def fa_rate(self) -> float:
        return self.n_auto_wrong / self.n_auto if self.n_auto else 0.0


def load_pairs(pred_path: Path, root: Path) -> list[tuple[Receipt, Receipt]]:
    gt = {r["id"]: r for r in iter_split(root, "val")}
    pairs = []
    for line in pred_path.read_text(encoding="utf-8").splitlines():
        p = json.loads(line)
        _, pred = assemble(p["doc_id"], p["words"], p["tags"], p["confs"], p["boxes"])
        pairs.append((pred, to_receipt(p["doc_id"], gt[p["doc_id"]]["ground_truth"]["gt_parse"])))
    return pairs


def sweep(pairs: list[tuple[Receipt, Receipt]], base: GateConfig) -> list[Point]:
    points = []
    for tol in TOLS:
        for theta in THETAS:
            cfg = GateConfig(base.tol_abs, tol, base.rounding_steps, theta)
            auto = [(p, g) for p, g in pairs if run_gate(p, cfg).decision == Decision.AUTO_APPROVED]
            wrong = sum(money_wrong(p, g) for p, g in auto)
            points.append(Point(theta, tol, len(auto), wrong, len(pairs)))
    return points


def choose(points: list[Point]) -> Point | None:
    ok = [p for p in points if p.fa_rate <= FA_MAX and p.n_auto > 0]
    if not ok:
        return None
    return max(ok, key=lambda p: (p.auto_rate, p.theta, -p.tol_rel))


def main() -> None:
    if not PRED.exists():
        sys.exit(f"missing {PRED}: run predict_cli for the v2 model on val first")
    cfg = load_config()
    base = GateConfig.from_dict(cfg["gate"])
    pairs = load_pairs(PRED, Path(cfg["data"]["root"]))
    points = sweep(pairs, base)
    best = choose(points)
    with CURVE.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["theta", "tol_rel", "n_auto", "n_auto_wrong", "auto_rate", "false_accept_rate"])
        for p in points:
            w.writerow(
                [
                    p.theta,
                    p.tol_rel,
                    p.n_auto,
                    p.n_auto_wrong,
                    f"{p.auto_rate:.4f}",
                    f"{p.fa_rate:.4f}",
                ]
            )
    lines = [
        "# E6 calibration (val only)",
        "",
        f"Rule: maximise auto-approval subject to val false-accept <= {FA_MAX:.0%}; "
        f"ties go to the more conservative setting. N = {len(pairs)} val receipts: noisy.",
        "",
    ]
    if best is None:
        lines.append("**No setting met the false-accept limit.** Do not auto-approve; investigate.")
    else:
        lo, hi = wilson_ci(best.n_auto_wrong, best.n_auto)
        lines += [
            f"**Chosen: theta = {best.theta}, tol_rel = {best.tol_rel}**",
            "",
            f"- auto-approved: {best.n_auto} of {best.n} ({best.auto_rate:.1%})",
            f"- wrong among auto-approved: {best.n_auto_wrong} "
            f"(false-accept {best.fa_rate:.2%}, 95% CI {lo:.1%} to {hi:.1%})",
        ]
    lines += ["", "## Auto-approval vs false-accept at the default tolerance", ""]
    lines += ["| theta | auto-approved | auto-approval | wrong among auto | false-accept |"]
    lines += ["|---|---|---|---|---|"]
    for p in points:
        if p.tol_rel == base.tol_rel and p.theta in (0.5, 0.7, 0.8, 0.9, 0.95, 0.99, 0.999, 1.01):
            cells = [p.theta, p.n_auto, f"{p.auto_rate:.1%}", p.n_auto_wrong, f"{p.fa_rate:.1%}"]
            lines.append("| " + " | ".join(str(c) for c in cells) + " |")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
