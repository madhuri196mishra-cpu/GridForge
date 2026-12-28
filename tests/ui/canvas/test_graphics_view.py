from __future__ import annotations

import pytest

from ui.canvas.graphics_view import GraphicsView
from ui.canvas.grid_scene import GridScene


@pytest.fixture(scope="session")
def qapp():
    import os
    from ui.core.qt import QApplication
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if app is not None else QApplication([])


class FakeController:
    pass


class FakeToolManager:
    pass


class FakeInteractionManager:
    def mouse_press(self, event): return True
    def mouse_move(self, event): return True
    def mouse_release(self, event): return True
    def mouse_double_click(self, event): return True
    def key_press(self, event): return True
    def key_release(self, event): return True


class FakeNavigationController:
    def handle_wheel(self, event): return True


@pytest.fixture
def canvas(qapp):
    return GraphicsView(FakeController(), FakeToolManager(), scene=GridScene())


def test_requires_controller(qapp):
    with pytest.raises(ValueError, match="controller must not be None"):
        GraphicsView(None, FakeToolManager(), scene=GridScene())


def test_requires_tool_manager(qapp):
    with pytest.raises(ValueError, match="tool_manager must not be None"):
        GraphicsView(FakeController(), None, scene=GridScene())


def test_requires_scene(qapp):
    with pytest.raises(ValueError, match="scene must not be None"):
        GraphicsView(FakeController(), FakeToolManager(), scene=None)


def test_initialization_uses_injected_canvas_services(canvas):
    assert canvas.controller is not None
    assert canvas.tool_manager is not None
    assert canvas.graphics_scene is canvas.scene()
    assert canvas.objectName() == "SLDCanvasView"
    assert canvas.hasMouseTracking() is True


def test_services_can_be_bound_once(canvas):
    interaction = FakeInteractionManager()
    navigation = FakeNavigationController()
    canvas.bind_services(interaction_manager=interaction, navigation_controller=navigation)
    assert canvas.interaction_manager is interaction
    assert canvas.navigation_controller is navigation


def test_service_binding_rejects_duplicate_binding(canvas):
    canvas.bind_services(interaction_manager=FakeInteractionManager(), navigation_controller=FakeNavigationController())
    with pytest.raises(RuntimeError):
        canvas.bind_services(interaction_manager=FakeInteractionManager(), navigation_controller=FakeNavigationController())


def test_service_binding_requires_both_services(canvas):
    with pytest.raises(ValueError):
        canvas.bind_services(interaction_manager=None, navigation_controller=FakeNavigationController())
    with pytest.raises(ValueError):
        canvas.bind_services(interaction_manager=FakeInteractionManager(), navigation_controller=None)


def test_dispose_releases_ui_service_references(canvas):
    canvas.bind_services(interaction_manager=FakeInteractionManager(), navigation_controller=FakeNavigationController())
    canvas.dispose()
    assert canvas.interaction_manager is None
    assert canvas.navigation_controller is None
    assert canvas.controller is None
    assert canvas.tool_manager is None


def test_view_metrics_start_empty_and_return_defensive_summaries(canvas):
    metrics = canvas.last_view_metrics
    assert metrics["paint"]["count"] == 0
    assert metrics["input_dispatch"] == {}
    metrics["paint"]["count"] = 99
    assert canvas.last_view_metrics["paint"]["count"] == 0


def test_timing_summary_reports_bounded_percentiles():
    summary = GraphicsView._summarize_timing_samples((0.001, 0.002, 0.003, 0.004, 0.005))
    assert summary["count"] == 5
    assert summary["last_ms"] == pytest.approx(5.0)
    assert summary["p50_ms"] == pytest.approx(3.0)
    assert summary["p95_ms"] == pytest.approx(5.0)
    assert summary["max_ms"] == pytest.approx(5.0)


def test_input_dispatch_samples_are_bounded(canvas):
    for index in range(600):
        canvas._record_input_dispatch("mouse_move", float(index) / 1000000.0)
    assert len(canvas._input_dispatch_samples["mouse_move"]) == 512
    assert canvas.last_view_metrics["input_dispatch"]["mouse_move"]["count"] == 512


