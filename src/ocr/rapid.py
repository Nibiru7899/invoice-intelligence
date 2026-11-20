"""RapidOCR (PP-OCR models on ONNX Runtime, CPU). Same models family as PaddleOCR, no Paddle."""

from __future__ import annotations

from typing import Any

from src.ocr.base import OcrLine


class RapidOcrEngine:
    name = "rapidocr"

    def __init__(self) -> None:
        from rapidocr_onnxruntime import RapidOCR

        self._engine = RapidOCR()

    def read(self, image_bgr: Any) -> list[OcrLine]:
        result, _ = self._engine(image_bgr)
        if not result:
            return []
        return [
            OcrLine(text=str(text), quad=[[float(x), float(y)] for x, y in box], conf=float(score))
            for box, text, score in result
        ]
