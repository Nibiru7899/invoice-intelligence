# CONTEXT — Project 3: Receipt & Invoice Intelligence Pipeline

> This is the source of truth for design decisions. AGENTS.md says *how to work* in this repo; this file says *what we are building and why*.
> Numbers marked **(verify)** come from memory or papers and must be checked against the primary source before they appear in the README or a slide.

---

## 1. Problem, users, why

**Problem.** Turn a photo of a receipt into a structured, *trustworthy* ledger record: line items, subtotal, tax, service, discount and total, with a guarantee that no unverified money value is posted automatically.

**Users.**
- **Bookkeeper / AP clerk.** Wants most receipts posted with no touch, and wants the bad ones surfaced with the problem highlighted.
- **Finance lead.** Wants a measurable error rate on posted records (the *false-accept rate*), not "the model is 96% accurate".
- **Engineer / interviewer.** Wants to see where ML stops and deterministic control begins.

**Why it's worth building.** Commercial IDP (Textract, Azure Document Intelligence, Google Document AI) is priced per page and is a black box. The engineering story is:
1. A self-hosted pipeline with a known cost per 1k receipts.
2. A deterministic accounting gate that turns a probabilistic extractor into a system with a bounded, measured posting error.
3. A human-in-the-loop queue whose corrections become training data.

**Out of scope** (say so explicitly in the README):
- Multi-page invoices, PO matching, vendor master data, tax-law compliance.
- Handwriting.
- Training an OCR detector or recognizer from scratch.
- Production auth/multi-tenancy. The review UI is a single-user local tool.
- Real-time (<1 s) SLAs. This is an asynchronous batch/event pipeline.

---

## 2. Data facts

### 2.1 CORD-v2 (`naver-clova-ix/cord-v2`, Hugging Face)
- **Split:** 800 train / 100 validation / 100 test. About 2.3 GB, mostly images (verify size).
- **Content:** receipts photographed in Indonesian shops and restaurants. Latin script; mixed Indonesian and English item names.
- **License:** CC-BY-4.0 (verify on the dataset card). Attribution goes in the README.
- **Columns:** `image` (PIL) and `ground_truth` (a JSON *string*, so call `json.loads` on it). Top-level keys (verify): `gt_parse`, `meta`, `valid_line`, `roi`, `repeating_symbol`, `dontcare`.
- **`gt_parse`** is the nested target used by Donut-style evaluation. Superclasses and fields (verify the exact key set by dumping the union of keys across all 1,000 samples, which is the Session 1 task):
  - `menu`: either a **list of dicts, or a single dict when there is only one item** (a quirk: normalize it to a list). Fields: `nm`, `num`, `unitprice`, `cnt`, `discountprice`, `price`, `itemsubtotal`, `vatyn`, `etc`, plus nested `sub` (sub-items: `nm`, `unitprice`, `cnt`, `price`, …).
  - `void_menu`: `nm`, `price`, … (cancelled items, which must **not** be summed).
  - `sub_total`: `subtotal_price`, `discount_price`, `service_price`, `othersvc_price`, `tax_price`, `etc`.
  - `total`: `total_price`, `total_etc`, `cashprice`, `changeprice`, `creditcardprice`, `emoneyprice`, `menutype_cnt`, `menuqty_cnt`.
- **`valid_line`:** a list of lines. Each has a `category` (e.g. `menu.nm`, `total.total_price`), a `group_id`, and `words[]` with `quad` (4-point box), `text`, `row_id` and `is_key` (verify). **This is the ground-truth OCR**, and it is what LayoutLMv3 is trained and evaluated on in the paper (see §3).
- **Field-level quirks:**
  - **Money strings:** `"8,000"`, `"8.000"`, `"Rp 8.000"`, `"8000"`, `"8,000.00"`, `"-1,500"`, `"(1.500)"`. Thousands separators are the norm in IDR. Decimals are rare but do appear.
  - **Missing fields are common.** Many receipts have no `sub_total` and no `tax_price`, and some have tax *included* in the item prices.
  - **`cnt`** can be `"2"`, `"2x"`, `"x2"` or `"2 PCS"`.
  - **`price`** is usually the *line total* (cnt × unitprice), but not always. Some receipts print only the unit price. Do not assume.
  - **Image quality:** perspective skew, folds, thermal fading, and photos that include the background.

