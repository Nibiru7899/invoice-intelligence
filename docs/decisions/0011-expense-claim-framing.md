# ADR 0011: Reframe as an expense-claim checker (review assistant, not autopilot)

**Status:** accepted (2026-11-21)

## Context
After Session 2 the model reads money fields well (M3 entity F1 about 0.95 on totals and
subtotals) but item names poorly (0.49). At the frozen theta the gate auto-approves only 9% of
val receipts. "Fully automatic bookkeeping" is therefore a weak story, and nobody needs item
names to settle an expense claim.

## Decision
The product is an **expense-claim checker**. A submitter uploads a receipt and the amount they
are claiming. A new deterministic check **C6** compares the claimed amount with the receipt
total, using the same tolerance as C3/C4. C6 is N/A when no claim is given, so all earlier
results are unchanged. C6 never counts as "verification" on its own: auto-approval still needs C3
or C4 to pass, plus confidence at or above theta. Held receipts are sorted by the size of the gap
between the claim and the receipt.

The headline metric changes from "receipts exactly right" to **"totals right"** (predicted total
equals the true total) and **bad claims caught**. The review app is framed as a review assistant:
every held receipt arrives pre-filled, with the reason in plain words.

## Consequences
- No real expense claims exist, so E10 (`eval/claims_sim.py`) **simulates** them on val:
  honest claim = true total, bad claim = padded or mistyped (seed 42). Its numbers are labelled
  simulated everywhere.
- theta and the tolerance were **not** re-tuned for C6 (ADR 0007 still holds).
- `Receipt` gains `claimed: int | None` (integer rupiah, never float). The upload API takes an
  optional `claimed` form field.
