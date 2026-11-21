"""API against moto DynamoDB and a tiny generated image (no Docker, no model)."""

from collections.abc import Iterator
from pathlib import Path

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws
from PIL import Image
from src.api.app import create_app
from src.extraction.schema import LineItem, Receipt
from src.pipeline import Processed
from src.storage.ledger import LedgerRepository
from src.validation.gate import GateConfig, run_gate

CFG = GateConfig()


@pytest.fixture
def ctx(tmp_path: Path) -> Iterator[tuple[TestClient, LedgerRepository, Path]]:
    img = tmp_path / "r.jpg"
    Image.new("RGB", (400, 800), "white").save(img)
    with mock_aws():
        repo = LedgerRepository(resource=boto3.resource("dynamodb", region_name="ap-south-1"))
        repo.ensure_tables()
        app = create_app(repo, CFG, image_roots=[tmp_path])
        yield TestClient(app), repo, img


def put(repo: LedgerRepository, img: Path, doc_id: str, items: int, total: int) -> None:
    r = Receipt(doc_id=doc_id, items=[LineItem(nm="Tea", price=items)], total=total)
    pred = {
        "words": ["Tea", "52.000"],
        "tags": ["B-menu.nm", "B-total.total_price"],
        "confs": [0.9, 0.5],
        "boxes": [[10, 10, 100, 40], [600, 800, 800, 830]],
    }
    assert repo.put_new(doc_id, r, run_gate(r, CFG), str(img), "t", prediction=pred)


def test_stats_and_queues(ctx: tuple[TestClient, LedgerRepository, Path]) -> None:
    c, repo, img = ctx
    put(repo, img, "ok", 10_000, 10_000)
    put(repo, img, "bad", 52_000, 25_000)
    s = c.get("/api/stats").json()
    assert s["held"] == 1 and s["in_ledger"] == 1 and s["auto_approval_rate"] == 0.5
    held = c.get("/api/receipts").json()
    assert [r["doc_id"] for r in held] == ["bad"]
    assert held[0]["explanations"][0]["headline"].startswith("The items, with tax and service")
    assert [r["doc_id"] for r in c.get("/api/ledger").json()] == ["ok"]


def test_detail_has_overlay_entities_and_image(
    ctx: tuple[TestClient, LedgerRepository, Path],
) -> None:
    c, repo, img = ctx
    put(repo, img, "bad", 52_000, 25_000)
    d = c.get("/api/receipts/bad").json()
    assert {e["cat"] for e in d["entities"]} == {"menu.nm", "total.total_price"}
    r = c.get("/api/receipts/bad/image?w=100")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"


def test_check_is_stateless_and_approve_moves_to_ledger(
    ctx: tuple[TestClient, LedgerRepository, Path],
) -> None:
    c, repo, img = ctx
    put(repo, img, "bad", 52_000, 25_000)
    fixed = c.get("/api/receipts/bad").json()["receipt"] | {"total": 52_000}
    chk = c.post("/api/receipts/bad/check", json=fixed).json()
    assert chk["gate"]["decision"] == "AUTO_APPROVED" and chk["explanations"] == []
    assert c.get("/api/stats").json()["held"] == 1  # check saved nothing
    out = c.post("/api/receipts/bad/approve", json=fixed).json()
    assert out["status"] == "APPROVED" and out["corrected"] is True
    assert c.get("/api/stats").json()["corrections_saved"] == 1
    assert c.post("/api/receipts/bad/approve", json=fixed).status_code == 409


def test_errors_are_plain_words(ctx: tuple[TestClient, LedgerRepository, Path]) -> None:
    c, _, _ = ctx
    assert "isn't in the system" in c.get("/api/receipts/nope").json()["detail"]
    assert c.get("/api/receipts?status=BOGUS").status_code == 400
    assert c.post("/api/upload", files={"file": ("a.jpg", b"x")}).status_code == 503


