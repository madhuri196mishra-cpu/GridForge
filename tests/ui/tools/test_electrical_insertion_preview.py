from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

from core.application.services.insertion_contract import INSERTION_CONTRACTS
from ui.canvas.canvas_hit import CanvasHitTarget
from ui.canvas.symbol_preview_item import SymbolPreviewItem
from ui.core.qt import QApplication, QGraphicsEllipseItem, QGraphicsLineItem, QPointF, Qt
from ui.equipment.symbol.symbol_definition import SymbolDefinition
from ui.tools.electrical_insertion_tool import ElectricalInsertionTool
from ui.tools.endpoint_identity_adapter import EndpointIdentityAdapter


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance()
    return app if app is not None else QApplication([])


class RecordingPainter:
    def __init__(self):
        self.brush = None
        self.pen = None

    def setRenderHint(self, *_args):
        pass

    def setBrush(self, brush):
        self.brush = brush

    def setFont(self, *_args):
        pass

    def setPen(self, pen):
        self.pen = pen

    def drawLine(self, *_args):
        pass


class FakePreviewLayer:
    def __init__(self):
        self.items = {}

    def clear_owner(self, owner):
        self.items.pop(owner, None)

    def add_items_for_owner(self, owner, items):
        self.items[owner] = tuple(items)


class FakeSymbolRegistry:
    def __init__(self, definition):
        self.definition = definition

    def require(self, _equipment_type):
        return self.definition


def _breaker_definition():
    return SymbolDefinition(
        symbol_id="preview-breaker",
        display_name="Preview Breaker",
        width=20.0,
        height=12.0,
        terminal_anchors={"from": (-10.0, 0.0), "to": (10.0, 0.0)},
        primitives=({"kind": "line", "x1": -8.0, "y1": 0.0, "x2": 8.0, "y2": 0.0},),
    )


def test_insertion_symbol_preview_is_solid_and_translucent(qapp):
    definition = _breaker_definition()
    item = SymbolPreviewItem(
        definition,
        position=(15.0, 20.0),
        terminal_names=INSERTION_CONTRACTS["breaker"].terminal_mapping,
        element_type="breaker",
        preview_opacity=0.55,
    )

    painter = RecordingPainter()
    item.paint(painter, None)

    assert item.opacity() == pytest.approx(0.55)
    assert painter.brush.style() == Qt.BrushStyle.SolidPattern
    assert painter.pen.style() == Qt.PenStyle.SolidLine


def test_insertion_preview_has_translucent_route_halves_and_terminal_markers(qapp):
    definition = _breaker_definition()
    layer = FakePreviewLayer()
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
        preview_layer=layer,
        symbol_registry=FakeSymbolRegistry(definition),
    )
    tool.begin("breaker", orientation=0.0)
    target = {
        "closest_point": (15.0, 20.0),
        "source": (0.0, 20.0),
        "target": (30.0, 20.0),
        "route": ((10.0, 20.0), (20.0, 20.0)),
        "segment_index": 1,
    }

    tool._show_preview(target)

    items = layer.items[tool._preview_owner]
    lines = [item for item in items if isinstance(item, QGraphicsLineItem)]
    markers = [item for item in items if isinstance(item, QGraphicsEllipseItem)]
    symbols = [item for item in items if isinstance(item, SymbolPreviewItem)]

    assert len(lines) == 6
    assert all(item.pen().style() == Qt.PenStyle.SolidLine for item in lines)
    assert all(item.opacity() == pytest.approx(0.62) for item in lines)
    assert len(markers) == 2
    assert all(item.pen().style() == Qt.PenStyle.SolidLine for item in markers)
    assert all(item.opacity() == pytest.approx(0.78) for item in markers)
    assert len(symbols) == 1
    assert symbols[0].opacity() == pytest.approx(0.55)
    assert all(item.zValue() > symbols[0].zValue() for item in markers)

    marker_centers = {
        (
            round(item.rect().center().x(), 6),
            round(item.rect().center().y(), 6),
        )
        for item in markers
    }
    assert marker_centers == {(5.0, 20.0), (25.0, 20.0)}



