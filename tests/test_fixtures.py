"""The 5 committed fixtures (ground-truth parses, no images) through loader + gate."""

import json
from pathlib import Path

import pytest
from src.data.loader import normalize_gt_parse, to_receipt
from src.extraction.schema import Decision
from src.validation.gate import GateConfig, run_gate

FIX = Path(__file__).parent / "fixtures"
KINDS = ["simple", "tax_service", "void_menu", "single_item_dict", "no_subtotal"]


def _load(kind: str) -> dict:  # type: ignore[type-arg]
    return json.loads((FIX / f"{kind}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("kind", KINDS)
def test_fixture_is_auto_approved_by_gate(kind: str) -> None:
    fx = _load(kind)
    g = run_gate(to_receipt(fx["id"], fx["gt_parse"]), GateConfig())
    assert g.decision == Decision.AUTO_APPROVED, g.reasons


def test_single_item_menu_dict_is_normalized_to_list() -> None:
    fx = _load("single_item_dict")
    assert isinstance(fx["gt_parse"]["menu"], dict)
    assert len(normalize_gt_parse(fx["gt_parse"])["menu"]) == 1


def test_void_item_is_parsed_and_not_summed() -> None:
    r = to_receipt("v", _load("void_menu")["gt_parse"])
    assert len(r.void_items) == 1
