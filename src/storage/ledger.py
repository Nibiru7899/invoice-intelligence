"""LedgerRepository over DynamoDB (DynamoDB Local in dev, AWS in the cloud: one code path).

Tables
- receipts:    hash doc_id; GSI by_status (status, created_at). Holds every document + its state.
- corrections: hash doc_id, range corrected_at. Human fixes, kept as new labelled examples.

Status flow: AUTO_APPROVED | NEEDS_REVIEW -> (human fixes + approves) -> APPROVED.
The ledger is AUTO_APPROVED + APPROVED. Receipts are PII: nothing here logs their contents.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

import boto3
from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from src.extraction.schema import Decision, GateResult, Receipt

RECEIPTS = "receipts"
CORRECTIONS = "corrections"
BY_STATUS = "by_status"

AUTO_APPROVED = Decision.AUTO_APPROVED.value
NEEDS_REVIEW = Decision.NEEDS_REVIEW.value
APPROVED = "APPROVED"  # a human reviewed, corrected if needed, and approved
LEDGER_STATUSES = (AUTO_APPROVED, APPROVED)
ALL_STATUSES = (AUTO_APPROVED, NEEDS_REVIEW, APPROVED)


@dataclass(frozen=True)
class StoredReceipt:
    doc_id: str
    status: str
    created_at: str
    updated_at: str
    receipt: Receipt
    gate: GateResult
    image_path: str
    model_version: str
    corrected: bool
    prediction: dict[str, Any] | None = None  # words, boxes, tags, confs (for the photo overlay)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _from_item(item: dict[str, Any]) -> StoredReceipt:
    return StoredReceipt(
        doc_id=str(item["doc_id"]),
        status=str(item["status"]),
        created_at=str(item["created_at"]),
        updated_at=str(item["updated_at"]),
        receipt=Receipt.model_validate_json(str(item["receipt_json"])),
        gate=GateResult.model_validate_json(str(item["gate_json"])),
        image_path=str(item.get("image_path", "")),
        model_version=str(item.get("model_version", "")),
        corrected=bool(item.get("corrected", False)),
        prediction=json.loads(str(item["prediction_json"]))
        if item.get("prediction_json")
        else None,
    )


class LedgerRepository:
    def __init__(
        self,
        endpoint_url: str | None = None,
        region: str = "ap-south-1",
        resource: Any | None = None,
    ) -> None:
        self._ddb: Any = resource or boto3.resource(
            "dynamodb",
            endpoint_url=endpoint_url or None,
            region_name=region,
            # DynamoDB Local accepts any credentials; real AWS uses the normal chain.
            **(
                {"aws_access_key_id": "local", "aws_secret_access_key": "local"}
                if endpoint_url
                else {}
            ),
        )
        self._receipts: Any = self._ddb.Table(RECEIPTS)
        self._corrections: Any = self._ddb.Table(CORRECTIONS)

    # --- setup -------------------------------------------------------------------------
    def ensure_tables(self) -> None:
        existing = {t.name for t in self._ddb.tables.all()}
        if RECEIPTS not in existing:
            self._ddb.create_table(
                TableName=RECEIPTS,
                KeySchema=[{"AttributeName": "doc_id", "KeyType": "HASH"}],
                AttributeDefinitions=[
                    {"AttributeName": "doc_id", "AttributeType": "S"},
                    {"AttributeName": "status", "AttributeType": "S"},
                    {"AttributeName": "created_at", "AttributeType": "S"},
                ],
                GlobalSecondaryIndexes=[
                    {
                        "IndexName": BY_STATUS,
                        "KeySchema": [
                            {"AttributeName": "status", "KeyType": "HASH"},
                            {"AttributeName": "created_at", "KeyType": "RANGE"},
                        ],
                        "Projection": {"ProjectionType": "ALL"},
                    }
                ],
                BillingMode="PAY_PER_REQUEST",
            ).wait_until_exists()
        if CORRECTIONS not in existing:
            self._ddb.create_table(
                TableName=CORRECTIONS,
                KeySchema=[
                    {"AttributeName": "doc_id", "KeyType": "HASH"},
                    {"AttributeName": "corrected_at", "KeyType": "RANGE"},
                ],
                AttributeDefinitions=[
                    {"AttributeName": "doc_id", "AttributeType": "S"},
                    {"AttributeName": "corrected_at", "AttributeType": "S"},
                ],
                BillingMode="PAY_PER_REQUEST",
            ).wait_until_exists()

    # --- writes ------------------------------------------------------------------------
    def put_new(
        self,
        doc_id: str,
        receipt: Receipt,
        gate: GateResult,
        image_path: str = "",
        model_version: str = "",
        prediction: dict[str, Any] | None = None,
    ) -> bool:
        """Store a freshly processed receipt. Returns False if doc_id already exists (no-op),
        which makes re-delivery of the same upload idempotent."""
        now = _now()
        try:
            self._receipts.put_item(
                Item={
                    "doc_id": doc_id,
                    "status": gate.decision.value,
                    "created_at": now,
                    "updated_at": now,
                    "receipt_json": receipt.model_dump_json(),
                    "gate_json": gate.model_dump_json(),
                    "image_path": image_path,
                    "model_version": model_version,
                    "corrected": False,
                    "prediction_json": json.dumps(prediction) if prediction else "",
                },
                ConditionExpression="attribute_not_exists(doc_id)",
            )
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def approve_after_review(
        self,
        doc_id: str,
        corrected: Receipt,
        gate_after_edit: GateResult,
        prediction: dict[str, Any] | None = None,
    ) -> None:
        """A human approved this receipt (possibly after editing it).

        Moves it to the ledger as APPROVED and saves the correction as a new labelled example
        (original model output + corrected receipt + the word-level prediction if given).
        """
        current = self.get(doc_id)
        if current is None:
            raise KeyError(doc_id)
        changed = corrected.model_dump() != current.receipt.model_dump()
        now = _now()
        self._receipts.update_item(
            Key={"doc_id": doc_id},
            UpdateExpression=(
                "SET #s = :s, updated_at = :u, receipt_json = :r, gate_json = :g, corrected = :c"
            ),
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":s": APPROVED,
                ":u": now,
                ":r": corrected.model_dump_json(),
                ":g": gate_after_edit.model_dump_json(),
                ":c": changed,
            },
        )
        if changed:
            self._corrections.put_item(
                Item={
                    "doc_id": doc_id,
                    "corrected_at": now,
                    "image_path": current.image_path,
                    "original_json": current.receipt.model_dump_json(),
                    "corrected_json": corrected.model_dump_json(),
                    "prediction_json": json.dumps(prediction) if prediction else "",
                }
            )

    # --- reads -------------------------------------------------------------------------
    def get(self, doc_id: str) -> StoredReceipt | None:
        item = self._receipts.get_item(Key={"doc_id": doc_id}).get("Item")
        return _from_item(item) if item else None

    def list_by_status(self, status: str) -> list[StoredReceipt]:
        out: list[StoredReceipt] = []
        kwargs: dict[str, Any] = {
            "IndexName": BY_STATUS,
            "KeyConditionExpression": Key("status").eq(status),
        }
        while True:
            resp = self._receipts.query(**kwargs)
            out.extend(_from_item(i) for i in resp["Items"])
            if "LastEvaluatedKey" not in resp:
                break
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
        return sorted(out, key=lambda r: r.created_at)

    def ledger(self) -> list[StoredReceipt]:
        rows = [r for s in LEDGER_STATUSES for r in self.list_by_status(s)]
        return sorted(rows, key=lambda r: r.created_at)

    def counts(self) -> dict[str, int]:
        return {s: len(self.list_by_status(s)) for s in ALL_STATUSES}

    def list_corrections(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        kwargs: dict[str, Any] = {}
        while True:
            resp = self._corrections.scan(**kwargs)
            items.extend(cast(list[dict[str, Any]], resp["Items"]))
            if "LastEvaluatedKey" not in resp:
                break
            kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]
        return sorted(items, key=lambda i: str(i["corrected_at"]))
