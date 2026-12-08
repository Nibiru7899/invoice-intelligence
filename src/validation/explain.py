"""Plain-language wording for every gate reason code (AGENTS section 6: every reason has human
text). Pure Python. Vocabulary is fixed across the product: a receipt is "held" until a person
approves it, "in the ledger" once posted.

Reason strings come from `run_gate`: `C3_MISMATCH(expected=52000,got=25000)`, `UNCHECKABLE`,
`MISSING_TOTAL`, `LOW_CONFIDENCE(total=0.62)`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_MISMATCH = re.compile(r"^(C[1-6])_MISMATCH\(expected=(-?\d+),got=(-?\d+)\)$")
_LOW_CONF = re.compile(r"^LOW_CONFIDENCE\((\w+)=([0-9.]+)\)$")

FIELD_LABEL = {
    "subtotal": "subtotal",
    "discount": "discount",
    "service": "service charge",
    "othersvc": "other service charge",
    "tax": "tax",
    "total": "total",
}


@dataclass(frozen=True)
class Explanation:
    code: str  # C1..C5, UNCHECKABLE, MISSING_TOTAL, LOW_CONFIDENCE
    headline: str  # what is wrong, with the numbers
    hint: str  # what to do about it
    fields: tuple[str, ...]  # receipt fields to highlight in the UI
    expected: int | None = None
    got: int | None = None

    @property
    def difference(self) -> int | None:
        return None if self.expected is None or self.got is None else self.got - self.expected


def rp(n: int) -> str:
    """Rupiah with thousands separators: 52000 -> 'Rp 52,000'; negatives keep the sign."""
    return f"-Rp {abs(n):,}" if n < 0 else f"Rp {n:,}"


_MISMATCH_COPY: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "C1": (
        "One line doesn't multiply out: quantity × unit price is {e}, but the line says {g}.",
        "Compare that line's quantity, unit price and price with the photo.",
        ("items",),
    ),
    "C2": (
        "The items add up to {e}, but the subtotal says {g}.",
        "Check each item price and the subtotal against the photo.",
        ("items", "subtotal"),
    ),
    "C3": (
        "Subtotal, tax and service (less any discount) come to {e}, but the total says {g}.",
        "Check the subtotal, tax, service and total against the photo.",
        ("subtotal", "tax", "service", "total"),
    ),
    "C4": (
        "The items, with tax and service, add up to {e}, but the total says {g}.",
        "Check the item prices and the total against the photo.",
        ("items", "total"),
    ),
    "C5": (
        "The payment doesn't match the total: cash less change (or the card amount) is {e}, "
        "but the total says {g}.",
        "Check the total and the cash, change or card amount against the photo. "
        "A part-paid receipt will always show this.",
        ("total", "payment"),
    ),
    "C6": (
        "The receipt total is {e}, but the claim says {g}.",
        "Ask the submitter about the difference, or pay the receipt total instead.",
        ("claimed",),
    ),
}


def explain(reason: str, theta: float | None = None) -> Explanation:
    """Human wording for one reason string. Unknown codes fall back to a safe generic line."""
    m = _MISMATCH.match(reason)
    if m:
        code, e, g = m.group(1), int(m.group(2)), int(m.group(3))
        headline, hint, fields = _MISMATCH_COPY[code]
        return Explanation(code, headline.format(e=rp(e), g=rp(g)), hint, fields, e, g)
    if reason == "UNCHECKABLE":
        return Explanation(
            "UNCHECKABLE",
            "There was nothing to add up against the total, so this receipt couldn't be checked.",
            "Read the receipt yourself and fill in any missing items or amounts.",
            ("items", "total"),
        )
    if reason == "MISSING_TOTAL":
        return Explanation(
            "MISSING_TOTAL",
            "No total was found on this receipt.",
            "Find the total on the photo and type it in.",
            ("total",),
        )
    if reason == "TRUNCATED":
        return Explanation(
            "TRUNCATED",
            "This receipt was too long to read in one go, so the bottom may be missing.",
            "Check the total and everything near the bottom of the receipt.",
            ("total",),
        )
    if reason == "UNREADABLE":
        return Explanation(
            "UNREADABLE",
            "This file couldn't be opened as a photo, so nothing was read from it.",
            "Ask the submitter for a clear JPG or PNG photo of the receipt.",
            ("total",),
        )
    if reason == "CLAIM_UNREADABLE":
        return Explanation(
            "CLAIM_UNREADABLE",
            "The claimed amount wasn't a whole number, "
            "so it couldn't be compared with the receipt.",
            "Type the claimed amount in rupiah, digits only.",
            ("claimed",),
        )
    lc = _LOW_CONF.match(reason)
    if lc:
        field, conf = lc.group(1), float(lc.group(2))
        label = FIELD_LABEL.get(field, field)
        if theta is not None:
            headline = (
                f"The reader was {conf:.1%} sure about the {label}, "
                f"below the {theta:.1%} needed to file it without a person."
            )
        else:
            headline = f"The reader wasn't sure about the {label} ({conf:.1%} sure)."
        return Explanation(
            "LOW_CONFIDENCE",
            headline,
            f"The figures may add up. Compare the {label} with the photo before approving.",
            (field,),
        )
    return Explanation(
        "UNKNOWN",
        "This receipt was held for a reason the app doesn't have words for yet.",
        "Check the whole receipt against the photo.",
        (),
    )


def explain_all(reasons: list[str], theta: float | None = None) -> list[Explanation]:
    return [explain(r, theta) for r in reasons]
