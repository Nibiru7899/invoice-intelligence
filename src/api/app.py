"""FastAPI app. No business rules live here: the gate is src/validation, storage is
LedgerRepository. Receipt contents are PII, so nothing here logs them.

Run:  uvicorn src.api.main:app --port 8000
"""

from __future__ import annotations

import csv
import hashlib
import io
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel

from src.extraction.assemble import entity_boxes
from src.extraction.schema import GateResult, Receipt
from src.pipeline import Processed, with_claim
from src.storage.ledger import (
    ALL_STATUSES,
    APPROVED,
    AUTO_APPROVED,
    LEDGER_STATUSES,
    NEEDS_REVIEW,
    LedgerRepository,
    StoredReceipt,
)
from src.validation.explain import explain_all
from src.validation.gate import GateConfig, run_gate


class Processor(Protocol):
    def run(self, image_path: str | Path, doc_id: str | None = None) -> Processed: ...


class CheckResponse(BaseModel):
    gate: GateResult
    explanations: list[dict[str, Any]]


def _explanations(gate: GateResult, theta: float | None = None) -> list[dict[str, Any]]:
    out = []
    for e in explain_all(gate.reasons, theta):
        d = asdict(e)
        d["difference"] = e.difference
        d["fields"] = list(e.fields)
        out.append(d)
    return out


def _summary(s: StoredReceipt, theta: float | None = None) -> dict[str, Any]:
    first = next((i.nm for i in s.receipt.items if i.nm), None)
    return {
        "doc_id": s.doc_id,
        "status": s.status,
        "created_at": s.created_at,
        "updated_at": s.updated_at,
        "total": s.receipt.total,
        "claimed": s.receipt.claimed,
        "submitter": s.receipt.submitter,
        "purpose": s.receipt.purpose,
        "claim_gap": (
            s.receipt.claimed - s.receipt.total
            if s.receipt.claimed is not None and s.receipt.total is not None
            else None
        ),
        "first_item": first,
        "item_count": len(s.receipt.items),
        "corrected": s.corrected,
        "explanations": _explanations(s.gate, theta),
    }


def _detail(s: StoredReceipt, theta: float | None = None) -> dict[str, Any]:
    pred = s.prediction
    entities = (
        entity_boxes(pred["words"], pred["tags"], pred["confs"], pred["boxes"]) if pred else []
    )
    return {
        **_summary(s, theta),
        "receipt": s.receipt.model_dump(),
        "gate": s.gate.model_dump(mode="json"),
        "entities": entities,
        "model_version": s.model_version,
    }


CSV_COLUMNS = (
    "receipt_id",
    "approved_at",
    "approved_by",
    "submitter",
    "purpose",
    "receipt_total_idr",
    "tax_idr",
    "service_idr",
    "claimed_idr",
    "claim_minus_receipt_idr",
    "corrected_by_person",
)
MAX_TEXT = 120
FORMULA_START = ("=", "+", "-", "@", chr(9), chr(13))


def _clean_text(v: str | None) -> str | None:
    if v is None:
        return None
    v = " ".join(v.split())[:MAX_TEXT]
    return v or None


def _csv_safe(v: str | None) -> str:
    """Stop spreadsheet formula injection: a cell starting with = + - @ is shown as text."""
    if not v:
        return ""
    return "'" + v if v[0] in FORMULA_START else v