def test_insertion_preview_owner_is_cleared_on_cancel_and_deactivation(qapp):
    definition = _breaker_definition()
    layer = FakePreviewLayer()
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
        preview_layer=layer,
        symbol_registry=FakeSymbolRegistry(definition),
    )
    tool.begin("breaker")
    target = {
        "closest_point": (15.0, 20.0),
        "source": (0.0, 20.0),
        "target": (30.0, 20.0),
        "route": ((10.0, 20.0), (20.0, 20.0)),
        "segment_index": 1,
    }

    tool._show_preview(target)
    assert layer.items[tool._preview_owner]
    tool.on_cancel()
    assert tool._preview_owner not in layer.items

    tool._show_preview(target)
    assert layer.items[tool._preview_owner]
    tool.on_deactivate()
    assert tool._preview_owner not in layer.items


def _ct_definition():
    return SymbolDefinition(
        symbol_id="preview-current-transformer",
        display_name="Preview Current Transformer",
        width=56.0,
        height=40.0,
        terminal_anchors={"P1": (-28.0, -10.0), "P2": (28.0, -10.0), "S1": (-28.0, 10.0), "S2": (28.0, 10.0)},
        primitives=({"kind": "circle", "cx": 0, "cy": 0, "r": 12},),
    )


def test_current_transformer_series_preview_uses_only_primary_terminal_anchors(qapp):
    definition = _ct_definition()
    layer = FakePreviewLayer()
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
        preview_layer=layer,
        symbol_registry=FakeSymbolRegistry(definition),
    )
    tool.begin("current_transformer", orientation=0.0)
    target = {
        "closest_point": (50.0, 20.0),
        "source": (0.0, 20.0),
        "target": (100.0, 20.0),
        "route": ((25.0, 20.0), (75.0, 20.0)),
        "segment_index": 1,
    }

    tool._show_preview(target)

    items = layer.items[tool._preview_owner]
    markers = [item for item in items if isinstance(item, QGraphicsEllipseItem)]
    symbols = [item for item in items if isinstance(item, SymbolPreviewItem)]
    assert len(markers) == 2
    assert len(symbols) == 1
    assert {
        (round(item.rect().center().x(), 6), round(item.rect().center().y(), 6))
        for item in markers
    } == {(22.0, 10.0), (78.0, 10.0)}


def test_current_transformer_insertion_feedback_explains_series_and_secondary_boundary(qapp):
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    tool.begin("current_transformer")
    message = tool._success_feedback("CT-001")
    assert "P1-P2" in message
    assert "S1/S2" in message
    assert "measurement wiring" in message


def test_breaker_insertion_feedback_explains_connection_split(qapp):
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    tool.begin("breaker")
    message = tool._success_feedback("CB-001")
    assert "two independently addressable connections" in message


def test_series_insertion_application_error_retains_preview_for_retry(qapp):
    from core.application.errors import ExecutionError

    messages = []
    layer = FakePreviewLayer()
    controller = SimpleNamespace(show_status_message=messages.append)
    tool = ElectricalInsertionTool(
        controller=controller,
        application=object(),
        selection_manager=object(),
        snap_system=object(),
        preview_layer=layer,
        symbol_registry=FakeSymbolRegistry(_breaker_definition()),
    )
    tool.begin("breaker", orientation=0.0)
    tool.activate()
    target = {
        "connection_id": "wire-1",
        "closest_point": (15.0, 20.0),
        "source": (0.0, 20.0),
        "target": (30.0, 20.0),
        "route": ((10.0, 20.0), (20.0, 20.0)),
        "segment_index": 1,
        "route_geometry": {
            "presentation_id": "presentation-wire-1",
            "core_connection_id": "wire-1",
            "source_endpoint": {"node_id": "BUS-A", "terminal_role": "terminal"},
            "target_endpoint": {"node_id": "BUS-B", "terminal_role": "terminal"},
            "source": (0.0, 20.0),
            "target": (30.0, 20.0),
            "points": ((10.0, 20.0), (20.0, 20.0)),
            "route_ownership": "engineer",
            "routing_mode": "orthogonal",
        },
    }
    tool._resolve_target = lambda _event: target
    tool.execute_command = lambda _command: (_ for _ in ()).throw(
        ExecutionError(code="INSERTION_REJECTED", message="terminal mapping rejected")
    )

    handled = tool.on_mouse_release(SimpleNamespace())

    assert handled is False
    assert tool._equipment_type == "breaker"
    assert tool._target is not None
    assert tool._target["connection_id"] == "wire-1"
    assert tool._preview_owner in layer.items
    assert messages and "preview retained" in messages[-1]
    assert "terminal mapping rejected" in messages[-1]

