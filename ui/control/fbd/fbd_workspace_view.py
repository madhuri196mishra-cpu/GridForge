"""FBD authoring surface backed exclusively by Application commands and read models."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any
from uuid import uuid4

from core.application.commands.control_commands import (
    AddFBDPage, ConnectFBDPorts, DisconnectFBDPorts, RemoveFBDNode,
    RemoveFBDPage, RemoveFBDVariable, SetFBDDocument, SetFBDNodePosition,
    UpsertFBDNode, UpsertFBDVariable,
)
from core.control.fbd import FBDConnection, FBDDocument, FBDNode, FBDPage, FBDVariable
from ui.core.qt import (
    QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QSplitter, QTabWidget, QTableWidget, QTableWidgetItem, QTimer, QVBoxLayout, QWidget, Qt,
)
from ui.styling.presentation_style import resolve_style_tokens
from ui.canvas.engineering_canvas_view import EngineeringCanvasView
from .fbd_canvas import FBDCanvas


def _plain_json(value: Any) -> Any:
    """Convert recursively immutable Application mappings to JSON containers."""
    if isinstance(value, Mapping):
        return {key: _plain_json(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_plain_json(item) for item in value]
    return value


class FBDWorkspaceView(QWidget):
    """Page/node/connection authoring canvas and typed project Variables pane."""

    def __init__(self, *, application: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if application is None:
            raise ValueError("application is required.")
        self.setObjectName("FBDWorkspaceView")
        self._application = application
        self._control_read_model = None
        self._read_model = None
        self._pages: tuple[Any, ...] = ()

        self._page_selector = QComboBox(self)
        self._page_selector.setObjectName("FBDPageSelector")
        self._page_name = QLineEdit(self)
        self._page_name.setPlaceholderText("New FBD page name")
        self._add_page = QPushButton("Create FBD / Add Page", self)
        self._remove_page = QPushButton("Remove Page", self)

        self._block_type = QComboBox(self)
        self._block_type.setObjectName("FBDFunctionBlockType")
        self._instance_name = QLineEdit(self)
        self._instance_name.setPlaceholderText("Function-block instance name")
        self._block_configuration = QLineEdit("{}", self)
        self._block_configuration.setPlaceholderText("Function-block configuration JSON")
        self._add_node = QPushButton("Add Function Block", self)
        self._node_selector = QComboBox(self)
        self._node_instance_edit = QLineEdit(self)
        self._node_instance_edit.setPlaceholderText("Selected instance name")
        self._node_x_edit = QLineEdit(self)
        self._node_x_edit.setPlaceholderText("X")
        self._node_y_edit = QLineEdit(self)
        self._node_y_edit.setPlaceholderText("Y")
        self._node_configuration_edit = QLineEdit("{}", self)
        self._node_configuration_edit.setPlaceholderText("Selected block configuration JSON")
        self._update_node = QPushButton("Update / Move Block", self)
        self._remove_node = QPushButton("Remove Selected Block", self)

        self._source_node = QComboBox(self)
        self._source_port = QComboBox(self)
        self._target_node = QComboBox(self)
        self._target_port = QComboBox(self)
        self._connect = QPushButton("Connect Ports", self)
        self._connection_selector = QComboBox(self)
        self._disconnect = QPushButton("Disconnect Selected", self)

        self._canvas = FBDCanvas()
        self._canvas.set_position_committed_handler(self._canvas_node_position_committed)
        self._view = EngineeringCanvasView(self._canvas, self)
        self._view.setObjectName("FBDCanvasView")
        self._zoom_label = QLabel("Canvas zoom: 100%", self)
        self._zoom_label.setObjectName("FBDCanvasZoom")
        self._zoom_label.setAccessibleName("FBD canvas zoom")
        self._zoom_label.setAccessibleDescription(
            "Shows the current zoom percentage of the FBD spatial canvas."
        )
        self._zoom_changed_listener = self._set_zoom_level
        self._view.navigation_controller.add_zoom_changed_listener(
            self._zoom_changed_listener
        )
        self._set_zoom_level(self._view.navigation_controller.get_zoom_level())

        self._variables = QTableWidget(0, 6, self)
        self._variables.setObjectName("FBDVariablesTable")
        self._variables.setHorizontalHeaderLabels(
            ("Name", "Type", "Scope", "Owner", "Initial value", "Flags")
        )
        self._variables.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._variables.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._variable_name = QLineEdit(self)
        self._variable_name.setPlaceholderText("Variable name")
        self._variable_type = QLineEdit(self)
        self._variable_type.setPlaceholderText("IEC type, e.g. BOOL / REAL / DINT")
        self._variable_initial = QLineEdit(self)
        self._variable_initial.setPlaceholderText("Initial value (optional)")
        self._variable_scope = QComboBox(self)
        for scope in ("global", "program", "page", "local"):
            self._variable_scope.addItem(scope.title(), scope)
        self._variable_owner = QComboBox(self)
        self._variable_owner.setObjectName("FBDVariableScopeOwner")
        self._add_variable = QPushButton("Add Variable", self)
        self._remove_variable = QPushButton("Remove Selected Variable", self)
        self._status = QLabel("No active Control project.", self)
        self._status.setAccessibleName("FBD authoring status")
        self._status.setAccessibleDescription(
            "Reports validation, command outcomes and the current FBD project state."
        )
        self._status.setWordWrap(True)
        for widget, name, description in (
            (self._page_selector, "FBD page", "Select the FBD page to inspect or edit."),
            (self._page_name, "New FBD page name", "Enter a name for a new FBD page."),
            (self._block_type, "Function block type", "Select the IEC function-block type to add."),
            (self._instance_name, "Function block instance name", "Enter a unique instance name for the new block."),
            (self._block_configuration, "Function block configuration", "Enter the JSON configuration for the new block."),
            (self._node_selector, "Selected function block", "Select an existing block for inspection or editing."),
            (self._node_instance_edit, "Selected block instance name", "Edit the selected block's instance name."),
            (self._node_x_edit, "Selected block X position", "Set the selected block's horizontal canvas position."),
            (self._node_y_edit, "Selected block Y position", "Set the selected block's vertical canvas position."),
            (self._node_configuration_edit, "Selected block configuration", "Edit the selected block's JSON configuration."),
            (self._source_node, "Connection source block", "Select the source function block."),
            (self._source_port, "Connection source port", "Select the source output port."),
            (self._target_node, "Connection target block", "Select the target function block."),
            (self._target_port, "Connection target port", "Select the target input port."),
            (self._connection_selector, "Existing FBD connection", "Select a persisted connection to disconnect."),
            (self._variables, "FBD program variables", "Lists variables with type, scope, owner, initial value and flags."),
            (self._variable_name, "Variable name", "Enter the IEC variable identifier."),
            (self._variable_type, "Variable IEC data type", "Enter a supported IEC data type such as BOOL, REAL or DINT."),
            (self._variable_initial, "Variable initial value", "Enter an optional value compatible with the selected IEC data type."),
            (self._variable_scope, "Variable scope", "Choose global, program, page or local scope."),
            (self._variable_owner, "Variable scope owner", "Choose the page or block that owns a page- or local-scoped variable."),
        ):
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)

        tokens = resolve_style_tokens()
        root = QVBoxLayout(self)
        root.setContentsMargins(
            tokens.space_md_px, tokens.space_md_px,
            tokens.space_md_px, tokens.space_md_px,
        )
        root.setSpacing(tokens.space_sm_px)

        page_row = QHBoxLayout()
        page_row.setSpacing(tokens.space_sm_px)
        page_row.addWidget(QLabel("FBD page", self))
        page_row.addWidget(self._page_selector, 1)
        page_row.addWidget(self._page_name)
        page_row.addWidget(self._add_page)
        page_row.addWidget(self._remove_page)
        root.addLayout(page_row)

        # Keep authoring actions grouped by task instead of forcing every
        # function-block field into one over-wide horizontal row.
        authoring_tabs = QTabWidget(self)
        authoring_tabs.setObjectName("FBDAuthoringTools")

        blocks_page = QWidget(authoring_tabs)
        blocks_layout = QVBoxLayout(blocks_page)
        blocks_layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_sm_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        blocks_layout.setSpacing(tokens.space_sm_px)

        add_block_row = QHBoxLayout()
        add_block_row.setSpacing(tokens.space_sm_px)
        add_block_row.addWidget(QLabel("New block", blocks_page))
        add_block_row.addWidget(self._block_type, 1)
        add_block_row.addWidget(self._instance_name, 1)
        add_block_row.addWidget(self._block_configuration, 2)
        add_block_row.addWidget(self._add_node)
        blocks_layout.addLayout(add_block_row)

        selected_block_row = QHBoxLayout()
        selected_block_row.setSpacing(tokens.space_sm_px)
        selected_block_row.addWidget(QLabel("Selected block", blocks_page))
        selected_block_row.addWidget(self._node_selector, 1)
        selected_block_row.addWidget(self._node_instance_edit, 1)
        selected_block_row.addWidget(self._node_x_edit)
        selected_block_row.addWidget(self._node_y_edit)
        selected_block_row.addWidget(self._node_configuration_edit, 2)
        selected_block_row.addWidget(self._update_node)
        selected_block_row.addWidget(self._remove_node)
        blocks_layout.addLayout(selected_block_row)
        authoring_tabs.addTab(blocks_page, "Blocks")

        connections_page = QWidget(authoring_tabs)
        connections_layout = QVBoxLayout(connections_page)
        connections_layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_sm_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        connections_layout.setSpacing(tokens.space_sm_px)

        connection_row = QHBoxLayout()
        connection_row.setSpacing(tokens.space_sm_px)
        connection_row.addWidget(QLabel("From", connections_page))
        connection_row.addWidget(self._source_node, 1)
        connection_row.addWidget(self._source_port, 1)
        connection_row.addWidget(QLabel("To", connections_page))
        connection_row.addWidget(self._target_node, 1)
        connection_row.addWidget(self._target_port, 1)
        connection_row.addWidget(self._connect)
        connections_layout.addLayout(connection_row)

        disconnect_row = QHBoxLayout()
        disconnect_row.setSpacing(tokens.space_sm_px)
        disconnect_row.addWidget(QLabel("Existing connection", connections_page))
        disconnect_row.addWidget(self._connection_selector, 1)
        disconnect_row.addWidget(self._disconnect)
        connections_layout.addLayout(disconnect_row)
        authoring_tabs.addTab(connections_page, "Connections")

        side = QWidget(self)
        side.setObjectName("FBDVariableInspector")
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(
            tokens.space_sm_px, tokens.space_sm_px,
            tokens.space_sm_px, tokens.space_sm_px,
        )
        side_layout.setSpacing(tokens.space_sm_px)
        side_layout.addWidget(QLabel("Variables", side))
        side_layout.addWidget(self._variables, 1)

        variable_row = QHBoxLayout()
        variable_row.setSpacing(tokens.space_xs_px)
        variable_row.addWidget(self._variable_name, 2)
        variable_row.addWidget(self._variable_type, 1)
        variable_row.addWidget(self._variable_initial, 1)
        side_layout.addLayout(variable_row)

        variable_scope_row = QHBoxLayout()
        variable_scope_row.setSpacing(tokens.space_xs_px)
        variable_scope_row.addWidget(self._variable_scope, 1)
        variable_scope_row.addWidget(self._variable_owner, 1)
        side_layout.addLayout(variable_scope_row)

        variable_actions = QHBoxLayout()
        variable_actions.setSpacing(tokens.space_xs_px)
        variable_actions.addWidget(self._add_variable)
        variable_actions.addWidget(self._remove_variable)
        side_layout.addLayout(variable_actions)

        binding_row = QHBoxLayout()
        binding_row.setSpacing(tokens.space_xs_px)
        binding_row.addWidget(QLabel("Bind selected block port", side))
        self._binding_direction = QComboBox(side)
        self._binding_direction.addItem("Input", "input")
        self._binding_direction.addItem("Output", "output")
        self._binding_port = QComboBox(side)
        self._binding_variable = QComboBox(side)
        self._bind_variable = QPushButton("Bind Variable", side)
        self._unbind_variable = QPushButton("Unbind Port", side)
        binding_row.addWidget(self._binding_direction)
        binding_row.addWidget(self._binding_port, 1)
        binding_row.addWidget(self._binding_variable, 1)
        binding_row.addWidget(self._bind_variable)
        binding_row.addWidget(self._unbind_variable)
        side_layout.addLayout(binding_row)

        editor_split = QSplitter(Qt.Orientation.Horizontal, self)
        editor_split.setObjectName("FBDEditorAndVariables")
        editor_split.addWidget(self._view)
        editor_split.addWidget(side)
        editor_split.setStretchFactor(0, 4)
        editor_split.setStretchFactor(1, 2)

        workbench_split = QSplitter(Qt.Orientation.Vertical, self)
        workbench_split.setObjectName("FBDCanvasAndAuthoring")
        workbench_split.addWidget(editor_split)
        workbench_split.addWidget(authoring_tabs)
        workbench_split.setStretchFactor(0, 5)
        workbench_split.setStretchFactor(1, 2)
        root.addWidget(workbench_split, 1)
        status_row = QHBoxLayout()
        status_row.addWidget(self._status, 1)
        status_row.addWidget(self._zoom_label)
        root.addLayout(status_row)

        self._page_selector.currentIndexChanged.connect(self._page_changed)
        self._add_page.clicked.connect(self._add_page_clicked)
        self._remove_page.clicked.connect(self._remove_page_clicked)
        self._add_node.clicked.connect(self._add_node_clicked)
        self._remove_node.clicked.connect(self._remove_node_clicked)
        self._update_node.clicked.connect(self._update_node_clicked)
        self._node_selector.currentIndexChanged.connect(self._load_selected_node)
        self._source_node.currentIndexChanged.connect(self._refresh_source_ports)
        self._target_node.currentIndexChanged.connect(self._refresh_target_ports)
        self._connect.clicked.connect(self._connect_clicked)
        self._disconnect.clicked.connect(self._disconnect_clicked)
        self._add_variable.clicked.connect(self._add_variable_clicked)
        self._remove_variable.clicked.connect(self._remove_variable_clicked)
        self._variable_scope.currentIndexChanged.connect(self._refresh_variable_owners)
        self._binding_direction.currentIndexChanged.connect(self._refresh_binding_ports)
        self._node_selector.currentIndexChanged.connect(self._refresh_binding_choices)
        self._bind_variable.clicked.connect(self._bind_variable_clicked)
        self._unbind_variable.clicked.connect(self._unbind_variable_clicked)

        self._set_authoring_enabled(False)

    @property
    def canvas(self) -> FBDCanvas:
        return self._canvas

    @property
    def variables_table(self) -> QTableWidget:
        return self._variables

    def project(self, control_read_model: Any | None) -> None:
        """Project a Control snapshot and its FBD read model."""
        self._control_read_model = control_read_model
        self._read_model = (
            getattr(control_read_model, "fbd_read_model", None)
            if control_read_model is not None else None
        )
        self._pages = tuple(self._read_model.pages) if self._read_model is not None else ()
        self._page_selector.blockSignals(True)
        self._page_selector.clear()
        for page in self._pages:
            self._page_selector.addItem(page.name, page.page_id)
        self._page_selector.setEnabled(bool(self._pages))
        self._page_selector.blockSignals(False)

        self._block_type.clear()
        if control_read_model is not None:
            for component_type in self._application.list_control_function_block_types():
                self._block_type.addItem(component_type, component_type)

        self._project_variables()
        self._refresh_node_choices()
        self._refresh_connection_choices()
        self._set_authoring_enabled(control_read_model is not None)
        if self._pages:
            self._project_page(0)
            nodes = tuple(node for page in self._pages for node in page.nodes)
            stale = sum(node.definition_status == "UPDATE_AVAILABLE" for node in nodes)
            unavailable = sum(node.definition_status == "UNAVAILABLE" for node in nodes)
            runtime_diagnostics = self._read_model.runtime_diagnostics
            runtime_status = (
                "Runtime disabled: " + "; ".join(runtime_diagnostics)
                if runtime_diagnostics else "Runtime ready."
            )
            self._status.setText(
                f"FBD: {len(self._pages)} page(s), {len(nodes)} function block(s), "
                f"{sum(len(page.connections) for page in self._pages)} connection(s), "
                f"{len(self._read_model.variables)} variable(s). "
                f"Definition refresh required: {stale}; unavailable: {unavailable}. "
                f"{runtime_status}"
            )
        else:
            self._canvas.project(self._read_model, None)
            self._status.setText(
                "No FBD document. Create the first page to begin authoring."
                if control_read_model is not None else "No active Control project."
            )

    def _set_authoring_enabled(self, enabled: bool) -> None:
        has_document = self._read_model is not None
        has_page = bool(self._pages)
        for widget in (self._page_name, self._add_page, self._block_type,
                       self._instance_name, self._block_configuration):
            widget.setEnabled(enabled)
        self._remove_page.setEnabled(enabled and has_page)
        for widget in (self._add_node, self._node_selector, self._remove_node,
                       self._node_instance_edit, self._node_x_edit, self._node_y_edit,
                       self._node_configuration_edit, self._update_node,
                       self._source_node, self._source_port, self._target_node,
                       self._target_port, self._connect, self._connection_selector,
                       self._disconnect, self._variable_scope,
                       self._variable_owner, self._binding_direction, self._binding_port,
                       self._binding_variable, self._bind_variable, self._unbind_variable):
            widget.setEnabled(enabled and has_page)
        self._add_node.setEnabled(enabled and has_document and has_page)
        self._update_node.setEnabled(enabled and has_document and has_page)
        self._add_variable.setEnabled(enabled and has_document)
        self._variable_scope.setEnabled(enabled and has_document)
        self._variable_owner.setEnabled(
            enabled and has_document
            and self._variable_scope.currentData() in {"page", "local"}
        )
        self._remove_variable.setEnabled(enabled and has_document)
        self._bind_variable.setEnabled(enabled and has_document and has_page)
        self._unbind_variable.setEnabled(enabled and has_document and has_page)
        self._add_variable.setEnabled(enabled and has_document)

    def _current_page(self):
        page_id = self._page_selector.currentData()
        return next((page for page in self._pages if page.page_id == page_id), None)

    def _execute(self, command: Any, *, refresh: bool = True) -> bool:
        try:
            result = self._application.execute(command)
            if not getattr(result, "success", True):
                self._status.setText(str(getattr(result, "message", "FBD command failed.")))
                return False
            if refresh:
                self.project(self._application.read_control())
            self._status.setText(str(getattr(result, "message", "FBD change committed.")))
            return True
        except Exception as exc:
            self._status.setText(f"FBD change rejected: {exc}")
            return False

    def _add_page_clicked(self) -> None:
        if self._control_read_model is None:
            return
        name = self._page_name.text().strip()
        if not name:
            self._status.setText("Enter a page name before creating an FBD page.")
            return
        page = FBDPage(
            page_id=f"fbd-page-{uuid4().hex[:12]}",
            name=name,
            order=max((item.order for item in self._pages), default=-1) + 1,
        )
        if self._read_model is None:
            document = FBDDocument(
                document_id=f"fbd-document-{uuid4().hex[:12]}",
                program_id=self._control_read_model.program_id,
                pages=(page,),
            )
            self._execute(SetFBDDocument(document=document.to_dict()))
        else:
            self._execute(AddFBDPage(page=page.to_dict()))
        self._page_name.clear()

    def _remove_page_clicked(self) -> None:
        page = self._current_page()
        if page is not None:
            self._execute(RemoveFBDPage(page_id=page.page_id))

    def _add_node_clicked(self) -> None:
        page = self._current_page()
        component_type = self._block_type.currentData()
        instance_name = self._instance_name.text().strip()
        if page is None or not component_type or not instance_name:
            self._status.setText("Select a page and function-block type, then enter an instance name.")
            return
        try:
            configuration = json.loads(self._block_configuration.text().strip() or "{}")
            if not isinstance(configuration, dict):
                raise ValueError("Function-block configuration must be a JSON object.")
            definition = self._application.describe_control_function_block(
                str(component_type), configuration
            )
            index = len(page.nodes)
            x = 80.0 + (index % 3) * 300.0
            y = 80.0 + (index // 3) * 220.0
            node = FBDNode(
                node_id=f"fbd-node-{uuid4().hex[:12]}",
                function_block_type=str(component_type),
                instance_name=instance_name,
                x=0.0,
                y=0.0,
                parameters=configuration,
                input_ports={port.name: port.data_type for port in definition.inputs},
                output_ports={port.name: port.data_type for port in definition.outputs},
                definition_version=definition.definition_version,
            )
            if self._execute(UpsertFBDNode(
                page_id=page.page_id, node=node.to_dict(), layout_position=(x, y)
            )):
                self._instance_name.clear()
                self._block_configuration.setText("{}")
        except Exception as exc:
            self._status.setText(f"Function block could not be created: {exc}")

    def _remove_node_clicked(self) -> None:
        page = self._current_page()
        node_id = self._node_selector.currentData()
        if page is not None and node_id:
            self._execute(RemoveFBDNode(page_id=page.page_id, node_id=str(node_id)))

    def _load_selected_node(self, *_args: Any) -> None:
        page = self._current_page()
        node_id = self._node_selector.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        if node is None:
            self._node_instance_edit.clear()
            self._node_x_edit.clear()
            self._node_y_edit.clear()
            self._node_configuration_edit.setText("{}")
            return
        self._node_instance_edit.setText(node.instance_name)
        self._node_x_edit.setText(str(node.x))
        self._node_y_edit.setText(str(node.y))
        self._node_configuration_edit.setText(json.dumps(_plain_json(node.parameters), sort_keys=True))
        if node.definition_status != "CURRENT":
            self._status.setText(
                f"{node.instance_name}: definition status {node.definition_status}; "
                "Update / Move Block will refresh the saved port snapshot."
            )
        index = self._block_type.findData(node.function_block_type)
        if index >= 0:
            self._block_type.setCurrentIndex(index)

    def _update_node_clicked(self) -> None:
        page = self._current_page()
        node_id = self._node_selector.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        if page is None or node is None:
            self._status.setText("Select a function-block instance to update.")
            return
        try:
            instance_name = self._node_instance_edit.text().strip()
            if not instance_name:
                raise ValueError("Function-block instance name is required.")
            x, y = float(self._node_x_edit.text()), float(self._node_y_edit.text())
            configuration = json.loads(self._node_configuration_edit.text().strip() or "{}")
            if not isinstance(configuration, dict):
                raise ValueError("Function-block configuration must be a JSON object.")
            definition = self._application.describe_control_function_block(
                node.function_block_type, configuration
            )
            updated = FBDNode(
                node_id=node.node_id,
                function_block_type=node.function_block_type,
                instance_name=instance_name,
                x=0.0,
                y=0.0,
                parameters=configuration,
                input_bindings=dict(node.input_bindings),
                output_bindings=dict(node.output_bindings),
                input_ports={port.name: port.data_type for port in definition.inputs},
                output_ports={port.name: port.data_type for port in definition.outputs},
                definition_version=definition.definition_version,
            )
            self._execute(UpsertFBDNode(
                page_id=page.page_id, node=updated.to_dict(), layout_position=(x, y)
            ))
        except Exception as exc:
            self._status.setText(f"Function-block update rejected: {exc}")

    def _refresh_node_choices(self) -> None:
        self._node_selector.blockSignals(True)
        self._node_selector.clear()
        for node in (self._current_page().nodes if self._current_page() else ()):
            self._node_selector.addItem(node.instance_name, node.node_id)
        self._node_selector.blockSignals(False)
        self._load_selected_node()
        self._refresh_binding_choices()

    def _refresh_connection_choices(self) -> None:
        self._source_node.blockSignals(True)
        self._target_node.blockSignals(True)
        self._source_node.clear()
        self._target_node.clear()
        self._connection_selector.clear()
        page = self._current_page()
        if page is not None:
            for node in page.nodes:
                label = f"{node.instance_name} ({node.function_block_type})"
                self._source_node.addItem(label, node.node_id)
                self._target_node.addItem(label, node.node_id)
            for connection in page.connections:
                source = next(node for node in page.nodes if node.node_id == connection.source_node_id)
                target = next(node for node in page.nodes if node.node_id == connection.target_node_id)
                label = f"{source.instance_name}.{connection.source_port} → {target.instance_name}.{connection.target_port}"
                identity = (
                    connection.source_node_id, connection.source_port,
                    connection.target_node_id, connection.target_port,
                )
                self._connection_selector.addItem(label, identity)
        self._source_node.blockSignals(False)
        self._target_node.blockSignals(False)
        self._refresh_source_ports()
        self._refresh_target_ports()

    def _refresh_source_ports(self, *_args: Any) -> None:
        self._source_port.clear()
        page = self._current_page()
        node_id = self._source_node.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        if node is not None:
            for name in node.output_ports:
                self._source_port.addItem(name, name)

    def _refresh_target_ports(self, *_args: Any) -> None:
        self._target_port.clear()
        page = self._current_page()
        node_id = self._target_node.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        if node is not None:
            for name in node.input_ports:
                self._target_port.addItem(name, name)

    def _connect_clicked(self) -> None:
        page = self._current_page()
        if page is None:
            return
        source_id, source_port = self._source_node.currentData(), self._source_port.currentData()
        target_id, target_port = self._target_node.currentData(), self._target_port.currentData()
        source = next((node for node in page.nodes if node.node_id == source_id), None)
        target = next((node for node in page.nodes if node.node_id == target_id), None)
        if source is None or target is None or not source_port or not target_port:
            self._status.setText("Select a declared output and input port.")
            return
        source_type = source.output_ports[str(source_port)]
        target_type = target.input_ports[str(target_port)]
        if source_type != target_type:
            self._status.setText(f"Connection rejected: {source_type} output cannot feed {target_type} input.")
            return
        try:
            connection = FBDConnection(
                source_node_id=str(source_id), source_port=str(source_port),
                target_node_id=str(target_id), target_port=str(target_port),
                data_type=source_type,
            )
            self._execute(ConnectFBDPorts(page_id=page.page_id, connection=connection.to_dict()))
        except Exception as exc:
            self._status.setText(f"Connection rejected: {exc}")

    def _disconnect_clicked(self) -> None:
        page = self._current_page()
        identity = self._connection_selector.currentData()
        if page is None or not identity:
            return
        self._execute(DisconnectFBDPorts(
            page_id=page.page_id,
            source_node_id=identity[0], source_port=identity[1],
            target_node_id=identity[2], target_port=identity[3],
        ))

    def _parse_initial_value(self, data_type: str, raw: str):
        if not raw.strip():
            return None
        value = raw.strip()
        if data_type == "BOOL":
            if value.casefold() not in {"true", "false"}:
                raise ValueError("BOOL initial values must be TRUE or FALSE.")
            return value.casefold() == "true"
        if data_type in {"BYTE", "WORD", "DWORD", "LWORD", "SINT", "INT", "DINT", "LINT",
                         "USINT", "UINT", "UDINT", "ULINT"}:
            return int(value, 0)
        if data_type in {"REAL", "LREAL"}:
            return float(value)
        if data_type in {"STRING", "WSTRING", "TIME", "DATE", "TOD", "DT"}:
            return value
        raise ValueError(f"Initial values for {data_type} are not supported by this editor.")

    def _add_variable_clicked(self) -> None:
        if self._control_read_model is None or self._read_model is None:
            self._status.setText("Create an FBD page before adding program variables.")
            return
        name = self._variable_name.text().strip()
        data_type = self._variable_type.text().strip().upper()
        if not name or not data_type:
            self._status.setText("Enter both a variable name and IEC data type.")
            return
        try:
            scope = str(self._variable_scope.currentData() or "program")
            owner_id = self._variable_owner.currentData() if scope in {"page", "local"} else None
            if scope in {"page", "local"} and not owner_id:
                raise ValueError(f"Select an owner for the {scope}-scoped variable.")
            variable = FBDVariable(
                variable_id=f"fbd-var-{uuid4().hex[:12]}",
                name=name,
                data_type=data_type,
                scope=scope,
                scope_owner_id=str(owner_id) if owner_id else None,
                initial_value=self._parse_initial_value(data_type, self._variable_initial.text()),
            )
            if self._execute(UpsertFBDVariable(variable=variable.to_dict())):
                # Preserve the engineer's entry unless Application confirms
                # that the variable command was committed successfully.
                self._variable_name.clear()
                self._variable_initial.clear()
        except Exception as exc:
            self._status.setText(f"Variable rejected: {exc}")

    def _remove_variable_clicked(self) -> None:
        row = self._variables.currentRow()
        item = self._variables.item(row, 0) if row >= 0 else None
        variable_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if variable_id:
            self._execute(RemoveFBDVariable(variable_id=str(variable_id)))

    def _refresh_variable_owners(self, *_args: Any) -> None:
        scope = str(self._variable_scope.currentData() or "program")
        self._variable_owner.clear()
        if scope == "page":
            for page in self._pages:
                self._variable_owner.addItem(page.name, page.page_id)
        elif scope == "local":
            for page in self._pages:
                for node in page.nodes:
                    self._variable_owner.addItem(
                        f"{page.name} / {node.instance_name}", node.node_id
                    )
        self._variable_owner.setEnabled(
            scope in {"page", "local"} and self._control_read_model is not None
        )

    def _refresh_binding_ports(self, *_args: Any) -> None:
        self._binding_port.clear()
        page = self._current_page()
        node_id = self._node_selector.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        direction = str(self._binding_direction.currentData() or "input")
        ports = node.input_ports if node is not None and direction == "input" else (
            node.output_ports if node is not None else {}
        )
        bindings = node.input_bindings if node is not None and direction == "input" else (
            node.output_bindings if node is not None else {}
        )
        for name, data_type in ports.items():
            variable_id = bindings.get(name)
            suffix = f" [{data_type}; bound]" if variable_id else f" [{data_type}]"
            self._binding_port.addItem(name + suffix, name)

    def _refresh_binding_choices(self, *_args: Any) -> None:
        self._refresh_binding_ports()
        self._binding_variable.clear()
        page = self._current_page()
        node_id = self._node_selector.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        if self._read_model is None or node is None:
            return
        for variable in self._read_model.variables:
            if variable.scope in {"global", "program"}:
                visible = True
            elif variable.scope == "page":
                visible = variable.scope_owner_id == page.page_id
            else:
                visible = variable.scope_owner_id == node.node_id
            if visible:
                self._binding_variable.addItem(
                    f"{variable.name} : {variable.data_type}", variable.variable_id
                )

    def _binding_update(self, *, bind: bool) -> None:
        page = self._current_page()
        node_id = self._node_selector.currentData()
        node = next((item for item in page.nodes if item.node_id == node_id), None) if page else None
        port = self._binding_port.currentData()
        variable_id = self._binding_variable.currentData()
        if page is None or node is None or not port:
            self._status.setText("Select a function-block instance and declared port.")
            return
        direction = str(self._binding_direction.currentData() or "input")
        binding_name = "input_bindings" if direction == "input" else "output_bindings"
        bindings = dict(getattr(node, binding_name))
        if bind:
            variable = next(
                (item for item in self._read_model.variables if item.variable_id == variable_id),
                None,
            ) if self._read_model is not None else None
            if variable is None:
                self._status.setText("Select a visible program/page/local variable.")
                return
            expected_type = (
                node.input_ports.get(str(port)) if direction == "input"
                else node.output_ports.get(str(port))
            )
            if variable.data_type != expected_type:
                self._status.setText(
                    f"Binding rejected: {variable.data_type} variable cannot bind to {expected_type} port."
                )
                return
            bindings[str(port)] = variable.variable_id
        else:
            if str(port) not in bindings:
                self._status.setText("Selected port has no variable binding.")
                return
            del bindings[str(port)]
        input_bindings = bindings if direction == "input" else dict(node.input_bindings)
        output_bindings = bindings if direction == "output" else dict(node.output_bindings)
        updated = FBDNode(
            node_id=node.node_id,
            function_block_type=node.function_block_type,
            instance_name=node.instance_name,
            x=node.x,
            y=node.y,
            parameters=dict(node.parameters),
            input_bindings=input_bindings,
            output_bindings=output_bindings,
            input_ports=dict(node.input_ports),
            output_ports=dict(node.output_ports),
            definition_version=node.definition_version,
        )
        self._execute(UpsertFBDNode(page_id=page.page_id, node=updated.to_dict()))

    def _bind_variable_clicked(self) -> None:
        self._binding_update(bind=True)

    def _unbind_variable_clicked(self) -> None:
        self._binding_update(bind=False)

    def _project_variables(self) -> None:
        variables = tuple(self._read_model.variables) if self._read_model is not None else ()
        self._variables.setRowCount(len(variables))
        for row, variable in enumerate(variables):
            flags = ", ".join(
                name for name, enabled in (("RETAIN", variable.retain), ("CONSTANT", variable.constant))
                if enabled
            )
            values = (
                variable.name, variable.data_type, variable.scope,
                variable.scope_owner_id or "—",
                "" if variable.initial_value is None else str(variable.initial_value),
                flags or "—",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, variable.variable_id)
                self._variables.setItem(row, column, item)
        self._variables.resizeColumnsToContents()
        self._refresh_variable_owners()
        self._refresh_binding_choices()

    def _canvas_node_position_committed(
        self, node_id: str, x: float, y: float
    ) -> None:
        """Persist a completed canvas drag through the Application command boundary."""
        read_model = self._read_model
        page_id = self._canvas.page_id
        document_id = getattr(read_model, "document_id", None)
        if not document_id or not page_id:
            self._status.setText("FBD node movement rejected: active document identity is unavailable.")
            if read_model is not None and page_id:
                self._canvas.project(read_model, page_id)
            return
        self._execute(SetFBDNodePosition(
            document_id=str(document_id),
            page_id=str(page_id),
            node_id=str(node_id),
            x=x,
            y=y,
        ), refresh=False)
        # Do not clear the scene while Qt is dispatching the item's mouse-release
        # event. Reproject on the next event-loop turn, whether commit succeeded or
        # failed, so geometry and connection routes return to Application truth.
        QTimer.singleShot(0, self._refresh_after_canvas_drag)

    def _refresh_after_canvas_drag(self) -> None:
        try:
            self.project(self._application.read_control())
        except Exception as exc:
            self._status.setText(f"FBD canvas refresh failed: {exc}")

    def _page_changed(self, index: int) -> None:
        if 0 <= index < len(self._pages):
            self._project_page(index)
            self._refresh_node_choices()
            self._refresh_connection_choices()

    def _project_page(self, index: int) -> None:
        page = self._pages[index]
        self._canvas.project(self._read_model, page.page_id)
        self._view.fit_content()

    def _set_zoom_level(self, level: float) -> None:
        """Project the canonical FBD canvas scale as a percentage."""
        self._zoom_label.setText(
            f"Canvas zoom: {int(round(float(level) * 100.0))}%"
        )

    def dispose(self) -> None:
        """Release the shared viewport navigation bindings."""
        self._view.navigation_controller.remove_zoom_changed_listener(
            self._zoom_changed_listener
        )
        self._canvas.set_position_committed_handler(None)
        self._view.dispose()


__all__ = ["FBDWorkspaceView"]
