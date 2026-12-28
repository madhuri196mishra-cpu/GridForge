from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

import pytest

from core.application.services.sld_endpoint_geometry import transform_presentation_anchor
from ui.equipment.symbol.symbol_base import SymbolBase
from ui.tools.select_tool import SelectTool


@dataclass
class _Node:
    node_id: str
    equipment_id: str
    x: float
    y: float
    presentation: SymbolBase


def _make_tool(monkeypatch, nodes):
    commands = []
    controller = SimpleNamespace(show_status_message=lambda _message: None)
    application = SimpleNamespace(
        execute=lambda command: (
            commands.append(command) or SimpleNamespace(success=True)
        )
    )
    tool = SelectTool(
        controller=controller,
        application=application,
        selection_manager=object(),
        snap_system=object(),
    )
    snapshots = tuple(
        (node, SymbolBase.from_dict(node.presentation.to_dict()))
        for node in nodes
    )
    monkeypatch.setattr(tool, "_selected_transform_nodes", lambda: list(snapshots))
    monkeypatch.setattr(tool, "_scene", lambda: None)
    monkeypatch.setattr(tool, "_locked_layer_for_transform_selection", lambda: None)
    return tool, commands


def _nodes():
    return (
        _Node("node-a", "equipment-a", 10.0, 20.0, SymbolBase("symbol-a", "bus")),
        _Node(
            "node-b",
            "equipment-b",
            30.0,
            20.0,
            SymbolBase("symbol-b", "bus", rotation=270.0, scale=1.5),
        ),
    )


def test_group_rotation_updates_symbol_orientation_and_rotates_positions_about_selection_pivot(monkeypatch):
    nodes = _nodes()
    tool, commands = _make_tool(monkeypatch, nodes)

    assert tool.apply_group_transform(rotation_degrees=90.0) is True
    assert len(commands) == 1

    transforms = commands[0].payload["transforms"]
    assert [(item["x"], item["y"]) for item in transforms] == [
        (20.0, 10.0),
        (20.0, 30.0),
    ]
    assert [item["presentation"]["rotation"] for item in transforms] == [
        90.0,
        0.0,
    ]
    assert transform_presentation_anchor(
        (transforms[0]["x"], transforms[0]["y"]),
        (10.0, 0.0),
        transforms[0]["presentation"],
    ) == pytest.approx((20.0, 20.0))
    assert transform_presentation_anchor(
        (transforms[1]["x"], transforms[1]["y"]),
        (10.0, 0.0),
        transforms[1]["presentation"],
    ) == pytest.approx((35.0, 30.0))
    # Preflight and transform construction do not mutate the source Core/SLD
    # presentation objects; the immutable Application command owns the edit.
    assert nodes[0].presentation.rotation == 0.0
    assert nodes[1].presentation.rotation == 270.0


def test_group_scale_updates_symbol_scale_and_relative_positions(monkeypatch):
    nodes = _nodes()
    tool, commands = _make_tool(monkeypatch, nodes)

    assert tool._commit_group_transform(scale_factor=2.0) is True
    assert len(commands) == 1

    transforms = commands[0].payload["transforms"]
    assert [(item["x"], item["y"]) for item in transforms] == [
        (0.0, 20.0),
        (40.0, 20.0),
    ]
    assert [item["presentation"]["scale"] for item in transforms] == [
        2.0,
        3.0,
    ]
    assert transform_presentation_anchor(
        (transforms[0]["x"], transforms[0]["y"]),
        (10.0, 0.0),
        transforms[0]["presentation"],
    ) == pytest.approx((20.0, 20.0))
    assert transform_presentation_anchor(
        (transforms[1]["x"], transforms[1]["y"]),
        (10.0, 0.0),
        transforms[1]["presentation"],
    ) == pytest.approx((40.0, -10.0))


def test_group_transform_rejects_incomplete_selection_without_application_mutation(monkeypatch):
    tool, commands = _make_tool(monkeypatch, ())
    messages = []
    tool.controller.show_status_message = messages.append

    assert tool.apply_group_transform(rotation_degrees=90.0) is False
    assert commands == []
    assert messages


@pytest.mark.parametrize(
    "values",
    [
        {"rotation_degrees": float("nan")},
        {"rotation_degrees": float("inf")},
        {"scale_factor": float("nan")},
        {"scale_factor": float("inf")},
        {"delta_x": float("-inf")},
        {"delta_y": float("nan")},
    ],
)
def test_group_transform_rejects_non_finite_inputs_before_application_execution(monkeypatch, values):
    tool, commands = _make_tool(monkeypatch, _nodes())

    with pytest.raises(ValueError, match="finite"):
        tool._commit_group_transform(**values)

    assert commands == []
