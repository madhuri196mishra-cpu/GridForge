from __future__ import annotations

from ui.canvas.preview_layer import PreviewLayer
from ui.core.qt import QGraphicsEllipseItem, QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene


def test_valid_connection_preview_owns_route_and_filled_target_glyph():
    scene = QGraphicsScene()
    layer = PreviewLayer(scene)

    items = layer.show_connection_preview(
        "wire-tool",
        ((0.0, 0.0), (0.0, 20.0), (30.0, 20.0)),
        target_position=(30.0, 20.0),
        state="valid_target",
    )

    assert len(items) == 3
    assert isinstance(items[-1], QGraphicsEllipseItem)
    assert layer.items_for_owner("wire-tool") == items


def test_invalid_connection_preview_can_show_target_glyph_without_a_false_route():
    scene = QGraphicsScene()
    layer = PreviewLayer(scene)

    items = layer.show_connection_preview(
        "wire-tool",
        (),
        target_position=(30.0, 20.0),
        state="invalid_target",
        reason="No collision-free route.",
    )

    assert len(items) == 1
    assert isinstance(items[0], QGraphicsRectItem)
    assert layer.items_for_owner("wire-tool") == items


def test_ambiguous_connection_preview_uses_a_distinct_target_glyph():
    scene = QGraphicsScene()
    layer = PreviewLayer(scene)

    items = layer.show_connection_preview(
        "wire-tool",
        ((0.0, 0.0), (30.0, 20.0)),
        target_position=(30.0, 20.0),
        state="ambiguous",
        reason="Ambiguous endpoint.",
    )

    assert len(items) == 2
    assert isinstance(items[-1], QGraphicsPathItem)
