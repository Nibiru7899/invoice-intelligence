"""CORD loader: ground-truth JSON -> normalized dict -> Receipt. Pure parsing, no ML."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from src.extraction.schema import LineItem, Receipt
from src.validation.money import parse_count, parse_money


def as_list(x: Any) -> list[Any]:
    """CORD quirk: a single item is a dict, several are a list, none is missing."""
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def normalize_gt_parse(gt: dict[str, Any]) -> dict[str, Any]:
    """Return a copy where menu, void_menu and every item's `sub` are lists of dicts."""
    out = dict(gt)
    for key in ("menu", "void_menu"):
        items = [dict(i) for i in as_list(gt.get(key)) if isinstance(i, dict)]
        for it in items:
            if "sub" in it:
                it["sub"] = [s for s in as_list(it["sub"]) if isinstance(s, dict)]
        out[key] = items
    for key in ("sub_total", "total"):
        v = gt.get(key)
        # sub_total/total can also be lists of one dict in some samples; merge to one dict
        if isinstance(v, list):
            merged: dict[str, Any] = {}
            for d in v:
                if isinstance(d, dict):
                    merged.update(d)
            out[key] = merged
        else:
            out[key] = v or {}
    return out


def iter_split(root: Path, split: str) -> Iterator[dict[str, Any]]:
    """Yield raw rows {id, sha256, ground_truth} for train / val / test."""
    path = root / "cord" / split / "gt.jsonl"
    with path.open(encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def scalar(v: Any) -> str | None:
    """Some CORD fields hold a list of printed values (e.g. total ['55,834','55,800']).
    Policy: take the LAST non-empty value (the final printed figure). E1 checks this choice."""
    if isinstance(v, list):
        vals = [x for x in v if isinstance(x, str) and x.strip()]
        return vals[-1] if vals else None
    return v if isinstance(v, str) else None


def _item(d: dict[str, Any]) -> LineItem:
    return LineItem(
        nm=scalar(d.get("nm")),
        cnt=parse_count(scalar(d.get("cnt"))),
        unitprice=parse_money(scalar(d.get("unitprice"))),
        price=parse_money(scalar(d.get("price"))),
        discountprice=parse_money(scalar(d.get("discountprice"))),
        subs=[_item(s) for s in d.get("sub", [])],
    )


def to_receipt(doc_id: str, gt_parse: dict[str, Any]) -> Receipt:
    g = normalize_gt_parse(gt_parse)
    st, tot = g["sub_total"], g["total"]
    return Receipt(
        doc_id=doc_id,
        items=[_item(i) for i in g["menu"]],
        void_items=[_item(i) for i in g["void_menu"]],
        subtotal=parse_money(scalar(st.get("subtotal_price"))),
        discount=parse_money(scalar(st.get("discount_price"))),
        service=parse_money(scalar(st.get("service_price"))),
        othersvc=parse_money(scalar(st.get("othersvc_price"))),
        tax=parse_money(scalar(st.get("tax_price"))),
        total=parse_money(scalar(tot.get("total_price"))),
        cash=parse_money(scalar(tot.get("cashprice"))),
        change=parse_money(scalar(tot.get("changeprice"))),
        card=parse_money(scalar(tot.get("creditcardprice"))),
        emoney=parse_money(scalar(tot.get("emoneyprice"))),
    )
