# E6 calibration (val only)

Rule: maximise auto-approval subject to val false-accept <= 1%; ties go to the more conservative setting. N = 100 val receipts: noisy.

**Chosen: theta = 0.995, tol_rel = 0**

- auto-approved: 9 of 100 (9.0%)
- wrong among auto-approved: 0 (false-accept 0.00%, 95% CI 0.0% to 29.9%)

## Auto-approval vs false-accept at the default tolerance

| theta | auto-approved | auto-approval | wrong among auto | false-accept |
|---|---|---|---|---|
| 0.5 | 71 | 71.0% | 2 | 2.8% |
| 0.7 | 71 | 71.0% | 2 | 2.8% |
| 0.8 | 69 | 69.0% | 1 | 1.4% |
| 0.9 | 69 | 69.0% | 1 | 1.4% |
| 0.95 | 68 | 68.0% | 1 | 1.5% |
| 0.99 | 57 | 57.0% | 1 | 1.8% |
| 0.999 | 0 | 0.0% | 0 | 0.0% |
| 1.01 | 0 | 0.0% | 0 | 0.0% |