def test_pt_cvt_shunt_snap_uses_exact_equipment_terminal_hit(qapp, monkeypatch):
    class RecordingSnapSystem:
        tolerance = 9.0

        def __init__(self):
            self.call = None

        def snap_equipment_terminal(self, position, **kwargs):
            self.call = (position, kwargs)
            return SimpleNamespace(position=QPointF(12.0, 18.0))

    snap_system = RecordingSnapSystem()
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=snap_system,
    )
    endpoint = object()
    monkeypatch.setattr(
        EndpointIdentityAdapter,
        "from_snap_result",
        staticmethod(lambda _result: endpoint),
    )
    hit = CanvasHitTarget.terminal(
        ("PT-001", "H1"),
        "equipment_terminal",
        equipment_id="PT-001",
        terminal_id="PT-001:H1",
        terminal_role="H1",
    )
    event = SimpleNamespace(
        scene_position=QPointF(12.0, 18.0),
        presentation_hit=hit,
        endpoint_snap_tolerance_scene=4.5,
    )

    resolved = tool._snap_shunt_endpoint(event)

    assert resolved == (endpoint, (12.0, 18.0))
    assert snap_system.call[1] == {
        "equipment_id": "PT-001",
        "terminal_role": "H1",
        "terminal_id": "PT-001:H1",
        "object_tolerance": 4.5,
    }


def test_pt_cvt_shunt_bus_hit_is_constrained_to_the_hit_bus_and_attachment(qapp, monkeypatch):
    class RecordingSnapSystem:
        tolerance = 8.0

        def __init__(self):
            self.call = None

        def snap_bus_attachment(self, position, **kwargs):
            self.call = (position, kwargs)
            return SimpleNamespace(position=QPointF(20.0, 30.0))

    snap_system = RecordingSnapSystem()
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=snap_system,
    )
    endpoint = object()
    monkeypatch.setattr(
        EndpointIdentityAdapter,
        "from_snap_result",
        staticmethod(lambda _result: endpoint),
    )
    hit = SimpleNamespace(
        kind=SimpleNamespace(value="node"),
        object_id="BUS-001",
        attachment_id="ATTACH-02",
    )
    event = SimpleNamespace(
        scene_position=QPointF(20.0, 30.0),
        presentation_hit=hit,
        insertion_tolerance_scene=3.0,
    )

    resolved = tool._snap_shunt_endpoint(event)

    assert resolved == (endpoint, (20.0, 30.0))
    assert snap_system.call[1] == {
        "bus_id": "BUS-001",
        "attachment_id": "ATTACH-02",
        "object_tolerance": 3.0,
    }


def test_pt_cvt_shunt_release_rejects_changed_endpoint_identity(qapp):
    messages = []
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    pressed_endpoint = object()
    released_endpoint = object()
    tool._pending_shunt_endpoint = (pressed_endpoint, (10.0, 20.0))
    tool._snap_shunt_endpoint = lambda _event: (released_endpoint, (10.0, 20.0))
    tool._show_shunt_preview = lambda *_args: None
    tool._report_feedback = messages.append

    handled = tool._on_shunt_mouse_release(SimpleNamespace())

    assert handled is False
    assert tool._pending_shunt_endpoint is None
    assert tool._shunt_endpoint_a is None
    assert messages and "selection changed before release" in messages[-1]



