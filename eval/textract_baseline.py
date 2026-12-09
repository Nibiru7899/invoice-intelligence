"""Commercial baseline T: AWS Textract AnalyzeExpense on the CORD-v2 TEST split (CONTEXT 6.2, 7).

Paid API (~$0.01/page). Every response is cached by image sha256 in eval/textract_cache/, so a
rerun costs $0 and cannot drift. Only calls AWS for images missing from the cache.

    uv run python -m eval.textract_baseline --profile default            # fetch (paid once)
    uv run python -m eval.textract_baseline --offline                    # cache only

`eval.run_final` reads the cache through `load_receipts()`; this module never scores anything.

Mapping (documented in the E8 report): SummaryFields TOTAL->total, SUBTOTAL->subtotal,
TAX->tax, DISCOUNT->discount, SERVICE_CHARGE->service; LineItem ITEM->nm, QUANTITY->cnt,
UNIT_PRICE->unitprice, PRICE->price. When a type appears several times, the highest-confidence
value wins. Values are parsed with the same `parse_money` as every other system (IDR, 0 minor
digits). Field confidence = ValueDetection.Confidence / 100, so the same gate and θ apply.
"""

from __future__ import annotations

import argparse
import io
import json
import time
from hashlib import sha256
from pathlib import Path
from typing import Any

from PIL import Image
from src.config import load_config
from src.data.loader import iter_split
from src.extraction.schema import LineItem, Receipt
from src.validation.money import parse_count, parse_money

SPLIT = "test"
CACHE = Path("eval/textract_cache")
MAX_BYTES = 5 * 1024 * 1024  # AnalyzeExpense limit for documents sent as bytes
SUMMARY_MAP = {
    "TOTAL": "total",
    "SUBTOTAL": "subtotal",
    "TAX": "tax",
    "DISCOUNT": "discount",
    "SERVICE_CHARGE": "service",
}
ITEM_MAP = {"ITEM": "nm", "QUANTITY": "cnt", "UNIT_PRICE": "unitprice", "PRICE": "price"}


def image_bytes(path: Path) -> tuple[bytes, str]:
    """PNG bytes as-is when under the limit, else a JPEG (quality 95) of the same pixels."""
    data = path.read_bytes()
    if len(data) <= MAX_BYTES:
        return data, "png"
    with Image.open(path) as im:
        rgb = im.convert("RGB")
        for q in (95, 90, 85):
            buf = io.BytesIO()
            rgb.save(buf, "JPEG", quality=q)
            if buf.tell() <= MAX_BYTES:
                return buf.getvalue(), f"jpeg-q{q}"
    raise ValueError(f"{path.name}: still over 5 MB as JPEG")


def _type(field: dict[str, Any]) -> str:
    return str(field.get("Type", {}).get("Text", ""))


def _value(field: dict[str, Any]) -> tuple[str, float]:
    vd = field.get("ValueDetection", {}) or {}
    return str(vd.get("Text", "")), float(vd.get("Confidence", 0.0)) / 100


def to_receipt(doc_id: str, resp: dict[str, Any]) -> Receipt:
    best: dict[str, tuple[int, float]] = {}
    items: list[LineItem] = []
    for doc in resp.get("ExpenseDocuments", []):
        for f in doc.get("SummaryFields", []):
            name = SUMMARY_MAP.get(_type(f))
            if not name:
                continue
            text, conf = _value(f)
            amount = parse_money(text)
            if amount is not None and (name not in best or conf > best[name][1]):
                best[name] = (amount, conf)
        for group in doc.get("LineItemGroups", []):
            for li in group.get("LineItems", []):
                kw: dict[str, Any] = {}
                for f in li.get("LineItemExpenseFields", []):
                    name = ITEM_MAP.get(_type(f))
                    if not name or name in kw:
                        continue
                    text, _ = _value(f)
                    if name == "nm":
                        kw[name] = text or None
                    elif name == "cnt":
                        kw[name] = parse_count(text)
                    else:
                        kw[name] = parse_money(text)
                if kw:
                    items.append(LineItem(**kw))
    return Receipt(
        doc_id=doc_id,
        items=items,
        **{k: v for k, (v, _) in best.items()},
        confidences={k: c for k, (_, c) in best.items()},
    )


def load_receipts(root: Path) -> dict[str, Receipt]:
    """doc_id -> Receipt from the cache (raises if any test image is missing)."""
    out: dict[str, Receipt] = {}
    for row in iter_split(root, SPLIT):
        p = CACHE / f"{row['sha256']}.json"
        out[row["id"]] = to_receipt(
            row["id"], json.loads(p.read_text(encoding="utf-8"))["response"]
        )
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="capstone")
    ap.add_argument("--region", default="ap-south-1")
    ap.add_argument("--offline", action="store_true", help="never call AWS")
    a = ap.parse_args()
    root = Path(load_config()["data"]["root"])
    CACHE.mkdir(parents=True, exist_ok=True)
    rows = list(iter_split(root, SPLIT))
    client = None
    called = cached = 0
    for row in rows:
        img = root / "cord" / SPLIT / "images" / f"{row['id']}.png"
        key = row["sha256"]
        assert sha256(img.read_bytes()).hexdigest() == key, f"{row['id']}: sha256 mismatch"
        out = CACHE / f"{key}.json"
        if out.exists():
            cached += 1
            continue
        if a.offline:
            raise SystemExit(f"{row['id']} not cached and --offline given")
        if client is None:
            import boto3

            client = boto3.Session(profile_name=a.profile, region_name=a.region).client("textract")
        data, sent_as = image_bytes(img)
        t0 = time.perf_counter()
        resp = client.analyze_expense(Document={"Bytes": data})
        ms = round((time.perf_counter() - t0) * 1000)
        resp.pop("ResponseMetadata", None)
        out.write_text(
            json.dumps(
                {
                    "doc_id": row["id"],
                    "sent_as": sent_as,
                    "latency_ms": ms,
                    "pages": resp.get("DocumentMetadata", {}).get("Pages", 1),
                    "response": resp,
                }
            ),
            encoding="utf-8",
        )
        called += 1
        print(f"{row['id']}: {sent_as}, {ms} ms", flush=True)
    print(f"done: {called} AnalyzeExpense calls, {cached} from cache, {len(rows)} test receipts")


if __name__ == "__main__":
    main()
