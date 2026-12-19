from __future__ import annotations

from types import SimpleNamespace


from core.application.creation_schema import EngineeringParameterDefinition
from ui.editors.library.library_workspace_view import LibraryWorkspaceView
from ui.equipment.equipment_definition import EquipmentDefinition
from ui.workspace.workspace_defaults import (
    LIBRARY_WORKSPACE_ID,
    default_workspaces,
)


class _Registry:
    def __init__(self) -> None:
        self._definitions = (
            EquipmentDefinition(
                equipment_type="test_generator",
                display_name="Test Generator",
                tool_id="generator",
                category="generation",
                terminal_names=("A", "B", "C"),
                engineering_parameters=(
                    EngineeringParameterDefinition(
                        parameter_id="rated_power_mw",
                        display_name="Rated Power",
                        datatype="float",
                        unit="MW",
                        required_before_create=True,
                        default_value=10.0,
                    ),
                ),
            ),
            EquipmentDefinition(
                equipment_type="test_bus",
                display_name="Test Bus",
                tool_id="bus",
                category="network",
                terminal_names=("A", "B", "C"),
            ),
        )

    def catalogue(self):
        return self._definitions

    def require(self, equipment_type: str):
        return next(item for item in self._definitions if item.equipment_type == equipment_type)


class _ToolManager:
    active_tool_id = None

    def __init__(self) -> None:
        self.activated: list[tuple[str, bool]] = []

    def activate(self, tool_id: str, *, cancel_active_creation: bool = False):
        self.activated.append((tool_id, cancel_active_creation))
        self.active_tool_id = tool_id
        return SimpleNamespace(tool_id=tool_id)


class _SolverProviderRegistry:
    def __init__(self) -> None:
        self._descriptors = (
            SimpleNamespace(
                provider_id="gridforge.plugin.generator_dynamics.solver",
                plugin_id="gridforge.plugin.generator_dynamics",
                provider_version="0.2.0",
                contract_version="1.0.0",
                supported_backends=(SimpleNamespace(value="CPU"),),
                workloads=frozenset({"dae"}),
                precisions=frozenset({"float64"}),
                coupling_modes=frozenset({"partitioned", "co_simulation"}),
                available=True,
                deterministic=True,
                supports_checkpoint=True,
                supports_rollback=True,
                numerical_contract_id=None,
                numerical_equivalence_tolerance=None,
            ),
            SimpleNamespace(
                provider_id="gridforge.plugin.motor_dynamics.induction_dq",
                plugin_id="gridforge.plugin.motor_dynamics",
                provider_version="2.0.0",
                contract_version="1.0.0",
                supported_backends=(SimpleNamespace(value="CPU"),),
                workloads=frozenset({"ode"}),
                precisions=frozenset({"float64"}),
                coupling_modes=frozenset({"partitioned"}),
                available=True,
                deterministic=True,
                supports_checkpoint=True,
                supports_rollback=True,
                numerical_contract_id=None,
                numerical_equivalence_tolerance=None,
            ),
        )

    def descriptors(self, plugin_id=None):
        return tuple(item for item in self._descriptors if plugin_id is None or item.plugin_id == plugin_id)

    def descriptor(self, provider_id):
        return next(item for item in self._descriptors if item.provider_id == provider_id)


class _Application:
    event_bus = None
    solver_provider_registry = _SolverProviderRegistry()

    def read_network(self):
        return SimpleNamespace(elements=(
            SimpleNamespace(
                object_id="GEN-001",
                element_type="SynchronousMachine",
                attributes={"in_service": True, "rated_power_mw": 10.0},
            ),
        ))


def test_library_workspace_is_a_canonical_default_workspace():
    definitions = {item.workspace_id: item for item in default_workspaces()}
    assert LIBRARY_WORKSPACE_ID in definitions
    workspace = definitions[LIBRARY_WORKSPACE_ID]
    assert workspace.metadata["central_surface"] == "libraries"
    assert workspace.editor_definitions()[0].editor_id == "library-editor"
    assert {region.region_id for region in workspace.editor_definitions()[0].regions} >= {
        "explorer", "canvas", "diagnostics", "status",
    }


def test_library_workspace_uses_registry_identity_and_tool_manager(qapp):
    registry = _Registry()
    tool_manager = _ToolManager()
    selected_project_objects: list[str] = []
    activation_handoffs: list[tuple[str, bool]] = []

    def activate_from_sld(tool_id: str, cancel: bool):
        activation_handoffs.append((tool_id, cancel))
        return tool_manager.activate(tool_id, cancel_active_creation=cancel)

    view = LibraryWorkspaceView(
        application=_Application(),
        equipment_registry=registry,
        tool_manager=tool_manager,
        project_selection_handler=selected_project_objects.append,
        tool_activation_handler=activate_from_sld,
    )

    assert view._equipment_table.rowCount() == 2
    assert view._model_table.rowCount() == 1
    assert view._provider_table.rowCount() == 2
    assert view._project_table.rowCount() == 1
    assert view._project_table.item(0, 0).data(256) == "GEN-001"

    view._model_table.setCurrentCell(0, 0)
    view.activate_selected_model()
    assert activation_handoffs == [("generator", False)]
    assert tool_manager.activated == [("generator", False)]

    view.activate_tab("providers")
    view._provider_table.setCurrentCell(0, 0)
    view._show_provider_details()
    assert view._provider_details.count() >= 10
    assert "gridforge.plugin.generator_dynamics.solver" in view._provider_details.item(0).text()

    view._project_table.setCurrentCell(0, 0)
    view._show_project_details()
    assert view._project_details.count() >= 2
    assert "GEN-001" in view._project_details.item(2).text()
    assert selected_project_objects[-1] == "GEN-001"
