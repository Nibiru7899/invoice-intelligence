"""BIO label scheme over the 29 CORD `valid_line` categories (found in train, Session 2)."""

from __future__ import annotations

CATEGORIES: tuple[str, ...] = (
    "menu.nm",
    "menu.num",
    "menu.unitprice",
    "menu.cnt",
    "menu.discountprice",
    "menu.price",
    "menu.itemsubtotal",
    "menu.vatyn",
    "menu.etc",
    "menu.sub.nm",
    "menu.sub.unitprice",
    "menu.sub.cnt",
    "menu.sub.price",
    "void_menu.nm",
    "void_menu.price",
    "sub_total.subtotal_price",
    "sub_total.discount_price",
    "sub_total.service_price",
    "sub_total.othersvc_price",
    "sub_total.tax_price",
    "sub_total.etc",
    "total.total_price",
    "total.total_etc",
    "total.cashprice",
    "total.changeprice",
    "total.creditcardprice",
    "total.emoneyprice",
    "total.menutype_cnt",
    "total.menuqty_cnt",
)

LABELS: tuple[str, ...] = ("O", *(f"{p}-{c}" for c in CATEGORIES for p in ("B", "I")))
LABEL2ID: dict[str, int] = {label: i for i, label in enumerate(LABELS)}
ID2LABEL: dict[int, str] = dict(enumerate(LABELS))


def category(tag: str) -> str | None:
    """'B-menu.nm' -> 'menu.nm'; 'O' -> None."""
    return None if tag == "O" else tag[2:]


def repair_bio(tags: list[str]) -> list[str]:
    """An I-x that does not continue an x span becomes B-x (keeps spans well formed)."""
    out: list[str] = []
    prev: str | None = None
    for t in tags:
        c = category(t)
        if c is not None and t.startswith("I-") and prev != c:
            t = f"B-{c}"
        out.append(t)
        prev = c
    return out
