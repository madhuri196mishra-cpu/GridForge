from __future__ import annotations

from ui.canvas.sld_canvas_render_system import SLDCanvasRenderSystem
from ui.core.qt import QGraphicsEllipseItem, QGraphicsItem, QGraphicsRectItem, QGraphicsScene
from ui.core.selection_manager import SelectionManager


class RecordingSelectionManager:
    def __init__(self):
        self.unregistered = []

    def unregister_item(self, item):
        self.unregistered.append(item)


class FakeGraphicsItem:
    def __init__(self, *, terminal_markers=()):
        self.terminal_markers = tuple(terminal_markers)

    def scene(self):
        return None


def _renderer_for_removal(item, selection_manager, scene=None):
    renderer = object.__new__(SLDCanvasRenderSystem)
    renderer._items = {"equipment-1": (item,)}
    renderer._route_edit_bound_items = {}
    renderer._route_edit_controller = None
    renderer._selection_manager = selection_manager
    renderer._selection_outline_overlays = {}
    renderer._snap_system = None
    renderer._scene = scene if scene is not None else object()
    renderer._render_signatures = {"equipment-1": "signature"}
    renderer._annotation_base_visibility = {"equipment-1": True}
    renderer._annotation_priorities = {"equipment-1": 10}
    renderer._degraded_diagnostics = {"equipment-1": object()}
    renderer._reported_diagnostics = {"equipment-1": ("diagnostic",)}
    renderer._degraded_node_ids = {"equipment-1"}
    return renderer


def test_remove_realized_unregisters_selectable_equipment_terminal_children():
    marker_a = FakeGraphicsItem()
    marker_b = FakeGraphicsItem()
    equipment = FakeGraphicsItem(terminal_markers=(marker_a, marker_b))
    selection_manager = RecordingSelectionManager()
    renderer = _renderer_for_removal(equipment, selection_manager)

    renderer._remove_realized("equipment-1")

    assert selection_manager.unregistered == [equipment, marker_a, marker_b]
    assert "equipment-1" not in renderer._items
    assert "equipment-1" not in renderer._render_signatures
    assert "equipment-1" not in renderer._degraded_node_ids


def test_remove_realized_unregisters_real_qt_terminal_child_before_parent_detach(qapp):
    scene = QGraphicsScene()
    equipment = QGraphicsRectItem(0.0, 0.0, 40.0, 20.0)
    equipment.object_id = "equipment-1"
    marker = QGraphicsEllipseItem(-3.0, -3.0, 6.0, 6.0, equipment)
    marker.object_id = ("equipment-1", "terminal-a")
    marker.setFlag(
        QGraphicsItem.GraphicsItemFlag.ItemIsSelectable,
        True,
    )
    equipment.terminal_markers = (marker,)
    scene.addItem(equipment)

    selection_manager = SelectionManager(scene)
    selection_manager.register_item(equipment)
    selection_manager.register_item(marker)
    selection_manager.select(
        marker.object_id,
        domain=SelectionManager.TERMINAL,
    )
    assert selection_manager.get_item_for_id(
        marker.object_id,
        scene=scene,
    ) is marker
    assert len(scene.items()) == 2

    renderer = _renderer_for_removal(equipment, selection_manager, scene)
    renderer._remove_realized("equipment-1")

    assert scene.items() == []
    assert selection_manager.get_item_for_id(
        marker.object_id,
        scene=scene,
    ) is None
    assert selection_manager._items_by_object_id == {}
    assert selection_manager._object_id_by_item_key == {}
    assert renderer._items == {}


def test_remove_realized_keeps_generic_graphics_item_cleanup_compatible():
    item = FakeGraphicsItem()
    selection_manager = RecordingSelectionManager()
    renderer = _renderer_for_removal(item, selection_manager)

    renderer._remove_realized("equipment-1")

    assert selection_manager.unregistered == [item]
    assert "equipment-1" not in renderer._items