def test_pt_cvt_shunt_application_error_retains_complete_preview_for_retry(qapp, monkeypatch):
    from core.application.errors import ValidationError
    import ui.tools.electrical_insertion_tool as insertion_module

    messages = []
    preview_positions = []
    endpoint_a = object()
    endpoint_b = object()
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(active_layer_id="layer-1"),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    tool.begin(
        "potential_transformer",
        creation_parameters={"primary_voltage_kv": 33.0, "secondary_voltage_v": 110.0},
        primary_connection_arrangement="PHASE_TO_PHASE",
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    tool._shunt_position = (40.0, 50.0)
    tool._shunt_endpoint_a = endpoint_a
    tool._shunt_endpoint_a_position = (10.0, 50.0)
    tool._terminal_anchors = lambda: {"primary_a": (-10.0, 0.0), "primary_b": (10.0, 0.0)}
    tool.execute_command = lambda _command: (_ for _ in ()).throw(
        ValidationError(
            code="SHUNT_PRIMARY_PHASE_MAPPING_INVALID",
            message="The selected endpoints do not carry the configured conductors.",
        )
    )
    tool._show_shunt_preview = lambda position=None: preview_positions.append(position)
    tool._report_feedback = messages.append
    monkeypatch.setattr(
        insertion_module,
        "AttachVoltageInstrumentShuntCommand",
        lambda **kwargs: SimpleNamespace(**kwargs),
    )

    handled = tool._commit_shunt(endpoint_b, (90.0, 50.0))

    assert handled is False
    assert tool._equipment_type == "potential_transformer"
    assert tool._shunt_position == (40.0, 50.0)
    assert tool._shunt_endpoint_a is endpoint_a
    assert preview_positions == [(90.0, 50.0)]
    assert messages
    assert "preview retained" in messages[-1]
    assert "do not carry the configured conductors" in messages[-1]


def test_series_insertion_command_construction_error_is_reported_without_escaping_qt(qapp, monkeypatch):
    import ui.tools.electrical_insertion_tool as insertion_module

    messages = []
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(show_status_message=messages.append),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
        symbol_registry=FakeSymbolRegistry(_breaker_definition()),
    )
    tool.begin("breaker", orientation=0.0)
    tool.activate()
    tool._terminal_anchors = lambda: {"from": (-10.0, 0.0), "to": (10.0, 0.0)}
    tool._resolve_target = lambda _event: {
        "connection_id": "wire-1",
        "closest_point": (15.0, 20.0),
        "segment_index": 1,
        "route_geometry": {},
    }

    def reject_command_construction(**_kwargs):
        raise ValueError("route snapshot is stale")

    monkeypatch.setattr(
        insertion_module,
        "InsertEquipmentIntoConnectionCommand",
        reject_command_construction,
    )

    handled = tool.on_mouse_release(SimpleNamespace())

    assert handled is False
    assert tool._target is None
    assert messages
    assert "reselect a current wire segment" in messages[-1]
    assert "route snapshot is stale" in messages[-1]


