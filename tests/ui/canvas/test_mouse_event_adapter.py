# ============================================================
# GridForge V2 — Mouse Event Adapter Contract Tests
# ============================================================

from __future__ import annotations

from types import SimpleNamespace

from ui.canvas.mouse_event_adapter import MouseEventAdapter
from ui.core.qt import QPointF, QTransform, Qt


class _ViewProbe:
    def mapToScene(self, position):
        return QPointF(position.x(), position.y())

    def viewportTransform(self):
        return QTransform()


class _SceneProbe:
    def itemAt(self, x, y, transform=None):
        return None


def _adapter() -> MouseEventAdapter:
    return MouseEventAdapter(view=_ViewProbe(), scene=_SceneProbe())


def test_qt_keyboard_modifier_is_normalized_at_input_boundary():
    event = SimpleNamespace(
        position=lambda: QPointF(10.0, 20.0),
        button=lambda: Qt.MouseButton.LeftButton,
        buttons=lambda: Qt.MouseButton.LeftButton,
        modifiers=lambda: Qt.KeyboardModifier.ShiftModifier,
    )

    semantic = _adapter().adapt(event)

    assert semantic.modifiers == Qt.KeyboardModifier.ShiftModifier.value
    assert isinstance(semantic.modifiers, int)


def test_qt_mouse_button_is_normalized_at_input_boundary():
    event = SimpleNamespace(
        position=lambda: QPointF(10.0, 20.0),
        button=lambda: Qt.MouseButton.LeftButton,
        buttons=lambda: Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton,
        modifiers=lambda: Qt.KeyboardModifier.NoModifier,
    )

    semantic = _adapter().adapt(event)

    assert semantic.button == Qt.MouseButton.LeftButton.value
    assert semantic.buttons == (
        Qt.MouseButton.LeftButton.value | Qt.MouseButton.RightButton.value
    )
    assert isinstance(semantic.button, int)
    assert isinstance(semantic.buttons, int)


def test_integer_semantic_flags_are_preserved():
    event = {
        "position": QPointF(10.0, 20.0),
        "button": 1,
        "buttons": 3,
        "modifiers": 0x02000000,
    }

    semantic = _adapter().adapt(event)

    assert semantic.button == 1
    assert semantic.buttons == 3
    assert semantic.modifiers == 0x02000000

def test_fractional_viewport_position_uses_inverse_view_transform():
    view = _ViewProbe()
    transform = QTransform()
    transform.translate(100.0, 200.0)
    transform.scale(2.0, 3.0)
    view.viewportTransform = lambda: transform
    adapter = MouseEventAdapter(view=view, scene=_SceneProbe())
    position = QPointF(10.25, 20.75)

    actual = adapter._map_to_scene(position)
    inverse, invertible = transform.inverted()

    assert invertible
    expected = inverse.map(position)
    assert actual.x() == expected.x()
    assert actual.y() == expected.y()
    assert actual.x() != int(actual.x())
    assert actual.y() != int(actual.y())


def test_fractional_mapping_falls_back_for_legacy_view_without_transform():
    class LegacyView:
        def mapToScene(self, position):
            return QPointF(position.x() + 5.0, position.y() + 7.0)

    adapter = MouseEventAdapter(view=LegacyView(), scene=_SceneProbe())
    actual = adapter._map_to_scene(QPointF(10.25, 20.75))

    # Legacy mapToScene only accepts integer viewport points.
    assert actual == QPointF(15.0, 27.0)



def test_endpoint_snap_radius_scales_inversely_with_uniform_zoom():
    view = _ViewProbe()
    transform = QTransform()
    transform.scale(2.0, 2.0)
    view.viewportTransform = lambda: transform
    adapter = MouseEventAdapter(view=view, scene=_SceneProbe())

    assert abs(adapter._scene_radius_for_viewport_pixels(QPointF(20.0, 30.0), 10.0) - 5.0) <= 1e-9

    transform = QTransform()
    transform.scale(0.5, 0.5)
    view.viewportTransform = lambda: transform
    assert abs(adapter._scene_radius_for_viewport_pixels(QPointF(20.0, 30.0), 10.0) - 20.0) <= 1e-9


def test_endpoint_snap_radius_bounds_rotated_nonuniform_view_transform():
    view = _ViewProbe()
    transform = QTransform()
    transform.scale(2.0, 1.0)
    transform.rotate(45.0)
    view.viewportTransform = lambda: transform
    adapter = MouseEventAdapter(view=view, scene=_SceneProbe())
    radius = 10.0

    actual = adapter._scene_radius_for_viewport_pixels(
        QPointF(20.0, 30.0), radius
    )
    inverse, invertible = transform.inverted()
    assert invertible
    a, b = float(inverse.m11()), float(inverse.m12())
    c, d = float(inverse.m21()), float(inverse.m22())
    frobenius_squared = a * a + b * b + c * c + d * d
    determinant = a * d - b * c
    expected = radius * (
        0.5 * (
            frobenius_squared
            + (frobenius_squared * frobenius_squared - 4.0 * determinant * determinant) ** 0.5
        )
    ) ** 0.5

    assert abs(actual - expected) <= 1e-9
