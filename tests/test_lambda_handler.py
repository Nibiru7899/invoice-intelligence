"""infra/lambda/handler.py against moto's in-memory S3 + DynamoDB, with a fake processor.

No Docker, no network, no onnxruntime: the real ONNX pipeline is never imported here.
"""

from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

import boto3
import pytest
from moto import mock_aws
from PIL import Image
from src.extraction.schema import Decision, LineItem, Receipt
from src.pipeline import Processed
from src.storage.ledger import AUTO_APPROVED, NEEDS_REVIEW, LedgerRepository
from src.validation.gate import GateConfig, run_gate

REGION = "ap-south-1"
BUCKET = "invoice-intel-dev-test"
HANDLER_PATH = Path(__file__).resolve().parents[1] / "infra" / "lambda" / "handler.py"


def _load_handler() -> ModuleType:
    # `lambda` is a Python keyword, so `import infra.lambda.handler` can't be written.
    spec = importlib.util.spec_from_file_location("lambda_handler_under_test", HANDLER_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod  # dataclasses look their module up here
    spec.loader.exec_module(mod)
    return mod


handler = _load_handler()


class FakeProcessor:
    """Stands in for OnnxPipeline: every image reads as one 10,000 item with a 10,000 total."""

    model_version = "fake-v0"

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[str] = []
        self.fail = fail

    def run(self, image_path: str | Path, doc_id: str | None = None) -> Processed:
        assert Path(image_path).read_bytes()  # the handler wrote the bytes to a temp file
        self.calls.append(str(doc_id))
        if self.fail:
            raise RuntimeError("model exploded")
        receipt = Receipt(doc_id=str(doc_id), items=[LineItem(nm="x", price=10_000)], total=10_000)
        gate = run_gate(receipt, GateConfig())
        pred = {"words": [], "boxes": [], "tags": [], "confs": [], "truncated": False}
        return Processed(receipt, gate, pred, self.model_version)


def png_bytes(color: tuple[int, int, int] = (255, 255, 255)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color).save(buf, format="PNG")
    return buf.getvalue()


def sqs_record(key: str, message_id: str = "m1", bucket: str = BUCKET) -> dict[str, Any]:
    s3_event = {
        "Records": [
            {
                "eventSource": "aws:s3",
                "eventName": "ObjectCreated:Put",
                "s3": {"bucket": {"name": bucket}, "object": {"key": key}},
            }
        ]
    }
    return {"messageId": message_id, "body": json.dumps(s3_event)}


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[Any, LedgerRepository]]:
    for k, v in {
        "AWS_ACCESS_KEY_ID": "testing",
        "AWS_SECRET_ACCESS_KEY": "testing",
        "AWS_DEFAULT_REGION": REGION,
    }.items():
        monkeypatch.setenv(k, v)
    with mock_aws():
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        repo = LedgerRepository(resource=boto3.resource("dynamodb", region_name=REGION))
        repo.ensure_tables()
        yield s3, repo


def run(event: dict[str, Any], s3: Any, repo: LedgerRepository, proc: Any) -> dict[str, Any]:
    return handler.handle(event, processor=proc, repo=repo, s3=s3, gate_cfg=GateConfig())


def put(s3: Any, key: str, data: bytes, claimed: str | None = None) -> None:
    extra = {"Metadata": {"claimed": claimed}} if claimed is not None else {}
    s3.put_object(Bucket=BUCKET, Key=key, Body=data, **extra)


