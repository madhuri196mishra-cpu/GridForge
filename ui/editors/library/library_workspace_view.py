"""Project-aware Equipment and Model Library workspace projection.

The registry remains the sole authority for type definitions. Project instances
are read from Application read models; this widget never mutates Core or edits
shared catalogue definitions in place.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ui.core.qt import (
    QLabel,
    QLineEdit,
    QListWidget,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    Qt,
    Signal,
)
from core.application.events import (
    ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged, NetworkCommitted,
    ProjectClosed, ProjectLoaded,
)


class LibraryWorkspaceView(QWidget):
    """Search canonical equipment/model definitions and inspect project instances."""

    _refresh_requested = Signal(object)

    def __init__(
        self,
        *,
        application: Any,
        equipment_registry: Any,
        tool_manager: Any,
        project_selection_handler: Any | None = None,
        tool_activation_handler: Any | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        if application is None or not callable(getattr(application, "read_network", None)):
            raise TypeError("application must provide read_network().")
        if equipment_registry is None or not callable(getattr(equipment_registry, "catalogue", None)):
            raise TypeError("equipment_registry must provide catalogue().")
        if tool_manager is None or not callable(getattr(tool_manager, "activate", None)):
            raise TypeError("tool_manager must provide activate().")
        self._application = application
        self._equipment_registry = equipment_registry
        self._tool_manager = tool_manager
        if project_selection_handler is not None and not callable(project_selection_handler):
            raise TypeError("project_selection_handler must be callable or None.")
        self._project_selection_handler = project_selection_handler
        if tool_activation_handler is not None and not callable(tool_activation_handler):
            raise TypeError("tool_activation_handler must be callable or None.")
        self._tool_activation_handler = tool_activation_handler
        self._refreshing_project_inventory = False
        self._event_bus = getattr(application, "event_bus", None)
        self._event_types = (ProjectLoaded, ProjectClosed, ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged, NetworkCommitted)
        self._event_callback = self._on_application_event
        self._refresh_requested.connect(self._refresh_from_event)
        self._subscriptions: list[tuple[type, Any]] = []
        self._definitions: tuple[Any, ...] = ()
        self._selected_definition_type: str | None = None
        self._selected_model_type: str | None = None
        self._selected_project_object_id: str | None = None
        self._project_scope: tuple[str | None, int | None] = (None, None)

        self._search = QLineEdit(self)
        self._search.setObjectName("LibrarySearch")
        self._search.setPlaceholderText("Search equipment, model, parameter or type…")
        self._tabs = QTabWidget(self)
        self._equipment_table = QTableWidget(0, 5, self)
        self._equipment_table.setHorizontalHeaderLabels(
            ("Equipment Type", "Name", "Category", "Terminals", "Placement Tool")
        )
        self._equipment_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._equipment_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._equipment_details = QListWidget(self)
        self._equipment_activate = QPushButton("Use Selected Equipment in SLD", self)
        equipment_split = QSplitter(Qt.Orientation.Horizontal, self)
        equipment_split.addWidget(self._equipment_table)
        equipment_split.addWidget(self._equipment_details)
        equipment_split.setStretchFactor(0, 3)
        equipment_split.setStretchFactor(1, 2)
        equipment_page = QWidget(self)
        equipment_layout = QVBoxLayout(equipment_page)
        equipment_layout.addWidget(equipment_split)
        equipment_layout.addWidget(self._equipment_activate)
        self._tabs.addTab(equipment_page, "Equipment Library")

        self._model_table = QTableWidget(0, 4, self)
        self._model_table.setHorizontalHeaderLabels(
            ("Model / Equipment Type", "Category", "Parameters", "Terminal Roles")
        )
        self._model_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._model_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._model_details = QListWidget(self)
        self._model_activate = QPushButton("Create from Selected Model", self)
        model_split = QSplitter(Qt.Orientation.Horizontal, self)
        model_split.addWidget(self._model_table)
        model_split.addWidget(self._model_details)
        model_split.setStretchFactor(0, 3)
        model_split.setStretchFactor(1, 2)
        model_page = QWidget(self)
        model_layout = QVBoxLayout(model_page)
        model_layout.addWidget(model_split)
        model_layout.addWidget(self._model_activate)
        self._tabs.addTab(model_page, "Model Library")

        # Solver providers are executable plugin implementations, not authored
        # equipment-model schemas. Discover them through the Application-owned
        # registry and keep them in a separate read-only catalogue.
        self._provider_table = QTableWidget(0, 5, self)
        self._provider_table.setHorizontalHeaderLabels(
            ("Provider ID", "Plugin", "Version", "Backends", "Workloads")
        )
        self._provider_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._provider_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._provider_details = QListWidget(self)
        provider_split = QSplitter(Qt.Orientation.Horizontal, self)
        provider_split.addWidget(self._provider_table)
        provider_split.addWidget(self._provider_details)
        provider_split.setStretchFactor(0, 3)
        provider_split.setStretchFactor(1, 2)
        provider_page = QWidget(self)
        provider_layout = QVBoxLayout(provider_page)
        provider_layout.addWidget(QLabel(
            "Simulation providers are plugin-owned solver implementations. "
            "This catalogue is descriptive only; provider selection and execution "
            "remain owned by Application simulation services.",
            provider_page,
        ))
        provider_layout.addWidget(provider_split)
        self._tabs.addTab(provider_page, "Simulation Providers")

        self._project_table = QTableWidget(0, 4, self)
        self._project_table.setHorizontalHeaderLabels(
            ("Project Object ID", "Equipment Type", "Status", "Attribute Count")
        )
        self._project_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._project_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._project_details = QListWidget(self)
        project_split = QSplitter(Qt.Orientation.Horizontal, self)
        project_split.addWidget(self._project_table)
        project_split.addWidget(self._project_details)
        project_split.setStretchFactor(0, 3)
        project_split.setStretchFactor(1, 2)
        project_page = QWidget(self)
        project_layout = QVBoxLayout(project_page)
        project_layout.addWidget(QLabel(
            "Project equipment is an Application read-model projection. Select an object "
            "to inspect its stable identity and model attributes; edit it through the "
            "canonical Properties Inspector.",
            project_page,
        ))
        project_layout.addWidget(project_split)
        self._tabs.addTab(project_page, "Project Equipment")

        self._status = QLabel("Library definitions are project-independent; project models are project-scoped.", self)
        self._status.setWordWrap(True)
        root = QVBoxLayout(self)
        root.addWidget(self._search)
        root.addWidget(self._tabs, 1)
        root.addWidget(self._status)
        self._search.textChanged.connect(self.refresh)
        self._equipment_table.itemSelectionChanged.connect(self._show_equipment_details)
        self._model_table.itemSelectionChanged.connect(self._show_model_details)
        self._project_table.itemSelectionChanged.connect(self._show_project_details)
        self._equipment_activate.clicked.connect(self.activate_selected_equipment)
        self._model_activate.clicked.connect(self.activate_selected_model)
        if self._event_bus is not None:
            subscribe = getattr(self._event_bus, "subscribe", None)
            if callable(subscribe):
                for event_type in self._event_types:
                    subscribe(event_type, self._event_callback)
                    self._subscriptions.append((event_type, self._event_callback))
        self.destroyed.connect(self._dispose_event_subscriptions)
        self.refresh()

    @staticmethod
    def _definition_text(definition: Any) -> tuple[str, ...]:
        values = [
            f"Type identity: {definition.equipment_type}",
            f"Display name: {definition.display_name}",
            f"Category: {definition.category}",
            f"Placement tool: {definition.tool_id}",
            f"Symbol identity: {definition.symbol_id}",
            f"Terminal roles: {', '.join(definition.terminal_names) or 'Not declared'}",
        ]
        for parameter in tuple(getattr(definition, "engineering_parameters", ()) or ()):
            values.append(
                f"Parameter {parameter.parameter_id}: {parameter.display_name}; "
                f"unit={parameter.unit}; datatype={parameter.datatype}; "
                f"required_before_create={parameter.required_before_create}; "
                f"default={parameter.default_value!r}; min={parameter.minimum}; max={parameter.maximum}"
            )
        creation = getattr(definition, "creation_definition", None)
        if creation is not None:
            values.append(f"Creation schema: {type(creation).__name__}")
        return tuple(values)

    def refresh(self, _query: str | None = None) -> None:
        query = self._search.text().strip().casefold()
        self._definitions = tuple(self._equipment_registry.catalogue())
        self._equipment_table.setRowCount(0)
        self._model_table.setRowCount(0)
        for definition in self._definitions:
            searchable = " ".join((
                str(definition.equipment_type), str(definition.display_name),
                str(definition.category), str(definition.tool_id),
                " ".join(map(str, definition.terminal_names)),
                " ".join(str(item.parameter_id) for item in definition.engineering_parameters),
            )).casefold()
            if query and query not in searchable:
                continue
            row = self._equipment_table.rowCount()
            self._equipment_table.insertRow(row)
            values = (
                definition.equipment_type, definition.display_name, definition.category,
                ", ".join(definition.terminal_names), definition.tool_id,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, definition.equipment_type)
                self._equipment_table.setItem(row, column, item)

            if definition.engineering_parameters or definition.creation_definition is not None:
                model_row = self._model_table.rowCount()
                self._model_table.insertRow(model_row)
                model_values = (
                    definition.display_name,
                    definition.category,
                    len(definition.engineering_parameters),
                    len(definition.terminal_names),
                )
                for column, value in enumerate(model_values):
                    item = QTableWidgetItem(str(value))
                    if column == 0:
                        item.setData(Qt.ItemDataRole.UserRole, definition.equipment_type)
                    self._model_table.setItem(model_row, column, item)

        self._refresh_solver_provider_catalogue(query)
        self._equipment_table.resizeColumnsToContents()
        self._model_table.resizeColumnsToContents()
        self._provider_table.resizeColumnsToContents()
        self._refresh_project_inventory()
        self._status.setText(
            f"{len(self._definitions)} registered equipment definitions; "
            f"{self._model_table.rowCount()} expose engineering/model schemas; "
            f"{self._provider_table.rowCount()} simulation providers are registered. "
            "Definitions and provider metadata are read-only; project instance edits use Application commands."
        )

    def _refresh_solver_provider_catalogue(self, query: str) -> None:
        self._provider_details.clear()
        registry = getattr(self._application, "solver_provider_registry", None)
        descriptors = getattr(registry, "descriptors", None)
        if not callable(descriptors):
            self._provider_details.clear()
            self._provider_details.addItem(
                "Application does not expose the canonical SolverProviderRegistry."
            )
            return
        try:
            providers = tuple(descriptors())
        except (RuntimeError, TypeError, ValueError) as exc:
            self._provider_details.clear()
            self._provider_details.addItem(f"Provider discovery failed: {exc}")
            return
        if not providers:
            self._provider_details.addItem("No solver providers are currently registered with Application.")
        for descriptor in providers:
            provider_id = str(getattr(descriptor, "provider_id", ""))
            plugin_id = str(getattr(descriptor, "plugin_id", ""))
            version = str(getattr(descriptor, "provider_version", ""))
            backends = tuple(getattr(descriptor, "supported_backends", ()) or ())
            workloads = tuple(getattr(descriptor, "workloads", ()) or ())
            searchable = " ".join((
                provider_id, plugin_id, version,
                *(str(getattr(value, "value", value)) for value in backends),
                *map(str, workloads),
                *map(str, getattr(descriptor, "precisions", ()) or ()),
                *map(str, getattr(descriptor, "coupling_modes", ()) or ()),
            )).casefold()
            if query and query not in searchable:
                continue
            row = self._provider_table.rowCount()
            self._provider_table.insertRow(row)
            values = (
                provider_id, plugin_id, version,
                ", ".join(sorted(str(getattr(value, "value", value)) for value in backends)),
                ", ".join(sorted(map(str, workloads))),
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, provider_id)
                self._provider_table.setItem(row, column, item)

    def _show_provider_details(self) -> None:
        self._provider_details.clear()
        row = self._provider_table.currentRow()
        if row < 0:
            return
        item = self._provider_table.item(row, 0)
        provider_id = None if item is None else item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(provider_id, str) or not provider_id:
            return
        registry = getattr(self._application, "solver_provider_registry", None)
        descriptor_getter = getattr(registry, "descriptor", None)
        if not callable(descriptor_getter):
            self._provider_details.addItem("Canonical provider descriptor lookup is unavailable.")
            return
        try:
            descriptor = descriptor_getter(provider_id)
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._provider_details.addItem(f"Provider identity is no longer registered: {exc}")
            return
        values = (
            ("Provider identity", getattr(descriptor, "provider_id", provider_id)),
            ("Plugin identity", getattr(descriptor, "plugin_id", "Unavailable")),
            ("Provider version", getattr(descriptor, "provider_version", "Unavailable")),
            ("Contract version", getattr(descriptor, "contract_version", "Unavailable")),
            ("Available", getattr(descriptor, "available", False)),
            ("Deterministic", getattr(descriptor, "deterministic", False)),
            ("Backends", tuple(sorted(str(getattr(value, "value", value)) for value in getattr(descriptor, "supported_backends", ())))),
            ("Workloads", tuple(sorted(getattr(descriptor, "workloads", ())))),
            ("Precisions", tuple(sorted(getattr(descriptor, "precisions", ())))),
            ("Coupling modes", tuple(sorted(getattr(descriptor, "coupling_modes", ())))),
            ("Checkpoint support", getattr(descriptor, "supports_checkpoint", False)),
            ("Rollback support", getattr(descriptor, "supports_rollback", False)),
            ("Numerical contract", getattr(descriptor, "numerical_contract_id", None) or "Not declared"),
            ("Equivalence tolerance", getattr(descriptor, "numerical_equivalence_tolerance", None) or "Not declared"),
        )
        self._provider_details.addItems([f"{label}: {value}" for label, value in values])
        self._provider_details.addItem(
            "Execution boundary: Application resolves and orchestrates providers. "
            "This view does not instantiate a solver or claim hardware execution."
        )

    def _selected_type(self, table: QTableWidget) -> str | None:
        row = table.currentRow()
        if row < 0:
            return None
        item = table.item(row, 0)
        value = None if item is None else item.data(Qt.ItemDataRole.UserRole)
        return value if isinstance(value, str) and value.strip() else None

    def _show_equipment_details(self) -> None:
        equipment_type = self._selected_type(self._equipment_table)
        self._selected_definition_type = equipment_type
        self._equipment_details.clear()
        if equipment_type is None:
            return
        definition = self._equipment_registry.require(equipment_type)
        self._equipment_details.addItems(self._definition_text(definition))

    def _show_model_details(self) -> None:
        equipment_type = self._selected_type(self._model_table)
        self._selected_model_type = equipment_type
        self._model_details.clear()
        if equipment_type is None:
            return
        definition = self._equipment_registry.require(equipment_type)
        self._model_details.addItems(self._definition_text(definition))
        self._model_details.addItem(
            "Editing boundary: this is a shared type/model definition. "
            "Project-specific values are edited on the selected project instance."
        )

    def _current_project_scope(self) -> tuple[str | None, int | None]:
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        project_id = getattr(context, "project_id", None)
        generation = getattr(lifecycle, "activation_generation", None)
        normalized_project = project_id.strip() if isinstance(project_id, str) and project_id.strip() else None
        try:
            normalized_generation = int(generation) if generation is not None else None
        except (TypeError, ValueError):
            normalized_generation = None
        return normalized_project, normalized_generation

    def _refresh_project_inventory(self) -> None:
        scope = self._current_project_scope()
        if scope != self._project_scope:
            self._selected_project_object_id = None
            self._project_details.clear()
            self._project_scope = scope
        selected = self._selected_project_object_id
        network = self._application.read_network()
        elements = tuple(getattr(network, "elements", ()) or ())
        self._refreshing_project_inventory = True
        self._project_table.setRowCount(0)
        selected_row = -1
        for element in elements:
            object_id = str(getattr(element, "object_id", ""))
            element_type = str(getattr(element, "element_type", ""))
            attributes = getattr(element, "attributes", {}) or {}
            searchable = f"{object_id} {element_type} {attributes}".casefold()
            if self._search.text().strip().casefold() not in searchable:
                continue
            row = self._project_table.rowCount()
            self._project_table.insertRow(row)
            status = attributes.get("in_service")
            status_text = "In Service" if status is True else "Out of Service" if status is False else "Status unavailable"
            parameter_count = len(attributes)
            values = (object_id, element_type, status_text, parameter_count)
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, object_id)
                    item.setData(Qt.ItemDataRole.UserRole + 1, self._project_scope)
                    item.setData(Qt.ItemDataRole.UserRole + 2, dict(attributes) if isinstance(attributes, Mapping) else {})
                self._project_table.setItem(row, column, item)
            if object_id == selected:
                selected_row = row
        if selected_row >= 0:
            self._project_table.blockSignals(True)
            self._project_table.selectRow(selected_row)
            self._project_table.blockSignals(False)
        else:
            self._selected_project_object_id = None
            self._project_details.clear()
        self._project_table.resizeColumnsToContents()
        self._refreshing_project_inventory = False

    def _show_project_details(self) -> None:
        row = self._project_table.currentRow()
        if row < 0:
            self._selected_project_object_id = None
            self._project_details.clear()
            return
        item = self._project_table.item(row, 0)
        object_id = None if item is None else item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(object_id, str) or not object_id:
            return
        row_scope = item.data(Qt.ItemDataRole.UserRole + 1)
        if row_scope != self._current_project_scope():
            self._selected_project_object_id = None
            self._project_details.clear()
            self.refresh()
            return
        self._selected_project_object_id = object_id
        self._project_details.clear()
        self._project_details.addItem(f"Project scope: {self._project_scope[0] or 'unbound'}")
        self._project_details.addItem(f"Activation generation: {self._project_scope[1] if self._project_scope[1] is not None else 'unbound'}")
        self._project_details.addItem(f"Stable project object identity: {object_id}")
        self._project_details.addItem(f"Equipment type: {self._project_table.item(row, 1).text()}")
        attributes = item.data(Qt.ItemDataRole.UserRole + 2) or {}
        if isinstance(attributes, Mapping):
            for key, value in sorted(attributes.items(), key=lambda pair: str(pair[0]).casefold())[:40]:
                self._project_details.addItem(f"{key}: {value!r}")
        self._project_details.addItem(
            "Select this project object to open its canonical SLD Properties Inspector; "
            "edits continue through Application commands."
        )
        if not self._refreshing_project_inventory and self._project_selection_handler is not None:
            self._project_selection_handler(object_id)

    def activate_selected_equipment(self) -> None:
        self._activate_type(self._selected_definition_type)

    def activate_selected_model(self) -> None:
        self._activate_type(self._selected_model_type)

    def _activate_type(self, equipment_type: str | None) -> None:
        if equipment_type is None:
            self._status.setText("Select a registered equipment/model definition first.")
            return
        definition = self._equipment_registry.require(equipment_type)
        active_tool_id = getattr(self._tool_manager, "active_tool_id", None)
        cancel_active_creation = active_tool_id is not None and active_tool_id != definition.tool_id
        if self._tool_activation_handler is not None:
            tool = self._tool_activation_handler(definition.tool_id, cancel_active_creation)
        else:
            tool = self._tool_manager.activate(
                definition.tool_id,
                cancel_active_creation=cancel_active_creation,
            )
        self._status.setText(
            f"Activated {definition.display_name} through the canonical ToolManager "
            f"({getattr(tool, 'tool_id', definition.tool_id)})."
        )

    def _on_application_event(self, event: object) -> None:
        """Marshal project/network lifecycle refreshes onto this widget thread."""
        self._refresh_requested.emit(event)

    def _refresh_from_event(self, _event: object) -> None:
        self.refresh()

    def _dispose_event_subscriptions(self, _object: object | None = None) -> None:
        unsubscribe = getattr(self._event_bus, "unsubscribe", None)
        if callable(unsubscribe):
            for event_type, callback in self._subscriptions:
                unsubscribe(event_type, callback)
        self._subscriptions.clear()

    def activate_tab(self, tab_id: str) -> None:
        """Select one stable library navigation destination."""
        indices = {"equipment": 0, "models": 1, "providers": 2, "project": 3}
        if tab_id not in indices:
            raise KeyError(f"Unknown library destination: {tab_id!r}")
        self._tabs.setCurrentIndex(indices[tab_id])

    def set_editor_context(self, context: object | None) -> None:
        """Refresh project-scoped inventory when the workspace context changes."""
        self.refresh()
