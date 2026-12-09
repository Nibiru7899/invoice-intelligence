"""`make eval-final`: the ONE scoring run on the CORD-v2 TEST split -> eval/results.csv.

Run once per model family, by the human (AGENTS 9). Same metrics and frozen gate settings as
`make eval` (eval/run_val.py), so test numbers are directly comparable to val.

Systems:
- B0: regex rules on the cached OCR (no model).
- M3-onnx: the shipped model (LayoutLMv3 v2, ONNX fp32, CPU), the one the Lambda runs.
- T: Textract AnalyzeExpense, scored only if all 100 responses are in eval/textract_cache/.

Refuses to overwrite: if eval/results.csv already holds test rows for a system, that system is
skipped unless --force is given (and the forced rerun is recorded with its own git SHA).
"""

from __future__ import annotations

import argparse
import csv
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image
from src.config import load_config
from src.data.loader import iter_split
from src.extraction.dataset import build_example
from src.extraction.onnx_infer import OnnxKie
from src.extraction.schema import Receipt
from src.validation.gate import GateConfig

import eval.run_val as rv
from eval.metrics import MONEY_FIELDS

SPLIT = "test"
OUT = Path("eval/results.csv")
PRED = Path("runs/onnx/pred_test_ocr_onnx_fp32.jsonl")
FIELDS = ["system", "metric", "value", "n", "split", "git_sha", "run_at"]


def git_sha() -> str:
    sha = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True)
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    return sha.stdout.strip() + ("-dirty" if dirty.stdout.strip() else "")


def predict_test(cfg: dict[str, Any], threads: int) -> list[float]:
    """Run the shipped ONNX fp32 model on the test OCR words; write PRED; return latencies."""
    import json

    root = Path(cfg["data"]["root"])
    exs = [
        e for e in (build_example(r, SPLIT, root, "ocr", cfg) for r in iter_split(root, SPLIT)) if e
    ]
    kie = OnnxKie("models/onnx", "fp32", threads=threads)
    PRED.parent.mkdir(parents=True, exist_ok=True)
    ms: list[float] = []
    with PRED.open("w", encoding="utf-8") as f:
        for ex in exs:
            t0 = time.perf_counter()
            with Image.open(ex.image_path) as im:
                p = kie.predict(ex.words, ex.boxes, im)
            ms.append((time.perf_counter() - t0) * 1000)
            f.write(json.dumps({"doc_id": ex.doc_id, **p}, ensure_ascii=False) + "\n")
    print(f"M3-onnx: {len(exs)} test receipts predicted", flush=True)
    return ms


def textract_rows(cfg: dict[str, Any], gate: GateConfig) -> list[rv.Row] | None:
    from eval.textract_baseline import CACHE, load_receipts

    root = Path(cfg["data"]["root"])
    rows_raw = list(iter_split(root, SPLIT))
    if not all((CACHE / f"{r['sha256']}.json").exists() for r in rows_raw):
        print("[skip] T: Textract cache incomplete (not run)")
        return None
    preds = load_receipts(root)
    gts = {r["id"]: rv.to_receipt(r["id"], r["ground_truth"]["gt_parse"]) for r in rows_raw}
    ids = [r["id"] for r in rows_raw]
    out: list[rv.Row] = []
    for f in MONEY_FIELDS:
        present = [i for i in ids if getattr(gts[i], f) is not None]
        hit = sum(abs(getattr(preds[i], f) or 0) == abs(getattr(gts[i], f)) for i in present)
        out.append(("T", f"{f}_exact_match_when_present", hit / max(len(present), 1), len(present)))
    p_list: list[Receipt] = [preds[i] for i in ids]
    return out + rv.gate_rows("T", p_list, [gts[i] for i in ids], gate)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--threads", type=int, default=4)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    cfg = load_config()
    gate = GateConfig.from_dict(cfg["gate"])
    rv.SPLIT = SPLIT  # run_val's scorers read the module-level split

    done: set[str] = set()
    if OUT.exists():
        with OUT.open(encoding="utf-8", newline="") as f:
            done = {r["system"] for r in csv.DictReader(f) if r["split"] == SPLIT}

    rows: list[rv.Row] = []
    if a.force or "B0" not in done:
        rows += rv.b0_rows(cfg, gate)
    if a.force or "M3-onnx" not in done:
        ms = predict_test(cfg, a.threads)
        rows += rv.model_rows("M3-onnx", PRED, cfg, gate)
        rows.append(("M3-onnx", "kie_cpu_latency_ms_p50", statistics.median(ms), len(ms)))
    if a.force or "T" not in done:
        rows += textract_rows(cfg, gate) or []
    if not rows:
        print("nothing to do: every system already has test rows (use --force to rerun)")
        return

    sha, now = git_sha(), datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    new = not OUT.exists()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(FIELDS)
        for r in rows:
            w.writerow([r[0], r[1], f"{r[2]:.4f}", r[3], SPLIT, sha, now])
    print(f"split={SPLIT} theta={gate.theta} git={sha}")
    for r in rows:
        print(f"{r[0]:8s} {r[1]:38s} {r[2]:.4f}  (n={r[3]})")


if __name__ == "__main__":
    main()
