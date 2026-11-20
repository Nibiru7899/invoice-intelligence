# 0006. Gate routing: uncheckable means review

**Status:** accepted, Session 1. Numbers from `eval/reports/e1_gt_gate.md`.

**Decision.** `AUTO_APPROVED` requires all of: a `total` is present; no check C1-C5 failed; C3 or C4
passed (they tie the *total* to the items); every money-field confidence >= theta. Anything else is
`NEEDS_REVIEW` with machine-readable reasons (`C3_MISMATCH(expected=..,got=..)`, `UNCHECKABLE`,
`MISSING_TOTAL`, `LOW_CONFIDENCE(field=..)`).

**Deviation from CONTEXT §4.2.** The spec says "at least one of C2-C4 passes". A receipt where only
C2 passes (items match the subtotal, but no total) would auto-post an unverified total, so C2 alone
is not enough here.

**Formula variants** (CONTEXT §5.4), all logged per receipt as `CheckResult.variant`: tax-included
prices, subtotal printed after discount, item discounts, `cnt x unitprice` when `price` is a unit
price, sub-item modifiers, and rounding to 100 rupiah. Each extra variant raises the false-accept
risk, so each was added only for a pattern seen in E1.

**E1 evidence (ground-truth parses, train+val, N=900).** Pass or correctly uncheckable: 94.4%
(target >= 85%). Clean AUTO_APPROVED ceiling: 92.0%. All 50 remaining failures were inspected and
classified (`eval/e1_classification.yaml`): almost all are annotation errors or split payments, not
missing formulas.

**Resolved 2026-11-20 (human): keep C5 strict.** Revisit only if Session 2's val false-accept rate
is comfortably under 1% and the auto-approval gain is worth it; record any change here.

**Original open point (changes routing).** C5 (payment) failed on 26 receipts where C3/C4 had
already passed, mostly split payments (14) and wrong cash/change annotations (12). Today any C5
failure sends the receipt to review (conservative). Making C5 advisory when C3/C4 pass would raise
auto-approval by up to about 3 points but weakens the independent cross-check. Not changed; decide
before Session 2 calibrates theta.
