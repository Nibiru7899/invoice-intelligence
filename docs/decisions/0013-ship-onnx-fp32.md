# 0013. Ship ONNX fp32, not dynamic int8

**Status:** accepted, Session 3. Evidence: `eval/reports/e5_onnx_parity.md`.

**Decision.** The Lambda runs `kie-layoutlmv3-v2-ocr-fp32.onnx`. The int8 file is not shipped and is
excluded from the container image.

**Why.** int8 met the F1 rule (+0.02 pt vs torch fp32, limit −0.5 pt) and is 2× faster on CPU, but
dynamic quantization softens the softmax: the median money-field confidence fell from 0.9945 to
0.9926, under the frozen θ = 0.995. int8 auto-approved 0 of 100 val receipts against 10 for fp32.
Re-tuning θ for int8 would change a setting chosen on val (ADR 0007) after the fact, so the rule
was extended with a gate guard: ship int8 only if it auto-approves at least as many val receipts
as fp32.

**Consequences.** The image is ~240 MB smaller without int8. fp32 is 1.25× faster than torch at 4
threads, short of E5's 1.5× target; warm Lambda duration is ~2.1 s per receipt (E7), dominated
by OCR. A later option is to calibrate int8 confidences (temperature scaling on val) and re-check
the guard, not to lower θ.
