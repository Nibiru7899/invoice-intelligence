# PROGRESS — 03-invoice-intelligence

The handoff file between chats. Read it first in every session, and update it at the end of every session.

| Session | Status | Date | Notes |
|---|---|---|---|
| 1 | done, pending `make test` + commit approval | 2026-11-20 | All Core items done. Optional items not started. |
| 2 | not started | | |
| 3 | not started | | |

## Next step (exact first action for the next chat)
1. Ask the human the **C5 question** (see "Decisions to take" below) and record the answer in ADR 0006.
2. Read `AGENTS.md` §6 "Session 2" and CONTEXT §3, §4 (architecture + component table), §5 (items 2, 3, 8, 11), §6.2–6.4, §7 (E3, E4, E6).
3. Then `make setup-train` (separate env, torch + CUDA; never mixed with the OCR env) and verify the GPU with `nvidia-smi`.
4. Start the LayoutLMv3 v1 fine-tune on ground-truth words (`valid_line`) in the background; log to `runs/<id>/log.txt`.

## Decisions to take (human)
- **C5 payment check: strict or advisory?** 26 of 900 ground-truth receipts (2.9%) fail C5 while C3/C4 passed: 14 split payments, 12 wrong cash/change annotations. Today any C5 failure routes to review (strict, safe). Advisory would add up to ~3 points of auto-approval and weaken the independent cross-check. Decide before θ is calibrated.
- **Delete `data/_hf/` (2.2 GB)?** It holds the raw parquet shards; everything in it is already unpacked into `data/cord/`. Kept until the human says delete (AGENTS rule 9).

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

## Explain it in 5 sentences (update each session)
1. A receipt photo is read by OCR, and a rule-based accounting check decides whether the numbers add up before anything is filed.
2. The check is plain arithmetic (items + tax + service − discount = total), so it cannot invent numbers, and a receipt it cannot verify goes to a person.
3. Tested on the human labels themselves, the check clears 94.4% of 900 receipts, which tells us the formulas fit this dataset and the rest are mostly labelling mistakes or split payments.
4. A deliberately dumb baseline (find "TOTAL", take the number next to it) gets 79.6% of totals right and, behind the check, auto-files 43% of receipts with one wrong filing in 43.
5. The next session trains a layout model (LayoutLMv3) to beat that baseline while keeping the same safety check.

## What broke / decisions taken
- `uv`/`make` were installed but missing from the Bash tool's PATH; PowerShell with the refreshed PATH works. Use PowerShell for `make`.
- **Hugging Face downloads stalled at 0 bytes** (both `load_dataset` and `snapshot_download`) while `curl` worked at ~1 MB/s. Fixed by fetching the parquet shards with resumable `curl` into `data/_hf/cord/data/`; `make data` unpacks local shards and only falls back to `snapshot_download` if they are absent.
- A first draft of the gate subtracted void prices that CORD stores as negative numbers, which added them instead; found via the void_menu fixture, fixed with `abs()` and a test.
- Parser fixes found through E1: `39,200,00` (cents as last group), fractional quantities (`0.5` → no count, not 0), list-valued fields, `change` stored with either sign.
- Gate deviation from CONTEXT §4.2: auto-approval needs a total and a passing C3/C4 (C2 alone is not enough). ADR 0006.
- RapidOCR used offline as well as in Lambda instead of PaddleOCR. ADR 0002.
- `.env.example` had a stale `POSTGRES_URL`; removed (storage is DynamoDB Local).
- `rapidocr-onnxruntime` pulls non-headless `opencv-python`; the Lambda image must use `opencv-python-headless` only (Session 3).
- Not done (optional, per AGENTS): none of the Session 1 Optional items exist; `pre-commit install` not run (needs a first commit).

## Money spent
- AWS: $0.00 · Other: $0.00
