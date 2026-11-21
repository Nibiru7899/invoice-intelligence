# 0004. DynamoDB everywhere (DynamoDB Local for dev): one storage implementation

**Status:** accepted, Session 2.

**Decision.** `LedgerRepository` (`src/storage/ledger.py`) is the only storage code. It talks to
DynamoDB through boto3; the endpoint URL decides whether that is DynamoDB Local (dev) or AWS.
Tables: `receipts` (hash `doc_id`, GSI `by_status`) and `corrections` (hash `doc_id`, range
`corrected_at`). `put_new` is a conditional write, so a re-delivered upload is a no-op.

**Why.** One code path means the same tests and the same behaviour locally and in Lambda; no
second SQL implementation to keep in sync.

**What was verified in Session 2.** `tests/test_storage.py` runs the repository against moto's
in-memory DynamoDB. The live app and the exit checks then ran against **real DynamoDB Local**
(`amazon/dynamodb-local` in Docker via `docker compose up -d dynamodb`, port 8001): tables created,
40 model outputs seeded, one receipt fixed and approved, its correction saved, counts read back
(4 auto-approved / 36 held / 0 approved -> 4 / 35 / 1).

Earlier in the session Docker's engine would not start and the DynamoDB Local jar failed on this
Windows JDK 21 ("Unable to establish loopback connection"), so a moto server briefly stood in for
development. Nothing reported in the README came from that stand-in.
