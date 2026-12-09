# Project 3 — Receipt & Invoice Intelligence Pipeline (with Accounting Verification)

> Design source of truth: [CONTEXT.md](CONTEXT.md) · Agent/contributor manual: [AGENTS.md](AGENTS.md)

**Dataset:** CORD-v2 (`naver-clova-ix/cord-v2` on Hugging Face: 800 train / 100 val / 100 test) plus ~30 SROIE receipts for an out-of-domain test of **`total` extraction only** (SROIE has no line-item labels, so the accounting gate can't be scored on it)
**Stack:** OpenCV · RapidOCR (PP-OCR models on ONNX Runtime; same engine locally and in Lambda, see ADR 0002) · **LayoutLMv3 fine-tune** · Pydantic · DynamoDB (Local in dev) · React + FastAPI review UI (ADR 0010) · **AWS S3 + SQS + Lambda (container) + DynamoDB + Textract** · Terraform
**AWS:** yes. Document processing is naturally event-driven, and **Textract AnalyzeExpense** is the natural commercial baseline.

## The problem it solves
**Checking expense claims.** An employee photographs a receipt and types the amount they are claiming. Today a finance person reads every receipt by eye. This system reads the receipt total, checks that the receipt's own arithmetic adds up, and checks that **the claimed amount matches the receipt**. Claims that match and verify are cleared; everything else goes to a person with the numbers pre-filled and the problem in plain words ("The receipt total is Rp 52,000, but the claim says Rp 57,000"), largest gaps first. Item names aren't needed, which suits the model: it reads totals well and item names poorly. See ADR 0011.

**Simulated results on val (E10, `eval/reports/e10_claims_sim.md`; no real claim data exists, so claims are simulated):** totals right 90 of 98 (91.8%); bad claims (padded or mistyped) held for a person 98 of 98, none auto-approved; honest claims wrongly flagged 1 of 98. *Totals right*: the total the model read equals the real total. *Bad claims held*: a padded or mistyped claim was sent to a person instead of being cleared.

## How it works, in plain English
You photograph a receipt (and, for an expense claim, type the amount you are claiming). The system reads it, fills in a digital record, and **only files it automatically if the maths checks out**.
1. **Clean up the photo:** straighten it and crop away the background.
2. **Read the text (OCR):** find every word and its position on the receipt.
3. **Understand the layout:** a model (LayoutLMv3) labels each word: item name, quantity, price, tax, total.
4. **Check the maths:** do the items add up to the subtotal? Does subtotal + tax + service − discount equal the total? Does the claimed amount equal the receipt total? This check is plain arithmetic, not AI, so it can't "hallucinate".
5. **Decide:** if every check passes and the model is confident, the receipt goes straight to the ledger. Otherwise a person sees it with the problem highlighted in plain words, fixes it in one click, and that fix becomes new training data.
6. **Compare:** the plan also scores Amazon Textract (a paid service) on the same receipts. That step is written but not run, because the AWS Free plan does not allow Textract; the model is compared with a rules baseline instead.

*Glossary:* **OCR**: turning pixels into text. **False-accept rate**: how often a wrong receipt was filed automatically (the number that matters most). **Auto-approval rate**: % of receipts needing no human. **Serverless (Lambda)**: code that runs only when a receipt arrives, costing nothing when idle.

## Problem framing
"I built a cost-controlled IDP pipeline and benchmarked it against AWS Textract. OCR plus a fine-tuned LayoutLMv3 extracts the fields. Then a **deterministic accounting gate** (`sum(items) + tax + service − discount == total`) decides between auto-approval and human review. Money is never trusted to a probabilistic model alone." Applied to expense claims, it adds an independent check: the amount the person claims must match the receipt (ADR 0011).

## Architecture (revised)
```
                 LOCAL (dev + training, RTX 4060)                       AWS (deployed pipeline)
                                                              
Upload ──► OpenCV deskew/denoise, cap 1280px                 S3 incoming/ ──event──► SQS ──► Lambda (container image)
   ▼                                                                                          │ ONNX PP-OCR (CPU)
PaddleOCR (GPU) → words + boxes                                                               │ LayoutLMv3 ONNX (int8)
   ▼                                                                                          │ Pydantic + accounting gate
LayoutLMv3-base token classification (fine-tuned on CORD)                                     ▼
   ▼                                                              PASS → DynamoDB ledger     FAIL → DynamoDB review_queue
Field assembly → Pydantic Receipt schema                                        (+ DLQ for crashes, CloudWatch alarms)
   ▼                                                                                          
Locale-aware money normalizer (IDR "8,000" = 8000; "8.000,50" EU style)         React review UI reads the held queue,
   ▼                                                                             shows bounding-box overlay, 1-click fix
Accounting validator  ── PASS → ledger (DynamoDB)                                  → corrected record → ledger
                      └─ FAIL/low-conf → review queue (React UI)                  → saved as new training example
```

### Changes from the original plan, and why
- **OCR in Lambda = RapidOCR (PP-OCR models as ONNX)**, not PaddlePaddle itself: a smaller image, faster cold start, and no paddle/torch in the container. PaddleOCR is still used offline to build the OCR cache.
- **Paper F1 vs real F1.** Published LayoutLMv3 CORD scores use *ground-truth OCR boxes*. We report both GT-OCR F1 (paper-comparable) and end-to-end F1 on our own OCR, and we train a second model on OCR words aligned to GT labels to reduce train/serve skew.
- **VLM challenger (experiment only):** Qwen-VL ~3B in 4-bit, zero-shot and then optional QLoRA on the 4060. It is compared on accuracy, latency and hallucinated numbers, and not deployed (no GPU in Lambda).
- **Fine-tune LayoutLMv3 on CORD.** This is the standard published benchmark for this dataset, so your F1 is directly comparable to published numbers, which interviewers like. With 8 GB VRAM, fp16 and batch size 2–4, it trains in well under an hour. Check the license: LayoutLMv3 weights are CC-BY-NC-SA, fine for a portfolio but not for commercial use. Mention this, and name **LiLT** or **Donut** as permissive alternatives.
- **Three-way benchmark** on the 100 test receipts: (a) OCR + regex rules, (b) OCR + LayoutLMv3, (c) **AWS Textract AnalyzeExpense**. Textract costs about $0.01/page, so roughly $1 for the whole test set. Report field F1, cost per 1k receipts and latency for each. "My self-hosted pipeline reaches X% of Textract's accuracy at Y% of the cost" is a strong headline.
- **AWS = S3 → SQS → Lambda container.** SQS sits between S3 and Lambda so you get retries, a DLQ and backpressure. Lambda runs CPU ONNX models (memory 3 GB, timeout 60 s, image in ECR). **DynamoDB on-demand** replaces RDS, because RDS can't scale to zero and eats credits. Local dev uses DynamoDB Local in Docker, so there is one storage implementation everywhere.
- **Human-in-the-loop closes the loop.** Corrections are stored as labeled data, which is your "data flywheel" talking point.

## Hidden traps
| Trap | Handling |
|---|---|
| IDR thousands separators (`8,000`, `8.000`) | Normalizer infers the separator style per receipt, with unit tests for each pattern |
| CORD totals include service charge and discounts | The validator uses CORD's `sub_total` / `service_price` / `discount_price` / `tax_price` fields, not just items + tax |
| Lambda image size and cold start | Use ONNX + int8 quantization, slim base image, and measure cold vs warm start |
| Paddle and PyTorch CUDA conflicts in one venv | Separate envs or containers for OCR and for training, or export Paddle to ONNX |
| Runaway AWS cost | Lambda reserved concurrency = 2, S3 lifecycle deletes after 7 days, `make aws-down` |

## Metrics (100-receipt test set)
1. Field-level exact match and F1 (per field: menu name/price/count, total, tax…)
2. **Auto-approval rate:** % passing the gate with no human touch
3. **Error catch rate:** % of wrong extractions the gate blocks. Also report the **false-accept rate** (a wrong extraction that passed anyway), which is the metric that matters for money.
4. Cost per 1k receipts and p50 latency: local GPU vs Lambda vs Textract

## Final results (Session 3: test split, scored once)
Produced by `make eval-final` at git `f653229` (rows in `eval/results.csv`, details in [E8](eval/reports/e8_final_test.md)). Model, θ and tolerances were frozen on validation; test was not used for any choice.

| System | Receipts exactly right | Auto-approved | Wrong among auto-approved (95% CI) | Errors sent to a person |
|---|---|---|---|---|
| B0: OCR + regex rules | 47.0% | 28.0% | 2 of 28 = 7.1% (2.0–22.7%) | 96.2% (51 of 53) |
| **Shipped model** (LayoutLMv3 v2, ONNX fp32) | **77.8%** | **10.1%** | **1 of 10 as scored; 0 of 10 after a label check** (see below) | **95.5% (21 of 22)** |
| Textract AnalyzeExpense | not run: the AWS Free plan does not allow Textract ([ADR 0014](docs/decisions/0014-aws-account-limits.md)) | | | |

- **The model is far more accurate than rules** (77.8% vs 47.0% of receipts fully right; entity F1 0.751, val 0.769) and nearly all wrong receipts still go to a person.
- **The one "wrong" auto-approval is a dataset label error.** `test_0037` prints `TOTAL 20.000` and the model read 20,000, which matched the item and cash − change. CORD filed that number under `total_etc`, so the label has no total. The frozen score stays 1 of 10; read by a person it is 0 of 10.
- **The strict θ = 0.995 holds up:** about 10% of receipts are filed with no person, on val and on test. Rules file more (28%) but get more of those wrong.
- Scored on 99 of 100 receipts: OCR found no words on `test_0039`, which the live pipeline holds for review as `MISSING_TOTAL`.

### Live AWS run (E7)
`make aws-up`, `python -m scripts.aws_demo`, `make aws-down`, all on 2026-12-09 in ap-south-1 ([E7](eval/reports/e7_aws_demo.md)). 23 resources created by Terraform and destroyed the same session; the tagged-resource listing was empty afterwards. Spend: $0.00 in Cost Explorer.

| Check | Result |
|---|---|
| 20 val receipts uploaded at once | all 20 ledger rows in DynamoDB within 31 s (19 held for review, 1 auto-approved) |
| Cold start | 4.6 s init (container start + model load), once per container |
| Warm receipt (OCR + model + gate + write) | p50 2.1 s, p90 3.1 s; peak memory 1,819 of 2,048 MB |
| Same file uploaded again under a new name | no new row (sha256 idempotency) |
| Bytes that are not an image | stored as `NEEDS_REVIEW` with reason `UNREADABLE` |
| Malformed queue message | moved to the dead-letter queue after 3 failed receives (18.6 min) |

The account's Lambda quota is 10, so reserved concurrency could not be set; the SQS trigger's maximum concurrency of 2 is the cost cap instead (ADR 0014). ONNX int8 was rejected because it pushes confidences under θ and auto-approves nothing ([ADR 0013](docs/decisions/0013-ship-onnx-fp32.md)).

## Earlier results (Sessions 1 and 2, validation split)
Every number below was produced by a command in this repo and is on the **validation** split unless it says otherwise.

### Session 2: the model and the review app (validation split only)
Produced by `make train`, `make predict`, `make eval` and `make calibrate`. Test has not been touched.

| System | What it is | Entity F1 | Receipts exactly right | Auto-approved | Wrong among auto-approved |
|---|---|---|---|---|---|
| B0 | OCR + regex rules (no model) | not scored | 60.0% | 43.0% | 1 of 43 (2.3%) |
| M1 | LayoutLMv3 on the dataset's own words (not deployable) | 0.9525 | 94.0% | 43.0% | 0 of 43 |
| M2 | M1's model on real OCR words | 0.7380 | 86.0% | 35.0% | 0 of 35 |
| **M3** | **model trained on OCR words, on OCR words** | **0.7690** | **85.0%** | **9.0%** | **0 of 9 (95% CI 0.0% to 29.9%)** |

Per-field F1 for M3: total 0.947, subtotal 0.962, item price 0.954, tax 0.867, quantity 0.743, item name 0.492 (F1 per field).

What this says, in plain words:
- **Reading the dataset's own words, the model is good (F1 0.95).** Reading real OCR output it drops a lot (0.77). That gap is the cost of imperfect OCR, and it is the number that matters for the product.
- **The loss is almost all in names and quantities, not money.** Item names need an exact text match and OCR spells and splits words differently; the money fields (total, subtotal, item price) score 0.95 to 0.96.
- **Training on OCR words helps** (M3 0.769 vs M2 0.738), as the plan predicted.
- **The gate does its job but the safe setting is strict.** With θ = 0.995 the system files 9% of receipts on its own, none wrong, and sends all 15 wrong ones to a person. One wrong receipt in the auto-approved group would already break the 1% limit, so with only 100 validation receipts the rule picks a very high threshold (details and the one ambiguous receipt in `docs/decisions/0007-threshold-selection.md`).

![Auto-approval versus wrong filings on the validation split](eval/reports/e6_tradeoff.png)

**Metric definitions.** *Entity F1*: of all (field, value) pairs in the labels and the prediction, the harmonic mean of how many predicted pairs are right and how many true pairs were found. *TED accuracy*: one minus the edit distance between the predicted and true receipt trees, scaled by the size of the true tree (1.0 is identical). *Item grouping accuracy*: the share of true items whose name, quantity and price all match a predicted item. *Receipts exactly right*: every money field (subtotal, discount, service, tax, total) equals the label. *Auto-approved*: the share the gate files with no person. *Wrong among auto-approved* (false-accept rate): of those filed automatically, how many had a wrong money field, with a 95% Wilson interval because N is small. θ is the confidence a figure needs before the gate may trust it.

**M1 versus the paper.** M1 is the paper-comparable setting. The paper's number is deliberately not quoted here until its primary source is checked (Session 3); the checking is tracked in `docs/PROGRESS.md`.

### The review app
`make run` starts DynamoDB Local; `make api` and `make web` start the server and the React UI. Held receipts show the photo with the model's reading boxed, beside an adding-machine tape where the failed figure is struck and the reason is written in plain words ("The items add up to Rp 52,000, but the total says Rp 25,000"). Fix a figure, the gate re-checks live, and **Approve and stamp** (Ctrl+Enter) presses a rubber stamp onto the receipt, files it in the ledger, and saves your correction as a new labelled example. Everything is keyboard-driven (`?` lists the keys). The visual system is documented in `DESIGN.md`.

### Session 1 results
Session 1 numbers came from `make audit`, `make eval`, `eval/e2_preprocessing.py` and `eval/token_lengths.py`. The test split has not been touched.

| What | Result | Plain-English meaning |
|---|---|---|
| Gate on ground truth (train+val, N=900) | 94.4% pass or correctly uncheckable; 92.0% would auto-approve | If the labels were perfect, the maths check would still clear this many receipts. No model can honestly beat the 92.0% auto-approve ceiling by much. |
| B0 baseline: total exactly right | 79.6% (98 receipts have a total) | A dumb "find the word TOTAL, take the number" rule gets about 4 in 5 totals. |
| B0 baseline: whole receipt right | 60.0% | Every money field correct. |
| B0 + gate: auto-approved | 43.0% | Share filed with no human. |
| B0 + gate: false-accept rate | 2.3% (1 of 43) | Of the receipts filed automatically, how many had a wrong money field. The one case was a missed tax line whose items still summed to the total, which shows the gate checks consistency, not truth. |
| B0 + gate: error-catch rate | 97.5% (39 of 40) | Of the receipts with a wrong money field, how many were sent to a person. |
| OCR word alignment coverage | 93.0% mean; 11 of 100 receipts under 85% | Share of ground-truth words that an OCR word could be matched to. This is what the labels for training are built from. |
| 512-token limit | 0 of 1,000 receipts over 512 (max 296) | LayoutLMv3 can read every receipt in one pass, so no sliding window is needed. |

**Metric definitions.** *Exact match*: the predicted number equals the labelled number after normalisation. *Auto-approval rate*: receipts the gate lets through, divided by all receipts. *False-accept rate*: of the auto-approved receipts, the share with at least one wrong money field (the number that matters most for money). *Error-catch rate*: of the receipts with at least one wrong money field, the share sent to review. *Alignment coverage*: matched ground-truth words divided by all ground-truth words.

**Data facts (CORD-v2, 1,000 receipts).** Median 2 items (95th percentile 7, max 22); 43% have a single item, which the dataset stores differently from several items. A total is labelled on 97.2%, a subtotal on 66.2%, tax on 44.0%, service on 12.3%. Only 1 receipt has a voided item. Some money fields hold two printed values, and a few contain typos such as `39,200,00`, which is why money parsing has its own tested module.

**Preprocessing (E2).** Resizing the long side to 1280 px gave the best OCR word recall (0.9547 vs 0.9535 raw, 0.9522 at 960 px). Cropping and straightening was slightly worse (0.9491). The gaps are small, so treat them as roughly equal and 1280 px as the cheap default.

**Caveat.** OCR here is RapidOCR (PP-OCR models on ONNX), not the newest PaddleOCR; see `docs/decisions/0002-rapidocr-onnx.md`.

## Sessions (each one is a single chat; full plan in AGENTS.md §6)
1. **Deterministic core:** data, money parser, accounting gate checked on ground truth, OCR cache, regex baseline.
2. **Model & review app:** LayoutLMv3 fine-tune, confidence thresholds, DynamoDB Local, React + FastAPI review app (ADR 0010), done.
3. **Cloud & verdict:** ONNX export (fp32 shipped), S3 → SQS → Lambda deployed and torn down the same day, final test metrics, done. Textract blocked by the Free plan.

**Cost:** ≤ $2 total (₹0 if you skip Textract and AWS).

## Done when
- [x] `make train eval` reproduces the F1 numbers; `make aws-up`, the demo and `make aws-down` work (E7)
- [ ] Three-way benchmark table (two-way: Textract blocked by the Free plan) plus a gate metrics table in the README
- [ ] Demo GIF: upload → auto-approve / review → fix → ledger
