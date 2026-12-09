"""E7: live AWS demo of the S3 -> SQS -> Lambda -> DynamoDB intake (ADR 0012).

Run after `make aws-up`, before `make aws-down`:
    uv run python -m scripts.aws_demo --profile default

Steps, all against the deployed stack (names come from `terraform output`):
1. Upload N val receipts to s3://<bucket>/incoming/ and wait for N ledger rows.
2. Re-upload one receipt under a new key: must be a no-op (still N rows).
3. Upload bytes that are not an image: must be stored as NEEDS_REVIEW with reason UNREADABLE.
4. Send one malformed SQS message: must land in the DLQ after maxReceiveCount failures.
5. Read Lambda REPORT lines from CloudWatch Logs: cold (with Init Duration) vs warm duration,
   plus end-to-end upload -> ledger-row latency.

Writes eval/reports/e7_aws_demo.json and .md. Receipt contents are never printed (PII).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
TF_DIR = ROOT / "infra" / "terraform"
REPORT_RE = re.compile(
    r"Duration: ([\d.]+) ms.*?Max Memory Used: (\d+) MB(?:.*?Init Duration: ([\d.]+) ms)?"
)


def tf_output(name: str) -> str:
    return subprocess.run(
        ["terraform", f"-chdir={TF_DIR}", "output", "-raw", name],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def wait_for(pred, timeout_s: float, every_s: float = 3.0, what: str = "") -> float:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        if pred():
            return time.time() - t0
        time.sleep(every_s)
    raise TimeoutError(f"timed out after {timeout_s:.0f}s waiting for {what}")


def scan_all(table) -> list[dict]:
    items, kw = [], {}
    while True:
        resp = table.scan(**kw)
        items += resp["Items"]
        if "LastEvaluatedKey" not in resp:
            return items
        kw["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def queue_depth(sqs, url: str) -> int:
    a = sqs.get_queue_attributes(
        QueueUrl=url,
        AttributeNames=["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible"],
    )["Attributes"]
    return int(a["ApproximateNumberOfMessages"]) + int(a["ApproximateNumberOfMessagesNotVisible"])


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="capstone")
    ap.add_argument("--region", default="ap-south-1")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--dlq-timeout-min", type=float, default=30)
    args = ap.parse_args()

    sess = boto3.Session(profile_name=args.profile, region_name=args.region)
    s3, sqs, logs = sess.client("s3"), sess.client("sqs"), sess.client("logs")
    receipts = sess.resource("dynamodb").Table("receipts")
    bucket, fn = tf_output("bucket_name"), tf_output("function_name")
    queue_url, dlq_url = tf_output("queue_url"), tf_output("dlq_url")
    run = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    t_start_ms = int(time.time() * 1000)
    out: dict = {"run": run, "region": args.region, "function": fn, "n": args.n}

    before = len(scan_all(receipts))
    images = sorted((ROOT / "data" / "cord" / "val" / "images").glob("*.png"))[: args.n]

    # 1. upload N receipts at once (the mapping runs at most 2 Lambdas: 2 cold, the rest warm)
    uploaded_at: dict[str, float] = {}
    for p in images:
        key = f"incoming/demo-{run}/{p.name}"
        s3.upload_file(str(p), bucket, key)
        uploaded_at[key] = time.time()
    print(f"uploaded {len(images)} receipts")
    waited = wait_for(
        lambda: len(scan_all(receipts)) >= before + len(images), 900, 5, "ledger rows"
    )
    rows = [r for r in scan_all(receipts) if f"demo-{run}/" in r["image_path"]]
    e2e = []
    for r in rows:
        key = r["image_path"].split(f"s3://{bucket}/", 1)[1]
        created = datetime.fromisoformat(r["created_at"]).timestamp()
        e2e.append(created - uploaded_at[key])
    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
    out["batch"] = {
        "rows": len(rows),
        "all_rows_s": round(waited, 1),
        "status_counts": status_counts,
        "e2e_upload_to_row_s": {
            "min": round(min(e2e), 2),
            "p50": round(pct(e2e, 0.5), 2),
            "p90": round(pct(e2e, 0.9), 2),
            "max": round(max(e2e), 2),
        },
    }
    print("batch:", out["batch"])

    # 2. duplicate: same bytes, new key -> no new row
    n_before_dup = len(scan_all(receipts))
    s3.upload_file(str(images[0]), bucket, f"incoming/demo-{run}/duplicate-{images[0].name}")
    time.sleep(10)
    wait_for(lambda: queue_depth(sqs, queue_url) == 0, 300, 5, "queue to drain")
    time.sleep(5)
    n_after_dup = len(scan_all(receipts))
    out["duplicate"] = {
        "rows_before": n_before_dup,
        "rows_after": n_after_dup,
        "no_op": n_after_dup == n_before_dup,
    }
    print("duplicate:", out["duplicate"])

    # 3. corrupt upload -> NEEDS_REVIEW / UNREADABLE
    corrupt_key = f"incoming/demo-{run}/corrupt.jpg"
    s3.put_object(Bucket=bucket, Key=corrupt_key, Body=b"this is not an image " + run.encode())

    def corrupt_row():
        return [r for r in scan_all(receipts) if r["image_path"].endswith(corrupt_key)]

    wait_for(lambda: bool(corrupt_row()), 300, 5, "corrupt row")
    row = corrupt_row()[0]
    reasons = json.loads(row["gate_json"]).get("reasons", [])
    out["corrupt"] = {
        "status": row["status"],
        "reasons": [r.split("(", 1)[0] for r in reasons],
        "held_for_review": row["status"] == "NEEDS_REVIEW"
        and any(r.startswith("UNREADABLE") for r in reasons),
    }
    print("corrupt:", out["corrupt"])

    # 4. poison message -> DLQ after maxReceiveCount receives (visibility timeout 360 s each)
    dlq_before = queue_depth(sqs, dlq_url)
    sqs.send_message(QueueUrl=queue_url, MessageBody="not an S3 event: " + run)
    print(
        "poison message sent; waiting for it to reach the DLQ (up to "
        f"{args.dlq_timeout_min:.0f} min)"
    )
    dlq_wait = wait_for(
        lambda: queue_depth(sqs, dlq_url) > dlq_before, args.dlq_timeout_min * 60, 30, "DLQ message"
    )
    out["dlq"] = {
        "reached_dlq": True,
        "minutes": round(dlq_wait / 60, 1),
        "dlq_depth": queue_depth(sqs, dlq_url),
    }
    print("dlq:", out["dlq"])

    # 5. Lambda REPORT lines for this run
    time.sleep(20)  # CloudWatch Logs delivery lag
    cold, warm, mem = [], [], []
    kw = {"logGroupName": f"/aws/lambda/{fn}", "startTime": t_start_ms, "filterPattern": "REPORT"}
    while True:
        resp = logs.filter_log_events(**kw)
        for ev in resp["events"]:
            m = REPORT_RE.search(ev["message"])
            if not m:
                continue
            dur, used, init = float(m.group(1)), int(m.group(2)), m.group(3)
            mem.append(used)
            (cold if init else warm).append((dur, float(init) if init else 0.0))
        if "nextToken" not in resp:
            break
        kw["nextToken"] = resp["nextToken"]
    warm_d = [d for d, _ in warm]
    out["lambda"] = {
        "invocations": len(cold) + len(warm),
        "cold_starts": len(cold),
        "cold_init_ms": [round(i) for _, i in cold],
        "cold_duration_ms": [round(d) for d, _ in cold],
        "warm_duration_ms_p50": round(statistics.median(warm_d)) if warm_d else None,
        "warm_duration_ms_p90": round(pct(warm_d, 0.9)) if warm_d else None,
        "max_memory_used_mb": max(mem) if mem else None,
    }
    print("lambda:", out["lambda"])

    rep = ROOT / "eval" / "reports"
    (rep / "e7_aws_demo.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    lam, b = out["lambda"], out["batch"]
    md = f"""# E7: live AWS demo (S3 -> SQS -> Lambda -> DynamoDB)