### 2.2 SROIE (ICDAR 2019, Task 3 key information extraction)
- About 626 train / 347 test scanned Malaysian receipts (verify). English.
- **Labels are only 4 fields:** `company`, `date`, `address`, `total`. **There are no line items, tax or subtotal labels**, so the accounting gate *cannot be evaluated* on SROIE.
- **Use:** an out-of-domain robustness check on **`total` extraction only**, plus checking that the gate correctly reports "uncheckable" (no line items found) rather than auto-approving. Use about 30 receipts.
- **License:** research use, with an unclear redistribution status (verify). Download with a script and never commit images.

### 2.3 Numbers to compute yourself (Session 1) and quote in the README
- Item-count distribution, the % of receipts having each `sub_total`/`total` field, and the % with `void_menu`.
- **Ground-truth gate pass rate** (the most important early number, see §5.6).

---

## 3. State of the art (what "good" looks like)

| Approach | Type | Reported CORD result | Notes |
|---|---|---|---|
| LayoutLMv3-base | OCR + layout transformer, token classification | **F1 ≈ 96.6** (verify, paper Table) | Uses **ground-truth OCR words and boxes** from `valid_line`. License CC-BY-NC-SA-4.0 (weights). |
| LayoutLMv3-large | same | F1 ≈ 97.5 (verify) | Does not fit our latency/Lambda budget. Reference only. |
| LiLT (+ InfoXLM/RoBERTa) | language-independent layout transformer | F1 ≈ 96 (verify) | **MIT license.** The permissive fallback if NC licensing matters. Multilingual text backbone is a plus for Indonesian. |
| UDOP | unified vision-text-layout | F1 ≈ 97.6 (verify) | Heavy. Reference only. |
| Donut | OCR-free encoder–decoder | TED-acc ≈ 90.9, F1 ≈ 84 (verify) | Generates the `gt_parse` tree directly, so no grouping problem. A lower F1 *but end-to-end with no OCR*. |
| Qwen2.5-VL-3B/7B, Florence-2, newer VLMs | OCR-free VLM, prompt → JSON | No standard fine-tuned CORD number we trust (verify any claim) | Zero-shot is surprisingly strong on receipts. LoRA helps. Slow on CPU, so not a Lambda candidate. |
| PP-OCR (PaddleOCR, currently v5 at last check; verify latest) | OCR detector + recognizer | n/a (OCR, not KIE) | Our OCR. **RapidOCR** ships PP-OCR models as ONNX for CPU, which suits Lambda. |
| AWS Textract AnalyzeExpense | commercial | not reported on CORD | Returns `SummaryFields` + `LineItemGroups`. Officially supports English and a few European languages, **not Indonesian** (verify). |
| Azure Document Intelligence (prebuilt receipt) | commercial | not reported | Mentioned for context. Not used, to keep to one cloud. |

### The caveat almost every student repo gets wrong
The 96.6 F1 is **entity labeling given perfect OCR**. Our system sees PaddleOCR output: missed words, merged words, misread digits (`8,000` → `8.000` → `B,000`). **End-to-end F1 on real OCR will be noticeably lower.** We report **both**:
- (a) LayoutLMv3 on GT OCR: comparable to the paper, and a sanity check that our fine-tune is correct.
- (b) LayoutLMv3 on PaddleOCR output: the honest system number.

The gap between (a) and (b) is the OCR error budget, which is itself an insight worth a slide.

---

## 4. End-to-end architecture

