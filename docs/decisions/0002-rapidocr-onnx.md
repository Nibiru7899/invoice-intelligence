# 0002. RapidOCR (ONNX) in Lambda; used offline too for now

**Status:** accepted, Session 1 (amends CONTEXT §4.1 / §11).

**Context.** The plan was PaddleOCR offline and RapidOCR in Lambda. On Windows, `paddlepaddle` wheels
pin specific CUDA/cuDNN versions and conflict with the CUDA PyTorch needed for training
(CONTEXT §5.6). AGENTS lists "PaddleOCR on CPU" as the simplest offline path.

**Decision.** Run **RapidOCR** (the PP-OCR models exported to ONNX, via `onnxruntime`, CPU) for the
offline cache as well as in Lambda. One engine means the cache is produced by the same models that
serve production, which removes one source of train/serve skew. The adapter sits behind the
`OcrEngine` protocol, so PaddleOCR can be added later without touching callers.

**Consequences.**
- Accuracy numbers are for RapidOCR's bundled PP-OCR models, not the newest PaddleOCR release. The
  README must say so.
- `rapidocr-onnxruntime` pulls the non-headless `opencv-python`; the Lambda image must install
  `opencv-python-headless` only (check in Session 3).
- No `paddlepaddle` anywhere, so the CUDA conflict cannot occur.
