# PROGRESS — 03-invoice-intelligence

The handoff file between chats. Read it first in every session, and update it at the end of every session.

| Session | Status | Date | Notes |
|---|---|---|---|
| 1 | done, committed | 2026-11-20 | All Core items done. Optional items not started. |
| 2 | done, pending commit approval | 2026-11-21 | All Core items done and exit checks run on real model output (see below). Optional (LiLT, VLM) not started. |
| 2b | reframe done, pending commit approval | 2026-11-21 | Expense-claim checker (ADR 0011): `Receipt.claimed`, gate check C6, upload `claimed` field, claim gap in the UI, E10 simulated-claims report. |
| 3 | Core done except Textract (blocked by the AWS Free plan, ADR 0014) | 2026-12-09 | ONNX fp32 shipped (ADR 0013); AWS deployed, demoed and destroyed (E7); eval-final run once (E8) |

## Session 2 results (validation split; test untouched)
**Models.** `.venv-train` = torch 2.11.0+cu128, transformers 5.23.0 (CUDA verified on the RTX 4060). v1 (GT words) and v2 (aligned OCR words) each trained 20 epochs, batch 4 x 4 accumulation, fp16, seed 42, about 21 min each, peak VRAM 4.6 GB. Best epoch by val word-level seqeval F1: v1 0.9585, v2 0.9198. Weights in `runs/*/best` (not committed); `models/model_card.json` records them.

| System | Entity F1 | TED acc | Item grouping | Receipts exactly right | Auto-approved (theta .995) | Wrong among auto |
|---|---|---|---|---|---|---|
| B0 regex | n/a | n/a | n/a | 60.0% | 43.0% | 1 of 43 |
| M1 v1 on GT words | 0.9525 | 0.9317 | 0.8643 | 94.0% | 43.0% | 0 of 43 |
| M2 v1 on OCR words | 0.7380 | 0.7569 | 0.2624 | 86.0% | 35.0% | 0 of 35 |
| M3 v2 on OCR words | 0.7690 | 0.7856 | 0.2760 | 85.0% | 9.0% | 0 of 9 (CI 0.0 to 29.9%) |

Source: `eval/results_val.csv` (`make eval`), per-field in `eval/reports/per_field_val.md`.
- **E3 (M1 near the paper):** M1 0.9525 on val. CONTEXT's paper figure (about 96.6) is still marked verify and was not checked against the primary source, so the 1.4-point gap is only indicative; this is val, not test. Not quoted in the README (AGENTS 4).
- **E4 (M3 > M2):** met, 0.769 vs 0.738. Alignment was not the bottleneck (val coverage 93.0%).
- **Where the OCR error budget goes:** money fields are fine (M3 F1: total 0.947, subtotal 0.962, item price 0.954, tax 0.867), item names (0.492, exact text) and quantities (0.743) are not.
- **Assembly ceiling (GT tags through `assemble`, val):** entity F1 0.9815, TED 0.9636, item grouping 0.8914. Grouping loses to wrapped names and skewed photos (columns at different heights); `eval/oracle_assembly.py`.
- **E6 calibration:** rule picks theta 0.995, tol_rel 0 (frozen in `configs/default.yaml`): 9 of 100 auto-approved, 0 wrong, all 15 wrong receipts held. Curve: `eval/theta_curve.csv`, `eval/reports/e6_tradeoff.png`, ADR 0007. At every theta 0.5 to 0.99 exactly one wrong receipt stays among the auto-approved: `val_0029` (ground truth has a subtotal and no total; the model labelled the same, correct amount as the total).
- **512 tokens:** no val receipt was truncated by any model (`truncated_receipts` 0).
- **Of the 36 held receipts in the seeded app, 28 are held only for low confidence and 8 for a failed check.**
- **Uploads (real model, GPU):** first new photo took about 3.9 s end to end; the same photo again was a no-op; a corrupt file was refused with a plain 422.

**Exit checks.** (1) M1 within about 1.5 F1 of the paper: indicative only, see E3. M3 > M2: yes. (2) Real DynamoDB Local in Docker, 40 val receipts seeded from M3: 4 auto-approved, 36 held. `val_0002` was fixed in the UI (item removed, subtotal and tax entered), approved with Ctrl+Enter, and appears in the ledger as APPROVED/corrected; counts 4 / 36 / 0 -> 4 / 35 / 1; one correction saved. (3) Accessibility review run; contrast failures (field underline 1.51:1, placeholder 3.76:1, rail hint 4.10:1) and keyboard/semantics issues fixed; `impeccable detect` reports nothing.

