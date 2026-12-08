"""Regression coverage for live CreationDraft orientation handoff."""

from types import SimpleNamespace

import pytest

from ui.tools.model_placement_tool import ModelPlacementTool


@pytest.mark.parametrize("orientation", [0.0, 90.0, 180.0, 270.0])
def test_wire_insertion_receives_live_creation_draft_orientation(orientation):
    calls = []

    class ToolManager:
        def begin_equipment_insertion(self, equipment_type, **kwargs):
            calls.append((equipment_type, kwargs))
            return True

    controller = SimpleNamespace(get_tool_manager=lambda: ToolManager())
    tool = SimpleNamespace(controller=controller)
    draft = SimpleNamespace(
        equipment_type="breaker",
        orientation=orientation,
        snapshot_values=lambda: {"rated_current_a": 1000.0},
    )
    event = SimpleNamespace(insertion_intent=True)

    assert ModelPlacementTool._try_begin_wire_insertion(tool, event, draft) is True
    assert len(calls) == 1
    equipment_type, kwargs = calls[0]
    assert equipment_type == "breaker"
    assert kwargs["orientation"] == orientation
    assert kwargs["creation_parameters"] == {"rated_current_a": 1000.0}


def test_wire_insertion_rejects_non_finite_live_orientation():
    calls = []

    class ToolManager:
        def begin_equipment_insertion(self, equipment_type, **kwargs):
            calls.append((equipment_type, kwargs))
            return True

    controller = SimpleNamespace(get_tool_manager=lambda: ToolManager())
    tool = SimpleNamespace(controller=controller)
    draft = SimpleNamespace(
        equipment_type="breaker",
        orientation=float("nan"),
        snapshot_values=lambda: {},
    )
    event = SimpleNamespace(insertion_intent=True)

    assert ModelPlacementTool._try_begin_wire_insertion(tool, event, draft) is False
    assert calls == []
