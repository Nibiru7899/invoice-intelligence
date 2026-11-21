"""process(image) -> (Receipt, GateResult): the one code path used by the worker, the API and the
seed script. The torch/OCR half loads lazily so `finalize` (prediction -> receipt -> gate) stays
usable in the torch-free env. Never logs receipt text or amounts (PII).
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import structlog

from src.config import load_config
from src.extraction.assemble import assemble
from src.extraction.schema import Decision, GateResult, Receipt
from src.validation.gate import GateConfig, run_gate

log = structlog.get_logger()


@dataclass
class Processed:
    receipt: Receipt
    gate: GateResult
    prediction: dict[str, Any]  # words, boxes (0..1000), tags, confs, truncated
    model_version: str


def with_claim(receipt: Receipt, previous: GateResult, gate_cfg: GateConfig) -> GateResult:
    """Re-run the gate once a claimed amount is attached, keeping pipeline-only holds."""
    gate = run_gate(receipt, gate_cfg)
    extra = [r for r in previous.reasons if r == "TRUNCATED"]
    if not extra:
        return gate
    return GateResult(
        decision=Decision.NEEDS_REVIEW, checks=gate.checks, reasons=[*gate.reasons, *extra]
    )


def finalize(
    doc_id: str, prediction: dict[str, Any], gate_cfg: GateConfig, model_version: str = ""
) -> Processed:
    """Prediction (per-word tags + confidences) -> Receipt -> gate decision.

    A truncated read (more than 512 tokens) is never auto-approved: the bottom of the receipt,
    where the total lives, may be missing (CONTEXT 5.11).
    """
    _, receipt = assemble(
        doc_id, prediction["words"], prediction["tags"], prediction["confs"], prediction["boxes"]
    )
    gate = run_gate(receipt, gate_cfg)
    if prediction.get("truncated"):
        gate = GateResult(
            decision=Decision.NEEDS_REVIEW,
            checks=gate.checks,
            reasons=[*gate.reasons, "TRUNCATED"],
        )
    return Processed(receipt, gate, prediction, model_version)


class Pipeline:
    """Preprocess -> OCR -> LayoutLMv3 -> assemble -> gate. Needs torch + rapidocr."""

    def __init__(self, model_dir: str | Path, cfg: dict[str, Any] | None = None) -> None:
        import torch

        from src.extraction.kie_model import load_model, load_processor
        from src.ocr.rapid import RapidOcrEngine

        self.cfg = cfg or load_config()
        self.gate_cfg = GateConfig.from_dict(self.cfg["gate"])
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.proc = load_processor(str(model_dir))
        self.model = load_model(str(model_dir)).to(self.device)
        self.ocr = RapidOcrEngine()
        self.model_version = f"kie-layoutlmv3-{Path(model_dir).parent.name}-fp32"

    def run(self, image_path: str | Path, doc_id: str | None = None) -> Processed:
        from src.extraction.dataset import ocr_example
        from src.extraction.kie_model import predict
        from src.ocr.base import OcrResult
        from src.preprocess.prep import apply_variant, load_bgr

        path = Path(image_path)
        raw = path.read_bytes()
        sha = hashlib.sha256(raw).hexdigest()
        doc_id = doc_id or sha
        t0 = time.perf_counter()
        img0 = load_bgr(str(path))
        img = apply_variant(img0, self.cfg["ocr"]["variant"])
        lines = self.ocr.read(img)
        t_ocr = time.perf_counter()
        res = OcrResult(
            sha256=sha,
            engine=self.ocr.name,
            variant=self.cfg["ocr"]["variant"],
            width=img.shape[1],
            height=img.shape[0],
            scale=img.shape[1] / img0.shape[1],
            lines=lines,
        )
        ex = ocr_example(doc_id, str(path), res, img0.shape[1], img0.shape[0])
        if ex is None:  # nothing readable: hold it, with an empty receipt
            empty = {"words": [], "boxes": [], "tags": [], "confs": [], "truncated": False}
            out = finalize(doc_id, empty, self.gate_cfg, self.model_version)
        else:
            pred = predict(self.model, self.proc, [ex], self.device)[0]
            out = finalize(doc_id, pred, self.gate_cfg, self.model_version)
        log.info(
            "processed",
            doc_id=doc_id,
            stage="process",
            duration_ms=round((time.perf_counter() - t0) * 1000),
            ocr_ms=round((t_ocr - t0) * 1000),
            model_version=self.model_version,
            decision=out.gate.decision.value,
        )
        return out


def process(image_path: str | Path, pipeline: Pipeline) -> tuple[Receipt, GateResult]:
    """The single entry point: image in, (Receipt, GateResult) out."""
    out = pipeline.run(image_path)
    return out.receipt, out.gate
