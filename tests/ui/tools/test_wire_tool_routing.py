from __future__ import annotations

from types import SimpleNamespace

import pytest

from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget
from ui.canvas.mouse_event_adapter import MouseEventAdapter
from ui.core.qt import QPointF
from ui.tools.wire_tool import WireTool


def test_preview_uses_the_computed_orthogonal_route_not_a_direct_chord():
    tool = object.__new__(WireTool)
    tool._start_position = (0.0, 0.0)
    tool._current_position = (20.0, 20.0)
    tool._route_points = ((0.0, 0.0), (0.0, 20.0), (20.0, 20.0))
    tool._route_valid = True

    assert tool._preview_polyline() == (
        (0.0, 0.0),
        (0.0, 20.0),
        (20.0, 20.0),
    )


def test_automatic_route_payload_preserves_only_engineer_visible_bends():
    points = ((0.0, 0.0), (0.0, 20.0), (30.0, 20.0), (30.0, 40.0))

    assert WireTool._route_payload_from_points(points) == {
        "routing_mode": "orthogonal",
        "ownership": "auto",
        "points": [[0.0, 20.0], [30.0, 20.0]],
    }


@pytest.mark.parametrize("terminal_kind", ["terminal_block", "terminal_point", "unsupported"])
def test_explicit_non_electrical_terminal_hit_never_falls_back_to_nearest_wire_snap(terminal_kind):
    calls = []

    class _SnapSystem:
        def snap(self, *args, **kwargs):
            calls.append(("nearest", args, kwargs))
            return SimpleNamespace(position=QPointF(10.0, 10.0))

    tool = object.__new__(WireTool)
    tool.event_position = lambda _event: QPointF(10.0, 10.0)
    tool.get_snap_system = lambda: _SnapSystem()
    if terminal_kind == "unsupported":
        hit = CanvasHitTarget(
            kind=CanvasHitKind.TERMINAL,
            terminal_kind=terminal_kind,
            equipment_id="TB-001",
        )
    else:
        hit = CanvasHitTarget.terminal(
            "terminal-1", terminal_kind, equipment_id="TB-001"
        )
    event = SimpleNamespace(
        presentation_hit=hit,
        endpoint_snap_tolerance_scene=8.0,
    )

    assert tool._snap(event) is None
    assert calls == []


def test_explicit_equipment_terminal_hit_uses_exact_identity_resolver():
    calls = []
    expected = SimpleNamespace(position=QPointF(12.0, 18.0))

    class _SnapSystem:
        def snap_equipment_terminal(self, position, **kwargs):
            calls.append(("exact", position, kwargs))
            return expected

        def snap(self, *args, **kwargs):
            calls.append(("nearest", args, kwargs))
            return SimpleNamespace(position=QPointF(99.0, 99.0))

    tool = object.__new__(WireTool)
    tool.event_position = lambda _event: QPointF(12.0, 18.0)
    tool.get_snap_system = lambda: _SnapSystem()
    hit = CanvasHitTarget.terminal(
        ("CB-001", "line"),
        "equipment_terminal",
        equipment_id="CB-001",
        terminal_role="line",
        terminal_id="CB-001:line",
    )
    event = SimpleNamespace(
        presentation_hit=hit,
        endpoint_snap_tolerance_scene=8.0,
    )

    assert tool._snap(event) is expected
    assert calls == [(
        "exact",
        QPointF(12.0, 18.0),
        {
            "equipment_id": "CB-001",
            "terminal_role": "line",
            "terminal_id": "CB-001:line",
            "object_tolerance": 8.0,
        },
    )]



def test_committed_bus_body_hit_uses_only_that_bus_attachment_resolver():
    calls = []
    expected = SimpleNamespace(position=QPointF(20.0, 30.0))

    class _SnapSystem:
        def snap_bus_attachment(self, position, **kwargs):
            calls.append(("bus", position, kwargs))
            return expected

        def snap(self, *args, **kwargs):
            calls.append(("nearest", args, kwargs))
            return SimpleNamespace(position=QPointF(99.0, 99.0))

    tool = object.__new__(WireTool)
    tool.event_position = lambda _event: QPointF(20.0, 30.0)
    tool.get_snap_system = lambda: _SnapSystem()
    event = SimpleNamespace(
        presentation_hit=CanvasHitTarget.node("BUS-17", node_kind="bus"),
        endpoint_snap_tolerance_scene=7.5,
    )

    assert tool._snap(event) is expected
    assert calls == [(
        "bus",
        QPointF(20.0, 30.0),
        {"bus_id": "BUS-17", "object_tolerance": 7.5},
    )]