```
                             ┌──────────────────── OFFLINE (local, RTX 4060) ───────────────────┐
 CORD train/val ──► OCR (PaddleOCR GPU) ──► label alignment (OCR words ↔ GT words) ──► LayoutLMv3 fine-tune
                                                                                         │   (MLflow-lite: runs/ json)
                                                                                         ▼
                                                                   export ONNX → int8 quantize → parity test
                             └───────────────────────────────────────────────────────────────────┘
 ONLINE (same code path locally via docker compose, and in AWS):

 upload ─► S3 incoming/{sha256}.jpg ─event─► SQS (vis. timeout 6×fn timeout, maxReceive=3 → DLQ)
                                              │ batch size 1
                                              ▼
                                   Lambda (container image, 3 GB, 60 s, CPU)
   ┌──────────────────────────────────────────┴──────────────────────────────────────────┐
   │ 1 load (dedup: conditional put on sha256 in DynamoDB `documents`, status=PROCESSING)│
   │ 2 preprocess: EXIF orient → receipt crop/deskew (OpenCV) → long side ≤ 1280 px       │
   │ 3 OCR: RapidOCR (PP-OCR ONNX) → words, boxes, per-word confidence                    │
   │ 4 KIE: LayoutLMv3 ONNX int8 → per-word BIO labels + softmax confidence               │
   │ 5 assemble: BIO → entities → row grouping → nested Receipt (Pydantic)                │
   │ 6 normalize money: locale-aware parser → integer minor units (Decimal, never float)  │
   │ 7 accounting gate: checks C1..C5 (§4.2) + confidence thresholds (val-calibrated)     │
   │ 8 route: AUTO_APPROVED → `ledger` | NEEDS_REVIEW(reasons[]) → `review_queue`          │
   └──────────────────────────────────────────────────────────────────────────────────────┘
                                              │
            Streamlit review UI (local) ◄─────┘  image + box overlay, failed check highlighted,
                                                 edit → re-run gate → post to ledger;
                                                 correction saved as labeled example (flywheel)
```

### 4.1 Component table

| Component | What | Why | How | Rejected alternatives |
|---|---|---|---|---|
| Preprocess | crop, deskew, resize | OCR recall drops sharply on skewed photos with background clutter | contour/minAreaRect deskew; cap long side at 1280 px (measure 960 vs 1280 on val) | DL dewarping (DocTr-style): too heavy for the benefit |
| OCR | PaddleOCR (local, GPU) / RapidOCR ONNX (Lambda) | best open-source accuracy/speed on Latin receipts; ONNX gives one CPU runtime | PP-OCR det + rec, Latin/EN rec model | Tesseract (weak on photos); EasyOCR (slower); running Paddle itself in Lambda (big image, slow import) |
| KIE | LayoutLMv3-base token classification | the reference model for CORD; small enough for CPU int8 | HF `LayoutLMv3ForTokenClassification`, 30-ish CORD labels in BIO | Donut in prod (autoregressive decoding on CPU is slow, ~seconds/token-seq); VLM in prod (no GPU in Lambda) |
| Grouping | words → items | token labels alone don't say *which* price belongs to *which* item | entities from BIO, then row clustering by y-overlap + GT-like `row_id` heuristic; item = {nm, cnt, unitprice, price} sharing a row band | learned relation extraction: a stretch goal only |
| Money normalizer | string → integer minor units | float parsing breaks on `8,000` / `8.000` | rule: 3-digit groups ⇒ separator is thousands; infer decimal style per receipt from totals; `Decimal` only | `locale` module (system-dependent, wrong on mixed formats) |
| Gate | deterministic checks | bounds the posting error independent of the model | §4.2 | an LLM "is this right?" judge (probabilistic checking probabilistic) |
| Queue/compute | S3 → SQS → Lambda | retries, DLQ, backpressure, scale-to-zero, ~$0 idle | Terraform; reserved concurrency 2 | S3 → Lambda direct (no backpressure, async retries are less visible); ECS/Fargate (always-on cost); SageMaker endpoint (cost) |
| Storage (cloud) | DynamoDB on-demand | scale to zero; key lookups only | tables `documents`, `ledger`, `review_queue` (or one table + GSI on status) | RDS Postgres (no scale-to-zero, eats credits) |
| Storage (local) | **DynamoDB Local** in docker compose | same API as cloud, so one implementation and one set of tests; simpler to explain | `LedgerRepository` over boto3, with the endpoint URL from config | Postgres locally + DynamoDB in cloud (two code paths, more to explain, more to break) |
| Review UI | Streamlit | fastest HITL tool to build | reads `review_queue` from the repository interface | React app (time sink, not the point) |
| Baseline | regex rules on OCR text | proves ML adds value | "TOTAL"/"SUBTOTAL"/"PPN"/"TAX" keyword + nearest number to the right | none |
| Commercial baseline | Textract AnalyzeExpense | answers "why not just buy it?" | 100 test images once, results cached to `eval/textract_cache/` | Azure DI (second cloud) |

