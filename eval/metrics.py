"""Metric code (CONTEXT 6.1). Pure Python, hand-checked in tests/test_metrics.py.

Trees are CORD `gt_parse`-shaped dicts. Both sides are normalized the same way first:
money -> integer string, counts -> integer string, text -> casefold + collapsed spaces.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any

import zss
from src.data.loader import as_list, normalize_gt_parse
from src.validation.money import parse_count, parse_money

Leaf = tuple[str, str]  # (field path, normalized value)


def _norm_value(key: str, value: str) -> str:
    if key.endswith("price") or key == "itemsubtotal":
        m = parse_money(value)
        return str(abs(m)) if m is not None else ""
    if key.endswith("cnt"):
        c = parse_count(value)
        return str(c) if c is not None else ""
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _values(v: Any) -> list[str]:
    return [x for x in as_list(v) if isinstance(x, str)]


def flatten(tree: dict[str, Any]) -> list[Leaf]:
    """All (path, value) leaves; list-valued GT fields yield one leaf per printed value."""
    t = normalize_gt_parse(tree)
    out: list[Leaf] = []
    for item in t["menu"]:
        for k, v in item.items():
            if k == "sub":
                for s in item["sub"]:
                    out += [
                        (f"menu.sub.{sk}", _norm_value(sk, x))
                        for sk, sv in s.items()
                        for x in _values(sv)
                    ]
            else:
                out += [(f"menu.{k}", _norm_value(k, x)) for x in _values(v)]
    for it in t["void_menu"]:
        out += [(f"void_menu.{k}", _norm_value(k, x)) for k, v in it.items() for x in _values(v)]
    for sec in ("sub_total", "total"):
        for k, v in t[sec].items():
            out += [(f"{sec}.{k}", _norm_value(k, x)) for x in _values(v)]
    return [(p, v) for p, v in out if v != ""]


def entity_f1(preds: list[dict[str, Any]], gts: list[dict[str, Any]]) -> dict[str, float]:
    """Micro P/R/F1 over multisets of (field, normalized value) across all receipts."""
    tp = fp = fn = 0
    for p, g in zip(preds, gts, strict=True):
        cp, cg = Counter(flatten(p)), Counter(flatten(g))
        common = sum((cp & cg).values())
        tp += common
        fp += sum(cp.values()) - common
        fn += sum(cg.values()) - common
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"precision": prec, "recall": rec, "f1": f1}


def _tree(data: dict[str, Any], name: str = "<root>") -> zss.Node:
    """Donut-style tree: dict keys are nodes, leaves are `<key><value>` nodes, list-of-dicts
    become `<subtree>` children."""
    node = zss.Node(name)
    for key, value in sorted(data.items()):  # sorted: tree edit distance is order-sensitive
        if isinstance(value, dict):
            node.addkid(_tree(value, key))
        elif isinstance(value, list) and value and all(isinstance(x, dict) for x in value):
            kid = zss.Node(key)
            for x in value:
                kid.addkid(_tree(x, "<subtree>"))
            node.addkid(kid)
        else:
            kid = zss.Node(key)
            for x in sorted(_values(value)):
                kid.addkid(zss.Node(f"{key}{x}"))
            node.addkid(kid)
    return node


def _canon(tree: dict[str, Any]) -> dict[str, Any]:
    """Normalized tree: sections as dicts, menu as list of dicts, values canonical strings."""
    t = normalize_gt_parse(tree)
    out: dict[str, Any] = {}
    menu: list[dict[str, Any]] = []
    for it in t["menu"]:
        d: dict[str, Any] = {
            k: [_norm_value(k, x) for x in _values(v)] for k, v in it.items() if k != "sub"
        }
        subs = [
            {k: [_norm_value(k, x) for x in _values(v)] for k, v in s.items()}
            for s in it.get("sub", [])
        ]
        if subs:
            d["sub"] = subs
        menu.append(d)
    if menu:
        out["menu"] = menu
    for sec in ("void_menu", "sub_total", "total"):
        src = t[sec] if sec != "void_menu" else (t["void_menu"][0] if t["void_menu"] else {})
        if src:
            out[sec] = {k: [_norm_value(k, x) for x in _values(v)] for k, v in src.items()}
    return out


def _ted(a: zss.Node, b: zss.Node) -> float:
    return float(
        zss.simple_distance(
            a, b, zss.Node.get_children, zss.Node.get_label, lambda x, y: int(x != y)
        )
    )


def ted_accuracy(pred: dict[str, Any], gt: dict[str, Any]) -> float:
    """max(0, 1 - TED(pred, gt) / TED(empty, gt)) (Donut paper convention)."""
    g = _tree(_canon(gt))
    p = _tree(_canon(pred))
    denom = _ted(zss.Node("<root>"), g)
    return max(0.0, 1.0 - _ted(p, g) / denom) if denom else 1.0


def _item_key(it: dict[str, Any]) -> tuple[str, str, str]:
    def one(k: str) -> str:
        vals = [_norm_value(k, x) for x in _values(it.get(k))]
        return vals[-1] if vals else ""

    return (one("nm"), one("cnt"), one("price"))


def item_grouping_accuracy(preds: list[dict[str, Any]], gts: list[dict[str, Any]]) -> float:
    """Share of GT items (nm, cnt, price all equal) that appear among predicted items."""
    hit = total = 0
    for p, g in zip(preds, gts, strict=True):
        pk = Counter(_item_key(i) for i in normalize_gt_parse(p)["menu"])
        gk = Counter(_item_key(i) for i in normalize_gt_parse(g)["menu"])
        hit += sum((pk & gk).values())
        total += sum(gk.values())
    return hit / total if total else 0.0


MONEY_FIELDS = ("subtotal", "discount", "service", "tax", "total")


def money_wrong(pred: Any, gt: Any) -> bool:
    """True if any money field differs from ground truth by absolute value (None counts as 0),
    or if a total is present on one side only. Operates on `Receipt` objects."""
    if (pred.total is None) != (gt.total is None):
        return True
    return any(abs(getattr(pred, f) or 0) != abs(getattr(gt, f) or 0) for f in MONEY_FIELDS)


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion k/n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))
