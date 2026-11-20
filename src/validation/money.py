"""Money normalizer: raw string -> integer minor units (1 rupiah). Pure Python, never float.

Rules (CONTEXT 4.1):
- both ',' and '.' present: the LAST one is the decimal mark, the other is thousands.
- one separator kind, appearing several times: thousands (``1.234.567``).
- one separator, once: exactly 3 digits after it => thousands (IDR norm), else decimal.
- Decimals are rounded half-up to the minor unit (1 rupiah).
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

Style = Literal["plain", "comma", "dot", "comma_dec", "dot_dec", "rp_dot", "paren_neg"]

_CURRENCY = re.compile(r"(?i)\b(?:rp|idr|usd|rm|myr)\b\.?|[$€£¥]")
_NUM = re.compile(r"[\d.,]*\d")


def parse_money(raw: str | None, minor_digits: int = 0) -> int | None:
    """Parse a money string to integer minor units, or None if it holds no number.

    minor_digits=0 for IDR (1 rupiah); 2 for currencies with cents (SROIE: RM 193.00 -> 19300).
    """
    if raw is None:
        return None
    s = _CURRENCY.sub(" ", str(raw)).strip()
    negative = s.startswith("-") or s.startswith("−") or (s.startswith("(") and s.endswith(")"))
    m = _NUM.search(s)
    if m is None:
        return None
    if not negative and m.start() > 0 and s[m.start() - 1] in "-−":
        negative = True
    body = m.group(0).strip(".,")
    value = _to_decimal(body)
    q = int((value * 10**minor_digits).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return -q if negative else q


def _to_decimal(body: str) -> Decimal:
    commas, dots = body.count(","), body.count(".")
    if commas and dots:
        dec_mark = "," if body.rfind(",") > body.rfind(".") else "."
        thou = "." if dec_mark == "," else ","
        return Decimal(body.replace(thou, "").replace(dec_mark, "."))
    if commas == 0 and dots == 0:
        return Decimal(body)
    sep = "," if commas else "."
    parts = body.split(sep)
    if len(parts) > 2:  # repeated => thousands, unless the last group is cents ("39,200,00")
        if len(parts[-1]) != 3 and all(len(p) == 3 for p in parts[1:-1]):
            return Decimal("".join(parts[:-1]) + "." + parts[-1])
        return Decimal("".join(parts))
    after = parts[1]
    if len(after) == 3 and parts[0] != "0":
        return Decimal(parts[0] + after)
    return Decimal(parts[0] + "." + after)


def format_money(value: int, style: Style = "plain") -> str:
    """Render an int in a receipt style. Used for round-trip property tests."""
    neg = value < 0
    n = abs(value)
    grouped_c = f"{n:,}"
    grouped_d = grouped_c.replace(",", ".")
    out = {
        "plain": str(n),
        "comma": grouped_c,
        "dot": grouped_d,
        "comma_dec": f"{grouped_c}.00",
        "dot_dec": f"{grouped_d},00",
        "rp_dot": f"Rp {grouped_d}",
        "paren_neg": grouped_d,
    }[style]
    if neg:
        return f"({out})" if style == "paren_neg" else f"-{out}"
    return out


_COUNT = re.compile(r"\d+")
_FRACTION = re.compile(r"\d[.,]\d")


def parse_count(raw: str | None) -> int | None:
    """Quantity strings: ``2``, ``2x``, ``x2``, ``2 PCS`` -> 2. None if no digits or fractional
    (weights like ``0.5`` are not unit counts: returning 0 would fail C1 spuriously)."""
    if raw is None:
        return None
    if _FRACTION.search(str(raw)):
        return None
    m = _COUNT.search(str(raw))
    return int(m.group(0)) if m else None
