# E10 expense-claim simulation (val, SIMULATED claims)

No real expense claims exist for CORD. Each val receipt gets one honest claim (the true
total) and one bad claim (padded or mistyped, seed 42). The gate settings are the frozen
ones from configs/default.yaml (theta, tolerance); nothing was tuned on these results.
System: M3 (LayoutLMv3 v2, OCR words). N = 98 val receipts with a labelled total.

| measure | result |
|---|---|
| totals right (predicted total = true total) | 90 / 98 (91.8%; 95% CI 84.7% to 95.8%) |
| no total read by the model (C6 can't run; held as MISSING_TOTAL) | 7 / 98 (7.1%; 95% CI 3.5% to 14.0%) |
| honest claims cleared with no person | 9 / 98 (9.2%; 95% CI 4.9% to 16.5%) |
| honest claims flagged as mismatched (model misread total) | 1 / 98 (1.0%; 95% CI 0.2% to 5.6%) |
| bad claims held for a person | 98 / 98 (100.0%; 95% CI 96.2% to 100.0%) |
| bad claims auto-approved (missed) | 0 / 98 (0.0%; 95% CI 0.0% to 3.8%) |

## Bad claims by kind

| kind | count | held | flagged by C6 specifically |
|---|---|---|---|
| add_item | 19 | 19 | 18 |
| digit_swap | 13 | 13 | 12 |
| extra_zero | 20 | 20 | 20 |
| pad_10pct | 22 | 22 | 21 |
| round_up | 24 | 24 | 20 |

Plain English: a bad claim can only slip through if the model misreads the total as
exactly the wrong claimed amount AND every other check and confidence passes.
Honest claims that get flagged are cases where the model read the total wrong: the
reviewer sees both numbers side by side.
