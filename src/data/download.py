"""Download CORD-v2 from Hugging Face into data/cord/. Idempotent; logs a checksum manifest.

Layout: data/cord/{split}/images/{idx:04d}.<ext>, data/cord/{split}/gt.jsonl (one JSON per line:
{"id", "sha256", "ground_truth": <parsed dict>}). Data is gitignored.
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
from datasets import Image, load_dataset
from huggingface_hub import snapshot_download

from src.config import load_config

SPLITS = {"train": "train", "validation": "val", "test": "test"}


def _ext(data: bytes) -> str:
    return "png" if data[:8] == b"\x89PNG\r\n\x1a\n" else "jpg"


def _iter_parquet(files: list[Path]) -> Iterator[dict[str, Any]]:
    for f in files:
        pf = pq.ParquetFile(f)
        for batch in pf.iter_batches(batch_size=32):
            yield from batch.to_pylist()


def download_cord(root: Path, repo: str) -> dict[str, int]:
    """Fetch the parquet shards straight into data/_hf (D:, not the C: HF cache), then unpack."""
    counts: dict[str, int] = {}
    raw_dir = root / "_hf" / "cord"
    for hf_split, name in SPLITS.items():
        out = root / "cord" / name
        gt_path = out / "gt.jsonl"
        if gt_path.exists():
            counts[name] = sum(1 for _ in gt_path.open(encoding="utf-8"))
            print(f"[skip] {name}: {counts[name]} rows already present")
            continue
        files = sorted((raw_dir / "data").glob(f"{hf_split}-*.parquet"))
        if not files:  # not fetched by hand: let huggingface_hub do it (can be slow/stall)
            snap = snapshot_download(
                repo, repo_type="dataset", local_dir=raw_dir, allow_patterns=[f"data/{hf_split}-*"]
            )
            files = sorted((Path(snap) / "data").glob(f"{hf_split}-*.parquet"))
        print(f"[fetch] {hf_split}: {len(files)} shard(s)", flush=True)
        (out / "images").mkdir(parents=True, exist_ok=True)
        rows = []
        for i, ex in enumerate(_iter_parquet(files)):
            raw = ex["image"]["bytes"]
            digest = hashlib.sha256(raw).hexdigest()
            doc_id = f"{name}_{i:04d}"
            (out / "images" / f"{doc_id}.{_ext(raw)}").write_bytes(raw)
            rows.append(
                {"id": doc_id, "sha256": digest, "ground_truth": json.loads(ex["ground_truth"])}
            )
        with gt_path.open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        counts[name] = len(rows)
        print(f"[done] {name}: {len(rows)} rows")
    return counts


def download_sroie(root: Path, repo: str, n: int) -> int:
    """First n receipts of the SROIE test split, streamed (no full parquet download)."""
    out = root / "sroie"
    gt_path = out / "gt.jsonl"
    if gt_path.exists():
        return sum(1 for _ in gt_path.open(encoding="utf-8"))
    (out / "images").mkdir(parents=True, exist_ok=True)
    ds = load_dataset(repo, split="test", streaming=True).cast_column("image", Image(decode=False))
    rows = []
    for ex in ds.take(n):
        raw = ex["image"]["bytes"]
        doc_id = f"sroie_{ex['key']}"
        (out / "images" / f"{doc_id}.{_ext(raw)}").write_bytes(raw)
        rows.append(
            {
                "id": doc_id,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "entities": ex["entities"],
                "words": ex["words"],
                "bboxes": ex["bboxes"],
                "image_size": ex["image_size"],
            }
        )
    with gt_path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return len(rows)


SROIE_REPO = "jsdnrs/ICDAR2019-SROIE"  # card says cc-by-4.0 (verify before README)


def main() -> int:
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    counts = download_cord(root, cfg["data"]["cord_repo"])
    print("CORD counts:", counts)
    print("SROIE rows:", download_sroie(root, SROIE_REPO, cfg["data"]["sroie_subset"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
