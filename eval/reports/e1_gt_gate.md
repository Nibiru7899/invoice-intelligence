# E1: accounting gate on ground-truth parses (train + val)

Config: tol_abs=1, tol_rel=0.005, rounding_steps=(100,)

**N = 900.** Pass or uncheckable: **850 (94.4%)** (target >= 85%).

| outcome | receipts | % |
|---|---|---|
| fail_C1 | 2 | 0.2 |
| fail_C2 | 7 | 0.8 |
| fail_C3 | 8 | 0.9 |
| fail_C4 | 6 | 0.7 |
| fail_C5 | 26 | 2.9 |
| missing_total_and_fail | 1 | 0.1 |
| pass | 828 | 92.0 |
| uncheckable | 22 | 2.4 |

## Formula variants that passed (CONTEXT 5.4)

| variant | uses |
|---|---|
| base | 560 |
| items | 539 |
| cash-change | 539 |
| items/base | 273 |
| card | 127 |
| emoney | 47 |
| items-itemdisc | 20 |
| items+subs | 15 |
| tax_included | 11 |
| items==subtotal+tax | 9 |
| items+subs/base | 5 |
| items/tax_included | 4 |
| items==subtotal+discount | 4 |
| discount_in_base | 4 |
| items-itemdisc/base | 2 |
| cnt*unitprice | 2 |
| cash-change+round100 | 1 |

## Failures (50)

