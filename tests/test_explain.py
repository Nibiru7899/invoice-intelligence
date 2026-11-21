from src.validation.explain import explain, explain_all, rp


def test_rp_formats_thousands_and_sign() -> None:
    assert rp(52000) == "Rp 52,000"
    assert rp(0) == "Rp 0"
    assert rp(1234567) == "Rp 1,234,567"
    assert rp(-1500) == "-Rp 1,500"


def test_mismatch_is_plain_words_with_numbers() -> None:
    e = explain("C4_MISMATCH(expected=52000,got=25000)")
    assert e.code == "C4"
    assert (
        e.headline
        == "The items, with tax and service, add up to Rp 52,000, but the total says Rp 25,000."
    )
    assert e.difference == -27000 and "items" in e.fields and "total" in e.fields


def test_every_check_code_has_copy() -> None:
    for c in ("C1", "C2", "C3", "C4", "C5", "C6"):
        e = explain(f"{c}_MISMATCH(expected=10,got=20)")
        assert e.code == c and "Rp 10" in e.headline and "Rp 20" in e.headline and e.hint


def test_uncheckable_missing_total_and_low_confidence() -> None:
    assert explain("UNCHECKABLE").code == "UNCHECKABLE"
    assert explain("MISSING_TOTAL").fields == ("total",)
    lc = explain("LOW_CONFIDENCE(total=0.62)")
    assert lc.headline == "The reader wasn't sure about the total (62.0% sure)."
    assert lc.fields == ("total",)
    assert "service charge" in explain("LOW_CONFIDENCE(service=0.5)").headline


def test_low_confidence_names_the_threshold_when_known() -> None:
    e = explain("LOW_CONFIDENCE(total=0.991)", theta=0.995)
    assert e.headline == (
        "The reader was 99.1% sure about the total, below the 99.5% needed to file it "
        "without a person."
    )


def test_unknown_code_falls_back_safely() -> None:
    e = explain("SOMETHING_NEW")
    assert e.code == "UNKNOWN" and e.hint


def test_explain_all_keeps_order() -> None:
    out = explain_all(["MISSING_TOTAL", "UNCHECKABLE"])
    assert [x.code for x in out] == ["MISSING_TOTAL", "UNCHECKABLE"]
