"""E1: run the gate on GROUND-TRUTH parses of train+val -> eval/reports/e1_gt_gate.md.

Success (CONTEXT 7): >= 85% of GT receipts pass or are correctly 'uncheckable'.
Every failure is listed with its numbers; classification goes in eval/e1_classification.yaml.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

import yaml
from src.config import load_config
from src.data.loader import iter_split, to_receipt
from src.extraction.schema import CheckStatus, Decision, Receipt
from src.validation.gate import GateConfig, run_gate

SPLITS = ("train", "val")
CLASS_FILE = Path("eval/e1_classification.yaml")
REPORT = Path("eval/reports/e1_gt_gate.md")


def categorize(reasons: list[str]) -> str:
    if not reasons:
        return "pass"
    if set(reasons) <= {"UNCHECKABLE", "MISSING_TOTAL"}:
        # No total labelled in the ground truth => nothing to verify => correctly uncheckable
        return "uncheckable"
    if "MISSING_TOTAL" in reasons:
        return "missing_total_and_fail"
    first = reasons[0].split("_")[0]
    return f"fail_{first}"


def audit(root: Path, cfg: GateConfig) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for split in SPLITS:
        for raw in iter_split(root, split):
            r: Receipt = to_receipt(raw["id"], raw["ground_truth"]["gt_parse"])
            g = run_gate(r, cfg)
            rows.append(
                {
                    "id": raw["id"],
                    "cat": categorize(g.reasons),
                    "decision": g.decision,
                    "reasons": g.reasons,
                    "variants": [c.variant for c in g.checks if c.variant],
                    "n_items": len(r.items),
                    "receipt": r,
                }
            )
    return rows


def render(rows: list[dict[str, Any]], cfg: GateConfig) -> str:
    n = len(rows)
    cats = Counter(r["cat"] for r in rows)
    ok = cats["pass"] + cats["uncheckable"]
    classes: dict[str, str] = {}
    if CLASS_FILE.exists():
        classes = yaml.safe_load(CLASS_FILE.read_text(encoding="utf-8")) or {}
    out = [
        "# E1: accounting gate on ground-truth parses (train + val)",
        "",
        f"Config: tol_abs={cfg.tol_abs}, tol_rel={cfg.tol_rel}, "
        f"rounding_steps={cfg.rounding_steps}",
        "",
        f"**N = {n}.** Pass or uncheckable: **{ok} ({100 * ok / n:.1f}%)** (target >= 85%).",
        "",
        "| outcome | receipts | % |",
        "|---|---|---|",
    ]
    out += [f"| {k} | {v} | {100 * v / n:.1f} |" for k, v in sorted(cats.items())]
    vc = Counter(v for r in rows for v in r["variants"])
    out += [
        "",
        "## Formula variants that passed (CONTEXT 5.4)",
        "",
        "| variant | uses |",
        "|---|---|",
    ]
    out += [f"| {k} | {v} |" for k, v in vc.most_common()]
    fails = [r for r in rows if r["cat"] not in ("pass", "uncheckable")]
    out += ["", f"## Failures ({len(fails)})", ""]
    out += ["| id | outcome | reasons | class (manual) |", "|---|---|---|---|"]
    for r in fails:
        cls = classes.get(r["id"], "UNCLASSIFIED")
        out.append(f"| {r['id']} | {r['cat']} | {'; '.join(r['reasons'])} | {cls} |")
    unclassified = sum(1 for r in fails if r["id"] not in classes)
    by_class = Counter(classes.get(r["id"], "UNCLASSIFIED") for r in fails)
    out += ["", "### Failure classes", "", "| class | receipts |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in by_class.most_common()]
    out += ["", f"Unclassified failures: {unclassified}", ""]
    ap = sum(1 for r in rows if r["decision"] == Decision.AUTO_APPROVED)
    out += [f"GT auto-approve ceiling (CONTEXT 6.4): {ap}/{n} = {100 * ap / n:.1f}%", ""]
    na = Counter(c for r in rows for c in ("C2", "C3", "C4", "C5") if _applicable(r, c))
    out += ["Check applicability: " + ", ".join(f"{k}={v}" for k, v in sorted(na.items())), ""]
    return "\n".join(out)


def _applicable(row: dict[str, Any], name: str) -> bool:
    cfg = GateConfig()
    g = run_gate(row["receipt"], cfg)
    return any(c.name == name and c.status != CheckStatus.NA for c in g.checks)


def main() -> None:
    c = load_config()
    cfg = GateConfig.from_dict(c["gate"])
    rows = audit(Path(c["data"]["root"]), cfg)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(render(rows, cfg), encoding="utf-8")
    print(REPORT.read_text(encoding="utf-8").split("## Failures")[0])


if __name__ == "__main__":
    main()