@pytest.mark.parametrize(
    ("initial", "operation", "expected"),
    [
        (0.0, "rotate_cw", 90.0),
        (270.0, "rotate_cw", 0.0),
        (0.0, "rotate_ccw", 270.0),
        (90.0, "rotate_ccw", 0.0),
    ],
)
def test_draft_equipment_rotation_is_committed_through_application_command(
    canvas, monkeypatch, initial, operation, expected
):
    from types import SimpleNamespace

    from core.application.commands.draft_commands import UpdateDraftEquipmentCommand

    commands = []
    controller = FakeController()
    controller.show_status_message = lambda _message: None
    controller.application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-1"),
        execute=lambda command: (commands.append(command) or SimpleNamespace(success=True)),
    )
    canvas.controller = controller
    monkeypatch.setattr(
        canvas,
        "_selected_draft_equipment",
        lambda: (
            "draft-1",
            {"presentation": {"rotation": initial, "symbol_id": "breaker"}},
            object(),
        ),
    )
    monkeypatch.setattr(canvas, "_refresh_contextual_tool_strip", lambda: None)

    assert canvas._rotate_selected_draft_equipment(operation) is True
    assert len(commands) == 1
    command = commands[0]
    assert isinstance(command, UpdateDraftEquipmentCommand)
    assert command.payload["draft_id"] == "draft-1"
    changes = command.payload["changes"]
    assert changes["presentation"]["rotation"] == expected
    assert changes["presentation"]["symbol_id"] == "breaker"


def test_draft_equipment_rotation_reads_legacy_orientation(canvas, monkeypatch):
    from types import SimpleNamespace

    commands = []
    controller = FakeController()
    controller.show_status_message = lambda _message: None
    controller.application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-1"),
        execute=lambda command: (commands.append(command) or SimpleNamespace(success=True)),
    )
    canvas.controller = controller
    monkeypatch.setattr(
        canvas,
        "_selected_draft_equipment",
        lambda: ("draft-1", {"presentation": {"orientation": 180.0}}, object()),
    )
    monkeypatch.setattr(canvas, "_refresh_contextual_tool_strip", lambda: None)

    assert canvas._rotate_selected_draft_equipment("rotate_cw") is True
    assert commands[0].payload["changes"]["presentation"]["rotation"] == 270.0
    assert commands[0].payload["changes"]["presentation"]["orientation"] == 180.0


def test_draft_equipment_rotation_rejects_non_finite_orientation(canvas, monkeypatch):
    from math import nan
    from types import SimpleNamespace

    commands = []
    controller = FakeController()
    controller.show_status_message = lambda _message: None
    controller.application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-1"),
        execute=lambda command: (commands.append(command) or SimpleNamespace(success=True)),
    )
    canvas.controller = controller
    monkeypatch.setattr(
        canvas,
        "_selected_draft_equipment",
        lambda: ("draft-1", {"presentation": {"rotation": nan}}, object()),
    )

    assert canvas._rotate_selected_draft_equipment("rotate_cw") is False
    assert commands == []


def test_draft_equipment_rotation_reports_application_failure(canvas, monkeypatch):
    from types import SimpleNamespace

    messages = []
    commands = []
    controller = FakeController()
    controller.show_status_message = messages.append
    controller.application = SimpleNamespace(
        presentation=SimpleNamespace(document_id="document-1"),
        execute=lambda command: (commands.append(command) or SimpleNamespace(success=False, message="stale draft")),
    )
    canvas.controller = controller
    monkeypatch.setattr(
        canvas,
        "_selected_draft_equipment",
        lambda: ("draft-1", {"presentation": {"rotation": 0.0}}, object()),
    )

    assert canvas._rotate_selected_draft_equipment("rotate_cw") is False
    assert len(commands) == 1
    assert messages and "stale draft" in messages[-1]


def test_failed_palette_insertion_retains_interaction_without_restoring_previous_tool(canvas):
    calls = []
    messages = []
    interaction = object()
    canvas.controller = FakeController()
    canvas.controller.show_status_message = messages.append
    canvas.tool_manager._interaction_tool = interaction
    canvas.tool_manager.cancel = lambda: calls.append("cancel")
    canvas._palette_drag_equipment_type = "breaker"
    canvas._palette_drag_previous_tool_id = "select"
    canvas._palette_drag_insertion_started = True
    canvas._palette_drag_preview_started = True

    canvas._retain_failed_palette_insertion("Retry on another wire segment.")

    assert calls == []
    assert canvas.tool_manager._interaction_tool is interaction
    assert canvas._palette_drag_equipment_type is None
    assert canvas._palette_drag_previous_tool_id is None
    assert canvas._palette_drag_insertion_started is False
    assert canvas._palette_drag_preview_started is False
    assert messages == ["Retry on another wire segment."]