**UI.** React + TypeScript + `motion` over a FastAPI backend (ADR 0010, human decision). `PRODUCT.md`, `DESIGN.md` and `.impeccable/` hold the product and design records. An independent finish reviewer gave a "fix" verdict twice; all its material items were then fixed but the last batch was verified by my own screenshots, not a third review. Loading and error states exist in the source; a clean error-state screenshot was not captured.

## Decisions for the human
- **val_0029 and the false-accept definition (ADR 0007).** Under the strict definition one receipt keeps the val false-accept above 1% at every theta below 0.995, which is why only 9% are auto-approved. Treating receipts whose ground truth has no total as an amount-level check would give theta 0.95: 68 auto-approved, 0 wrong among the other 67. Not applied, because it changes a metric after results exist. Decide before `make eval-final`.
- C5 stays strict (decided 2026-11-20); revisit only if you want more auto-approval.

## Session 3 results (2026-12-09)
- **E5 ONNX:** fp32 shipped; int8 kept F1 (+0.02 pt) but auto-approved 0/100 val vs 10/100 (ADR 0013). int8 is excluded from the Lambda image.
- **Lambda image:** `make lambda-build`, 2.39 GB, smoke test in the container: model load 1.2 s, receipt 1.5 s cold / 1.2 s warm on the laptop CPU. `make test`: 128 passed, 1 skipped.
- **E7 AWS (approved by the human):** Terraform apply (23 resources, ap-south-1, `TF_VAR_aws_profile=default`, `TF_VAR_reserved_concurrency=-1`), `python -m scripts.aws_demo --profile default`, then `terraform destroy` (23 destroyed). Tagged-resource listing 0; direct checks: 0 functions, mappings, tables, queues, log groups, buckets, ECR repos. 20 receipts -> 20 rows in 31 s; cold init 4.6 s; warm p50 2.1 s / p90 3.1 s; peak 1,819 MB; duplicate no-op; corrupt -> NEEDS_REVIEW/UNREADABLE; poison -> DLQ in 18.6 min. `eval/reports/e7_aws_demo.{md,json}`.
- **Textract (approved, not run):** `SubscriptionRequiredException` in ap-south-1 and us-east-1; account plan FREE/ACTIVE (ADR 0014). $0 charged. Script and cache ready.
- **E8 eval-final (approved, run once, git f653229):** B0 exact 47.0%, auto 28.0%, FA 2/28; M3-onnx exact 77.8% (n=99), auto 10.1%, FA 1/10 as scored; that one (`test_0037`) is a CORD label error (TOTAL 20.000 stored as `total_etc`), 0/10 on inspection. `test_0039`: OCR found no words. `eval/results.csv`, `eval/reports/e8_final_test.md`.

## Next step (exact first action for the next chat)
1. Optional, needs the human: upgrade the AWS account from the Free plan, then `make textract` (≈ $1, 100 pages) and `make eval-final` to add the Textract row (B0 and M3-onnx are not re-scored).
2. Demo GIF (upload -> review -> fix -> ledger) for the README; a11y review of the review app.
3. Check the LayoutLMv3 paper figure and the SROIE licence before quoting either in the README.
4. Rename the Makefile's AWS profile default (`capstone`) or create that profile; this machine only has `default`.

## Decisions taken (human)
- **C5 payment check: keep STRICT** (decided 2026-11-20). 26 of 900 ground-truth receipts (2.9%) fail C5 while C3/C4 passed (14 split payments, 12 wrong cash/change labels); they route to review. ADR 0006.
- **`data/_hf/` deleted** (2.2 GB raw parquet shards, 2026-11-20, with human approval). If `data/cord/` is ever wiped, `make data` re-downloads; HF downloads stalled here, so use resumable `curl`.
- **React instead of Streamlit** (2026-11-20, ADR 0010).