def test_pt_cvt_shunt_tool_completes_two_endpoint_selection_without_series_wire_target(qapp):
    from core.application.commands.insertion_commands import AttachVoltageInstrumentShuntCommand
    from core.model.endpoint_reference import EndpointReference

    endpoint_a = EndpointReference.bus("bus-a", "attachment-a")
    endpoint_b = EndpointReference.bus("bus-b", "attachment-b")
    selected = []
    executed = []
    messages = []
    definition = SymbolDefinition(
        symbol_id="preview-pt",
        display_name="Preview PT",
        width=24.0,
        height=18.0,
        terminal_anchors={"primary_a": (-12.0, 0.0), "primary_b": (12.0, 0.0)},
        primitives=({"kind": "line", "x1": -8.0, "y1": 0.0, "x2": 8.0, "y2": 0.0},),
    )
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(
            active_layer_id="engineering-layer",
            show_status_message=messages.append,
        ),
        application=object(),
        selection_manager=SimpleNamespace(select_single=selected.append),
        snap_system=object(),
        symbol_registry=FakeSymbolRegistry(definition),
    )
    tool.begin(
        "potential_transformer",
        equipment_id="PT-SHUNT-01",
        creation_parameters={"primary_voltage_kv": 33.0, "secondary_voltage_v": 110.0},
        primary_connection_arrangement="PHASE_TO_PHASE",
        primary_conductor_role_a="A",
        primary_conductor_role_b="B",
    )
    tool.activate()
    tool._resolve_shunt_placement = lambda _event: {
        "closest_point": (50.0, 40.0),
        "insertion_mode": "SHUNT_PRIMARY",
    }
    tool._snap_shunt_endpoint = lambda event: (
        (endpoint_a, (10.0, 40.0))
        if event.endpoint_key == "A"
        else (endpoint_b, (90.0, 40.0))
    )
    tool._show_shunt_preview = lambda *_args: None

    def execute(command):
        executed.append(command)
        assert isinstance(command, AttachVoltageInstrumentShuntCommand)
        return SimpleNamespace(
            success=True,
            metadata={"equipment_id": "PT-SHUNT-01"},
            message="",
        )

    tool.execute_command = execute

    placement = SimpleNamespace(endpoint_key="placement")
    first = SimpleNamespace(endpoint_key="A")
    second = SimpleNamespace(endpoint_key="B")

    assert tool.on_mouse_press(placement) is True
    assert tool.on_mouse_release(placement) is True
    assert tool.on_mouse_press(first) is True
    assert tool.on_mouse_release(first) is True
    assert tool.on_mouse_press(second) is True
    assert tool.on_mouse_release(second) is True

    assert len(executed) == 1
    payload = executed[0].payload
    assert payload["primary_endpoint_a"] is endpoint_a
    assert payload["primary_endpoint_b"] is endpoint_b
    assert payload["insertion_position"] == (50.0, 40.0)
    assert payload["layer_id"] == "engineering-layer"
    assert payload["primary_connection_arrangement"] == "PHASE_TO_PHASE"
    assert payload["primary_conductor_role_a"] == "A"
    assert payload["primary_conductor_role_b"] == "B"
    assert selected == ["PT-SHUNT-01"]
    assert tool._shunt_position is None
    assert tool._shunt_endpoint_a is None
    assert any("attached in shunt" in message for message in messages)



def test_unsuccessful_insertion_result_targets_the_exact_wire_diagnostic(qapp):
    targeted = []
    messages = []
    controller = SimpleNamespace(
        show_status_message=messages.append,
        show_targeted_diagnostic=lambda message, identity, domain: targeted.append(
            (message, identity, domain)
        ),
    )
    tool = ElectricalInsertionTool(
        controller=controller,
        application=object(),
        selection_manager=object(),
        snap_system=object(),
        preview_layer=FakePreviewLayer(),
        symbol_registry=FakeSymbolRegistry(_breaker_definition()),
    )
    tool.begin("breaker", orientation=0.0)
    tool.activate()
    target = {
        "connection_id": "wire-42",
        "closest_point": (15.0, 20.0),
        "source": (0.0, 20.0),
        "target": (30.0, 20.0),
        "route": ((10.0, 20.0), (20.0, 20.0)),
        "segment_index": 1,
        "route_geometry": {
            "presentation_id": "presentation-wire-42",
            "core_connection_id": "wire-42",
            "source_endpoint": {"node_id": "BUS-A", "terminal_role": "terminal"},
            "target_endpoint": {"node_id": "BUS-B", "terminal_role": "terminal"},
            "source": (0.0, 20.0),
            "target": (30.0, 20.0),
            "points": ((10.0, 20.0), (20.0, 20.0)),
            "route_ownership": "engineer",
            "routing_mode": "orthogonal",
        },
    }
    tool._terminal_anchors = lambda: {"from": (-10.0, 0.0), "to": (10.0, 0.0)}
    tool._resolve_target = lambda _event: target
    tool.execute_command = lambda _command: SimpleNamespace(
        success=False,
        message="INSERTION_TERMINAL_CONNECTION_FAILED: terminal line is occupied.",
        metadata={},
    )

    assert tool.on_mouse_release(SimpleNamespace()) is False
    assert tool._target is not None
    assert tool._target["connection_id"] == "wire-42"
    assert len(targeted) == 1
    assert targeted[0][1:] == ("wire-42", "connection")
    assert "terminal line is occupied" in targeted[0][0]
    assert messages == []