| id | outcome | reasons | class (manual) |
|---|---|---|---|
| train_0005 | fail_C5 | C5_MISMATCH(expected=161333,got=261333) | split_payment |
| train_0081 | fail_C5 | C5_MISMATCH(expected=35000,got=36000) | split_payment |
| train_0099 | fail_C1 | C1_MISMATCH(expected=20000,got=23000) | items_unexplained |
| train_0149 | fail_C2 | C2_MISMATCH(expected=61711,got=53020) | items_unexplained |
| train_0153 | fail_C4 | C4_MISMATCH(expected=57000,got=57); C5_MISMATCH(expected=57000,got=57) | annot_scale |
| train_0175 | fail_C4 | C4_MISMATCH(expected=43000,got=18000) | items_vs_payment |
| train_0178 | fail_C5 | C5_MISMATCH(expected=-259000,got=259000) | annot_payment |
| train_0182 | fail_C5 | C5_MISMATCH(expected=18000,got=22500) | split_payment |
| train_0235 | fail_C2 | C2_MISMATCH(expected=56500,got=43110) | items_unexplained |
| train_0239 | fail_C5 | C5_MISMATCH(expected=77500,got=177500) | split_payment |
| train_0254 | fail_C2 | C2_MISMATCH(expected=205519,got=224500); C3_MISMATCH(expected=248084,got=259298) | annot_mislabel |
| train_0278 | fail_C1 | C1_MISMATCH(expected=14000,got=17000) | items_unexplained |
| train_0290 | fail_C3 | C3_MISMATCH(expected=88362,got=107998) | annot_mislabel |
| train_0297 | fail_C3 | C3_MISMATCH(expected=273000,got=300300) | annot_tax_unlabelled |
| train_0327 | fail_C5 | C5_MISMATCH(expected=0,got=39600) | annot_payment |
| train_0331 | fail_C5 | C5_MISMATCH(expected=-54000,got=54000) | annot_payment |
| train_0361 | fail_C3 | C3_MISMATCH(expected=256365,got=282000) | annot_tax_unlabelled |
| train_0363 | fail_C5 | C5_MISMATCH(expected=16000,got=58000) | annot_payment |
| train_0364 | fail_C5 | C5_MISMATCH(expected=26000,got=126000) | split_payment |
| train_0418 | fail_C5 | C5_MISMATCH(expected=10000,got=110000) | split_payment |
| train_0421 | fail_C3 | C3_MISMATCH(expected=48192,got=53000) | annot_scale |
| train_0433 | fail_C5 | C5_MISMATCH(expected=120000,got=125000) | annot_payment |
| train_0438 | fail_C5 | C5_MISMATCH(expected=100000,got=97500) | annot_payment |
| train_0464 | fail_C5 | C5_MISMATCH(expected=8000,got=54000) | annot_payment |
| train_0479 | fail_C4 | C4_MISMATCH(expected=0,got=498608) | items_unexplained |
| train_0503 | missing_total_and_fail | C2_MISMATCH(expected=72724,got=36362); MISSING_TOTAL | items_unexplained |
| train_0584 | fail_C5 | C5_MISMATCH(expected=59000,got=79750) | annot_payment |
| train_0586 | fail_C5 | C5_MISMATCH(expected=3000,got=103000) | annot_payment |
| train_0592 | fail_C4 | C4_MISMATCH(expected=44590,got=54500) | annot_mislabel |
| train_0603 | fail_C2 | C2_MISMATCH(expected=73638,got=81002) | missing_variant |
| train_0607 | fail_C5 | C5_MISMATCH(expected=40999,got=140999) | split_payment |
| train_0614 | fail_C3 | C3_MISMATCH(expected=183570,got=201900) | annot_tax_unlabelled |
| train_0616 | fail_C5 | C5_MISMATCH(expected=60000,got=56800) | annot_payment |
| train_0640 | fail_C2 | C2_MISMATCH(expected=49000,got=45545); C3_MISMATCH(expected=50000,got=49000) | annot_inconsistent |
| train_0650 | fail_C4 | C4_MISMATCH(expected=48000,got=76000) | items_vs_payment |
| train_0668 | fail_C5 | C5_MISMATCH(expected=89998,got=94999) | annot_payment |
| train_0685 | fail_C5 | C5_MISMATCH(expected=29500,got=39500) | split_payment |
| train_0704 | fail_C5 | C5_MISMATCH(expected=100000,got=97500) | annot_payment |
| train_0710 | fail_C5 | C5_MISMATCH(expected=11000,got=31000) | split_payment |
| train_0719 | fail_C2 | C2_MISMATCH(expected=49000,got=45545); C3_MISMATCH(expected=50000,got=49000) | annot_inconsistent |
| train_0726 | fail_C5 | C5_MISMATCH(expected=10000,got=110000) | split_payment |
| train_0734 | fail_C5 | C5_MISMATCH(expected=9125,got=59125) | split_payment |
| train_0744 | fail_C3 | C3_MISMATCH(expected=98178,got=108000) | annot_tax_unlabelled |
| train_0758 | fail_C5 | C5_MISMATCH(expected=18000,got=22500) | split_payment |
| train_0778 | fail_C3 | C3_MISMATCH(expected=49541,got=54500) | annot_tax_unlabelled |
| train_0791 | fail_C4 | C4_MISMATCH(expected=385000,got=385); C5_MISMATCH(expected=385000,got=385) | annot_scale |
| val_0033 | fail_C5 | C5_MISMATCH(expected=7500,got=57500) | split_payment |
| val_0034 | fail_C5 | C5_MISMATCH(expected=5962,got=283338) | split_payment |
| val_0078 | fail_C2 | C2_MISMATCH(expected=136018,got=154); C3_MISMATCH(expected=177,got=177870) | annot_mislabel |
| val_0094 | fail_C3 | C3_MISMATCH(expected=72795,got=80100) | annot_tax_unlabelled |

### Failure classes

| class | receipts |
|---|---|
| split_payment | 14 |
| annot_payment | 12 |
| items_unexplained | 6 |
| annot_tax_unlabelled | 6 |
| annot_mislabel | 4 |
| annot_scale | 3 |
| items_vs_payment | 2 |
| annot_inconsistent | 2 |
| missing_variant | 1 |

Unclassified failures: 0

GT auto-approve ceiling (CONTEXT 6.4): 828/900 = 92.0%

Check applicability: C2=597, C3=587, C4=290, C5=742
