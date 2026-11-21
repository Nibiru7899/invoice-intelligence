from decimal import Decimal

from src.extraction.schema import CheckStatus, Decision, LineItem, Receipt
from src.validation.gate import (
    GateConfig,
    check_c1,
    check_c2,
    check_c3,
    check_c4,
    check_c5,
    run_gate,
    tolerance,
)

CFG = GateConfig()


def item(price: int, cnt: int | None = None, unit: int | None = None) -> LineItem:
    return LineItem(nm="x", price=price, cnt=cnt, unitprice=unit)


def test_tolerance_hand_computed() -> None:
    assert tolerance(100_000, CFG) == 500  # 0.5% of 100,000
    assert tolerance(100, CFG) == 1  # 0.5 -> floor of tol_abs=1 applies
    assert tolerance(None, CFG) == 1
    assert tolerance(10_001, CFG) == 51  # ceil(50.005)


def test_c1_line_arithmetic() -> None:
    ok = Receipt(doc_id="a", items=[item(10_000, 2, 5_000)])
    bad = Receipt(doc_id="b", items=[item(9_000, 2, 5_000)], total=9_000)
    assert check_c1(ok, CFG).status == CheckStatus.PASS
    assert check_c1(bad, CFG).status == CheckStatus.FAIL
    assert check_c1(Receipt(doc_id="c", items=[item(5)]), CFG).status == CheckStatus.NA


def test_c2_items_minus_void_equals_subtotal() -> None:
    # 10,000 + 20,000 - 5,000 (void) = 25,000
    r = Receipt(
        doc_id="a", items=[item(10_000), item(20_000)], void_items=[item(5_000)], subtotal=25_000
    )
    assert check_c2(r, CFG).status == CheckStatus.PASS
    r.subtotal = 30_000
    c = check_c2(r, CFG)
    assert c.status == CheckStatus.FAIL and (c.expected, c.got) == (25_000, 30_000)


def test_void_price_stored_negative_is_still_subtracted() -> None:
    # 10,000 + 12,000 - |-7,000| = 15,000
    r = Receipt(
        doc_id="a", items=[item(10_000), item(12_000)], void_items=[item(-7_000)], total=15_000
    )
    assert check_c4(r, CFG).status == CheckStatus.PASS


def test_c3_subtotal_to_total() -> None:
    # 50,000 - 5,000 + 2,500 + 4,750 = 52,250
    r = Receipt(
        doc_id="a", subtotal=50_000, discount=-5_000, service=2_500, tax=4_750, total=52_250
    )
    c = check_c3(r, CFG)
    assert c.status == CheckStatus.PASS and c.variant == "base"


def test_c3_tax_included_variant_is_logged() -> None:
    # tax 4,500 is already inside the prices: 50,000 + 2,500 = 52,500
    r = Receipt(doc_id="a", subtotal=50_000, service=2_500, tax=4_500, total=52_500)
    c = check_c3(r, CFG)
    assert c.status == CheckStatus.PASS and c.variant == "tax_included"


def test_c3_rounding_variant() -> None:
    # 4,500 + 500 = 5,000 but printed total is 5,030: tol = ceil(0.5% * 5,030) = 26 < 30,
    # yet within half a 100-rupiah step (50), so only the rounding variant passes.
    r = Receipt(doc_id="a", subtotal=4_500, tax=500, total=5_030)
    c = check_c3(r, CFG)
    assert c.status == CheckStatus.PASS and c.variant == "base+round100"


def test_c4_no_subtotal() -> None:
    r = Receipt(doc_id="a", items=[item(10_000), item(15_000)], tax=2_500, total=27_500)
    assert check_c4(r, CFG).status == CheckStatus.PASS
    assert check_c4(r.model_copy(update={"subtotal": 25_000}), CFG).status == CheckStatus.NA


def test_c4_price_is_unit_price_variant() -> None:
    # printed price is the unit price: 2 x 10,000 + 5,000 = 25,000
    r = Receipt(doc_id="a", items=[item(10_000, 2, 10_000), item(5_000)], total=25_000)
    c = check_c4(r, CFG)
    assert c.status == CheckStatus.PASS and c.variant is not None
    assert c.variant.startswith("cnt*unitprice")


def test_c5_payment() -> None:
    r = Receipt(doc_id="a", total=27_500, cash=30_000, change=2_500)
    assert check_c5(r, CFG).status == CheckStatus.PASS
    r2 = Receipt(doc_id="b", total=27_500, cash=30_000, change=1_000)
    assert check_c5(r2, CFG).status == CheckStatus.FAIL
    assert check_c5(Receipt(doc_id="c", total=1), CFG).status == CheckStatus.NA


def test_route_auto_approved() -> None:
    r = Receipt(doc_id="a", items=[item(25_000)], subtotal=25_000, tax=2_500, total=27_500)
    g = run_gate(r, CFG)
    assert g.decision == Decision.AUTO_APPROVED and g.reasons == []


def test_route_mismatch_reason_is_machine_readable() -> None:
    r = Receipt(doc_id="a", items=[item(52_000)], total=25_000)
    g = run_gate(r, CFG)
    assert g.decision == Decision.NEEDS_REVIEW
    assert "C4_MISMATCH(expected=52000,got=25000)" in g.reasons


def test_uncheckable_never_auto_approves() -> None:
    # only a total, nothing to verify it against
    g = run_gate(Receipt(doc_id="a", total=10_000), CFG)
    assert g.decision == Decision.NEEDS_REVIEW and g.reasons == ["UNCHECKABLE"]


def test_missing_total_goes_to_review_even_if_c2_passes() -> None:
    r = Receipt(doc_id="a", items=[item(10_000)], subtotal=10_000)
    g = run_gate(r, CFG)
    assert g.decision == Decision.NEEDS_REVIEW and "MISSING_TOTAL" in g.reasons


def test_low_confidence_routes_to_review() -> None:
    cfg = GateConfig(theta=0.9, tol_rel=Decimal("0.005"))
    r = Receipt(doc_id="a", items=[item(10_000)], total=10_000, confidences={"total": 0.5})
    g = run_gate(r, cfg)
    assert g.decision == Decision.NEEDS_REVIEW and "LOW_CONFIDENCE(total=0.500)" in g.reasons


# --- C6: claimed amount vs receipt total (expense claims) -------------------------------------


def _claim_receipt(claimed: int | None) -> Receipt:
    return Receipt(
        doc_id="c6",
        items=[LineItem(nm="tea", cnt=1, price=20000), LineItem(nm="rice", cnt=1, price=32000)],
        total=52000,
        claimed=claimed,
    )


def test_c6_na_without_claim() -> None:
    from src.validation.gate import check_c6

    assert check_c6(_claim_receipt(None), GateConfig()).status == CheckStatus.NA


def test_c6_pass_when_claim_matches_total() -> None:
    g = run_gate(_claim_receipt(52000), GateConfig())
    assert g.decision == Decision.AUTO_APPROVED
    assert [c.status for c in g.checks if c.name == "C6"] == [CheckStatus.PASS]


def test_c6_padded_claim_is_held_with_numbers() -> None:
    g = run_gate(_claim_receipt(57000), GateConfig())
    assert g.decision == Decision.NEEDS_REVIEW
    assert "C6_MISMATCH(expected=52000,got=57000)" in g.reasons
