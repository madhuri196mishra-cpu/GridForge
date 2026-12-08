from __future__ import annotations

from dataclasses import dataclass

from ui.equipment.symbol.symbol_base import SymbolBase
from ui.sld.selection_transform import prepare_selected_symbol_transforms


@dataclass
class _Node:
    node_id: str
    x: float
    y: float
    presentation: object | None


class _RawSymbol:
    def __init__(self, *, scale=1.0, rotation=0.0):
        self.scale = scale
        self.rotation = rotation

    def to_dict(self):
        return {
            "symbol_id": "raw-symbol",
            "definition_id": "bus",
            "scale": self.scale,
            "rotation": self.rotation,
            "properties": {"mirror_x": False, "mirror_y": False},
        }


def _symbol(*, rotation=0.0, properties=None):
    return SymbolBase("symbol", "bus", rotation=rotation, properties=properties)


def _prepare(selected_ids, nodes, *, mirror="horizontal"):
    return prepare_selected_symbol_transforms(
        selected_ids,
        lambda selected_id: nodes.get(selected_id),
        mirror=mirror,
    )


def test_multi_selection_preflight_builds_complete_mirror_payload_without_mutating_sources():
    first = _Node("node-a", 10.0, 20.0, _symbol(properties={"mirror_x": False}))
    second = _Node("node-b", 30.0, 40.0, _symbol(rotation=90.0, properties={"mirror_x": True}))
    result = _prepare(("equipment-a", "equipment-b"), {
        "equipment-a": first,
        "equipment-b": second,
    })

    assert result is not None
    assert [item["node_id"] for item in result] == ["node-a", "node-b"]
    assert [item["x"] for item in result] == [10.0, 30.0]
    assert result[0]["presentation"]["properties"]["mirror_x"] is True
    assert result[1]["presentation"]["properties"]["mirror_x"] is False
    assert first.presentation.properties["mirror_x"] is False
    assert second.presentation.properties["mirror_x"] is True


def test_mixed_supported_and_unresolved_selection_rejects_the_entire_payload():
    first = _Node("node-a", 10.0, 20.0, _symbol(properties={"mirror_x": False}))
    result = _prepare(("equipment-a", "stale-connection"), {"equipment-a": first})

    assert result is None


def test_missing_or_unsupported_presentation_rejects_the_entire_payload():
    missing = _Node("node-a", 10.0, 20.0, None)
    unsupported = _Node("node-b", 30.0, 40.0, object())

    assert _prepare(("missing",), {"missing": missing}) is None
    assert _prepare(("unsupported",), {"unsupported": unsupported}) is None


def test_invalid_position_or_symbol_transform_state_rejects_preflight():
    invalid_position = _Node("node-a", float("inf"), 20.0, _symbol())
    invalid_rotation = _Node("node-b", 10.0, 20.0, _RawSymbol(rotation=float("nan")))
    invalid_scale = _Node("node-c", 10.0, 20.0, _RawSymbol(scale=0.0))
    invalid_mirror = _Node("node-d", 10.0, 20.0, _symbol(properties={"mirror_x": "yes"}))

    assert _prepare(("a",), {"a": invalid_position}) is None
    assert _prepare(("b",), {"b": invalid_rotation}) is None
    assert _prepare(("c",), {"c": invalid_scale}) is None
    assert _prepare(("d",), {"d": invalid_mirror}) is None


def test_multiple_selection_aliases_for_one_node_are_committed_once():
    node = _Node("node-a", 10.0, 20.0, _symbol(properties={"mirror_x": False}))
    result = _prepare(("equipment-a", "node-a"), {
        "equipment-a": node,
        "node-a": node,
    })

    assert result is not None
    assert len(result) == 1
    assert result[0]["node_id"] == "node-a"
