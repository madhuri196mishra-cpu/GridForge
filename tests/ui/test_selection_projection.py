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
from core.application.events import ElementRemoved, ElementUpdated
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
    assert "Phase: A" in panel.target.labels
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
