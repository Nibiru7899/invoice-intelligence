"""E10 expense-claim simulation on VAL (SIMULATED claims; no real claim data exists).

For every val receipt we attach one honest claim (= the ground-truth total) and one bad claim
(padded or mistyped, generated with a fixed seed), run the frozen gate (theta, tol from
configs/default.yaml, never tuned here) on the M3 prediction, and count:
- honest claims cleared without a person (auto-approved),
- honest claims wrongly flagged by C6 (the model misread the total),
- bad claims caught (held) vs missed (auto-approved: the dangerous case),
- "totals right": predicted total equals the true total (what a reviewer gets pre-filled).

Output: eval/reports/e10_claims_sim.md
"""

from __future__ import annotations

import random
from pathlib import Path

from src.config import load_config
from src.extraction.schema import CheckStatus, Decision, Receipt
from src.validation.gate import GateConfig, run_gate

from eval.calibrate import PRED, load_pairs
from eval.metrics import wilson_ci

REPORT = Path("eval/reports/e10_claims_sim.md")
SEED = 42


def bad_claim(total: int, rng: random.Random) -> tuple[str, int]:
    """One plausible wrong claim. Every kind is guaranteed to differ from the total."""
    kind = rng.choice(["pad_10pct", "round_up", "extra_zero", "digit_swap", "add_item"])
    if kind == "pad_10pct":
        return kind, total + max(1000, total // 10)
    if kind == "round_up":
        return kind, (total // 10000 + 1) * 10000 + (10000 if total % 10000 == 0 else 0)
    if kind == "extra_zero":
        return kind, total * 10
    if kind == "digit_swap":
        s = str(total)
        for i in range(len(s) - 1):
            if s[i] != s[i + 1]:
                swapped = int(s[:i] + s[i + 1] + s[i] + s[i + 2 :])
                if swapped != total:
                    return kind, swapped
        return "pad_10pct", total + max(1000, total // 10)
    return kind, total + rng.choice([5000, 12000, 25000])


def c6_failed(r: Receipt, cfg: GateConfig) -> bool:
    return any(c.name == "C6" and c.status == CheckStatus.FAIL for c in run_gate(r, cfg).checks)


def pct(k: int, n: int) -> str:
    lo, hi = wilson_ci(k, n)
    return f"{k} / {n} ({k / n:.1%}; 95% CI {lo:.1%} to {hi:.1%})" if n else "0 / 0"


def main() -> None:
    cfg = load_config()
    gate_cfg = GateConfig.from_dict(cfg["gate"])
    pairs = [(p, g) for p, g in load_pairs(PRED, Path(cfg["data"]["root"])) if g.total is not None]
    rng = random.Random(SEED)
    n = len(pairs)
    totals_right = sum(p.total == g.total for p, g in pairs)
    honest_auto = honest_flag = bad_caught = bad_missed = 0
    by_kind: dict[str, list[int]] = {}
    for pred, gt in pairs:
        assert gt.total is not None
        honest = pred.model_copy(update={"claimed": gt.total})
        if run_gate(honest, gate_cfg).decision == Decision.AUTO_APPROVED:
            honest_auto += 1
        honest_flag += c6_failed(honest, gate_cfg)
        kind, amount = bad_claim(gt.total, rng)
        bad = pred.model_copy(update={"claimed": amount})
        held = run_gate(bad, gate_cfg).decision == Decision.NEEDS_REVIEW
        caught_by_c6 = c6_failed(bad, gate_cfg)
        bad_caught += held
        bad_missed += not held
        k = by_kind.setdefault(kind, [0, 0, 0])
        k[0] += 1
        k[1] += held
        k[2] += caught_by_c6
    lines = [
        "# E10 expense-claim simulation (val, SIMULATED claims)",
        "",
        "No real expense claims exist for CORD. Each val receipt gets one honest claim (the true",
        "total) and one bad claim (padded or mistyped, seed 42). The gate settings are the frozen",
        "ones from configs/default.yaml (theta, tolerance); nothing was tuned on these results.",
        f"System: M3 (LayoutLMv3 v2, OCR words). N = {n} val receipts with a labelled total.",
        "",
        "| measure | result |",
        "|---|---|",
        f"| totals right (predicted total = true total) | {pct(totals_right, n)} |",
        f"| no total read by the model (C6 can't run; held as MISSING_TOTAL) | "
        f"{pct(sum(p.total is None for p, _ in pairs), n)} |",
        f"| honest claims cleared with no person | {pct(honest_auto, n)} |",
        f"| honest claims flagged as mismatched (model misread total) | {pct(honest_flag, n)} |",
        f"| bad claims held for a person | {pct(bad_caught, n)} |",
        f"| bad claims auto-approved (missed) | {pct(bad_missed, n)} |",
        "",
        "## Bad claims by kind",
        "",
        "| kind | count | held | flagged by C6 specifically |",
        "|---|---|---|---|",
    ]
    for kind, (cnt, held, c6) in sorted(by_kind.items()):
        lines.append(f"| {kind} | {cnt} | {held} | {c6} |")
    lines += [
        "",
        "Plain English: a bad claim can only slip through if the model misreads the total as",
        "exactly the wrong claimed amount AND every other check and confidence passes.",
        "Honest claims that get flagged are cases where the model read the total wrong: the",
        "reviewer sees both numbers side by side.",
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