### 4.2 Accounting gate (the deterministic core)
All amounts are integer IDR (minor unit = 1 rupiah). Tolerance `tol = max(1, 0.005 × total)` initially. **Calibrate it on train GT** (§5.6); don't hand-pick it.

| Check | Formula | Applies when |
|---|---|---|
| C1 line arithmetic | `cnt × unitprice == price` (± tol) per item | item has cnt, unitprice, price |
| C2 items → subtotal | `Σ price(menu) − Σ price(void_menu) == subtotal_price` | subtotal present |
| C3 subtotal → total | `subtotal − discount + service + othersvc + tax == total_price` | subtotal and total present |
| C4 items → total (no subtotal) | `Σ items (− discount + service + tax) == total_price` | no subtotal |
| C5 payment | `cashprice − changeprice == total_price` (or card/emoney == total) | payment fields present |

**Routing rule:**
- `AUTO_APPROVED` only if **at least one of C2–C4 passes**, **no check fails**, and every money-field confidence is ≥ θ, where θ is chosen on val (§6.3).
- "No check applicable" ⇒ `NEEDS_REVIEW(reason=UNCHECKABLE)`. **Never auto-approve what we couldn't verify.**
- Each failure carries a machine-readable reason, such as `C3_MISMATCH(expected=…, got=…)`, which the UI highlights.

---

## 5. Red-team review (where this breaks)

1. **Training on GT OCR, serving on real OCR = train/serve skew.** The paper setup trains on `valid_line` words. At inference we feed PaddleOCR words, which are segmented differently (merged `"Rp8.000"`, split `"8" ",000"`).
   - **Mitigation:** build an **alignment step**. Match each OCR word to GT words by box IoU (quads → axis-aligned boxes) plus normalized-text similarity (Levenshtein). Transfer the GT label, using `O` when unmatched.
   - Train **v1 on GT words** (paper-comparable) and **v2 on aligned OCR words** (serving-matched). Expect v2 > v1 end-to-end. If not, alignment is buggy: inspect 10 samples.
   - Log the alignment coverage (% of GT words matched). Below ~85% (verify a threshold empirically) means the OCR or the alignment is the bottleneck, not the model.
