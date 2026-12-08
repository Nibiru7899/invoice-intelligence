# 0012. Serverless ingest: S3 -> SQS -> Lambda (container image) -> DynamoDB

**Status:** accepted, Session 3 (code written; **not yet deployed**: needs human approval).

**Decision.** Uploads land in a dev S3 bucket under `incoming/`. S3 sends each ObjectCreated event
to an SQS queue; an event source mapping (batch size 1, `ReportBatchItemFailures`, maximum
concurrency 2) invokes one Lambda that runs from an ECR container image. The handler
(`infra/lambda/handler.py`) is thin: it hashes the bytes (sha256 = `doc_id`), skips a doc_id that
is already stored, runs the ONNX pipeline, optionally attaches the claimed amount from the
`x-amz-meta-claimed` object metadata (C6, ADR 0011), and writes with
`LedgerRepository.put_new`, which is a conditional put. Everything is in one Terraform root
module (`infra/terraform/`) and removed with `make aws-down`. This is ADR 0003 made concrete.

**Why.**
- *SQS between S3 and Lambda* gives retries we can see, a DLQ (`maxReceiveCount` 3, alarm on depth
  > 0) and backpressure. S3 invoking Lambda directly retries asynchronously and out of sight.
- *Container image, not a zip*: onnxruntime + OpenCV + RapidOCR + the model are over the 250 MB
  zip limit. The image has no torch, paddle or transformers (AGENTS 4); the Dockerfile fails the
  build if any of them imports.
- *Idempotency in two layers*: a `get` before processing makes a re-delivery cheap (no model run),
  and the conditional write makes two concurrent deliveries of the same bytes still give one row.
  This reuses the storage code from ADR 0004 unchanged, so no `PROCESSING` state was added.
- *Poison input goes to a person, not to the DLQ*: bytes Pillow cannot open become an empty
  receipt held as `NEEDS_REVIEW` with reason `UNREADABLE`. A claim that is not a whole number of
  rupiah adds `CLAIM_UNREADABLE`. Only unexpected errors are returned as batch item failures.
- *Cost guardrails*: reserved concurrency 2 (plus the mapping's maximum concurrency 2), 60 s
  timeout, 2,048 MB, 7-day log retention, 7-day expiry of `incoming/`, ECR keeps 1 image,
  on-demand DynamoDB, `force_destroy` / `force_delete` so teardown cannot leave billable leftovers.

**Consequences.**
- Table names `receipts` and `corrections` are fixed by `src/storage/ledger.py`, so Terraform uses
  them as-is. Fine for one dev account; a shared account would need a prefix in the repository.
- The Lambda role can only `s3:GetObject` on `incoming/*`, consume the one queue, `GetItem` /
  `PutItem` the `receipts` table, and write its own log group. No `textract:*`.
- If the account's Lambda concurrency quota is 10, AWS refuses any reservation (it keeps 10
  unreserved). Then set `reserved_concurrency = -1`; the mapping's `maximum_concurrency` still caps
  the worker at 2.
- First deploy is two-step (`make aws-up`): create the ECR repo, push the image, then apply the
  rest, because a Lambda cannot be created from an image that doesn't exist yet.
- The review UI has no wording for `UNREADABLE` / `CLAIM_UNREADABLE` yet; they show its generic
  "held for a reason the app doesn't have words for yet" line until `src/validation/explain.py`
  adds them.

**What was verified.** `tests/test_lambda_handler.py` runs the handler against moto's in-memory
S3 and DynamoDB with a fake processor (normal upload, duplicate no-op, corrupt bytes held,
claim -> C6, unexpected error -> only that message fails). `terraform validate` and
`terraform fmt -check` pass. **Not verified:** the Docker build, the real ONNX pipeline inside the
image, cold/warm latency and anything in AWS. Those need the ONNX export and human approval.
