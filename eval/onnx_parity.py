"""E5 parity test: torch fp32 vs ONNX fp32 vs ONNX int8 on the VAL split (CONTEXT 5.5, 7 E5).

  python -m eval.onnx_parity            (train env: needs torch for the reference)

Same inputs as runs/v2-ocr/pred_val_ocr.jsonl (predict_cli: val, OCR words aligned to GT tags).
The torch reference runs fp32 on CPU, so all three are measured on the same device with the same
thread count. Latency = one receipt's KIE step (image open + preprocessing + tokenization +
forward + word mapping), OCR excluded, batch 1, after warm-up.

Rule: ship int8 when its entity-F1 drop vs torch fp32 is <= 0.5 points AND it auto-approves at
least as many val receipts as ONNX fp32 at the frozen theta (int8 must not silently switch the
gate's automation off); else ship fp32. Exits non-zero
when the shipped variant itself drops more than that (so `make export` fails).

Writes eval/reports/e5_onnx_parity.md, runs/onnx/pred_val_ocr_*.jsonl, runs/onnx/parity_rows.csv,
appends M3-onnx / M3q rows to eval/results_val.csv, sets `shipped` in models/onnx/export_meta.json
and the `onnx` block of models/model_card.json. Never touches the test split.
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
from PIL import Image
from src.config import load_config
from src.data.loader import iter_split
from src.extraction.assemble import assemble
from src.extraction.dataset import Example, build_example
from src.extraction.kie_model import load_model, load_processor, predict
from src.extraction.onnx_infer import OnnxKie, model_file
from src.validation.gate import GateConfig, run_gate

from eval.run_val import model_rows

SPLIT = "val"
MAX_DROP_PTS = 0.5
OUT_DIR = Path("runs/onnx")
REPORT = Path("eval/reports/e5_onnx_parity.md")
RESULTS = Path("eval/results_val.csv")
CARD = Path("models/model_card.json")
SYSTEMS = {"onnx_fp32": "M3-onnx", "onnx_int8": "M3q"}  # results_val.csv system names


def pctl(xs: list[float], q: float) -> float:
    return float(np.percentile(np.asarray(xs), q))


def run_torch(
    model: Any, proc: Any, exs: list[Example], warmup: int
) -> tuple[list[Any], list[float]]:
    for ex in exs[:warmup]:
        predict(model, proc, [ex], "cpu", batch_size=1)
    preds, ms = [], []
    for ex in exs:
        t0 = time.perf_counter()
        preds.append(predict(model, proc, [ex], "cpu", batch_size=1)[0])
        ms.append((time.perf_counter() - t0) * 1000)
    return preds, ms


def run_onnx(kie: OnnxKie, exs: list[Example], warmup: int) -> tuple[list[Any], list[float]]:
    def one(ex: Example) -> dict[str, Any]:
        with Image.open(ex.image_path) as im:
            p = kie.predict(ex.words, ex.boxes, im)
        return {"doc_id": ex.doc_id, **p}

    for ex in exs[:warmup]:
        one(ex)
    preds, ms = [], []
    for ex in exs:
        t0 = time.perf_counter()
        preds.append(one(ex))
        ms.append((time.perf_counter() - t0) * 1000)
    return preds, ms


def input_check(proc: Any, kie: OnnxKie, exs: list[Example]) -> dict[str, Any]:
    """Our torch-free preprocessing vs the HF processor, on every val example."""
    from src.extraction.kie_model import encode

    ids_bad = box_bad = 0
    pix_diff = 0.0
    for ex in exs:
        ref = encode(proc, ex, with_labels=False)
        with Image.open(ex.image_path) as im:
            got, _ = kie.encode(ex.words, ex.boxes, im)
        ids_bad += not np.array_equal(ref["input_ids"].numpy(), got["input_ids"][0])
        box_bad += not np.array_equal(ref["bbox"].numpy(), got["bbox"][0])
        pix_diff = max(
            pix_diff, float(np.abs(ref["pixel_values"].numpy() - got["pixel_values"][0]).max())
        )
    return {"n": len(exs), "ids_mismatch": ids_bad, "bbox_mismatch": box_bad, "pix_max": pix_diff}


def tag_agreement(a: list[dict[str, Any]], b: list[dict[str, Any]]) -> float:
    same = total = 0
    for x, y in zip(a, b, strict=True):
        same += sum(s == t for s, t in zip(x["tags"], y["tags"], strict=True))
        total += len(x["tags"])
    return same / total if total else float("nan")


def gate_impact(preds: list[dict[str, Any]], gate: GateConfig) -> dict[str, float]:
    """How the frozen confidence threshold θ treats this system's money-field confidences."""
    low = 0
    confs: list[float] = []
    for p in preds:
        _, receipt = assemble(p["doc_id"], p["words"], p["tags"], p["confs"], p["boxes"])
        reasons = run_gate(receipt, gate).reasons
        low += any(r.startswith("LOW_CONFIDENCE") for r in reasons)
        confs += [c for f, c in receipt.confidences.items() if getattr(receipt, f) is not None]
    return {
        "receipts_low_conf": low,
        "money_conf_median": statistics.median(confs) if confs else float("nan"),
        "money_conf_ge_theta": sum(c >= gate.theta for c in confs) / max(len(confs), 1),
    }


