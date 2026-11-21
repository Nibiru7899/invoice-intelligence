"""Accounting gate C1-C6 + routing (CONTEXT 4.2). Pure Python: no ML imports (AGENTS 4).

Checks consistency, not truth. Never auto-approves what it could not verify.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

from src.extraction.schema import (
    CheckResult,
    CheckStatus,
    Decision,
    GateResult,
    LineItem,
    Receipt,
)


@dataclass(frozen=True)
class GateConfig:
    tol_abs: int = 1
    tol_rel: Decimal = Decimal("0.005")
    rounding_steps: tuple[int, ...] = (100,)
    theta: float = 0.0

    @classmethod
    def from_dict(cls, d: dict[str, object]) -> GateConfig:
        steps = d.get("rounding_steps", (100,))
        assert isinstance(steps, Sequence)
        return cls(
            tol_abs=int(str(d.get("tol_abs", 1))),
            tol_rel=Decimal(str(d.get("tol_rel", "0.005"))),
            rounding_steps=tuple(int(s) for s in steps),
            theta=float(str(d.get("theta", 0.0))),
        )


def tolerance(total: int | None, cfg: GateConfig) -> int:
    """tol = max(tol_abs, ceil(tol_rel * |total|)), integer arithmetic."""
    rel = int((cfg.tol_rel * abs(total or 0)).to_integral_value(rounding=ROUND_CEILING))
    return max(cfg.tol_abs, rel)


def _match(
    candidates: Sequence[tuple[str, int]], got: int, tol: int, cfg: GateConfig
) -> tuple[str, int] | None:
    """First (variant, expected) within tol of `got`, then within a rounding step."""
    for name, exp in candidates:
        if abs(exp - got) <= tol:
            return name, exp
    for step in cfg.rounding_steps:
        for name, exp in candidates:
            if abs(exp - got) <= step // 2:
                return f"{name}+round{step}", exp
    return None


def _unit_total(it: LineItem) -> int | None:
    if it.cnt is not None and it.unitprice is not None:
        return it.cnt * it.unitprice
    return it.price


def _price_sum(items: Sequence[LineItem], *, with_subs: bool = False) -> int:
    total = 0
    for it in items:
        total += it.price or 0
        if with_subs:
            total += sum(s.price or 0 for s in it.subs)
    return total


def item_sum_variants(r: Receipt) -> list[tuple[str, int]]:
    """Alternative readings of 'sum of items' (price may be unit price, discounts, sub-items)."""
    # void prices may be stored negative in CORD: subtract their magnitude either way
    void = sum(abs(it.price or 0) for it in r.void_items)
    out: list[tuple[str, int]] = [("items", _price_sum(r.items) - void)]
    if any(it.subs for it in r.items):
        out.append(("items+subs", _price_sum(r.items, with_subs=True) - void))
    if any(it.discountprice for it in r.items):
        disc = sum(abs(it.discountprice or 0) for it in r.items)
        out.append(("items-itemdisc", _price_sum(r.items) - disc - void))
    if any(it.cnt is not None and it.unitprice is not None for it in r.items):
        unit = sum(_unit_total(it) or 0 for it in r.items)
        out.append(("cnt*unitprice", unit - void))
    return out


def _chain_variants(base: int, r: Receipt) -> list[tuple[str, int]]:
    """subtotal/items -> total under the CONTEXT 5.4 formula variants."""
    d = abs(r.discount or 0)
    sv, osv, tx = r.service or 0, r.othersvc or 0, r.tax or 0
    cands = [
        ("base", base - d + sv + osv + tx),
        ("tax_included", base - d + sv + osv),
        ("discount_in_base", base + sv + osv + tx),
        ("tax_incl+disc_in_base", base + sv + osv),
    ]
    seen: set[int] = set()
    uniq: list[tuple[str, int]] = []
    for n, v in cands:
        if v not in seen:
            seen.add(v)
            uniq.append((n, v))
    return uniq


def check_c1(r: Receipt, cfg: GateConfig) -> CheckResult:
    tol = tolerance(r.total, cfg)
    applicable = [
        it
        for it in r.items
        if it.cnt is not None and it.unitprice is not None and it.price is not None
    ]
    if not applicable:
        return CheckResult(name="C1", status=CheckStatus.NA)
    for it in applicable:
        assert it.cnt is not None and it.unitprice is not None and it.price is not None
        if abs(it.cnt * it.unitprice - it.price) > tol:
            return CheckResult(
                name="C1",
                status=CheckStatus.FAIL,
                expected=it.cnt * it.unitprice,
                got=it.price,
            )
    return CheckResult(name="C1", status=CheckStatus.PASS)


def check_c2(r: Receipt, cfg: GateConfig) -> CheckResult:
    if r.subtotal is None or not r.items:
        return CheckResult(name="C2", status=CheckStatus.NA)
    cands = item_sum_variants(r)
    tol = tolerance(r.total or r.subtotal, cfg)
    # What the item sum may legitimately equal (variants, logged): the subtotal itself; the
    # subtotal plus tax (prices printed tax-inclusive); the subtotal plus a subtotal-level
    # discount (subtotal printed after discount).
    targets: list[tuple[str, int]] = [("subtotal", r.subtotal)]
    if r.tax:
        targets.append(("subtotal+tax", r.subtotal + r.tax))
    if r.discount:
        targets.append(("subtotal+discount", r.subtotal + abs(r.discount)))
    for tname, target in targets:
        hit = _match(cands, target, tol, cfg)
        if hit:
            variant = hit[0] if tname == "subtotal" else f"{hit[0]}=={tname}"
            return CheckResult(
                name="C2", status=CheckStatus.PASS, variant=variant, expected=hit[1], got=target
            )
    return CheckResult(name="C2", status=CheckStatus.FAIL, expected=cands[0][1], got=r.subtotal)


def check_c3(r: Receipt, cfg: GateConfig) -> CheckResult:
    if r.subtotal is None or r.total is None:
        return CheckResult(name="C3", status=CheckStatus.NA)
    cands = _chain_variants(r.subtotal, r)
    hit = _match(cands, r.total, tolerance(r.total, cfg), cfg)
    if hit:
        return CheckResult(
            name="C3", status=CheckStatus.PASS, variant=hit[0], expected=hit[1], got=r.total
        )
    return CheckResult(name="C3", status=CheckStatus.FAIL, expected=cands[0][1], got=r.total)


def check_c4(r: Receipt, cfg: GateConfig) -> CheckResult:
    if r.subtotal is not None or r.total is None or not r.items:
        return CheckResult(name="C4", status=CheckStatus.NA)
    cands: list[tuple[str, int]] = []
    for iname, isum in item_sum_variants(r):
        cands.extend((f"{iname}/{vn}", v) for vn, v in _chain_variants(isum, r))
    hit = _match(cands, r.total, tolerance(r.total, cfg), cfg)
    if hit:
        return CheckResult(
            name="C4", status=CheckStatus.PASS, variant=hit[0], expected=hit[1], got=r.total
        )
    return CheckResult(name="C4", status=CheckStatus.FAIL, expected=cands[0][1], got=r.total)


def check_c5(r: Receipt, cfg: GateConfig) -> CheckResult:
    if r.total is None:
        return CheckResult(name="C5", status=CheckStatus.NA)
    tol = tolerance(r.total, cfg)
    cands: list[tuple[str, int]] = []
    if r.cash is not None:
        # change is stored with either sign in CORD: use its magnitude
        cands.append(("cash-change", r.cash - abs(r.change or 0)))
    if r.card is not None:
        cands.append(("card", r.card))
    if r.emoney is not None:
        cands.append(("emoney", r.emoney))
    if not cands:
        return CheckResult(name="C5", status=CheckStatus.NA)
    hit = _match(cands, r.total, tol, cfg)
    if hit:
        return CheckResult(
            name="C5", status=CheckStatus.PASS, variant=hit[0], expected=hit[1], got=r.total
        )
    return CheckResult(name="C5", status=CheckStatus.FAIL, expected=cands[0][1], got=r.total)


def check_c6(r: Receipt, cfg: GateConfig) -> CheckResult:
    """Claimed amount vs receipt total (expense claims). N/A when no claim was made."""
    if r.claimed is None or r.total is None:
        return CheckResult(name="C6", status=CheckStatus.NA)
    if abs(r.claimed - r.total) <= tolerance(r.total, cfg):
        return CheckResult(name="C6", status=CheckStatus.PASS, expected=r.total, got=r.claimed)
    return CheckResult(name="C6", status=CheckStatus.FAIL, expected=r.total, got=r.claimed)


MONEY_FIELDS = ("subtotal", "discount", "service", "othersvc", "tax", "total")


def run_gate(r: Receipt, cfg: GateConfig) -> GateResult:
    """All checks plus routing. AUTO_APPROVED needs: total present, no failed check,
    at least one of C3/C4 passing (they tie the TOTAL to the items), confidence >= theta."""
    checks = [
        check_c1(r, cfg),
        check_c2(r, cfg),
        check_c3(r, cfg),
        check_c4(r, cfg),
        check_c5(r, cfg),
        check_c6(r, cfg),
    ]
    reasons: list[str] = []
    for c in checks:
        if c.status == CheckStatus.FAIL:
            reasons.append(f"{c.name}_MISMATCH(expected={c.expected},got={c.got})")
    if r.total is None:
        reasons.append("MISSING_TOTAL")
    verified = any(c.name in ("C3", "C4") and c.status == CheckStatus.PASS for c in checks)
    if not reasons and not verified:
        reasons.append("UNCHECKABLE")
    for f in MONEY_FIELDS:
        conf = r.confidences.get(f)
        if conf is not None and getattr(r, f) is not None and conf < cfg.theta:
            reasons.append(f"LOW_CONFIDENCE({f}={conf:.3f})")
    decision = Decision.NEEDS_REVIEW if reasons else Decision.AUTO_APPROVED
    return GateResult(decision=decision, checks=checks, reasons=reasons)
