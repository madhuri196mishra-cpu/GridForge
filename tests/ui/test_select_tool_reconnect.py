from __future__ import annotations

from ui.tools.select_tool import SelectTool


def _tool_with_selected_draft_wire():
    tool = SelectTool.__new__(SelectTool)
    tool._selected_draft_wire_hit = object()
    tool._reconnect_armed = False
    tool._reconnect_end = None
    tool._ensure_active = lambda: None
    tool._event_key = lambda event: event
    tool._event_modifiers = lambda event: 0
    tool._report_reconnect_status = lambda message: None
    tool._commit_group_transform = lambda **kwargs: (_ for _ in ()).throw(
        AssertionError("reconnect shortcut must not invoke group transforms")
    )
    return tool


def test_reconnect_shortcut_requires_selected_draft_wire():
    tool = _tool_with_selected_draft_wire()
    tool._selected_draft_wire_hit = None

    assert tool.on_key_press("R") is False
    assert tool._reconnect_armed is False
    assert tool._reconnect_end is None


def test_reconnect_requires_explicit_source_or_target_choice():
    tool = _tool_with_selected_draft_wire()

    assert tool.on_key_press("R") is True
    assert tool._reconnect_armed is True
    assert tool._reconnect_end is None

    assert tool.on_key_press("S") is True
    assert tool._reconnect_end == "source"

    assert tool.on_key_press("T") is True
    assert tool._reconnect_end == "target"


def test_reconnect_source_shortcut_is_not_consumed_as_group_scale():
    tool = _tool_with_selected_draft_wire()

    assert tool.on_key_press("R") is True
    assert tool.on_key_press("S") is True
    assert tool._reconnect_end == "source"


def test_escape_cancels_reconnect_and_clears_preview():
    tool = _tool_with_selected_draft_wire()
    cleared = []
    tool._clear_draft_wire_reconnect_preview = lambda: cleared.append(True)
    tool._cancel_transient_insertion = lambda: None
    tool._clear_pointer_state = lambda: None
    tool._grab_mode = False
    tool._grab_axis = None
    tool._pivot_pick_pending = False
    tool._rotation_pivot = None
    tool._pressed_scene_position = None
    tool._dragging = False
    tool._insertion_active = False
    tool._route_edit_bend_index = None

    tool.on_key_press("R")
    tool.on_key_press("T")
    assert tool.on_cancel() is True
    assert tool._reconnect_armed is False
    assert tool._reconnect_end is None
    assert cleared == [True]


def test_reconnect_snap_honors_exact_draft_terminal_hit():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF
    from ui.core.snap_system import SnapType

    hit = CanvasHitTarget.terminal(
        ("draft-breaker-1", "DRAFT_TERMINAL", "A"),
        "draft_equipment_terminal",
        equipment_id="draft-breaker-1",
        terminal_id="draft-breaker-1:A",
        terminal_role="A",
        draft_equipment_type="breaker",
    )
    calls = []
    snap_result = SimpleNamespace(snap_type=SnapType.OBJECT)
    snap_system = SimpleNamespace(
        snap_draft_terminal=lambda *args, **kwargs: calls.append((args, kwargs)) or snap_result
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: hit
    tool.get_snap_system = lambda: snap_system
    event = SimpleNamespace(endpoint_snap_tolerance_scene=8.0)

    result = tool._reconnect_snap(event)

    assert result is snap_result
    assert calls[0][1]["draft_id"] == "draft-breaker-1"
    assert calls[0][1]["equipment_type"] == "breaker"
    assert calls[0][1]["terminal_role"] == "A"


def test_reconnect_snap_honors_exact_draft_bus_attachment_hit():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF
    from ui.core.snap_system import SnapType

    hit = CanvasHitTarget.terminal(
        ("draft-bus-1", "DRAFT_BUS_ATTACHMENT", "attachment-0"),
        "draft_bus_attachment",
        equipment_id="draft-bus-1",
        attachment_id="attachment-0",
        draft_equipment_type="bus",
    )
    calls = []
    snap_result = SimpleNamespace(snap_type=SnapType.OBJECT)
    snap_system = SimpleNamespace(
        snap_draft_bus_attachment=lambda *args, **kwargs: calls.append((args, kwargs)) or snap_result
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: hit
    tool.get_snap_system = lambda: snap_system
    event = SimpleNamespace(endpoint_snap_tolerance_scene=8.0)

    result = tool._reconnect_snap(event)

    assert result is snap_result
    assert calls[0][1]["draft_id"] == "draft-bus-1"
    assert calls[0][1]["attachment_id"] == "attachment-0"



def test_reconnect_snap_fails_closed_for_unrecognized_terminal_hit():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget
    from ui.core.qt import QPointF

    # Simulate a malformed hit supplied across the canvas adapter boundary.
    hit = CanvasHitTarget(
        kind=CanvasHitKind.TERMINAL,
        terminal_kind="unsupported_terminal_kind",
        equipment_id="equipment-1",
        terminal_id="equipment-1:A",
        terminal_role="A",
    )
    fallback_calls = []
    snap_system = SimpleNamespace(
        snap=lambda *args, **kwargs: fallback_calls.append((args, kwargs))
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: hit
    tool.get_snap_system = lambda: snap_system

    result = tool._reconnect_snap(SimpleNamespace(endpoint_snap_tolerance_scene=8.0))

    assert result is None
    assert fallback_calls == []
