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


def _tool_with_multi_node_selection():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitKind

    messages = []
    tool = SelectTool.__new__(SelectTool)
    tool.controller = SimpleNamespace(show_status_message=messages.append)
    tool.selection_manager = SimpleNamespace(
        NODE="node",
        get_selected_ids=lambda *, domain=None: ("breaker-1", "bus-1"),
    )
    tool.get_selection_manager = lambda: tool.selection_manager
    tool._ensure_active = lambda: None
    tool._event_scene_position = lambda event: (10.0, 0.0)
    tool._xy = lambda value: value
    tool._distance = SelectTool._distance
    tool._drag_tolerance = 3.0
    tool._pressed_scene_position = (0.0, 0.0)
    tool._pressed_object_id = "breaker-1"
    tool._pressed_hit = SimpleNamespace(kind=CanvasHitKind.NODE)
    tool._pressed_mutation_blocked = None
    tool._dragging = False
    tool._grab_mode = False
    tool._route_edit_bend_index = None
    tool._route_edit_item = None
    tool._terminal_block_drag_item = None
    tool._terminal_block_drag_origin = None
    tool._insertion_active = False
    tool._insertion_tool = None
    tool._insertion_target = None
    tool._multi_selection_insertion_notice_reported = False
    tool._locked_layer_for_hit = lambda _hit: None
    tool._begin_transient_insertion = lambda _kind: (_ for _ in ()).throw(
        AssertionError("multi-selection drag must not start inline insertion")
    )
    tool._cancel_transient_insertion = lambda: None
    tool._report_multi_selection_insertion_once = (
        lambda: SelectTool._report_multi_selection_insertion_once(tool)
    )
    return tool, messages


def test_multi_selection_drag_does_not_start_transient_wire_insertion():
    tool, messages = _tool_with_multi_node_selection()

    assert tool.on_mouse_move(object()) is True
    assert tool._dragging is True
    assert tool._insertion_active is False
    assert len(messages) == 1
    assert "multi-selection drag moves the group" in messages[0]


def test_multi_selection_release_cancels_single_item_insertion_and_moves_group():
    from types import SimpleNamespace

    tool, messages = _tool_with_multi_node_selection()
    from ui.canvas.canvas_hit import CanvasHitKind

    committed = []
    cancelled = []
    cleared = []
    tool._dragging = True
    tool._pressed_hit = SimpleNamespace(kind=CanvasHitKind.NODE)
    tool._insertion_active = True
    tool._insertion_tool = SimpleNamespace(
        on_mouse_release=lambda _event: (_ for _ in ()).throw(
            AssertionError("multi-selection must not dispatch an inline insertion")
        )
    )
    tool._cancel_transient_insertion = lambda: (
        cancelled.append(True),
        setattr(tool, "_insertion_active", False),
        setattr(tool, "_insertion_tool", None),
    )
    tool._is_selected = lambda _object_id: True
    tool._commit_drag_move = lambda object_id, end: committed.append((object_id, end))
    tool._clear_pointer_state = lambda: cleared.append(True)
    tool._event_scene_position = lambda _event: (20.0, 0.0)

    assert tool.on_mouse_release(object()) is True
    assert cancelled
    assert committed == [("breaker-1", (20.0, 0.0))]
    assert cleared == [True]
    assert len(messages) == 1



def test_reconnect_snap_resolves_committed_bus_body_to_its_exact_attachment():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF
    from ui.core.snap_system import SnapType

    hit = CanvasHitTarget.node("bus-committed-1", node_kind="bus")
    calls = []
    snap_result = SimpleNamespace(
        snap_type=SnapType.OBJECT,
        bus_id="bus-committed-1",
        attachment_id="attachment-2",
    )
    snap_system = SimpleNamespace(
        snap_bus_attachment=lambda *args, **kwargs: calls.append((args, kwargs)) or snap_result,
        snap=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("committed Bus reconnect must not use global nearest snapping")
        ),
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: hit
    tool.get_snap_system = lambda: snap_system

    result = tool._reconnect_snap(
        SimpleNamespace(endpoint_snap_tolerance_scene=7.5)
    )

    assert result is snap_result
    assert calls == [(
        (QPointF(10.0, 20.0),),
        {
            "bus_id": "bus-committed-1",
            "object_tolerance": 7.5,
        },
    )]


