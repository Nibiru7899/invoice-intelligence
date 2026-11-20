# E2: preprocessing vs OCR word recall (val)

Recall: share of ground-truth words (>= 2 normalized chars) that appear in the OCR text.
Latency is OCR time per image on CPU (RapidOCR / ONNX Runtime).

| variant | receipts | word recall | median latency (ms) | p95 latency (ms) |
|---|---|---|---|---|
| raw | 100 | 0.9535 | 1338 | 1882 |
| resize960 | 100 | 0.9522 | 1244 | 1782 |
| resize1280 | 100 | 0.9547 | 1577 | 2328 |
| crop1280 | 100 | 0.9491 | 1717 | 2153 |
