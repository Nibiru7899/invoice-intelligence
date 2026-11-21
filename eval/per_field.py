"""Per-field entity F1 on VAL for M2 and M3 -> eval/reports/per_field_val.md.

Shows where the OCR error budget goes: money fields vs names and quantities.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from src.data.loader import iter_split
from src.extraction.assemble import assemble

from eval.metrics import flatten

FIELDS = (
    "total.total_price",
    "sub_total.subtotal_price",
    "sub_total.tax_price",
    "menu.price",
    "menu.cnt",
    "menu.nm",
    "total.cashprice",
    "total.changeprice",
)
SYSTEMS = {"M2": "runs/v1-gt/pred_val_ocr.jsonl", "M3": "runs/v2-ocr/pred_val_ocr.jsonl"}
REPORT = Path("eval/reports/per_field_val.md")


def main() -> None:
    gt = {r["id"]: r["ground_truth"]["gt_parse"] for r in iter_split(Path("data"), "val")}
    out = [
        "# Per-field entity F1 (val, OCR words)",
        "",
        "| field | labelled values | M2 F1 | M3 F1 |",
    ]
    out.append("|---|---|---|---|")
    scores: dict[str, dict[str, float]] = {}
    counts: dict[str, int] = {}
    for name, path in SYSTEMS.items():
        tp: Counter[str] = Counter()
        fp: Counter[str] = Counter()
        fn: Counter[str] = Counter()
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            p = json.loads(line)
            tree, _ = assemble(p["doc_id"], p["words"], p["tags"], p["confs"], p["boxes"])
            a, b = Counter(flatten(tree)), Counter(flatten(gt[p["doc_id"]]))
            for (f, _v), c in (a & b).items():
                tp[f] += c
            for (f, _v), c in (a - b).items():
                fp[f] += c
            for (f, _v), c in (b - a).items():
                fn[f] += c
        scores[name] = {}
        for f in FIELDS:
            denom = 2 * tp[f] + fp[f] + fn[f]
            scores[name][f] = 2 * tp[f] / denom if denom else 0.0
            counts[f] = tp[f] + fn[f]
    for f in FIELDS:
        out.append(f"| `{f}` | {counts[f]} | {scores['M2'][f]:.3f} | {scores['M3'][f]:.3f} |")
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
