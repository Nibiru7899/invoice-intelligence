"""Per-word BIO tags -> entities -> row-band item grouping -> gt_parse-shaped tree -> Receipt.

Torch-free. The tree has the same shape as CORD's `gt_parse`, so the loader's `to_receipt`
parses it (one money-parsing code path) and the metrics compare trees directly.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Any

from src.data.loader import to_receipt
from src.extraction.labels import category, repair_bio
from src.extraction.schema import Receipt

ITEM_PREFIX = "menu."
LOOSE_FIELDS = frozenset({"vatyn", "etc", "itemsubtotal"})
SUB_PREFIX = "menu.sub."
# Receipt field -> category its confidence comes from
CONF_SOURCE = {
    "subtotal": "sub_total.subtotal_price",
    "discount": "sub_total.discount_price",
    "service": "sub_total.service_price",
    "othersvc": "sub_total.othersvc_price",
    "tax": "sub_total.tax_price",
    "total": "total.total_price",
}


@dataclass
class Entity:
    cat: str
    text: str
    conf: float
    y0: float
    y1: float
    x0: float
    x1: float = 0.0

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2


def entity_boxes(
    words: list[str], tags: list[str], confs: list[float], boxes: list[list[int]]
) -> list[dict[str, Any]]:
    """Entities with their 0..1000 boxes, for the UI's photo overlay."""
    return [
        {
            "cat": e.cat,
            "text": e.text,
            "conf": round(e.conf, 4),
            "box": [round(e.x0), round(e.y0), round(e.x1), round(e.y1)],
        }
        for e in entities(words, tags, confs, boxes)
    ]


def entities(
    words: list[str], tags: list[str], confs: list[float], boxes: list[list[int]]
) -> list[Entity]:
    """Merge consecutive words of one category (B- starts, I- continues) into entities."""
    out: list[_Span] = []
    cur: _Span | None = None
    for w, t, c, b in zip(words, repair_bio(tags), confs, boxes, strict=True):
        cat = category(t)
        if cat is None:
            cur = None
            continue
        if t.startswith("B-") or cur is None or cur.cat != cat:
            cur = _Span(cat, [w], [c], b[1], b[3], b[0], b[2])
            out.append(cur)
        else:
            cur.words.append(w)
            cur.confs.append(c)
            cur.y0, cur.y1 = min(cur.y0, b[1]), max(cur.y1, b[3])
            cur.x0, cur.x1 = min(cur.x0, b[0]), max(cur.x1, b[2])
    return [
        Entity(s.cat, " ".join(s.words), sum(s.confs) / len(s.confs), s.y0, s.y1, s.x0, s.x1)
        for s in out
    ]


@dataclass
class _Span:
    cat: str
    words: list[str]
    confs: list[float]
    y0: float
    y1: float
    x0: float
    x1: float


@dataclass
class _Item:
    fields: dict[str, str] = field(default_factory=dict)
    last_row: int = 0
    subs: list[dict[str, str]] = field(default_factory=list)
    sub_row: list[int] = field(default_factory=list)


def _row_ids(ents: list[Entity], tol: float) -> dict[int, int]:
    """Cluster entities into visual rows by y-centre; returns {id(entity): row index}."""
    rows: dict[int, int] = {}
    n, mean, count = -1, 0.0, 0
    for e in sorted(ents, key=lambda x: x.yc):
        if n < 0 or abs(e.yc - mean) >= tol:
            n, mean, count = n + 1, e.yc, 1
        else:
            mean, count = (mean * count + e.yc) / (count + 1), count + 1
        rows[id(e)] = n
    return rows


def _joins(fields: dict[str, str], last_row: int, row: int, key: str) -> bool:
    """Does an entity at `row` belong to the thing (item / sub-item) last seen at `last_row`?

    Same row: yes if the field is free, or it is a name continuing. Next row: only while the
    thing has no price yet and either the field is free or it is a wrapped name.
    """
    free = key not in fields
    if row == last_row:
        return free or key == "nm"
    if row == last_row + 1 and "price" not in fields:
        return free or key == "nm"
    return False


def _put(fields: dict[str, str], key: str, text: str) -> None:
    fields[key] = f"{fields[key]} {text}" if key in fields else text


def group_items(ents: list[Entity], tol: float) -> list[_Item]:
    menu_ents = [e for e in ents if e.cat.startswith(ITEM_PREFIX)]
    rid = _row_ids(menu_ents, tol)
    items: list[_Item] = []
    for e in sorted(menu_ents, key=lambda x: (rid[id(x)], x.x0)):
        row = rid[id(e)]
        if e.cat.startswith(SUB_PREFIX):
            key = e.cat[len(SUB_PREFIX) :]
            if not items:
                items.append(_Item(last_row=row))
            it = items[-1]
            if it.subs and _joins(it.subs[-1], it.sub_row[-1], row, key):
                _put(it.subs[-1], key, e.text)
                it.sub_row[-1] = row
            else:
                it.subs.append({key: e.text})
                it.sub_row.append(row)
            continue
        key = e.cat[len(ITEM_PREFIX) :]
        cur = items[-1] if items else None
        # annotations that sit away from the item row (e.g. "10% Tax Included") belong to the
        # item they follow, not to a new item
        loose = key in LOOSE_FIELDS and cur is not None and key not in cur.fields
        if cur is not None and (loose or _joins(cur.fields, cur.last_row, row, key)):
            _put(cur.fields, key, e.text)
            cur.last_row = max(cur.last_row, row)
        else:
            items.append(_Item(fields={key: e.text}, last_row=row))
    return items


def build_tree(ents: list[Entity], tol: float) -> dict[str, Any]:
    tree: dict[str, Any] = {}
    best: dict[str, Entity] = {}
    for e in ents:
        if e.cat.startswith(ITEM_PREFIX):
            continue
        if e.cat not in best or e.conf > best[e.cat].conf:
            best[e.cat] = e
    for cat, e in best.items():
        section, key = cat.split(".", 1)
        tree.setdefault(section, {})[key] = e.text
    items = group_items(ents, tol)
    if items:
        menu: list[dict[str, Any]] = []
        for it in items:
            d: dict[str, Any] = dict(it.fields)
            if it.subs:
                d["sub"] = it.subs
            menu.append(d)
        tree["menu"] = menu
    return tree


def assemble(
    doc_id: str,
    words: list[str],
    tags: list[str],
    confs: list[float],
    boxes: list[list[int]],
) -> tuple[dict[str, Any], Receipt]:
    ents = entities(words, tags, confs, boxes)
    heights = [e.y1 - e.y0 for e in ents if e.y1 > e.y0]
    tol = 0.6 * (statistics.median(heights) if heights else 10.0)
    tree = build_tree(ents, tol)
    receipt = to_receipt(doc_id, tree)
    best: dict[str, float] = {}
    for e in ents:
        if not e.cat.startswith(ITEM_PREFIX) and e.conf >= best.get(e.cat, -1.0):
            best[e.cat] = e.conf
    receipt.confidences = {f: best[c] for f, c in CONF_SOURCE.items() if c in best}
    return tree, receipt
