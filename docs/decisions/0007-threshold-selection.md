# 0007. Threshold selection on val with a false-accept constraint

**Status:** accepted, Session 2. Evidence: `eval/reports/e6_calibration.md`, `eval/theta_curve.csv`,
`eval/reports/e6_tradeoff.png`.

**Rule (CONTEXT 6.3).** Choose theta (money-field confidence threshold) and `tol_rel` on the
**validation** split to maximise the auto-approval rate subject to a val false-accept rate of at most
1%. Ties go to the more conservative setting. The chosen values are frozen in `configs/default.yaml`
before the test split is ever run.

**Result.** theta = 0.995, tol_rel = 0 on M3 (the v2 model on OCR words): 9 of 100 receipts are
auto-approved, 0 of those are wrong (95% Wilson CI 0.0% to 29.9%), and all 15 wrong receipts are
routed to review.

**Why it is so conservative, and why that is honest.** With N = 100, one wrong receipt among the
auto-approved is already above 1% for any realistic auto-approval count (1 of 57 is 1.75%). At
every theta from 0.5 to 0.99 exactly one wrong receipt stays among the auto-approved: `val_0029`.
Its ground truth labels the amount as a *subtotal* and has no total at all, while the model labelled
the same, correct amount as the *total*. The amount is right and the label differs (the "right
number, wrong label" case of CONTEXT 5.3). Under the strict money-correctness definition (a total
present on one side only counts as wrong) it is a false accept, so only the extreme threshold
satisfies the rule.

**Open decision for the human (not taken here, because it changes a metric definition after results
exist, AGENTS section 9).** If receipts whose ground truth has no `total` were scored on the
amount instead of the label, theta = 0.95 would auto-approve 68 receipts with 0 wrong among the 67
other than `val_0029`. That is a post-hoc reading of one receipt, so it is recorded, not applied.
The curve and the strict definition stay as the reported result until the human decides.

**Caveat.** N = 100 makes every number here noisy; the confidence interval above is the honest
size of that noise. Test is touched once, by `make eval-final`.
