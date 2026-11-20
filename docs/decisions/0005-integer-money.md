# 0005. Integer minor units + Decimal; no floats for money

**Status:** accepted, Session 1.

**Decision.** Money is an `int` of minor units (1 rupiah for CORD; `minor_digits=2` for SROIE's
cents). Strings are parsed with `Decimal` only (`src/validation/money.py`). Rounding is half-up and
only happens when a decimal part exists.

**Parsing rules** (tested, including a `parse(format(x, style)) == x` property test):
- Both `,` and `.` present: the last one is the decimal mark.
- One separator repeated: thousands, unless the last group is 1-2 digits (`39,200,00` is 39,200:
  CORD has such typos).
- One separator once: exactly 3 digits after it means thousands (the IDR norm), otherwise decimal.
- Fractional quantities (`0.5`) give no count, not 0, so C1 is skipped rather than failing.

**Why.** Binary floats corrupt sums; `8.000` must never become `8.0`. The gate compares exact
integers within an explicit tolerance.
