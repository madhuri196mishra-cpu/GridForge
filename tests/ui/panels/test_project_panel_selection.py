from __future__ import annotations

from types import SimpleNamespace

from core.application.read_models import ElementReadModel, NetworkReadModel
from ui.core.selection_manager import SelectionManager
from ui.panels.default_panels import ProjectPanelWidget
from ui.projection.selection_projection_coordinator import SelectionProjectionCoordinator


class _EventBus:
    def subscribe(self, _event_type, _handler):
        return None

    def unsubscribe(self, _event_type, _handler):
        return None


class _PropertiesTarget:
    def __init__(self):
        self.target = None

    def set_target(self, target):
        self.target = target

    def clear_target(self):
        self.target = None


def _element(object_id: str):
    return ElementReadModel(
        object_id=object_id,
        element_type="BUS",
        labels={"name": object_id},
        connectivity_refs=(),
        attributes={"nominal_voltage_kv": 132.0, "in_service": True},
    )


def _tree_equipment_item(panel, object_id: str):
    root = panel._tree.topLevelItem(0)
    network = root.child(0)
    for group_index in range(network.childCount()):
        group = network.child(group_index)
        for item_index in range(group.childCount()):
            item = group.child(item_index)
            if item.data(0, 32) == object_id:
                return item
    raise AssertionError(f"Explorer did not render equipment identity {object_id!r}.")


def test_project_explorer_selection_and_inspector_share_canonical_selection_manager(qapp):
    first = _element("BUS-001")
    second = _element("BUS-002")
    network = NetworkReadModel(elements=(first, second))
    application = SimpleNamespace(
        event_bus=_EventBus(),
        read_network=lambda: network,
        read_element=lambda element_type, object_id: (
            first if object_id == "BUS-001" else second if object_id == "BUS-002" else None
        ),
        read_simple_wire=lambda connection_id: (_ for _ in ()).throw(KeyError(connection_id)),
        read_draft_network=lambda: {"equipment": (), "connections": ()},
    )
    selection_manager = SelectionManager()
    inspector = _PropertiesTarget()
    coordinator = SelectionProjectionCoordinator(
        selection_manager=selection_manager,
        application=application,
        properties_panel=inspector,
    )
    explorer = ProjectPanelWidget()
    explorer.bind_selection_manager(selection_manager)
    explorer.set_hierarchy({
        "project": {"id": "PROJECT-1", "name": "Project 1"},
        "network_elements": (
            {"id": "BUS-001", "type": "BUS", "name": "Bus 1"},
            {"id": "BUS-002", "type": "BUS", "name": "Bus 2"},
        ),
    })
    explorer.show()
    qapp.processEvents()

    # Explorer → SelectionManager → Application read model → Inspector.
    explorer._tree.setCurrentItem(_tree_equipment_item(explorer, "BUS-001"))
    qapp.processEvents()
    assert selection_manager.get_selected_ids() == ("BUS-001",)
    assert inspector.target is not None
    assert inspector.target.object_id == "BUS-001"

    # Canvas/canonical selection changes project back into both Explorer and Inspector.
    selection_manager.select_single("BUS-002")
    qapp.processEvents()
    selected = explorer._tree.selectedItems()
    assert len(selected) == 1
    assert selected[0].data(0, 32) == "BUS-002"
    assert inspector.target is not None
    assert inspector.target.object_id == "BUS-002"

    coordinator.dispose()
    explorer.close()
    explorer.deleteLater()
    qapp.processEvents()