def test_reconnect_snap_fails_closed_when_committed_bus_attachment_is_unresolved():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF

    calls = []
    snap_system = SimpleNamespace(
        snap_bus_attachment=lambda *args, **kwargs: calls.append(("bus", kwargs)) or None,
        snap=lambda *args, **kwargs: calls.append(("global", kwargs)),
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: CanvasHitTarget.node(
        "bus-committed-2", node_kind="bus"
    )
    tool.get_snap_system = lambda: snap_system

    assert tool._reconnect_snap(
        SimpleNamespace(endpoint_snap_tolerance_scene=8.0)
    ) is None
    assert calls == [("bus", {
        "bus_id": "bus-committed-2",
        "object_tolerance": 8.0,
    })]


def test_reconnect_snap_rejects_attachment_result_for_a_different_bus():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF
    from ui.core.snap_system import SnapType

    calls = []
    snap_system = SimpleNamespace(
        snap_bus_attachment=lambda *args, **kwargs: (
            calls.append(kwargs)
            or SimpleNamespace(
                snap_type=SnapType.OBJECT,
                bus_id="different-bus",
                attachment_id="attachment-0",
            )
        ),
        snap=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("mismatched Bus identity must not use global snapping")
        ),
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: CanvasHitTarget.node(
        "bus-committed-3", node_kind="bus"
    )
    tool.get_snap_system = lambda: snap_system

    assert tool._reconnect_snap(
        SimpleNamespace(endpoint_snap_tolerance_scene=8.0)
    ) is None
    assert calls == [{
        "bus_id": "bus-committed-3",
        "object_tolerance": 8.0,
    }]

def test_reconnect_snap_rejects_non_object_bus_attachment_result():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF
    from ui.core.snap_system import SnapType

    snap_system = SimpleNamespace(
        snap_bus_attachment=lambda *args, **kwargs: SimpleNamespace(
            snap_type=SnapType.NONE,
            bus_id="bus-committed-4",
            attachment_id="attachment-1",
        ),
        snap=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("invalid Bus attachment result must not use global snapping")
        ),
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: CanvasHitTarget.node(
        "bus-committed-4", node_kind="bus"
    )
    tool.get_snap_system = lambda: snap_system

    assert tool._reconnect_snap(
        SimpleNamespace(endpoint_snap_tolerance_scene=8.0)
    ) is None


def test_reconnect_snap_rejects_blank_bus_attachment_identity():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF
    from ui.core.snap_system import SnapType

    snap_system = SimpleNamespace(
        snap_bus_attachment=lambda *args, **kwargs: SimpleNamespace(
            snap_type=SnapType.OBJECT,
            bus_id="bus-committed-5",
            attachment_id="  ",
        ),
        snap=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("blank attachment identity must not use global snapping")
        ),
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: CanvasHitTarget.node(
        "bus-committed-5", node_kind="bus"
    )
    tool.get_snap_system = lambda: snap_system

    assert tool._reconnect_snap(
        SimpleNamespace(endpoint_snap_tolerance_scene=8.0)
    ) is None


def test_reconnect_snap_fails_closed_when_exact_bus_resolver_raises():
    from types import SimpleNamespace

    from ui.canvas.canvas_hit import CanvasHitTarget
    from ui.core.qt import QPointF

    def fail_resolution(*args, **kwargs):
        raise ValueError("ambiguous Bus attachment")

    snap_system = SimpleNamespace(
        snap_bus_attachment=fail_resolution,
        snap=lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("resolver failure must not use global snapping")
        ),
    )
    tool = SelectTool.__new__(SelectTool)
    tool._event_scene_position = lambda event: QPointF(10.0, 20.0)
    tool._event_presentation_hit = lambda event: CanvasHitTarget.node(
        "bus-committed-6", node_kind="bus"
    )
    tool.get_snap_system = lambda: snap_system

    assert tool._reconnect_snap(
        SimpleNamespace(endpoint_snap_tolerance_scene=8.0)
    ) is None
