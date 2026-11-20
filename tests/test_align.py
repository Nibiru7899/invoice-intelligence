from src.extraction.align import Word, align, containment, levenshtein, text_similar


def test_levenshtein_hand_computed() -> None:
    assert levenshtein("kitten", "sitting") == 3
    assert levenshtein("", "abc") == 3


def test_text_similar() -> None:
    assert text_similar("Rp8.000", "8.000", 0.6)  # merged: contains
    assert text_similar("T0TAL", "TOTAL", 0.6)  # one char off: 1 - 1/5 = 0.8
    assert not text_similar("abc", "xyz", 0.6)


def test_containment() -> None:
    assert containment((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert containment((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    # small box fully inside a big one => 1.0 (not IoU)
    assert containment((0, 0, 100, 100), (10, 10, 20, 20)) == 1.0


def test_merged_ocr_word_covers_two_gt_words_and_takes_best_label() -> None:
    gt = [
        Word("Rp", (0, 0, 10, 10), "menu.price"),
        Word("8.000", (10, 0, 50, 10), "menu.price"),
    ]
    ocr = [Word("Rp8.000", (0, 0, 50, 10))]
    a = align(ocr, gt)
    assert a.gt_matched == 2 and a.coverage == 1.0
    assert a.words[0].label == "menu.price"


def test_unmatched_gets_O_and_coverage_counts_missing() -> None:
    gt = [Word("TOTAL", (0, 0, 40, 10), "total.total_price"), Word("1.000", (50, 0, 90, 10), "x")]
    ocr = [Word("TOTAL", (0, 0, 40, 10)), Word("noise", (200, 200, 240, 210))]
    a = align(ocr, gt)
    assert [w.label for w in a.words] == ["total.total_price", "O"]
    assert a.coverage == 0.5
