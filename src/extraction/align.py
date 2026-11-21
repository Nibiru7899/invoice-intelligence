"""Align OCR words to ground-truth words and transfer GT labels (CONTEXT 5.1).

An OCR word matches a GT word when their boxes overlap enough AND their normalized texts agree
(equal, one contains the other, or small edit distance). One OCR word may match several GT words
(merged "Rp8.000") and the other way round (split "8" ",000"); coverage counts every GT word that
at least one OCR word matched.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from src.ocr.base import OcrResult

Box = tuple[float, float, float, float]  # x0, y0, x1, y1 in ORIGINAL image coordinates


@dataclass(frozen=True)
class Word:
    text: str
    box: Box
    label: str = "O"
    conf: float = 1.0


def norm(text: str) -> str:
    return re.sub(r"[^0-9a-z]", "", text.casefold())


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def text_similar(a: str, b: str, min_sim: float) -> bool:
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na == nb or na in nb or nb in na:
        return True
    return 1 - levenshtein(na, nb) / max(len(na), len(nb)) >= min_sim


def _area(b: Box) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def containment(a: Box, b: Box) -> float:
    """Intersection area / area of the smaller box (handles merged and split words)."""
    iw = min(a[2], b[2]) - max(a[0], b[0])
    ih = min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    small = min(_area(a), _area(b))
    return (iw * ih) / small if small > 0 else 0.0


def gt_words(ground_truth: dict[str, Any]) -> list[Word]:
    """Words from CORD `valid_line`, labelled with the line's category (e.g. 'menu.nm')."""
    out: list[Word] = []
    for line in ground_truth.get("valid_line", []):
        cat = line.get("category", "O")
        for w in line.get("words", []):
            q = w["quad"]
            xs = [q["x1"], q["x2"], q["x3"], q["x4"]]
            ys = [q["y1"], q["y2"], q["y3"], q["y4"]]
            out.append(Word(w["text"], (min(xs), min(ys), max(xs), max(ys)), cat))
    return out


def ocr_words(res: OcrResult) -> list[Word]:
    """Split OCR lines on whitespace; give each word a share of the line box by char count."""
    words: list[Word] = []
    for ln in res.lines:
        xs = [p[0] / res.scale for p in ln.quad]
        ys = [p[1] / res.scale for p in ln.quad]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        toks = ln.text.split()
        if not toks:
            continue
        total_chars = sum(len(t) for t in toks) + (len(toks) - 1)
        cursor = x0
        for t in toks:
            w = (x1 - x0) * len(t) / total_chars
            words.append(Word(t, (cursor, y0, cursor + w, y1), conf=ln.conf))
            cursor += w + (x1 - x0) / total_chars
    return words


def reading_order(words: list[Word]) -> list[Word]:
    """Top-to-bottom rows (clustered by y-centre), left-to-right inside a row."""
    if not words:
        return []
    heights = sorted(w.box[3] - w.box[1] for w in words)
    med_h = heights[len(heights) // 2] or 1.0
    rows: list[list[Word]] = []
    row_y: list[float] = []
    for w in sorted(words, key=lambda x: (x.box[1] + x.box[3]) / 2):
        cy = (w.box[1] + w.box[3]) / 2
        if rows and abs(cy - row_y[-1]) < 0.6 * med_h:
            rows[-1].append(w)
            row_y[-1] = sum((x.box[1] + x.box[3]) / 2 for x in rows[-1]) / len(rows[-1])
        else:
            rows.append([w])
            row_y.append(cy)
    return [w for r in rows for w in sorted(r, key=lambda x: x.box[0])]


@dataclass(frozen=True)
class Alignment:
    words: list[Word]  # OCR words with transferred labels
    gt_total: int
    gt_matched: int

    @property
    def coverage(self) -> float:
        return self.gt_matched / self.gt_total if self.gt_total else 0.0


def align(
    ocr: list[Word], gt: list[Word], overlap_min: float = 0.3, text_sim_min: float = 0.6
) -> Alignment:
    matched_gt: set[int] = set()
    labelled: list[Word] = []
    for ow in ocr:
        best: tuple[float, int] | None = None
        for gi, gw in enumerate(gt):
            ov = containment(ow.box, gw.box)
            if ov < overlap_min or not text_similar(ow.text, gw.text, text_sim_min):
                continue
            matched_gt.add(gi)
            if best is None or ov > best[0]:
                best = (ov, gi)
        label = gt[best[1]].label if best else "O"
        labelled.append(Word(ow.text, ow.box, label, ow.conf))
    return Alignment(labelled, len(gt), len(matched_gt))
