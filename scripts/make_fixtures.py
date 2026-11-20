"""Pick 5 representative CORD receipts and save their ground-truth parse (no images) as fixtures.

Run once: python scripts/make_fixtures.py. Output: tests/fixtures/<kind>.json (small, committed).
"""

from __future__ import annotations

import json
from pathlib import Path

from src.data.loader import iter_split, normalize_gt_parse, to_receipt
from src.extraction.schema import CheckStatus, Decision
from src.validation.gate import GateConfig, run_gate

OUT = Path("tests/fixtures")
CFG = GateConfig()


def main() -> None:
    picks: dict[str, dict[str, object]] = {}
    for split in ("train", "val"):
        for row in iter_split(Path("data"), split):
            gt = row["ground_truth"]["gt_parse"]
            r = to_receipt(row["id"], gt)
            g = run_gate(r, CFG)
            ok = g.decision == Decision.AUTO_APPROVED
            norm = normalize_gt_parse(gt)
            checks = {c.name: c.status for c in g.checks}
            kinds = {
                "simple": ok
                and not r.tax
                and not r.service
                and not norm["void_menu"]
                and r.subtotal is None
                and len(r.items) in (3, 4, 5),
                "tax_service": ok and bool(r.tax) and bool(r.service) and r.subtotal is not None,
                "void_menu": bool(norm["void_menu"]),
                "single_item_dict": ok and isinstance(gt.get("menu"), dict),
                "no_subtotal": ok
                and r.subtotal is None
                and bool(r.tax)
                and checks["C4"] == CheckStatus.PASS,
            }
            for kind, hit in kinds.items():
                if hit and kind not in picks:
                    picks[kind] = {"id": row["id"], "gt_parse": gt}
    OUT.mkdir(parents=True, exist_ok=True)
    for kind, payload in picks.items():
        (OUT / f"{kind}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1))
        print("saved", kind, payload["id"])
    missing = {"simple", "tax_service", "void_menu", "single_item_dict", "no_subtotal"} - set(picks)
    if missing:
        raise SystemExit(f"could not find: {missing}")


if __name__ == "__main__":
    main()
