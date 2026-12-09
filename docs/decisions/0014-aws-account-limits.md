# 0014. AWS Free-plan limits met in Session 3

**Status:** accepted, Session 3 (2026-12-09).

**1. Reserved concurrency.** `terraform apply` failed with "decreases account's
UnreservedConcurrentExecution below its minimum value of [10]": a new account's Lambda quota is
10 and AWS keeps all 10 unreserved. The demo ran with `reserved_concurrency = -1`
(`TF_VAR_reserved_concurrency=-1`). The cost guardrail still holds through the SQS event source
mapping's `maximum_concurrency = 2`. The variable stays at 2 by default for accounts with a normal
quota.

**2. Textract.** `AnalyzeExpense` returns `SubscriptionRequiredException` in ap-south-1 and
us-east-1. The account is on the AWS Free plan (`aws freetier get-account-plan-state`:
`FREE / ACTIVE`), which does not include Textract. Using it requires upgrading to a paid plan,
which lets AWS bill the card once credits are used up. That is the account owner's decision, so
the commercial baseline was not run. Nothing was charged.

**Consequences.** The README compares the shipped model with the regex baseline only, and says
why. `eval/textract_baseline.py` caches every response by image sha256; after an upgrade,
`make textract` (≈ $1 for 100 pages) followed by `make eval-final` adds the T row without
re-scoring the other systems.
