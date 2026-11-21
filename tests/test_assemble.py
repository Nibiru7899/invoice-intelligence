from src.extraction.assemble import assemble, entities
from src.extraction.labels import repair_bio


def box(y: int, x: int = 0) -> list[int]:
    return [x, y, x + 50, y + 20]


def test_repair_bio_turns_orphan_I_into_B() -> None:
    assert repair_bio(["O", "I-menu.nm", "I-menu.nm", "B-menu.price"]) == [
        "O",
        "B-menu.nm",
        "I-menu.nm",
        "B-menu.price",
    ]


def test_entities_merge_words_of_a_span() -> None:
    ents = entities(
        ["Es", "Teh", "5.000"],
        ["B-menu.nm", "I-menu.nm", "B-menu.price"],
        [0.9, 0.7, 0.8],
        [box(0), box(0, 60), box(0, 120)],
    )
    assert [(e.cat, e.text) for e in ents] == [("menu.nm", "Es Teh"), ("menu.price", "5.000")]
    assert abs(ents[0].conf - 0.8) < 1e-9


def test_two_rows_become_two_items_and_totals_parse() -> None:
    words = ["Tea", "10.000", "Cake", "15.000", "TOTAL", "25.000"]
    tags = ["B-menu.nm", "B-menu.price", "B-menu.nm", "B-menu.price", "O", "B-total.total_price"]
    confs = [0.9, 0.9, 0.9, 0.9, 1.0, 0.6]
    boxes = [box(0), box(0, 100), box(40), box(40, 100), box(80), box(80, 100)]
    tree, r = assemble("d", words, tags, confs, boxes)
    assert [i.price for i in r.items] == [10_000, 15_000]
    assert [i.nm for i in r.items] == ["Tea", "Cake"]
    assert r.total == 25_000 and r.confidences["total"] == 0.6
    assert tree["total"] == {"total_price": "25.000"}


def test_wrapped_name_continues_the_same_item() -> None:
    words = ["Nasi", "Goreng", "20.000"]
    tags = ["B-menu.nm", "B-menu.nm", "B-menu.price"]  # name on 2 lines, price on the 2nd
    boxes = [box(0), box(22), box(22, 100)]
    _, r = assemble("d", words, tags, [0.9] * 3, boxes)
    assert len(r.items) == 1 and r.items[0].nm == "Nasi Goreng" and r.items[0].price == 20_000


def test_sub_items_attach_to_previous_item() -> None:
    words = ["Coffee", "20.000", "Extra shot", "5.000"]
    tags = ["B-menu.nm", "B-menu.price", "B-menu.sub.nm", "B-menu.sub.price"]
    boxes = [box(0), box(0, 100), box(30), box(30, 100)]
    _, r = assemble("d", words, tags, [0.9] * 4, boxes)
    assert len(r.items) == 1 and len(r.items[0].subs) == 1
    assert r.items[0].subs[0].price == 5_000
