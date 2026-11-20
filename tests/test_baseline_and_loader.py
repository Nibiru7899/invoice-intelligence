from src.data.loader import as_list, normalize_gt_parse, scalar, to_receipt
from src.extraction.rules_baseline import extract, group_rows, last_money
from src.ocr.base import OcrLine, OcrResult


def line(text: str, x: float, y: float, w: float = 80, h: float = 20) -> OcrLine:
    quad = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
    return OcrLine(text=text, quad=quad, conf=0.9)


def test_as_list_handles_dict_list_none() -> None:
    assert as_list(None) == []
    assert as_list({"a": 1}) == [{"a": 1}]
    assert as_list([{"a": 1}, {"a": 2}]) == [{"a": 1}, {"a": 2}]


def test_scalar_takes_last_value_of_a_list() -> None:
    assert scalar(["55,834", "55,800"]) == "55,800"
    assert scalar("1,000") == "1,000"
    assert scalar([]) is None


def test_normalize_single_item_menu_and_sub() -> None:
    gt = {"menu": {"nm": "A", "price": "5,000", "sub": {"nm": "x", "price": "1,000"}}}
    n = normalize_gt_parse(gt)
    assert n["menu"][0]["sub"] == [{"nm": "x", "price": "1,000"}]
    assert n["void_menu"] == [] and n["total"] == {}


def test_to_receipt_hand_example() -> None:
    gt = {
        "menu": [
            {"nm": "Tea", "cnt": "2x", "unitprice": "5.000", "price": "10.000"},
            {"nm": "Cake", "cnt": "1", "price": "15.000"},
        ],
        "sub_total": {"subtotal_price": "25.000", "tax_price": "2.500"},
        "total": {"total_price": "27.500", "cashprice": "30.000", "changeprice": "2.500"},
    }
    r = to_receipt("d", gt)
    assert [i.price for i in r.items] == [10_000, 15_000]
    assert r.items[0].cnt == 2 and r.items[0].unitprice == 5_000
    assert (r.subtotal, r.tax, r.total, r.cash, r.change) == (25_000, 2_500, 27_500, 30_000, 2_500)


def test_group_rows_merges_same_y_and_orders_by_x() -> None:
    rows = group_rows([line("27.500", 300, 102), line("TOTAL", 10, 100), line("Tea", 10, 40)])
    assert rows == ["Tea", "TOTAL 27.500"]


def test_last_money() -> None:
    assert last_money("TOTAL Rp 27.500") == 27_500
    assert last_money("no digits") is None


def test_b0_extracts_total_and_items() -> None:
    res = OcrResult(
        sha256="x",
        engine="t",
        variant="v",
        width=400,
        height=400,
        lines=[
            line("Tea", 10, 40),
            line("10.000", 300, 41),
            line("Cake", 10, 70),
            line("15.000", 300, 71),
            line("SUBTOTAL", 10, 100),
            line("25.000", 300, 101),
            line("PPN", 10, 130),
            line("2.500", 300, 131),
            line("TOTAL", 10, 160),
            line("27.500", 300, 161),
        ],
    )
    r = extract(res, "d")
    assert (r.subtotal, r.tax, r.total) == (25_000, 2_500, 27_500)
    assert [i.price for i in r.items] == [10_000, 15_000]
