from __future__ import annotations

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
