# AGENTS.md — Project 3: Receipt & Invoice Intelligence

## 0. Start here (read first in every new chat)

This folder is **self-contained**. A new chat needs nothing outside it.

**How to run a session.** Open a chat with this folder as the working directory and say:
> "Read `AGENTS.md` fully and `docs/PROGRESS.md`. Then read only the `CONTEXT.md` sections listed for Session N. Do **Session N only**, finish its exit checklist, and update `docs/PROGRESS.md`."

**Sessions:** **3 sessions.** Session 1: Deterministic core (data, money parser, accounting gate, OCR, baseline). Session 2: Model and review app. Session 3: Cloud and verdict. One session = one chat, finished completely: every exit-checklist box ticked, with command output shown. If a session can't finish, write exactly where it stopped in `docs/PROGRESS.md` instead of leaving half-done work unexplained.

**Machine:** Windows 11 · i7-13650HX (14C/20T) · 24 GB RAM · RTX 4060 Laptop **8 GB VRAM** (Windows reports 4 GB; `nvidia-smi` shows 8 GB) · D: ~290 GB free (all data goes on D:) · Python 3.12 · Docker Desktop (WSL2) · Git · AWS CLI v2 · Ollama (`qwen2.5-coder:7b`)

One-time machine setup. Skip any line that's already done; each is safe to re-run:
- `winget install --id=astral-sh.uv -e` installs `uv` (Python and dependency manager).
- `winget install --id=ezwinports.make -e` installs `make`, so every repo uses the same `make` targets.
- `C:\Users\<you>\.wslconfig` caps Docker/WSL2 at `memory=10GB` and `processors=8`, so Docker can't starve the laptop.
- GPU in Docker check: `docker run --rm --gpus all nvidia/cuda:12.4.1-base-ubuntu22.04 nvidia-smi`.
- AWS, before any cloud step:
  1. Choose the **Free plan** when creating the account. On it, AWS can only spend your credits and can't bill your card until you upgrade (verify current terms on the signup page).
  2. Turn on MFA for root, then never use root again.
  3. Create an IAM user and run `aws configure --profile capstone`. Use region `ap-south-1`.
  4. Create a **$5 budget alarm** (Billing → Budgets) before anything else.

