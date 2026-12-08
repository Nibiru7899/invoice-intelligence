"""LayoutLMv3 KIE on ONNX Runtime, CPU: what Lambda runs (CONTEXT 5.5, ADR 0002).

No torch, transformers or paddle here (the Lambda image must not contain them). The HF
processor is replaced by:
  - `tokenizers` with the exported tokenizer.json (word -> sub-tokens, truncation to 512),
  - PIL + numpy for LayoutLMv3ImageProcessor (resize to 224 bilinear, rescale, normalize).
Word-level contract is the same as `kie_model.predict`: one tag + one softmax confidence per
input word, taken from its first sub-token; `truncated` when a word got no token.
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import structlog
from PIL import Image

from src.config import load_config
from src.pipeline import Processed, finalize
from src.validation.gate import GateConfig

log = structlog.get_logger()

MAX_LEN = 512
NO_BOX = (0, 0, 0, 0)  # cls/sep/pad box (tokenizer_config.json)
DEFAULT_VARIANT = "int8"


@dataclass(frozen=True)
class ImageSpec:
    """The parts of processor_config.json that LayoutLMv3ImageProcessor uses."""

    height: int = 224
    width: int = 224
    resample: int = 2  # PIL.Image.BILINEAR
    rescale_factor: float = 1 / 255
    mean: tuple[float, float, float] = (0.5, 0.5, 0.5)
    std: tuple[float, float, float] = (0.5, 0.5, 0.5)

    @classmethod
    def from_processor_config(cls, cfg: dict[str, Any]) -> ImageSpec:
        ip = cfg.get("image_processor", cfg)
        size = ip["size"]
        rescale = float(ip.get("rescale_factor", 1 / 255)) if ip.get("do_rescale", True) else 1.0
        mean, std = (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
        if ip.get("do_normalize", True):
            m, s = ip["image_mean"], ip["image_std"]
            mean = (float(m[0]), float(m[1]), float(m[2]))
            std = (float(s[0]), float(s[1]), float(s[2]))
        return cls(
            height=int(size["height"]),
            width=int(size["width"]),
            resample=int(ip.get("resample", 2)),
            rescale_factor=rescale,
            mean=mean,
            std=std,
        )


def normalize_box(box: Sequence[float], width: int, height: int) -> list[int]:
    """Pixel box [x0, y0, x1, y1] -> LayoutLMv3's 0..1000 scale, clipped (same as norm_box)."""
    x0, y0, x1, y1 = box

    def clip(v: float) -> int:
        return max(0, min(1000, round(v)))

    return [
        clip(1000 * x0 / width),
        clip(1000 * y0 / height),
        clip(1000 * x1 / width),
        clip(1000 * y1 / height),
    ]


def pixel_values(image: Image.Image, spec: ImageSpec = ImageSpec()) -> np.ndarray:
    """RGB image -> float32 [1, 3, H, W], exactly as the HF PIL image processor does it."""
    img = image.convert("RGB").resize((spec.width, spec.height), resample=spec.resample)
    arr = np.asarray(img, dtype=np.float32) * np.float32(spec.rescale_factor)
    mean = np.asarray(spec.mean, dtype=np.float32)
    std = np.asarray(spec.std, dtype=np.float32)
    arr = (arr - mean) / std
    return np.ascontiguousarray(arr.transpose(2, 0, 1)[None], dtype=np.float32)


def token_boxes(word_ids: Sequence[int | None], boxes: Sequence[Sequence[int]]) -> np.ndarray:
    """One box per token: its word's box, or [0,0,0,0] for special tokens. int64 [1, S, 4]."""
    out = [list(boxes[w]) if w is not None else list(NO_BOX) for w in word_ids]
    return np.asarray(out, dtype=np.int64).reshape(1, len(word_ids), 4)


def first_subtoken_tags(
    word_ids: Sequence[int | None], probs: np.ndarray, labels: Sequence[str], n_words: int
) -> tuple[list[str], list[float], bool]:
    """Per word: label + confidence of its first sub-token. Words with no token stay 'O' / 1.0
    and mark the read as truncated (mirrors kie_model.predict)."""
    tags = ["O"] * n_words
    confs = [1.0] * n_words
    seen: set[int] = set()
    for pos, wid in enumerate(word_ids):
        if wid is None or wid in seen or pos >= probs.shape[0]:
            continue
        seen.add(wid)
        idx = int(probs[pos].argmax())
        tags[wid] = labels[idx]
        confs[wid] = float(probs[pos, idx])
    return tags, confs, len(seen) < n_words