Generated by `python -m scripts.aws_demo` on {run} UTC, region {args.region}, Lambda 2,048 MB
container image (ONNX fp32 + RapidOCR), SQS mapping batch size 1, maximum concurrency 2.
The stack was created with Terraform and destroyed the same day (`make aws-down`).

| Check | Result |
|---|---|
| {b["rows"]} val receipts uploaded at once | all {b["rows"]} ledger rows written in {b["all_rows_s"]} s; decisions {b["status_counts"]} |
| Upload -> ledger row (end to end) | p50 {b["e2e_upload_to_row_s"]["p50"]} s, p90 {b["e2e_upload_to_row_s"]["p90"]} s, max {b["e2e_upload_to_row_s"]["max"]} s |
| Cold start (first invocation per container) | {lam["cold_starts"]} cold starts; init {lam["cold_init_ms"]} ms, then duration {lam["cold_duration_ms"]} ms |
| Warm invocation (Lambda-reported duration) | p50 {lam["warm_duration_ms_p50"]} ms, p90 {lam["warm_duration_ms_p90"]} ms |
| Peak memory | {lam["max_memory_used_mb"]} MB of 2,048 MB |
| Same bytes uploaded again under a new key | rows {out["duplicate"]["rows_before"]} -> {out["duplicate"]["rows_after"]}: {"no-op" if out["duplicate"]["no_op"] else "NOT a no-op"} |
| Non-image bytes uploaded | stored as {out["corrupt"]["status"]} with {out["corrupt"]["reasons"]} |
| Malformed SQS message | reached the DLQ after {out["dlq"]["minutes"]} min (3 receives x 360 s visibility timeout) |

End to end includes S3 event delivery, SQS polling, any cold start and the queue wait behind the
2-wide concurrency cap, so later uploads in the batch wait for earlier ones.
"""  # noqa: E501
    (rep / "e7_aws_demo.md").write_text(md, encoding="utf-8")
    print("wrote eval/reports/e7_aws_demo.{json,md}")


if __name__ == "__main__":
    main()