def write_jsonl(path: Path, preds: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for p in preds:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")


def metric(rows: list[tuple[str, str, float, int]], name: str) -> float:
    return next(r[2] for r in rows if r[1] == name)


def append_results(rows: list[tuple[str, str, float, int]]) -> None:
    """Replace any earlier M3-onnx / M3q rows, keep every other row and the exact format."""
    keep: list[list[str]] = []
    with RESULTS.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        keep = [r for r in reader if r and r[0] not in SYSTEMS.values()]
    with RESULTS.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(keep)
        for r in rows:
            w.writerow([r[0], r[1], f"{r[2]:.4f}", r[3]])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="runs/v2-ocr/best")
    ap.add_argument("--onnx-dir", default="models/onnx")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--warmup", type=int, default=3)
    ap.add_argument("--one-thread-sample", type=int, default=20)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[union-attr]
    cfg = load_config()
    gate = GateConfig.from_dict(cfg["gate"])
    root = Path(cfg["data"]["root"])
    onnx_dir = Path(a.onnx_dir)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    built = [build_example(r, SPLIT, root, "ocr", cfg) for r in iter_split(root, SPLIT)]
    exs = [e for e in built if e is not None]
    print(f"val examples: {len(exs)}", flush=True)

    torch.set_num_threads(a.threads)
    proc = load_processor(a.model)
    model = load_model(a.model).eval()
    kies = {v: OnnxKie(onnx_dir, v, threads=a.threads) for v in ("fp32", "int8")}

    check = input_check(proc, kies["fp32"], exs)
    print(f"input check: {check}", flush=True)

    preds: dict[str, list[Any]] = {}
    lat: dict[str, list[float]] = {}
    preds["torch_fp32"], lat["torch_fp32"] = run_torch(model, proc, exs, a.warmup)
    print(f"torch fp32 done, p50 {statistics.median(lat['torch_fp32']):.0f} ms", flush=True)
    for v, kie in kies.items():
        preds[f"onnx_{v}"], lat[f"onnx_{v}"] = run_onnx(kie, exs, a.warmup)
        print(f"onnx {v} done, p50 {statistics.median(lat[f'onnx_{v}']):.0f} ms", flush=True)

    # 1-thread latency on a sample (closer to Lambda's ~1.2 vCPU at 2048 MB)
    sample = exs[: a.one_thread_sample]
    lat1: dict[str, list[float]] = {}
    torch.set_num_threads(1)
    _, lat1["torch_fp32"] = run_torch(model, proc, sample, 1)
    for v in ("fp32", "int8"):
        _, lat1[f"onnx_{v}"] = run_onnx(OnnxKie(onnx_dir, v, threads=1), sample, 1)
    print("1-thread sample done", flush=True)

    rows: dict[str, list[tuple[str, str, float, int]]] = {}
    for name, p in preds.items():
        path = OUT_DIR / f"pred_val_ocr_{name}.jsonl"
        write_jsonl(path, p)
        rows[name] = model_rows(SYSTEMS.get(name, name), path, cfg, gate)

    f1 = {k: 100 * metric(r, "entity_f1") for k, r in rows.items()}
    drop = {k: f1["torch_fp32"] - f1[k] for k in ("onnx_fp32", "onnx_int8")}
    auto = {k: metric(r, "auto_approval_rate") for k, r in rows.items()}
    int8_keeps_gate = auto["onnx_int8"] >= auto["onnx_fp32"]
    shipped = "int8" if drop["onnx_int8"] <= MAX_DROP_PTS and int8_keeps_gate else "fp32"
    ok = drop[f"onnx_{shipped}"] <= MAX_DROP_PTS

    sizes = {"torch_fp32": (Path(a.model) / "model.safetensors").stat().st_size / 2**20}
    for v in ("fp32", "int8"):
        sizes[f"onnx_{v}"] = model_file(onnx_dir, v).stat().st_size / 2**20
    agree = {k: tag_agreement(preds["torch_fp32"], preds[k]) for k in ("onnx_fp32", "onnx_int8")}
    impact = {k: gate_impact(p, gate) for k, p in preds.items()}
    n = len(exs)

    # extra rows (latency, size) for the two ONNX systems; quality rows come from model_rows
    extra: list[tuple[str, str, float, int]] = []
    for k, sysname in SYSTEMS.items():
        extra += [
            (sysname, "kie_cpu_latency_ms_p50", statistics.median(lat[k]), n),
            (sysname, "kie_cpu_latency_ms_p90", pctl(lat[k], 90), n),
            (sysname, "kie_cpu_latency_ms_p50_1thread", statistics.median(lat1[k]), len(sample)),
            (sysname, "model_file_mib", sizes[k], 1),
            (sysname, "word_tag_agreement_vs_torch_fp32", agree[k], n),
        ]
    with (OUT_DIR / "parity_rows.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["system", "metric", "value", "n"])
        for r in extra:
            w.writerow([r[0], r[1], f"{r[2]:.4f}", r[3]])
    append_results(rows["onnx_fp32"] + rows["onnx_int8"] + extra)

    # shipped variant -> export_meta.json (OnnxPipeline default) and the model card
    meta_path = onnx_dir / "export_meta.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["shipped"] = shipped
    meta_path.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    card = json.loads(CARD.read_text(encoding="utf-8"))
    card["onnx"] = {
        "shipped_variant": shipped,
        "model_version": f"kie-layoutlmv3-v2-ocr-{shipped}",
        "files": meta["files"],
        "dir": "models/onnx (not committed)",
        "opset": meta["opset"],
        "quantization": "onnxruntime quantize_dynamic, QInt8 weights, MatMul/Gemm only",
        "parity_split": "CORD-v2 validation, 100 receipts, OCR words",
        "entity_f1_pts": {k: round(v, 2) for k, v in f1.items()},
        "f1_drop_vs_torch_fp32_pts": {k: round(v, 2) for k, v in drop.items()},
        "rule": f"ship int8 if F1 drop <= {MAX_DROP_PTS} pt vs torch fp32 and its val "
        "auto-approval at theta is >= ONNX fp32's, else fp32",
        "kie_cpu_latency_ms_p50": {k: round(statistics.median(v), 1) for k, v in lat.items()},
        "threads": a.threads,
        "file_mib": {k: round(v, 1) for k, v in sizes.items()},
        "auto_approval_rate_at_theta": {k: round(v, 4) for k, v in auto.items()},
        "see": "eval/reports/e5_onnx_parity.md",
    }
    CARD.write_text(json.dumps(card, indent=2) + "\n", encoding="utf-8")

    m3_prev = None
    with RESULTS.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["system"] == "M3" and r["metric"] == "entity_f1":
                m3_prev = float(r["value"])

    def row(name: str, label: str) -> str:
        r = rows[name]
        med, p90 = statistics.median(lat[name]), pctl(lat[name], 90)
        speed = statistics.median(lat["torch_fp32"]) / med
        d = "" if name == "torch_fp32" else f"{-drop[name]:+.2f}"
        far = metric(r, "false_accept_rate")
        return (
            f"| {label} | {f1[name]:.2f} | {d} | {100 * metric(r, 'entity_precision'):.2f} | "
            f"{100 * metric(r, 'entity_recall'):.2f} | {metric(r, 'ted_accuracy'):.4f} | "
            f"{metric(r, 'auto_approval_rate'):.2f} | {far:.4f} | {med:.0f} | {p90:.0f} | "
            f"{statistics.median(lat1[name]):.0f} | {speed:.2f}x | {sizes[name]:.1f} |"
        )

    ship_speedup = statistics.median(lat["torch_fp32"]) / statistics.median(lat[f"onnx_{shipped}"])
    lines = [
        "# E5: ONNX export and int8 parity (val)",
        "",
        "Generated by `python -m eval.onnx_parity` (`make export`). Split: **val** only "
        f"(N={n} receipts, OCR words, same inputs as `runs/v2-ocr/pred_val_ocr.jsonl`). "
        f"CPU (i7-13650HX), batch 1, {a.threads} threads for every system, "
        f"{a.warmup} warm-up receipts excluded.",
        "",
        "**Entity F1:** micro F1 over (field, normalized value) pairs against CORD `gt_parse`. "
        "**Δ F1:** change vs torch fp32, in points. **Latency:** one receipt's KIE step on CPU "
        "(image open + preprocessing + tokenization + forward + word mapping; OCR not included). "
        "**Auto-approve / false-accept:** gate decisions at the frozen θ=0.995 "
        "(false-accept = auto-approved receipts whose money fields are wrong).",
        "",
        "| System | Entity F1 | Δ F1 (pt) | Precision | Recall | TED acc | Auto-approve | "
        "False-accept | p50 ms | p90 ms | p50 ms, 1 thread | Speed-up vs torch | File MiB |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|",
        row("torch_fp32", "torch fp32 (CPU), reference"),
        row("onnx_fp32", "ONNX fp32 (M3-onnx)"),
        row("onnx_int8", "ONNX int8 dynamic (M3q)"),
        "",
        f"1-thread column: first {len(sample)} val receipts, closer to Lambda's ~1.2 vCPU.",
        "",
        f"Word-level tag agreement with torch fp32: ONNX fp32 {100 * agree['onnx_fp32']:.2f}%, "
        f"ONNX int8 {100 * agree['onnx_int8']:.2f}%.",
        "",
        "## Preprocessing check (torch-free path vs the HF processor)",
        "",
        f"On all {check['n']} val examples: input_ids differ on {check['ids_mismatch']}, "
        f"token boxes differ on {check['bbox_mismatch']}, pixel_values max |diff| = "
        f"{check['pix_max']:.2e}. `src/extraction/onnx_infer.py` uses `tokenizers` + PIL/numpy "
        "only (no torch, transformers or paddle).",
        "",
        "## Decision",
        "",
        f"Rule (CONTEXT 5.5, plus a gate guard): ship int8 if its F1 drop vs torch fp32 is "
        f"≤ {MAX_DROP_PTS} pt **and** it auto-approves at least as many val receipts as ONNX "
        f"fp32 at the frozen θ; else fp32. int8 drop = {drop['onnx_int8']:.2f} pt; int8 "
        f"auto-approves {round(n * auto['onnx_int8'])} vs fp32 {round(n * auto['onnx_fp32'])} "
        f"→ **shipped: {shipped}** "
        f"(`kie-layoutlmv3-v2-ocr-{shipped}`). E5's latency target (≥ 1.5× faster than torch) "
        f"is **{'met' if ship_speedup >= 1.5 else 'not met'}** for the shipped {shipped} "
        f"({ship_speedup:.2f}× at {a.threads} threads).",
        "",
        "Context: the existing M3 row (GPU, fp16 autocast, `runs/v2-ocr/pred_val_ocr.jsonl`) "
        f"has entity F1 {100 * m3_prev:.2f}."
        if m3_prev is not None
        else "",
        "",
        "## Gate impact (confidence threshold θ)",
        "",
        "The gate holds a receipt when any money field's confidence is below θ "
        f"(θ={gate.theta}, chosen on val with the torch model's confidences, ADR 0007).",
        "",
        "| System | Auto-approved | Held with LOW_CONFIDENCE | Median money-field conf | "
        "Money fields with conf ≥ θ |",
        "|---|---|---|---|---|",
        *(
            f"| {label} | {round(n * metric(rows[k], 'auto_approval_rate'))} / {n} | "
            f"{impact[k]['receipts_low_conf']:.0f} / {n} | "
            f"{impact[k]['money_conf_median']:.4f} | "
            f"{100 * impact[k]['money_conf_ge_theta']:.1f}% |"
            for k, label in (
                ("torch_fp32", "torch fp32"),
                ("onnx_fp32", "ONNX fp32"),
                ("onnx_int8", "ONNX int8"),
            )
        ),
        "",
        *(
            [
                f"**Why not int8:** int8 keeps entity F1 but auto-approves "
                f"{round(n * auto['onnx_int8'])} of {n} val receipts vs "
                f"{round(n * auto['onnx_fp32'])} for fp32. Quantization softens the softmax "
                "confidences below θ, so the gate would hold receipts the fp32 model approves. "
                "Re-tuning θ for int8 would change a frozen setting (ADR 0007), so fp32 ships: "
                "the same decisions as the trained model, still faster than torch. See ADR 0013.",
                "",
            ]
            if not int8_keeps_gate
            else []
        ),
        "Rows for `M3-onnx` (ONNX fp32) and `M3q` (ONNX int8) are in `eval/results_val.csv`.",
        "",
    ]
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    if not ok:
        raise SystemExit(
            f"parity FAILED: shipped {shipped} drops {drop[f'onnx_{shipped}']:.2f} pt "
            f"(> {MAX_DROP_PTS})"
        )
    print(f"parity OK: shipped {shipped}")


if __name__ == "__main__":
    main()
