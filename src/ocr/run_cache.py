"""Run OCR over splits and cache results as data/ocr_cache/<variant>/<sha256>.json.

Usage: python -m src.ocr.run_cache [--variant resize1280] [--splits train val test sroie]
                                   [--limit N]
Never logs OCR text (receipts are PII): only doc ids, counts and timings.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from src.config import load_config
from src.ocr.base import OcrResult, cache_path
from src.preprocess.prep import apply_variant, load_bgr


def _rows(root: Path, split: str) -> list[dict[str, str]]:
    base = root / ("sroie" if split == "sroie" else f"cord/{split}")
    with (base / "gt.jsonl").open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def _image_path(root: Path, split: str, doc_id: str) -> Path:
    base = root / ("sroie" if split == "sroie" else f"cord/{split}") / "images"
    for ext in ("jpg", "png"):
        p = base / f"{doc_id}.{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(doc_id)


def run(variant: str, splits: list[str], limit: int | None) -> None:
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    cache_dir = Path(cfg["ocr"]["cache_dir"])
    from src.ocr.rapid import RapidOcrEngine

    engine = RapidOcrEngine()
    for split in splits:
        rows = _rows(root, split)[:limit]
        done = skipped = 0
        t_split = time.perf_counter()
        for row in rows:
            out = cache_path(cache_dir, variant, row["sha256"])
            if out.exists():
                skipped += 1
                continue
            img0 = load_bgr(str(_image_path(root, split, row["id"])))
            img = apply_variant(img0, variant)
            t0 = time.perf_counter()
            lines = engine.read(img)
            ms = (time.perf_counter() - t0) * 1000
            res = OcrResult(
                sha256=row["sha256"],
                engine=engine.name,
                variant=variant,
                width=img.shape[1],
                height=img.shape[0],
                scale=img.shape[1] / img0.shape[1],
                lines=lines,
                duration_ms=ms,
            )
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(res.model_dump_json(), encoding="utf-8")
            done += 1
            if done % 25 == 0:
                print(f"[{split}] {done} done, last={ms:.0f}ms", flush=True)
        print(
            f"[{split}] variant={variant} done={done} skipped={skipped} "
            f"elapsed={time.perf_counter() - t_split:.0f}s",
            flush=True,
        )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="resize1280")
    ap.add_argument("--splits", nargs="+", default=["train", "val", "test", "sroie"])
    ap.add_argument("--limit", type=int, default=None)
    a = ap.parse_args()
    run(a.variant, a.splits, a.limit)


if __name__ == "__main__":
    main()
