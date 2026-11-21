"""Training/inference examples: words + normalized boxes (+ BIO tags). No torch here."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.extraction.align import Word, align, gt_words, ocr_words, reading_order
from src.extraction.labels import repair_bio
from src.ocr.base import OcrResult, cache_path


@dataclass
class Example:
    doc_id: str
    words: list[str]
    boxes: list[list[int]]  # [x0, y0, x1, y1] on a 0..1000 scale (LayoutLMv3 convention)
    tags: list[str]  # BIO tags; all "O" when unknown (inference)
    image_path: str
    width: int
    height: int
    meta: dict[str, Any] = field(default_factory=dict)


def norm_box(box: tuple[float, float, float, float], w: int, h: int) -> list[int]:
    x0, y0, x1, y1 = box

    def clip(v: float) -> int:
        return max(0, min(1000, round(v)))

    return [clip(1000 * x0 / w), clip(1000 * y0 / h), clip(1000 * x1 / w), clip(1000 * y1 / h)]


def gt_bio_words(ground_truth: dict[str, Any]) -> list[Word]:
    """GT words in reading order, tagged B-/I- per `valid_line` line."""
    out: list[Word] = []
    for line in ground_truth.get("valid_line", []):
        cat = line.get("category", "O")
        n_value = 0
        for w in line.get("words", []):
            q = w["quad"]
            xs = [q["x1"], q["x2"], q["x3"], q["x4"]]
            ys = [q["y1"], q["y2"], q["y3"], q["y4"]]
            # `is_key` words are the printed LABEL ("Total:", "PB1:"), not the value that
            # gt_parse records, so they are tagged O. Only value words carry the category.
            if cat == "O" or w.get("is_key"):
                tag = "O"
            else:
                tag = f"{'B' if n_value == 0 else 'I'}-{cat}"
                n_value += 1
            out.append(Word(w["text"], (min(xs), min(ys), max(xs), max(ys)), tag))
    return reading_order(out)


def image_file(root: Path, split: str, doc_id: str) -> Path:
    base = root / ("sroie" if split == "sroie" else f"cord/{split}") / "images"
    for ext in ("jpg", "png"):
        if (base / f"{doc_id}.{ext}").exists():
            return base / f"{doc_id}.{ext}"
    raise FileNotFoundError(doc_id)


def build_example(
    row: dict[str, Any], split: str, root: Path, source: str, cfg: dict[str, Any]
) -> Example | None:
    """source='gt': GT words (v1 / M1).  source='ocr': OCR words with GT tags aligned (v2 / M3)."""
    gt = row["ground_truth"]
    size = gt["meta"]["image_size"]
    w, h = int(size["width"]), int(size["height"])
    gt_w = gt_bio_words(gt)
    meta: dict[str, Any] = {}
    if source == "gt":
        words = gt_w
    else:
        p = cache_path(Path(cfg["ocr"]["cache_dir"]), cfg["ocr"]["variant"], row["sha256"])
        if not p.exists():
            return None
        res = OcrResult.model_validate_json(p.read_text(encoding="utf-8"))
        al = align(
            reading_order(ocr_words(res)),
            gt_w,
            cfg["alignment"]["iou_min"],
            cfg["alignment"]["text_sim_min"],
        )
        words = al.words
        meta["coverage"] = al.coverage
    if not words:
        return None
    return Example(
        doc_id=row["id"],
        words=[x.text for x in words],
        boxes=[norm_box(x.box, w, h) for x in words],
        tags=repair_bio([x.label for x in words]),
        image_path=str(image_file(root, split, row["id"])),
        width=w,
        height=h,
        meta=meta,
    )


def ocr_example(
    doc_id: str, image_path: str, res: OcrResult, width: int, height: int
) -> Example | None:
    """Inference example from a fresh OCR result (tags unknown)."""
    words = reading_order(ocr_words(res))
    if not words:
        return None
    return Example(
        doc_id=doc_id,
        words=[x.text for x in words],
        boxes=[norm_box(x.box, width, height) for x in words],
        tags=["O"] * len(words),
        image_path=image_path,
        width=width,
        height=height,
    )


__all__ = ["Example", "build_example", "gt_bio_words", "gt_words", "ocr_example"]