2. **Token labels are not a nested receipt.** BIO gives `menu.nm`, `menu.price`, … per word. Two items on adjacent rows can be cross-wired, giving the wrong price per item while the *sum still matches* (which C2 won't catch).
   - **Mitigation:** row-band grouping, then C1 per line where cnt and unitprice exist.
   - Report **grouping accuracy separately** (item-level exact match), and use **TED accuracy** to measure tree correctness.
   - Accept that misattributed item names with correct prices are an unchecked error class, and say so.
3. **The gate checks consistency, not truth.**
   - *False-accept scenarios:* (a) the model picks `subtotal` as `total` on a receipt with no tax or service, so C4 passes with the wrong semantics but the right number (harmless for the amount, wrong label); (b) OCR misreads a digit in *both* an item price and the total identically, which is rare but possible with repeated glyph damage; (c) the model drops an item *and* labels a different number as the total that happens to match.
   - **Mitigation:** the confidence threshold, C5 as an independent cross-check, and above all **measuring the false-accept rate on test**. It is the headline safety metric, not something we assume is zero.
   - Non-money fields (item names, store name) are never verified by the gate. The README must say this.
4. **CORD total semantics are messy.** Tax is sometimes included in item prices (`vatyn`), service is sometimes applied before tax, discounts are sometimes per item (`discountprice`), and rounding to 100 IDR is common.
   - Encode the variants as alternative formulas, any of which may pass, and **log which variant passed**.
   - Accepting *too many* variants raises the false-accept rate, so track it.
5. **Lambda is CPU-only and has hard limits:** image ≤ 10 GB, timeout ≤ 15 min, memory ≤ 10,240 MB, ephemeral `/tmp` ≤ 10 GB (verify current limits).
   - Real risks: cold start (importing onnxruntime plus loading two models is probably several seconds; measure it), image size if `transformers`/`torch` sneak in, and CPU latency of LayoutLMv3 at 512 tokens (probably ~0.5–2 s at 3 GB memory; measure it).
   - **Mitigations:**
     - No torch or paddle in the Lambda image; use only `onnxruntime`, `tokenizers`, `rapidocr-onnxruntime`, `opencv-python-headless`, `numpy` and `pydantic`.
     - int8 dynamic quantization with a **parity test**: entity F1 on val within 0.5 pt of fp32, otherwise ship fp32.
     - Load the models at module import time, outside the handler.
     - Report cold and warm latency separately.
6. **PaddleOCR on Windows + CUDA.** `paddlepaddle-gpu` wheels are pinned to specific CUDA/cuDNN versions and conflict with the CUDA build PyTorch wants in the same env.
   - **Decision:** run OCR **inside a Linux container with GPU** (Docker Desktop WSL2 + `--gpus all`), or simply run PaddleOCR on **CPU** locally. 1,000 images × ~1 s ≈ 17 min, once, then cached to `data/ocr_cache/`.
   - PyTorch training lives in a separate venv/container. **The OCR cache is the contract between them.**
7. **Textract comparison fairness.** Textract doesn't officially support Indonesian (verify), so comparing on CORD partly measures language support, not just IDP quality.
   - **Mitigation:** report Textract on CORD *and* on the SROIE English subset (`total` only).
   - Map Textract types (`TOTAL`, `SUBTOTAL`, `TAX`, `ITEM`, `PRICE`, `QUANTITY`) to our schema with a documented mapping table, and score only the fields both systems emit.
   - Never say "we beat Textract" without the language caveat.
8. **Small data, risk of overfitting.** With 800 train receipts and 100 val, tune hyperparameters on val only and evaluate **test exactly once per model family**. Repeated peeking turns test into val. Use seeds and report mean ± std over 3 seeds for the final model (training is cheap: <1 h each on the 4060, verify).
9. **Licenses.** LayoutLMv3 weights are **CC-BY-NC-SA-4.0**: fine for a portfolio, not for a commercial deployment. CORD is CC-BY-4.0 (verify). SROIE is research-only (verify). Put a license table in the README and name **LiLT (MIT)** as the drop-in if commercial use is needed. A LiLT run is a cheap optional experiment, worth doing if time allows.
10. **VLM challenger: add it as an experiment, not in production.**
    - Qwen2.5-VL-3B-Instruct (or the newest small Qwen-VL at build time; verify), 4-bit, fits in 8 GB at inference with `max_pixels` capped (~1M px).
    - QLoRA on 800 receipts is feasible with batch size 1, gradient checkpointing and grad accumulation, but slow (hours; verify). Do **zero-shot first**. Fine-tune only if zero-shot is within ~10 F1 of LayoutLMv3.
    - **Why it's worth doing:** it answers the 2026 interview question "why not just a VLM?" with data: accuracy vs latency vs cost vs hallucinated numbers (count numbers in its output not present in the OCR text).
    - **Why not in production:** no GPU in Lambda; seconds per receipt even on the GPU; hallucination risk. The accounting gate applies to its output too, so it can be a *second-opinion extractor* for NEEDS_REVIEW items (future work).
11. **The 512-token limit.** LayoutLMv3 sees at most 512 subword tokens. Long receipts (many items, plus footer text) and its RoBERTa BPE tokenizer splitting Indonesian words can exceed that. Silent truncation drops the *bottom* of the receipt, which is exactly where `total` lives.
    - **Mitigation:** measure the token-length distribution in P1.
    - If more than ~2% of receipts exceed 512, use a sliding window (stride 128) and merge word labels by max confidence. Add a test asserting that no word is unlabeled.
    - Never truncate silently: log `truncated=true` and route the receipt to review.
12. **Lambda init-phase limit.** On-demand Lambda gives the init phase (module import + model load) about 10 s (verify). If it overruns, init is retried inside the invocation and billed. Two ONNX models plus onnxruntime may approach this.
    - **Mitigation:** measure init duration (CloudWatch `Init Duration`); keep models int8 and small; set `OMP_NUM_THREADS` to match vCPUs (1 vCPU per 1,769 MB).
    - **Fallback:** lazy-load models on the first invoke and accept a slower first request. Document it.
13. **Plan weaknesses fixed in the README:** SROIE can't test the gate (no line items); Paddle in Lambda swapped for RapidOCR ONNX; the GT-gate audit added as the first milestone; the LayoutLMv3 GT-OCR caveat noted; the VLM experiment and LiLT fallback added.

---

## 6. Evaluation protocol

### 6.1 Metrics (all on CORD test unless stated)

| Metric | Definition | Why |
|---|---|---|
| Entity F1 (CORD convention) | micro F1 over (field, normalized value) entities; seqeval-style on BIO for token models | comparable to papers |
| TED accuracy | `max(0, 1 − TED(pred_tree, gt_tree)/TED(∅, gt_tree))` as in the Donut paper (verify formula) | measures nested structure, which F1 misses |
| Receipt exact match | all money fields correct | what an accountant cares about |
| Item grouping accuracy | % of GT items matched exactly (nm+cnt+price) | catches cross-wired rows |
| Auto-approval rate | `|AUTO_APPROVED| / N` | business value (touchless %) |
| Error catch rate | of receipts with ≥1 wrong money field, % routed to review | does the gate work |
| **False-accept rate** | of AUTO_APPROVED receipts, % with ≥1 wrong money field (report with a Wilson 95% CI; N is small) | **the safety metric** |
| Cost / 1k receipts | Lambda GB-s × price + S3/SQS/DDB; Textract list price | build-vs-buy |
| Latency p50/p95 | per stage (preprocess, OCR, KIE, gate) + end-to-end; cold vs warm | ops |

**Money field correctness** means integer equality after normalization. **Text fields** use normalized exact match (casefold, whitespace collapse) and report CER separately.

### 6.2 Systems compared
| ID | System |
|---|---|
| B0 | OCR + regex rules |
| M1 | LayoutLMv3 on GT OCR words (paper-comparable, not deployable) |
| M2 | LayoutLMv3 (v1, trained on GT) on PaddleOCR words |
| M3 | LayoutLMv3 (v2, trained on aligned OCR) on PaddleOCR words ← **production candidate** |
| M3q | M3 ONNX int8 (what Lambda runs) |
| T | Textract AnalyzeExpense |
| V0/V1 | Qwen-VL zero-shot / QLoRA (experiment) |

### 6.3 Threshold calibration
- Choose θ (money-field confidence) and `tol` on **val**, to maximize the auto-approval rate subject to **val false-accept ≤ 1%**. With N=100 that is noisy: say so, and report the CI.
- Freeze θ, then run test once.
- Also plot the auto-approval vs false-accept trade-off curve on val (a nice README figure).

### 6.4 Anti-self-deception rules
- Test is touched only by `make eval-final`, which records the git SHA and appends a row to `eval/results.csv`. No ad-hoc test notebooks.
- Every metric script has a unit test on a hand-built tiny example with a known answer.
- The ground-truth gate pass rate (§2.3) is reported. Our system's auto-approval rate can't legitimately exceed it by much, and if it does, something is wrong.
- Textract outputs are cached, so reruns cost $0 and can't drift.

---

## 7. Experiment plan

| # | Hypothesis | Method | Success criterion |
|---|---|---|---|
| E1 | The gate's formulas match CORD semantics | run the gate on **GT parses** of train+val | ≥ 85% of GT receipts pass or are correctly "uncheckable"; every GT *failure* is inspected and classified (annotation error vs missing formula variant) |
| E2 | Preprocessing helps OCR | val OCR CER/word-recall with vs without crop/deskew; 960 vs 1280 px | choose the setting with the best recall at acceptable latency |
| E3 | Our fine-tune is correct | M1 entity F1 on test | within ~1.5 pt of the paper's base number (verify the target) |
| E4 | Training on aligned OCR beats GT-trained on real OCR | M3 vs M2 | M3 > M2 entity F1; otherwise debug alignment |
| E5 | int8 is safe | M3q vs M3 | Δ F1 ≤ 0.5 pt, latency ↓ ≥ 1.5× |
| E6 | The gate bounds posting error | false-accept rate of M3q at val-chosen θ | test false-accept ≤ ~2% with a reported CI, at auto-approval ≥ ~60% (targets are guesses; revise after E1) |
| E7 | Build vs buy | M3q vs T on CORD and the SROIE-total subset | a table; the conclusion is written honestly whichever way it goes |
| E8 | VLM challenger | V0, then maybe V1 | report F1, latency, hallucinated-number rate; no ship decision needed |
| E9 (opt) | Permissive license costs little | LiLT vs LayoutLMv3 | Δ F1 reported |

---

## 8. Operations (the AWS deployment)

- **Idempotency.** Object key = `incoming/{sha256}.{ext}`, so the same bytes give the same key. The handler does a DynamoDB conditional put (`attribute_not_exists(doc_id)`) before processing, so a duplicate SQS delivery becomes a no-op. Final writes are conditional on `status=PROCESSING`.
- **Retries / DLQ.** SQS visibility timeout = 6 × Lambda timeout (AWS guidance), `maxReceiveCount=3` → DLQ, and a CloudWatch alarm on DLQ depth > 0. Batch size 1 with `ReportBatchItemFailures`.
  - Poison inputs (corrupt image) are caught and routed to `review_queue` with `reason=UNREADABLE`, not retried forever.
- **Observability.**
  - Structured JSON logs with `doc_id`, stage, `duration_ms`, `model_version`, `decision` and reasons.
  - Embedded Metric Format for `auto_approved`, `needs_review` and per-stage latency.
  - **Never log raw receipt text or amounts at INFO.**
- **Cost estimate (verify prices):**
  - Lambda: 3 GB × ~5 s × 1,000 invocations ≈ 15k GB-s ≈ $0.25 if beyond free usage.
  - Textract AnalyzeExpense: ~$0.01/page × ~130 pages ≈ $1.30.
  - ECR: ~1–2 GB stored ≈ $0.10–0.20/month.
  - S3/SQS/DynamoDB/CloudWatch: cents.
  - **Total target < $2.** The $5 budget alarm is set *before* `make aws-up`.
- **IAM least privilege.** The Lambda role gets `s3:GetObject` on `incoming/*` only, `sqs:ReceiveMessage/DeleteMessage` on the one queue, DynamoDB `PutItem/UpdateItem/GetItem` on its tables only, and logs. **No `textract:*` for the Lambda.** The Textract baseline runs from a local script under the human's profile.
- **Guardrails.** Reserved concurrency = 2. S3 lifecycle expires `incoming/` after 7 days. Block public access. SSE-S3 encryption. ECR lifecycle keeps the last 3 images.
- **PII.** Receipts can contain partial card numbers, names and phone numbers. CORD is public, but design for real uploads: 7-day retention, no raw text in logs, the review UI is local-only, and the README has a data-handling note.
- **Teardown.** `make aws-down` = `terraform destroy` plus an emptied bucket and ECR (`force_destroy=true` on the dev bucket and repo). Run it the same day as the demo recording.

---

## 9. Session plan (3 chats)

| Session | Goal | Core scope | Optional | Exit evidence |
|---|---|---|---|---|
| **1. Deterministic core** | Prove the money rules work on perfect data, and get OCR + a dumb baseline. | loader, money parser, gate C1–C5, E1 GT audit, token stats, OCR cache, alignment, regex baseline | — | E1 report, B0 metrics, alignment coverage |
| **2. Model & review app** | An ML extractor plus a human review screen, all local. | LayoutLMv3 v1/v2, grouping, val calibration of θ, `process()`, DynamoDB Local, Streamlit review app | LiLT, VLM zero-shot | M1–M3 val table, 5-fixture demo, accessible UI |
| **3. Cloud & verdict** | Run it serverless, compare with Textract, publish honest numbers. | ONNX int8, Lambda, Terraform, 20-receipt AWS run, Textract, eval-final, docs | SROIE Textract, VLM QLoRA | AWS evidence, empty resources after teardown, results.csv |

**Why split here.** The gate is the heart of the project and needs no ML, so Session 1 proves it on ground truth first. If the gate's formulas don't fit CORD, every later number is meaningless. Session 2 adds the model and the human review loop locally, where iteration is free. Session 3 is the only one that costs money, so it's done once, with everything frozen, and torn down the same day.

**What we simplified for explainability.** We use **one storage backend: DynamoDB**, run locally via DynamoDB Local and in AWS, instead of Postgres + DynamoDB with two implementations. PaddleOCR runs on CPU once, with results cached, which avoids CUDA conflicts. VLM and LiLT are optional. Every gate failure is shown as a human sentence.

## 10. Interview narrative and hard questions

**30-second pitch.** "Extraction models are probabilistic, money isn't. I fine-tuned LayoutLMv3 on CORD and measured the gap between paper-style ground-truth OCR and my real OCR. Then I put a deterministic accounting gate in front of the ledger and measured what matters: X% of receipts post touchlessly with a Y% false-accept rate (CI shown). It runs serverless on AWS for about $Z per 1k receipts, and I benchmarked it against Textract."

**Hard questions and honest answers:**
- *"Your F1 is lower than the paper's."* The paper uses ground-truth OCR. Here are both numbers, and the gap is the OCR error budget.
- *"What does your gate miss?"* Item names, cross-wired items whose sum is still consistent, and receipts with no checkable structure (these go to review). Here's the measured false-accept rate with its CI.
- *"Why not GPT/VLM?"* I measured one: accuracy, latency and hallucinated numbers are all in the table. It has no CPU-serverless path, and its output would still need the gate.
- *"Why SQS between S3 and Lambda?"* Backpressure, a controllable retry count, a DLQ, and batch-failure reporting. Direct S3 async invoke hides failures.
- *"How do you know int8 didn't hurt?"* A parity test in CI on val: Δ F1 ≤ 0.5.
- *"N=100 test receipts — is that meaningful?"* It's thin, which is why I report CIs, 3 seeds and a frozen threshold chosen on val.
- *"Commercial use?"* LayoutLMv3 is NC-licensed. LiLT (MIT) is the measured fallback.

---

## 11. ADRs (`docs/decisions/`)
- 0001 OCR+layout model (LayoutLMv3) over OCR-free for production
- 0002 RapidOCR ONNX in Lambda, PaddleOCR offline
- 0003 S3 → SQS → Lambda over direct invoke / Fargate
- 0004 DynamoDB everywhere (DynamoDB Local for dev): one storage implementation
- 0005 Integer minor units + Decimal; no floats for money
- 0006 Gate routing: "uncheckable ⇒ review"
- 0007 Threshold selection on val with a false-accept constraint
- 0008 License posture (LayoutLMv3 NC, LiLT fallback)
- 0009 VLM as experiment only
