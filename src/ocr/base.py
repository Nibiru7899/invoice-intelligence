"""One OCR interface for every engine (PaddleOCR local, RapidOCR ONNX). No label logic here."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from pydantic import BaseModel


class OcrLine(BaseModel):
    text: str
    quad: list[list[float]]  # 4 (x, y) corners in the coordinates of the OCR input image
    conf: float


class OcrResult(BaseModel):
    sha256: str  # of the ORIGINAL image bytes: cache key
    engine: str
    variant: str  # preprocessing variant used
    width: int  # OCR input image size
    height: int
    lines: list[OcrLine]
    scale: float = 1.0  # OCR input = original * scale (divide quads by it to get original coords)
    duration_ms: float = 0.0


class OcrEngine(Protocol):
    name: str

    def read(self, image_bgr: object) -> list[OcrLine]: ...


def cache_path(cache_dir: Path, variant: str, sha256: str) -> Path:
    return cache_dir / variant / f"{sha256}.json"