**Cost:** **≤ $2 total.** Textract on the 100 test receipts ≈ $1 (ask first; results are cached so it's paid once). Lambda, SQS, DynamoDB and S3 stay within free usage at this volume; ECR storage costs cents. Only Session 3 touches AWS and it ends with `make aws-down`. **₹0 mode:** skip Textract and AWS; the local pipeline is still a complete project. **Your account has ~$140 in AWS credits** (Free plan), which covers this many times over. Credits **expire** (Free plan ≈ 6 months after account creation; check Billing → Credits for the exact date), so do this project's AWS session before then. Credits don't make carelessness free: teardown still happens the same day.

**Paid-service traps (never use without asking):** Textract beyond the single cached run, SageMaker, RDS, NAT gateways, Lambda provisioned concurrency, ECR images left after demo, CloudWatch logs without a retention period (set 7 days), Hugging Face Inference Endpoints. Use only the free, open-source, self-hosted versions listed in CONTEXT.md.

**Keep it simple.** Every task is marked **Core** or **Optional**. Do Optional items only after all Core exit checks pass. If a Core item turns out much harder than planned, choose the simpler option and record why (ADR + PROGRESS).

**Explainability.** Each session ends by updating:
- the README section **"How it works, in plain English"**, so a non-expert can follow it;
- the "Explain it in 5 sentences" box in `docs/PROGRESS.md`;
- the "what broke" log.

Every metric in the README is defined in one plain sentence.

**UI/UX rules for this project.** Whenever a session builds or changes a screen:
1. Invoke the **`impeccable`** skill *before* writing UI code. Use it for the design direction and again for a polish/audit pass when the screen works.
2. Invoke **`dataviz`** before making any chart.
3. Invoke **`design:ux-copy`** for labels, button text, empty states and error messages.
4. Invoke **`design:accessibility-review`** before the session's exit checklist.

House rules:
- One primary action per screen.
- Every data view has loading, empty and error states.
- Every metric has a plain-language tooltip ("Calibration error: how far predicted % is from what really happened").
- Numbers are formatted (thousands separators, units, ₹/$/IDR).
- Use a colour-blind-safe palette.
- Nothing on screen needs the README to be understood.

**End of every session:**
1. Run `make test`.
2. Update `docs/PROGRESS.md`.
3. Ask the human before committing, then commit with Conventional Commits.
4. Write the exact first step of the next session in PROGRESS.

---

## 1. Mission
Turn receipt images into ledger records, where **no money value is auto-posted unless a deterministic accounting gate verifies it**.
Benchmark a self-hosted OCR + LayoutLMv3 pipeline against regex rules, AWS Textract and a VLM challenger, and deploy it as S3 → SQS → Lambda.
**[CONTEXT.md](CONTEXT.md) is the source of truth** for design, data facts and metrics. Read the relevant section before changing behaviour.

## 2. Commands (all planned; none exist yet)
| Command | Does | Notes |
|---|---|---|
| `make setup` | `uv sync`, pre-commit install | CPU-only deps by default |
| `make setup-train` | separate env/container with torch + CUDA | never mixed with Paddle (CONTEXT §5.6) |
| `make data` | download CORD-v2 (HF) + SROIE subset into `data/` | idempotent, checksum logged |
| `make audit` | E1: run the gate on ground-truth parses → `eval/reports/e1_gt_gate.md` | CPU, < 1 min |
| `make ocr` | PaddleOCR over all splits → `data/ocr_cache/*.json` | long: run in background |
| `make train` | fine-tune LayoutLMv3 (v1 GT, v2 aligned OCR) | GPU, long: background |
| `make export` | ONNX + int8 + parity test | fails if Δ F1 > 0.5 |
| `make eval` | val metrics for all systems → `eval/results_val.csv` | never touches test |
| `make eval-final` | **test** metrics, records git SHA | human runs it, once per model family |
| `make run` | docker compose: DynamoDB Local; then `make api` + `make web` (React UI, ADR 0010) | |
| `make test` | ruff, mypy, pytest (fixtures only) | must pass before any commit |
| `make aws-up` / `make deploy` / `make aws-down` | Terraform apply / push image + update Lambda / destroy | **human approval required** |
| `make textract` | Textract baseline on test, cached | **human approval required** (costs money) |

## 3. Repo map
| Path | Purpose | Must not contain |
|---|---|---|
| `src/preprocess/` | EXIF orient, crop, deskew, resize | model code |
| `src/ocr/` | OCR adapters (PaddleOCR local, RapidOCR ONNX) behind one `OcrEngine` protocol | label logic |
| `src/extraction/` | alignment, LayoutLMv3 inference, BIO → entities → row grouping → `Receipt` | money parsing |
| `src/validation/` | money normalizer, accounting gate (C1–C5), routing | ML imports (must stay pure Python) |
| `src/api/` + `web/` | FastAPI backend + React review UI (ADR 0010; replaces the Streamlit plan) | business rules (call `validation`) |
| `src/storage/` (to create) | `LedgerRepository` over DynamoDB (DynamoDB Local in dev, AWS in cloud: one implementation) | anything else |
| `models/` | exported ONNX + `model_card.json` (gitignored except the card) | checkpoints > 100 MB in git |
| `eval/` | metric code, reports, `results*.csv`, `textract_cache/` | ad-hoc notebooks touching test |
| `infra/terraform/` | all AWS resources | hand-created resources |
| `infra/lambda/` | Dockerfile + handler (thin; imports `src/`) | torch, paddle, transformers |
| `tests/` | unit + contract tests; `tests/fixtures/` holds **5 receipts** | full datasets |
| `data/` | gitignored downloads and caches | anything committed |
| `docs/decisions/` | ADRs (CONTEXT §11) | |

## 4. Hard invariants (NEVER)
- **Never use `float` for money.** Integer minor units or `Decimal` only, because binary floats corrupt sums.
- **Never auto-approve an "uncheckable" receipt.** If no gate check applied, nothing was verified.
- **Never tune anything on the test split.** It is N=100, and peeking makes every reported number fiction.
- **Never import torch, paddle or transformers in `src/validation` or `infra/lambda`.** They break the Lambda size and the purity of the gate.
- **Never log raw receipt text or amounts at INFO or above.** Receipts are PII.
- **Never commit images, datasets, `.env`, `*.tfstate` or model weights.** Licenses, size and secrets.
- **Never call Textract or create/destroy AWS resources without explicit human approval in chat.** It costs money and is shared state.
- **Never put one Paddle install and one CUDA torch install in the same environment.** The CUDA/cuDNN pins conflict.
- **Never quote a SOTA or price number in the README without a source link.** CONTEXT marks unverified ones.
- **Never claim a result you didn't run** (§8).

## 5. Conventions
- **Python 3.12, managed by `uv`.** Commit `uv.lock`. Dependency groups: `core`, `ocr`, `train`, `ui`, `dev`.
- **Lint/type:** `ruff check` + `ruff format`, and `mypy --strict` on `src/validation` and `src/storage` (relaxed elsewhere).
- **Tests:** pytest. Every metric and every gate check gets a hand-computed example test. Property tests (hypothesis) for the money normalizer: `parse(format(x, style)) == x`.
- **Schemas:** Pydantic v2 models in `src/extraction/schema.py`. `Receipt`, `LineItem`, `GateResult(decision, checks[], reasons[])`. These schemas are the only cross-module contract.
- **Logging:** `structlog` JSON. Required keys: `doc_id`, `stage`, `duration_ms`, `model_version`.
- **Naming:** snake_case modules. Model versions are `kie-layoutlmv3-v{N}-{gt|ocr}-{int8|fp32}`. Report files are `eval/reports/e{N}_{slug}.md`.
- **Config:** `configs/*.yaml` loaded into Pydantic settings, with env overrides. No magic numbers in code (tolerances, θ, image sizes).
- **Commits:** Conventional Commits (`feat(gate): add C5 payment check`). One logical change each.
- **Terraform:** one root module in `infra/terraform/`. Variables have descriptions. Tags `project=invoice-intel`, `owner`, `ttl`. `force_destroy=true` on the dev bucket and ECR. Remote state not required (local state is gitignored).

## 6. Session plan (each session = one chat, finished fully)

### Session 1: Deterministic core (no ML training yet)
**Read:** CONTEXT §1, §2, §4.2, §5 (items 1, 4, 6, 11), §6.1, §7 (E1, E2).
**Core**
- [ ] Scaffold: uv with dependency groups (`core`, `ocr`, `train`, `ui`, `dev`), Makefile, pre-commit, CI, `docs/PROGRESS.md`.
- [ ] 5-receipt fixture: simple, tax+service, void_menu, single-item dict `menu`, no subtotal.
- [ ] `make data`: CORD-v2 from Hugging Face, plus about 30 SROIE receipts.
- [ ] Loader that normalizes `menu` dict→list, plus a key-union report → `eval/reports/cord_keys.md`.
- [ ] Money normalizer (integer rupiah, `Decimal`, never float) with property tests.
- [ ] Accounting gate C1–C5 plus routing ("uncheckable ⇒ review").
- [ ] **E1:** gate on ground-truth parses of train+val → `eval/reports/e1_gt_gate.md`, with every failure classified.
- [ ] Token-length distribution (LayoutLMv3 512-token risk) in PROGRESS.
- [ ] OCR cache for all splits: PaddleOCR on **CPU** (simplest; ~20 min once, in the background) or in a GPU container → `data/ocr_cache/`. E2 preprocessing check on val.
- [ ] OCR↔ground-truth word alignment with coverage %, plus the B0 regex baseline on val.

**Exit checklist**
- [ ] `make audit`: pass + uncheckable ≥ 85% on ground truth, or a documented reason with formula variants added.
- [ ] `make eval` prints B0 val metrics and alignment coverage.
- [ ] `make test` is green; PROGRESS has the data facts, replacing CONTEXT "(verify)" items.

### Session 2: Model and review app (local, GPU)
**Read:** CONTEXT §3, §4 (architecture + component table), §5 (items 2, 3, 8, 11), §6.2–6.4, §7 (E3, E4, E6).
**Core**
- [ ] LayoutLMv3-base fine-tune: v1 on ground-truth words, v2 on aligned OCR words. fp16, batch 2–4, in the background. If the 512-token limit is hit, use a sliding window.
- [ ] BIO → entities → row grouping → `Receipt` (Pydantic). Implement entity F1, TED accuracy and item grouping accuracy. Fill M1–M3 rows in `eval/results_val.csv`.
- [ ] θ and tolerance calibrated **on val** (max auto-approve subject to false-accept ≤ 1%), plus the trade-off curve.
- [ ] `process(image) -> (Receipt, GateResult)`: one pure function, used everywhere.
- [ ] Storage: **DynamoDB Local** in docker compose, the same API as the cloud, so there is one code path (no Postgres).
- [ ] **Review app (React + FastAPI, ADR 0010; was Streamlit).** Follow the §0 UI rules: `impeccable` first, `dataviz`, `ux-copy`, accessibility review.
  - Screens:
    - Inbox: queue with status chips and reasons.
    - Receipt view: image with box overlay next to extracted fields; the failed check is highlighted in plain words ("Items add up to 52,000 but the total says 25,000").
    - Edit: edit → re-check → approve.
    - Ledger: approved receipts.
  - Keyboard-friendly; every reason code has human text.
- [ ] Corrections are saved as new labeled examples.

**Optional:** LiLT run (MIT-licensed fallback, E9); a VLM zero-shot challenger (Qwen2.5-VL-3B 4-bit, E8).

**Exit checklist**
- [ ] M1 within ~1.5 F1 of the paper number, or the gap explained; M3 > M2 (or alignment debugged and explained).
- [ ] `make run`, then the 5 fixtures: ≥ 1 auto-approved, ≥ 1 in review, one fixed in the UI and shown in the ledger (table counts shown).
- [ ] The UI passes the accessibility review.

### Session 3: Cloud and verdict
**Read:** CONTEXT §4 (online diagram), §5 (items 5, 7, 9, 12), §6, §7 (E5, E7), §8, §10, §11.
**Core**
- [ ] ONNX export + int8 + parity test (Δ F1 ≤ 0.5 on val, else ship fp32).
- [ ] Lambda container image (onnxruntime, RapidOCR; no torch/paddle/transformers), handler with sha256 idempotency.
- [ ] **AWS (ask the human before `apply`):**
  - Terraform: S3, SQS + DLQ, Lambda (reserved concurrency 2), ECR, DynamoDB, alarms.
  - Upload 20 val receipts. Check that a duplicate upload is a no-op and that a corrupt file lands in review.
  - Record cold and warm latency, then run **`make aws-down`** the same day.
- [ ] **Textract (ask first, ~$1):** AnalyzeExpense on the 100 test receipts, cached, with the language caveat.
- [ ] `make eval-final` (the human runs it once): test metrics for B0, M3q and Textract, with the false-accept rate and its CI → `eval/results.csv`.
- [ ] README results tables generated from the CSV, license table, PII note, plain-English section, ADRs, demo GIF.

**Optional:** Textract on the SROIE subset; VLM QLoRA.

**Exit checklist**
- [ ] AWS demo evidence (CloudWatch latency, DLQ test); tagged resource listing is empty after teardown; spend recorded.
- [ ] Fresh clone → `make setup test` is green; README "Done when" all ticked.

## 7. Token and compute economy (for agents)
- **Don't open images in bulk.** Look at one image only when debugging a specific failure. Prefer JSON or box dumps.
- Develop against `tests/fixtures/` (5 receipts). Touch the full 1,000 only via `make` targets.
- Read CONTEXT.md **by section** (grep for the heading) rather than the whole file each time.
- Never print a full `ground_truth` JSON or OCR cache to the console. Use `head`, `jq` paths, or summary scripts.
- Run OCR, training and VLM jobs **in the background**. Log to `runs/<id>/log.txt` and read only the tail.
- **VRAM is 8 GB.** LayoutLMv3-base uses fp16 with batch 2–4 + grad accumulation. VLM is 4-bit with `max_pixels` ≤ ~1M. Close other GPU jobs (Ollama) first: `nvidia-smi` to check.
- Cache every expensive artifact (OCR, Textract, VLM outputs) keyed by image sha256, so reruns are free.
- Keep Docker/WSL under its 10 GB cap. Run one stack at a time.

## 8. Verification protocol
- Every claim of "works" or "improves" comes with the command that was run and its relevant output (numbers, row counts, test summary).
- Metric changes are reported as before→after on **val** with the same seed and config. Quote the `results_val.csv` rows.
- If something was not run (no GPU, no AWS approval), say "not verified" explicitly.
- A failing test is reported with its output, never skipped or `xfail`ed silently.

## 9. Stop and ask the human
- Before `make aws-up`, `make deploy`, `make aws-down`, or any `aws` CLI call that creates, modifies or deletes resources
- Before `make textract`, or any paid API call (state the page count × price)
- Before `make eval-final` (test split)
- When credentials, tokens or HF/Kaggle logins are needed. Never handle them yourself.
- When E1 shows the gate semantics are wrong in a way that changes the design (CONTEXT §4.2)
- Before adding a dependency over 200 MB, or changing a license-relevant model

## 10. Subagents and harness
- **Can run in parallel (read-only or disjoint files):** literature/number verification (CONTEXT "(verify)" items), key-union and data-stats scripts, writing unit tests for an already-fixed interface, ADR drafting, Terraform review.
- **Single writer only:** `src/extraction/schema.py` (the contract), `src/validation/gate.py`, Terraform state, `eval/results*.csv`.
- **GPU is a single resource.** Only one agent or job uses it at a time.
- **Subagent briefs must include:** the files they may touch, the acceptance command, and "do not touch test split / AWS".
- **The supervisor re-runs the verification command itself** before accepting subagent work.
