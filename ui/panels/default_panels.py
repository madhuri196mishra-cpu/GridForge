# ============================================================
# GridForge V2 — Default Panels
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from collections.abc import Callable, Mapping
from uuid import uuid4
import logging
from typing import Any

from core.application.errors import ApplicationError, ExecutionError
from core.application.draft.diagnostics import DraftNetworkValidationError, DraftValidationDiagnostic
from core.application.control_signal_mapping import (
    ControlSignalBinding, ControlSignalDestination, ControlSignalMapping, ControlSignalSource,
)
from core.model.instrument_wiring import (
    CarrierKind, CableAssembly, CableCore, PanelWire, PhysicalConnectionHop,
    SignalCarrierBinding, SignalDefinition, SignalKind,
    SignalEndpointBinding, SignalEndpointKind, SignalEndpointReference,
    TerminalBlock, TerminalPoint, WiringConductorRole, WiringTerminalReference,
)

from ui.projection.projection_state import EngineeringParameterState, ProjectionState
from ui.creation.creation_context import CreationContext, CreationDraft

from ui.core.qt import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QPlainTextEdit, QDoubleSpinBox, QDoubleValidator, QIntValidator, QFormLayout, QLabel, QLineEdit, Signal,
    QListWidget, QListWidgetItem, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QHBoxLayout, QScrollArea, QWidget, QSize, Qt, QDrag, QMimeData,
    QTableWidget, QTableWidgetItem,
)
from ui.plugins.panels_plugin import PanelSpec
from ui.equipment.symbol.palette_symbol_adapter import PaletteSymbolAdapter
from ui.equipment.symbol.symbol_factory import SymbolFactory
from ui.equipment.terminal_contract import reconcile_terminal_contract
from ui.sld.sld_equipment_identity import equipment_type_for_semantic
from ui.sld.sld_vocabulary import semantic_type
from .element_list_panel import ElementListPanelWidget
from .messages_panel import MessagesPanelWidget
from .properties_panel import PropertiesPanel
from .engineering_parameter_editor import EngineeringParameterEditor
from .transformer_configuration_editor import TransformerConfigurationEditor
from .ct_secondary_channel_editor import CTSecondaryChannelEditor
from .ct_secondary_circuit_panel import CTSecondaryCircuitPanel
from .instrumentation_wiring_schedule_export_panel import InstrumentationWiringScheduleExportPanel
from ui.instrumentation_sensor_terminal_picker import InstrumentationSensorTerminalPickerAdapter, InstrumentationTerminalChoice
from .ct_transient_model_editor import CTTransientModelEditor
from .voltage_transformer_secondary_circuit_panel import VoltageTransformerSecondaryCircuitPanel
from .branch_conductor_configuration_editor import BranchConductorConfigurationEditor
from .branch_endpoint_replacement_panel import BranchEndpointReplacementPanel
from .sampling_filter_profile_editor import SamplingFilterProfileEditor
from .study_cases_panel import StudyCasesPanelWidget
from ui.phase_domain.phase_domain_conductor_panel import PhaseDomainConductorPanel
from ui.styling.presentation_style import resolve_style_tokens