def test_committed_bus_hit_is_not_downgraded_when_its_attachment_cannot_snap():
    calls = []

    class _SnapSystem:
        def snap_bus_attachment(self, position, **kwargs):
            calls.append(("bus", kwargs))
            return None

        def snap(self, *args, **kwargs):
            calls.append(("nearest", args, kwargs))
            return SimpleNamespace(position=QPointF(99.0, 99.0))

    tool = object.__new__(WireTool)
    tool.event_position = lambda _event: QPointF(20.0, 30.0)
    tool.get_snap_system = lambda: _SnapSystem()
    event = SimpleNamespace(
        presentation_hit=CanvasHitTarget.node("BUS-18", node_kind="bus"),
        endpoint_snap_tolerance_scene=7.5,
    )

    assert tool._snap(event) is None
    assert calls == [("bus", {"bus_id": "BUS-18", "object_tolerance": 7.5})]


def test_mouse_hit_adapter_preserves_bus_node_kind():
    hit = MouseEventAdapter._presentation_hit_for_item(
        SimpleNamespace(object_id="BUS-19", sld_node_kind="bus"),
        (10.0, 15.0),
    )

    assert hit.kind is CanvasHitKind.NODE
    assert hit.object_id == "BUS-19"
    assert hit.node_kind == "bus"


def test_duplicate_draft_wire_rejection_targets_the_exact_snapped_terminal():
    from core.application.draft.network import DraftEndpointReference

    source = DraftEndpointReference.terminal(
        draft_id="draft-a", equipment_type="breaker", terminal_role="line"
    )
    target = DraftEndpointReference.terminal(
        draft_id="draft-b", equipment_type="breaker", terminal_role="load"
    )
    target_snap = SimpleNamespace(
        object_id="draft-b", draft_id="draft-b", draft_terminal_role="load"
    )
    calls = []

    class _Preview:
        def update_target(self, endpoint, *, valid, reason):
            calls.append(("preview", endpoint, valid, reason))

    tool = object.__new__(WireTool)
    tool._preview = _Preview()
    tool._show_preview = lambda: calls.append(("show-preview",))
    tool._existing_draft_connection_id = lambda _source, _target: "draft-wire-existing"
    tool._report_targeted_feedback = lambda message, snap: calls.append(
        ("targeted", message, snap)
    )
    tool._report_feedback = lambda message: pytest.fail(
        f"duplicate wire rejection must be actionable, got generic feedback: {message}"
    )

    result = tool._execute_connection(
        source,
        target,
        source_snap=SimpleNamespace(),
        target_snap=target_snap,
    )

    assert result is None
    assert (
        "targeted",
        "Wire not created: these endpoints are already connected (draft-wire-existing).",
        target_snap,
    ) in calls
    assert ("show-preview",) in calls

@pytest.mark.parametrize(
    ("snap", "expected_identity"),
    [
        (
            SimpleNamespace(
                object_id="CB-17",
                terminal_name="line",
                source=None,
                draft_id=None,
            ),
            ("CB-17", "line"),
        ),
        (
            SimpleNamespace(
                object_id="draft-b",
                terminal_name=None,
                source=None,
                draft_id="draft-b",
                draft_terminal_role="load",
            ),
            ("draft-b", "DRAFT_TERMINAL", "load"),
        ),
    ],
)
def test_targeted_wire_rejection_uses_canonical_terminal_selection_identity(
    snap, expected_identity
):
    calls = []
    tool = object.__new__(WireTool)
    tool.controller = SimpleNamespace(
        show_targeted_diagnostic=lambda message, identity, domain: calls.append(
            (message, identity, domain)
        )
    )
    tool._report_feedback = lambda message: pytest.fail(
        f"stable terminal identity must use targeted navigation: {message}"
    )

    tool._report_targeted_feedback("Connection rejected by topology validation.", snap)

    assert calls == [
        (
            "Connection rejected by topology validation.",
            expected_identity,
            "terminal",
        )
    ]



def test_application_command_rejection_keeps_preview_and_targets_exact_terminal():
    snap = SimpleNamespace(
        object_id="CB-29",
        terminal_name="line",
        source=None,
        draft_id=None,
    )
    endpoint = object()
    calls = []

    class _Preview:
        def update_target(self, value, *, valid, reason):
            calls.append(("preview", value, valid, reason))

    tool = object.__new__(WireTool)
    tool._preview = _Preview()
    tool._start_snap = SimpleNamespace(object_id="CB-29", terminal_name="line")
    tool._failure_reason = ""
    tool._update_terminal_marker_feedback = lambda source, target, *, target_state: calls.append(
        ("marker", source, target, target_state)
    )
    tool._report_targeted_feedback = lambda message, target: calls.append(
        ("diagnostic", message, target)
    )
    tool._show_preview = lambda: calls.append(("show-preview",))

    tool._report_connection_rejection(
        "Connection was not created: terminal is already connected.",
        endpoint,
        snap,
    )

    assert tool._failure_reason == "Connection was not created: terminal is already connected."
    assert calls == [
        ("preview", endpoint, False, tool._failure_reason),
        ("marker", tool._start_snap, snap, "invalid_target"),
        ("diagnostic", tool._failure_reason, snap),
        ("show-preview",),
    ]
