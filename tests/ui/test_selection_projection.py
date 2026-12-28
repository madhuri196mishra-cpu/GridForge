# ============================================================
# GridForge V2
# File: tests/ui/test_selection_projection.py
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from types import SimpleNamespace

from ui.canvas.mouse_event_adapter import MouseEventAdapter
from ui.core.qt import QPointF, QGraphicsItem, QTransform
from ui.core.selection_manager import SelectionManager
from ui.projection.selection_projection_coordinator import SelectionProjectionCoordinator
from core.application.events import (
    ElementRemoved,
    ElementUpdated,
    MeasurementChannelChanged,
    NetworkChanged,
    NetworkCommitted,
)
from core.application.read_models import ElementReadModel, NetworkReadModel


class _FakeMouseEvent:
    def __init__(self, position: QPointF, *, button=1, buttons=1, modifiers=0):
        self._position = position
        self._button = button
        self._buttons = buttons
        self._modifiers = modifiers

    def position(self):
        return self._position

    def button(self):
        return self._button

    def buttons(self):
        return self._buttons

    def modifiers(self):
        return self._modifiers


class _FakeView:
    def mapToScene(self, position):
        return QPointF(position.x(), position.y())

    def viewportTransform(self):
        return QTransform()


class _FakeItem:
    def __init__(self, object_id=None, parent=None, selectable=True):
        self.object_id = object_id
        self._parent = parent
        self._selectable = selectable

    def parentItem(self):
        return self._parent

    def isVisible(self):
        return True

    def isEnabled(self):
        return True

    def flags(self):
        return QGraphicsItem.GraphicsItemFlag.ItemIsSelectable if self._selectable else QGraphicsItem.GraphicsItemFlag(0)


class _FakeScene:
    def __init__(self, items):
        self._items = items

    def itemAt(self, x, y, transform=None):
        return self._items[0] if self._items else None


class _FakeSignal:
    def __init__(self):
        self.handlers = []

    def connect(self, handler):
        self.handlers.append(handler)

    def disconnect(self, handler):
        self.handlers.remove(handler)

    def emit(self, value):
        for handler in tuple(self.handlers):
            handler(value)


class _FakeBus:
    def __init__(self):
        self.subscriptions = []

    def subscribe(self, event_type, handler):
        self.subscriptions.append((event_type, handler))

    def unsubscribe(self, event_type, handler):
        self.subscriptions.remove((event_type, handler))


class _FakePanel:
    def __init__(self):
        self.target = None

    def set_target(self, target):
        self.target = target

    def clear_target(self):
        self.target = None


def _element(object_id="bus-1"):
    return ElementReadModel(
        object_id=object_id,
        element_type="BUS",
        labels={"name": "Bus 1"},
        connectivity_refs=(),
        attributes={"nominal_voltage_kv": 11.0, "in_service": True},
    )


def test_mouse_adapter_maps_scene_and_resolves_decorative_child():
    selectable = _FakeItem("bus-1", selectable=True)
    decorative = _FakeItem(parent=selectable, selectable=False)
    scene = _FakeScene([decorative])
    adapter = MouseEventAdapter(view=_FakeView(), scene=scene)

    event = adapter.adapt(_FakeMouseEvent(QPointF(2, 3), button=1, buttons=1, modifiers=7))

    assert event.position == QPointF(2, 3)
    assert event.scene_position == QPointF(2, 3)
    assert event.object_id == "bus-1"
    assert event.button == 1
    assert event.buttons == 1
    assert event.modifiers == 7


def test_mouse_adapter_preserves_empty_canvas_as_none():
    adapter = MouseEventAdapter(view=_FakeView(), scene=_FakeScene([]))
    event = adapter.adapt(_FakeMouseEvent(QPointF(2, 3)))
    assert event.object_id is None


def test_selection_manager_emits_changed_and_cleared():
    manager = SelectionManager()
    changed = []
    cleared = []
    manager.selection_changed.connect(changed.append)
    manager.selection_cleared.connect(lambda: cleared.append(True))

    manager.select_single("bus-1")
    manager.add_to_selection("bus-2")
    manager.clear()

    assert changed == [("bus-1",), ("bus-1", "bus-2"), ()]
    assert cleared == [True]


