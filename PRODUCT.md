# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack
React + TypeScript (Vite) with `motion` for animation, served by a FastAPI backend (`src/api/`). The human chose React over the originally planned Streamlit (ADR 0010). Runs locally on the bookkeeper's machine; the API reads and writes receipts through `LedgerRepository` (DynamoDB Local in dev, the same API as AWS).

## Users
Primary: a solo bookkeeper / AP clerk working through a queue of receipts the system could not verify (a few dozen per sitting, mostly keyboard). Their job: see which number is wrong, fix it, approve it.
Secondary reader: a finance lead who wants to know the posted-error rate and how many receipts needed a human.

## Product Purpose
Turn receipt photos into ledger records where no money value is posted automatically unless a deterministic accounting gate verifies it. The review app is the human side of that promise: it shows the receipts the gate held back, says in plain words why, and lets a person correct, re-check and approve. Every correction is saved as a new labelled example. Success is a short queue, fast fixes, and zero wrong amounts in the ledger.

## Positioning
The gate is plain arithmetic, not a model, so every hold has a concrete, checkable reason ("Items add up to 52,000 but the total says 25,000"). A neighbouring OCR product shows extracted fields; this one shows which check failed and by how much.

## Operating Context
- Receipts are photos from Indonesian shops and restaurants; amounts in rupiah (Rp), thousands separators, no decimals.
- Queue states: auto-approved (in ledger), needs review (with reasons), approved after review (in ledger).
- Reason codes are machine-readable (`C3_MISMATCH(expected=..,got=..)`, `UNCHECKABLE`, `MISSING_TOTAL`, `LOW_CONFIDENCE(field=..)`) and every one needs human wording.
- Receipt contents are PII: never log them above DEBUG, never send them to external services.

## Capabilities and Constraints
- Four screens: Inbox (queue with status chips and reasons), Receipt view (image with box overlay beside extracted fields, failed check highlighted), Edit (edit, re-check with the gate, approve), Ledger (approved receipts).
- One primary action per screen. Keyboard-friendly. Loading, empty and error states on every data view.
- All business rules live in `src/validation`; the UI only calls them.
- Out of scope: auth, multi-tenancy, multi-page invoices, handwriting.
- Undecided: none.

## Brand Commitments
None. Plain, trustworthy tool; no logo or brand voice exists.

## Evidence on Hand
Real receipts and ground-truth labels in `data/` (gitignored); gate behaviour measured in `eval/reports/e1_gt_gate.md`. No customer testimonials or external benchmarks exist; do not invent any.

## Product Principles
1. Say what is wrong, in words, with the numbers, before showing anything else.
2. Never let the interface imply a receipt was verified when it was not.
3. One obvious next action per screen; the keyboard is the primary input.
4. Numbers are always formatted and always carry their unit.
5. A correction is a gift to the model: confirm it was saved.

## Accessibility & Inclusion
Colour-blind-safe palette; status never conveyed by colour alone (text + icon/shape); full keyboard operation; WCAG 2.1 AA contrast. Every metric has a plain-language tooltip.
