"""Sanity ceiling: feed GROUND-TRUTH tags through assemble() and score against gt_parse (val).

If this is far below 100%, the loss is in assembly/grouping, not in the model.
-> eval/reports/oracle_assembly.md
"""

from __future__ import annotations

from pathlib import Path

from src.config import load_config
from src.data.loader import iter_split
from src.extraction.assemble import assemble
from src.extraction.dataset import build_example

from eval.metrics import entity_f1, item_grouping_accuracy, ted_accuracy


def main() -> None:
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    preds, gts = [], []
    for row in iter_split(root, "val"):
        ex = build_example(row, "val", root, "gt", cfg)
        assert ex is not None
        tree, _ = assemble(ex.doc_id, ex.words, ex.tags, [1.0] * len(ex.words), ex.boxes)
        preds.append(tree)
        gts.append(row["ground_truth"]["gt_parse"])
    f1 = entity_f1(preds, gts)
    ted = sum(ted_accuracy(p, g) for p, g in zip(preds, gts, strict=True)) / len(gts)
    grp = item_grouping_accuracy(preds, gts)
    text = (
        "# Oracle assembly check (val, GT tags -> assemble -> compare to gt_parse)\n\n"
        f"- entity F1: {f1['f1']:.4f} (P {f1['precision']:.4f}, R {f1['recall']:.4f})\n"
        f"- TED accuracy: {ted:.4f}\n"
        f"- item grouping accuracy: {grp:.4f}\n"
    )
    Path("eval/reports/oracle_assembly.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