class ProjectPanelWidget(QWidget):
    """Presentation surface for the Application project hierarchy projection."""

    _SYSTEM_GROUPS = (
        "Buses", "Equipment", "Lines", "Transformers", "Loads",
        "Generators", "Shunts", "Measurements", "Protection", "Scenarios",
    )
    _TYPE_GROUP_ORDER = {
        "bus": 0, "buses": 0,
        "equipment": 1,
        "line": 2, "lines": 2, "cable": 2, "branch": 2,
        "transformer": 3, "transformers": 3,
        "load": 4, "loads": 4, "motor": 4,
        "generator": 5, "generators": 5, "synchronous_machine": 5,
        "shunt": 6, "shunts": 6, "capacitor": 6, "reactor": 6,
        "measurement": 7, "measurements": 7, "current_transformer": 7,
        "potential_transformer": 7, "cvt": 7,
        "protection": 8, "relay": 8,
        "scenario": 9, "scenarios": 9,
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_project")
        self._hierarchy: Any | None = None
        self._disposed = False
        self._selection_manager: Any | None = None
        self._document_navigator: Callable[[str, str, int], bool] | None = None
        self._updating_selection = False
        self._tree = QTreeWidget(self)
        self._tree.setHeaderHidden(True)
        self._tree.setObjectName("ProjectHierarchyTree")
        self._tree.setAccessibleName("SLD Project Explorer")
        self._tree.setAccessibleDescription(
            "Read-only project hierarchy for network equipment, SLD documents and study cases. "
            "Use the arrow keys to inspect the hierarchy; activate an equipment or document row "
            "to select the exact object or open the exact project-scoped document."
        )
        self._tree.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        tokens = resolve_style_tokens()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_sm_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        layout.addWidget(self._tree)
        self._tree.itemSelectionChanged.connect(self._on_tree_selection)

    def bind_selection_manager(self, selection_manager: Any) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Project Explorer.")
        if (
            selection_manager is None
            or not callable(getattr(selection_manager, "select_single", None))
            or not callable(getattr(selection_manager, "get_selected_ids", None))
        ):
            raise TypeError("selection_manager must provide select_single() and get_selected_ids().")
        signal = getattr(selection_manager, "selection_state_changed", None)
        connect = getattr(signal, "connect", None)
        if not callable(connect):
            raise TypeError("selection_manager must expose selection_state_changed.connect().")
        if self._selection_manager is selection_manager:
            return
        self.unbind_selection_manager()
        connect(self._on_canonical_selection)
        self._selection_manager = selection_manager
        self._on_canonical_selection(None)

    def bind_document_navigation(
        self,
        navigator: Callable[[str, str, int], bool],
    ) -> None:
        """Bind Project Explorer document rows to the canonical workspace adapter."""
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Project Explorer.")
        if not callable(navigator):
            raise TypeError("document navigator must be callable.")
        self._document_navigator = navigator

    def unbind_document_navigation(self) -> None:
        self._document_navigator = None

    def unbind_selection_manager(self) -> None:
        """Detach the Project Explorer from a replaced/disposed selection authority."""
        manager = self._selection_manager
        signal = getattr(manager, "selection_state_changed", None) if manager is not None else None
        disconnect = getattr(signal, "disconnect", None)
        if callable(disconnect):
            try:
                disconnect(self._on_canonical_selection)
            except (RuntimeError, TypeError):
                pass
        self._selection_manager = None
        self._updating_selection = True
        try:
            self._tree.clearSelection()
        finally:
            self._updating_selection = False

    def dispose(self) -> None:
        """Release exact selection/document navigation bindings and hierarchy references."""
        if self._disposed:
            return
        self._disposed = True
        self.unbind_selection_manager()
        self.unbind_document_navigation()
        self._hierarchy = None
        self._tree.clear()

    @property
    def hierarchy(self) -> Any | None:
        return self._hierarchy

    def set_hierarchy(self, hierarchy: Any | None) -> None:
        self._hierarchy = hierarchy
        self._render_hierarchy()

    def clear_hierarchy(self) -> None:
        self._hierarchy = None
        self._tree.clear()

    def _on_tree_selection(self) -> None:
        if self._updating_selection or self._selection_manager is None:
            return
        items = self._tree.selectedItems()
        if not items:
            return
        document_target = items[0].data(0, 33)
        if isinstance(document_target, tuple) and len(document_target) == 3:
            document_id, project_id, activation_generation = document_target
            navigator = self._document_navigator
            if (
                navigator is not None
                and isinstance(document_id, str) and document_id.strip()
                and isinstance(project_id, str) and project_id.strip()
                and isinstance(activation_generation, int)
                and not isinstance(activation_generation, bool)
                and activation_generation >= 1
            ):
                if navigator(document_id, project_id, activation_generation) is not True:
                    self._on_canonical_selection(None)
            else:
                self._on_canonical_selection(None)
            return
        object_id = items[0].data(0, 32)
        if isinstance(object_id, str) and object_id.strip():
            # Explorer equipment identities are Core equipment IDs. Store them
            # in the SLD NODE domain so the canvas, Element List, Inspector
            # and selection projection share one canonical equipment identity.
            node_domain = getattr(self._selection_manager, "NODE", "node")
            self._selection_manager.select_single(object_id, domain=node_domain)
            return
        # Group, project, document and workspace rows are navigation labels,
        # not selectable engineering identities. Restore the canonical tree
        # highlight rather than leaving a visual selection that disagrees with
        # the Canvas/Inspector selection authority.
        getter = getattr(self._selection_manager, "get_selected_ids", None)
        if callable(getter):
            self._on_canonical_selection(None)

    def _on_canonical_selection(self, ids: object) -> None:
        del ids
        manager = self._selection_manager
        selected = (
            {str(value) for value in manager.get_selected_ids(domain=getattr(manager, "NODE", "node"))}
            if manager is not None else set()
        )
        self._updating_selection = True
        try:
            self._tree.clearSelection()
            if not selected:
                return
            iterator = self._tree.findItems("", Qt.MatchFlag.MatchContains | Qt.MatchFlag.MatchRecursive, 0)
            for item in iterator:
                if str(item.data(0, 32) or "") in selected:
                    item.setSelected(True)
                    self._tree.scrollToItem(item)
                    break
        finally:
            self._updating_selection = False

    def _render_hierarchy(self) -> None:
        self._tree.clear()
        if not isinstance(self._hierarchy, dict):
            return
        project = self._hierarchy.get("project") or {}
        root = QTreeWidgetItem([str(project.get("name") or "Project")])
        root.setFlags(root.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        root.setData(0, Qt.ItemDataRole.AccessibleTextRole, str(project.get("name") or "Project"))
        root.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Active project root containing network elements, documents and study cases.")
        self._tree.addTopLevelItem(root)

        network = QTreeWidgetItem(["Network Elements"])
        network.setFlags(network.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        network.setData(0, Qt.ItemDataRole.AccessibleTextRole, "Network Elements")
        network.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Groups the active project's electrical equipment by engineering type.")
        root.addChild(network)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for element in self._hierarchy.get("network_elements") or ():
            grouped.setdefault(str(element.get("type") or "Other"), []).append(element)
        for element_type, elements in sorted(
            grouped.items(),
            key=lambda entry: (
                self._TYPE_GROUP_ORDER.get(entry[0].strip().casefold(), len(self._SYSTEM_GROUPS)),
                entry[0].casefold(),
            ),
        ):
            display_type = element_type.replace("_", " ").title()
            group = QTreeWidgetItem([f"{display_type}  ({len(elements)})"])
            group.setFlags(group.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            group.setData(0, Qt.ItemDataRole.AccessibleTextRole, display_type)
            group.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, f"{len(elements)} {element_type.lower()} equipment records.")
            group.setToolTip(0, f"{display_type}: {len(elements)} equipment items")
            network.addChild(group)
            for element in sorted(
                elements,
                key=lambda value: (
                    str(value.get("name") or value.get("id") or "").casefold(),
                    str(value.get("id") or "").casefold(),
                ),
            ):
                element_id = str(element.get("id") or "")
                display_name = str(element.get("name") or element_id or "Unnamed equipment")
                item = QTreeWidgetItem([display_name])
                item.setData(0, 32, element_id)
                item.setData(0, Qt.ItemDataRole.AccessibleTextRole, display_name)
                item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, f"{element_type.title()} equipment identity {element_id}; select to synchronize the canonical SLD selection and Inspector.")
                item.setToolTip(0, f"{display_name}\\nType: {display_type}\\nEquipment ID: {element_id}")
                group.addChild(item)

        documents_node = QTreeWidgetItem(["Documents"])
        documents_node.setFlags(documents_node.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        documents_node.setData(0, Qt.ItemDataRole.AccessibleTextRole, "Documents")
        documents_node.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Project-owned SLD documents. Activate a document row to open that exact document.")
        root.addChild(documents_node)
        for document in project.get("documents") or ():
            if isinstance(document, dict):
                document_item = QTreeWidgetItem([
                    str(document.get("name") or document.get("type") or "Document")
                    + (" (Active)" if document.get("active") is True else "")
                ])
                document_id = document.get("id")
                project_id = document.get("project_id")
                generation = document.get("activation_generation")
                if (
                    isinstance(document_id, str) and document_id.strip()
                    and isinstance(project_id, str) and project_id.strip()
                    and isinstance(generation, int) and not isinstance(generation, bool)
                    and generation >= 1
                ):
                    document_item.setData(0, 33, (document_id, project_id, generation))
                    document_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, str(document.get("name") or document.get("type") or "Document"))
                    document_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, f"SLD document {document_id}; project {project_id}, activation generation {generation}. Activate to open this exact document.")
                    document_item.setToolTip(0, "Activate this document in the current project.")
                else:
                    document_item.setFlags(document_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
                documents_node.addChild(document_item)

        studies = QTreeWidgetItem(["Study Cases"])
        studies.setFlags(studies.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        studies.setData(0, Qt.ItemDataRole.AccessibleTextRole, "Study Cases")
        studies.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Project study-case collection.")
        root.addChild(studies)
        workspace_id = self._hierarchy.get("workspace_id")
        if workspace_id:
            workspace_item = QTreeWidgetItem([f"Workspace: {workspace_id}"])
            workspace_item.setFlags(workspace_item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            workspace_item.setData(0, Qt.ItemDataRole.AccessibleTextRole, f"Workspace {workspace_id}")
            workspace_item.setData(0, Qt.ItemDataRole.AccessibleDescriptionRole, "Study workspace associated with the active project.")
            studies.addChild(workspace_item)

        root.setExpanded(True)
        network.setExpanded(True)
        for group in (network.child(i) for i in range(network.childCount())):
            group.setExpanded(True)
        documents_node.setExpanded(True)
        studies.setExpanded(True)


class EquipmentPaletteListWidget(QListWidget):
    """Equipment palette drag source carrying only a stable catalogue type."""

    MIME_TYPE = "application/x-gridforge-equipment-type"

    def startDrag(self, supported_actions: Any) -> None:
        item = self.currentItem()
        equipment_type = None if item is None else item.data(32)
        if not isinstance(equipment_type, str) or not equipment_type.strip():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(self.MIME_TYPE, equipment_type.encode("utf-8"))
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)


class EquipmentPanelWidget(QWidget):
    """Canonical Equipment Browser backed by the project-independent catalogue."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_equipment")
        self.setAccessibleName("SLD Equipment Library")
        self.setAccessibleDescription("Search and filter the canonical equipment catalogue. Activating an equipment type selects its registered creation tool; dragging a row carries only the stable catalogue type.")
        self._disposed = False
        self._equipment_registry: Any | None = None
        self._tool_manager: Any | None = None
        self._definitions: tuple[Any, ...] = ()
        self._visible_definitions: tuple[Any, ...] = ()
        self._selected_equipment_type: str | None = None
        self._active_tool_id: str | None = None
        self._properties_panel: Any | None = None
        self._symbol_registry: Any | None = None
        self._palette_symbol_adapter: PaletteSymbolAdapter | None = None

        self._search = QLineEdit(self)
        self._search.setPlaceholderText("Search components…")
        self._search.setObjectName("EquipmentSearch")
        self._search.setAccessibleName("Search equipment catalogue")
        self._search.setAccessibleDescription("Filter available electrical equipment by name, category, equipment type or tool identity.")
        self._search.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._category_filter = QComboBox(self)
        self._category_filter.setObjectName("EquipmentCategoryFilter")
        self._category_filter.setAccessibleName("Filter equipment by category")
        self._category_filter.setAccessibleDescription("Show all equipment categories or restrict the catalogue to one engineering category.")
        self._category_filter.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._category_filter.addItem("All categories", "")
        self._category_filter.setToolTip("Limit the equipment library to one catalogue category.")
        self._list = EquipmentPaletteListWidget(self)
        self._list.setDragEnabled(True)
        self._list.setViewMode(QListWidget.ViewMode.IconMode)
        self._list.setResizeMode(QListWidget.ResizeMode.Adjust)
        self._list.setMovement(QListWidget.Movement.Static)
        self._list.setIconSize(QSize(72, 52))
        self._list.setObjectName("EquipmentPalette")
        self._list.setAccessibleName("Available electrical equipment")
        self._list.setAccessibleDescription("Keyboard-navigable equipment catalogue. Activate a row to select its canonical creation tool; drag a row to begin placement.")
        self._list.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._list.setGridSize(QSize(112, 88))
        self._list.setWordWrap(True)
        tokens = resolve_style_tokens()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_sm_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        layout.setSpacing(tokens.space_sm_px)
        heading = QLabel("Equipment Library", self)
        heading.setAccessibleName("Equipment Library heading")
        layout.addWidget(heading)
        layout.addWidget(self._search)
        layout.addWidget(self._category_filter)
        layout.addWidget(self._list, 1)
        self._search.textChanged.connect(self._filter_equipment)
        self._category_filter.currentIndexChanged.connect(self._filter_equipment)
        self._list.itemClicked.connect(self._on_item_clicked)

    @property
    def equipment_registry(self) -> Any | None:
        return self._equipment_registry

    @property
    def equipment_definitions(self) -> tuple[Any, ...]:
        return self._definitions

    @property
    def selected_equipment_type(self) -> str | None:
        return self._selected_equipment_type

    @property
    def active_tool_id(self) -> str | None:
        return self._active_tool_id

    def bind_equipment_runtime(self, equipment_registry: Any, tool_manager: Any, properties_panel: Any | None = None, symbol_registry: Any | None = None) -> None:
        """Receive the canonical catalogue and live ToolManager from composition."""
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Equipment Browser.")
        if equipment_registry is None or not callable(getattr(equipment_registry, "catalogue", None)):
            raise TypeError("equipment_registry must provide catalogue().")
        if tool_manager is None or not callable(getattr(tool_manager, "activate", None)):
            raise TypeError("tool_manager must provide activate().")
        if symbol_registry is None:
            raise TypeError("symbol_registry must be the canonical SymbolRegistry.")
        self._symbol_registry = symbol_registry
        self._palette_symbol_adapter = PaletteSymbolAdapter(symbol_registry)
        self._equipment_registry = equipment_registry
        self._tool_manager = tool_manager
        self._properties_panel = properties_panel
        self._definitions = tuple(equipment_registry.catalogue())
        previous_category = self._category_filter.currentData()
        categories = tuple(sorted({str(item.category) for item in self._definitions if str(item.category).strip()}, key=str.casefold))
        self._category_filter.blockSignals(True)
        self._category_filter.clear()
        self._category_filter.addItem("All categories", "")
        for category in categories:
            self._category_filter.addItem(category, category)
        restored_index = self._category_filter.findData(previous_category)
        self._category_filter.setCurrentIndex(restored_index if restored_index >= 0 else 0)
        self._category_filter.blockSignals(False)
        self._rebuild_equipment_list()

    def dispose(self) -> None:
        """Release retained catalogue, tool and Inspector references."""
        if self._disposed:
            return
        self._disposed = True
        self._equipment_registry = None
        self._tool_manager = None
        self._properties_panel = None
        self._symbol_registry = None
        self._palette_symbol_adapter = None
        self._definitions = ()
        self._visible_definitions = ()
        self._selected_equipment_type = None
        self._active_tool_id = None
        self._list.clear()

    def _rebuild_equipment_list(self) -> None:
        query = self._search.text().strip().casefold()
        category_filter = str(self._category_filter.currentData() or "")
        self._visible_definitions = tuple(
            definition for definition in self._definitions
            if (not category_filter or str(definition.category) == category_filter)
            and (
                not query
                or query in str(definition.display_name).casefold()
                or query in str(definition.category).casefold()
                or query in str(definition.equipment_type).casefold()
                or query in str(definition.tool_id).casefold()
            )
        )
        self._list.clear()
        for definition in self._visible_definitions:
            self._list.addItem(definition.display_name)
            item = self._list.item(self._list.count() - 1)
            if self._palette_symbol_adapter is None:
                raise RuntimeError("Equipment palette symbol adapter is not configured.")
            item.setIcon(self._palette_symbol_adapter.icon_for(definition.symbol_id))
            item.setToolTip(
                f"{definition.display_name}\\n"
                f"Category: {definition.category}\\n"
                f"Equipment type: {definition.equipment_type}\\n"
                f"Tool: {definition.tool_id}\\n"
                f"Symbol: {definition.symbol_id}"
            )
            item.setData(32, definition.equipment_type)
            item.setData(Qt.ItemDataRole.AccessibleTextRole, str(definition.display_name))
            item.setData(
                Qt.ItemDataRole.AccessibleDescriptionRole,
                f"Category {definition.category}; equipment type {definition.equipment_type}; "
                f"creation tool {definition.tool_id}; symbol {definition.symbol_id}. "
                "Activate to select the canonical creation tool or drag to place a preview.",
            )

    def _filter_equipment(self, _value: Any = None) -> None:
        if self._equipment_registry is not None:
            self._rebuild_equipment_list()

    def select_equipment_type(self, equipment_type: str | None) -> None:
        if equipment_type is None:
            self._selected_equipment_type = None
            return
        for definition in self._definitions:
            if definition.equipment_type == equipment_type:
                self._selected_equipment_type = equipment_type
                return
        raise KeyError(f"Unknown catalogue equipment type: {equipment_type!r}")

    def activate_selected_equipment(self) -> Any:
        if self._selected_equipment_type is None:
            raise RuntimeError("No equipment type is selected.")
        return self.activate_equipment(self._selected_equipment_type)

    def activate_equipment(self, equipment_type: str) -> Any:
        if self._tool_manager is None:
            raise RuntimeError("Equipment Browser has not been composed with ToolManager.")
        if self._equipment_registry is None:
            raise RuntimeError("Equipment Browser has no EquipmentRegistry.")
        definition = self._equipment_registry.require(equipment_type)
        self._selected_equipment_type = definition.equipment_type
        tool_id = definition.tool_id

        # Palette selection is an explicit user request to change equipment.
        # If another creation session is active, cancel that transient session
        # through ToolManager before requesting the new tool.  ToolManager
        # intentionally rejects implicit destruction of an active draft.
        active_tool_id = self._tool_manager.active_tool_id
        explicit_creation_switch = (
            active_tool_id is not None
            and active_tool_id != tool_id
        )

        tool = self._tool_manager.activate(
            tool_id,
            cancel_active_creation=explicit_creation_switch,
        )
        self._active_tool_id = self._tool_manager.active_tool_id
        if self._properties_panel is not None:
            setter = getattr(self._properties_panel, "set_creation_draft", None)
            if callable(setter):
                setter(self._tool_manager.creation_context.draft)
        return tool

    def configure_active_tool(self, **parameters: Any) -> None:
        """Compatibility adapter into the canonical CreationDraft."""
        if self._tool_manager is None:
            raise RuntimeError("Equipment Browser has not been composed with ToolManager.")
        if not parameters:
            raise ValueError("Creation parameters must not be empty.")
        self._tool_manager.creation_context.update_many(parameters)
        if self._properties_panel is not None:
            setter = getattr(self._properties_panel, "set_creation_draft", None)
            if callable(setter):
                setter(self._tool_manager.creation_context.draft)

    def _on_item_clicked(self, item: Any) -> None:
        equipment_type = item.data(32)
        if not equipment_type:
            return
        self.activate_equipment(str(equipment_type))


class PropertiesPanelWidget(QWidget):
    """Qt realization of the canonical PropertiesPanel projection."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("GridForgePanel_properties")
        self.logical_panel = PropertiesPanel()
        self.logical_panel.on_create()
        self._engineering_editor: EngineeringParameterEditor | None = None
        self._transformer_configuration_editor = TransformerConfigurationEditor(self)
        self._ct_secondary_channel_editor = CTSecondaryChannelEditor(self)
        self._ct_secondary_circuit_panel = CTSecondaryCircuitPanel(self)
        self._instrumentation_schedule_export_panel = InstrumentationWiringScheduleExportPanel(self)
        self._ct_transient_model_editor = CTTransientModelEditor(self)
        self._voltage_transformer_secondary_circuit_panel = VoltageTransformerSecondaryCircuitPanel(self)
        self._branch_conductor_configuration_editor = BranchConductorConfigurationEditor(self)
        self._branch_endpoint_replacement_panel = BranchEndpointReplacementPanel(self)
        self._sampling_filter_profile_editor = SamplingFilterProfileEditor(self)
        self._phase_domain_conductor_panel = PhaseDomainConductorPanel(self)
        self._application: Any | None = None
        self._parameter_controls: dict[str, QWidget] = {}
        self._parameter_states: dict[str, EngineeringParameterState] = {}
        self._apply_button: QPushButton | None = None
        self._validation_label: QLabel | None = None
        self._form_layout: QFormLayout | None = None
        self._creation_context: CreationContext | None = None
        self._creation_mode = False
        self._creation_controller: Any | None = None
        self._configuration_signal_bindings: list[tuple[Any, Callable[..., Any]]] = []
        self._apply_changes_connected = True
        self._place_draft_connected = False
        self._commit_network_button: QPushButton | None = None
        self._single_target_container: QWidget | None = None
        self._batch_table: QTableWidget | None = None
        self._batch_status_label: QLabel | None = None
        self._batch_targets: tuple[ProjectionState, ...] = ()
        self._batch_parameters: tuple[EngineeringParameterState, ...] = ()
        self._batch_apply_button: QPushButton | None = None
        self._async_commit_dispatcher: Any | None = None
        self._build_controls()

    def _build_controls(self) -> None:
        tokens = resolve_style_tokens()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(tokens.space_sm_px)
        self._scroll_area = QScrollArea(self)
        self._scroll_area.setObjectName("PropertiesInspectorScrollArea")
        self._scroll_area.setWidgetResizable(True)
        self._scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._scroll_area.setFocusPolicy(Qt.NoFocus)
        self._single_target_container = QWidget()
        self._single_target_container.setObjectName("PropertiesInspectorScrollContent")
        single_layout = QVBoxLayout(self._single_target_container)
        single_layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_sm_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        single_layout.setSpacing(tokens.space_md_px)
        self._scroll_area.setWidget(self._single_target_container)
        root.addWidget(self._scroll_area, 1)
        self._form_layout = QFormLayout()
        self._form_layout.setFormAlignment(Qt.AlignTop)
        self._form_layout.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self._form_layout.setFieldGrowthPolicy(
            QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow
        )
        self._form_layout.setRowWrapPolicy(
            QFormLayout.RowWrapPolicy.WrapLongRows
        )
        self._form_layout.setHorizontalSpacing(tokens.space_md_px)
        self._form_layout.setVerticalSpacing(tokens.space_sm_px)
        single_layout.addLayout(self._form_layout)
        single_layout.addWidget(self._transformer_configuration_editor)
        single_layout.addWidget(self._ct_secondary_channel_editor)
        single_layout.addWidget(self._ct_secondary_circuit_panel)
        single_layout.addWidget(self._instrumentation_schedule_export_panel)
        single_layout.addWidget(self._ct_transient_model_editor)
        single_layout.addWidget(self._voltage_transformer_secondary_circuit_panel)
        single_layout.addWidget(self._branch_conductor_configuration_editor)
        single_layout.addWidget(self._branch_endpoint_replacement_panel)
        single_layout.addWidget(self._sampling_filter_profile_editor)
        single_layout.addWidget(self._phase_domain_conductor_panel)
        self._annotation_layout = QFormLayout()
        single_layout.addWidget(QLabel("SLD Data Annotations", self))
        single_layout.addLayout(self._annotation_layout)
        self._symbol_review_layout = QFormLayout()
        single_layout.addWidget(QLabel("Symbol Standard / Variant Review", self))
        single_layout.addLayout(self._symbol_review_layout)
        self._symbol_registry: Any | None = None
        self._symbol_equipment_registry: Any | None = None
        self._symbol_variant_combo: QComboBox | None = None
        self._symbol_variant_detail: QLabel | None = None
        self._symbol_variant_details: dict[str, str] = {}
        self._sld_controller: Any | None = None
        self._sld_selection_manager: Any | None = None
        self._disposed = False
        self._dispose_complete = False
        self._sld_tool_manager: Any | None = None
        self._diagnostic_locator: Callable[[Any, str], bool] | None = None
        self._render_diagnostics_provider: Callable[[], Any] | None = None
        self._last_commit_diagnostics: tuple[DraftValidationDiagnostic, ...] = ()
        self._instrumentation_wiring_navigator: Any | None = None
        self._sld_selection_ids: tuple[str, ...] = ()
        self._sld_annotations_cleared = False
        footer = QWidget(self)
        footer.setObjectName("PropertiesInspectorActionFooter")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_xs_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        footer_layout.setSpacing(tokens.space_xs_px)
        self._validation_label = QLabel("Select an element to inspect.", footer)
        self._validation_label.setObjectName("PropertiesInspectorStatus")
        self._validation_label.setProperty("role", "validationInfo")
        self._validation_label.setWordWrap(True)
        footer_layout.addWidget(self._validation_label)
        self._commit_diagnostics = QListWidget(footer)
        self._commit_diagnostics.setObjectName("CommitNetworkDiagnostics")
        self._commit_diagnostics.setMaximumHeight(tokens.commit_diagnostics_max_height_px)
        self._commit_diagnostics.setWordWrap(True)
        self._commit_diagnostics.setToolTip(
            "Select a validation diagnostic to focus its affected equipment, terminal or connection."
        )
        self._commit_diagnostics.itemClicked.connect(self._navigate_commit_diagnostic)
        self._commit_diagnostics.hide()
        footer_layout.addWidget(self._commit_diagnostics)
        action_row = QHBoxLayout()
        self._apply_button = QPushButton("Apply / Commit", footer)
        self._apply_button.setObjectName("PropertiesInspectorApplyCommit")
        self._apply_button.setProperty("role", "primaryAction")
        self._apply_button.setEnabled(False)
        self._apply_button.clicked.connect(self._apply_changes)
        action_row.addWidget(self._apply_button, 1)
        self._commit_network_button = QPushButton("Commit Network", footer)
        self._commit_network_button.setObjectName("PropertiesInspectorCommitNetwork")
        self._commit_network_button.setProperty("role", "commitNetworkAction")
        self._commit_network_button.setEnabled(False)
        self._commit_network_button.clicked.connect(self._commit_network)
        action_row.addWidget(self._commit_network_button, 1)
        self._recommission_button = QPushButton("Recommission legacy identity", footer)
        self._recommission_button.setObjectName("PropertiesInspectorRecommission")
        self._recommission_button.setProperty("role", "secondaryAction")
        self._recommission_button.setToolTip(
            "Review the live Core incarnation and explicitly recommission this legacy SLD binding."
        )
        self._recommission_button.clicked.connect(self._recommission_selected_sld_equipment)
        self._recommission_button.hide()
        action_row.addWidget(self._recommission_button, 1)
        footer_layout.addLayout(action_row)
        self._action_footer = footer
        root.addWidget(footer, 0)
        self._refresh_inspector_tab_order()
        self._batch_status_label = QLabel("Select compatible equipment to edit parameters in a table.", self)
        self._batch_status_label.setWordWrap(True)
        self._batch_status_label.setProperty("role", "validationInfo")
        root.addWidget(self._batch_status_label)
        self._batch_table = QTableWidget(self)
        self._batch_table.setObjectName("EngineeringBatchEditor")
        self._batch_table.setAlternatingRowColors(True)
        root.addWidget(self._batch_table)
        self._batch_apply_button = QPushButton("Apply Batch", self)
        self._batch_apply_button.setProperty("role", "primaryAction")
        self._batch_apply_button.clicked.connect(self._apply_batch_changes)
        root.addWidget(self._batch_apply_button)
        self._batch_status_label.hide()
        self._batch_table.hide()
        self._batch_apply_button.hide()
        self._apply_inspector_accessibility()

    @staticmethod
    def _inspector_section_heading(title: str, parent: QWidget) -> QLabel:
        """Create a full-width semantic heading for a projected Inspector section."""
        heading = QLabel(title, parent)
        heading.setObjectName("InspectorSectionHeading")
        heading.setProperty("role", "sectionTitle")
        heading.setAccessibleName(title)
        heading.setAccessibleDescription(f"{title} section in the SLD Properties Inspector.")
        return heading

    def _apply_inspector_accessibility(self) -> None:
        """Refresh accessible identity for persistent and dynamically rebuilt Inspector controls."""
        self.setAccessibleName("SLD Properties Inspector")
        self.setAccessibleDescription("Inspect the selected canonical equipment or connection, review engineering parameters and associations, and submit edits through Application commands.")
        named = (
            (self._scroll_area, "Inspector engineering properties", "Scrollable selected-equipment identity, engineering parameters and discipline-specific configuration editors."),
            (self._validation_label, "Inspector validation and command status", "Reports selection context, engineering validation feedback and Application command outcomes."),
            (self._commit_diagnostics, "Draft network commit diagnostics", "Select a diagnostic to navigate to the affected equipment, terminal or connection."),
            (self._apply_button, "Apply Inspector changes or place draft equipment", "Submit selected equipment parameter edits or place the configured draft through the existing Application boundary."),
            (self._commit_network_button, "Commit draft network", "Validate and commit the current DraftNetwork through the canonical commit workflow."),
            (self._batch_status_label, "Batch Inspector status", "Explains compatibility and mixed-value state for the selected equipment batch."),
            (self._batch_table, "Batch engineering parameter editor", "Edit compatible non-topology engineering parameters across the selected equipment rows."),
            (self._batch_apply_button, "Apply batch engineering changes", "Submit the batch parameter edits through the canonical Application command path."),
        )
        for widget, name, description in named:
            if widget is not None:
                widget.setAccessibleName(name)
                widget.setAccessibleDescription(description)
        for editor, name, description in (
            (self._transformer_configuration_editor, "Transformer configuration", "Inspect and edit the selected transformer's canonical winding and configuration data."),
            (self._ct_secondary_channel_editor, "CT secondary measurement channels", "Inspect and edit CT secondary channel configuration through Application commands."),
            (self._ct_secondary_circuit_panel, "CT physical secondary circuits", "Author explicit S1/S2 carrier routes, shorting-link and test-disconnect terminal identities, and declared circuit state through Application commands; this editor does not operate hardware."),
            (self._instrumentation_schedule_export_panel, "Instrumentation wiring schedule export", "Export project-scoped canonical cable/core, terminal, CT/PT secondary, interconnection, point-to-point, instrument-loop and endpoint-reconciliation schedules as separate CSV files with an incompleteness report. Existing files are never overwritten."),
            (self._ct_transient_model_editor, "CT transient model", "Inspect and edit the CT secondary transient and saturation model."),
            (self._voltage_transformer_secondary_circuit_panel, "PT/CVT secondary circuit", "Inspect and edit the voltage instrument secondary circuit and wiring associations."),
            (self._phase_domain_conductor_panel, "Phase-domain conductor configuration", "Inspect physical conductor identity, connectivity and phase-domain attributes."),
        ):
            editor.setAccessibleName(name)
            editor.setAccessibleDescription(description)
        interactive_types = (QLineEdit, QComboBox, QCheckBox, QDoubleSpinBox, QPushButton, QListWidget, QTreeWidget, QTableWidget)
        for widget in self.findChildren(QWidget):
            if isinstance(widget, interactive_types):
                widget.setFocusPolicy(Qt.StrongFocus)
                if widget.accessibleName():
                    continue
                label = self._form_layout.labelForField(widget) if self._form_layout is not None else None
                label_text = label.text().replace("&", "").strip() if label is not None else ""
                placeholder = widget.placeholderText() if isinstance(widget, QLineEdit) else ""
                object_name = widget.objectName().replace("_", " ").strip()
                accessible_name = label_text or placeholder or object_name or widget.toolTip().strip()
                if accessible_name:
                    widget.setAccessibleName(accessible_name)
                if not widget.accessibleDescription():
                    tooltip = widget.toolTip().strip()
                    if tooltip:
                        description = tooltip
                    elif isinstance(widget, (QLineEdit, QComboBox, QCheckBox, QDoubleSpinBox)):
                        description = (
                            f"{accessible_name}. Edit or select the engineering value for the current SLD selection; "
                            "validation and persistence remain under the existing Application command workflow."
                        )
                    elif isinstance(widget, QPushButton):
                        description = (
                            f"{accessible_name}. Activate this Inspector action to submit the described operation "
                            "through the existing Application command boundary."
                        )
                    else:
                        description = (
                            f"{accessible_name}. Inspect or select the current SLD engineering record; "
                            "the Inspector remains a presentation projection of canonical project state."
                        )
                    widget.setAccessibleDescription(description)

    def _refresh_inspector_tab_order(self) -> None:
        """Keep focus traversal aligned with scroll content and persistent footer."""
        self._apply_inspector_accessibility()
        ordered: list[QWidget] = []

        def collect(layout: Any) -> None:
            if layout is None:
                return
            for index in range(layout.count()):
                item = layout.itemAt(index)
                nested = item.layout()
                if nested is not None:
                    collect(nested)
                    continue
                widget = item.widget()
                if widget is None:
                    continue
                child_layout = widget.layout()
                if child_layout is not None:
                    collect(child_layout)
                elif widget.focusPolicy() != Qt.NoFocus:
                    ordered.append(widget)

        collect(self._single_target_container.layout())
        collect(self._action_footer.layout())
        for previous, current in zip(ordered, ordered[1:]):
            if previous.window() is current.window():
                QWidget.setTabOrder(previous, current)

    def bind_async_commit_dispatcher(self, dispatcher: Any) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Properties panel.")
        """Bind the composition-owned async completion authority."""
        if dispatcher is None or not callable(getattr(dispatcher, "register", None)):
            raise TypeError("dispatcher must expose register().")
        self._async_commit_dispatcher = dispatcher

    def bind_configuration_runtime(self, application: Any, creation_context: CreationContext | None = None, controller: Any | None = None) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Properties panel.")
        if self._application is not None or self._creation_controller is not None or self._configuration_signal_bindings:
            self.unbind_configuration_runtime()
        self._application = application
        self._engineering_editor = EngineeringParameterEditor(application)
        self._transformer_configuration_editor.bind_application(application)
        self._ct_secondary_channel_editor.bind_application(application)
        self._ct_secondary_circuit_panel.bind_application(application)
        self._instrumentation_schedule_export_panel.bind_application(application)
        self._ct_transient_model_editor.bind_application(application)
        self._ct_secondary_channel_editor.set_target(self.logical_panel.target)
        self._ct_secondary_circuit_panel.set_target(self.logical_panel.target)
        self._voltage_transformer_secondary_circuit_panel.bind_application(application)
        self._sampling_filter_profile_editor.bind_application(application)
        self._phase_domain_conductor_panel.bind_application(application)
        self._voltage_transformer_secondary_circuit_panel.set_target(self.logical_panel.target)
        self._branch_conductor_configuration_editor.bind_application(application)
        self._branch_conductor_configuration_editor.set_target(self.logical_panel.target)
        self._branch_endpoint_replacement_panel.bind_application(application)
        self._branch_endpoint_replacement_panel.set_target(self.logical_panel.target)
        self._creation_context = creation_context
        self._creation_controller = controller
        if controller is not None:
            for signal_name, callback in (
                ("tool_changed", self._on_tool_changed),
                ("state_changed", self._refresh_commit_network_action),
            ):
                signal = getattr(controller, signal_name, None)
                connect = getattr(signal, "connect", None)
                if callable(connect):
                    connect(callback)
                    self._configuration_signal_bindings.append((signal, callback))
        self._refresh_commit_network_action()

    def unbind_configuration_runtime(self) -> None:
        """Disconnect runtime observers before the Properties panel is detached."""
        failures: list[BaseException] = []
        remaining_bindings: list[tuple[Any, Callable[..., Any]]] = []
        for signal, callback in reversed(self._configuration_signal_bindings):
            disconnect = getattr(signal, "disconnect", None)
            if not callable(disconnect):
                remaining_bindings.append((signal, callback))
                continue
            try:
                disconnect(callback)
            except (RuntimeError, TypeError):
                # Already disconnected is the idempotent teardown case.
                pass
            except BaseException as exc:
                failures.append(exc)
                remaining_bindings.append((signal, callback))
        self._configuration_signal_bindings = list(reversed(remaining_bindings))

        for editor in (
            self._ct_secondary_channel_editor,
            self._ct_secondary_circuit_panel,
            self._instrumentation_schedule_export_panel,
            self._voltage_transformer_secondary_circuit_panel,
            self._branch_endpoint_replacement_panel,
        ):
            try:
                editor.unbind_application()
            except BaseException as exc:
                failures.append(exc)
        try:
            self._ct_transient_model_editor.dispose()
        except BaseException as exc:
            failures.append(exc)
        if failures:
            raise BaseExceptionGroup("Properties panel runtime observer teardown failed.", failures)

        self._engineering_editor = None
        self._application = None
        self._creation_context = None
        self._creation_controller = None
        self._refresh_commit_network_action()

    def bind_sld_annotation_runtime(
        self,
        *,
        controller: Any,
        selection_manager: Any,
        tool_manager: Any | None = None,
        render_diagnostics_provider: Callable[[], Any] | None = None,
    ) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Properties panel.")
        self,
        *,
        controller: Any,
        selection_manager: Any,
        tool_manager: Any | None = None,
        render_diagnostics_provider: Callable[[], Any] | None = None,
    ) -> None:
        """Bind annotation editing to the canonical SLD controller and selection authority."""
        if controller is None or not callable(getattr(controller, "set_annotation_blocks", None)):
            raise TypeError("controller must provide set_annotation_blocks().")
        if tool_manager is not None and not (
            callable(getattr(tool_manager, "activate", None))
            and callable(getattr(tool_manager, "get_tool", None))
        ):
            raise TypeError("tool_manager must provide activate() and get_tool().")
        if (
            selection_manager is None
            or not callable(getattr(selection_manager, "select_single", None))
            or not callable(getattr(selection_manager, "get_selected_ids", None))
        ):
            raise TypeError("selection_manager must be the canonical selection manager.")
        if render_diagnostics_provider is not None and not callable(render_diagnostics_provider):
            raise TypeError("render_diagnostics_provider must be callable or None.")
        signal = getattr(selection_manager, "selection_state_changed", None)
        connect = getattr(signal, "connect", None)
        if not callable(connect):
            raise TypeError("selection_manager must expose selection_state_changed.connect().")
        if (
            self._sld_controller is controller
            and self._sld_selection_manager is selection_manager
            and self._sld_tool_manager is tool_manager
        ):
            self._render_diagnostics_provider = render_diagnostics_provider
            self._refresh_sld_annotation_controls()
            return
        self.unbind_sld_annotation_runtime()
        connect(self._on_sld_selection_changed)
        self._sld_controller = controller
        self._sld_selection_manager = selection_manager
        self._sld_tool_manager = tool_manager
        self._render_diagnostics_provider = render_diagnostics_provider
        self._sld_selection_ids = self._read_sld_selection_ids()
        self._refresh_sld_annotation_controls()

    def _activate_terminal_wire_reconnect(self, connection_id: str) -> None:
        """Focus a committed or draft Simple Wire, then arm canonical reconnect."""
        controller = self._creation_controller
        set_tool = getattr(controller, "set_tool", None)
        manager_getter = getattr(controller, "get_tool_manager", None)
        if not callable(set_tool) or not callable(manager_getter):
            if self._validation_label is not None:
                self._validation_label.setText(
                    "Reconnect unavailable: the SLD Select Tool is not bound to this Inspector."
                )
            return
        try:
            set_tool("select", cancel_active_creation=True)
            manager = manager_getter()
            get_tool = getattr(manager, "get_tool", None)
            select_tool = get_tool("select") if callable(get_tool) else None
            focus_wire = getattr(select_tool, "select_simple_wire_for_reconnect", None)
            if not callable(focus_wire) or not focus_wire(connection_id):
                if self._validation_label is not None:
                    self._validation_label.setText(
                        f"Reconnect unavailable: Simple Wire {connection_id} is not present "
                        "in the active SLD projection, or its layer is locked."
                    )
                return
            arm_reconnect = getattr(select_tool, "arm_selected_simple_wire_reconnect", None)
            if not callable(arm_reconnect) or not arm_reconnect():
                if self._validation_label is not None:
                    self._validation_label.setText(
                        f"Reconnect unavailable: {connection_id} could not be validated "
                        "against the active Core/Draft network and document."
                    )
                return
        except (RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Reconnect unavailable: {exc}")
            return
        if self._validation_label is not None:
            self._validation_label.setText(
                f"Reconnect armed for {connection_id}. Choose S (source) or T (target), "
                "then snap the replacement endpoint. Escape cancels; the opposite endpoint and route are preserved."
            )

    def bind_instrumentation_wiring_navigator(self, navigator: Any) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Properties panel.")
        """Bind the host-composed, read-only cross-canvas instrumentation navigator."""
        if navigator is None or not callable(getattr(navigator, "provenance_targets", None)) or not callable(
            getattr(navigator, "navigate_to_consumer", None)
        ):
            raise TypeError("navigator must provide provenance_targets() and navigate_to_consumer().")
        self._instrumentation_wiring_navigator = navigator
        self._refresh_sld_annotation_controls()

    def bind_symbol_review_runtime(self, *, symbol_registry: Any, equipment_registry: Any) -> None:
        if self._disposed:
            raise RuntimeError("Cannot bind a disposed Properties panel.")
        """Bind read-only symbol catalogue review to canonical registries."""
        if symbol_registry is None or not callable(getattr(symbol_registry, "variants_for_family", None)):
            raise TypeError("symbol_registry must provide variants_for_family().")
        if equipment_registry is None or not callable(getattr(equipment_registry, "approved_symbol_variants", None)):
            raise TypeError("equipment_registry must provide approved_symbol_variants().")
        self._symbol_registry = symbol_registry
        self._symbol_equipment_registry = equipment_registry
        self._refresh_symbol_variant_review_controls()

    def _refresh_symbol_variant_review_controls(self) -> None:
        layout = self._symbol_review_layout
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._symbol_variant_combo = None
        self._symbol_variant_detail = None
        self._symbol_variant_details = {}

        controller = self._sld_controller
        document = getattr(controller, "active_document", None) if controller is not None else None
        node = self._selected_sld_node()
        if document is None or node is None:
            layout.addRow(QLabel("Select one SLD equipment node to review its symbol family.", self))
            self._refresh_inspector_tab_order()
            return
        provider = self._render_diagnostics_provider
        if callable(provider):
            try:
                diagnostics = tuple(provider() or ())
            except Exception as exc:
                diagnostics = ()
                layout.addRow(QLabel(f"Render diagnostics unavailable: {exc}", self))
            matching = tuple(
                diagnostic for diagnostic in diagnostics
                if (
                    getattr(diagnostic, "node_id", None) == node.node_id
                    or (
                        getattr(diagnostic, "equipment_id", None) is not None
                        and getattr(diagnostic, "equipment_id", None) == node.equipment_id
                    )
                )
            )
            for diagnostic in matching:
                detail_lines = [
                    f"Render failure [{getattr(diagnostic, 'code', None) or 'UNCLASSIFIED'}]",
                    f"Stage: {getattr(diagnostic, 'realization_stage', None) or 'unknown'}",
                    f"Category: {getattr(diagnostic, 'category', None) or 'unknown'}",
                    f"Requested representation: {getattr(diagnostic, 'requested_presentation', None) or 'default/unknown'}",
                    f"Symbol: {getattr(diagnostic, 'symbol_id', None) or 'not resolved'}",
                    str(getattr(diagnostic, "message", diagnostic)),
                    "Correction: review the approved candidates below. Only variants that pass the existing equipment-terminal contract and approval gate can be applied.",
                ]
                diagnostic_label = QLabel("\n".join(detail_lines), self)
                diagnostic_label.setObjectName("SLDSymbolRenderFailureDetails")
                diagnostic_label.setWordWrap(True)
                diagnostic_label.setProperty("role", "validationError")
                diagnostic_label.setAccessibleName("Selected SLD equipment symbol rendering failure")
                diagnostic_label.setAccessibleDescription("Read-only renderer failure details. Approved symbol variant changes remain separately gated below.")
                layout.addRow(diagnostic_label)

        if self._symbol_registry is None or self._symbol_equipment_registry is None:
            layout.addRow(QLabel("Symbol catalogue review runtime is not bound.", self))
            self._refresh_inspector_tab_order()
            return

        element_type = (
            node.read_model.element_type
            if getattr(node, "read_model", None) is not None
            else node.properties.get("element_type")
        )
        try:
            equipment_type = equipment_type_for_semantic(semantic_type(element_type))
            equipment = self._symbol_equipment_registry.require(equipment_type)
            canonical = self._symbol_registry.require(equipment.symbol_id)
            variants = self._symbol_registry.variants_for_family(canonical.symbol_family_id)
            approved = {
                item.symbol_id
                for item in self._symbol_equipment_registry.approved_symbol_variants(
                    equipment_type, self._symbol_registry
                )
            }
        except (KeyError, TypeError, ValueError) as exc:
            layout.addRow(QLabel(f"Symbol review unavailable: {exc}", self))
            self._refresh_inspector_tab_order()
            return

        current_symbol_id = (
            getattr(getattr(node, "presentation", None), "symbol_id", None)
            or canonical.symbol_id
        )
        combo = QComboBox(self)
        combo.setObjectName("SymbolVariantReviewSelector")
        for definition in variants:
            label = (
                f"{definition.display_name} · {definition.standard_id} · "
                f"{definition.variant_id}"
            )
            combo.addItem(label, definition.symbol_id)
            report = reconcile_terminal_contract(
                equipment,
                creation_definition=equipment.creation_definition,
                symbol_definition=definition,
            )
            compatible = not report.errors
            is_approved = definition.symbol_id in approved
            anchor_lines = []
            anchor_names = sorted(set(canonical.terminal_anchors) | set(definition.terminal_anchors))
            for name in anchor_names:
                base_anchor = canonical.terminal_anchors.get(name)
                candidate_anchor = definition.terminal_anchors.get(name)
                if base_anchor is None:
                    anchor_lines.append(f"{name}: missing in canonical; candidate={candidate_anchor}")
                elif candidate_anchor is None:
                    anchor_lines.append(f"{name}: canonical={base_anchor}; missing in candidate")
                else:
                    anchor_lines.append(
                        f"{name}: canonical=({base_anchor[0]:g}, {base_anchor[1]:g}) "
                        f"candidate=({candidate_anchor[0]:g}, {candidate_anchor[1]:g})"
                    )
            review_text = [
                f"Symbol ID: {definition.symbol_id}",
                f"Family: {definition.symbol_family_id}",
                f"Catalogue standard namespace: {definition.standard_id}",
                f"Variant: {definition.variant_id}",
                (
                    f"Approved standard reference: {definition.standard_reference_id or 'Not recorded'}"
                    if definition.review_status == "approved"
                    else f"Unapproved standard reference: {definition.standard_reference_id or 'Not recorded'}"
                ),
                f"Review status: {definition.review_status}",
                f"Geometry reviewed: {'Yes' if definition.geometry_reviewed else 'No'}",
                f"Terminal anchors reviewed: {'Yes' if definition.terminal_anchors_reviewed else 'No'}",
                f"Geometry review evidence: {definition.geometry_review_reference_id or 'Not recorded'}",
                f"Terminal-anchor review evidence: {definition.terminal_anchor_review_reference_id or 'Not recorded'}",
                f"Source document: {definition.source_document_title or 'Not recorded'}",
                f"Source revision: {definition.source_document_revision or 'Not recorded'}",
                f"Source-use status: {definition.source_use_status}",
                f"Source-use scope: {definition.source_use_scope}",
                f"Equipment terminal contract: {'Compatible' if compatible else 'INCOMPATIBLE'}",
                f"Selectable: {'Yes' if is_approved else 'No — approval gate not satisfied'}",
                "Terminal-anchor comparison (local symbol coordinates):",
                *(anchor_lines or ["No terminal anchors declared."]),
            ]
            if report.errors:
                review_text.append("Contract findings: " + " ".join(report.errors))
            self._symbol_variant_details[definition.symbol_id] = "\n".join(review_text)

        current_index = combo.findData(current_symbol_id)
        combo.setCurrentIndex(current_index if current_index >= 0 else 0)
        detail = QLabel(self)
        detail.setObjectName("SymbolVariantReviewDetails")
        detail.setWordWrap(True)
        detail.setText(self._symbol_variant_details.get(
            str(combo.currentData()), "No symbol variant details are available."
        ))
        apply_button = QPushButton("Apply Approved Variant", self)
        apply_button.setObjectName("ApplyApprovedSymbolVariant")
        selected_id = str(combo.currentData() or "")
        apply_button.setEnabled(
            selected_id in approved and selected_id != current_symbol_id
        )
        combo.currentIndexChanged.connect(
            lambda _index: (
                detail.setText(
                    self._symbol_variant_details.get(
                        str(combo.currentData()), "No symbol variant details are available."
                    )
                ),
                apply_button.setEnabled(
                    str(combo.currentData() or "") in approved
                    and str(combo.currentData() or "") != current_symbol_id
                ),
            )
        )
        apply_button.clicked.connect(self._apply_selected_symbol_variant)
        layout.addRow("Catalogue candidate", combo)
        layout.addRow(detail)
        layout.addRow(apply_button)
        if not approved:
            layout.addRow(QLabel(
                "Variant application is disabled: no candidate in this equipment family "
                "has passed standard-reference, geometry, anchor, and equipment-contract approval.",
                self,
            ))
        self._symbol_variant_combo = combo
        self._symbol_variant_detail = detail
        self._refresh_inspector_tab_order()

    def _apply_selected_symbol_variant(self) -> None:
        """Apply an approved variant through SLDController's presentation command."""
        controller = self._sld_controller
        node = self._selected_sld_node()
        combo = self._symbol_variant_combo
        if controller is None or node is None or combo is None:
            return
        candidate_id = str(combo.currentData() or "")
        if not candidate_id:
            return
        element_type = (
            node.read_model.element_type
            if getattr(node, "read_model", None) is not None
            else node.properties.get("element_type")
        )
        try:
            equipment_type = equipment_type_for_semantic(semantic_type(element_type))
            equipment = self._symbol_equipment_registry.require(equipment_type)
            canonical = self._symbol_registry.require(equipment.symbol_id)
            candidate = self._symbol_registry.require(candidate_id)
            approved = self._symbol_equipment_registry.approved_symbol_variants(
                equipment_type, self._symbol_registry
            )
            if candidate_id == canonical.symbol_id or not any(
                item.symbol_id == candidate_id for item in approved
            ):
                raise ValueError("Selected symbol variant is not approved for this equipment contract.")
            if candidate.symbol_family_id != canonical.symbol_family_id:
                raise ValueError("Selected symbol variant is outside the canonical equipment family.")
            current = node.presentation
            symbol = SymbolFactory(self._symbol_registry).create(
                candidate_id,
                scale=float(getattr(current, "scale", 1.0)),
                rotation=float(getattr(current, "rotation", 0.0)),
                visible=bool(getattr(current, "visible", True)),
                representation_id=str(getattr(current, "representation_id", "symbol")),
                properties=dict(getattr(current, "properties", {}) or {}),
            )
            controller.set_node_presentation(node.node_id, symbol)
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Symbol variant update rejected: {exc}")
            return
        self._refresh_sld_annotation_controls()

    def bind_diagnostic_locator(
        self,
        locator: Callable[[Any, str], Any] | None,
    ) -> None:
        """Bind a presentation-only callback that centers the canvas on a selected diagnostic target."""
        if locator is not None and not callable(locator):
            raise TypeError("diagnostic locator must be callable or None.")
        self._diagnostic_locator = locator


    def unbind_sld_annotation_runtime(self) -> None:
        """Disconnect the selection observer before Canvas composition teardown."""
        manager = self._sld_selection_manager
        signal = getattr(manager, "selection_state_changed", None) if manager is not None else None
        disconnect = getattr(signal, "disconnect", None)
        if callable(disconnect):
            try:
                disconnect(self._on_sld_selection_changed)
            except (RuntimeError, TypeError):
                pass
        self._sld_selection_manager = None
        self._sld_controller = None
        self._sld_tool_manager = None
        self._sld_selection_ids = ()
        self._sld_annotations_cleared = False
        self._refresh_sld_recommission_action(None)
        # The diagnostic locator closes over the current CanvasComposition.
        # Release it with the SLD inspector binding so recovery/teardown cannot
        # retain or call a disposed canvas.
        self._diagnostic_locator = None
        self._render_diagnostics_provider = None
        self._last_commit_diagnostics = ()
        self._refresh_sld_annotation_controls()

    @property
    def is_disposed(self) -> bool:
        return self._disposed

    def dispose(self) -> None:
        """Release exact Application, controller, selection and navigator bindings."""
        if self._dispose_complete:
            return
        self._disposed = True
        failures: list[BaseException] = []
        for cleanup in (
            self.unbind_configuration_runtime,
            self.unbind_sld_annotation_runtime,
        ):
            try:
                cleanup()
            except BaseException as exc:
                failures.append(exc)
        self._instrumentation_wiring_navigator = None
        self._symbol_registry = None
        self._symbol_equipment_registry = None
        self._async_commit_dispatcher = None
        if failures:
            raise BaseExceptionGroup(
                "Properties panel disposal incomplete; exact observer cleanup remains retryable.",
                failures,
            )
        self._dispose_complete = True

    def _read_sld_selection_ids(self) -> tuple[str, ...]:
        manager = self._sld_selection_manager
        if manager is None:
            return ()
        return tuple(
            str(value)
            for domain in (manager.NODE, manager.CONNECTION, manager.TERMINAL)
            for value in manager.get_selected_ids(domain=domain)
        )

    def _on_sld_selection_changed(self, _selection_state: Any) -> None:
        self._sld_selection_ids = self._read_sld_selection_ids()
        if self._sld_annotations_cleared:
            self.clear_sld_annotation_controls()
            return
        self._refresh_sld_annotation_controls()
        self._refresh_sld_recommission_action(self.logical_panel.target)

    def _refresh_sld_recommission_action(self, target: Any) -> None:
        button = getattr(self, "_recommission_button", None)
        if button is None:
            return
        node = self._selected_sld_node()
        binding = None if node is None else getattr(node, "core_binding", None)
        legacy = (
            node is not None and bool(getattr(node, "equipment_id", None))
            and (binding is None or getattr(binding, "qualification", None) == "legacy_unqualified")
        )
        matches_target = (
            target is not None and node is not None
            and str(getattr(target, "object_id", "")) == str(node.equipment_id)
        )
        button.setVisible(bool(legacy and matches_target and self._sld_controller is not None))

    def _recommission_selected_sld_equipment(self) -> None:
        """Require a scoped, explicit engineer review before legacy binding qualification."""
        target = self.logical_panel.target
        controller = self._sld_controller
        if target is None or controller is None or not self._inspector_target_scope_is_current(target):
            return
        node = self._selected_sld_node()
        if node is None or not getattr(node, "equipment_id", None):
            return
        document = getattr(controller, "active_document", None)
        if document is None or str(document.document_id) != str(getattr(target, "document_id", "")):
            if self._validation_label is not None:
                self._validation_label.setText("Recommission blocked: the selected SLD document is no longer active.")
                self._validation_label.setProperty("role", "validationError")
            return
        try:
            preview = controller.preview_recommission_equipment_binding(node.node_id)
        except (RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Recommission preview unavailable: {exc}")
                self._validation_label.setProperty("role", "validationError")
            return
        if (
            preview.get("project_id") != target.project_id
            or preview.get("activation_generation") != target.activation_generation
            or preview.get("document_id") != target.document_id
            or preview.get("equipment_id") != node.equipment_id
        ):
            if self._validation_label is not None:
                self._validation_label.setText("Recommission blocked: preview identity does not match this Inspector scope.")
                self._validation_label.setProperty("role", "validationError")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Recommission legacy SLD equipment identity")
        dialog.setMinimumWidth(520)
        dialog_layout = QVBoxLayout(dialog)
        dialog_layout.addWidget(QLabel(
            "Review the exact existing SLD equipment identity and the live Core incarnation. "
            "This action does not change the logical equipment ID.", dialog
        ))
        dialog_layout.addWidget(QLabel(f"Logical equipment ID: {preview['equipment_id']}", dialog))
        dialog_layout.addWidget(QLabel(f"Core incarnation UUID: {preview['incarnation_id']}", dialog))
        dialog_layout.addWidget(QLabel(f"Equipment type: {preview['element_type']}", dialog))
        note_editor = QPlainTextEdit(dialog)
        note_editor.setPlaceholderText("Required: record the engineering basis for this recommission.")
        note_editor.setMaximumHeight(110)
        dialog_layout.addWidget(QLabel("Engineer confirmation note", dialog))
        dialog_layout.addWidget(note_editor)
        confirmation = QCheckBox(
            "I have checked the equipment identity and confirm this exact Core incarnation.", dialog
        )
        dialog_layout.addWidget(confirmation)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, dialog
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        dialog_layout.addWidget(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        note = note_editor.toPlainText().strip()
        if not confirmation.isChecked() or not note:
            if self._validation_label is not None:
                self._validation_label.setText(
                    "Recommission not submitted: explicit confirmation and a non-empty engineer note are required."
                )
                self._validation_label.setProperty("role", "validationError")
            return
        if (
            not self._inspector_target_scope_is_current(target)
            or self.logical_panel.target is not target
            or controller.active_document is not document
            or self._selected_sld_node() is not node
        ):
            if self._validation_label is not None:
                self._validation_label.setText("Recommission cancelled: Inspector selection or project scope changed.")
                self._validation_label.setProperty("role", "validationError")
            return
        try:
            current = controller.preview_recommission_equipment_binding(node.node_id)
            if any(current.get(key) != preview.get(key) for key in (
                "project_id", "activation_generation", "document_id", "equipment_id",
                "incarnation_id", "element_type", "binding",
            )):
                raise ValueError("The reviewed SLD/Core identity changed. Reopen the confirmation and review again.")
            controller.recommission_equipment_binding(
                node.node_id, expected_incarnation_id=str(preview["incarnation_id"]),
                engineer_confirmed=True, confirmation_note=note,
            )
        except (RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Recommission rejected: {exc}")
                self._validation_label.setProperty("role", "validationError")
            return
        self._render_projection(target)
        if self._validation_label is not None:
            self._validation_label.setText(
                "Legacy SLD binding recommissioned. The confirmed incarnation and audit evidence are shown above."
            )
            self._validation_label.setProperty("role", "validationSuccess")

    def _selected_sld_node(self) -> Any | None:
        controller = self._sld_controller
        document = getattr(controller, "active_document", None) if controller is not None else None
        if document is None:
            return None
        if len(self._sld_selection_ids) != 1:
            return None
        selected_id = self._sld_selection_ids[0]
        node = document.model.get_node_optional(selected_id)
        if node is not None:
            return node
        return document.model.get_node_by_equipment_id_optional(selected_id)

    def refresh_sld_annotation_controls(self) -> None:
        """Refresh annotation controls while preserving the current selection."""
        self._sld_annotations_cleared = False
        self._refresh_sld_annotation_controls()

    def handle_sld_document_changed(self) -> None:
        """Drop selection IDs from the previous document before rebuilding controls."""
        self._sld_selection_ids = ()
        self._sld_annotations_cleared = False
        self._refresh_sld_recommission_action(None)
        self._refresh_sld_annotation_controls()

    def clear_sld_annotation_controls(self) -> None:
        """Clear document-specific annotation controls when no SLD document is active."""
        self._sld_annotations_cleared = True
        self._sld_selection_ids = ()
        self._refresh_sld_recommission_action(None)
        self._refresh_symbol_variant_review_controls()
        layout = getattr(self, "_annotation_layout", None)
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        layout.addRow(QLabel("No active SLD document.", self))
        self._refresh_inspector_tab_order()

    def _add_ct_feeder_controls(self, layout: QFormLayout, controller: Any, document: Any) -> None:
        """Expose explicit feeder-root authoring and Core-derived CT order in the Inspector."""
        metadata_reader = getattr(document, "get_metadata", None)
        roots = metadata_reader("ct_feeder_roots", {}) if callable(metadata_reader) else {}
        if not isinstance(roots, Mapping):
            roots = {}
        feeder_ids = tuple(sorted(
            str(key).strip() for key in roots
            if isinstance(key, str) and key.strip()
        ))

        layout.addRow(QLabel("CT Feeder Sequence", self))
        feeder_combo = QComboBox(self)
        feeder_combo.setObjectName("SLDCTFeederSelector")
        feeder_combo.setAccessibleName("CT feeder identity")
        feeder_combo.setEditable(True)
        feeder_combo.addItems(list(feeder_ids))
        if feeder_ids:
            feeder_combo.setCurrentText(feeder_ids[0])
        layout.addRow("Feeder ID", feeder_combo)

        root_label = QLabel("No explicit feeder root configured.", self)
        root_label.setWordWrap(True)
        layout.addRow("Root endpoint", root_label)
        sequence_label = QLabel("Resolve to review the topology-derived CT order.", self)
        sequence_label.setWordWrap(True)
        layout.addRow("Electrical order", sequence_label)

        def feeder_id() -> str:
            return feeder_combo.currentText().strip()

        def refresh_root() -> None:
            identity = feeder_id()
            if not identity:
                root_label.setText("Enter a feeder ID.")
                return
            try:
                root = controller.ct_feeder_root(identity)
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
                root_label.setText(f"Root unavailable: {exc}")
                return
            root_label.setText(
                "No explicit root configured."
                if root is None
                else f"Explicit root: {root.to_mapping()}"
            )

        def pick_root() -> None:
            identity = feeder_id()
            manager = self._sld_tool_manager
            if not identity:
                root_label.setText("Enter a feeder ID before picking its root.")
                return
            if manager is None:
                root_label.setText("Root picking unavailable: the SLD ToolManager is not bound.")
                return
            try:
                manager.activate("select", cancel_active_creation=True)
                select_tool = manager.get_tool("select")
                arm = getattr(select_tool, "arm_ct_feeder_root_selection", None)
                if not callable(arm):
                    raise RuntimeError("The canonical Select Tool does not support CT feeder-root picking.")
                arm(identity)
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
                root_label.setText(f"Root picking unavailable: {exc}")
                return
            root_label.setText(
                f"Picking root for feeder {identity}: click a committed equipment terminal "
                "or Bus attachment on the SLD. Press Escape to cancel."
            )

        def clear_root() -> None:
            identity = feeder_id()
            if not identity:
                root_label.setText("Enter a feeder ID before clearing its root.")
                return
            try:
                controller.set_ct_feeder_root(identity, None)
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
                root_label.setText(f"Root clear rejected: {exc}")
                return
            sequence_label.setText("Root cleared. Assign an explicit endpoint before resolving order.")
            refresh_root()

        def resolve_sequence() -> None:
            identity = feeder_id()
            if not identity:
                sequence_label.setText("Enter a feeder ID before resolving its CT order.")
                return
            try:
                sequence = controller.resolve_ct_feeder_sequence(identity)
            except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
                sequence_label.setText(f"Sequence unavailable: {exc}")
                refresh_root()
                return
            ordered = " → ".join(
                f"{step.equipment_id} ({step.entry_terminal_role}→{step.exit_terminal_role})"
                for step in sequence.steps
            )
            sequence_label.setText(
                f"{ordered} · topology revision {sequence.topology_revision}"
            )
            refresh_root()

        action_row = QHBoxLayout()
        pick_button = QPushButton("Pick Root on SLD", self)
        pick_button.setObjectName("SLDCTFeederPickRoot")
        pick_button.clicked.connect(lambda _checked=False: pick_root())
        clear_button = QPushButton("Clear Root", self)
        clear_button.setObjectName("SLDCTFeederClearRoot")
        clear_button.clicked.connect(lambda _checked=False: clear_root())
        resolve_button = QPushButton("Resolve CT Order", self)
        resolve_button.setObjectName("SLDCTFeederResolveOrder")
        resolve_button.clicked.connect(lambda _checked=False: resolve_sequence())
        action_row.addWidget(pick_button)
        action_row.addWidget(clear_button)
        action_row.addWidget(resolve_button)
        layout.addRow(action_row)
        feeder_combo.currentTextChanged.connect(lambda _value: refresh_root())
        refresh_root()

    def _add_branch_replacement_controls(self, layout: QFormLayout, controller: Any, document: Any) -> bool:
        """Render an explicit target-model parameter form for one selected Line/Cable."""
        manager = self._sld_selection_manager
        if manager is None:
            return False
        try:
            selected = tuple(str(value) for value in manager.get_selected_ids(domain="connection"))
        except TypeError:
            selected = tuple(str(value) for value in self._sld_selection_ids)
        if len(selected) != 1:
            return False
        connection = document.model.get_connection_optional(selected[0])
        if connection is None:
            return False
        current = str(connection.properties.get("connection_kind", "")).strip().upper()
        if current not in {"LINE", "CABLE"}:
            return False
        target_type = "cable" if current == "LINE" else "line"
        layout.addRow(QLabel(f"Selected {current.title()} branch: {connection.connection_id}", self))
        layout.addRow(QLabel(f"Replacement model: {target_type.title()}", self))
        fields = (
            (("length_km", "Length (km)", 0.001, 100000.0, 3),
             ("r1_ohm_per_km", "Positive-sequence R (Ω/km)", 0.000001, 100000.0, 6),
             ("x1_ohm_per_km", "Positive-sequence X (Ω/km)", 0.000001, 100000.0, 6))
            if target_type == "cable" else
            (("resistance_ohm", "Resistance R (Ω)", 0.000001, 100000000.0, 6),
             ("reactance_ohm", "Reactance X (Ω)", 0.000001, 100000000.0, 6))
        )
        controls: dict[str, QDoubleSpinBox] = {}
        minimums: dict[str, float] = {}
        for key, label, minimum, maximum, decimals in fields:
            control = QDoubleSpinBox(self)
            control.setDecimals(decimals)
            control.setRange(0.0, maximum)
            control.setValue(0.0)
            control.setSpecialValueText("Required")
            control.setObjectName(f"BranchReplacement_{key}")
            controls[key] = control
            minimums[key] = minimum
            layout.addRow(label, control)
        clear_inventory = QCheckBox(
            "Clear inherited physical conductor inventory (explicit; use only when replacing that construction)",
            self,
        )
        clear_inventory.setChecked(False)
        layout.addRow(clear_inventory)
        apply_button = QPushButton(f"Commit Replacement to {target_type.title()}", self)
        apply_button.setObjectName("SLDBranchReplacementCommit")
        apply_button.setProperty("role", "primaryAction")
        apply_button.clicked.connect(
            lambda _checked=False, identity=connection.connection_id, replacement=target_type,
                   values=controls, minimum_values=minimums,
                   clear=clear_inventory: self._apply_sld_branch_replacement(
                       controller, identity, replacement,
                       {
                           **{key: control.value() for key, control in values.items()},
                           "clear_conductor_system": clear.isChecked(),
                       },
                       minimum_values,
                   )
        )
        layout.addRow(apply_button)
        layout.addRow(QLabel(
            "Review the target-model values above before committing. Units are explicit; existing Line/Cable parameters are not auto-converted.",
            self,
        ))
        return True

    def _apply_sld_branch_replacement(
        self, controller: Any, connection_id: str, replacement_type: str,
        parameters: Mapping[str, Any],
        minimum_values: Mapping[str, float],
    ) -> None:
        try:
            missing = tuple(
                key for key, minimum in minimum_values.items()
                if float(parameters.get(key, 0.0)) < minimum
            )
            if missing:
                raise ValueError(
                    "Enter engineering values meeting the minimum requirements before committing: "
                    + ", ".join(missing)
                )
            result = controller.replace_selected_branch_model(
                connection_id=connection_id, replacement_type=replacement_type,
                parameters=dict(parameters),
            )
            if not result.success:
                raise RuntimeError(result.message)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Branch replacement rejected: {exc}")
            return
        if self._validation_label is not None:
            self._validation_label.setText(
                f"{replacement_type.title()} replacement committed for {connection_id}."
            )
        self._refresh_sld_annotation_controls()

    def _refresh_sld_annotation_controls(self) -> None:
        self._refresh_symbol_variant_review_controls()
        layout = getattr(self, "_annotation_layout", None)
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        controller = self._sld_controller
        document = getattr(controller, "active_document", None) if controller is not None else None
        node = self._selected_sld_node()
        if document is None:
            layout.addRow(QLabel("Select one SLD object to configure its presentation.", self))
            self._refresh_inspector_tab_order()
            return

        self._add_ct_feeder_controls(layout, controller, document)

        if self._add_terminal_block_layout_controls(layout, controller, document):
            self._refresh_inspector_tab_order()
            return

        if self._add_branch_replacement_controls(layout, controller, document):
            self._refresh_inspector_tab_order()
            return

        if node is None:
            layout.addRow(QLabel("Select one SLD node to configure its data annotation.", self))
            self._refresh_inspector_tab_order()
            return

        blocks = [block.to_dict() for block in document.annotation_blocks if block.node_id == node.node_id]
        if not blocks:
            layout.addRow(QLabel(f"Node: {node.node_id} · no annotation block configured.", self))
        for block in blocks:
            block_id = str(block["block_id"])
            layout.addRow(QLabel(f"Block: {block_id}", self))
            fields_edit = QLineEdit(", ".join(block["fields"]), self)
            visible_check = QCheckBox("Visible", self)
            visible_check.setChecked(bool(block["visible"]))
            offset_x = QDoubleSpinBox(self)
            offset_y = QDoubleSpinBox(self)
            for control, key in ((offset_x, "offset_x"), (offset_y, "offset_y")):
                control.setRange(-1000000.0, 1000000.0)
                control.setDecimals(2)
                control.setValue(float(block[key]))
            layout.addRow("Fields", fields_edit)
            layout.addRow("Offset X", offset_x)
            layout.addRow("Offset Y", offset_y)
            layout.addRow(visible_check)
            save_button = QPushButton("Apply Annotation Changes", self)
            save_button.clicked.connect(
                lambda _checked=False, bid=block_id, fields=fields_edit, visible=visible_check,
                       ox=offset_x, oy=offset_y: self._save_sld_annotation(
                           bid, fields.text(), visible.isChecked(), ox.value(), oy.value()
                       )
            )
            remove_button = QPushButton("Remove Annotation", self)
            remove_button.clicked.connect(
                lambda _checked=False, bid=block_id: self._remove_sld_annotation(bid)
            )
            layout.addRow(save_button, remove_button)

        add_button = QPushButton("Add Data Annotation Block", self)
        add_button.clicked.connect(lambda _checked=False, nid=node.node_id: self._add_sld_annotation(nid))
        layout.addRow(add_button)
        self._refresh_inspector_tab_order()

    def _apply_instrumentation_wiring_result(self, result: Any, action: str) -> None:
        if not bool(getattr(result, "success", False)):
            message = str(getattr(result, "message", "") or f"{action} was rejected.")
            if self._validation_label is not None:
                self._validation_label.setText(message)
            return
        if self._validation_label is not None:
            self._validation_label.setText(f"{action} applied.")
        self._refresh_sld_annotation_controls()

    def _save_terminal_block_record(self, controller: Any, block: Mapping[str, Any],
            tag: str, location: str, terminal_count: str, terminal_type: str,
            manufacturer: str, part_number: str, lifecycle_status: str) -> None:
        try:
            record = TerminalBlock(
                id=str(block["id"]), tag=tag, panel_id=str(block["panel_id"]),
                location=location, terminal_count=int(terminal_count),
                terminal_type=terminal_type or None, manufacturer=manufacturer or None,
                part_number=part_number or None, revision=int(block.get("revision", 1)) + 1,
                lifecycle_status=lifecycle_status,
            )
            result = controller.application.update_instrumentation_wiring_record(record)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal-block update rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(result, "Terminal-block update")

    def _save_terminal_point_record(self, controller: Any, point: Mapping[str, Any],
            terminal_number: str, designation: str, function: str, side: str,
            manufacturer_designation: str, lifecycle_status: str) -> None:
        try:
            record = TerminalPoint(
                id=str(point["id"]), terminal_block_id=str(point["terminal_block_id"]),
                terminal_number=terminal_number, designation=designation, function=function,
                side=side or None, manufacturer_designation=manufacturer_designation or None,
                lifecycle_status=lifecycle_status, revision=int(point.get("revision", 1)) + 1,
            )
            result = controller.application.update_instrumentation_wiring_record(record)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal-point update rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(result, "Terminal-point update")

    def _add_terminal_point_record(self, controller: Any, block_id: str,
            terminal_number: str, designation: str, function: str) -> None:
        try:
            if not terminal_number or not designation or not function:
                raise ValueError("Terminal number, designation and function are required.")
            record = TerminalPoint(
                id=f"terminal-point-{uuid4().hex}", terminal_block_id=block_id,
                terminal_number=terminal_number, designation=designation, function=function,
            )
            result = controller.application.add_instrumentation_wiring_record(record)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal-point creation rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(result, "Terminal point creation")

    def _retire_terminal_point_record(self, controller: Any, point_id: str) -> None:
        try:
            result = controller.application.retire_instrumentation_terminal_point(point_id)
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal-point retirement rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(result, "Terminal-point retirement")

    def _retire_terminal_block_record(self, controller: Any, block_id: str) -> None:
        try:
            result = controller.application.retire_instrumentation_terminal_block(block_id)
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal-block retirement rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(result, "Terminal-block retirement")

    @staticmethod
    def _parse_wiring_terminal_path(raw: str) -> tuple[WiringTerminalReference, ...]:
        """Parse ordered terminal references entered as equipment|role|label|point-id."""
        entries = [part.strip() for part in raw.split(";") if part.strip()]
        if len(entries) < 2:
            raise ValueError("Enter at least two terminal references separated by semicolons.")
        references = []
        for index, entry in enumerate(entries, start=1):
            fields = [value.strip() for value in entry.split("|")]
            if len(fields) not in {3, 4, 5} or any(not value for value in fields[:3]):
                raise ValueError(
                    f"Terminal {index}: use equipment_id|terminal_role|designation|terminal_point_id|equipment_incarnation_id; "
                    "leave optional trailing fields empty when unavailable."
                )
            references.append(WiringTerminalReference(
                equipment_id=fields[0], terminal_role=fields[1], designation=fields[2],
                terminal_point_id=(fields[3] or None) if len(fields) >= 4 else None,
                equipment_incarnation_id=(fields[4] or None) if len(fields) == 5 else None,
            ))
        if len({item.canonical_identity for item in references}) != len(references):
            raise ValueError("A route cannot visit the same physical terminal more than once.")
        return tuple(references)

    def _add_physical_cable_route(
        self, controller: Any, tag: str, service: str, cable_type: str,
        core_specs_text: str, area_text: str, length_text: str,
        from_location: str, to_location: str,
    ) -> None:
        """Create one cable assembly and all declared cores/routes atomically.

        Core rows use: core_tag|role|colour|terminal_path
        Separate core rows with '#'; terminal_path retains the existing
        semicolon-delimited terminal-reference syntax.
        """
        try:
            if not tag.strip() or not service.strip():
                raise ValueError("Cable tag and service are required.")
            rows = [row.strip() for row in core_specs_text.split("#") if row.strip()]
            if not rows:
                raise ValueError("Declare at least one cable core.")
            cable_id = f"cable-{uuid4().hex}"
            cores = []
            hops = []
            core_tags = set()
            for core_number, row in enumerate(rows, start=1):
                fields = [value.strip() for value in row.split("|", 3)]
                if len(fields) != 4 or not fields[1] or not fields[3]:
                    raise ValueError(
                        f"Core {core_number}: use core_tag|role|colour|terminal_path."
                    )
                core_tag, role, core_colour, path_text = fields
                if core_tag and core_tag in core_tags:
                    raise ValueError(f"Duplicate core tag '{core_tag}' in cable bundle.")
                if core_tag:
                    core_tags.add(core_tag)
                path = self._parse_wiring_terminal_path(path_text)
                core_id = f"cable-core-{uuid4().hex}"
                core = CableCore(
                    id=core_id, cable_id=cable_id, core_number=core_number,
                    role=WiringConductorRole(role), terminal_path=path,
                    core_tag=core_tag or None, colour=core_colour or None,
                )
                cores.append(core)
                hops.extend(
                    PhysicalConnectionHop(
                        id=f"physical-hop-{uuid4().hex}",
                        from_terminal=path[index], to_terminal=path[index + 1],
                        carrier_kind=CarrierKind.CABLE_CORE, carrier_id=core_id,
                    )
                    for index in range(len(path) - 1)
                )
            cable = CableAssembly(
                id=cable_id, tag=tag.strip(), service=service.strip(),
                core_count=len(cores), cable_type=cable_type.strip() or None,
                cross_section_mm2=float(area_text) if area_text.strip() else None,
                length_m=float(length_text) if length_text.strip() else None,
                from_location=from_location.strip() or None,
                to_location=to_location.strip() or None,
            )
            result = controller.application.add_instrumentation_wiring_records(
                (cable, *cores, *hops)
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Cable bundle rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Cable {tag.strip()} bundle ({len(cores)} cores)"
        )

    def _add_panel_wire_route(
        self, controller: Any, tag: str, role: str, path_text: str,
        area_text: str, colour: str,
    ) -> None:
        try:
            if not tag.strip():
                raise ValueError("Panel-wire/jumper tag is required.")
            path = self._parse_wiring_terminal_path(path_text)
            wire_id = f"panel-wire-{uuid4().hex}"
            wire = PanelWire(
                id=wire_id, tag=tag.strip(), role=WiringConductorRole(role),
                terminal_path=path,
                cross_section_mm2=float(area_text) if area_text.strip() else None,
                colour=colour.strip() or None,
            )
            hops = tuple(
                PhysicalConnectionHop(
                    id=f"physical-hop-{uuid4().hex}",
                    from_terminal=path[index], to_terminal=path[index + 1],
                    carrier_kind=CarrierKind.PANEL_WIRE, carrier_id=wire_id,
                )
                for index in range(len(path) - 1)
            )
            result = controller.application.add_instrumentation_wiring_records(
                (wire, *hops)
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Panel-wire route rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Panel wire {tag.strip()} route ({len(path)} terminals)"
        )

    def _add_instrumentation_signal_definition(
        self, controller: Any, channel_id: str, description: str,
    ) -> None:
        """Create one logical signal from an explicitly configured MeasurementChannel."""
        try:
            channel_id = channel_id.strip()
            description = description.strip()
            if not channel_id or not description:
                raise ValueError("MeasurementChannel and signal description are required.")
            application = controller.application
            configurations = tuple(application.read_measurement_channel_configurations())
            matches = tuple(item for item in configurations if item.channel_id == channel_id)
            if len(matches) != 1:
                raise ValueError("Selected MeasurementChannel is missing or ambiguous.")
            channel = matches[0]
            signal_kinds = {
                "CURRENT": SignalKind.CURRENT,
                "VOLTAGE": SignalKind.VOLTAGE,
                "DIGITAL": SignalKind.DIGITAL,
                "TEMPERATURE": SignalKind.TEMPERATURE,
            }
            kind = signal_kinds.get(str(channel.signal_type).strip().upper())
            if kind is None:
                raise ValueError(
                    f"MeasurementChannel type {channel.signal_type!r} has no supported "
                    "instrumentation SignalKind mapping; no signal was created."
                )
            source = channel.source_terminal_reference
            if (
                not isinstance(channel.source_id, str) or not channel.source_id.strip()
                or not isinstance(source, Mapping)
                or str(source.get("kind", "")).casefold() != "terminal"
                or source.get("object_id") != channel.source_id
                or not isinstance(source.get("terminal_role"), str)
                or not str(source.get("terminal_role")).strip()
            ):
                raise ValueError(
                    "MeasurementChannel must declare one canonical source equipment and terminal."
                )
            inventory = application.read_instrumentation_wiring()
            if any(item.get("measurement_channel_id") == channel_id for item in inventory.signals):
                raise ValueError(
                    f"MeasurementChannel {channel_id!r} is already assigned to an instrumentation signal."
                )
            tag, tag_policy_inventory = application.allocate_instrumentation_wiring_tag("SIGNAL")
            record = SignalDefinition(
                id=f"signal-{uuid4().hex}",
                tag=tag,
                description=description,
                kind=kind,
                unit=channel.unit,
                phase=channel.phase,
                measurement_channel_id=channel_id,
            )
            result = application.add_instrumentation_wiring_record(
                record, tag_policy_inventory=tag_policy_inventory,
            )
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Signal creation rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(result, f"Signal {tag} creation")
        self._refresh_endpoint_authoring_controls()

    def _bind_instrumentation_signal_carrier(
        self, controller: Any, signal_id: str, carrier_kind: str,
        carrier_id: str, direction: str,
    ) -> None:
        """Bind an existing signal to one active physical carrier by stable identity."""
        try:
            inventory = controller.application.read_instrumentation_wiring()
            signals = tuple(item for item in inventory.signals if item.get("id") == signal_id)
            if len(signals) != 1:
                raise ValueError("Selected signal is missing or ambiguous.")
            kind = CarrierKind(carrier_kind)
            if kind is CarrierKind.CABLE_CORE:
                carriers = tuple(item for item in inventory.cores if item.get("id") == carrier_id)
            elif kind is CarrierKind.PANEL_WIRE:
                carriers = tuple(item for item in inventory.panel_wires if item.get("id") == carrier_id)
            else:
                raise ValueError("Only physical cable cores and panel wires can carry this route.")
            if len(carriers) != 1:
                raise ValueError("Selected physical carrier is missing or ambiguous.")
            if carriers[0].get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                raise ValueError("Retired or replaced carriers cannot receive new signal bindings.")
            if any(
                item.get("signal_id") == signal_id
                and item.get("carrier_kind") == kind.value
                and item.get("carrier_id") == carrier_id
                for item in inventory.signal_bindings
            ):
                raise ValueError("This signal is already bound to the selected physical carrier.")
            record = SignalCarrierBinding(
                id=f"signal-carrier-binding-{uuid4().hex}",
                signal_id=signal_id,
                carrier_kind=kind,
                carrier_id=carrier_id,
                direction=direction,
            )
            result = controller.application.add_instrumentation_wiring_record(record)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Signal/carrier binding rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Signal {signal_id} to {carrier_id} binding"
        )
        self._refresh_endpoint_authoring_controls()

    def _bind_signal_to_protection_input(
        self, controller: Any, signal_id: str, protection_binding_id: str,
        terminal_point_id: str, direction: str,
    ) -> None:
        """Persist an exact Protection RelayInput endpoint and physical sink terminal."""
        try:
            application = controller.application
            inventory = application.read_instrumentation_wiring()
            signals = tuple(item for item in inventory.signals if item.get("id") == signal_id)
            if len(signals) != 1:
                raise ValueError("Selected logical signal is missing or ambiguous.")
            protection_bindings = tuple(
                item for item in application.read_protection_measurement_bindings()
                if item.binding_id == protection_binding_id
            )
            if len(protection_bindings) != 1:
                raise ValueError("Selected Protection measurement binding is missing or ambiguous.")
            protection_binding = protection_bindings[0]
            signal = signals[0]
            channel_id = str(signal.get("measurement_channel_id") or "")
            if not channel_id or channel_id != str(protection_binding.channel_id):
                raise ValueError(
                    "SignalDefinition and ProtectionMeasurementBinding must reference the same canonical MeasurementChannel."
                )
            channel_matches = tuple(
                item for item in application.read_measurement_channel_configurations()
                if item.channel_id == channel_id
            )
            if len(channel_matches) != 1:
                raise ValueError("Canonical MeasurementChannel configuration is missing or ambiguous.")
            channel = channel_matches[0]
            if (
                str(signal.get("kind", "")).strip().upper() != str(channel.signal_type).strip().upper()
                or str(signal.get("unit", "")).strip().casefold() != str(channel.unit).strip().casefold()
                or str(signal.get("phase", "")).strip().upper() != str(channel.phase).strip().upper()
            ):
                raise ValueError(
                    "SignalDefinition type, phase and unit must exactly match its MeasurementChannel; no conversion is inferred."
                )
            points = tuple(
                item for item in inventory.terminal_points
                if item.get("id") == terminal_point_id
                and item.get("lifecycle_status", "PLANNED") in {"PLANNED", "INSTALLED"}
            )
            if len(points) != 1:
                raise ValueError("Selected physical sink terminal is missing, ambiguous or inactive.")
            point = points[0]
            blocks = tuple(
                item for item in inventory.terminal_blocks
                if item.get("id") == point.get("terminal_block_id")
                and item.get("lifecycle_status", "PLANNED") in {"PLANNED", "INSTALLED"}
            )
            if len(blocks) != 1:
                raise ValueError("Sink terminal must belong to one active terminal block.")
            terminal = WiringTerminalReference(
                equipment_id=str(point["terminal_block_id"]),
                terminal_role=str(point["terminal_number"]),
                designation=str(point["designation"]),
                terminal_point_id=str(point["id"]),
            )
            endpoint = SignalEndpointReference(
                kind=SignalEndpointKind.PROTECTION_INPUT,
                endpoint_id=str(protection_binding.binding_id),
                owner_id=str(protection_binding.protection_element_id),
                port=str(protection_binding.relay_input_id),
                physical_terminal=terminal,
            )
            if any(
                item.get("endpoint", {}).get("kind") == endpoint.kind.value
                and item.get("endpoint", {}).get("owner_id") == endpoint.owner_id
                and item.get("endpoint", {}).get("port") == endpoint.port
                and (
                    endpoint.kind is SignalEndpointKind.PROTECTION_INPUT
                    or item.get("endpoint", {}).get("endpoint_id") == endpoint.endpoint_id
                )
                for item in inventory.endpoint_bindings
            ):
                raise ValueError("This Protection input already has a persisted logical signal endpoint.")
            record = SignalEndpointBinding(
                id=f"signal-endpoint-binding-{uuid4().hex}",
                signal_id=signal_id,
                endpoint=endpoint,
                direction=direction,
            )
            result = application.add_instrumentation_wiring_record(record)
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Protection endpoint binding rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Signal {signal_id} to Protection input {protection_binding_id} binding"
        )
        self._refresh_endpoint_authoring_controls()

    def _bind_signal_to_control_input(
        self, controller: Any, signal_id: str, control_id: str,
        component_id: str, input_name: str, terminal_point_id: str,
        direction: str,
    ) -> None:
        """Create the canonical Control mapping and exact physical endpoint binding."""
        try:
            application = controller.application
            inventory = application.read_instrumentation_wiring()
            signals = tuple(item for item in inventory.signals if item.get("id") == signal_id)
            if len(signals) != 1:
                raise ValueError("Selected logical signal is missing or ambiguous.")
            signal = signals[0]
            channel_id = str(signal.get("measurement_channel_id") or "")
            if not channel_id:
                raise ValueError("Logical signal has no canonical MeasurementChannel association.")
            channel_matches = tuple(
                item for item in application.read_measurement_channel_configurations()
                if item.channel_id == channel_id
            )
            if len(channel_matches) != 1:
                raise ValueError("Canonical MeasurementChannel configuration is missing or ambiguous.")
            channel = channel_matches[0]
            signal_unit = signal.get("unit")
            signal_phase = signal.get("phase")
            if (
                not isinstance(signal_unit, str) or not signal_unit.strip()
                or not isinstance(signal_phase, str) or not signal_phase.strip()
            ):
                raise ValueError(
                    "Control binding requires an explicit engineering unit and phase/basis on SignalDefinition."
                )
            if (
                signal.get("kind") is None
                or str(signal.get("kind")).strip().upper() != channel.signal_type.strip().upper()
                or signal_unit.strip().casefold() != channel.unit.strip().casefold()
                or signal_phase.strip().upper() != channel.phase.strip().upper()
            ):
                raise ValueError(
                    "SignalDefinition type, phase and unit must exactly match its canonical MeasurementChannel; "
                    "no scaling or unit conversion is inferred."
                )
            control_read = application.read_control()
            action_matches = tuple(
                item for item in control_read.action_bindings
                if item.control_id == control_id
            )
            if not action_matches:
                raise ValueError("Selected Control identity has no active action binding.")
            components = tuple(
                item for item in control_read.components
                if item.component_id == component_id
            )
            if len(components) != 1 or input_name not in components[0].inputs:
                raise ValueError("Selected Control component/input is missing or ambiguous.")
            component = components[0]
            input_type_name = str(component.input_signal_types.get(input_name, "")).strip()
            signal_kind = str(signal.get("kind", "")).strip().upper()
            source_types = {
                "CURRENT": float, "VOLTAGE": float, "TEMPERATURE": float,
                "DIGITAL": bool,
            }
            source_type = source_types.get(signal_kind)
            if source_type is None:
                raise ValueError(
                    f"Signal kind {signal_kind!r} has no declared Control source value type."
                )
            if input_type_name != source_type.__name__:
                raise TypeError(
                    f"Signal kind {signal_kind!r} resolves to {source_type.__name__}, but "
                    f"Control input {component_id}.{input_name} requires {input_type_name!r}; "
                    "no implicit conversion is allowed."
                )
            expected_signal_types = (channel.signal_type.strip().upper(),)
            expected_phases = (channel.phase.strip().upper(),)
            accepted_units = (channel.unit.strip(),)
            if component.component_type == "undervoltage_comparator":
                configured_pickup = float(component.configuration.get("pickup", 0.0))
                pickup_unit = str(component.configuration.get("pickup_unit", "")).strip()
                if configured_pickup <= 0.0:
                    raise ValueError("Configure a positive undervoltage pickup before binding a source.")
                if expected_signal_types != ("VOLTAGE",):
                    raise ValueError("UndervoltageComparator VALUE accepts VOLTAGE signals only.")
                if not pickup_unit or pickup_unit.casefold() != channel.unit.strip().casefold():
                    raise ValueError(
                        f"Measurement unit {channel.unit!r} must exactly match comparator pickup unit "
                        f"{pickup_unit!r}; no conversion is permitted."
                    )
                accepted_units = (pickup_unit,)
            destination = ControlSignalDestination(
                control_id=control_id,
                component_id=component_id,
                input_name=input_name,
                expected_signal_types=expected_signal_types,
                expected_phases=expected_phases,
                accepted_units=accepted_units,
            )
            source = ControlSignalSource(
                domain="measurement",
                element_type="measurement_channel",
                object_id=channel_id,
                signal="value",
                expected_type=source_type,
            )
            current_mapping = application.control_signal_mapping or ControlSignalMapping()
            if any(item.destination == destination for item in current_mapping.bindings):
                raise ValueError("Selected Control input already has a canonical signal mapping.")
            next_mapping = ControlSignalMapping(
                bindings=current_mapping.bindings + (ControlSignalBinding(source, destination),)
            )
            points = tuple(
                item for item in inventory.terminal_points
                if item.get("id") == terminal_point_id
                and item.get("lifecycle_status", "PLANNED") in {"PLANNED", "INSTALLED"}
            )
            if len(points) != 1:
                raise ValueError("Selected physical sink terminal is missing, ambiguous or inactive.")
            point = points[0]
            blocks = tuple(
                item for item in inventory.terminal_blocks
                if item.get("id") == point.get("terminal_block_id")
                and item.get("lifecycle_status", "PLANNED") in {"PLANNED", "INSTALLED"}
            )
            if len(blocks) != 1:
                raise ValueError("Sink terminal must belong to one active terminal block.")
            endpoint = SignalEndpointReference(
                kind=SignalEndpointKind.CONTROL_INPUT,
                endpoint_id=component_id,
                owner_id=control_id,
                port=input_name,
                physical_terminal=WiringTerminalReference(
                    equipment_id=str(point["terminal_block_id"]),
                    terminal_role=str(point["terminal_number"]),
                    designation=str(point["designation"]),
                    terminal_point_id=str(point["id"]),
                ),
            )
            if any(
                item.get("endpoint", {}).get("kind") == endpoint.kind.value
                and item.get("endpoint", {}).get("owner_id") == endpoint.owner_id
                and item.get("endpoint", {}).get("port") == endpoint.port
                and (
                    endpoint.kind is SignalEndpointKind.PROTECTION_INPUT
                    or item.get("endpoint", {}).get("endpoint_id") == endpoint.endpoint_id
                )
                for item in inventory.endpoint_bindings
            ):
                raise ValueError("This Control input already has a persisted logical signal endpoint.")
            endpoint_record = SignalEndpointBinding(
                id=f"signal-endpoint-binding-{uuid4().hex}",
                signal_id=signal_id,
                endpoint=endpoint,
                direction=direction,
            )
            endpoint_result = application.add_control_signal_endpoint_binding(
                next_mapping, endpoint_record,
            )
            if not bool(getattr(endpoint_result, "success", False)):
                raise RuntimeError(
                    str(getattr(endpoint_result, "message", "Atomic Control endpoint binding was rejected."))
                )
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Control endpoint binding rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            endpoint_result, f"Signal {signal_id} to Control input {component_id}.{input_name} binding"
        )
        self._refresh_endpoint_authoring_controls()

    def _revise_control_signal_endpoint_binding(
        self, controller: Any, binding_id: str, terminal_point_id: str, direction: str,
    ) -> None:
        """Revise a Control endpoint's physical sink/direction through Application."""
        try:
            result = controller.application.revise_control_signal_endpoint_binding(
                binding_id.strip(), terminal_point_id.strip(), direction,
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Control endpoint revision rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Revised Control endpoint binding {binding_id.strip()}"
        )
        self._refresh_endpoint_authoring_controls()

    def _remove_control_signal_endpoint_binding(self, controller: Any, binding_id: str) -> None:
        """Remove a Control endpoint and its matching canonical mapping atomically."""
        try:
            result = controller.application.remove_control_signal_endpoint_binding(
                binding_id.strip(),
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Control endpoint removal rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Removed Control endpoint and mapping {binding_id.strip()}"
        )

    def _revise_protection_signal_endpoint_binding(
        self, controller: Any, binding_id: str, terminal_point_id: str, direction: str,
    ) -> None:
        """Revise only the physical sink of an exact Protection endpoint."""
        try:
            result = controller.application.revise_protection_signal_endpoint_binding(
                binding_id.strip(), terminal_point_id.strip(), direction,
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Protection endpoint revision rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Revised Protection endpoint binding {binding_id.strip()}"
        )
        self._refresh_endpoint_authoring_controls()

    def _remove_protection_signal_endpoint_binding(self, controller: Any, binding_id: str) -> None:
        """Remove a physical Protection endpoint while retaining its source binding."""
        try:
            result = controller.application.remove_protection_signal_endpoint_binding(
                binding_id.strip(),
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Protection endpoint removal rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Removed Protection physical endpoint {binding_id.strip()}"
        )

    def _remove_signal_carrier_binding(self, controller: Any, binding_id: str) -> None:
        """Remove a selected carrier binding only by explicit user action."""
        try:
            result = controller.application.remove_instrumentation_signal_carrier_binding(
                binding_id.strip(),
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Signal carrier binding removal rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Removed signal carrier binding {binding_id.strip()}"
        )

    def _retire_physical_carrier(self, controller: Any, carrier_kind: str, carrier_id: str) -> None:
        """Retire a selected physical carrier through the canonical Application API."""
        try:
            result = controller.application.retire_instrumentation_carrier(
                CarrierKind(carrier_kind), carrier_id.strip(),
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Physical carrier retirement rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Retired physical carrier {carrier_id.strip()}"
        )

    def _revise_physical_carrier_route(
        self, controller: Any, carrier_kind: str, carrier_id: str, path_text: str,
    ) -> None:
        try:
            path = self._parse_wiring_terminal_path(path_text)
            result = controller.application.revise_instrumentation_carrier_route(
                CarrierKind(carrier_kind), carrier_id.strip(), path,
            )
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Physical route revision rejected: {exc}")
            return
        self._apply_instrumentation_wiring_result(
            result, f"Revised {carrier_kind} route {carrier_id.strip()}"
        )

    def _refresh_endpoint_authoring_controls(self) -> None:
        """Rebuild terminal-block authoring controls from the latest Application snapshot."""
        target = self.logical_panel.target
        if target is not None:
            self._render_projection(target)

    def _add_terminal_block_layout_controls(self, layout: Any, controller: Any, document: Any) -> bool:
        """Expose canonical terminal record editing and persisted SLD layout controls."""
        if len(self._sld_selection_ids) != 1:
            return False
        selected_id = self._sld_selection_ids[0]
        block_id = None
        selected_point_id = None
        if selected_id.startswith("__gf_terminal_block__:"):
            block_id = selected_id.split(":", 1)[1]
        elif selected_id.startswith("__gf_terminal_point__:"):
            selected_point_id = selected_id.split(":", 1)[1]
            try:
                read_model = controller.application.read_instrumentation_wiring()
            except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
                layout.addRow(QLabel(f"Terminal editor unavailable: {exc}", self))
                return True
            matches = tuple(p for p in read_model.terminal_points if str(p.get("id", "")) == selected_point_id)
            if len(matches) != 1:
                layout.addRow(QLabel("Selected terminal point is missing or ambiguous.", self))
                return True
            block_id = str(matches[0].get("terminal_block_id", ""))
            if not block_id:
                layout.addRow(QLabel("Selected terminal point has no terminal-block identity.", self))
                return True
        if not block_id:
            return False
        try:
            read_model = controller.application.read_instrumentation_wiring()
            blocks = tuple(b for b in read_model.terminal_blocks if str(b.get("id", "")) == block_id)
            if len(blocks) != 1:
                raise ValueError("Selected terminal block is missing or ambiguous.")
            block = blocks[0]
            points = tuple(p for p in read_model.terminal_points if str(p.get("terminal_block_id", "")) == block_id)
            values = document.instrumentation_terminal_block_layouts().get(
                block_id, {"offset_x": 70.0, "offset_y": 60.0, "visible": True}
            )
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            layout.addRow(QLabel(f"Terminal editor unavailable: {exc}", self))
            return True

        layout.addRow(QLabel(f"Terminal block: {block.get('tag', block_id)} · {block_id}", self))
        layout.addRow(QLabel(f"Panel: {block.get('panel_id', '')} · Location: {block.get('location', '')}", self))
        tag = QLineEdit(str(block.get("tag", "")), self)
        location = QLineEdit(str(block.get("location", "")), self)
        count = QLineEdit(str(block.get("terminal_count", "")), self)
        count.setValidator(QIntValidator(1, 1000000, count))
        terminal_type = QLineEdit(str(block.get("terminal_type") or ""), self)
        manufacturer = QLineEdit(str(block.get("manufacturer") or ""), self)
        part_number = QLineEdit(str(block.get("part_number") or ""), self)
        block_status = QComboBox(self)
        block_status.addItems(["PLANNED", "INSTALLED"])
        current_block_status = str(block.get("lifecycle_status", "PLANNED"))
        block_editable = current_block_status in {"PLANNED", "INSTALLED"}
        if not block_editable:
            block_status.addItem(current_block_status)
            block_status.setEnabled(False)
        block_status.setCurrentText(current_block_status)
        for control in (tag, location, count, terminal_type, manufacturer, part_number):
            control.setEnabled(block_editable)
        layout.addRow(QLabel("Canonical terminal-block properties", self))
        for label, control in (("Tag", tag), ("Location", location), ("Terminal count", count),
                               ("Terminal type", terminal_type), ("Manufacturer", manufacturer),
                               ("Part number", part_number), ("Lifecycle", block_status)):
            layout.addRow(label, control)
        save_block = QPushButton("Apply Terminal Block Changes", self)
        save_block.setObjectName("ApplyTerminalBlockRecord")
        save_block.setEnabled(block_editable)
        save_block.clicked.connect(lambda _=False, b=block, t=tag, loc=location, c=count,
            typ=terminal_type, maker=manufacturer, part=part_number, status=block_status:
            self._save_terminal_block_record(controller, b, t.text().strip(), loc.text().strip(),
                c.text(), typ.text().strip(), maker.text().strip(), part.text().strip(), status.currentText()))
        layout.addRow(save_block)

        if selected_point_id is not None:
            selected_points = tuple(p for p in points if str(p.get("id", "")) == selected_point_id)
            if len(selected_points) != 1:
                layout.addRow(QLabel("Selected terminal point is missing or ambiguous.", self))
                return True
            point = selected_points[0]
            number = QLineEdit(str(point.get("terminal_number", "")), self)
            designation = QLineEdit(str(point.get("designation", "")), self)
            function = QLineEdit(str(point.get("function", "")), self)
            side = QLineEdit(str(point.get("side") or ""), self)
            manufacturer_designation = QLineEdit(str(point.get("manufacturer_designation") or ""), self)
            point_status = QComboBox(self)
            point_status.addItems(["PLANNED", "INSTALLED"])
            current_point_status = str(point.get("lifecycle_status", "PLANNED"))
            point_editable = current_point_status in {"PLANNED", "INSTALLED"}
            if not point_editable:
                point_status.addItem(current_point_status)
                point_status.setEnabled(False)
            point_status.setCurrentText(current_point_status)
            for control in (number, designation, function, side, manufacturer_designation):
                control.setEnabled(point_editable)
            layout.addRow(QLabel(f"Terminal point: {number.text()} · {selected_point_id}", self))
            for label, control in (("Terminal number", number), ("Designation", designation),
                ("Function", function), ("Side", side),
                ("Manufacturer designation", manufacturer_designation), ("Lifecycle", point_status)):
                layout.addRow(label, control)
            save_point = QPushButton("Apply Terminal Point Changes", self)
            save_point.setObjectName("ApplyTerminalPointRecord")
            save_point.setEnabled(point_editable)
            save_point.clicked.connect(lambda _=False, p=point, n=number, d=designation, fn=function,
                sd=side, md=manufacturer_designation, st=point_status:
                self._save_terminal_point_record(controller, p, n.text().strip(), d.text().strip(),
                    fn.text().strip(), sd.text().strip(), md.text().strip(), st.currentText()))
            layout.addRow(save_point)
            retire_point = QPushButton("Retire Terminal Point", self)
            retire_point.setObjectName("RetireTerminalPoint")
            retire_point.setEnabled(point_editable)
            retire_point.clicked.connect(lambda _=False, pid=selected_point_id:
                self._retire_terminal_point_record(controller, pid))
            layout.addRow(retire_point)
        else:
            layout.addRow(QLabel(f"Terminal points in block: {len(points)}", self))
            new_number, new_designation = QLineEdit("", self), QLineEdit("", self)
            new_function = QLineEdit("FEED_THROUGH", self)
            for control in (new_number, new_designation, new_function):
                control.setEnabled(block_editable)
            layout.addRow(QLabel("Add terminal point", self))
            layout.addRow("Terminal number", new_number)
            layout.addRow("Designation", new_designation)
            layout.addRow("Function", new_function)
            add_point = QPushButton("Add Terminal Point", self)
            add_point.setObjectName("AddTerminalPoint")
            add_point.setEnabled(block_editable)
            add_point.clicked.connect(lambda _=False, bid=block_id, n=new_number, d=new_designation, fn=new_function:
                self._add_terminal_point_record(controller, bid, n.text().strip(), d.text().strip(), fn.text().strip()))
            layout.addRow(add_point)
            retire_block = QPushButton("Retire Terminal Block and Active Points", self)
            retire_block.setObjectName("RetireTerminalBlock")
            retire_block.setEnabled(block_editable)
            retire_block.clicked.connect(lambda _=False, bid=block_id:
                self._retire_terminal_block_record(controller, bid))
            layout.addRow(retire_block)

        # Physical route authoring uses the canonical Core terminal identity
        # contract. Each semicolon-delimited hop path is committed atomically.
        layout.addRow(QLabel("Physical cable / core route", self))
        cable_tag, cable_service = QLineEdit("", self), QLineEdit("INSTRUMENTATION", self)
        cable_type, core_specs = QLineEdit("", self), QLineEdit("", self)
        core_specs.setPlaceholderText(
            "C1|SIGNAL|RED|equipment|role|label|; TB|terminal|label|point#"
            "C2|RETURN|BLACK|equipment|role|label|; TB|terminal|label|point"
        )
        core_specs.setToolTip(
            "One row per core, separated by '#'. Each row: core_tag|role|colour|"
            "terminal_path. Terminal path uses semicolon-separated "
            "equipment_id|terminal_role|designation|point_id references."
        )
        cable_area, cable_length = QLineEdit("", self), QLineEdit("", self)
        from_location, to_location = QLineEdit("", self), QLineEdit("", self)
        for label, control in (
            ("Cable tag", cable_tag), ("Service", cable_service),
            ("Cable type", cable_type), ("Cable cross-section mm²", cable_area),
            ("Cable length m", cable_length), ("From location", from_location),
            ("To location", to_location), ("Core definitions: tag|role|colour|terminal_path (# separated)", core_specs),
        ):
            layout.addRow(label, control)
        add_cable = QPushButton("Create Multi-Core Cable Bundle + Routes", self)
        add_cable.setObjectName("AddPhysicalCableRoute")
        add_cable.clicked.connect(
            lambda _=False, tag=cable_tag, service=cable_service, typ=cable_type,
            specs=core_specs, area=cable_area, length=cable_length,
            src=from_location, dst=to_location:
            self._add_physical_cable_route(
                controller, tag.text(), service.text(), typ.text(), specs.text(),
                area.text(), length.text(), src.text(), dst.text(),
            )
        )
        layout.addRow(add_cable)

        layout.addRow(QLabel("Panel wire / terminal jumper", self))
        jumper_tag, jumper_area, jumper_colour = QLineEdit("", self), QLineEdit("", self), QLineEdit("", self)
        jumper_role = QComboBox(self)
        jumper_role.addItems([item.value for item in WiringConductorRole])
        jumper_path = QLineEdit("", self)
        jumper_path.setPlaceholderText(
            "TB-ID|terminal-no|designation|point-ID; TB-ID|terminal-no|designation|point-ID"
        )
        layout.addRow("Jumper tag", jumper_tag)
        layout.addRow("Conductor role", jumper_role)
        layout.addRow("Cross-section mm²", jumper_area)
        layout.addRow("Colour", jumper_colour)
        layout.addRow("Ordered terminal path", jumper_path)
        add_jumper = QPushButton("Create Panel Wire / Jumper + Route Hops", self)
        add_jumper.setObjectName("AddPanelWireRoute")
        add_jumper.clicked.connect(
            lambda _=False, tag=jumper_tag, role=jumper_role, area=jumper_area,
            colour=jumper_colour, path=jumper_path:
            self._add_panel_wire_route(
                controller, tag.text(), role.currentText(), path.text(), area.text(), colour.text(),
            )
        )
        layout.addRow(add_jumper)

        # Sensor-only Core terminals are selected from the Application read model;
        # they are not represented by synthetic SLD nodes.
        layout.addRow(QLabel("RTD / Thermocouple physical terminal picker", self))
        sensor_terminal_picker = QComboBox(self)
        sensor_terminal_picker.setObjectName("InstrumentationSensorTerminalPicker")
        sensor_terminal_picker.addItem("Select a commissioned sensor terminal…", None)
        sensor_picker_adapter = InstrumentationSensorTerminalPickerAdapter()
        sensor_read_models = ()
        try:
            sensor_read_models = controller.application.read_temperature_sensor_terminals()
            lifecycle = controller.application.project_lifecycle
            sensor_choices = sensor_picker_adapter.choices(
                sensor_read_models,
                project_id=lifecycle.context.project_id,
                activation_generation=lifecycle.activation_generation,
            )
            for choice in sensor_choices:
                state = "in service" if choice.in_service else "out of service"
                sensor_terminal_picker.addItem(f"{choice.label} · {state}", choice)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            sensor_terminal_picker.addItem(f"Sensor terminal list unavailable: {exc}", None)
        layout.addRow("Canonical sensor terminal", sensor_terminal_picker)

        def append_selected_sensor_terminal(target: QLineEdit) -> None:
            choice = sensor_terminal_picker.currentData()
            if not isinstance(choice, InstrumentationTerminalChoice):
                if self._validation_label is not None:
                    self._validation_label.setText("Select an available RTD/Thermocouple terminal first.")
                return
            try:
                application = controller.application
                lifecycle = application.project_lifecycle
                current_models = application.read_temperature_sensor_terminals()
                reference = sensor_picker_adapter.resolve_selection(
                    choice, current_models,
                    project_id=lifecycle.context.project_id,
                    activation_generation=lifecycle.activation_generation,
                )
                fragment = "|".join((reference.equipment_id, reference.terminal_role, reference.designation, "", reference.equipment_incarnation_id or ""))
                existing = target.text().strip()
                identities = {
                    tuple(part.strip() for part in entry.split("|")[:2])
                    for entry in existing.split(";") if entry.strip()
                }
                if (reference.equipment_id, reference.terminal_role) in identities:
                    raise ValueError("Selected sensor terminal is already present in this route path.")
                target.setText(f"{existing}; {fragment}" if existing else fragment)
            except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
                if self._validation_label is not None:
                    self._validation_label.setText(f"Sensor terminal selection rejected: {exc}")

        append_sensor_to_jumper = QPushButton("Append Sensor to Panel-Wire Path", self)
        append_sensor_to_jumper.setObjectName("AppendSensorTerminalToPanelWirePath")
        append_sensor_to_jumper.clicked.connect(lambda _=False, target=jumper_path: append_selected_sensor_terminal(target))
        layout.addRow(append_sensor_to_jumper)

        layout.addRow(QLabel("Revise an existing physical carrier route", self))
        revise_kind = QComboBox(self)
        revise_kind.addItem("Cable core", CarrierKind.CABLE_CORE.value)
        revise_kind.addItem("Panel wire / jumper", CarrierKind.PANEL_WIRE.value)
        revise_id, revise_path = QComboBox(self), QLineEdit("", self)
        revise_id.setObjectName("ExistingPhysicalCarrierSelector")
        revise_id.setMinimumContentsLength(28)
        try:
            route_inventory = controller.application.read_instrumentation_wiring()
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            route_inventory = None
            revise_id.addItem(f"Carrier inventory unavailable: {exc}", None)

        def populate_carrier_choices(_index: int = 0) -> None:
            revise_id.clear()
            if route_inventory is None:
                revise_id.addItem("Carrier inventory unavailable", None)
                return
            if revise_kind.currentData() == CarrierKind.CABLE_CORE.value:
                for record in route_inventory.cores:
                    if record.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                        continue
                    cable = next(
                        (item for item in route_inventory.cables if item.get("id") == record.get("cable_id")),
                        {},
                    )
                    label = (
                        f"{cable.get('tag', record.get('cable_id', 'Cable'))} / "
                        f"Core {record.get('core_number', '?')} / "
                        f"{record.get('core_tag') or record.get('id')} "
                        f"[{record.get('lifecycle_status', 'PLANNED')}]"
                    )
                    revise_id.addItem(label, record.get("id"))
            else:
                for record in route_inventory.panel_wires:
                    if record.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                        continue
                    revise_id.addItem(
                        f"Panel wire {record.get('tag', record.get('id'))} / {record.get('id')} "
                        f"[{record.get('lifecycle_status', 'PLANNED')}]",
                        record.get("id"),
                    )

        revise_kind.currentIndexChanged.connect(populate_carrier_choices)
        populate_carrier_choices()
        revise_path.setPlaceholderText(
            "equipment_id|role|designation|point_id; intermediate; destination"
        )
        revise_path.setToolTip(
            "Enter the complete ordered route. Existing stable carrier identity is selected above; "
            "unchanged physical segments retain their hop IDs."
        )
        layout.addRow("Carrier type", revise_kind)
        layout.addRow("Existing carrier", revise_id)
        layout.addRow("Revised ordered terminal path", revise_path)
        revise_route = QPushButton("Revise Existing Route", self)
        revise_route.setObjectName("RevisePhysicalCarrierRoute")
        revise_route.setEnabled(revise_id.count() > 0 and revise_id.currentData() is not None)
        revise_id.currentIndexChanged.connect(
            lambda _=0: revise_route.setEnabled(revise_id.currentData() is not None)
        )
        revise_kind.currentIndexChanged.connect(
            lambda _=0: revise_route.setEnabled(revise_id.currentData() is not None)
        )
        revise_route.clicked.connect(
            lambda _=False, kind=revise_kind, cid=revise_id, path=revise_path:
            self._revise_physical_carrier_route(
                controller, str(kind.currentData()), str(cid.currentData() or ""), path.text(),
            )
        )
        layout.addRow(revise_route)
        append_sensor_to_revised_route = QPushButton("Append Selected Sensor to Revised Route", self)
        append_sensor_to_revised_route.setObjectName("AppendSensorTerminalToRevisedRoute")
        append_sensor_to_revised_route.setToolTip(
            "Append the currently selected, revalidated RTD/Thermocouple terminal to the "
            "complete replacement route. The route is not changed until Revise Existing Route is committed."
        )
        append_sensor_to_revised_route.clicked.connect(
            lambda _=False, target=revise_path: append_selected_sensor_terminal(target)
        )
        layout.addRow(append_sensor_to_revised_route)

        retire_carrier = QPushButton("Retire Selected Physical Carrier", self)
        retire_carrier.setObjectName("RetirePhysicalCarrier")
        retire_carrier.setEnabled(revise_id.currentData() is not None)
        revise_id.currentIndexChanged.connect(
            lambda _=0: retire_carrier.setEnabled(revise_id.currentData() is not None)
        )
        revise_kind.currentIndexChanged.connect(
            lambda _=0: retire_carrier.setEnabled(revise_id.currentData() is not None)
        )
        retire_carrier.setToolTip(
            "Retirement preserves carrier and hop history. Active signal bindings must be "
            "explicitly reconciled before retirement can proceed."
        )
        retire_carrier.clicked.connect(
            lambda _=False, kind=revise_kind, cid=revise_id:
            self._retire_physical_carrier(
                controller, str(kind.currentData()), str(cid.currentData() or ""),
            )
        )
        layout.addRow(retire_carrier)

        binding_selector = QComboBox(self)
        binding_selector.setObjectName("SignalCarrierBindingSelector")

        def populate_binding_choices(_index: int = 0) -> None:
            binding_selector.clear()
            try:
                current_inventory = controller.application.read_instrumentation_wiring()
            except (AttributeError, RuntimeError, TypeError, ValueError):
                return
            selected_kind = revise_kind.currentData()
            selected_carrier = revise_id.currentData()
            for binding in current_inventory.signal_bindings:
                if (binding.get("carrier_kind") == selected_kind
                        and binding.get("carrier_id") == selected_carrier):
                    binding_selector.addItem(
                        f"{binding.get('signal_id', 'Signal')} / {binding.get('id')}",
                        binding.get("id"),
                    )

        revise_id.currentIndexChanged.connect(populate_binding_choices)
        revise_kind.currentIndexChanged.connect(populate_binding_choices)
        populate_binding_choices()
        remove_binding = QPushButton("Remove Selected Signal-to-Carrier Binding", self)
        remove_binding.setObjectName("RemoveSignalCarrierBinding")
        remove_binding.setEnabled(binding_selector.currentData() is not None)
        binding_selector.currentIndexChanged.connect(
            lambda _=0: remove_binding.setEnabled(binding_selector.currentData() is not None)
        )
        def remove_selected_binding(_checked: bool = False) -> None:
            binding_id = str(binding_selector.currentData() or "")
            if not binding_id:
                return
            self._remove_signal_carrier_binding(controller, binding_id)
            populate_binding_choices()

        remove_binding.clicked.connect(remove_selected_binding)
        layout.addRow("Signal carrier bindings (explicit reconciliation)", binding_selector)
        layout.addRow(remove_binding)

        # A logical signal must originate from one explicitly configured MeasurementChannel.
        channel_selector = QComboBox(self)
        channel_selector.setObjectName("InstrumentationSignalChannelSelector")
        channel_description = QLineEdit("", self)
        try:
            channel_configurations = controller.application.read_measurement_channel_configurations()
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            channel_configurations = ()
            channel_selector.addItem(f"MeasurementChannel configuration unavailable: {exc}", None)
        for channel in channel_configurations:
            source_label = str(channel.source_id or "source not configured")
            channel_selector.addItem(
                f"{channel.name or channel.channel_id} / {channel.channel_id} — "
                f"{channel.signal_type} · {channel.phase} · {channel.unit} · {source_label}",
                channel.channel_id,
            )
        if channel_selector.count() == 0:
            channel_selector.addItem("No configured MeasurementChannels", None)
        layout.addRow(QLabel("Create logical signal from MeasurementChannel", self))
        layout.addRow("MeasurementChannel", channel_selector)
        layout.addRow("Signal description", channel_description)
        add_signal = QPushButton("Create Signal Definition", self)
        add_signal.setObjectName("CreateInstrumentationSignalDefinition")
        add_signal.setEnabled(channel_selector.currentData() is not None)
        channel_selector.currentIndexChanged.connect(
            lambda _=0: add_signal.setEnabled(channel_selector.currentData() is not None)
        )
        add_signal.clicked.connect(
            lambda _=False, ch=channel_selector, desc=channel_description:
            self._add_instrumentation_signal_definition(
                controller, str(ch.currentData() or ""), desc.text(),
            )
        )
        layout.addRow(add_signal)

        signal_to_carrier = QComboBox(self)
        signal_to_carrier.setObjectName("InstrumentationSignalForCarrierSelector")

        def populate_signal_choices(_index: int = 0) -> None:
            signal_to_carrier.clear()
            try:
                signal_inventory = controller.application.read_instrumentation_wiring()
            except (AttributeError, RuntimeError, TypeError, ValueError):
                signal_inventory = None
            if signal_inventory is not None:
                for signal in signal_inventory.signals:
                    signal_to_carrier.addItem(
                        f"{signal.get('tag', signal.get('id'))} / {signal.get('id')} — "
                        f"{signal.get('description', '')}", signal.get("id")
                    )
            if signal_to_carrier.count() == 0:
                signal_to_carrier.addItem("No logical signal definitions", None)

        populate_signal_choices()
        carrier_direction = QComboBox(self)
        carrier_direction.setObjectName("InstrumentationCarrierDirection")
        for direction in ("SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"):
            carrier_direction.addItem(direction, direction)
        bind_signal = QPushButton("Bind Signal to Selected Physical Carrier", self)
        bind_signal.setObjectName("BindInstrumentationSignalCarrier")

        def refresh_signal_binding_enabled(_index: int = 0) -> None:
            bind_signal.setEnabled(
                signal_to_carrier.currentData() is not None
                and revise_id.currentData() is not None
            )

        signal_to_carrier.currentIndexChanged.connect(refresh_signal_binding_enabled)
        revise_id.currentIndexChanged.connect(refresh_signal_binding_enabled)
        revise_kind.currentIndexChanged.connect(refresh_signal_binding_enabled)
        def bind_selected_signal(_checked: bool = False) -> None:
            self._bind_instrumentation_signal_carrier(
                controller, str(signal_to_carrier.currentData() or ""),
                str(revise_kind.currentData() or ""), str(revise_id.currentData() or ""),
                str(carrier_direction.currentData() or ""),
            )
            populate_binding_choices()
            populate_signal_choices()

        bind_signal.clicked.connect(bind_selected_signal)
        add_signal.clicked.connect(lambda _=False: populate_signal_choices())
        layout.addRow("Logical signal", signal_to_carrier)
        layout.addRow("Carrier direction", carrier_direction)
        layout.addRow(bind_signal)
        refresh_signal_binding_enabled()

        try:
            endpoint_inventory = controller.application.read_instrumentation_wiring()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            endpoint_inventory = None

        # A Protection consumer is selected from the active project binding
        # authority; the physical sink is independently selected from the
        # canonical terminal-point inventory.
        layout.addRow(QLabel("Bind logical signal to Protection input", self))
        protection_signal = QComboBox(self)
        protection_signal.setObjectName("ProtectionEndpointSignalSelector")
        for signal in (() if endpoint_inventory is None else endpoint_inventory.signals):
            protection_signal.addItem(
                f"{signal.get('tag', signal.get('id'))} / {signal.get('id')}",
                signal.get("id"),
            )
        if protection_signal.count() == 0:
            protection_signal.addItem("No logical signal definitions", None)
        protection_input = QComboBox(self)
        protection_input.setObjectName("ProtectionMeasurementBindingSelector")
        try:
            protection_bindings = controller.application.read_protection_measurement_bindings()
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            protection_bindings = ()
            protection_input.addItem(f"Protection input inventory unavailable: {exc}", None)
        for item in protection_bindings:
            protection_input.addItem(
                f"{item.protection_element_id} / {item.relay_input_id} "
                f"· channel {item.channel_id} · binding {item.binding_id}",
                item.binding_id,
            )
        if protection_input.count() == 0:
            protection_input.addItem("No configured Protection measurement inputs", None)
        protection_sink = QComboBox(self)
        protection_sink.setObjectName("ProtectionPhysicalSinkTerminalSelector")
        if endpoint_inventory is not None:
            blocks_by_id = {str(item.get("id")): item for item in endpoint_inventory.terminal_blocks}
            for point in endpoint_inventory.terminal_points:
                if point.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                block = blocks_by_id.get(str(point.get("terminal_block_id")), {})
                if block.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                protection_sink.addItem(
                    f"{block.get('tag', block.get('id'))} / {point.get('terminal_number')} "
                    f"({point.get('designation')}) · {point.get('id')}",
                    point.get("id"),
                )
        if protection_sink.count() == 0:
            protection_sink.addItem("No active terminal points", None)
        protection_direction = QComboBox(self)
        protection_direction.setObjectName("ProtectionEndpointDirection")
        for direction in ("SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"):
            protection_direction.addItem(direction, direction)
        bind_protection_endpoint = QPushButton("Create Protection Signal Endpoint Binding", self)
        bind_protection_endpoint.setObjectName("CreateProtectionSignalEndpointBinding")
        bind_protection_endpoint.setEnabled(
            protection_signal.currentData() is not None
            and protection_input.currentData() is not None
            and protection_sink.currentData() is not None
        )
        def refresh_protection_endpoint_enabled(_index: int = 0) -> None:
            bind_protection_endpoint.setEnabled(
                protection_signal.currentData() is not None
                and protection_input.currentData() is not None
                and protection_sink.currentData() is not None
            )
        protection_signal.currentIndexChanged.connect(refresh_protection_endpoint_enabled)
        protection_input.currentIndexChanged.connect(refresh_protection_endpoint_enabled)
        protection_sink.currentIndexChanged.connect(refresh_protection_endpoint_enabled)
        bind_protection_endpoint.clicked.connect(
            lambda _=False, signal=protection_signal, consumer=protection_input,
            sink=protection_sink, direction=protection_direction:
            self._bind_signal_to_protection_input(
                controller, str(signal.currentData() or ""),
                str(consumer.currentData() or ""), str(sink.currentData() or ""),
                str(direction.currentData() or ""),
            )
        )
        layout.addRow("Logical signal", protection_signal)
        layout.addRow("Configured Protection input", protection_input)
        layout.addRow("Physical sink terminal", protection_sink)
        layout.addRow("Signal direction", protection_direction)
        layout.addRow(bind_protection_endpoint)

        # Control destinations come only from the active Control read model:
        # action identity, component identity and declared input name.
        layout.addRow(QLabel("Bind logical signal to Control input", self))
        control_signal = QComboBox(self)
        control_signal.setObjectName("ControlEndpointSignalSelector")
        for signal in (() if endpoint_inventory is None else endpoint_inventory.signals):
            control_signal.addItem(
                f"{signal.get('tag', signal.get('id'))} / {signal.get('id')}",
                signal.get("id"),
            )
        if control_signal.count() == 0:
            control_signal.addItem("No logical signal definitions", None)
        control_action = QComboBox(self)
        control_action.setObjectName("ControlEndpointActionSelector")
        control_component = QComboBox(self)
        control_component.setObjectName("ControlEndpointComponentSelector")
        control_input = QComboBox(self)
        control_input.setObjectName("ControlEndpointInputSelector")
        control_control_read = None
        try:
            control_control_read = controller.application.read_control()
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            control_action.addItem(f"Control read model unavailable: {exc}", None)
        if control_control_read is not None:
            seen_control_ids: set[str] = set()
            for action in control_control_read.action_bindings:
                if action.control_id in seen_control_ids:
                    continue
                seen_control_ids.add(action.control_id)
                control_action.addItem(
                    f"{action.control_id} · {action.target_type}/{action.target_id} · {action.action}",
                    action.control_id,
                )
        if control_action.count() == 0:
            control_action.addItem("No configured Control action bindings", None)
        control_components = () if control_control_read is None else control_control_read.components
        for component in control_components:
            control_component.addItem(
                f"{component.component_type} / {component.component_id}",
                component.component_id,
            )
        if control_component.count() == 0:
            control_component.addItem("No Control components", None)
        def populate_control_inputs(_index: int = 0) -> None:
            control_input.clear()
            selected_component = str(control_component.currentData() or "")
            selected = tuple(item for item in control_components if item.component_id == selected_component)
            if len(selected) == 1:
                for name in selected[0].inputs:
                    value_type = selected[0].input_signal_types.get(name, "unknown")
                    control_input.addItem(f"{name} · {value_type}", name)
            if control_input.count() == 0:
                control_input.addItem("No declared inputs for selected component", None)
        control_component.currentIndexChanged.connect(populate_control_inputs)
        populate_control_inputs()
        control_sink = QComboBox(self)
        control_sink.setObjectName("ControlPhysicalSinkTerminalSelector")
        if endpoint_inventory is not None:
            blocks_by_id = {str(item.get("id")): item for item in endpoint_inventory.terminal_blocks}
            for point in endpoint_inventory.terminal_points:
                if point.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                block = blocks_by_id.get(str(point.get("terminal_block_id")), {})
                if block.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                control_sink.addItem(
                    f"{block.get('tag', block.get('id'))} / {point.get('terminal_number')} "
                    f"({point.get('designation')}) · {point.get('id')}",
                    point.get("id"),
                )
        if control_sink.count() == 0:
            control_sink.addItem("No active terminal points", None)
        control_direction = QComboBox(self)
        control_direction.setObjectName("ControlEndpointDirection")
        for direction in ("SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"):
            control_direction.addItem(direction, direction)
        bind_control_endpoint = QPushButton("Create Control Signal Endpoint Binding", self)
        bind_control_endpoint.setObjectName("CreateControlSignalEndpointBinding")
        def refresh_control_endpoint_enabled(_index: int = 0) -> None:
            bind_control_endpoint.setEnabled(
                control_signal.currentData() is not None
                and control_action.currentData() is not None
                and control_component.currentData() is not None
                and control_input.currentData() is not None
                and control_sink.currentData() is not None
            )
        for selector in (control_signal, control_action, control_component, control_input, control_sink):
            selector.currentIndexChanged.connect(refresh_control_endpoint_enabled)
        refresh_control_endpoint_enabled()
        bind_control_endpoint.clicked.connect(
            lambda _=False, signal=control_signal, action=control_action,
            component=control_component, input_selector=control_input,
            sink=control_sink, direction=control_direction:
            self._bind_signal_to_control_input(
                controller, str(signal.currentData() or ""),
                str(action.currentData() or ""), str(component.currentData() or ""),
                str(input_selector.currentData() or ""), str(sink.currentData() or ""),
                str(direction.currentData() or ""),
            )
        )
        layout.addRow("Logical signal", control_signal)
        layout.addRow("Control action identity", control_action)
        layout.addRow("Control component", control_component)
        layout.addRow("Declared component input", control_input)
        layout.addRow("Physical sink terminal", control_sink)
        layout.addRow("Signal direction", control_direction)
        layout.addRow(bind_control_endpoint)

        # Removal is available only for a persisted Control endpoint. The
        # Application removes its exact mapping and endpoint in one transaction.
        control_endpoint_remove = QComboBox(self)
        control_endpoint_remove.setObjectName("ControlEndpointRemovalSelector")
        if endpoint_inventory is not None:
            for binding in endpoint_inventory.endpoint_bindings:
                endpoint_data = binding.get("endpoint", {})
                if endpoint_data.get("kind") != SignalEndpointKind.CONTROL_INPUT.value:
                    continue
                control_endpoint_remove.addItem(
                    f"{endpoint_data.get('owner_id')} / {endpoint_data.get('endpoint_id')}."
                    f"{endpoint_data.get('port')} · signal {binding.get('signal_id')} · {binding.get('id')}",
                    binding.get("id"),
                )
        if control_endpoint_remove.count() == 0:
            control_endpoint_remove.addItem("No persisted Control endpoint bindings", None)
        remove_control_endpoint = QPushButton("Remove Control Endpoint and Mapping Atomically", self)
        remove_control_endpoint.setObjectName("RemoveControlSignalEndpointBinding")
        remove_control_endpoint.setEnabled(control_endpoint_remove.currentData() is not None)
        control_endpoint_remove.currentIndexChanged.connect(
            lambda _index=0: remove_control_endpoint.setEnabled(
                control_endpoint_remove.currentData() is not None
            )
        )
        def remove_selected_control_endpoint(_checked: bool = False) -> None:
            binding_id = str(control_endpoint_remove.currentData() or "")
            if not binding_id:
                return
            self._remove_control_signal_endpoint_binding(controller, binding_id)
            self._refresh_endpoint_authoring_controls()
        remove_control_endpoint.clicked.connect(remove_selected_control_endpoint)
        layout.addRow("Persisted Control endpoints", control_endpoint_remove)
        layout.addRow(remove_control_endpoint)

        control_endpoint_revision = QComboBox(self)
        control_endpoint_revision.setObjectName("ControlEndpointRevisionSelector")
        if endpoint_inventory is not None:
            for binding in endpoint_inventory.endpoint_bindings:
                endpoint_data = binding.get("endpoint", {})
                if endpoint_data.get("kind") == SignalEndpointKind.CONTROL_INPUT.value:
                    control_endpoint_revision.addItem(
                        f"{endpoint_data.get('owner_id')} / {endpoint_data.get('endpoint_id')}."
                        f"{endpoint_data.get('port')} · {binding.get('id')}",
                        binding.get("id"),
                    )
        if control_endpoint_revision.count() == 0:
            control_endpoint_revision.addItem("No Control endpoints available to revise", None)
        replacement_sink = QComboBox(self)
        replacement_sink.setObjectName("ControlEndpointReplacementTerminalSelector")
        if endpoint_inventory is not None:
            blocks_by_id = {str(item.get("id")): item for item in endpoint_inventory.terminal_blocks}
            for point in endpoint_inventory.terminal_points:
                if point.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                block = blocks_by_id.get(str(point.get("terminal_block_id")))
                if block is None or block.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                replacement_sink.addItem(
                    f"{block.get('tag', block.get('id'))} / {point.get('terminal_number')} "
                    f"({point.get('designation')})",
                    point.get("id"),
                )
        if replacement_sink.count() == 0:
            replacement_sink.addItem("No active terminal points", None)
        revised_direction = QComboBox(self)
        revised_direction.setObjectName("ControlEndpointRevisedDirection")
        for direction in ("SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"):
            revised_direction.addItem(direction, direction)
        revise_control_endpoint = QPushButton("Revise Control Endpoint Sink / Direction", self)
        revise_control_endpoint.setObjectName("ReviseControlSignalEndpointBinding")
        revise_control_endpoint.setEnabled(
            control_endpoint_revision.currentData() is not None
            and replacement_sink.currentData() is not None
        )
        def refresh_control_endpoint_revision(_index: int = 0) -> None:
            revise_control_endpoint.setEnabled(
                control_endpoint_revision.currentData() is not None
                and replacement_sink.currentData() is not None
            )
        control_endpoint_revision.currentIndexChanged.connect(refresh_control_endpoint_revision)
        replacement_sink.currentIndexChanged.connect(refresh_control_endpoint_revision)
        revise_control_endpoint.clicked.connect(
            lambda _=False, binding=control_endpoint_revision, sink=replacement_sink,
            direction=revised_direction:
            self._revise_control_signal_endpoint_binding(
                controller, str(binding.currentData() or ""),
                str(sink.currentData() or ""), str(direction.currentData() or ""),
            )
        )
        layout.addRow("Control endpoint to revise", control_endpoint_revision)
        layout.addRow("Replacement physical sink terminal", replacement_sink)
        layout.addRow("Revised signal direction", revised_direction)
        layout.addRow(revise_control_endpoint)

        # Protection endpoint lifecycle controls are backed by exact active
        # ProtectionMeasurementBinding identities; endpoint ID is never free text.
        protection_endpoint_rows = []
        try:
            active_protection_bindings = controller.application.read_protection_measurement_bindings()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            active_protection_bindings = ()
        active_protection_keys = {
            (item.protection_element_id, item.binding_id, item.relay_input_id)
            for item in active_protection_bindings
        }
        if endpoint_inventory is not None:
            for binding in endpoint_inventory.endpoint_bindings:
                endpoint_data = binding.get("endpoint", {})
                if endpoint_data.get("kind") != SignalEndpointKind.PROTECTION_INPUT.value:
                    continue
                key = (
                    str(endpoint_data.get("owner_id", "")),
                    str(endpoint_data.get("endpoint_id", "")),
                    str(endpoint_data.get("port", "")),
                )
                if key in active_protection_keys:
                    protection_endpoint_rows.append((binding, endpoint_data))

        protection_endpoint_remove = QComboBox(self)
        protection_endpoint_remove.setObjectName("ProtectionEndpointRemovalSelector")
        for binding, endpoint_data in protection_endpoint_rows:
            protection_endpoint_remove.addItem(
                f"{endpoint_data.get('owner_id')} / {endpoint_data.get('port')} "
                f"· binding {endpoint_data.get('endpoint_id')} · {binding.get('id')}",
                binding.get("id"),
            )
        if protection_endpoint_remove.count() == 0:
            protection_endpoint_remove.addItem("No reconciled Protection endpoint bindings", None)
        remove_protection_endpoint = QPushButton("Remove Protection Physical Endpoint", self)
        remove_protection_endpoint.setObjectName("RemoveProtectionSignalEndpointBinding")
        remove_protection_endpoint.setEnabled(protection_endpoint_remove.currentData() is not None)
        protection_endpoint_remove.currentIndexChanged.connect(
            lambda _index=0: remove_protection_endpoint.setEnabled(
                protection_endpoint_remove.currentData() is not None
            )
        )
        def remove_selected_protection_endpoint(_checked: bool = False) -> None:
            binding_id = str(protection_endpoint_remove.currentData() or "")
            if not binding_id:
                return
            self._remove_protection_signal_endpoint_binding(controller, binding_id)
            self._refresh_endpoint_authoring_controls()

        remove_protection_endpoint.clicked.connect(remove_selected_protection_endpoint)
        layout.addRow("Reconciled Protection endpoints", protection_endpoint_remove)
        layout.addRow(remove_protection_endpoint)

        protection_endpoint_revision = QComboBox(self)
        protection_endpoint_revision.setObjectName("ProtectionEndpointRevisionSelector")
        for binding, endpoint_data in protection_endpoint_rows:
            protection_endpoint_revision.addItem(
                f"{endpoint_data.get('owner_id')} / {endpoint_data.get('port')} "
                f"· binding {endpoint_data.get('endpoint_id')} · {binding.get('id')}",
                binding.get("id"),
            )
        if protection_endpoint_revision.count() == 0:
            protection_endpoint_revision.addItem("No reconciled Protection endpoints to revise", None)
        protection_replacement_sink = QComboBox(self)
        protection_replacement_sink.setObjectName("ProtectionEndpointReplacementTerminalSelector")
        if endpoint_inventory is not None:
            blocks_by_id = {str(item.get("id")): item for item in endpoint_inventory.terminal_blocks}
            for point in endpoint_inventory.terminal_points:
                if point.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                block = blocks_by_id.get(str(point.get("terminal_block_id")))
                if block is None or block.get("lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                    continue
                protection_replacement_sink.addItem(
                    f"{block.get('tag', block.get('id'))} / {point.get('terminal_number')} "
                    f"({point.get('designation')})", point.get("id"),
                )
        if protection_replacement_sink.count() == 0:
            protection_replacement_sink.addItem("No active terminal points", None)
        protection_revised_direction = QComboBox(self)
        protection_revised_direction.setObjectName("ProtectionEndpointRevisedDirection")
        for direction in ("SOURCE_TO_SINK", "SINK_TO_SOURCE", "BIDIRECTIONAL"):
            protection_revised_direction.addItem(direction, direction)
        revise_protection_endpoint = QPushButton("Revise Protection Endpoint Sink / Direction", self)
        revise_protection_endpoint.setObjectName("ReviseProtectionSignalEndpointBinding")
        revise_protection_endpoint.setEnabled(
            protection_endpoint_revision.currentData() is not None
            and protection_replacement_sink.currentData() is not None
        )
        def refresh_protection_endpoint_revision(_index: int = 0) -> None:
            revise_protection_endpoint.setEnabled(
                protection_endpoint_revision.currentData() is not None
                and protection_replacement_sink.currentData() is not None
            )
        protection_endpoint_revision.currentIndexChanged.connect(refresh_protection_endpoint_revision)
        protection_replacement_sink.currentIndexChanged.connect(refresh_protection_endpoint_revision)
        revise_protection_endpoint.clicked.connect(
            lambda _=False, binding=protection_endpoint_revision,
            sink=protection_replacement_sink, direction=protection_revised_direction:
            self._revise_protection_signal_endpoint_binding(
                controller, str(binding.currentData() or ""),
                str(sink.currentData() or ""), str(direction.currentData() or ""),
            )
        )
        layout.addRow("Protection endpoint to revise", protection_endpoint_revision)
        layout.addRow("Replacement physical sink terminal", protection_replacement_sink)
        layout.addRow("Revised signal direction", protection_revised_direction)
        layout.addRow(revise_protection_endpoint)

        # Retired/replaced physical carriers remain visible as immutable history.
        # This selector is intentionally read-only: route and binding mutations
        # are available only for active carriers above.
        history_selector = QComboBox(self)
        history_selector.setObjectName("PhysicalCarrierHistorySelector")
        try:
            history_inventory = controller.application.read_instrumentation_wiring()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            history_inventory = None
        if history_inventory is not None:
            for kind, records in (
                (CarrierKind.CABLE_CORE.value, history_inventory.cores),
                (CarrierKind.PANEL_WIRE.value, history_inventory.panel_wires),
            ):
                for record in records:
                    status = record.get("lifecycle_status", "PLANNED")
                    if status not in {"RETIRED", "REPLACED"}:
                        continue
                    carrier_id = record.get("id", "")
                    hop_count = sum(
                        1 for hop in history_inventory.connection_hops
                        if hop.get("carrier_kind") == kind
                        and hop.get("carrier_id") == carrier_id
                    )
                    revision = record.get("revision", "?")
                    history_selector.addItem(
                        f"{kind} / {carrier_id} [{status}] rev {revision} / {hop_count} hops",
                        carrier_id,
                    )
        if history_selector.count() == 0:
            history_selector.addItem("No retired/replaced physical carriers", None)
        history_selector.setEnabled(False)
        layout.addRow("Physical carrier history (read-only)", history_selector)

        # Read-only projection of actual Control/Protection receivers validated
        # against the active project's canonical MeasurementChannel identities.
        receiver_selector = QComboBox(self)
        receiver_selector.setObjectName("InstrumentationReceiverReconciliation")
        try:
            receiver_rows = controller.application.read_instrumentation_receiver_reconciliation()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            receiver_rows = ()
        for receiver in receiver_rows:
            status = "COMPATIBLE" if receiver.compatible else "INCOMPATIBLE"
            diagnostic = "; ".join(receiver.diagnostics)
            label = (
                f"{receiver.receiver_kind} / {receiver.receiver_id} / "
                f"{receiver.input_id} [{status}]"
            )
            if diagnostic:
                label += f" — {diagnostic}"
            receiver_selector.addItem(label, receiver.receiver_id)
        if receiver_selector.count() == 0:
            receiver_selector.addItem(
                "No mapped Control/Protection consumers for instrumentation signals",
                None,
            )
        receiver_selector.setEnabled(False)
        layout.addRow("Control/Protection compatibility (read-only)", receiver_selector)

        # Logical endpoint bindings remain visible even when their physical
        # carrier route is unresolved, retired or intentionally unbound. This
        # list is informational only; route navigation remains resolved-only.
        endpoint_selector = QComboBox(self)
        endpoint_selector.setObjectName("InstrumentationLogicalEndpointReconciliation")
        endpoint_targets: tuple[dict[str, Any], ...] = ()
        navigator = self._instrumentation_wiring_navigator
        if navigator is not None:
            try:
                endpoint_targets = tuple(navigator.endpoint_reconciliation_targets())
            except (AttributeError, RuntimeError, TypeError, ValueError):
                endpoint_targets = ()
        for target in endpoint_targets:
            status = str(target.get("route_status", "UNRESOLVED")).upper()
            label = (
                f"{target.get('consumer_kind')} / {target.get('consumer_identity')} / "
                f"{target.get('port')} — Signal {target.get('signal_id')} [{status}]"
            )
            endpoint_selector.addItem(label, target)
            diagnostic = "; ".join(target.get("diagnostics", ()))
            endpoint_selector.setItemData(
                endpoint_selector.count() - 1,
                f"Logical endpoint binding {target.get('binding_id')} is retained. "
                f"Physical route: {status}. {diagnostic}".strip(),
                Qt.ItemDataRole.ToolTipRole,
            )
        if endpoint_selector.count() == 0:
            endpoint_selector.addItem("No persisted Control/Protection endpoint bindings", None)
        endpoint_selector.setEnabled(False)
        layout.addRow("Logical consumer endpoints (read-only)", endpoint_selector)

        # Navigation targets come from the same exact endpoint resolver used by
        # SLD route provenance. They are revalidated again on activation.
        navigator = self._instrumentation_wiring_navigator
        navigation_selector = QComboBox(self)
        navigation_selector.setObjectName("InstrumentationConsumerNavigation")
        navigation_targets: list[dict[str, Any]] = []
        if navigator is not None:
            try:
                provenance = navigator.provenance_targets()
                navigation_targets = [
                    dict(target)
                    for entries in provenance.values()
                    for target in entries
                    if isinstance(target, dict)
                ]
            except (AttributeError, RuntimeError, TypeError, ValueError):
                navigation_targets = []
        navigation_targets.sort(key=lambda target: (
            str(target.get("target_editor", "")),
            str(target.get("owner_id", "")),
            str(target.get("port", "")),
            str(target.get("signal_id", "")),
            str(target.get("binding_id", "")),
        ))
        for target in navigation_targets:
            label = str(target.get("label") or "Resolved instrumentation consumer")
            signal_id = str(target.get("signal_id") or "")
            navigation_selector.addItem(f"{label} — Signal {signal_id}", target)
            navigation_selector.setItemData(
                navigation_selector.count() - 1,
                str(target.get("detail") or ""),
                Qt.ItemDataRole.ToolTipRole,
            )
        if navigation_selector.count() == 0:
            navigation_selector.addItem("No resolved physical consumers available", None)
        navigation_selector.setEnabled(bool(navigation_targets))
        layout.addRow("Open resolved consumer", navigation_selector)
        navigate_button = QPushButton("Open Control / Protection Consumer", self)
        navigate_button.setObjectName("NavigateInstrumentationConsumer")
        navigate_button.setEnabled(bool(navigation_targets) and navigator is not None)
        navigation_status = QLabel(
            "Select a resolved consumer and open its owning workspace." if navigation_targets
            else "Navigation requires a current, resolved physical signal path.",
            self,
        )
        navigation_status.setWordWrap(True)
        navigate_button.clicked.connect(
            lambda _=False, combo=navigation_selector, status=navigation_status:
                self._navigate_to_instrumentation_consumer(combo, status)
        )
        layout.addRow(navigate_button)
        layout.addRow(navigation_status)

        offset_x, offset_y = QDoubleSpinBox(self), QDoubleSpinBox(self)
        for control, key in ((offset_x, "offset_x"), (offset_y, "offset_y")):
            control.setRange(-1000000.0, 1000000.0)
            control.setDecimals(2)
            control.setValue(float(values[key]))
        visible = QCheckBox("Show terminal block and point labels", self)
        visible.setChecked(bool(values["visible"]))
        layout.addRow("Offset X", offset_x)
        layout.addRow("Offset Y", offset_y)
        layout.addRow(visible)
        apply_button = QPushButton("Apply Terminal Layout", self)
        apply_button.setObjectName("ApplyTerminalBlockLayout")
        apply_button.clicked.connect(lambda _=False, bid=block_id, ox=offset_x, oy=offset_y, vis=visible:
            self._save_terminal_block_layout(bid, ox.value(), oy.value(), vis.isChecked()))
        reset_button = QPushButton("Reset Terminal Layout", self)
        reset_button.setObjectName("ResetTerminalBlockLayout")
        reset_button.clicked.connect(lambda _=False, bid=block_id: self._reset_terminal_block_layout(bid))
        layout.addRow(apply_button, reset_button)
        return True

    def _navigate_to_instrumentation_consumer(self, selector: QComboBox, status: QLabel) -> None:
        """Revalidate and navigate to the selected canonical Control/Protection consumer."""
        navigator = self._instrumentation_wiring_navigator
        target = selector.currentData()
        if navigator is None or not isinstance(target, dict):
            status.setText("No canonical resolved consumer is selected.")
            return
        try:
            result = navigator.navigate_to_consumer(dict(target))
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            status.setText(f"Consumer navigation failed: {exc}")
            return
        status.setText(str(getattr(result, "message", "Consumer navigation did not return a result.")))
        status.setProperty("role", "validationSuccess" if getattr(result, "success", False) else "validationError")
        try:
            status.style().unpolish(status)
            status.style().polish(status)
        except RuntimeError:
            pass

    def _save_terminal_block_layout(
        self, block_id: str, offset_x: float, offset_y: float, visible: bool,
    ) -> None:
        controller = self._sld_controller
        if controller is None:
            return
        try:
            controller.set_instrumentation_terminal_block_layout(
                block_id, offset_x=offset_x, offset_y=offset_y, visible=visible,
            )
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal layout update rejected: {exc}")
            return
        self._refresh_sld_annotation_controls()

    def _reset_terminal_block_layout(self, block_id: str) -> None:
        controller = self._sld_controller
        if controller is None:
            return
        try:
            controller.clear_instrumentation_terminal_block_layout(block_id)
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Terminal layout reset rejected: {exc}")
            return
        self._refresh_sld_annotation_controls()

    def _save_sld_annotation(
        self, block_id: str, fields_text: str, visible: bool, offset_x: float, offset_y: float
    ) -> None:
        controller = self._sld_controller
        document = getattr(controller, "active_document", None) if controller is not None else None
        if document is None:
            return
        fields = [value.strip() for value in fields_text.split(",") if value.strip()]
        blocks = [block.to_dict() for block in document.annotation_blocks]
        found = False
        for block in blocks:
            if block["block_id"] == block_id:
                block.update(fields=fields, visible=visible, offset_x=offset_x, offset_y=offset_y)
                found = True
                break
        if not found:
            return
        try:
            controller.set_annotation_blocks(blocks)
        except (RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Annotation update rejected: {exc}")
            return
        self._refresh_sld_annotation_controls()

    def _add_sld_annotation(self, node_id: str) -> None:
        controller = self._sld_controller
        document = getattr(controller, "active_document", None) if controller is not None else None
        if document is None or document.model.get_node_optional(node_id) is None:
            return
        blocks = [block.to_dict() for block in document.annotation_blocks]
        blocks.append({
            "block_id": "annotation-" + uuid4().hex,
            "node_id": node_id,
            "visible": True,
            "fields": ["identity", "type"],
            "offset_x": 70.0,
            "offset_y": -20.0,
        })
        try:
            controller.set_annotation_blocks(blocks)
        except (RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Annotation creation rejected: {exc}")
            return
        self._refresh_sld_annotation_controls()

    def _remove_sld_annotation(self, block_id: str) -> None:
        controller = self._sld_controller
        document = getattr(controller, "active_document", None) if controller is not None else None
        if document is None:
            return
        blocks = [block.to_dict() for block in document.annotation_blocks if block.block_id != block_id]
        try:
            controller.set_annotation_blocks(blocks)
        except (RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Annotation removal rejected: {exc}")
            return
        self._refresh_sld_annotation_controls()

    def _active_inspector_scope(self) -> tuple[str, int, str] | None:
        """Return the authoritative active project/document scope for Inspector edits."""
        application = self._application
        if application is None:
            return None
        try:
            lifecycle = application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            presentation = lifecycle.presentation
            project_id = getattr(context, "project_id", None)
            document_id = getattr(presentation, "document_id", None)
            if (
                lifecycle.state != "ACTIVE"
                or not lifecycle.has_project
                or not isinstance(project_id, str)
                or not project_id.strip()
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 1
                or not isinstance(document_id, str)
                or not document_id.strip()
            ):
                return None
            return project_id.strip(), generation, document_id.strip()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def _inspector_target_scope_is_current(self, target: Any, *, report: bool = True) -> bool:
        """Fail closed unless an existing Inspector target belongs to the exact live activation."""
        expected = (
            getattr(target, "project_id", None),
            getattr(target, "activation_generation", None),
            getattr(target, "document_id", None),
        )
        valid_expected = (
            isinstance(expected[0], str) and bool(expected[0].strip())
            and isinstance(expected[1], int) and not isinstance(expected[1], bool)
            and expected[1] >= 1
            and isinstance(expected[2], str) and bool(expected[2].strip())
        )
        active = self._active_inspector_scope()
        if valid_expected and expected == active:
            return True
        if report and self._validation_label is not None:
            self._validation_label.setText(
                "Engineering edit blocked: this Inspector target is missing or belongs to a "
                "different project activation or SLD document. Reselect the current object and retry."
            )
            self._validation_label.setProperty("role", "validationError")
        return False

    def configure_parameter(self, parameter_id: str, value: Any) -> Any:
        if self._engineering_editor is None:
            raise RuntimeError("Properties configuration runtime is not bound.")
        target = self.logical_panel.target
        if target is None:
            raise RuntimeError("No projected element is selected.")
        if not self._inspector_target_scope_is_current(target):
            raise RuntimeError("Inspector target is stale or lacks project/document provenance.")
        intent = self._engineering_editor.intent_from_projection(target, {parameter_id: value})
        if self.logical_panel.target is not target or not self._inspector_target_scope_is_current(target):
            raise RuntimeError("Inspector target changed before the engineering edit could be submitted.")
        return self._engineering_editor.submit(intent)

    def select_phase_domain_record(self, record_type: str, record_id: str) -> bool:
        """Route an SLD phase-domain hit to the existing physical-conductor inspector."""
        self.set_target(None)
        return self._phase_domain_conductor_panel.select_record(record_type, record_id)

    def clear_phase_domain_selection(self) -> None:
        """Clear a previous phase-domain inspector selection when SLD focus changes."""
        self._phase_domain_conductor_panel.clear_selection()

    @property
    def target(self) -> Any | None:
        return self.logical_panel.target

    def set_target(self, target: Any | None) -> None:
        self._creation_mode = False
        self._batch_targets = ()
        self._batch_parameters = ()
        if self._batch_table is not None:
            self._batch_table.hide()
        if self._batch_status_label is not None:
            self._batch_status_label.hide()
        if self._batch_apply_button is not None:
            self._batch_apply_button.hide()
        self._scroll_area.show()
        self._action_footer.show()
        self.logical_panel.set_target(target)
        self._sampling_filter_profile_editor.refresh()
        self._render_projection(target)

    def set_batch_targets(self, targets: tuple[ProjectionState, ...] | list[ProjectionState]) -> None:
        """Render compatible committed equipment as a keyboard-traversable parameter grid."""
        values = tuple(targets)
        if len(values) < 2 or any(not isinstance(item, ProjectionState) for item in values):
            raise ValueError("Batch Inspector requires at least two valid equipment projections.")
        if any(item.identity_kind != "element" for item in values):
            raise ValueError("Batch Inspector supports committed equipment only.")
        if len({item.display_type.strip().lower() for item in values}) != 1:
            raise ValueError("Batch Inspector requires compatible equipment types.")
        self._batch_targets = values
        self._batch_parameters = self._common_batch_parameters(values)
        self.logical_panel.clear_target()
        self._scroll_area.hide()
        self._action_footer.hide()
        if self._batch_status_label is not None:
            mixed = []
            for parameter in self._batch_parameters:
                distinct = {repr(self._parameter_value_for(target, parameter.parameter_id)) for target in values}
                if len(distinct) > 1:
                    mixed.append(parameter.display_name or parameter.parameter_id)
            summary = (
                "Mixed values across selection: " + ", ".join(mixed) + ". Each row retains its own value."
                if mixed else "Selected equipment values are consistent. Edit cells directly; Tab and Shift+Tab move between cells."
            )
            if not self._batch_parameters:
                summary = "No common editable non-topology parameters are available for this selection."
            self._batch_status_label.setText(summary)
            self._batch_status_label.show()
        table = self._batch_table
        if table is None:
            return
        table.clear()
        table.setTabKeyNavigation(True)
        table.setRowCount(len(values))
        table.setColumnCount(1 + len(self._batch_parameters))
        headers = ["Equipment"] + [
            f"{item.display_name or item.parameter_id}" + (f" ({item.unit})" if item.unit else "")
            for item in self._batch_parameters
        ]
        table.setHorizontalHeaderLabels(headers)
        for row, target in enumerate(values):
            display_name = target.labels[0] if target.labels else target.object_id
            identity = QTableWidgetItem(f"{display_name} · {target.object_id}")
            identity.setFlags(identity.flags() & ~Qt.ItemFlag.ItemIsEditable)
            table.setItem(row, 0, identity)
            parameters = {item.parameter_id: item for item in target.engineering_parameters}
            for column, common in enumerate(self._batch_parameters, start=1):
                parameter = parameters[common.parameter_id]
                value = parameter.value
                item = QTableWidgetItem("" if value is None else str(value))
                item.setToolTip(
                    f"{common.display_name or common.parameter_id} · {target.object_id}\n"
                    + ("Mixed values are represented per equipment row." if len({
                        repr(self._parameter_value_for(candidate, common.parameter_id)) for candidate in values
                    }) > 1 else "Tab / Shift+Tab traverses editable cells.")
                )
                table.setItem(row, column, item)
        table.resizeColumnsToContents()
        table.show()
        if self._batch_parameters:
            table.setCurrentCell(0, 1)
            table.setFocus()
        if self._batch_apply_button is not None:
            self._batch_apply_button.setEnabled(bool(self._batch_parameters))
            self._batch_apply_button.show()

    @staticmethod
    def _parameter_value_for(target: ProjectionState, parameter_id: str) -> Any:
        parameter = next((item for item in target.engineering_parameters if item.parameter_id == parameter_id), None)
        return None if parameter is None else parameter.value

    @staticmethod
    def _common_batch_parameters(targets: tuple[ProjectionState, ...]) -> tuple[EngineeringParameterState, ...]:
        first = targets[0]
        common: list[EngineeringParameterState] = []
        for parameter in first.engineering_parameters:
            if not parameter.editable or parameter.derived or not parameter.inspectable or parameter.topology_impact:
                continue
            compatible = True
            for target in targets[1:]:
                candidate = next((item for item in target.engineering_parameters if item.parameter_id == parameter.parameter_id), None)
                if (
                    candidate is None or not candidate.editable or candidate.derived or not candidate.inspectable
                    or candidate.topology_impact or candidate.datatype != parameter.datatype
                    or candidate.choices != parameter.choices
                ):
                    compatible = False
                    break
            if compatible:
                common.append(parameter)
        return tuple(common)

    def _apply_batch_changes(self) -> None:
        if self._engineering_editor is None or self._batch_table is None:
            raise RuntimeError("Batch engineering editor is not bound.")
        changes_by_target: list[dict[str, Any]] = []
        batch_targets = self._batch_targets
        if any(not self._inspector_target_scope_is_current(target, report=False) for target in batch_targets):
            if self._batch_status_label is not None:
                self._batch_status_label.setText(
                    "Batch update blocked: one or more targets belong to a stale project activation or SLD document. Reselect the equipment."
                )
            return
        try:
            for row, target in enumerate(batch_targets):
                parameter_states = {item.parameter_id: item for item in target.engineering_parameters}
                changes: dict[str, Any] = {}
                for column, common in enumerate(self._batch_parameters, start=1):
                    cell = self._batch_table.item(row, column)
                    raw = "" if cell is None else cell.text().strip()
                    parameter = parameter_states[common.parameter_id]
                    original = "" if parameter.value is None else str(parameter.value)
                    if raw == original:
                        continue
                    if parameter.datatype.lower() in {"bool", "boolean"}:
                        normalized = raw.lower()
                        if normalized not in {"true", "false"}:
                            raise ValueError(f"{target.object_id}: {common.parameter_id} must be true or false.")
                        value = normalized == "true"
                    elif raw == "" and parameter.validation.get("nullable") is True:
                        value = None
                    elif parameter.datatype.lower() == "complex":
                        try:
                            value = complex(raw)
                        except (TypeError, ValueError, OverflowError) as exc:
                            raise ValueError(f"{target.object_id}: {common.parameter_id} must be a complex value.") from exc
                    else:
                        value = EngineeringParameterEditor._coerce_typed_value(
                            parameter.datatype, raw, common.parameter_id, parameter.validation
                        )
                    if value != parameter.value:
                        changes[common.parameter_id] = value
                changes_by_target.append(changes)
            if not any(changes_by_target):
                if self._batch_status_label is not None:
                    self._batch_status_label.setText("No engineering changes to commit.")
                return
            changed_equipment_count = sum(bool(changes) for changes in changes_by_target)
            if (
                self._batch_targets is not batch_targets
                or any(not self._inspector_target_scope_is_current(target, report=False) for target in batch_targets)
            ):
                if self._batch_status_label is not None:
                    self._batch_status_label.setText(
                        "Batch update blocked: the selected project/document scope changed before submission."
                    )
                return
            result = self._engineering_editor.submit_batch_per_target(
                batch_targets, tuple(changes_by_target)
            )
        except ApplicationError as exc:
            if self._batch_status_label is not None:
                details = dict(exc.details or {})
                equipment_id = details.get("equipment_id") or details.get("object_id")
                parameter_ids = tuple(details.get("parameter_ids", ()))
                parameter_id = details.get("parameter_id")
                identity = f" for {equipment_id}" if equipment_id else ""
                field = (
                    f" / {parameter_id}"
                    if parameter_id
                    else (
                        " / " + ", ".join(str(value) for value in parameter_ids)
                        if parameter_ids else ""
                    )
                )
                self._batch_status_label.setText(
                    f"Batch update rejected; no changes committed "
                    f"[{exc.code}]{identity}{field}: {exc.message}"
                )
            return
        except (RuntimeError, TypeError, ValueError, KeyError, OverflowError) as exc:
            if self._batch_status_label is not None:
                detail = getattr(exc, "cause", None) or getattr(exc, "__cause__", None) or exc
                self._batch_status_label.setText(
                    f"Batch update rejected; no changes committed: {detail}"
                )
            return
        if not getattr(result, "success", False):
            message = getattr(result, "message", None) or "Batch engineering update was rejected."
            if self._batch_status_label is not None:
                self._batch_status_label.setText(f"Batch update rejected; no changes committed: {message}")
            return
        if self._batch_status_label is not None:
            if changed_equipment_count > 1:
                message = f"Accepted: {changed_equipment_count} equipment updates committed in one atomic batch."
            else:
                message = "Accepted: one equipment update committed."
            self._batch_status_label.setText(message)
        if self._batch_apply_button is not None:
            self._batch_apply_button.setEnabled(False)

    def set_creation_draft(self, draft: CreationDraft | None) -> None:
        if draft is None:
            self._creation_mode = False
            if self.logical_panel.target is None:
                self._render_projection(None)
            return
        self._creation_mode = True
        self.logical_panel.clear_target()
        self._render_creation_draft(draft)


    def clear_target(self) -> None:
        self._batch_targets = ()
        self._batch_parameters = ()
        if self._batch_table is not None:
            self._batch_table.hide()
        if self._batch_status_label is not None:
            self._batch_status_label.hide()
        self._scroll_area.show()
        self._action_footer.show()
        self.logical_panel.clear_target()
        if self._creation_context is not None and self._creation_context.draft is not None:
            self._creation_mode = True
            self._render_creation_draft(self._creation_context.draft)
        else:
            self._creation_mode = False
            self._render_projection(None)


    def _append_project_context(self) -> None:
        """Show read-only Application project/document identity in the Inspector."""
        layout = self._form_layout
        application = self._application
        if layout is None:
            return
        layout.addRow(self._inspector_section_heading("Active Project Context", self))
        lifecycle = getattr(application, "project_lifecycle", None)
        if lifecycle is None:
            layout.addRow(QLabel("Project", self), QLabel("Application context unavailable", self))
            return
        try:
            context = lifecycle.context
            presentation = lifecycle.presentation
            generation = lifecycle.activation_generation
            active = (
                getattr(lifecycle, "state", None) == "ACTIVE"
                and bool(getattr(lifecycle, "has_project", False))
                and context is not None
            )
        except (AttributeError, RuntimeError, TypeError, ValueError):
            active = False
            context = None
            presentation = None
            generation = None
        if not active:
            layout.addRow(QLabel("Project", self), QLabel("No active project", self))
            return
        project_id = getattr(context, "project_id", None)
        project_name = getattr(context, "name", None)
        document_id = getattr(presentation, "document_id", None)
        document_name = getattr(presentation, "name", None)
        layout.addRow(QLabel("Project name", self), QLabel(str(project_name or "Unnamed project"), self))
        layout.addRow(QLabel("Project ID", self), QLabel(str(project_id or "Unavailable"), self))
        layout.addRow(QLabel("Active document", self), QLabel(str(document_name or document_id or "Unavailable"), self))
        layout.addRow(QLabel("Document ID", self), QLabel(str(document_id or "Unavailable"), self))
        layout.addRow(QLabel("Activation generation", self), QLabel(str(generation if generation is not None else "Unavailable"), self))

    def _append_selection_scope(self, target: ProjectionState) -> None:
        """Expose selected projection provenance and its live Application scope match."""
        project_id = getattr(target, "project_id", None)
        generation = getattr(target, "activation_generation", None)
        document_id = getattr(target, "document_id", None)
        complete = (
            isinstance(project_id, str) and bool(project_id.strip())
            and isinstance(generation, int) and not isinstance(generation, bool) and generation >= 1
            and isinstance(document_id, str) and bool(document_id.strip())
        )
        self._form_layout.addRow(self._inspector_section_heading("Selection Scope", self))
        if not complete:
            self._form_layout.addRow(
                QLabel("Scope status", self),
                QLabel("Project/document provenance is not available for this selection.", self),
            )
            return
        selected_scope = (project_id.strip(), generation, document_id.strip())
        is_current = selected_scope == self._active_inspector_scope()
        status = "Current active project/document" if is_current else "Stale or mismatched project/document scope"
        status_label = QLabel(status, self)
        status_label.setWordWrap(True)
        if not is_current:
            status_label.setProperty("role", "validationError")
        self._form_layout.addRow(QLabel("Scope status", self), status_label)
        self._form_layout.addRow(QLabel("Selected project ID", self), QLabel(selected_scope[0], self))
        self._form_layout.addRow(QLabel("Selected document ID", self), QLabel(selected_scope[2], self))
        self._form_layout.addRow(QLabel("Selected activation generation", self), QLabel(str(selected_scope[1]), self))

    def _append_temperature_instrument_evidence(self, target: ProjectionState) -> None:
        """Render existing BTD/OTD/WTD evidence without creating instrumentation."""
        if target.identity_kind != "element":
            return
        selected_scope = (
            getattr(target, "project_id", None),
            getattr(target, "activation_generation", None),
            getattr(target, "document_id", None),
        )
        active_scope = self._active_inspector_scope()
        if active_scope is None or selected_scope != active_scope:
            return
        reader = getattr(self._application, "read_temperature_instrument_details", None)
        if not callable(reader):
            return
        try:
            records = tuple(reader())
        except (RuntimeError, ValueError, TypeError, KeyError) as exc:
            self._form_layout.addRow(
                self._inspector_section_heading("Equipment Instrumentation Evidence", self)
            )
            self._form_layout.addRow(
                QLabel("Evidence status", self),
                QLabel(f"Unavailable ({type(exc).__name__})", self),
            )
            return
        equipment_id = str(target.object_id)
        matched = tuple(
            item for item in records
            if getattr(item, "project_id", None) == active_scope[0]
            and getattr(item, "activation_generation", None) == active_scope[1]
            and (
                getattr(item, "asset_id", None) == equipment_id
                or getattr(item, "sensor_equipment_id", None) == equipment_id
            )
        )
        if not matched:
            return
        self._form_layout.addRow(
            self._inspector_section_heading("Equipment Instrumentation Evidence", self)
        )
        for item in matched:
            self._form_layout.addRow(
                QLabel("Instrument", self),
                QLabel(f"{item.service} · {item.tag}", self),
            )
            self._form_layout.addRow(
                QLabel("Sensor equipment", self),
                QLabel(str(item.sensor_equipment_id), self),
            )
            self._form_layout.addRow(
                QLabel("MeasurementChannel", self),
                QLabel(str(item.measurement_channel_id or "Not assigned"), self),
            )
            self._form_layout.addRow(
                QLabel("Channel commissioning", self),
                QLabel(str(item.channel_commissioning_status), self),
            )
            self._form_layout.addRow(
                QLabel("Physical continuity", self),
                QLabel(str(item.physical_continuity_status), self),
            )
            self._form_layout.addRow(
                QLabel("Evidence join", self),
                QLabel(str(item.join_status), self),
            )
            calibration = item.calibration
            if isinstance(calibration, Mapping):
                calibration_text = (
                    f"Revision {calibration.get('revision', 'Unavailable')} · "
                    f"valid until {calibration.get('valid_until', 'Unavailable')}"
                )
            else:
                calibration_text = "No calibration record projected"
            self._form_layout.addRow(
                QLabel("Calibration", self),
                QLabel(calibration_text, self),
            )
            reconciliation = item.channel_reconciliation
            if isinstance(reconciliation, Mapping):
                self._form_layout.addRow(
                    QLabel("Channel / consumer", self),
                    QLabel(str(reconciliation.get("overall_status", "Unavailable")), self),
                )
            acquisition = item.acquisition
            if isinstance(acquisition, Mapping):
                self._form_layout.addRow(
                    QLabel("Acquisition", self),
                    QLabel(str(acquisition.get("status", "Unavailable")), self),
                )
            diagnostics = (
                tuple(item.channel_commissioning_diagnostics)
                + tuple(item.physical_continuity_diagnostics)
                + tuple(item.projection_diagnostics)
            )
            for diagnostic in diagnostics:
                self._form_layout.addRow(
                    QLabel("Instrumentation diagnostic", self),
                    QLabel(str(diagnostic), self),
                )

    def _render_projection(self, target: ProjectionState | None) -> None:
        self._transformer_configuration_editor.set_target(target)
        self._ct_secondary_channel_editor.set_target(target)
        self._ct_secondary_circuit_panel.set_target(target)
        self._ct_transient_model_editor.set_target(target)
        self._voltage_transformer_secondary_circuit_panel.set_target(target)
        self._branch_conductor_configuration_editor.set_target(target)
        self._branch_endpoint_replacement_panel.set_target(target)
        self._clear_parameter_controls()
        self._append_project_context()
        if target is None:
            self._refresh_sld_recommission_action(None)
            if self._validation_label is not None:
                self._validation_label.setText("Select an element to inspect.")
                self._validation_label.setProperty("role", "validationInfo")
            if self._apply_button is not None:
                if not self._apply_changes_connected:
                    try:
                        self._apply_button.clicked.disconnect(self._place_draft)
                    except (RuntimeError, TypeError):
                        pass
                    self._place_draft_connected = False
                    self._apply_button.clicked.connect(self._apply_changes)
                    self._apply_changes_connected = True
                self._apply_button.setText("Apply / Commit")
                self._apply_button.setProperty("role", "primaryAction")
                self._apply_button.setEnabled(False)
            self._refresh_inspector_tab_order()
            return
        self._parameter_states = {item.parameter_id: item for item in target.engineering_parameters}
        assert self._form_layout is not None
        self._form_layout.addRow(QLabel("Identity", self), QLabel(str(target.object_id), self))
        self._form_layout.addRow(QLabel("Type", self), QLabel(str(target.display_type), self))
        self._append_selection_scope(target)
        self._append_temperature_instrument_evidence(target)
        self._refresh_sld_recommission_action(target)
        selected_sld_node = self._selected_sld_node()
        if selected_sld_node is not None and str(getattr(target, "object_id", "")) == str(selected_sld_node.equipment_id):
            evidence = selected_sld_node.properties.get("identity_recommission")
            if isinstance(evidence, Mapping):
                evidence_text = (
                    f"Incarnation {evidence.get('incarnation_id', '—')} · "
                    f"generation {evidence.get('binding_revision', '—')}"
                )
                self._form_layout.addRow(QLabel("Recommission evidence", self), QLabel(evidence_text, self))
        if target.identity_kind in {"terminal_block", "terminal_point", "equipment_terminal"}:
            status_text = "Read-only canonical inventory"
        else:
            status_text = "Draft" if target.identity_kind == "draft" else str(target.status or "Unknown")
        self._form_layout.addRow(QLabel("Status", self), QLabel(status_text, self))

        if target.identity_kind == "element" and str(target.display_type).strip().upper() in {"RTD", "THERMOCOUPLE"}:
            health_reader = getattr(self._application, "read_temperature_sensor_route_health", None)
            if callable(health_reader):
                try:
                    health_records = tuple(
                        item for item in health_reader()
                        if item.equipment_id == str(target.object_id)
                    )
                except (RuntimeError, ValueError, TypeError) as exc:
                    health_records = ()
                    self._form_layout.addRow(
                        QLabel("Sensor route health", self),
                        QLabel(f"Unavailable: {exc}", self),
                    )
                for item in health_records:
                    summary = item.status.replace("_", " ").title()
                    if item.route_ids:
                        summary += " · Routes: " + ", ".join(item.route_ids)
                    self._form_layout.addRow(
                        QLabel(f"Route · {item.terminal_role}", self),
                        QLabel(summary, self),
                    )
                    for diagnostic in item.diagnostics:
                        self._form_layout.addRow(
                            QLabel("Diagnostic", self),
                            QLabel(diagnostic, self),
                        )

        if target.identity_kind == "element" and str(target.display_type).strip().upper() in {"RTD", "THERMOCOUPLE"}:
            reconciliation_reader = getattr(self._application, "read_temperature_signal_consumer_reconciliation", None)
            if callable(reconciliation_reader):
                try:
                    reconciliations = tuple(
                        item for item in reconciliation_reader()
                        if item.sensor_equipment_id == str(target.object_id)
                    )
                except (RuntimeError, ValueError, TypeError, KeyError) as exc:
                    reconciliations = ()
                    self._form_layout.addRow(
                        QLabel("Measurement / consumer reconciliation", self),
                        QLabel(f"Unavailable: {exc}", self),
                    )
                for item in reconciliations:
                    self._form_layout.addRow(
                        QLabel("Temperature instrument", self),
                        QLabel(item.instrument_tag, self),
                    )
                    self._form_layout.addRow(
                        QLabel("MeasurementChannel", self),
                        QLabel(item.channel_id or "Not assigned", self),
                    )
                    self._form_layout.addRow(
                        QLabel("Channel source", self),
                        QLabel(f"{item.channel_source_status} · {item.actual_source_id or 'No source'}", self),
                    )
                    self._form_layout.addRow(
                        QLabel("Channel signal / unit", self),
                        QLabel(f"{item.signal_type or 'Unknown'} · {item.unit or 'Unit not declared'}", self),
                    )
                    self._form_layout.addRow(
                        QLabel("Live sample", self),
                        QLabel(f"{item.sample_validity or 'No sample'} · {'Available' if item.sample_available else 'Unavailable'}", self),
                    )
                    self._form_layout.addRow(
                        QLabel("Consumer reconciliation", self),
                        QLabel(f"{item.consumer_status} · Overall: {item.overall_status}", self),
                    )
                    for consumer in item.consumers:
                        self._form_layout.addRow(
                            QLabel(f"{consumer.endpoint_kind.replace('_', ' ').title()} · {consumer.port}", self),
                            QLabel(f"{consumer.owner_id}/{consumer.endpoint_id}: {consumer.status}", self),
                        )
                        for diagnostic in consumer.diagnostics:
                            self._form_layout.addRow(
                                QLabel("Consumer diagnostic", self),
                                QLabel(diagnostic, self),
                            )
                    for diagnostic in item.diagnostics:
                        self._form_layout.addRow(
                            QLabel("Reconciliation diagnostic", self),
                            QLabel(diagnostic, self),
                        )

        if target.identity_kind == "terminal_block":
            terminal_details = (
                ("Tag", target.attributes.get("tag")),
                ("Panel", target.attributes.get("panel_id")),
                ("Location", target.attributes.get("location")),
                ("Declared terminals", target.attributes.get("terminal_count")),
                ("Terminal point IDs", target.attributes.get("terminal_point_ids")),
            )
        elif target.identity_kind == "terminal_point":
            terminal_details = (
                ("Terminal block", target.attributes.get("terminal_block_id")),
                ("Terminal number", target.attributes.get("terminal_number")),
                ("System designation", target.attributes.get("designation")),
                ("Manufacturer designation", target.attributes.get("manufacturer_designation")),
                ("Function", target.attributes.get("function")),
                ("Side", target.attributes.get("side")),
            )
        elif target.identity_kind == "equipment_terminal":
            terminal_details = (
                ("Equipment", target.attributes.get("equipment_name")),
                ("Equipment type", target.attributes.get("equipment_type")),
                ("Terminal role", target.attributes.get("terminal_role")),
                ("Canonical terminal ID", target.attributes.get("terminal_id")),
                ("Phase", target.attributes.get("phase")),
                ("Phase ID", target.attributes.get("phase_id")),
                ("Conductor", target.attributes.get("conductor")),
                ("Conductor ID", target.attributes.get("conductor_id")),
                ("Connectivity reference status", target.attributes.get("connectivity_reference_status")),
                ("Canonical endpoint ID", target.attributes.get("endpoint_id")),
                ("Inventory endpoint ID", target.attributes.get("inventory_endpoint_id")),
                ("Connectivity endpoint IDs", target.attributes.get("connectivity_endpoint_ids")),
            )
        elif target.identity_kind == "draft_terminal":
            terminal_details = (
                ("Draft ID", target.attributes.get("draft_id")),
                ("Equipment type", target.attributes.get("equipment_type")),
                ("Terminal role", target.attributes.get("terminal_role")),
                ("Draft terminal reference", target.attributes.get("draft_terminal_reference")),
                ("Draft connection count", target.attributes.get("connection_count")),
            )
        elif target.identity_kind == "draft_bus_attachment":
            terminal_details = (
                ("Draft Bus ID", target.attributes.get("draft_id")),
                ("Equipment type", target.attributes.get("equipment_type")),
                ("Bus attachment", target.attributes.get("attachment_id")),
            )
        else:
            terminal_details = ()
        if terminal_details:
            self._form_layout.addRow(QLabel("Terminal Details", self), QLabel("", self))
            for label, value in terminal_details:
                if value is None:
                    continue
                if isinstance(value, (tuple, list)):
                    value = ", ".join(str(item) for item in value)
                self._form_layout.addRow(QLabel(label, self), QLabel(str(value), self))
        if target.identity_kind == "draft":
            self._form_layout.addRow(QLabel("Placement", self), QLabel(str(target.placement), self))
            self._form_layout.addRow(QLabel("Terminals", self), QLabel(", ".join(target.terminal_contract), self))
            if target.endpoint_references:
                self._form_layout.addRow(
                    QLabel("Acquired Endpoints", self),
                    QLabel(", ".join(f"{key}: {value}" for key, value in target.endpoint_references.items()), self),
                )
        if target.connectivity_refs:
            self._form_layout.addRow(QLabel("Connections", self), QLabel(", ".join(map(str, target.connectivity_refs)), self))
        if target.identity_kind in {"equipment_terminal", "draft_terminal"}:
            connection_references = tuple(target.attributes.get("connection_references", ()))
            if connection_references:
                self._form_layout.addRow(self._inspector_section_heading("Terminal Connections", self))
                for reference in connection_references:
                    if not isinstance(reference, Mapping):
                        continue
                    connection_id = str(reference.get("connection_id") or "Unidentified connection")
                    connection_kind = str(reference.get("connection_kind") or "Connection")
                    peer_label = str(reference.get("peer_label") or "Unresolved peer endpoint")
                    integrity = str(reference.get("integrity_status") or "unknown")
                    detail = QLabel(
                        f"{connection_kind} · {connection_id} → {peer_label} · {integrity.replace('_', ' ')}",
                        self,
                    )
                    detail.setWordWrap(True)
                    detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                    if integrity not in {"valid", "draft"}:
                        detail.setProperty("role", "validationError")
                    self._form_layout.addRow(QLabel("Connection", self), detail)
                    normalized_kind = connection_kind.strip().upper().replace("-", "_")
                    is_draft_simple_wire = (
                        target.identity_kind == "draft_terminal"
                        and integrity == "draft"
                        and normalized_kind == "SIMPLE_WIRE"
                    )
                    is_committed_simple_wire = (
                        target.identity_kind == "equipment_terminal"
                        and integrity == "valid"
                        and normalized_kind == "SIMPLE_WIRE"
                    )
                    if (
                        (is_draft_simple_wire or is_committed_simple_wire)
                        and connection_id != "Unidentified connection"
                    ):
                        reconnect_button = QPushButton(
                            f"Reconnect {connection_id}…", self
                        )
                        reconnect_button.setToolTip(
                            "Activate Select Tool and arm the canonical Simple Wire reconnect. "
                            "Choose S or T, then snap the replacement electrical terminal; Escape cancels."
                        )
                        reconnect_button.clicked.connect(
                            lambda checked=False, selected_id=connection_id:
                                self._activate_terminal_wire_reconnect(selected_id)
                        )
                        self._form_layout.addRow(QLabel("Wire action", self), reconnect_button)
            connection_diagnostics = tuple(target.attributes.get("connection_diagnostics", ()))
            if connection_diagnostics:
                self._form_layout.addRow(self._inspector_section_heading("Connection Integrity", self))
                connection_summary = QLabel(
                    f"{len(connection_diagnostics)} issue(s) require correction.", self
                )
                connection_summary.setProperty("role", "validationError")
                connection_summary.setWordWrap(True)
                self._form_layout.addRow(connection_summary)
                for diagnostic in connection_diagnostics:
                    detail = QLabel(str(diagnostic), self)
                    detail.setWordWrap(True)
                    detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                    detail.setProperty("role", "validationError")
                    self._form_layout.addRow(QLabel("Integrity issue", self), detail)
        association_sections = (
            ("Measurement Channels", "measurement_channels"),
            ("Protection Functions", "protection_functions"),
            ("Protection Measurement Bindings", "protection_measurement_bindings"),
        )
        for section_label, attribute_key in association_sections:
            records = tuple(target.attributes.get(attribute_key, ()))
            if not records:
                continue
            self._form_layout.addRow(self._inspector_section_heading(section_label, self))
            for record in records:
                if isinstance(record, Mapping):
                    detail = " · ".join(
                        f"{key}: {value}"
                        for key, value in record.items()
                        if value not in (None, "", (), {})
                    )
                else:
                    detail = str(record)
                row = QLabel(detail, self)
                row.setWordWrap(True)
                row.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                self._form_layout.addRow(QLabel("", self), row)
        association_diagnostics = tuple(target.attributes.get("association_diagnostics", ()))
        if association_diagnostics:
            self._form_layout.addRow(self._inspector_section_heading("Association Integrity", self))
            association_summary = QLabel(
                f"{len(association_diagnostics)} issue(s) require correction.", self
            )
            association_summary.setProperty("role", "validationError")
            association_summary.setWordWrap(True)
            self._form_layout.addRow(association_summary)
            for diagnostic in association_diagnostics:
                row = QLabel(str(diagnostic), self)
                row.setWordWrap(True)
                row.setProperty("role", "validationError")
                row.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                self._form_layout.addRow(QLabel("Configuration issue", self), row)
        if target.identity_kind not in {"terminal_block", "terminal_point", "equipment_terminal", "draft_terminal", "draft_bus_attachment"}:
            unavailable_count = sum(not item.inspectable for item in target.engineering_parameters)
            self._form_layout.addRow(QLabel("Engineering Parameters", self), QLabel(
                f"{len(target.engineering_parameters)} catalogue parameter(s); "
                f"{unavailable_count} unavailable in the committed read model. Core validation remains authoritative.",
                self,
            ))
            # Group the existing Application-projected parameter snapshot by
            # its declared coupling group. This is presentation-only: preserve
            # every parameter and its order within the group; Application/Core
            # remain authoritative for validation and atomic edit semantics.
            parameter_groups: dict[str, list[EngineeringParameterState]] = {}
            for parameter in target.engineering_parameters:
                group_key = str(parameter.coupling_group or "general").strip() or "general"
                parameter_groups.setdefault(group_key, []).append(parameter)
            for group_key, parameters in parameter_groups.items():
                group_title = group_key.replace("_", " ").replace(".", " / ").title()
                group_heading = QLabel(group_title, self)
                group_heading.setObjectName("InspectorParameterGroupHeading")
                group_heading.setProperty("role", "sectionTitle")
                self._form_layout.addRow(group_heading)
                for parameter in parameters:
                    control = self._create_parameter_control(parameter)
                    self._parameter_controls[parameter.parameter_id] = control
                    self._form_layout.addRow(self._parameter_label(parameter), control)
        if self._validation_label is not None:
            if target.identity_kind in {"terminal_block", "terminal_point", "equipment_terminal"}:
                self._validation_label.setText(
                    "Canonical terminal inventory · read-only projection. "
                    "Core remains authoritative for terminal identity and connectivity."
                )
            else:
                prefix = "Draft" if target.identity_kind == "draft" else target.display_type
                self._validation_label.setText(
                    f"{prefix} {target.object_id} · "
                    + ("DraftNetwork validation is authoritative until Commit Network." if target.identity_kind == "draft"
                       else "Core validation is authoritative on commit.")
                )
        if self._apply_button is not None:
            if self._place_draft_connected:
                try:
                    self._apply_button.clicked.disconnect(self._place_draft)
                except (RuntimeError, TypeError):
                    pass
                self._place_draft_connected = False
            if not self._apply_changes_connected:
                self._apply_button.clicked.connect(self._apply_changes)
                self._apply_changes_connected = True
            terminal_read_only = target.identity_kind in {"terminal_block", "terminal_point", "equipment_terminal"}
            self._apply_button.setText(
                "Read-only" if terminal_read_only
                else "Apply Draft Changes" if target.identity_kind == "draft"
                else "Apply / Commit"
            )
            self._apply_button.setProperty("role", "primaryAction")
            self._apply_button.setEnabled(
                not terminal_read_only
                and self._has_applicable_parameter_edits(target.engineering_parameters)
            )
        self._refresh_inspector_tab_order()

    @staticmethod
    def _draft_required_connection_errors(draft: Any) -> tuple[dict[str, str], ...]:
        """Return identity-bearing commit blockers from a serialized DraftNetwork snapshot."""
        if not isinstance(draft, dict):
            return ()
        equipment = draft.get("equipment", ())
        connections = draft.get("connections", ())
        errors: list[dict[str, str]] = []
        for item in equipment:
            if not isinstance(item, dict):
                continue
            draft_id = str(item.get("draft_id", "")).strip()
            equipment_type = str(item.get("equipment_type", "")).strip().lower()
            display_name = str(item.get("display_name") or equipment_type or draft_id)
            for role in item.get("required_connection_terminals", ()):
                matches = 0
                for connection in connections:
                    if not isinstance(connection, dict):
                        continue
                    if connection.get("connection_kind", "simple_wire") != "simple_wire":
                        continue
                    for endpoint_name in ("source", "target"):
                        endpoint = connection.get(endpoint_name, {})
                        if (
                            isinstance(endpoint, dict)
                            and endpoint.get("kind") == "terminal"
                            and endpoint.get("scope", "draft") == "draft"
                            and endpoint.get("object_id") == draft_id
                            and str(endpoint.get("equipment_type", "")).strip().lower() == equipment_type
                            and endpoint.get("terminal_role") == role
                        ):
                            matches += 1
                if matches in (0, 1):
                    message = (
                        f"{display_name} — terminal {role!r} is not connected"
                        if matches == 0
                        else ""
                    )
                else:
                    message = f"{display_name} — terminal {role!r} has multiple connections"
                if message:
                    errors.append({
                        "message": message,
                        "object_id": draft_id,
                        "domain": "terminal",
                        "terminal_role": str(role),
                    })
        return tuple(errors)

    def _show_commit_diagnostics(self, diagnostics: Any) -> None:
        widget = getattr(self, "_commit_diagnostics", None)
        if widget is None:
            return
        widget.clear()
        for diagnostic in diagnostics or ():
            if isinstance(diagnostic, dict):
                message = str(diagnostic.get("message", "")).strip()
                if not message:
                    continue
                diagnostic = DraftValidationDiagnostic(
                    code=str(diagnostic.get("code") or "draft.required_terminal"),
                    message=message,
                    severity=str(diagnostic.get("severity") or "error"),
                    equipment_id=str(diagnostic.get("object_id") or "") or None,
                    endpoint_scope="draft",
                    terminal_role=str(diagnostic.get("terminal_role") or "") or None,
                    target_kind="terminal" if diagnostic.get("domain") == "terminal" else "equipment",
                    corrective_action=str(diagnostic.get("corrective_action") or "") or None,
                )
            if not isinstance(diagnostic, DraftValidationDiagnostic):
                continue
            lines = [f"[{diagnostic.severity.upper()}] {diagnostic.code}", diagnostic.message]
            if diagnostic.corrective_action:
                lines.append(f"Next: {diagnostic.corrective_action}")
            item = QListWidgetItem("\n".join(lines))
            item.setData(Qt.ItemDataRole.UserRole, diagnostic)
            # Retain the previous identity/domain roles for existing panel
            # integrations while the typed diagnostic becomes the source of truth.
            item.setData(33, diagnostic.target_identity)
            item.setData(34, diagnostic.target_domain)
            target = diagnostic.target_identity
            if target is not None:
                item.setToolTip(
                    f"Select and focus {diagnostic.target_domain} target {target!r}.\n"
                    f"Document: {diagnostic.document_id or 'active'}; "
                    f"Draft revision: {diagnostic.draft_revision!r}"
                )
            else:
                item.setToolTip("This diagnostic has no unambiguous presentation target.")
            widget.addItem(item)
        widget.setVisible(widget.count() > 0)

    def _navigate_commit_diagnostic(self, item: Any) -> None:
        if item is None:
            return
        diagnostic = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(diagnostic, DraftValidationDiagnostic):
            return
        application = getattr(self, "_application", None)
        active_presentation = getattr(application, "presentation", None) if application is not None else None
        active_document_id = getattr(active_presentation, "document_id", None)
        if diagnostic.document_id and diagnostic.document_id != active_document_id:
            if self._validation_label is not None:
                self._validation_label.setText(
                    "This diagnostic belongs to a different SLD document. Refresh diagnostics before navigating."
                )
                self._validation_label.setProperty("role", "validationInfo")
            return
        if diagnostic.snapshot_id is not None:
            current_draft = getattr(application, "draft_network", None) if application is not None else None
            if (
                current_draft is None
                or current_draft.snapshot_id != diagnostic.snapshot_id
                or current_draft.revision != diagnostic.draft_revision
                or (
                    diagnostic.project_id is not None
                    and current_draft.project_id != diagnostic.project_id
                )
                or (
                    diagnostic.activation_generation is not None
                    and current_draft.activation_generation != diagnostic.activation_generation
                )
            ):
                if self._validation_label is not None:
                    self._validation_label.setText(
                        "This diagnostic belongs to an older draft revision. Refresh the validation list and retry."
                    )
                    self._validation_label.setProperty("role", "validationInfo")
                return

        identity = diagnostic.target_identity
        domain = diagnostic.target_domain
        if identity is None or domain is None:
            if self._validation_label is not None:
                self._validation_label.setText(
                    diagnostic.corrective_action
                    or "This validation message has no unambiguous SLD object to navigate to."
                )
                self._validation_label.setProperty("role", "validationInfo")
            return
        manager = self._sld_selection_manager
        select = getattr(manager, "select_single", None) if manager is not None else None
        if not callable(select):
            if self._validation_label is not None:
                self._validation_label.setText("SLD selection navigation is not currently bound.")
                self._validation_label.setProperty("role", "validationError")
            return
        selection_identity, selection_domain = identity, domain
        locator = getattr(self, "_diagnostic_locator", None)
        if callable(locator):
            try:
                resolved = locator(identity, domain)
            except (RuntimeError, TypeError, ValueError):
                resolved = False
            if resolved is False or resolved is None:
                if self._validation_label is not None:
                    self._validation_label.setText(
                        "The diagnostic target is not visible or is no longer realized. Check its layer or refresh the canvas."
                    )
                    self._validation_label.setProperty("role", "validationInfo")
                return
            if isinstance(resolved, tuple):
                if len(resolved) != 2 or resolved[0] is None or not isinstance(resolved[1], str) or not resolved[1].strip():
                    return
                selection_identity, selection_domain = resolved
        select(selection_identity, domain=selection_domain)

    def _refresh_commit_network_action(self, *args: Any) -> None:
        del args
        button = self._commit_network_button
        if button is None or self._engineering_editor is None:
            return
        application = self._application
        try:
            draft = application.read_draft_network() if application is not None else None
            read_diagnostics = (
                getattr(application, "read_draft_validation_diagnostics", None)
                if application is not None else None
            )
            diagnostics = (
                read_diagnostics()
                if callable(read_diagnostics)
                else self._draft_required_connection_errors(draft or {})
            )
            current_draft = getattr(application, "draft_network", None) if application is not None else None
        except (RuntimeError, TypeError, ValueError):
            draft = None
            diagnostics = ()
            current_draft = None
        has_draft = bool(draft and (draft.get("equipment") or draft.get("connections")))
        if self._last_commit_diagnostics:
            first = self._last_commit_diagnostics[0]
            active_presentation = getattr(application, "presentation", None)
            active_document_id = getattr(active_presentation, "document_id", None)
            if (
                current_draft is None
                or first.snapshot_id != current_draft.snapshot_id
                or first.draft_revision != current_draft.revision
                or (
                    first.project_id is not None
                    and first.project_id != current_draft.project_id
                )
                or (
                    first.activation_generation is not None
                    and first.activation_generation != current_draft.activation_generation
                )
                or (
                    first.document_id is not None
                    and first.document_id != active_document_id
                )
            ):
                self._last_commit_diagnostics = ()
        combined = list(diagnostics or ())
        known = {
            (item.code, item.message, item.target_identity)
            for item in combined
            if isinstance(item, DraftValidationDiagnostic)
        }
        for item in self._last_commit_diagnostics:
            key = (item.code, item.message, item.target_identity)
            if key not in known:
                combined.append(item)
                known.add(key)
        blocking = tuple(
            item for item in combined
            if (
                isinstance(item, DraftValidationDiagnostic) and item.severity == "error"
            ) or (
                isinstance(item, dict) and str(item.get("severity", "error")).lower() == "error"
            )
        )
        button.setEnabled(has_draft and not blocking)
        self._show_commit_diagnostics(combined)
        if blocking and self._validation_label is not None:
            self._validation_label.setText(
                f"Resolve {len(blocking)} draft validation issue(s) before committing. "
                "Select a diagnostic to focus its equipment, terminal or connection."
            )
            self._validation_label.setProperty("role", "validationError")

    def _active_async_commit_scope(self) -> tuple[str, int, str] | None:
        """Return the active project activation and SLD document for UI completion fencing."""
        application = self._application
        if application is None:
            return None
        try:
            lifecycle = application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            document_id = getattr(application.presentation, "document_id", None)
            project_id = getattr(context, "project_id", None)
            if (
                lifecycle.state != "ACTIVE"
                or not lifecycle.has_project
                or not isinstance(project_id, str)
                or not project_id.strip()
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 1
                or not isinstance(document_id, str)
                or not document_id.strip()
            ):
                return None
            return project_id.strip(), generation, document_id.strip()
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def _commit_network(self) -> None:
        controller = self._creation_controller
        commit = getattr(controller, "commit_network_async", None) if controller is not None else None
        if not callable(commit):
            if self._validation_label is not None:
                self._validation_label.setText("Non-blocking Commit Network action is not bound.")
                self._validation_label.setProperty("role", "validationError")
            return
        scope = self._active_async_commit_scope()
        if scope is None:
            if self._validation_label is not None:
                self._validation_label.setText("Cannot commit DraftNetwork without an active project and SLD document.")
                self._validation_label.setProperty("role", "validationError")
            return
        dispatcher = self._async_commit_dispatcher
        if dispatcher is None or not bool(getattr(dispatcher, "accepting", False)):
            if self._validation_label is not None:
                self._validation_label.setText(
                    "Async commit completion is unavailable; no commit was started."
                )
                self._validation_label.setProperty("role", "validationError")
            return
        try:
            future = commit()
        except (RuntimeError, TypeError, ValueError) as exc:
            diagnostics = getattr(exc, "diagnostics", ())
            if diagnostics:
                self._last_commit_diagnostics = tuple(diagnostics)
                self._show_commit_diagnostics(self._last_commit_diagnostics)
            if self._validation_label is not None:
                self._validation_label.setText(str(exc))
                self._validation_label.setProperty("role", "validationError")
            self._refresh_commit_network_action()
            return
        if self._commit_network_button is not None:
            self._commit_network_button.setEnabled(False)
            self._commit_network_button.setText("Committing Network…")
        if self._validation_label is not None:
            self._validation_label.setText("Validating and committing network in the background…")
            self._validation_label.setProperty("role", "validationInfo")
        try:
            dispatcher.register(
                future=future,
                application=self._application,
                scope=scope,
                presenter=self._present_async_commit_completion,
                controller=controller,
            )
        except BaseException as registration_error:
            # Registration failure is exceptional, but the worker may already
            # have started. Reconcile it synchronously on this UI thread rather
            # than releasing the single-flight guard while Core work continues.
            try:
                result = future.result()
            except BaseException as worker_error:
                self._abort_async_commit()
                self._present_async_commit_completion(
                    future, None, worker_error, scope, self._application
                )
            else:
                try:
                    self._application.complete_async_commit(result)
                except BaseException as finalization_error:
                    self._abort_async_commit()
                    self._present_async_commit_completion(
                        future, result, finalization_error, scope, self._application
                    )
                else:
                    state_changed = getattr(controller, "state_changed", None)
                    emit = getattr(state_changed, "emit", None)
                    if callable(emit):
                        emit()
                    self._present_async_commit_completion(
                        future, result, None, scope, self._application
                    )
            if self._validation_label is not None and registration_error:
                self._validation_label.setProperty("completionRegistrationFallback", True)

    def _present_async_commit_completion(
        self,
        future: Any,
        result: Any,
        error: BaseException | None,
        submitted_scope: tuple[str, int, str],
        submitted_application: Any,
    ) -> None:
        """Render a result already finalized by the composition-owned dispatcher."""
        if (
            submitted_application is not self._application
            or self._active_async_commit_scope() != submitted_scope
        ):
            if self._commit_network_button is not None:
                self._commit_network_button.setText("Commit Network")
            self._refresh_commit_network_action()
            return
        try:
            if error is not None:
                if isinstance(error, ExecutionError):
                    cause = error.cause or error.__cause__
                    reason = str(cause).strip() if cause is not None else ""
                    normalized_reason = reason.lower()
                    diagnostics = getattr(cause, "diagnostics", ())
                    expected_validation = (
                        isinstance(cause, DraftNetworkValidationError)
                        or (
                            error.code == "COMMAND_EXECUTION_FAILED"
                            and isinstance(cause, ValueError)
                            and (
                                "draft validation failed:" in normalized_reason
                                or (
                                    "empty" in normalized_reason
                                    and ("draft" in normalized_reason or "network" in normalized_reason)
                                )
                            )
                        )
                    )
                    if diagnostics:
                        self._last_commit_diagnostics = tuple(diagnostics)
                        self._show_commit_diagnostics(self._last_commit_diagnostics)
                    message = (
                        reason or "Draft network is not ready to commit. Complete the required connections first."
                    ) if expected_validation else str(error)
                    if not expected_validation:
                        logging.getLogger(__name__).error(
                            "Unexpected DraftNetwork commit execution failure",
                            exc_info=(type(error), error, error.__traceback__),
                        )
                else:
                    diagnostics = getattr(error, "diagnostics", ())
                    if diagnostics:
                        self._last_commit_diagnostics = tuple(diagnostics)
                        self._show_commit_diagnostics(self._last_commit_diagnostics)
                    logging.getLogger(__name__).error(
                        "DraftNetwork background commit finalization failed",
                        exc_info=(type(error), error, error.__traceback__),
                    )
                    message = str(error)
                if self._validation_label is not None:
                    self._validation_label.setText(message)
                    self._validation_label.setProperty("role", "validationError")
            elif result is None:
                if self._validation_label is not None:
                    self._validation_label.setText("Network commit completed without a result.")
                    self._validation_label.setProperty("role", "validationError")
            else:
                self._last_commit_diagnostics = ()
                if not bool(getattr(result, "success", False)):
                    diagnostics = getattr(result, "diagnostics", ())
                    if diagnostics:
                        self._last_commit_diagnostics = tuple(diagnostics)
                        self._show_commit_diagnostics(self._last_commit_diagnostics)
                    if self._validation_label is not None:
                        message = str(getattr(result, "message", "") or "").strip()
                        self._validation_label.setText(
                            message or "Network commit failed. Review the diagnostics and correct the draft."
                        )
                        self._validation_label.setProperty("role", "validationError")
                elif self._validation_label is not None:
                    self._validation_label.setText(
                        getattr(result, "message", "Network commit completed.")
                    )
                    self._validation_label.setProperty("role", "validationSuccess")
        finally:
            if self._commit_network_button is not None:
                self._commit_network_button.setText("Commit Network")
            self._refresh_commit_network_action()

    def _abort_async_commit(self) -> None:
        controller = self._creation_controller
        abort = getattr(controller, "abort_network_commit", None) if controller is not None else None
        if callable(abort):
            try:
                abort()
            except Exception:
                logging.getLogger(__name__).exception("Failed to release asynchronous commit state")

    def _render_creation_draft(self, draft: CreationDraft) -> None:
        self._transformer_configuration_editor.set_target(None)
        self._ct_secondary_channel_editor.set_target(None)
        self._ct_secondary_circuit_panel.set_target(None)
        self._ct_transient_model_editor.set_target(None)
        self._voltage_transformer_secondary_circuit_panel.set_target(None)
        self._clear_parameter_controls()
        assert self._form_layout is not None
        for definition in draft.parameter_schema:
            control = self._create_creation_control(definition, draft.values.get(definition.parameter_id))
            self._parameter_controls[definition.parameter_id] = control
            self._form_layout.addRow(
                QLabel(
                    (f"{definition.display_name} *" if definition.required_before_create else definition.display_name) + (f" ({definition.unit})" if definition.unit else ""),
                    self,
                ),
                control,
            )
        errors = draft.validation_state.get("configuration", ())
        if self._validation_label is not None:
            self._validation_label.setText(
                f"Creating {draft.equipment_type}: " +
                ("Configuration complete." if draft.configuration_complete else "; ".join(errors))
            )
            self._validation_label.setProperty(
                "role",
                "validationSuccess" if draft.configuration_complete else "validationError",
            )
            try:
                self._validation_label.style().unpolish(self._validation_label)
                self._validation_label.style().polish(self._validation_label)
            except Exception:
                pass
        if self._apply_button is not None:
            self._apply_button.setText("Place Draft Equipment")
            self._apply_button.setProperty("role", "draftPlacementAction")
            # DraftNetwork accepts valid position-first authoring state.
            # Engineering completeness is validated at the explicit Commit
            # Network boundary, not as a prerequisite for draft placement.
            self._apply_button.setEnabled(draft.placement_position is not None)
            if self._apply_changes_connected:
                try:
                    self._apply_button.clicked.disconnect(self._apply_changes)
                except (RuntimeError, TypeError):
                    pass
                self._apply_changes_connected = False
            if not self._place_draft_connected:
                self._apply_button.clicked.connect(self._place_draft)
                self._place_draft_connected = True
        self._refresh_inspector_tab_order()

    def _place_draft(self) -> None:
        if not self._creation_mode or self._creation_context is None:
            return
        controller = self._creation_controller
        commit = getattr(controller, "place_creation_draft", None) if controller is not None else None
        if not callable(commit):
            if self._validation_label is not None:
                self._validation_label.setText("Draft placement runtime is not bound.")
            return
        try:
            committed = bool(commit())
        except (RuntimeError, TypeError, ValueError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(str(exc))
            return
        if committed:
            self._creation_mode = False
            if self._apply_button is not None:
                if self._place_draft_connected:
                    try:
                        self._apply_button.clicked.disconnect(self._place_draft)
                    except (RuntimeError, TypeError):
                        pass
                    self._place_draft_connected = False
                if not self._apply_changes_connected:
                    self._apply_button.clicked.connect(self._apply_changes)
                    self._apply_changes_connected = True
                self._apply_button.setEnabled(False)
                self._apply_button.setText("Apply Draft Changes")
            target = self.logical_panel.target
            if target is not None:
                self._render_projection(target)

    def _create_creation_control(self, definition: Any, value: Any) -> QWidget:
        datatype = str(definition.datatype).strip().lower()
        if definition.derived or not definition.editable:
            return QLabel(self._display_value(value), self)
        if datatype in {"float", "number"}:
            control = QDoubleSpinBox(self)
            control.setDecimals(6)
            control.setRange(
                float(definition.minimum if definition.minimum is not None else -1.0e15),
                float(definition.maximum if definition.maximum is not None else 1.0e15),
            )
            if value is not None:
                control.setValue(float(value))
            control.valueChanged.connect(lambda new_value, pid=definition.parameter_id: self._update_creation_value(pid, float(new_value)))
            control.setAccessibleName(str(definition.display_name or definition.parameter_id))
            control.setAccessibleDescription(f"Creation parameter {definition.parameter_id}; data type {datatype}; units {getattr(definition, 'unit', None) or 'unspecified'}.")
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        if datatype in {"bool", "boolean"}:
            control = QCheckBox(self)
            control.setChecked(bool(value))
            control.toggled.connect(lambda new_value, pid=definition.parameter_id: self._update_creation_value(pid, bool(new_value)))
            control.setAccessibleName(str(definition.display_name or definition.parameter_id))
            control.setAccessibleDescription(f"Boolean creation parameter {definition.parameter_id}.")
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        if datatype == "enum":
            control = QComboBox(self)
            choices = tuple(str(choice) for choice in definition.choices)
            control.addItems(choices)
            if value is not None and str(value) in choices:
                control.setCurrentText(str(value))
            control.currentTextChanged.connect(lambda new_value, pid=definition.parameter_id: self._update_creation_value(pid, str(new_value)))
            control.setAccessibleName(str(definition.display_name or definition.parameter_id))
            control.setAccessibleDescription(f"Select an allowed value for creation parameter {definition.parameter_id}.")
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        control = QLineEdit(self)
        control.setText("" if value is None else str(value))
        control.textChanged.connect(lambda new_value, pid=definition.parameter_id: self._update_creation_value(pid, new_value))
        control.setAccessibleName(str(definition.display_name or definition.parameter_id))
        control.setAccessibleDescription(f"Creation parameter {definition.parameter_id}; data type {datatype}; { 'required' if definition.required_before_create else 'optional' }.")
        control.setFocusPolicy(Qt.StrongFocus)
        return control

    def _update_creation_value(self, parameter_id: str, value: Any) -> None:
        if not self._creation_mode or self._creation_context is None:
            return
        try:
            draft = self._creation_context.update(parameter_id, value)
        except (TypeError, ValueError, KeyError):
            return
        errors = draft.validation_state.get("configuration", ())
        if self._validation_label is not None:
            self._validation_label.setText(
                f"Creating {draft.equipment_type}: " +
                ("Configuration complete." if draft.configuration_complete else "; ".join(errors))
            )

    def _on_tool_changed(self, current_tool_id: Any, previous_tool_id: Any) -> None:
        del current_tool_id, previous_tool_id
        if self._creation_context is None:
            return
        draft = self._creation_context.draft
        if draft is None:
            self._creation_mode = False
            if self.logical_panel.target is None:
                self._render_projection(None)
        else:
            self.set_creation_draft(draft)

    def _clear_parameter_controls(self) -> None:
        self._parameter_controls.clear()
        self._parameter_states.clear()
        if self._form_layout is None:
            return
        while self._form_layout.count():
            item = self._form_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _create_parameter_control(self, parameter: EngineeringParameterState) -> QWidget:
        value = parameter.value
        tooltip = self._parameter_tooltip(parameter)
        if not parameter.inspectable:
            control = QLabel("Not available in the Application read model", self)
            control.setToolTip("This canonical creation parameter is not exposed by the committed equipment read model.")
            return control
        if parameter.derived or not parameter.editable:
            control = QLabel(self._display_value(value), self)
            control.setToolTip(tooltip)
            control.setAccessibleName(str(parameter.display_name or parameter.parameter_id))
            control.setAccessibleDescription(tooltip)
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        datatype = str(parameter.datatype).strip().lower()
        if datatype in {"float", "number", "int", "integer"}:
            # An unset numeric value remains visibly unset; the validator
            # constrains edits without coercing an empty value to zero.
            control = QLineEdit(self)
            control.setText("" if value is None else str(value))
            if datatype in {"int", "integer"}:
                validator = QIntValidator(
                    int(parameter.minimum if parameter.minimum is not None else -2147483647),
                    int(parameter.maximum if parameter.maximum is not None else 2147483647),
                    control,
                )
            else:
                validator = QDoubleValidator(control)
                validator.setBottom(float(parameter.minimum if parameter.minimum is not None else -1.0e15))
                validator.setTop(float(parameter.maximum if parameter.maximum is not None else 1.0e15))
            control.setValidator(validator)
            control.setToolTip(tooltip)
            control.setAccessibleName(str(parameter.display_name or parameter.parameter_id))
            control.setAccessibleDescription(tooltip)
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        if datatype in {"bool", "boolean"}:
            control = QCheckBox(self)
            control.setChecked(bool(value))
            control.setToolTip(tooltip)
            control.setAccessibleName(str(parameter.display_name or parameter.parameter_id))
            control.setAccessibleDescription(tooltip)
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        if datatype == "enum":
            control = QComboBox(self)
            choices = tuple(str(choice) for choice in parameter.choices)
            control.addItems(choices)
            if value is not None and str(value) in choices:
                control.setCurrentText(str(value))
            else:
                control.setCurrentIndex(-1)
            control.setToolTip(tooltip)
            control.setAccessibleName(str(parameter.display_name or parameter.parameter_id))
            control.setAccessibleDescription(tooltip)
            control.setFocusPolicy(Qt.StrongFocus)
            return control
        control = QLineEdit(self)
        control.setText("" if value is None else str(value))
        control.setToolTip(tooltip)
        control.setAccessibleName(str(parameter.display_name or parameter.parameter_id))
        control.setAccessibleDescription(tooltip)
        control.setFocusPolicy(Qt.StrongFocus)
        return control

    @staticmethod
    def _has_applicable_parameter_edits(parameters: Any) -> bool:
        """Return whether at least one parameter can be edited from this read model."""
        return any(
            item.editable and item.inspectable and not item.derived
            for item in parameters
        )

    def _parameter_label(self, parameter: EngineeringParameterState) -> QLabel:
        suffix: list[str] = []
        if parameter.unit:
            suffix.append(str(parameter.unit))
        if parameter.required_before_create:
            suffix.append("required")
        if parameter.derived:
            suffix.append("derived / read-only")
        elif not parameter.editable:
            suffix.append("read-only")
        text = str(parameter.display_name or parameter.parameter_id)
        if suffix:
            text += " (" + ", ".join(suffix) + ")"
        return QLabel(text, self)

    @classmethod
    def _parameter_tooltip(cls, parameter: EngineeringParameterState) -> str:
        details = [cls._validation_text(parameter)]
        if parameter.minimum is not None or parameter.maximum is not None:
            lower = "-∞" if parameter.minimum is None else str(parameter.minimum)
            upper = "∞" if parameter.maximum is None else str(parameter.maximum)
            details.append(f"Allowed range: {lower} to {upper}.")
        if parameter.default_value is not None:
            details.append(f"Catalogue default: {cls._display_value(parameter.default_value)}.")
        if parameter.required_before_create:
            details.append("Required by the canonical creation contract.")
        return " ".join(details)

    @staticmethod
    def _display_value(value: Any) -> str:
        if isinstance(value, bool):
            return "True" if value else "False"
        return "" if value is None else str(value)

    @staticmethod
    def _validation_text(parameter: EngineeringParameterState) -> str:
        if parameter.validation.get("authoritative") == "Core":
            return "Core validation is authoritative."
        return "Presentation metadata only; Core remains authoritative."

    @staticmethod
    def _current_value(parameter: EngineeringParameterState, control: QWidget) -> Any:
        datatype = str(parameter.datatype).strip().lower()
        if datatype in {"float", "number"}:
            if isinstance(control, QLineEdit):
                text = control.text().strip()
                return None if not text else float(text)
            return float(control.value())  # type: ignore[attr-defined]
        if datatype in {"int", "integer"}:
            text = control.text().strip()  # type: ignore[attr-defined]
            return None if not text else int(text)
        if datatype in {"bool", "boolean"}:
            return bool(control.isChecked())  # type: ignore[attr-defined]
        if datatype == "enum":
            return None if control.currentIndex() < 0 else str(control.currentText())  # type: ignore[attr-defined]
        return str(control.text())  # type: ignore[attr-defined]

    def _apply_changes(self) -> None:
        if self._batch_targets:
            self._apply_batch_changes()
            return
        if self._engineering_editor is None:
            raise RuntimeError("Properties configuration runtime is not bound.")
        target = self.logical_panel.target
        if target is None:
            raise RuntimeError("No projected element is selected.")
        if not self._inspector_target_scope_is_current(target):
            return
        changes: dict[str, Any] = {}
        try:
            for parameter_id, parameter in self._parameter_states.items():
                if parameter.derived or not parameter.editable or not parameter.inspectable:
                    continue
                value = self._current_value(parameter, self._parameter_controls[parameter_id])
                if value != parameter.value:
                    changes[parameter_id] = value
        except (TypeError, ValueError, OverflowError) as exc:
            if self._validation_label is not None:
                self._validation_label.setText(f"Invalid engineering value: {exc}")
            return
        if not changes:
            if self._validation_label is not None:
                self._validation_label.setText("No engineering changes to commit.")
            return
        try:
            if (
                self.logical_panel.target is not target
                or not self._inspector_target_scope_is_current(target)
            ):
                return
            intent = self._engineering_editor.intent_from_projection(target, changes)
            if (
                self.logical_panel.target is not target
                or not self._inspector_target_scope_is_current(target)
            ):
                return
            result = self._engineering_editor.submit(intent)
        except ApplicationError as exc:
            # Projection rendering resets transient feedback, so render first
            # and then restore the authoritative diagnostic and safe retry input.
            self._render_projection(self.logical_panel.target)
            self._present_application_error(exc, submitted_target=target)
            self._restore_rejected_parameter_values(target, changes)
            return
        except (RuntimeError, TypeError, ValueError) as exc:
            self._render_projection(self.logical_panel.target)
            if self._validation_label is not None:
                self._validation_label.setText(f"Engineering update rejected: {exc}")
                self._validation_label.setProperty("role", "validationError")
            self._restore_rejected_parameter_values(target, changes)
            return

        if not getattr(result, "success", False):
            message = getattr(result, "message", None) or "Engineering update was rejected."
            # Failed commands must not be presented as successful mutations.
            self._render_projection(self.logical_panel.target)
            if self._validation_label is not None:
                self._validation_label.setText(f"Engineering update rejected: {message}")
                self._validation_label.setProperty("role", "validationError")
            self._restore_rejected_parameter_values(target, changes)
            return

        self._complete_apply_success(target)

    def _restore_rejected_parameter_values(
        self, submitted_target: Any, attempted_values: Mapping[str, Any]
    ) -> None:
        """Keep rejected edits visible only on the same still-selected target.

        The committed projection remains authoritative; these values are an
        explicitly uncommitted retry buffer in the Inspector, not model state.
        """
        if self.logical_panel.target is not submitted_target:
            return
        for parameter_id, value in attempted_values.items():
            parameter = self._parameter_states.get(parameter_id)
            control = self._parameter_controls.get(parameter_id)
            if (
                parameter is None or control is None
                or not parameter.editable or parameter.derived or not parameter.inspectable
            ):
                continue
            if isinstance(control, QLineEdit):
                control.setText("" if value is None else str(value))
            elif isinstance(control, QCheckBox):
                control.setChecked(bool(value))
            elif isinstance(control, QComboBox):
                index = control.findText(str(value)) if value is not None else -1
                control.setCurrentIndex(index)

    def _present_application_error(
        self, error: ApplicationError, *, submitted_target: Any | None = None
    ) -> None:
        """Show a stable Application diagnostic and associate explicit field identity."""
        code = str(error.code).strip()
        category = str(error.category).strip()
        message = str(error.message).strip()
        if self._validation_label is not None:
            self._validation_label.setText(
                f"Engineering update rejected [{code}] ({category}): {message}"
            )
            self._validation_label.setProperty("role", "validationError")
        self._associate_application_error_field(error, submitted_target=submitted_target, message=message)

    def _associate_application_error_field(
        self, error: ApplicationError, *, submitted_target: Any | None, message: str
    ) -> bool:
        """Highlight a field only when structured identity matches the live Inspector.

        Details may identify equipment via equipment_id/object_id and a field via
        parameter_id. Never parse message text or infer a selection target.
        """
        details = error.details
        if not isinstance(details, Mapping) or submitted_target is None:
            return False
        if self.logical_panel.target is not submitted_target:
            return False
        equipment_id = details.get("equipment_id") or details.get("object_id")
        parameter_id = details.get("parameter_id")
        if not isinstance(parameter_id, str) or not parameter_id.strip():
            return False
        if equipment_id is not None and str(equipment_id) != str(submitted_target.object_id):
            return False
        parameter = self._parameter_states.get(parameter_id)
        control = self._parameter_controls.get(parameter_id)
        if parameter is None or control is None or not parameter.inspectable or parameter.derived or not parameter.editable:
            return False
        control.setProperty("role", "validationError")
        control.setToolTip(f"{self._parameter_tooltip(parameter)} {message}")
        control.setFocus()
        return True

    def _complete_apply_success(self, submitted_target: Any) -> None:
        """Finalize Apply only while the Inspector still displays its submitted target.

        Application command execution may synchronously publish an event that
        replaces the Inspector projection. In that case the newly rendered
        target owns its controls and status; the completed command must not
        disable or overwrite that newer selection.
        """
        if self.logical_panel.target is not submitted_target:
            return
        if self._apply_button is not None:
            self._apply_button.setEnabled(False)
        if self._validation_label is not None:
            self._validation_label.setText("Engineering update accepted.")


PROJECT_PANEL = PanelSpec(panel_id="project", title="Project Explorer", metadata={"minimum_width": 230})
EQUIPMENT_PANEL = PanelSpec(panel_id="equipment", title="Equipment Browser", metadata={"minimum_width": 230})
PROPERTIES_PANEL = PanelSpec(panel_id="properties", title="Properties", metadata={"minimum_width": 300})
ELEMENT_LIST_PANEL = PanelSpec(panel_id="element_list", title="Element List", metadata={"minimum_height": 180})
MESSAGES_PANEL = PanelSpec(panel_id="messages", title="Messages / Events", metadata={"minimum_height": 150})
STUDY_CASES_PANEL = PanelSpec(panel_id="study_cases", title="Study Cases", metadata={"minimum_height": 150})

DEFAULT_PANEL_SPECS: tuple[PanelSpec, ...] = (
    PROJECT_PANEL,
    EQUIPMENT_PANEL,
    PROPERTIES_PANEL,
    ELEMENT_LIST_PANEL,
    MESSAGES_PANEL,
    STUDY_CASES_PANEL,
)

_PANEL_WIDGET_FACTORIES: dict[str, Callable[[QWidget | None], QWidget]] = {
    "project": ProjectPanelWidget,
    "equipment": EquipmentPanelWidget,
    "properties": PropertiesPanelWidget,
    "element_list": ElementListPanelWidget,
    "messages": MessagesPanelWidget,
    "study_cases": StudyCasesPanelWidget,
}


def create_panel_widget(panel_id: str, parent: QWidget | None = None) -> QWidget:
    factory = _PANEL_WIDGET_FACTORIES.get(panel_id)
    if factory is None:
        raise KeyError(f"Unknown default panel ID: {panel_id!r}")
    return factory(parent)


def panel_spec_with_widget(spec: PanelSpec) -> PanelSpec:
    return PanelSpec(
        panel_id=spec.panel_id,
        title=spec.title,
        widget=create_panel_widget(spec.panel_id),
        closable=spec.closable,
        movable=spec.movable,
        floatable=spec.floatable,
        metadata=dict(spec.metadata),
    )


def default_panel_specs() -> tuple[PanelSpec, ...]:
    return DEFAULT_PANEL_SPECS


def default_panel_ids() -> tuple[str, ...]:
    return tuple(spec.panel_id for spec in DEFAULT_PANEL_SPECS)


def compose_default_panel_specs() -> tuple[PanelSpec, ...]:
    return tuple(panel_spec_with_widget(spec) for spec in DEFAULT_PANEL_SPECS)


def validate_default_panel_ids() -> tuple[str, ...]:
    ids = default_panel_ids()
    if len(ids) != 6 or len(set(ids)) != 6:
        raise RuntimeError("Default panel IDs must be unique and complete.")
    return ids


__all__ = [
    "ProjectPanelWidget",
    "EquipmentPanelWidget",
    "PropertiesPanelWidget",
    "TransformerConfigurationEditor",
    "CTSecondaryChannelEditor",
    "CTTransientModelEditor",
    "VoltageTransformerSecondaryCircuitPanel",
    "SamplingFilterProfileEditor",
    "ElementListPanelWidget",
    "MessagesPanelWidget",
    "StudyCasesPanelWidget",
    "PROJECT_PANEL",
    "EQUIPMENT_PANEL",
    "PROPERTIES_PANEL",
    "ELEMENT_LIST_PANEL",
    "MESSAGES_PANEL",
    "STUDY_CASES_PANEL",
    "DEFAULT_PANEL_SPECS",
    "create_panel_widget",
    "panel_spec_with_widget",
    "default_panel_specs",
    "default_panel_ids",
    "compose_default_panel_specs",
    "validate_default_panel_ids",
]
