import pytest
from eval.metrics import entity_f1, flatten, item_grouping_accuracy, ted_accuracy, wilson_ci

GT = {
    "menu": [
        {"nm": "Tea", "cnt": "2x", "price": "10.000"},
        {"nm": "Cake", "cnt": "1", "price": "15.000"},
    ],
    "total": {"total_price": "25.000"},
}


def test_flatten_normalizes_values() -> None:
    leaves = flatten(GT)
    assert ("menu.price", "10000") in leaves and ("menu.cnt", "2") in leaves
    assert ("menu.nm", "tea") in leaves and ("total.total_price", "25000") in leaves
    assert len(leaves) == 7


def test_entity_f1_hand_computed() -> None:
    # pred: one price wrong (15.000 -> 16.000), everything else right. GT has 7 leaves.
    pred = {
        "menu": [
            {"nm": "tea", "cnt": "2", "price": "10,000"},
            {"nm": "Cake", "cnt": "1", "price": "16.000"},
        ],
        "total": {"total_price": "25000"},
    }
    r = entity_f1([pred], [GT])
    assert r["precision"] == pytest.approx(6 / 7)
    assert r["recall"] == pytest.approx(6 / 7)
    assert r["f1"] == pytest.approx(6 / 7)


def test_entity_f1_perfect_and_empty() -> None:
    assert entity_f1([GT], [GT])["f1"] == 1.0
    assert entity_f1([{}], [GT])["f1"] == 0.0


def test_ted_perfect_is_one_and_empty_is_zero() -> None:
    assert ted_accuracy(GT, GT) == 1.0
    assert ted_accuracy({}, GT) == 0.0


def test_ted_ignores_key_order() -> None:
    reordered = {
        "total": {"total_price": "25.000"},
        "menu": [
            {"price": "10.000", "cnt": "2", "nm": "Tea"},
            {"price": "15.000", "cnt": "1", "nm": "Cake"},
        ],
    }
    assert ted_accuracy(reordered, GT) == 1.0


def test_ted_between_zero_and_one_for_one_wrong_leaf() -> None:
    pred = {
        "menu": [
            {"nm": "Tea", "cnt": "2", "price": "10.000"},
            {"nm": "Cake", "cnt": "1", "price": "16.000"},
        ],
        "total": {"total_price": "25.000"},
    }
    acc = ted_accuracy(pred, GT)
    # one leaf node relabelled: cost 1; building GT from scratch costs its node count
    assert 0.9 < acc < 1.0


def test_item_grouping_accuracy_catches_cross_wired_rows() -> None:
    swapped = {
        "menu": [
            {"nm": "Tea", "cnt": "2", "price": "15.000"},  # price swapped between rows
            {"nm": "Cake", "cnt": "1", "price": "10.000"},
        ]
    }
    assert item_grouping_accuracy([GT], [GT]) == 1.0
    assert item_grouping_accuracy([swapped], [GT]) == 0.0


def test_wilson_ci_known_values() -> None:
    lo, hi = wilson_ci(1, 43)
    assert 0.004 < lo < 0.006 and 0.12 < hi < 0.13  # 1/43 = 2.3%
    assert wilson_ci(0, 0) == (0.0, 1.0)
    lo0, hi0 = wilson_ci(0, 100)
    assert lo0 == 0.0 and 0.03 < hi0 < 0.04
