"""SQS -> Lambda worker: S3 upload -> (Receipt, GateResult) -> DynamoDB ledger.

Thin by design (AGENTS 3): all business rules live in `src/`. Each SQS message carries an S3
event. For each object the handler:

1. downloads the bytes and takes their sha256, which is the doc_id;
2. skips it if that doc_id is already stored (duplicate upload or SQS re-delivery: a no-op);
3. checks the bytes are a readable image; if not, stores an empty receipt as NEEDS_REVIEW with
   reason UNREADABLE (poison input goes to a person, it is never retried forever);
4. runs the ONNX pipeline (onnxruntime only: no torch, paddle or transformers in this image);
5. attaches an optional claimed amount (S3 metadata `x-amz-meta-claimed`, integer rupiah) and
   re-runs the gate, so C6 compares it with the receipt total;
6. stores the result with a conditional write (`LedgerRepository.put_new`), so two concurrent
   deliveries of the same bytes still give one row.

Only unexpected errors are reported back to SQS (`batchItemFailures`): that message is retried
and, after maxReceiveCount, lands in the DLQ, which has an alarm. Logs are structlog JSON with
doc_id, stage, duration_ms and model_version. Receipt text and amounts are PII and are never
logged.
"""

from __future__ import annotations

import io
import json
import os
import tempfile
import time
import urllib.parse
from collections.abc import Iterator
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol

import boto3
import structlog
from botocore.exceptions import ClientError
from PIL import Image
from src.config import load_config
from src.extraction.schema import Decision, GateResult, Receipt
from src.pipeline import Processed, with_claim
from src.storage.ledger import LedgerRepository
from src.validation.gate import GateConfig, run_gate

HERE = Path(__file__).resolve().parent
UNREADABLE = "UNREADABLE"  # the bytes are not an image we can open
CLAIM_UNREADABLE = "CLAIM_UNREADABLE"  # a claim was sent but isn't a whole number of rupiah
CLAIM_METADATA_KEY = "claimed"  # S3 returns user metadata without the x-amz-meta- prefix


class Processor(Protocol):
    model_version: str

    def run(self, image_path: str | Path, doc_id: str | None = None) -> Processed: ...


def _configure_logging() -> None:
    structlog.configure(
        processors=[
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ]
    )


if os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):  # only inside Lambda: tests keep their config
    _configure_logging()

log = structlog.get_logger()

# Lazily created and reused across warm invocations. Tests inject fakes via `handle(...)`.
_processor: Processor | None = None
_repo: LedgerRepository | None = None
_s3: Any | None = None
_gate_cfg: GateConfig | None = None


def get_processor() -> Processor:
    """The ONNX pipeline, loaded once per container. Imported here (not at module top) so tests
    and the dev env never need onnxruntime."""
    global _processor
    if _processor is None:
        from src.extraction.onnx_infer import OnnxPipeline

        t0 = time.perf_counter()
        model_dir = os.environ.get("KIE_MODEL_DIR", str(HERE / "models" / "onnx"))
        _processor = OnnxPipeline(model_dir)
        log.info(
            "model_loaded",
            doc_id="",
            stage="init",
            duration_ms=round((time.perf_counter() - t0) * 1000),
            model_version=_processor.model_version,
        )
    return _processor


def get_repo() -> LedgerRepository:
    global _repo
    if _repo is None:
        _repo = LedgerRepository(
            endpoint_url=os.environ.get("DYNAMODB_ENDPOINT") or None,
            region=os.environ.get("AWS_REGION", "ap-south-1"),
        )
    return _repo


def get_s3() -> Any:
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "ap-south-1"))
    return _s3


def get_gate_cfg() -> GateConfig:
    global _gate_cfg
    if _gate_cfg is None:
        _gate_cfg = GateConfig.from_dict(load_config()["gate"])
    return _gate_cfg


# Load the model during the init phase when asked to (CONTEXT 5.12): Terraform sets
# PRELOAD_MODEL=1. The fallback (unset) is a lazy load on the first invoke.
if os.environ.get("PRELOAD_MODEL") == "1":
    get_processor()


# --- parsing ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class S3Object:
    bucket: str
    key: str


def s3_objects(message_body: str) -> Iterator[S3Object]:
    """S3 event records inside one SQS message body. The s3:TestEvent S3 sends when the
    notification is configured has no Records and yields nothing."""
    body = json.loads(message_body)
    for rec in body.get("Records", []):
        if not str(rec.get("eventName", "ObjectCreated")).startswith("ObjectCreated"):
            continue
        s3 = rec["s3"]
        # keys arrive URL-encoded, with spaces as '+'
        yield S3Object(s3["bucket"]["name"], urllib.parse.unquote_plus(s3["object"]["key"]))


def parse_claim(raw: str | None) -> tuple[int | None, bool]:
    """(claimed rupiah, was_valid). Same rule as the upload API: separators are dropped and
    what is left must be a whole number. Missing or blank means no claim (valid)."""
    if raw is None or not raw.strip():
        return None, True
    digits = raw.replace(",", "").replace(".", "").replace(" ", "").strip()
    if not digits.isdigit():
        return None, False
    return int(digits), True