def create_app(
    repo: LedgerRepository,
    gate_cfg: GateConfig,
    image_roots: list[Path],
    processor: Processor | None = None,
    upload_dir: Path | None = None,
    static_dir: Path | None = None,
) -> FastAPI:
    app = FastAPI(title="Receipt review API", docs_url="/api/docs", openapi_url="/api/openapi.json")
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["*"],
        allow_headers=["*"],
    )
    roots = [r.resolve() for r in image_roots]

    def _stored(doc_id: str) -> StoredReceipt:
        s = repo.get(doc_id)
        if s is None:
            raise HTTPException(404, "That receipt isn't in the system.")
        return s

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "can_process_uploads": processor is not None}

    @app.get("/api/stats")
    def stats() -> dict[str, Any]:
        counts = repo.counts()
        total = sum(counts.values())
        return {
            "counts": counts,
            "total": total,
            "held": counts[NEEDS_REVIEW],
            "in_ledger": counts[AUTO_APPROVED] + counts[APPROVED],
            "auto_approval_rate": counts[AUTO_APPROVED] / total if total else None,
            "corrections_saved": len(repo.list_corrections()),
            "can_process_uploads": processor is not None,
            # Synthetic rows (scripts/seed_ledger.py --demo) must never pass for real results.
            "demo_data": any(
                r.model_version == "demo-synthetic"
                for s in ALL_STATUSES
                for r in repo.list_by_status(s)
            ),
        }

    @app.get("/api/receipts")
    def list_receipts(
        status: str = Query(NEEDS_REVIEW, description="comma-separated statuses"),
    ) -> list[dict[str, Any]]:
        wanted = [s for s in status.split(",") if s]
        bad = [s for s in wanted if s not in ALL_STATUSES]
        if bad:
            raise HTTPException(400, f"Unknown status: {bad[0]}")
        rows = [r for s in wanted for r in repo.list_by_status(s)]
        key = (lambda r: r.created_at) if NEEDS_REVIEW in wanted else (lambda r: r.updated_at)
        rows.sort(key=key, reverse=NEEDS_REVIEW not in wanted)
        return [_summary(r, gate_cfg.theta) for r in rows]

    @app.get("/api/ledger")
    def ledger() -> list[dict[str, Any]]:
        rows = sorted(repo.ledger(), key=lambda r: r.updated_at, reverse=True)
        return [_summary(r, gate_cfg.theta) for r in rows if r.status in LEDGER_STATUSES]

    @app.get("/api/ledger.csv")
    def ledger_csv() -> Response:
        """Approved claims as CSV, for accounting software or a reimbursement sheet.
        Money is whole rupiah (integers)."""
        rows = sorted(repo.ledger(), key=lambda r: r.updated_at)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(CSV_COLUMNS)
        for r in rows:
            if r.status not in LEDGER_STATUSES:
                continue
            rc = r.receipt
            gap = rc.claimed - rc.total if rc.claimed is not None and rc.total is not None else None
            w.writerow(
                [
                    r.doc_id,
                    r.updated_at,
                    "auto" if r.status == AUTO_APPROVED else "person",
                    _csv_safe(rc.submitter),
                    _csv_safe(rc.purpose),
                    rc.total,
                    rc.tax,
                    rc.service,
                    rc.claimed,
                    gap,
                    "yes" if r.corrected else "no",
                ]
            )
        return Response(
            buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="approved-claims.csv"'},
        )

    @app.get("/api/receipts/{doc_id}")
    def get_receipt(doc_id: str) -> dict[str, Any]:
        return _detail(_stored(doc_id), gate_cfg.theta)

    @lru_cache(maxsize=256)  # noqa: B019 - closure cache, intentional
    def _thumb(path: str, width: int) -> bytes:
        with Image.open(path) as opened:
            rgb = opened.convert("RGB")
        if width and rgb.width > width:
            rgb = rgb.resize(
                (width, round(rgb.height * width / rgb.width)), Image.Resampling.LANCZOS
            )
        buf = io.BytesIO()
        rgb.save(buf, "JPEG", quality=82)
        return buf.getvalue()

    @app.get("/api/receipts/{doc_id}/image")
    def image(doc_id: str, w: int = Query(0, ge=0, le=2400)) -> Response:
        s = _stored(doc_id)
        p = Path(s.image_path).resolve() if s.image_path else None
        if p is None or not p.is_file() or not any(p.is_relative_to(r) for r in roots):
            raise HTTPException(404, "The photo for this receipt isn't available.")
        return Response(
            _thumb(str(p), w), media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"}
        )

    @app.post("/api/receipts/{doc_id}/check", response_model=CheckResponse)
    def check(doc_id: str, receipt: Receipt) -> CheckResponse:
        """Re-run the gate on an edited receipt. Saves nothing."""
        _stored(doc_id)
        gate = run_gate(receipt.model_copy(update={"doc_id": doc_id}), gate_cfg)
        return CheckResponse(gate=gate, explanations=_explanations(gate, gate_cfg.theta))

    @app.post("/api/receipts/{doc_id}/approve")
    def approve(doc_id: str, receipt: Receipt) -> dict[str, Any]:
        """A person approves (possibly after editing). The gate is re-run and recorded, and an
        edited receipt is saved as a new labelled example."""
        current = _stored(doc_id)
        if current.status == APPROVED:
            raise HTTPException(409, "This receipt was already approved.")
        fixed = receipt.model_copy(update={"doc_id": doc_id})
        repo.approve_after_review(doc_id, fixed, run_gate(fixed, gate_cfg), current.prediction)
        return _detail(_stored(doc_id), gate_cfg.theta)

    @app.post("/api/upload")
    async def upload(
        file: UploadFile = File(...),  # noqa: B008
        claimed: str | None = Form(None),  # noqa: B008
        submitter: str | None = Form(None),  # noqa: B008
        purpose: str | None = Form(None),  # noqa: B008
    ) -> dict[str, Any]:
        claim: int | None = None
        if claimed is not None and claimed.strip():
            digits = claimed.replace(",", "").replace(".", "").replace(" ", "").strip()
            if not digits.isdigit():
                raise HTTPException(422, "The claimed amount should be a whole number of rupiah.")
            claim = int(digits)
        if processor is None or upload_dir is None:
            raise HTTPException(
                503, "Uploads need the reading model, which isn't loaded in this server."
            )
        data = await file.read()
        try:
            Image.open(io.BytesIO(data)).verify()
        except Exception as e:  # corrupt or not an image
            raise HTTPException(
                422, "That file isn't a readable image. Try a JPG or PNG photo."
            ) from e
        sha = hashlib.sha256(data).hexdigest()
        upload_dir.mkdir(parents=True, exist_ok=True)
        path = upload_dir / f"{sha}.jpg"
        path.write_bytes(data)
        existing = repo.get(sha)
        if existing is not None:  # same photo again: no-op
            return {"doc_id": sha, "duplicate": True, "status": existing.status}
        out = processor.run(path, doc_id=sha)
        receipt, gate = out.receipt, out.gate
        meta = {
            "submitter": _clean_text(submitter),
            "purpose": _clean_text(purpose),
        }
        receipt = receipt.model_copy(update=meta)
        if claim is not None:
            receipt = receipt.model_copy(update={"claimed": claim})
            gate = with_claim(receipt, gate, gate_cfg)
        repo.put_new(sha, receipt, gate, str(path), out.model_version, prediction=out.prediction)
        return {"doc_id": sha, "duplicate": False, "status": gate.decision.value}

    if static_dir and static_dir.is_dir():
        from fastapi.staticfiles import StaticFiles

        app.mount("/", StaticFiles(directory=static_dir, html=True), name="web")
    return app