def test_contextual_replace_wire_requires_one_selected_editable_draft_connection(canvas):
    from types import SimpleNamespace
    from ui.canvas.canvas_hit import CanvasHitKind

    item = object()
    hit = SimpleNamespace(
        kind=CanvasHitKind.SIMPLE_WIRE_SEGMENT,
        draft_connection_id="draft-wire-1",
    )

    class Selection:
        CONNECTION = "connection"

        def get_selected_ids(self, *, domain):
            assert domain == "connection"
            return ("draft-wire-1",)

    class SelectTool:
        _selected_draft_wire_hit = hit

        @staticmethod
        def _locked_layer_for_hit(_hit):
            return None

        @staticmethod
        def _connection_item_for_hit(_hit):
            return item

    class Manager:
        selection_manager = Selection()

        @staticmethod
        def get_tool(tool_id):
            assert tool_id == "select"
            return SelectTool()

    canvas.tool_manager = Manager()
    assert canvas._selected_draft_wire_item() == (item, "draft-wire-1")

    SelectTool._selected_draft_wire_hit = None
    assert canvas._selected_draft_wire_item() is None

    SelectTool._selected_draft_wire_hit = hit
    Manager.selection_manager.get_selected_ids = lambda **_: ("draft-wire-1", "draft-wire-2")
    assert canvas._selected_draft_wire_item() is None

    Manager.selection_manager.get_selected_ids = lambda **_: ("draft-wire-1",)
    SelectTool._locked_layer_for_hit = staticmethod(lambda _hit: ("layer-protection", "locked"))
    assert canvas._selected_draft_wire_item() is None

def test_pt_cvt_palette_drop_starts_shunt_without_shift_insertion_intent(canvas):
    from types import SimpleNamespace

    calls = []
    semantic = SimpleNamespace(
        hit_target=SimpleNamespace(kind=SimpleNamespace(value="none"), core_connection_id=None),
        insertion_intent=False,
    )
    draft = SimpleNamespace(
        snapshot_values=lambda: {"primary_voltage_kv": 11.0, "secondary_voltage_v": 110.0},
        orientation=0.0,
    )
    creation_context = SimpleNamespace(active=True, require_draft=lambda: draft)

    class InsertionTool:
        def begin(self, *_args, **_kwargs):
            calls.append("begin")

        def insertion_target(self, _event):
            return {"closest_point": (10.0, 20.0)}

    insertion_tool = InsertionTool()
    canvas._palette_drag_equipment_type = "potential_transformer"
    canvas._adapt_palette_event = lambda _event: semantic
    canvas._request_pt_cvt_primary_configuration = lambda: {
        "primary_connection_arrangement": "PHASE_TO_PHASE",
        "primary_conductor_role_a": "A",
        "primary_conductor_role_b": "B",
    }
    canvas.tool_manager = SimpleNamespace(
        creation_context=creation_context,
        get_tool=lambda tool_id: insertion_tool if tool_id == "electrical-insertion" else None,
        begin_equipment_insertion=lambda *args, **kwargs: (calls.append(kwargs) or True),
    )

    assert canvas._begin_palette_insertion(object()) is True
    assert calls[0] == "begin"
    assert calls[1]["primary_connection_arrangement"] == "PHASE_TO_PHASE"
    assert calls[1]["primary_conductor_role_a"] == "A"
    assert calls[1]["primary_conductor_role_b"] == "B"



@pytest.mark.parametrize(
    ("initial_rotation", "operation", "expected_rotation", "expected_anchor"),
    [
        (270.0, "rotate_cw", 0.0, (110.0, 200.0)),
        (0.0, "rotate_ccw", 270.0, (100.0, 190.0)),
    ],
)
def test_committed_symbol_rotation_persists_orientation_without_moving_node_or_terminal(
    canvas, monkeypatch, initial_rotation, operation, expected_rotation, expected_anchor
):
    from types import SimpleNamespace

    from core.application.services.sld_endpoint_geometry import transform_presentation_anchor
    from ui.equipment.symbol.symbol_base import SymbolBase

    source = SymbolBase("symbol-1", "breaker", rotation=initial_rotation)
    node = SimpleNamespace(
        node_id="node-1",
        x=100.0,
        y=200.0,
        presentation=source,
    )
    item = SimpleNamespace(object_id="equipment-1", symbol_instance=source)
    updates = []
    canvas.controller = FakeController()
    canvas.sld_controller = SimpleNamespace(
        active_document=SimpleNamespace(model=object()),
        set_node_presentation=lambda node_id, presentation: updates.append(
            (node_id, presentation)
        ),
    )
    monkeypatch.setattr(canvas, "_selected_draft_equipment", lambda: None)
    monkeypatch.setattr(canvas, "_selected_presentation_node", lambda: (node, item))
    monkeypatch.setattr(canvas, "_refresh_contextual_tool_strip", lambda: None)

    assert canvas._apply_contextual_symbol_action(operation) is True
    assert len(updates) == 1
    assert updates[0][0] == "node-1"
    presentation = updates[0][1].to_dict()
    assert presentation["rotation"] == expected_rotation
    assert (node.x, node.y) == (100.0, 200.0)
    assert source.rotation == initial_rotation
    assert transform_presentation_anchor(
        (node.x, node.y), (10.0, 0.0), presentation
    ) == expected_anchor
