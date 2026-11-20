"""B0: OCR + regex rules. Keyword + right-most number on the same visual row. No ML.

Deliberately dumb: it is the baseline the model must beat (CONTEXT 6.2).
"""

from __future__ import annotations

import re
import statistics

from src.extraction.schema import LineItem, Receipt
from src.ocr.base import OcrLine, OcrResult
from src.validation.money import parse_count, parse_money

_MONEY = re.compile(r"-?\(?\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?\)?|-?\(?\d{3,}\)?")
_SUBTOTAL = re.compile(r"(?i)sub\s*-?\s*total")
_TOTAL = re.compile(r"(?i)\b(grand\s*)?total\b")
_NOT_TOTAL = re.compile(r"(?i)\b(qty|item|items|pcs|menu|quantity)\b")
_TAX = re.compile(r"(?i)\b(ppn|pb\s?1|pajak|tax|vat)\b")
_SERVICE = re.compile(r"(?i)\b(service|svc|serv)\b")
_DISCOUNT = re.compile(r"(?i)\b(disc(?:ount)?|diskon|potongan)\b")
_CASH = re.compile(r"(?i)\b(cash|tunai)\b")
_CHANGE = re.compile(r"(?i)\b(change|kembali|kembalian)\b")
_QTY = re.compile(r"^\s*(\d{1,3})\s*[xX]?\s+(?=\D)")


def _center_y(line: OcrLine) -> float:
    return sum(p[1] for p in line.quad) / 4


def _height(line: OcrLine) -> float:
    ys = [p[1] for p in line.quad]
    return max(ys) - min(ys)


def _left_x(line: OcrLine) -> float:
    return min(p[0] for p in line.quad)


def group_rows(lines: list[OcrLine]) -> list[str]:
    """Merge OCR boxes that share a visual row; return one string per row, top to bottom."""
    if not lines:
        return []
    med_h = statistics.median(_height(line) for line in lines) or 1.0
    rows: list[list[OcrLine]] = []
    for ln in sorted(lines, key=_center_y):
        if rows and abs(_center_y(ln) - statistics.fmean(_center_y(r) for r in rows[-1])) < (
            0.6 * med_h
        ):
            rows[-1].append(ln)
        else:
            rows.append([ln])
    return [" ".join(x.text for x in sorted(r, key=_left_x)) for r in rows]


def last_money(text: str) -> int | None:
    found = _MONEY.findall(text)
    return parse_money(found[-1]) if found else None


def extract(res: OcrResult, doc_id: str) -> Receipt:
    rows = group_rows(res.lines)
    r = Receipt(doc_id=doc_id)
    first_key_row = len(rows)
    for i, row in enumerate(rows):
        val = last_money(row)
        if val is None:
            continue
        if _SUBTOTAL.search(row):
            r.subtotal = val
            first_key_row = min(first_key_row, i)
        elif _TOTAL.search(row) and not _NOT_TOTAL.search(row):
            r.total = val  # keep overwriting: the last TOTAL row wins
            first_key_row = min(first_key_row, i)
        elif _TAX.search(row):
            r.tax = val
            first_key_row = min(first_key_row, i)
        elif _SERVICE.search(row):
            r.service = val
            first_key_row = min(first_key_row, i)
        elif _DISCOUNT.search(row):
            r.discount = val
            first_key_row = min(first_key_row, i)
        elif _CHANGE.search(row):
            r.change = val
        elif _CASH.search(row):
            r.cash = val
    # items: rows above the first summary row that end with a price and have a name
    for row in rows[:first_key_row]:
        val = last_money(row)
        if val is None:
            continue
        name = _MONEY.sub("", row).strip(" .:x")
        if len(name) < 2:
            continue
        qty = _QTY.match(row)
        r.items.append(LineItem(nm=name, cnt=parse_count(qty.group(1)) if qty else None, price=val))
    return r