def softmax(logits: np.ndarray) -> np.ndarray:
    z = logits.astype(np.float64)
    z = z - z.max(axis=-1, keepdims=True)
    e = np.exp(z)
    return e / e.sum(axis=-1, keepdims=True)


def model_file(model_dir: Path, variant: str) -> Path:
    meta = json.loads((model_dir / "export_meta.json").read_text(encoding="utf-8"))
    return model_dir / str(meta["files"][variant])


def shipped_variant(model_dir: Path) -> str:
    """The variant the parity test chose (export_meta.json 'shipped'), else int8."""
    p = model_dir / "export_meta.json"
    if p.exists():
        return str(json.loads(p.read_text(encoding="utf-8")).get("shipped", DEFAULT_VARIANT))
    return DEFAULT_VARIANT


class OnnxKie:
    """Tokenizer + image preprocessing + ONNX session. `predict(words, boxes, image)`."""

    def __init__(self, model_dir: str | Path, variant: str | None = None, threads: int = 0) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        d = Path(model_dir)
        self.variant = variant or shipped_variant(d)
        path = model_file(d, self.variant)
        self.model_version = path.stem
        self.labels: list[str] = json.loads((d / "labels.json").read_text(encoding="utf-8"))
        self.spec = ImageSpec.from_processor_config(
            json.loads((d / "processor_config.json").read_text(encoding="utf-8"))
        )
        self.tokenizer = Tokenizer.from_file(str(d / "tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=MAX_LEN)
        self.tokenizer.no_padding()
        opts = ort.SessionOptions()
        if threads:
            opts.intra_op_num_threads = threads
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(path), sess_options=opts, providers=["CPUExecutionProvider"]
        )

    def encode(
        self, words: Sequence[str], boxes: Sequence[Sequence[int]], image: Image.Image
    ) -> tuple[dict[str, np.ndarray], list[int | None]]:
        enc = self.tokenizer.encode(list(words), is_pretokenized=True)
        word_ids: list[int | None] = list(enc.word_ids)
        n = len(enc.ids)
        inputs = {
            "input_ids": np.asarray(enc.ids, dtype=np.int64).reshape(1, n),
            "bbox": token_boxes(word_ids, boxes),
            "attention_mask": np.asarray(enc.attention_mask, dtype=np.int64).reshape(1, n),
            "pixel_values": pixel_values(image, self.spec),
        }
        return inputs, word_ids

    def predict(
        self, words: Sequence[str], boxes: Sequence[Sequence[int]], image: Image.Image
    ) -> dict[str, Any]:
        inputs, word_ids = self.encode(words, boxes, image)
        logits = self.session.run(["logits"], inputs)[0][0]
        tags, confs, truncated = first_subtoken_tags(
            word_ids, softmax(logits), self.labels, len(words)
        )
        return {
            "words": list(words),
            "boxes": [list(b) for b in boxes],
            "tags": tags,
            "confs": confs,
            "truncated": truncated,
        }


class OnnxPipeline:
    """Preprocess -> RapidOCR -> LayoutLMv3 ONNX -> assemble -> gate. Mirrors pipeline.Pipeline,
    without torch. `variant=None` uses the variant the parity test shipped."""

    def __init__(
        self,
        model_dir: str | Path,
        variant: str | None = None,
        cfg: dict[str, Any] | None = None,
        threads: int = 0,
    ) -> None:
        from src.ocr.rapid import RapidOcrEngine

        self.cfg = cfg or load_config()
        self.gate_cfg = GateConfig.from_dict(self.cfg["gate"])
        self.kie = OnnxKie(model_dir, variant, threads)
        self.model_version = self.kie.model_version
        self.ocr = RapidOcrEngine()

    def run(self, image_path: str | Path, doc_id: str | None = None) -> Processed:
        from src.extraction.dataset import ocr_example
        from src.ocr.base import OcrResult
        from src.preprocess.prep import apply_variant, load_bgr

        path = Path(image_path)
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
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
            # same image the torch path feeds the model: the original file, no EXIF transpose
            with Image.open(ex.image_path) as im:
                pred = self.kie.predict(ex.words, ex.boxes, im)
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


__all__ = [
    "ImageSpec",
    "OnnxKie",
    "OnnxPipeline",
    "first_subtoken_tags",
    "normalize_box",
    "pixel_values",
    "shipped_variant",
    "softmax",
    "token_boxes",
]
