"""LedgerRepository against moto's in-memory DynamoDB (no Docker, no network)."""

from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws
from src.extraction.schema import Decision, GateResult, LineItem, Receipt
from src.storage.ledger import APPROVED, AUTO_APPROVED, NEEDS_REVIEW, LedgerRepository
from src.validation.gate import GateConfig, run_gate


@pytest.fixture
def repo() -> Iterator[LedgerRepository]:
    with mock_aws():
        r = LedgerRepository(resource=boto3.resource("dynamodb", region_name="ap-south-1"))
        r.ensure_tables()
        yield r


def good() -> Receipt:
    return Receipt(doc_id="a", items=[LineItem(nm="x", price=10_000)], total=10_000)


def bad() -> Receipt:
    return Receipt(doc_id="b", items=[LineItem(nm="x", price=52_000)], total=25_000)


def put(repo: LedgerRepository, r: Receipt) -> GateResult:
    g = run_gate(r, GateConfig())
    assert repo.put_new(r.doc_id, r, g, image_path=f"img/{r.doc_id}.jpg", model_version="t")
    return g


def test_status_queues_and_counts(repo: LedgerRepository) -> None:
    put(repo, good())
    put(repo, bad())
    assert repo.counts() == {AUTO_APPROVED: 1, NEEDS_REVIEW: 1, APPROVED: 0}
    assert [r.doc_id for r in repo.list_by_status(NEEDS_REVIEW)] == ["b"]
    assert [r.doc_id for r in repo.ledger()] == ["a"]


def test_duplicate_upload_is_a_noop(repo: LedgerRepository) -> None:
    r = good()
    put(repo, r)
    assert repo.put_new(r.doc_id, r, run_gate(r, GateConfig())) is False
    assert sum(repo.counts().values()) == 1


def test_roundtrip_keeps_receipt_and_reasons(repo: LedgerRepository) -> None:
    put(repo, bad())
    got = repo.get("b")
    assert got is not None and got.receipt.total == 25_000
    assert got.gate.decision == Decision.NEEDS_REVIEW
    assert "C4_MISMATCH(expected=52000,got=25000)" in got.gate.reasons


def test_review_fix_moves_to_ledger_and_saves_correction(repo: LedgerRepository) -> None:
    put(repo, bad())
    fixed = bad().model_copy(update={"total": 52_000})
    repo.approve_after_review("b", fixed, run_gate(fixed, GateConfig()), prediction={"k": 1})
    assert repo.counts() == {AUTO_APPROVED: 0, NEEDS_REVIEW: 0, APPROVED: 1}
    got = repo.get("b")
    assert got is not None and got.corrected and got.receipt.total == 52_000
    corr = repo.list_corrections()
    assert len(corr) == 1 and corr[0]["doc_id"] == "b"
    assert Receipt.model_validate_json(corr[0]["original_json"]).total == 25_000
    assert Receipt.model_validate_json(corr[0]["corrected_json"]).total == 52_000


def test_approve_without_edit_saves_no_correction(repo: LedgerRepository) -> None:
    r = bad()
    put(repo, r)
    repo.approve_after_review("b", r, run_gate(r, GateConfig()))
    assert repo.counts()[APPROVED] == 1 and repo.list_corrections() == []


def test_missing_doc_raises(repo: LedgerRepository) -> None:
    with pytest.raises(KeyError):
        repo.approve_after_review("nope", good(), run_gate(good(), GateConfig()))