## Measured facts (replace CONTEXT "(verify)" items here first)
- **CORD-v2 splits:** 800 / 100 / 100 (confirmed from parquet row counts). Unpacked images + labels: 2,211 MB; raw shards 2,200 MB (so "about 2.3 GB" in CONTEXT is right in total). 3 images are duplicates across splits (OCR cache has 1,027 files for 1,030 images).
- **Top-level `ground_truth` keys:** `gt_parse, meta, valid_line, roi, repeating_symbol, dontcare` on all 1,000 (`eval/reports/cord_keys.md`). `roi` is `{}`, `repeating_symbol` and `dontcare` are empty lists in the receipts checked.
- **`valid_line` contains only the labelled lines:** median 20 words per receipt, no header/footer text. The paper-style training words are therefore far fewer than a full OCR read; OCR words per receipt are about the same count in token terms (median 47 vs 48), because CORD photos are tightly cropped.
- **`menu` quirk:** a dict for 431 receipts (single item), a list for 569. `menu[].sub` (modifiers) on 157 receipts. `void_menu` on **1** receipt only (train_0279), so the gate's void handling is barely exercised by real data.
- **List-valued fields:** some money fields hold a list of printed values (e.g. total `['55,834','55,800']`, two cash payments). Policy: take the last value (`src/data/loader.py:scalar`). E1 supports this choice.
- **Field presence (all 1,000):** total 97.2%, subtotal 66.2%, tax 44.0%, service 12.3%, discount 7.3%, cash 64.8%, change 62.0%, card 15.1%, e-money 5.1%.
- **Items per receipt:** median 2, mean 2.58, p95 7, max 22; 431 receipts have exactly 1.
- **E1 (gate on ground-truth parses, train+val, N=900):** pass 828 (92.0%), correctly uncheckable 22 (no total labelled), failures 50 → **94.4% pass-or-uncheckable** vs target ≥ 85%. Every failure classified in `eval/e1_classification.yaml`: 14 split payments, 12 payment-field annotation errors, 6 unexplained item-vs-subtotal gaps, 6 unlabelled tax, 4 mislabelled fields, 3 mis-scaled numbers, 2 item/payment disagreements, 2 inconsistent tax/total, 1 missing formula variant (subtotal that includes tax; one receipt, not added).
- **Gate GT auto-approve ceiling:** 92.0% (CONTEXT 6.4). A model that auto-approves much more than this is suspect.
- **Token lengths (512-token risk):** 0 of 1,000 receipts exceed 512, on GT words and on OCR words (max 296; p99 223). **No sliding window needed**; keep the `truncated=true → review` guard anyway (`eval/reports/token_lengths.md`).
- **E2 preprocessing (val, N=100, word recall / median OCR ms):** raw 0.9535 / 1,338; 960 px 0.9522 / 1,244; **1280 px 0.9547 / 1,577**; crop+deskew 1280 px 0.9491 / 1,717. Chosen: `resize1280`. Differences are tiny, so this is a cheap default, not a proven gain. Crop changes coordinates, so using it would need a stored transform for alignment.
- **OCR speed (RapidOCR, CPU):** about 1.2–1.8 s per image; full 1,030-image cache ≈ 25 min.
- **Alignment (val):** mean ground-truth word coverage 93.0%; 11 of 100 receipts below 85%. Session 2 should inspect those 11 before training on aligned labels.
- **B0 regex baseline (val, N=100):** total exact 79.6% (n=98), subtotal 70.2% (n=67), tax 57.5% (n=47), service 53.8% (n=13), discount 66.7% (n=6); whole receipt exact 60.0%; auto-approval 43.0%; false-accept 2.3% (1/43, `val_0077`: tax missed but items sum to total); error-catch 97.5% (39/40). See `eval/results_val.csv`.
- **SROIE:** 30 receipts from `jsdnrs/ICDAR2019-SROIE` test split (its card says CC-BY-4.0; **verify** before the README license table). Totals have cents (`193.00`), so money parsing uses `minor_digits=2` there. Not yet scored.

## Reframe: expense-claim checker (ADR 0011)
- C6 compares the claimed amount with the receipt total (N/A without a claim, so earlier results are unchanged; theta/tol not re-tuned).
- E10 (`.venv/Scripts/python -m eval.claims_sim`, SIMULATED claims, val, seed 42): totals right 90/98 (91.8%); model read no total on 7/98; honest claims cleared with no person 9/98; honest claims flagged by C6 1/98; bad claims held 98/98, auto-approved 0/98 (95% CI 0.0% to 3.8%).
- `make test`: 106 passed (ruff, mypy, pytest).

