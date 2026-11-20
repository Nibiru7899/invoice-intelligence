import pytest
from hypothesis import given
from hypothesis import strategies as st
from src.validation.money import Style, format_money, parse_count, parse_money

STYLES: list[Style] = ["plain", "comma", "dot", "comma_dec", "dot_dec", "rp_dot", "paren_neg"]


@pytest.mark.parametrize(
    ("raw", "want"),
    [
        ("8,000", 8000),
        ("8.000", 8000),
        ("Rp 8.000", 8000),
        ("8000", 8000),
        ("8,000.00", 8000),
        ("8.000,00", 8000),
        ("-1,500", -1500),
        ("(1.500)", -1500),
        ("1.234.567", 1234567),
        ("12,5", 13),  # one decimal digit: decimal mark, rounded half-up
        ("0", 0),
        ("IDR 25.000", 25000),
    ],
)
def test_known_strings(raw: str, want: int) -> None:
    assert parse_money(raw) == want


@pytest.mark.parametrize(
    ("raw", "want"), [("193.00", 19300), ("12.50", 1250), ("RM 1,234.50", 123450), ("7", 700)]
)
def test_minor_digits_two(raw: str, want: int) -> None:
    assert parse_money(raw, minor_digits=2) == want


@pytest.mark.parametrize(
    ("raw", "want"), [("39,200,00", 39200), ("45.545,45", 45545), ("1,234,567", 1234567)]
)
def test_cents_as_last_group(raw: str, want: int) -> None:
    assert parse_money(raw) == want


@pytest.mark.parametrize("raw", [None, "", "abc", "Rp"])
def test_no_number(raw: str | None) -> None:
    assert parse_money(raw) is None


@given(st.integers(min_value=-(10**9), max_value=10**9), st.sampled_from(STYLES))
def test_roundtrip(x: int, style: Style) -> None:
    assert parse_money(format_money(x, style)) == x


@pytest.mark.parametrize(
    ("raw", "want"),
    [("2", 2), ("2x", 2), ("x2", 2), ("2 PCS", 2), (None, None), ("pcs", None), ("0.5", None)],
)
def test_count(raw: str | None, want: int | None) -> None:
    assert parse_count(raw) == want
