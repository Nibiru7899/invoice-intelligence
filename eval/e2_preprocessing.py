"""E2: does preprocessing help OCR? Val only. -> eval/reports/e2_preprocessing.md

Recall = share of ground-truth words (normalized, >=2 chars) found as a substring of the receipt's
OCR text. Text-only, so it is independent of any box transform (crop/resize).
Prerequisite: `python -m src.ocr.run_cache --variant <v> --splits val` for each variant.
"""

from __future__ import annotations

import statistics
from pathlib import Path

from src.config import load_config
from src.data.loader import iter_split
from src.extraction.align import gt_words, norm
from src.ocr.base import OcrResult, cache_path
from src.preprocess.prep import VARIANTS

REPORT = Path("eval/reports/e2_preprocessing.md")


def main() -> None:
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    cache_dir = Path(cfg["ocr"]["cache_dir"])
    rows = list(iter_split(root, "val"))
    out = [
        "# E2: preprocessing vs OCR word recall (val)",
        "",
        "Recall: share of ground-truth words (>= 2 normalized chars) that appear in the OCR text.",
        "Latency is OCR time per image on CPU (RapidOCR / ONNX Runtime).",
        "",
        "| variant | receipts | word recall | median latency (ms) | p95 latency (ms) |",
        "|---|---|---|---|---|",
    ]
    for variant in VARIANTS:
        recalls: list[float] = []
        lat: list[float] = []
        for row in rows:
            p = cache_path(cache_dir, variant, row["sha256"])
            if not p.exists():
                continue
            res = OcrResult.model_validate_json(p.read_text(encoding="utf-8"))
            blob = "".join(norm(ln.text) for ln in res.lines)
            gts = [norm(w.text) for w in gt_words(row["ground_truth"])]
            gts = [g for g in gts if len(g) >= 2]
            if gts:
                recalls.append(sum(g in blob for g in gts) / len(gts))
            lat.append(res.duration_ms)
        if not recalls:
            out.append(f"| {variant} | 0 | (not run) | | |")
            continue
        p95 = sorted(lat)[int(0.95 * (len(lat) - 1))]
        out.append(
            f"| {variant} | {len(recalls)} | {statistics.fmean(recalls):.4f} | "
            f"{statistics.median(lat):.0f} | {p95:.0f} |"
        )
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