## Explain it in 5 sentences (update each session)
0. The use case is now expense claims: a person uploads a receipt and the amount they claim, and the system checks the receipt adds up and that the claim matches its total (simulated on val: every padded or mistyped claim was held).
1. A receipt photo is read by OCR, and a rule-based accounting check decides whether the numbers add up before anything is filed.
2. The check is plain arithmetic (items + tax + service − discount = total), so it cannot invent numbers, and a receipt it cannot verify goes to a person.
3. A layout model (LayoutLMv3) now reads the receipt: on the dataset's own words it scores F1 0.95, but on real OCR output 0.77, because item names and quantities are hard while the money fields stay around 0.95.
4. At the confidence threshold chosen on validation the system files 9% of receipts by itself, none wrong, and sends every wrong one to a person; only 100 receipts were available, so that figure is uncertain (95% interval 0 to 30%).
5. A React review app shows each held receipt with the reason in plain words, lets a person fix it and press the stamp, and saves the fix as new training data; the same pipeline ran on AWS (S3 -> SQS -> Lambda -> DynamoDB) at about 2 s per receipt and was torn down the same day.
6. On the untouched test split the shipped model got 77.8% of receipts fully right against 47.0% for rules, filed 10% by itself, and its one apparent mistake turned out to be a missing label in the dataset.

## What broke / decisions taken
### Session 3 additions
- New AWS accounts have a Lambda concurrency quota of 10 and AWS keeps all 10 unreserved, so `reserved_concurrent_executions = 2` failed; the failed apply left the function tainted and Terraform recreated it on the next apply.
- Textract is not available on the AWS Free plan (SubscriptionRequiredException). Upgrading is the human's call.
- 13 test images are over Textract's 5 MB byte limit; the script re-encodes them as JPEG q95 (12 needed it after measuring).
- Docker Desktop stopped mid-session (push failed with a missing named pipe); restarted and re-pushed.
- The Makefile's `aws-up` runs `terraform apply` without `-auto-approve`, so it waits for typed confirmation; the session ran the same steps by hand after showing the plan.
- `test_0037` scored as a false accept is a label error in CORD (`total_etc` instead of `total_price`); kept as scored, explained in E8.
- `uv`/`make` were installed but missing from the Bash tool's PATH; PowerShell with the refreshed PATH works. Use PowerShell for `make`.
- **Hugging Face downloads stalled at 0 bytes** (both `load_dataset` and `snapshot_download`) while `curl` worked at ~1 MB/s. Fixed by fetching the parquet shards with resumable `curl` into `data/_hf/cord/data/`; `make data` unpacks local shards and only falls back to `snapshot_download` if they are absent.
- A first draft of the gate subtracted void prices that CORD stores as negative numbers, which added them instead; found via the void_menu fixture, fixed with `abs()` and a test.
- Parser fixes found through E1: `39,200,00` (cents as last group), fractional quantities (`0.5` → no count, not 0), list-valued fields, `change` stored with either sign.
- Gate deviation from CONTEXT §4.2: auto-approval needs a total and a passing C3/C4 (C2 alone is not enough). ADR 0006.
- RapidOCR used offline as well as in Lambda instead of PaddleOCR. ADR 0002.
- `.env.example` had a stale `POSTGRES_URL`; removed (storage is DynamoDB Local).
- `rapidocr-onnxruntime` pulls non-headless `opencv-python`; the Lambda image must use `opencv-python-headless` only (Session 3).
- Not done (optional, per AGENTS): none of the Session 1 Optional items exist; `pre-commit install` not run (needs a first commit).

### Session 2 additions
- torch (2.6 GiB) took about 45 min at ~1 MB/s; the user's `cuda_env` (Python 3.10, torch 2.5.1+cu121, CUDA works) could not be reused because the project is pinned to Python 3.12.
- The Hugging Face client stalled again for LayoutLMv3 weights; fetched with `curl -L -C -` into `models/layoutlmv3-base/`.
- v2 training was killed once when a chat session ended (epoch 2); restarted from scratch.
- Docker Desktop's engine did not start at first and the DynamoDB Local jar fails on this Windows JDK 21; real DynamoDB Local ran only once Docker was started by hand. A moto server was used briefly for UI work; no reported number came from it.
- Bugs found by looking: ground-truth key words (`is_key`, "Total:", "PB1:") were tagged as values (oracle F1 0.920 -> 0.969 once fixed); entities sorted by y-centre glued items together (grouping 0.76 -> 0.89 by sorting rows then x); tree edit distance was order-sensitive (TED 0.64 -> 0.96 by sorting keys, as Donut does); the low-confidence explanation read "wasn't sure (99% sure)" and low-confidence figures were drawn struck-through like failed maths (both fixed).
- A browser tab kept stale CSS from Vite's dev server after edits; verify UI changes against the production build (`make web-build`, served by the API on :8000).
- Not done: Optional items (LiLT, VLM challenger); `make export` and everything cloud is Session 3.

## Money spent
- AWS: $0.00 in Cost Explorer on 2026-12-09 (it lags up to a day; the demo used only free-tier volumes; Textract was refused, so not billed) · Other: $0.00
