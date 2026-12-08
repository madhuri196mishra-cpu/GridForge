from __future__ import annotations

from ui.canvas.canvas_hit import CanvasHitTarget


class _DraftConnectionItem:
    object_id = "draft-wire-9"
    presentation_id = "draft-wire-9"
    core_connection_id = None
    projection_source = "draft_network"
    connection_kind = "SIMPLE_WIRE"


def test_draft_simple_wire_hit_retains_draft_connection_identity():
    hit = CanvasHitTarget.from_connection_item(
        _DraftConnectionItem(),
        {
            "segment_index": 0,
            "closest_point": (5.0, 0.0),
            "distance": 1.0,
            "source": (0.0, 0.0),
            "target": (10.0, 0.0),
            "route": (),
            "route_ownership": "engineer",
        },
    )

    assert hit.kind.value == "simple_wire_segment"
    assert hit.draft_connection_id == "draft-wire-9"
    assert hit.core_connection_id is None
