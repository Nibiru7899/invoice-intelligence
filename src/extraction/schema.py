"""Cross-module contract (single writer). Money is integer rupiah (minor units), never float."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field


class LineItem(BaseModel):
    nm: str | None = None
    cnt: int | None = None
    unitprice: int | None = None
    price: int | None = None
    discountprice: int | None = None
    subs: list[LineItem] = Field(default_factory=list)  # modifiers / sub-items


class Receipt(BaseModel):
    doc_id: str
    items: list[LineItem] = Field(default_factory=list)
    void_items: list[LineItem] = Field(default_factory=list)
    subtotal: int | None = None
    discount: int | None = None
    service: int | None = None
    othersvc: int | None = None
    tax: int | None = None
    total: int | None = None
    cash: int | None = None
    change: int | None = None
    card: int | None = None
    emoney: int | None = None
    # Expense-claim metadata typed by the submitter, not read from the photo (ADR 0011). PII.
    claimed: int | None = None  # amount claimed, integer rupiah
    submitter: str | None = None  # name or employee ID
    purpose: str | None = None  # what it was for
    # per-field confidence in [0, 1], filled by the model; empty for ground truth.
    confidences: dict[str, float] = Field(default_factory=dict)


class Decision(StrEnum):
    AUTO_APPROVED = "AUTO_APPROVED"
    NEEDS_REVIEW = "NEEDS_REVIEW"


class CheckStatus(StrEnum):
    PASS = "pass"
    FAIL = "fail"
    NA = "na"  # not applicable: the inputs it needs are absent


class CheckResult(BaseModel):
    name: str  # C1..C6
    status: CheckStatus
    variant: str | None = None  # which formula variant passed (CONTEXT 5.4)
    expected: int | None = None
    got: int | None = None


class GateResult(BaseModel):
    decision: Decision
    checks: list[CheckResult]
    reasons: list[str]  # machine-readable, e.g. "C3_MISMATCH(expected=52000,got=25000)"