def is_readable_image(data: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(data)) as im:
            im.verify()
    except Exception:  # truncated, not an image, decompression bomb, ...
        return False
    return True


def _hold(gate: GateResult, reason: str) -> GateResult:
    return GateResult(
        decision=Decision.NEEDS_REVIEW, checks=gate.checks, reasons=[*gate.reasons, reason]
    )


def _ms(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


# --- one object ------------------------------------------------------------------------------
def process_object(
    obj: S3Object,
    *,
    processor: Processor | None,
    repo: LedgerRepository,
    s3: Any,
    gate_cfg: GateConfig,
) -> str:
    """Process one uploaded object. Returns the outcome: stored status, 'DUPLICATE' or
    'MISSING'. Raises only on unexpected errors (the caller reports those to SQS)."""
    t0 = time.perf_counter()
    try:
        resp = s3.get_object(Bucket=obj.bucket, Key=obj.key)
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            # deleted before we got to it: nothing to store, nothing to retry
            log.warning("object_missing", doc_id="", stage="download", duration_ms=_ms(t0))
            return "MISSING"
        raise
    data: bytes = resp["Body"].read()
    metadata: dict[str, str] = resp.get("Metadata", {}) or {}
    doc_id = sha256(data).hexdigest()
    image_uri = f"s3://{obj.bucket}/{obj.key}"
    log.info("downloaded", doc_id=doc_id, stage="download", duration_ms=_ms(t0), size=len(data))

    t1 = time.perf_counter()
    existing = repo.get(doc_id)
    if existing is not None:
        log.info(
            "duplicate_skipped",
            doc_id=doc_id,
            stage="dedup",
            duration_ms=_ms(t1),
            model_version=existing.model_version,
            status=existing.status,
        )
        return "DUPLICATE"

    claim, claim_ok = parse_claim(metadata.get(CLAIM_METADATA_KEY))

    t2 = time.perf_counter()
    readable = is_readable_image(data)
    if not readable:
        model_version = ""
        receipt = Receipt(doc_id=doc_id)
        gate = run_gate(receipt, gate_cfg)
        prediction: dict[str, Any] | None = None
        log.warning("unreadable_image", doc_id=doc_id, stage="validate", duration_ms=_ms(t2))
    else:
        proc = processor or get_processor()
        model_version = proc.model_version
        suffix = Path(obj.key).suffix or ".jpg"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"{doc_id}{suffix}"
            path.write_bytes(data)
            out = proc.run(path, doc_id=doc_id)
        receipt, gate, prediction = out.receipt, out.gate, out.prediction
        log.info(
            "processed",
            doc_id=doc_id,
            stage="process",
            duration_ms=_ms(t2),
            model_version=model_version,
            decision=gate.decision.value,
        )

    if claim is not None:  # C6: claimed amount vs receipt total
        receipt = receipt.model_copy(update={"claimed": claim})
        gate = with_claim(receipt, gate, gate_cfg)
    if not readable:
        gate = _hold(gate, UNREADABLE)
    if not claim_ok:
        gate = _hold(gate, CLAIM_UNREADABLE)

    t3 = time.perf_counter()
    stored = repo.put_new(
        doc_id, receipt, gate, image_uri, model_version, prediction=prediction or None
    )
    if not stored:  # a concurrent delivery of the same bytes won the conditional write
        log.info(
            "duplicate_skipped",
            doc_id=doc_id,
            stage="store",
            duration_ms=_ms(t3),
            model_version=model_version,
        )
        return "DUPLICATE"
    log.info(
        "stored",
        doc_id=doc_id,
        stage="store",
        duration_ms=_ms(t3),
        model_version=model_version,
        decision=gate.decision.value,
        # reason codes only: strip the (expected=..,got=..) amounts, which are PII
        reasons=[r.split("(", 1)[0] for r in gate.reasons],
        has_claim=claim is not None,
        total_ms=_ms(t0),
    )
    return gate.decision.value


# --- entry points ----------------------------------------------------------------------------
def handle(
    event: dict[str, Any],
    *,
    processor: Processor | None = None,
    repo: LedgerRepository | None = None,
    s3: Any | None = None,
    gate_cfg: GateConfig | None = None,
) -> dict[str, list[dict[str, str]]]:
    """Process an SQS batch. Returns the partial-batch response: only messages that hit an
    unexpected error are listed, so SQS retries just those."""
    repo = repo or get_repo()
    s3 = s3 or get_s3()
    gate_cfg = gate_cfg or get_gate_cfg()
    failures: list[dict[str, str]] = []
    for record in event.get("Records", []):
        message_id = str(record.get("messageId", ""))
        try:
            for obj in s3_objects(record["body"]):
                process_object(obj, processor=processor, repo=repo, s3=s3, gate_cfg=gate_cfg)
        except Exception as e:
            # error type only: exception messages (e.g. validation errors) can echo receipt
            # content, which is PII. The message stays in SQS/DLQ for a local replay.
            log.error(
                "record_failed",
                doc_id="",
                stage="handler",
                message_id=message_id,
                error=type(e).__name__,
            )
            failures.append({"itemIdentifier": message_id})
    return {"batchItemFailures": failures}


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, list[dict[str, str]]]:
    return handle(event)
