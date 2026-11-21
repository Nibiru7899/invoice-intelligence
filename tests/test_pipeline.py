"""finalize(): prediction -> receipt -> gate, including the never-silently-truncate guard."""

from typing import Any

from src.extraction.schema import Decision
from src.pipeline import finalize
from src.validation.gate import GateConfig


def pred(truncated: bool = False) -> dict[str, Any]:
    return {
        "words": ["Tea", "10.000", "Cake", "15.000", "27.500"],
        "tags": ["B-menu.nm", "B-menu.price", "B-menu.nm", "B-menu.price", "B-total.total_price"],
        "confs": [0.99, 0.99, 0.99, 0.99, 0.99],
        "boxes": [
            [0, 0, 50, 20],
            [600, 0, 700, 20],
            [0, 40, 50, 60],
            [600, 40, 700, 60],
            [600, 80, 700, 100],
        ],
        "truncated": truncated,
    }


def test_clean_prediction_that_adds_up_is_auto_approved() -> None:
    p = pred()
    p["words"][4] = "25.000"  # 10,000 + 15,000
    out = finalize("d", p, GateConfig(), "t")
    assert out.gate.decision == Decision.AUTO_APPROVED
    assert out.receipt.total == 25_000 and out.model_version == "t"


def test_mismatch_is_held_with_reason() -> None:
    out = finalize("d", pred(), GateConfig())  # total 27,500 but items sum to 25,000
    assert out.gate.decision == Decision.NEEDS_REVIEW
    assert any(r.startswith("C4_MISMATCH") for r in out.gate.reasons)


def test_truncated_read_is_never_auto_approved_even_if_it_adds_up() -> None:
    p = pred(truncated=True)
    p["words"][4] = "25.000"
    out = finalize("d", p, GateConfig())
    assert out.gate.decision == Decision.NEEDS_REVIEW and "TRUNCATED" in out.gate.reasons


def test_low_confidence_total_is_held_when_theta_is_set() -> None:
    p = pred()
    p["words"][4] = "25.000"
    p["confs"][4] = 0.6
    out = finalize("d", p, GateConfig(theta=0.9))
    assert out.gate.decision == Decision.NEEDS_REVIEW
    assert "LOW_CONFIDENCE(total=0.600)" in out.gate.reasons


def test_empty_read_is_held_not_crashed() -> None:
    empty = {"words": [], "tags": [], "confs": [], "boxes": [], "truncated": False}
    out = finalize("d", empty, GateConfig())
    assert out.gate.decision == Decision.NEEDS_REVIEW and "MISSING_TOTAL" in out.gate.reasons