def test_pt_cvt_shunt_rejection_targets_canonical_terminal_from_error_details(qapp):
    targeted = []
    messages = []
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(
            show_status_message=messages.append,
            show_targeted_diagnostic=lambda message, identity, domain: targeted.append(
                (message, identity, domain)
            ),
        ),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    tool._report_shunt_rejection(
        "PT/CVT shunt attachment was not committed: primary wiring failed.",
        SimpleNamespace(is_terminal=True, equipment_id="BUS-END-02", terminal_role="B"),
        error=SimpleNamespace(details={
            "equipment_id": "PT-009",
            "terminal_role": "H2",
        }),
    )

    assert targeted == [
        (
            "PT/CVT shunt attachment was not committed: primary wiring failed.",
            ("PT-009", "H2"),
            "terminal",
        )
    ]
    assert messages == []


def test_pt_cvt_shunt_rejection_uses_selected_terminal_when_error_has_no_terminal_details(qapp):
    targeted = []
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(
            show_targeted_diagnostic=lambda message, identity, domain: targeted.append(
                (message, identity, domain)
            ),
        ),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    from core.model import EndpointReference, EquipmentType

    selected_endpoint = EndpointReference.terminal(
        equipment_type=EquipmentType.PT,
        equipment_id="PT-010",
        terminal_role="H1",
    )

    tool._report_shunt_rejection(
        "PT/CVT shunt attachment failed.",
        selected_endpoint,
    )

    assert targeted == [
        ("PT/CVT shunt attachment failed.", ("PT-010", "H1"), "terminal")
    ]



def test_pt_cvt_shunt_rejection_targets_canonical_bus_attachment(qapp):
    from core.model import EndpointReference

    targeted = []
    messages = []
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(
            show_status_message=messages.append,
            show_targeted_diagnostic=lambda message, identity, domain: targeted.append(
                (message, identity, domain)
            ),
        ),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )
    endpoint = EndpointReference.bus("BUS-021", "attachment-3")

    tool._report_shunt_rejection(
        "PT/CVT shunt attachment failed at the selected Bus endpoint.",
        endpoint,
    )

    assert targeted == [
        (
            "PT/CVT shunt attachment failed at the selected Bus endpoint.",
            endpoint,
            "bus_attachment",
        )
    ]
    assert messages == []


def test_pt_cvt_shunt_rejection_prefers_structured_bus_attachment_details(qapp):
    from core.model import EndpointReference

    targeted = []
    tool = ElectricalInsertionTool(
        controller=SimpleNamespace(
            show_targeted_diagnostic=lambda message, identity, domain: targeted.append(
                (message, identity, domain)
            ),
        ),
        application=object(),
        selection_manager=object(),
        snap_system=object(),
    )

    tool._report_shunt_rejection(
        "PT/CVT shunt attachment rejected.",
        EndpointReference.bus("BUS-021", "attachment-1"),
        error=SimpleNamespace(details={
            "bus_id": "BUS-044",
            "attachment_id": "attachment-5",
        }),
    )

    assert targeted == [
        (
            "PT/CVT shunt attachment rejected.",
            EndpointReference.bus("BUS-044", "attachment-5"),
            "bus_attachment",
        )
    ]
