from ui.core.qt import QGraphicsScene, QPointF

from ui.canvas.symbol_preview_item import SymbolPreviewItem
from ui.equipment.symbol.symbol_definition import SymbolDefinition
from ui.core.snap_system import SnapSystem
from ui.canvas.mouse_event_adapter import MouseEventAdapter


def _symbol():
    return SymbolDefinition(
        symbol_id="test-breaker",
        display_name="Test breaker",
        width=40.0,
        height=20.0,
        terminal_anchors={"A": (-20.0, 0.0), "B": (20.0, 0.0)},
        primitives=(),
    )


def test_draft_equipment_markers_share_transformed_snap_anchors_and_exact_identity():
    scene = QGraphicsScene()
    item = SymbolPreviewItem(
        _symbol(),
        position=(100.0, 50.0),
        rotation=90.0,
        presentation_state={"mirror_x": True, "scale": 1.25},
        draft_id="draft-breaker-1",
        terminal_names=("A", "B"),
        element_type="breaker",
    )
    scene.addItem(item)

    marker = next(item for item in item.terminal_markers if item.terminal_role == "A")
    expected = item.mapToScene(QPointF(-20.0, 0.0))
    actual = marker.mapToScene(QPointF(0.0, 0.0))
    assert abs(actual.x() - expected.x()) < 1e-6
    assert abs(actual.y() - expected.y()) < 1e-6
    assert marker.object_id == ("draft-breaker-1", "DRAFT_TERMINAL", "A")
    assert marker.terminal_selection_kind == "draft_equipment_terminal"
    assert marker.terminal_id == "draft-breaker-1:A"

    hit = MouseEventAdapter._presentation_hit_for_item(marker, (actual.x(), actual.y()))
    assert hit.terminal_kind == "draft_equipment_terminal"
    assert hit.equipment_id == "draft-breaker-1"
    assert hit.terminal_role == "A"
    assert hit.draft_equipment_type == "breaker"

    snap = SnapSystem(scene=scene)
    snap.register_item(item)
    result = snap.snap_draft_terminal(
        actual,
        draft_id="draft-breaker-1",
        equipment_type="breaker",
        terminal_role="A",
        terminal_id="draft-breaker-1:A",
    )
    assert result is not None
    assert result.draft_id == "draft-breaker-1"
    assert result.draft_terminal_role == "A"
    assert result.draft_equipment_type == "breaker"


def test_new_draft_markers_inherit_scene_visibility_and_zoom_policy():
    scene = QGraphicsScene()
    scene.setProperty("gridforge_terminal_visibility_mode", "auto")
    scene.setProperty("gridforge_terminal_zoom_level", 0.5)
    item = SymbolPreviewItem(
        _symbol(),
        position=(0.0, 0.0),
        draft_id="draft-breaker-zoom",
        terminal_names=("A", "B"),
        element_type="breaker",
    )

    # The item is attached after the editor has already applied its canvas
    # preferences. Its markers must inherit the current scene policy.
    scene.addItem(item)
    marker = next(
        value for value in item.terminal_markers
        if value.terminal_role == "A"
    )
    assert not marker.isVisible()

    item.set_terminal_zoom_level(1.5)
    assert marker.isVisible()

    item.set_terminal_zoom_level(0.8)
    assert not marker.isVisible()

    item.set_terminal_visibility_mode("always")
    assert marker.isVisible()


def test_draft_bus_attachment_markers_resolve_exact_attachment_identity():
    scene = QGraphicsScene()
    item = SymbolPreviewItem(
        _symbol(),
        position=(0.0, 0.0),
        draft_id="draft-bus-1",
        terminal_names=(),
        element_type="bus",
    )
    scene.addItem(item)
    marker = next(
        item for item in item.terminal_markers
        if item.attachment_id == "attachment-0"
    )
    actual = marker.mapToScene(QPointF(0.0, 0.0))
    hit = MouseEventAdapter._presentation_hit_for_item(marker, (actual.x(), actual.y()))
    assert hit.terminal_kind == "draft_bus_attachment"
    assert hit.equipment_id == "draft-bus-1"
    assert hit.attachment_id == "attachment-0"

    snap = SnapSystem(scene=scene)
    snap.register_item(item)
    result = snap.snap_draft_bus_attachment(
        actual,
        draft_id="draft-bus-1",
        attachment_id="attachment-0",
    )
    assert result is not None
    assert result.draft_id == "draft-bus-1"
    assert result.bus_id == "draft-bus-1"
    assert result.attachment_id == "attachment-0"