def test_normal_upload_is_processed_and_stored(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = png_bytes()
    put(s3, "incoming/a.png", data)
    proc = FakeProcessor()
    out = run({"Records": [sqs_record("incoming/a.png")]}, s3, repo, proc)
    assert out == {"batchItemFailures": []}
    doc_id = handler.sha256(data).hexdigest()
    assert proc.calls == [doc_id]
    stored = repo.get(doc_id)
    assert stored is not None
    assert stored.status == AUTO_APPROVED
    assert stored.model_version == "fake-v0"
    assert stored.image_path == f"s3://{BUCKET}/incoming/a.png"
    assert stored.receipt.total == 10_000


def test_duplicate_upload_is_a_noop(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = png_bytes()
    put(s3, "incoming/first.png", data)
    put(s3, "incoming/same-bytes-again.png", data)
    proc = FakeProcessor()
    run({"Records": [sqs_record("incoming/first.png", "m1")]}, s3, repo, proc)
    # re-delivery of the same message, and a second key holding identical bytes
    out = run(
        {
            "Records": [
                sqs_record("incoming/first.png", "m1"),
                sqs_record("incoming/same-bytes-again.png", "m2"),
            ]
        },
        s3,
        repo,
        proc,
    )
    assert out == {"batchItemFailures": []}
    assert len(proc.calls) == 1  # processed once, never again
    assert sum(repo.counts().values()) == 1


def test_corrupt_bytes_go_to_review_not_retry(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = b"this is not a jpeg"
    put(s3, "incoming/broken.jpg", data)
    proc = FakeProcessor()
    out = run({"Records": [sqs_record("incoming/broken.jpg")]}, s3, repo, proc)
    assert out == {"batchItemFailures": []}  # handled: no SQS retry
    assert proc.calls == []  # the model never sees it
    stored = repo.get(handler.sha256(data).hexdigest())
    assert stored is not None
    assert stored.status == NEEDS_REVIEW
    assert handler.UNREADABLE in stored.gate.reasons
    assert repo.counts()[NEEDS_REVIEW] == 1


def test_claimed_metadata_runs_c6(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = png_bytes((10, 20, 30))
    put(s3, "incoming/claim.png", data, claimed="15,000")  # receipt says 10,000
    run({"Records": [sqs_record("incoming/claim.png")]}, s3, repo, FakeProcessor())
    stored = repo.get(handler.sha256(data).hexdigest())
    assert stored is not None
    assert stored.receipt.claimed == 15_000
    assert stored.status == NEEDS_REVIEW
    c6 = next(c for c in stored.gate.checks if c.name == "C6")
    assert (c6.status.value, c6.expected, c6.got) == ("fail", 10_000, 15_000)
    assert "C6_MISMATCH(expected=10000,got=15000)" in stored.gate.reasons


def test_matching_claim_still_auto_approves(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = png_bytes((1, 2, 3))
    put(s3, "incoming/ok.png", data, claimed="10000")
    run({"Records": [sqs_record("incoming/ok.png")]}, s3, repo, FakeProcessor())
    stored = repo.get(handler.sha256(data).hexdigest())
    assert stored is not None
    assert stored.gate.decision == Decision.AUTO_APPROVED
    assert next(c for c in stored.gate.checks if c.name == "C6").status.value == "pass"


def test_unparseable_claim_is_held(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = png_bytes((4, 5, 6))
    put(s3, "incoming/bad-claim.png", data, claimed="ten thousand")
    run({"Records": [sqs_record("incoming/bad-claim.png")]}, s3, repo, FakeProcessor())
    stored = repo.get(handler.sha256(data).hexdigest())
    assert stored is not None
    assert stored.status == NEEDS_REVIEW
    assert handler.CLAIM_UNREADABLE in stored.gate.reasons


def test_unexpected_error_fails_only_that_message(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    put(s3, "incoming/good.png", png_bytes((7, 7, 7)))
    put(s3, "incoming/boom.png", png_bytes((8, 8, 8)))
    good = run({"Records": [sqs_record("incoming/good.png", "ok")]}, s3, repo, FakeProcessor())
    bad = run(
        {"Records": [sqs_record("incoming/boom.png", "boom")]}, s3, repo, FakeProcessor(fail=True)
    )
    assert good == {"batchItemFailures": []}
    assert bad == {"batchItemFailures": [{"itemIdentifier": "boom"}]}
    assert sum(repo.counts().values()) == 1  # nothing half-written for the failed one


def test_test_event_missing_object_and_encoded_keys(aws: tuple[Any, LedgerRepository]) -> None:
    s3, repo = aws
    data = png_bytes((9, 9, 9))
    put(s3, "incoming/my receipt.png", data)
    test_event = {"messageId": "t", "body": json.dumps({"Event": "s3:TestEvent"})}
    out = run(
        {
            "Records": [
                test_event,  # sent once when the notification is configured: ignored
                sqs_record("incoming/gone.png", "gone"),  # deleted before processing
                sqs_record("incoming/my+receipt.png", "enc"),  # S3 encodes spaces as '+'
            ]
        },
        s3,
        repo,
        FakeProcessor(),
    )
    assert out == {"batchItemFailures": []}
    assert repo.get(handler.sha256(data).hexdigest()) is not None
    assert sum(repo.counts().values()) == 1


def test_parse_claim() -> None:
    assert handler.parse_claim(None) == (None, True)
    assert handler.parse_claim("  ") == (None, True)
    assert handler.parse_claim("52.000") == (52_000, True)
    assert handler.parse_claim("1,250,000") == (1_250_000, True)
    assert handler.parse_claim("-5") == (None, False)
    assert handler.parse_claim("12.5k") == (None, False)


def test_handler_has_no_heavy_ml_imports() -> None:
    src = HANDLER_PATH.read_text(encoding="utf-8")
    heavy = re.compile(r"^\s*(import|from)\s+(torch|paddle|paddleocr|transformers)\b", re.M)
    assert heavy.search(src) is None