def test_selection_projection_reads_through_application():
    manager = SelectionManager()
    bus = _element()
    network = NetworkReadModel(elements=(bus,))
    bus_service = _FakeBus()
    app = SimpleNamespace(
        event_bus=bus_service,
        read_network=lambda: network,
        read_element=lambda element_type, object_id: bus if (element_type, object_id) == ("BUS", "bus-1") else None,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single("bus-1")

    assert panel.target is not None
    assert panel.target.object_id == "bus-1"
    assert panel.target.display_type == "BUS"

    for event_type, handler in bus_service.subscriptions:
        if event_type is ElementUpdated:
            handler(ElementUpdated(element_id="bus-1", element_type="BUS"))
            break
    assert panel.target.object_id == "bus-1"

    coordinator.dispose()


def test_selection_projection_clears_entire_additive_selection_when_any_element_is_removed():
    manager = SelectionManager()
    bus = _element("bus-1")
    network = NetworkReadModel(elements=(bus,))
    app = SimpleNamespace(
        read_network=lambda: network,
        read_element=lambda element_type, object_id: bus if object_id == "bus-1" else None,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single("bus-1")
    manager.add_to_selection("bus-2")
    assert manager.get_selected_ids() == ("bus-1", "bus-2")

    coordinator.refresh(ElementRemoved(element_id="bus-2", element_type="BUS"))

    assert manager.get_selected_ids() == ()
    assert panel.target is None
    coordinator.dispose()


def test_selection_projection_resolves_draft_from_authoritative_draft_network():
    manager = SelectionManager()
    network = NetworkReadModel(elements=())
    bus_service = _FakeBus()
    draft = {
        "draft_id": "transformer-draft-1",
        "equipment_type": "transformer",
        "display_name": "Transformer",
        "terminal_contract": ("FROM", "TO"),
        "engineering_data": {"r": 0.01, "x": 0.05},
        "endpoints": {},
        "placement": [120.0, 80.0],
        "presentation": {},
        "validation_state": {"valid": False, "errors": ("configuration incomplete",)},
    }
    app = SimpleNamespace(
        event_bus=bus_service,
        read_network=lambda: network,
        read_element=lambda element_type, object_id: None,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (draft,), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single("transformer-draft-1")

    assert panel.target is not None
    assert panel.target.object_id == "transformer-draft-1"
    assert panel.target.identity_kind == "draft"
    assert panel.target.placement == (120.0, 80.0)
    assert panel.target.engineering_parameters

    coordinator.dispose()


def test_mouse_adapter_preserves_terminal_selection_identity():
    terminal = _FakeItem("__gf_terminal_point__:tp-1", selectable=True)
    terminal.terminal_selection_kind = "terminal_point"
    adapter = MouseEventAdapter(view=_FakeView(), scene=_FakeScene([terminal]))

    event = adapter.adapt(_FakeMouseEvent(QPointF(2, 3)))

    assert event.presentation_hit.kind.value == "terminal"
    assert event.presentation_hit.object_id == "__gf_terminal_point__:tp-1"
    assert event.presentation_hit.terminal_kind == "terminal_point"


def test_selection_projection_reads_selected_terminal_point_from_application():
    manager = SelectionManager()
    inventory = SimpleNamespace(
        terminal_blocks=({"id": "tb-1", "tag": "TB-101", "panel_id": "PANEL-1",
                          "location": "MCC-1", "terminal_count": 1},),
        terminal_points=({"id": "tp-1", "terminal_block_id": "tb-1",
                          "terminal_number": "1", "designation": "X1:1",
                          "manufacturer_designation": "S1", "function": "CT_SECONDARY",
                          "side": "FIELD"},),
    )
    app = SimpleNamespace(
        read_instrumentation_wiring=lambda: inventory,
        read_element=lambda element_type, object_id: None,
        read_network=lambda: NetworkReadModel(elements=()),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single("__gf_terminal_point__:tp-1", domain=manager.TERMINAL)

    assert panel.target is not None
    assert panel.target.identity_kind == "terminal_point"
    assert panel.target.object_id == "tp-1"
    assert panel.target.display_type == "TERMINAL_POINT"
    assert "Designation: X1:1" in panel.target.labels
    assert "Manufacturer: S1" in panel.target.labels
    assert panel.target.attributes["function"] == "CT_SECONDARY"
    coordinator.dispose()

def test_selection_projection_inspects_canonical_equipment_terminal_identity():
    manager = SelectionManager()
    bus = ElementReadModel(
        object_id="bus-1",
        element_type="BUS",
        labels={"name": "Bus 1"},
        connectivity_refs=("terminal-a-id",),
        attributes={
            "nominal_voltage_kv": 11.0,
            "in_service": True,
            "terminal_inventory": ({
                "terminal_id": "terminal-a-id",
                "terminal_role": "A",
                "endpoint_id": "junction-1",
                "phase": "A",
            },),
            "terminal_connectivity": (("A", "junction-1"),),
        },
    )
    network = NetworkReadModel(elements=(bus,))
    app = SimpleNamespace(
        read_network=lambda: network,
        read_element=lambda element_type, object_id: bus
        if (element_type, object_id) == ("BUS", "bus-1") else None,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single(("bus-1", "A"), domain=manager.TERMINAL)

    assert panel.target is not None
    assert panel.target.identity_kind == "equipment_terminal"
    assert panel.target.object_id == "bus-1"
    assert panel.target.display_type == "EQUIPMENT_TERMINAL"
    assert panel.target.attributes["terminal_id"] == "terminal-a-id"
    assert panel.target.attributes["terminal_role"] == "A"
    assert panel.target.attributes["endpoint_id"] == "junction-1"
    assert panel.target.attributes["connectivity_reference_status"] == "available"
    assert panel.target.status == "connected"
    assert "Connected endpoint(s): junction-1" in panel.target.labels
    assert "Phase: A" in panel.target.labels
    coordinator.dispose()


def test_selection_projection_scopes_protection_bindings_to_exact_equipment_terminal():
    manager = SelectionManager()
    element = ElementReadModel(
        object_id="ct-1",
        element_type="CURRENT_TRANSFORMERS",
        labels={"name": "Feeder CT"},
        connectivity_refs=(),
        attributes={
            "canonical_equipment_type": "ct",
            "terminal_inventory": (
                {"terminal_id": "ct-s1", "terminal_role": "S1", "endpoint_id": "junction-1"},
                {"terminal_id": "ct-s2", "terminal_role": "S2", "endpoint_id": "junction-2"},
            ),
            "terminal_connectivity": (("S1", "junction-1"), ("S2", "junction-2")),
        },
    )
    channels = (
        SimpleNamespace(
            channel_id="channel-s1", name="CT S1", source_id="ct-1",
            source_equipment_type="current_transformers",
            source_terminal_reference={"terminal_role": "S1"},
            signal_type="CURRENT", phase="A", unit="A",
        ),
        SimpleNamespace(
            channel_id="channel-s2", name="CT S2", source_id="ct-1",
            source_equipment_type="current_transformers",
            source_terminal_reference={"terminal_role": "S2"},
            signal_type="CURRENT", phase="A", unit="A",
        ),
    )
    bindings = (
        SimpleNamespace(
            binding_id="binding-s1", protection_element_id="oc-1",
            source_equipment_id="ct-1", instrument_id="ct-1",
            channel_id="channel-s1", relay_input_id="relay-1:IA",
            measurement_type="CURRENT", phase_or_sequence="A",
            electrical_side="SECONDARY",
            source_endpoint_reference={
                "kind": "terminal", "object_id": "ct-1",
                "equipment_type": "ct", "terminal_role": "S1",
            },
        ),
        SimpleNamespace(
            binding_id="binding-s2", protection_element_id="oc-2",
            source_equipment_id="ct-1", instrument_id="ct-1",
            channel_id="channel-s2", relay_input_id="relay-2:IA",
            measurement_type="CURRENT", phase_or_sequence="A",
            electrical_side="SECONDARY",
            source_endpoint_reference={
                "kind": "terminal", "object_id": "ct-1",
                "equipment_type": "ct", "terminal_role": "S2",
            },
        ),
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(element,)),
        read_element=lambda element_type, object_id: element,
        read_measurement_channel_configurations=lambda: channels,
        read_protection_measurement_bindings=lambda: bindings,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single(("ct-1", "S1"), domain=manager.TERMINAL)
    assert panel.target is not None
    assert tuple(
        item["binding_id"]
        for item in panel.target.attributes["protection_measurement_bindings"]
    ) == ("binding-s1",)

    manager.select_single(("ct-1", "S2"), domain=manager.TERMINAL)
    assert panel.target is not None
    assert tuple(
        item["binding_id"]
        for item in panel.target.attributes["protection_measurement_bindings"]
    ) == ("binding-s2",)
    coordinator.dispose()


def test_selection_projection_resolves_terminal_peer_equipment_from_simple_wire_read_model():
    manager = SelectionManager()
    selected = ElementReadModel(
        object_id="bus-1", element_type="BUSES", labels={"name": "Bus 1"},
        connectivity_refs=("terminal-a",),
        attributes={
            "canonical_equipment_type": "bus",
            "terminal_inventory": ({
                "terminal_id": "terminal-a", "terminal_role": "A",
                "endpoint_id": "endpoint-bus-2",
            },),
            "terminal_connectivity": (("A", "endpoint-bus-2"),),
        },
    )
    peer = ElementReadModel(
        object_id="bus-2", element_type="BUSES", labels={"name": "Bus 2"},
        connectivity_refs=(), attributes={},
    )
    wire = SimpleNamespace(
        connection_id="wire-1",
        kind="SIMPLE_WIRE",
        endpoint_a={
            "kind": "terminal",
            "endpoint": {
                "kind": "terminal", "object_id": "bus-1",
                "equipment_type": "bus", "terminal_role": "A",
            },
        },
        endpoint_b={
            "kind": "bus",
            "endpoint": {
                "kind": "bus", "object_id": "bus-2",
                "attachment_id": "attachment-0",
            },
        },
    )
    network = NetworkReadModel(elements=(selected, peer), simple_wires=(wire,))
    app = SimpleNamespace(
        read_network=lambda: network,
        read_element=lambda element_type, object_id: selected
        if (element_type, object_id) == ("BUSES", "bus-1") else None,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single(("bus-1", "A"), domain=manager.TERMINAL)

    assert panel.target is not None
    assert panel.target.status == "connected"
    assert panel.target.attributes["connection_references"][0]["connection_id"] == "wire-1"
    assert panel.target.attributes["connected_equipment"][0]["equipment_id"] == "bus-2"
    assert "Connection: wire-1 · Bus 2 · attachment attachment-0" in panel.target.labels
    coordinator.dispose()


def test_selection_projection_does_not_infer_unconnected_from_missing_terminal_connectivity():
    manager = SelectionManager()
    bus = ElementReadModel(
        object_id="bus-1", element_type="BUSES", labels={"name": "Bus 1"},
        connectivity_refs=(),
        attributes={
            "canonical_equipment_type": "bus",
            "terminal_inventory": ({
                "terminal_id": "terminal-a", "terminal_role": "A",
                "endpoint_id": "junction-1",
            },),
        },
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(bus,)),
        read_element=lambda element_type, object_id: bus,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single(("bus-1", "A"), domain=manager.TERMINAL)

    assert panel.target is not None
    assert panel.target.status == "unknown"
    assert panel.target.attributes["connectivity_reference_status"] == "unavailable"
    assert panel.target.attributes["endpoint_id"] is None
    assert panel.target.attributes["inventory_endpoint_id"] == "junction-1"
    assert "Connectivity: unavailable" in panel.target.labels
    coordinator.dispose()


def test_selection_projection_fails_closed_for_ambiguous_equipment_terminal_role():
    manager = SelectionManager()
    bus = ElementReadModel(
        object_id="bus-1",
        element_type="BUS",
        labels={"name": "Bus 1"},
        connectivity_refs=("terminal-a-1", "terminal-a-2"),
        attributes={
            "terminal_inventory": (
                {"terminal_id": "terminal-a-1", "terminal_role": "A", "endpoint_id": None},
                {"terminal_id": "terminal-a-2", "terminal_role": "A", "endpoint_id": None},
            ),
        },
    )
    network = NetworkReadModel(elements=(bus,))
    app = SimpleNamespace(
        read_network=lambda: network,
        read_element=lambda element_type, object_id: bus,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single(("bus-1", "A"), domain=manager.TERMINAL)

    assert panel.target is None
    coordinator.dispose()



def test_selection_projection_fails_closed_when_equipment_owner_is_stale():
    manager = SelectionManager()
    stale_element = ElementReadModel(
        object_id="bus-stale",
        element_type="BUS",
        labels={"name": "Stale Bus"},
        connectivity_refs=(),
        attributes={
            "terminal_inventory": ({
                "terminal_id": "terminal-a",
                "terminal_role": "A",
                "endpoint_id": None,
            },),
        },
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=()),
        read_element=lambda element_type, object_id: stale_element,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single(("bus-stale", "A"), domain=manager.TERMINAL)

    assert panel.target is None
    assert manager.get_selected_ids(domain=manager.TERMINAL) == ()
    assert manager.get_selected_ids() == ()
    coordinator.dispose()


def test_selection_projection_removes_only_stale_terminal_from_mixed_selection():
    manager = SelectionManager()
    manager.select_single("node-1")
    manager.add_to_selection(("bus-stale", "A"), domain=manager.TERMINAL)
    node = ElementReadModel(
        object_id="node-1",
        element_type="BUS",
        labels={"name": "Bus 1"},
        connectivity_refs=(),
        attributes={"terminal_inventory": ()},
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(node,)),
        read_element=lambda element_type, object_id: (
            node if (element_type, object_id) == ("BUS", "node-1") else None
        ),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    coordinator.refresh()

    assert panel.target is not None
    assert panel.target.identity_kind == "element"
    assert panel.target.object_id == "node-1"
    assert manager.get_selected_ids(domain=manager.TERMINAL) == ()
    assert manager.get_selected_ids() == ("node-1",)
    coordinator.dispose()


def test_selection_projection_fails_closed_when_selected_terminal_role_is_missing():
    manager = SelectionManager()
    bus = ElementReadModel(
        object_id="bus-1",
        element_type="BUS",
        labels={"name": "Bus 1"},
        connectivity_refs=(),
        attributes={
            "terminal_inventory": ({
                "terminal_id": "terminal-b",
                "terminal_role": "B",
                "endpoint_id": None,
            },),
        },
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(bus,)),
        read_element=lambda element_type, object_id: bus,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single(("bus-1", "A"), domain=manager.TERMINAL)

    assert panel.target is None
    assert manager.get_selected_ids(domain=manager.TERMINAL) == ()
    assert manager.get_selected_ids() == ()
    coordinator.dispose()


def test_selection_projection_inspects_draft_equipment_terminal_by_draft_identity():
    manager = SelectionManager()
    app = SimpleNamespace(
    read_element=lambda *args, **kwargs: None,
        read_draft_network=lambda: {
            "equipment": ({
                "draft_id": "draft-breaker-1",
                "equipment_type": "breaker",
                "terminal_contract": ("A", "B"),
            },),
            "connections": (),
        },
        read_network=lambda: NetworkReadModel(elements=()),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single(
        ("draft-breaker-1", "DRAFT_TERMINAL", "A"),
        domain=manager.TERMINAL,
    )

    assert panel.target is not None
    assert panel.target.identity_kind == "draft_terminal"
    assert panel.target.object_id == "draft-breaker-1"
    assert panel.target.attributes["terminal_role"] == "A"
    assert panel.target.attributes["draft_terminal_reference"] == "draft-breaker-1:A"
    assert panel.target.attributes["read_only"] is True
    coordinator.dispose()


def test_selection_projection_inspects_draft_bus_attachment_by_attachment_identity():
    manager = SelectionManager()
    app = SimpleNamespace(
    read_element=lambda *args, **kwargs: None,
        read_draft_network=lambda: {
            "equipment": ({
                "draft_id": "draft-bus-1",
                "equipment_type": "bus",
                "terminal_contract": (),
            },),
            "connections": (),
        },
        read_network=lambda: NetworkReadModel(elements=()),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single(
        ("draft-bus-1", "DRAFT_BUS_ATTACHMENT", "attachment-0"),
        domain=manager.TERMINAL,
    )

    assert panel.target is not None
    assert panel.target.identity_kind == "draft_bus_attachment"
    assert panel.target.attributes["attachment_id"] == "attachment-0"
    assert panel.target.attributes["read_only"] is True
    coordinator.dispose()


def test_bus_attachment_inspector_selection_survives_commit_undo_redo_with_wire_identity():
    manager = SelectionManager()
    draft_snapshot = {
        "equipment": ({
            "draft_id": "draft-bus-1",
            "equipment_type": "bus",
            "terminal_contract": (),
        },),
        "connections": ({
            "connection_id": "draft-wire-1",
            "connection_kind": "simple_wire",
            "source": {
                "kind": "bus", "object_id": "draft-bus-1",
                "attachment_id": "attachment-0", "scope": "draft",
            },
            "target": {
                "kind": "bus", "object_id": "existing-bus",
                "attachment_id": "attachment-1", "scope": "core",
            },
        },),
    }

    def core_bus(bus_id, *, attachment_id=None, endpoint_id=None):
        inventory = ()
        if attachment_id is not None:
            inventory = ({
                "terminal_id": f"{bus_id}:{attachment_id}",
                "terminal_role": attachment_id,
                "attachment_id": attachment_id,
                "endpoint_id": endpoint_id,
            },)
        return ElementReadModel(
            object_id=bus_id,
            element_type="BUS",
            labels={"name": bus_id},
            connectivity_refs=(),
            attributes={"terminal_inventory": inventory, "in_service": True},
        )

    draft_bus = core_bus("core-bus-1", attachment_id="attachment-0", endpoint_id="wire-1")
    peer_bus = core_bus("core-bus-2", attachment_id="attachment-1")
    wire = SimpleNamespace(
        connection_id="wire-1",
        kind="SIMPLE_WIRE",
        endpoint_a={
            "kind": "bus",
            "endpoint": {
                "kind": "bus", "object_id": "core-bus-1",
                "attachment_id": "attachment-0",
            },
        },
        endpoint_b={
            "kind": "bus",
            "endpoint": {
                "kind": "bus", "object_id": "core-bus-2",
                "attachment_id": "attachment-1",
            },
        },
    )
    committed_network = NetworkReadModel(
        elements=(draft_bus, peer_bus),
        simple_wires=(wire,),
    )
    network_state = NetworkReadModel(elements=())
    elements_by_id = {}
    app = SimpleNamespace(
        read_network=lambda: network_state,
        read_element=lambda element_type, object_id: elements_by_id.get(object_id),
        read_simple_wire=lambda connection_id: wire if connection_id == "wire-1" else None,
        read_draft_network=lambda: draft_snapshot,
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    selected_draft_attachment = (
        "draft-bus-1", "DRAFT_BUS_ATTACHMENT", "attachment-0"
    )
    manager.select_single(selected_draft_attachment, domain=manager.TERMINAL)
    assert panel.target.identity_kind == "draft_bus_attachment"
    assert panel.target.attributes["connection_count"] == 1
    assert panel.target.attributes["connection_references"][0]["connection_id"] == "draft-wire-1"

    created_elements = ({
        "draft_id": "draft-bus-1",
        "core_id": "core-bus-1",
        "element_type": "bus",
    },)
    draft_snapshot = {"equipment": (), "connections": ()}
    network_state = committed_network
    elements_by_id.update({"core-bus-1": draft_bus, "core-bus-2": peer_bus})

    coordinator.refresh(NetworkCommitted(metadata={"created_elements": created_elements}))

    assert manager.get_selected_ids(domain=manager.TERMINAL) == (("core-bus-1", "attachment-0"),)
    assert panel.target.identity_kind == "bus_attachment"
    assert panel.target.display_type == "BUS_ATTACHMENT"
    assert panel.target.attributes["attachment_id"] == "attachment-0"
    assert panel.target.attributes["connection_count"] == 1
    assert panel.target.attributes["connection_references"][0]["connection_id"] == "wire-1"
    assert panel.target.attributes["connection_references"][0]["integrity_status"] == "valid"

    draft_snapshot = {
        "equipment": ({
            "draft_id": "draft-bus-1",
            "equipment_type": "bus",
            "terminal_contract": (),
        },),
        "connections": ({
            "connection_id": "draft-wire-1",
            "connection_kind": "simple_wire",
            "source": {
                "kind": "bus", "object_id": "draft-bus-1",
                "attachment_id": "attachment-0", "scope": "draft",
            },
            "target": {
                "kind": "bus", "object_id": "existing-bus",
                "attachment_id": "attachment-1", "scope": "core",
            },
        },),
    }
    network_state = NetworkReadModel(elements=())
    elements_by_id.clear()
    coordinator.refresh(NetworkChanged(
        operation="undo",
        metadata={"created_elements": created_elements},
    ))

    assert manager.get_selected_ids(domain=manager.TERMINAL) == (selected_draft_attachment,)
    assert panel.target.identity_kind == "draft_bus_attachment"
    assert panel.target.attributes["connection_count"] == 1
    assert panel.target.attributes["connection_references"][0]["connection_id"] == "draft-wire-1"

    draft_snapshot = {"equipment": (), "connections": ()}
    network_state = committed_network
    elements_by_id.update({"core-bus-1": draft_bus, "core-bus-2": peer_bus})
    coordinator.refresh(NetworkChanged(
        operation="redo",
        metadata={"created_elements": created_elements},
    ))

    assert manager.get_selected_ids(domain=manager.TERMINAL) == (("core-bus-1", "attachment-0"),)
    assert panel.target.identity_kind == "bus_attachment"
    assert panel.target.attributes["connection_references"][0]["connection_id"] == "wire-1"
    coordinator.dispose()


def test_selection_projection_exposes_authoritative_engineering_parameters_and_refreshes_after_update():
    from core.application.read_models import EngineeringParameterReadModel

    manager = SelectionManager()
    current = {
        "element": ElementReadModel(
            object_id="bus-1",
            element_type="BUS",
            labels={"name": "Main Bus"},
            connectivity_refs=("wire-1", "wire-2"),
            attributes={
                "nominal_voltage_kv": 11.0,
                "in_service": True,
                "terminal_inventory": (
                    {"terminal_id": "bus-1:attachment-0", "terminal_role": "attachment-0",
                     "endpoint_id": "wire-1"},
                ),
            },
            engineering_parameters=(
                EngineeringParameterReadModel(
                    parameter_id="nominal_voltage_kv",
                    value=11.0,
                    unit="kV",
                    datatype="float",
                    editable=True,
                    validation={"minimum": 0.0},
                ),
            ),
        )
    }
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(current["element"],)),
        read_element=lambda element_type, object_id: (
            current["element"]
            if (element_type, object_id) == ("BUS", "bus-1")
            else None
        ),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager,
        application=app,
        properties_panel=panel,
    )

    manager.select_single("bus-1")

    assert panel.target is not None
    assert panel.target.object_id == "bus-1"
    assert panel.target.identity_kind == "element"
    assert panel.target.connectivity_refs == ("wire-1", "wire-2")
    parameter = next(
        item for item in panel.target.engineering_parameters
        if item.parameter_id == "nominal_voltage_kv"
    )
    assert parameter.value == 11.0
    assert parameter.unit == "kV"
    assert parameter.editable is True
    assert parameter.inspectable is True

    current["element"] = ElementReadModel(
        object_id="bus-1",
        element_type="BUS",
        labels={"name": "Main Bus"},
        connectivity_refs=("wire-1", "wire-2", "wire-3"),
        attributes={"nominal_voltage_kv": 13.8, "in_service": True},
        engineering_parameters=(
            EngineeringParameterReadModel(
                parameter_id="nominal_voltage_kv",
                value=13.8,
                unit="kV",
                datatype="float",
                editable=True,
            ),
        ),
    )
    # Application events are delivered by UIProjectionCoordinator in the
    # production composition. Exercise this coordinator's public event-refresh
    # boundary directly rather than inventing a second event subscription.
    coordinator.refresh(ElementUpdated(element_id="bus-1", element_type="BUS"))

    assert panel.target.object_id == "bus-1"
    assert panel.target.connectivity_refs == ("wire-1", "wire-2", "wire-3")
    refreshed = next(
        item for item in panel.target.engineering_parameters
        if item.parameter_id == "nominal_voltage_kv"
    )
    assert refreshed.value == 13.8
    coordinator.dispose()



def test_selection_projection_exposes_authoritative_measurement_and_protection_associations():
    manager = SelectionManager()
    element = ElementReadModel(
        object_id="ct-1",
        element_type="CURRENT_TRANSFORMERS",
        labels={"name": "Feeder CT"},
        connectivity_refs=("wire-primary",),
        attributes={},
        engineering_parameters=(),
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(element,)),
        read_element=lambda element_type, object_id: element,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
        read_measurement_channel_configurations=lambda: (
            SimpleNamespace(
                channel_id="channel-ia", name="Feeder IA", source_id="ct-1",
                source_terminal_reference={"terminal_role": "secondary-s1"},
                signal_type="CURRENT", phase="A", unit="A",
            ),
            SimpleNamespace(
                channel_id="channel-other", name="Other", source_id="ct-2",
                source_terminal_reference=None, signal_type="CURRENT",
                phase="A", unit="A",
            ),
        ),
        read_protection_measurement_bindings=lambda: (
            SimpleNamespace(
                binding_id="binding-1", protection_element_id="oc-1",
                source_equipment_id="ct-1", instrument_id="ct-1",
                channel_id="channel-ia", relay_input_id="relay-1:IA",
                measurement_type="CURRENT", phase_or_sequence="A",
                electrical_side="SECONDARY",
            ),
            SimpleNamespace(
                binding_id="binding-other", protection_element_id="oc-2",
                source_equipment_id="ct-2", instrument_id="ct-2",
                channel_id="channel-other", relay_input_id="relay-2:IA",
                measurement_type="CURRENT", phase_or_sequence="A",
                electrical_side="SECONDARY",
            ),
        ),
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single("ct-1")

    assert panel.target is not None
    assert panel.target.object_id == "ct-1"
    channel = panel.target.attributes["measurement_channels"][0]
    assert channel["channel_id"] == "channel-ia"
    assert channel["source_id"] == "ct-1"
    assert channel["integrity_status"] == "valid"
    binding = panel.target.attributes["protection_measurement_bindings"][0]
    assert binding["binding_id"] == "binding-1"
    assert binding["source_equipment_id"] == "ct-1"
    assert binding["channel_id"] == "channel-ia"
    assert binding["integrity_status"] == "valid"
    assert binding["source_endpoint_reference"] == {}
    assert panel.target.attributes["association_diagnostics"] == ()
    coordinator.dispose()


def test_selection_projection_flags_missing_and_cross_wired_instrument_channels():
    manager = SelectionManager()
    element = ElementReadModel(
        object_id="ct-1", element_type="CURRENT_TRANSFORMERS",
        labels={"name": "Feeder CT"}, connectivity_refs=(),
        attributes={}, engineering_parameters=(),
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(element,)),
        read_element=lambda element_type, object_id: element,
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
        read_measurement_channel_configurations=lambda: (
            SimpleNamespace(
                channel_id="channel-crosswired", name="Wrong source", source_id="ct-2",
                source_terminal_reference=None, source_equipment_type="CURRENT_TRANSFORMERS",
                signal_type="CURRENT", phase="A", unit="A",
            ),
        ),
        read_protection_measurement_bindings=lambda: (
            SimpleNamespace(
                binding_id="binding-crosswired", protection_element_id="oc-1",
                source_equipment_id="ct-1", instrument_id="ct-1",
                channel_id="channel-crosswired", relay_input_id="relay-1:IA",
                measurement_type="CURRENT", result_quantity="CURRENT",
                phase_or_sequence="A", electrical_side="SECONDARY",
                source_endpoint_reference={},
            ),
            SimpleNamespace(
                binding_id="binding-missing", protection_element_id="oc-1",
                source_equipment_id="ct-1", instrument_id="ct-1",
                channel_id="channel-deleted", relay_input_id="relay-1:IB",
                measurement_type="CURRENT", result_quantity="CURRENT",
                phase_or_sequence="B", electrical_side="SECONDARY",
                source_endpoint_reference={},
            ),
        ),
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single("ct-1")

    records = panel.target.attributes["protection_measurement_bindings"]
    statuses = {item["binding_id"]: item["integrity_status"] for item in records}
    assert statuses == {
        "binding-crosswired": "channel_source_mismatch",
        "binding-missing": "missing_channel",
    }
    assert len(panel.target.attributes["association_diagnostics"]) == 2
    coordinator.dispose()


def test_selection_projection_exposes_relay_protection_functions_and_input_bindings():
    manager = SelectionManager()
    relay = SimpleNamespace(
        object_id="relay-1", name="Feeder Relay", function_type="Overcurrent",
        relay_type="numeric", plugin_id="protection.core", in_service=True,
        enabled=True, blocked=False, picked_up=False, tripped=False,
    )
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=()),
        read_element=lambda *args, **kwargs: None,
        read_protection=lambda: SimpleNamespace(relays=(relay,)),
        read_protection_function_configurations=lambda **kwargs: (
            SimpleNamespace(
                element_id="oc-1", function_code="51", implementation_status="IMPLEMENTED",
                enabled=True, settings=(
                    SimpleNamespace(key="pickup", value=1.2, unit="A"),
                ),
            ),
        ),
        read_protection_measurement_bindings=lambda **kwargs: (
            SimpleNamespace(
                binding_id="binding-1", protection_element_id="oc-1",
                source_equipment_id="ct-1", instrument_id="ct-1",
                channel_id="channel-ia", relay_input_id="relay-1:IA",
                measurement_type="CURRENT", phase_or_sequence="A",
                electrical_side="SECONDARY",
            ),
            SimpleNamespace(
                binding_id="binding-stale-function", protection_element_id="oc-deleted",
                source_equipment_id="ct-1", instrument_id="ct-1",
                channel_id="channel-ia", relay_input_id="relay-1:IB",
                measurement_type="CURRENT", phase_or_sequence="B",
                electrical_side="SECONDARY",
            ),
        ),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single("relay-1")

    assert panel.target is not None
    assert panel.target.identity_kind == "protection"
    assert panel.target.attributes["protection_functions"] == (
        {
            "element_id": "oc-1", "function_code": "51",
            "status": "IMPLEMENTED", "enabled": True,
            "settings": (("pickup", 1.2, "A"),),
        },
    )
    relay_bindings = panel.target.attributes["protection_measurement_bindings"]
    assert relay_bindings[0]["channel_id"] == "channel-ia"
    stale = next(item for item in relay_bindings if item["binding_id"] == "binding-stale-function")
    assert stale["integrity_status"] == "missing_protection_function"
    assert stale["integrity_diagnostic"]
    coordinator.dispose()


def test_selected_instrument_inspector_refreshes_only_for_its_measurement_channel_changes():
    manager = SelectionManager()
    instrument = ElementReadModel(
        object_id="ct-1",
        element_type="CURRENT_TRANSFORMERS",
        labels={"name": "CT-1"},
        connectivity_refs=("wire-1",),
        attributes={},
    )
    channels = [
        SimpleNamespace(
            channel_id="ct-ia",
            name="CT secondary phase A",
            source_id="ct-1",
            source_equipment_type="current_transformer",
            source_terminal_reference={"terminal_role": "S1"},
            signal_type="CURRENT",
            phase="A",
            unit="A",
        ),
    ]
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(instrument,)),
        read_element=lambda element_type, object_id: (
            instrument if object_id == "ct-1" else None
        ),
        read_measurement_channel_configurations=lambda: tuple(channels),
        read_protection_measurement_bindings=lambda: (),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single("ct-1")
    assert panel.target.attributes["measurement_channels"][0]["name"] == "CT secondary phase A"

    channels[0] = SimpleNamespace(
        channel_id="ct-ia",
        name="CT secondary phase A — revised",
        source_id="ct-1",
        source_equipment_type="current_transformer",
        source_terminal_reference={"terminal_role": "S1"},
        signal_type="CURRENT",
        phase="A",
        unit="A",
    )
    coordinator.refresh(MeasurementChannelChanged(
        operation="execute", channel_id="ct-ia", source_id="ct-1",
    ))
    assert panel.target.attributes["measurement_channels"][0]["name"] == "CT secondary phase A — revised"

    channels[0] = SimpleNamespace(
        channel_id="ct-ia",
        name="Unrelated update",
        source_id="ct-1",
        source_equipment_type="current_transformer",
        source_terminal_reference={"terminal_role": "S1"},
        signal_type="CURRENT",
        phase="A",
        unit="A",
    )
    coordinator.refresh(MeasurementChannelChanged(
        operation="execute", channel_id="other-channel", source_id="pt-9",
    ))
    assert panel.target.attributes["measurement_channels"][0]["name"] == "CT secondary phase A — revised"
    coordinator.dispose()


def test_selected_relay_inspector_refreshes_when_its_bound_measurement_channel_changes():
    manager = SelectionManager()
    relay = ElementReadModel(
        object_id="relay-1",
        element_type="RELAY",
        labels={"name": "Feeder Relay"},
        connectivity_refs=(),
        attributes={},
    )
    channel = SimpleNamespace(
        channel_id="ct-ia",
        name="CT phase A",
        source_id="ct-1",
        source_equipment_type="current_transformer",
        source_terminal_reference={"terminal_role": "S1"},
        signal_type="CURRENT",
        phase="A",
        unit="A",
    )
    bindings = (
        SimpleNamespace(
            binding_id="binding-1",
            protection_element_id="oc-1",
            source_equipment_id="ct-1",
            instrument_id="ct-1",
            channel_id="ct-ia",
            relay_input_id="relay-1:IA",
            measurement_type="CURRENT",
            phase_or_sequence="A",
            electrical_side="SECONDARY",
        ),
    )
    channels = [channel]
    app = SimpleNamespace(
        read_network=lambda: NetworkReadModel(elements=(relay,)),
        read_element=lambda element_type, object_id: relay if object_id == "relay-1" else None,
        read_measurement_channel_configurations=lambda: tuple(channels),
        read_protection_measurement_bindings=lambda: bindings,
        read_protection_function_configurations=lambda **kwargs: (
            SimpleNamespace(element_id="oc-1", function_code="51",
                            implementation_status="IMPLEMENTED", enabled=True, settings=()),
        ),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    panel = _FakePanel()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=manager, application=app, properties_panel=panel,
    )

    manager.select_single("relay-1")
    assert panel.target.attributes["protection_measurement_bindings"][0]["integrity_status"] == "valid"

    channels.clear()
    coordinator.refresh(MeasurementChannelChanged(
        operation="execute", channel_id="ct-ia", source_id="ct-1",
    ))
    assert panel.target.attributes["protection_measurement_bindings"][0]["integrity_status"] == "missing_channel"
    coordinator.dispose()