def test_image_outside_roots_is_refused(
    ctx: tuple[TestClient, LedgerRepository, Path], tmp_path: Path
) -> None:
    c, repo, _ = ctx
    outside = tmp_path.parent / "outside.jpg"
    Image.new("RGB", (10, 10)).save(outside)
    r = Receipt(doc_id="x", total=1)
    repo.put_new("x", r, run_gate(r, CFG), str(outside), "t")
    assert c.get("/api/receipts/x/image").status_code == 404


class FakeProcessor:
    def run(self, image_path: str | Path, doc_id: str | None = None) -> Processed:
        r = Receipt(doc_id=doc_id or "", items=[LineItem(price=10_000)], total=10_000)
        return Processed(
            r, run_gate(r, CFG), {"words": [], "tags": [], "confs": [], "boxes": []}, "fake"
        )


def test_upload_is_idempotent_and_rejects_corrupt_files(tmp_path: Path) -> None:
    with mock_aws():
        repo = LedgerRepository(resource=boto3.resource("dynamodb", region_name="ap-south-1"))
        repo.ensure_tables()
        up = tmp_path / "up"
        app = create_app(repo, CFG, [tmp_path], processor=FakeProcessor(), upload_dir=up)
        c = TestClient(app)
        img = tmp_path / "a.jpg"
        Image.new("RGB", (50, 50), "white").save(img)
        data = img.read_bytes()
        first = c.post("/api/upload", files={"file": ("a.jpg", data)}).json()
        again = c.post("/api/upload", files={"file": ("a.jpg", data)}).json()
        assert first["duplicate"] is False and again["duplicate"] is True
        assert sum(repo.counts().values()) == 1
        bad = c.post("/api/upload", files={"file": ("b.jpg", b"not an image")})
        assert bad.status_code == 422 and "readable image" in bad.json()["detail"]


def test_upload_with_claim_runs_c6(tmp_path: Path) -> None:
    with mock_aws():
        repo = LedgerRepository(resource=boto3.resource("dynamodb", region_name="ap-south-1"))
        repo.ensure_tables()
        app = create_app(repo, CFG, [tmp_path], processor=FakeProcessor(), upload_dir=tmp_path)
        c = TestClient(app)
        for colour, claim, want in (
            ("white", "10,000", "AUTO_APPROVED"),
            ("black", "15000", "NEEDS_REVIEW"),
        ):
            img = tmp_path / f"{colour}.png"
            Image.new("RGB", (40, 40), colour).save(img)
            out = c.post(
                "/api/upload", files={"file": (img.name, img.read_bytes())}, data={"claimed": claim}
            ).json()
            assert out["status"] == want
        held = c.get("/api/receipts", params={"status": "NEEDS_REVIEW"}).json()
        assert held[0]["claimed"] == 15000 and held[0]["claim_gap"] == 5000
        assert held[0]["explanations"][0]["code"] == "C6"
        bad = c.post("/api/upload", files={"file": ("w.png", b"x")}, data={"claimed": "12.5k"})
        assert bad.status_code == 422


def test_ledger_csv_export_with_claim_metadata(tmp_path: Path) -> None:
    with mock_aws():
        repo = LedgerRepository(resource=boto3.resource("dynamodb", region_name="ap-south-1"))
        repo.ensure_tables()
        app = create_app(repo, CFG, [tmp_path], processor=FakeProcessor(), upload_dir=tmp_path)
        c = TestClient(app)
        img = tmp_path / "ok.png"
        Image.new("RGB", (40, 40), "white").save(img)
        out = c.post(
            "/api/upload",
            files={"file": (img.name, img.read_bytes())},
            data={"claimed": "10000", "submitter": "=HYPERLINK(evil)", "purpose": " team  lunch "},
        ).json()
        assert out["status"] == "AUTO_APPROVED"
        res = c.get("/api/ledger.csv")
        assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
        header, row = res.text.strip().splitlines()
        assert header.startswith("receipt_id,approved_at,approved_by,submitter")
        assert "'=HYPERLINK(evil)" in row and "team lunch" in row and ",10000," in row
