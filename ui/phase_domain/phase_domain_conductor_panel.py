"""Properties-inspector workflow for explicit phase-domain conductor authoring."""
from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

from core.network.phase_domain_conductor_network import (
    PhaseDomainConnection,
    PhaseDomainConnectionKind,
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
)
from ui.styling import resolve_style_tokens
from ui.core.qt import (
    QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QLineEdit, QPushButton, QTabWidget,
    QVBoxLayout, QWidget, Qt,
)
from ui.phase_domain.phase_domain_conductor_editor import PhaseDomainConductorEditorSession
from ui.projection.projection_state import active_project_activation_scope, is_project_activation_current


class PhaseDomainConductorPanel(QWidget):
    """Inspect, create and remove explicit physical-conductor graph records."""

    _CONDUCTOR_ROLES = ("A", "B", "C", "N", "PE", "SHIELD", "PILOT", "OTHER", "EARTH")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("PhaseDomainConductorInspector")
        self.setAccessibleName("Phase-domain physical conductor inspector")
        self.setAccessibleDescription(
            "Inspect and author explicit physical-conductor graph nodes and impedance-bearing segments. "
            "Project activation and Application/Core validation govern all edits."
        )
        self._session: PhaseDomainConductorEditorSession | None = None
        self._application: Any | None = None
        self._project_scope: tuple[str, int] | None = None
        self._terminal_references: tuple[Any, ...] = ()
        self._editing_node_id: str | None = None
        self._editing_connection_id: str | None = None

        self._tabs = QTabWidget(self)
        self._tabs.setAccessibleName("Phase-domain conductor workflow tabs")
        self._tabs.setAccessibleDescription("Navigate the physical-conductor graph overview, node authoring and segment authoring.")
        self._tabs.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._overview_tab = QWidget(self)
        overview = QVBoxLayout(self._overview_tab)
        self._status = QLabel("Bind an active project to inspect physical conductors.", self)
        self._status.setWordWrap(True)
        self._records = QListWidget(self)
        self._records.setObjectName("PhaseDomainConductorRecords")
        self._records.currentItemChanged.connect(self._on_selection_changed)
        self._details = QLabel("Select a physical conductor node or segment.", self)
        self._details.setWordWrap(True)
        self._refresh_button = QPushButton("Refresh physical conductors", self)
        self._refresh_button.clicked.connect(self.refresh)
        self._edit_button = QPushButton("Edit selected record", self)
        self._edit_button.setEnabled(False)
        self._edit_button.clicked.connect(self.load_selected_for_edit)
        self._remove_button = QPushButton("Remove selected record", self)
        self._remove_button.setEnabled(False)
        self._remove_button.clicked.connect(self.remove_selected)
        for widget, name, description in (
            (self._status, "Phase-domain project and operation status", "Reports active project binding, topology revision and Application operation feedback."),
            (self._records, "Phase-domain conductor graph records", "Browse canonical physical-conductor nodes and impedance-bearing connections by stable record identity."),
            (self._details, "Selected phase-domain record details", "Read the selected node or segment's engineering identity, terminal references, impedance and service state."),
            (self._refresh_button, "Refresh physical conductor graph", "Reload the graph from the active Application read model."),
            (self._edit_button, "Edit selected physical conductor record", "Load the selected canonical node or segment into its corresponding authoring tab."),
            (self._remove_button, "Remove selected physical conductor record", "Request removal through the bound editor session after project activation validation."),
        ):
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
            if widget is not self._status and widget is not self._details:
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        overview.addWidget(QLabel("Phase-domain physical conductors", self))
        overview.addWidget(self._status)
        overview.addWidget(self._records)
        overview.addWidget(self._details)
        overview.addWidget(self._refresh_button)
        overview.addWidget(self._edit_button)
        overview.addWidget(self._remove_button)

        self._node_tab = self._build_node_tab()
        self._segment_tab = self._build_segment_tab()
        self._tabs.addTab(self._overview_tab, "Graph")
        self._tabs.addTab(self._node_tab, "Add Node")
        self._tabs.addTab(self._segment_tab, "Add Segment")
        overview_order = (self._records, self._refresh_button, self._edit_button, self._remove_button)
        node_order = (
            self._node_id, self._node_kind, self._conductor_role, self._conductor_id,
            self._bus_id, self._terminal, self._source_reference,
            self._preview_node_button, self._create_node_button, self._update_node_button,
        )
        segment_order = (
            self._connection_id, self._connection_kind, self._from_node, self._to_node,
            self._resistance, self._reactance, self._in_service, self._connection_source,
            self._preview_segment_button, self._create_segment_button, self._update_segment_button,
        )
        for order in (overview_order, node_order, segment_order):
            for previous, current in zip(order, order[1:]):
                QWidget.setTabOrder(previous, current)
        tokens = resolve_style_tokens()
        root = QVBoxLayout(self)
        root.setContentsMargins(0, tokens.space_xs_px, 0, tokens.space_xs_px)
        root.addWidget(self._tabs)

    @staticmethod
    def _add_form_row(form: QFormLayout, title: str, control: QWidget, parent: QWidget) -> QLabel:
        label = QLabel(title, parent)
        form.addRow(label, control)
        return label

    @staticmethod
    def _reset_combo(combo: QComboBox, entries: tuple[tuple[str, Any], ...]) -> None:
        combo.blockSignals(True)
        combo.clear()
        combo.addItem("Select…", None)
        for label, value in entries:
            combo.addItem(label, value)
        combo.setCurrentIndex(0)
        combo.blockSignals(False)

    def _build_node_tab(self) -> QWidget:
        tab = QWidget(self)
        root = QVBoxLayout(tab)
        group = QGroupBox("Create physical-conductor node", tab)
        form = QFormLayout(group)
        self._node_id = QLineEdit(group)
        self._node_kind = QComboBox(group)
        self._reset_combo(self._node_kind, tuple((kind.value, kind.value) for kind in PhaseDomainNodeKind))
        self._conductor_role = QComboBox(group)
        self._reset_combo(self._conductor_role, tuple((role, role) for role in self._CONDUCTOR_ROLES))
        self._conductor_id = QLineEdit(group)
        self._bus_id = QComboBox(group)
        self._terminal = QComboBox(group)
        self._source_reference = QLineEdit(group)
        self._source_reference.setPlaceholderText("Optional drawing, schedule or manufacturer reference")
        for widget, name, description in (
            (self._node_id, "Physical conductor node identity", "Enter a unique stable node identity within the active phase-domain graph."),
            (self._node_kind, "Physical conductor node kind", "Select the node's engineering role, such as Bus conductor, equipment terminal, branch terminal, earth or fault node."),
            (self._conductor_role, "Physical conductor phase or role", "Select the conductor designation; allowed roles depend on the selected node kind."),
            (self._conductor_id, "Physical conductor identity", "Enter the identity of the physical conductor represented by this node when required."),
            (self._bus_id, "Canonical Core Bus identity", "Select the existing Core Bus associated with this Bus-conductor node."),
            (self._terminal, "Canonical equipment terminal reference", "Select an exact equipment terminal reference from the active project's terminal catalogue."),
            (self._source_reference, "Node engineering source reference", "Optionally identify the drawing, cable schedule or manufacturer record supporting this node."),
        ):
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._node_id_label = self._add_form_row(form, "Node identity", self._node_id, group)
        self._node_kind_label = self._add_form_row(form, "Node kind", self._node_kind, group)
        self._role_label = self._add_form_row(form, "Conductor role", self._conductor_role, group)
        self._conductor_id_label = self._add_form_row(form, "Physical conductor identity", self._conductor_id, group)
        self._bus_id_label = self._add_form_row(form, "Canonical Bus", self._bus_id, group)
        self._terminal_label = self._add_form_row(form, "Canonical equipment terminal", self._terminal, group)
        self._source_label = self._add_form_row(form, "Source reference", self._source_reference, group)
        self._node_status = QLabel("Choose a node kind and enter its required engineering identity.", group)
        self._node_status.setWordWrap(True)
        self._node_status.setAccessibleName("Physical conductor node validation status")
        self._node_status.setAccessibleDescription("Reports candidate validation and node creation or update results from the editor session.")
        form.addRow(self._node_status)
        actions = QHBoxLayout()
        self._preview_node_button = QPushButton("Validate candidate", group)
        self._preview_node_button.clicked.connect(self.preview_node)
        self._create_node_button = QPushButton("Create node", group)
        self._create_node_button.clicked.connect(self.create_node)
        self._update_node_button = QPushButton("Save node changes", group)
        self._update_node_button.setEnabled(False)
        self._update_node_button.clicked.connect(self.update_node)
        actions.addWidget(self._preview_node_button)
        actions.addWidget(self._create_node_button)
        actions.addWidget(self._update_node_button)
        for widget, description in (
            (self._preview_node_button, "Validate the staged node candidate without creating a graph record."),
            (self._create_node_button, "Create the node through the active Application-backed editor session."),
            (self._update_node_button, "Save changes to the selected existing node through the active Application-backed editor session."),
        ):
            widget.setAccessibleName(widget.text())
            widget.setAccessibleDescription(description)
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        form.addRow(actions)
        root.addWidget(group)
        root.addStretch(1)
        self._node_kind.currentIndexChanged.connect(self._on_node_kind_changed)
        self._on_node_kind_changed()
        return tab

    def _build_segment_tab(self) -> QWidget:
        tab = QWidget(self)
        root = QVBoxLayout(tab)
        group = QGroupBox("Create physical-conductor segment", tab)
        form = QFormLayout(group)
        self._connection_id = QLineEdit(group)
        self._connection_kind = QComboBox(group)
        self._reset_combo(self._connection_kind, tuple((kind.value, kind.value) for kind in PhaseDomainConnectionKind))
        self._from_node = QComboBox(group)
        self._to_node = QComboBox(group)
        self._resistance = QLineEdit(group)
        self._resistance.setPlaceholderText("Required, ohms")
        self._reactance = QLineEdit(group)
        self._reactance.setPlaceholderText("Required, ohms")
        self._in_service = QCheckBox("In service", group)
        self._in_service.setChecked(True)
        self._connection_source = QLineEdit(group)
        self._connection_source.setPlaceholderText("Optional drawing, schedule or manufacturer reference")
        for widget, name, description in (
            (self._connection_id, "Physical conductor segment identity", "Enter a unique stable identity for this phase-domain connection."),
            (self._connection_kind, "Physical conductor connection kind", "Select the engineering connection type represented by this segment."),
            (self._from_node, "Segment source node", "Select the canonical graph node at the from end of this segment."),
            (self._to_node, "Segment destination node", "Select the canonical graph node at the to end of this segment."),
            (self._resistance, "Segment resistance in ohms", "Enter the explicit series resistance in ohms; values are not inferred from SLD geometry."),
            (self._reactance, "Segment reactance in ohms", "Enter the explicit series reactance in ohms; values are not inferred from SLD geometry."),
            (self._in_service, "Segment in-service state", "Set whether this physical-conductor segment is in service."),
            (self._connection_source, "Segment engineering source reference", "Optionally identify the drawing, schedule or manufacturer record supporting this segment."),
        ):
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        form.addRow("Segment identity", self._connection_id)
        form.addRow("Connection kind", self._connection_kind)
        form.addRow("From node", self._from_node)
        form.addRow("To node", self._to_node)
        form.addRow("Resistance (Ω)", self._resistance)
        form.addRow("Reactance (Ω)", self._reactance)
        form.addRow("Service state", self._in_service)
        form.addRow("Source reference", self._connection_source)
        self._segment_status = QLabel(
            "Enter both impedance components explicitly. No electrical values are inferred from SLD geometry.",
            group,
        )
        self._segment_status.setWordWrap(True)
        self._segment_status.setAccessibleName("Physical conductor segment validation status")
        self._segment_status.setAccessibleDescription("Explains explicit impedance requirements and reports candidate validation feedback.")
        form.addRow(self._segment_status)
        actions = QHBoxLayout()
        self._preview_segment_button = QPushButton("Validate candidate", group)
        self._preview_segment_button.clicked.connect(self.preview_connection)
        self._create_segment_button = QPushButton("Create segment", group)
        self._create_segment_button.clicked.connect(self.create_connection)
        self._update_segment_button = QPushButton("Save segment changes", group)
        self._update_segment_button.setEnabled(False)
        self._update_segment_button.clicked.connect(self.update_connection)
        actions.addWidget(self._preview_segment_button)
        actions.addWidget(self._create_segment_button)
        actions.addWidget(self._update_segment_button)
        for widget, description in (
            (self._preview_segment_button, "Validate the staged segment candidate without creating a graph record."),
            (self._create_segment_button, "Create the impedance-bearing segment through the active Application-backed editor session."),
            (self._update_segment_button, "Save changes to the selected existing segment through the active Application-backed editor session."),
        ):
            widget.setAccessibleName(widget.text())
            widget.setAccessibleDescription(description)
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        form.addRow(actions)
        root.addWidget(group)
        root.addStretch(1)
        return tab

    def bind_application(self, application: Any) -> None:
        self._session = PhaseDomainConductorEditorSession(application)
        self._application = application
        self._project_scope = active_project_activation_scope(application)
        self.refresh()

    def _project_scope_is_current(self) -> bool:
        """Return whether this panel still belongs to its originating project activation."""
        return is_project_activation_current(self._application, self._project_scope)

    def _require_current_project_scope(self) -> None:
        if not self._project_scope_is_current():
            raise RuntimeError("Phase-domain edit blocked: originating project activation is no longer active. Rebind the editor to the current project.")

    def clear(self) -> None:
        self._session = None
        self._application = None
        self._project_scope = None
        self._editing_node_id = None
        self._editing_connection_id = None
        self._records.clear()
        self._details.setText("Select a physical conductor node or segment.")
        self._edit_button.setEnabled(False)
        self._remove_button.setEnabled(False)
        self._update_node_button.setEnabled(False)
        self._update_segment_button.setEnabled(False)
        self._status.setText("No active project is available.")

    def _on_node_kind_changed(self, *_args: Any) -> None:
        raw = self._node_kind.currentData()
        if raw is None:
            kind = None
        else:
            kind = PhaseDomainNodeKind(str(raw))
        bus_required = kind is PhaseDomainNodeKind.BUS_CONDUCTOR
        terminal_required = kind in {
            PhaseDomainNodeKind.BRANCH_TERMINAL,
            PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        }
        conductor_required = kind not in {
            PhaseDomainNodeKind.EARTH_NODE,
            PhaseDomainNodeKind.EARTH_REFERENCE,
            PhaseDomainNodeKind.FAULT_NODE,
            None,
        }
        self._bus_id_label.setVisible(bus_required)
        self._bus_id.setVisible(bus_required)
        self._terminal_label.setVisible(terminal_required)
        self._terminal.setVisible(terminal_required)
        self._conductor_id_label.setVisible(conductor_required)
        self._conductor_id.setVisible(conductor_required)
        forced_role = (
            "EARTH" if kind in {PhaseDomainNodeKind.EARTH_NODE, PhaseDomainNodeKind.EARTH_REFERENCE}
            else "OTHER" if kind is PhaseDomainNodeKind.FAULT_NODE
            else None
        )
        allowed_roles = (
            ("EARTH",) if forced_role == "EARTH"
            else ("OTHER",) if forced_role == "OTHER"
            else tuple(role for role in self._CONDUCTOR_ROLES if role != "EARTH")
        )
        previous_role = self._conductor_role.currentData()
        self._reset_combo(
            self._conductor_role,
            tuple((role, role) for role in allowed_roles),
        )
        if forced_role is not None:
            index = self._conductor_role.findData(forced_role)
            if index >= 0:
                self._conductor_role.setCurrentIndex(index)
        elif previous_role in allowed_roles:
            index = self._conductor_role.findData(previous_role)
            if index >= 0:
                self._conductor_role.setCurrentIndex(index)
        self._conductor_role.setEnabled(forced_role is None)

    def _build_node(self) -> PhaseDomainConductorNode:
        if self._session is None:
            raise RuntimeError("No active Application is bound to the phase-domain editor.")
        node_id = self._node_id.text().strip()
        kind_value = self._node_kind.currentData()
        role_value = self._conductor_role.currentData()
        if not node_id or kind_value is None or role_value is None:
            raise ValueError("Node identity, node kind and conductor role are required.")
        kind = PhaseDomainNodeKind(str(kind_value))
        role = str(role_value)
        conductor_id = self._conductor_id.text().strip() or None
        equipment_id = terminal_role = bus_id = None
        topology_reference = None
        if kind is PhaseDomainNodeKind.BUS_CONDUCTOR:
            bus_id = self._bus_id.currentData()
            if not bus_id:
                raise ValueError("Select an existing canonical Bus.")
        elif kind in {PhaseDomainNodeKind.BRANCH_TERMINAL, PhaseDomainNodeKind.EQUIPMENT_TERMINAL}:
            index = self._terminal.currentData()
            if not isinstance(index, int) or not 0 <= index < len(self._terminal_references):
                raise ValueError("Select an existing canonical equipment terminal.")
            topology_reference = self._terminal_references[index]
            terminal_reference = topology_reference.terminal_reference
            equipment_id = terminal_reference.object_id
            terminal_role = terminal_reference.terminal_role
        if kind not in {
            PhaseDomainNodeKind.EARTH_NODE,
            PhaseDomainNodeKind.EARTH_REFERENCE,
            PhaseDomainNodeKind.FAULT_NODE,
        } and not conductor_id:
            raise ValueError("Physical conductor identity is required for this node kind.")
        node = PhaseDomainConductorNode(
            node_id=node_id,
            kind=kind,
            conductor_role=role,
            conductor_id=conductor_id,
            equipment_id=equipment_id,
            terminal_role=terminal_role,
            bus_id=bus_id,
            source_reference=self._source_reference.text().strip() or None,
            topology_reference=topology_reference,
        )
        if self._editing_node_id == node_id:
            graph = self._session.snapshot()
            previous = next((item for item in graph.nodes if item.node_id == node_id), None)
            if previous is None:
                raise KeyError(f"Phase-domain node no longer exists: {node_id}")
            if previous.bus_id is not None and previous.bus_id != node.bus_id:
                raise ValueError("Bus attachment identity is immutable in this editor; create a new node for another Bus attachment.")
            if previous.topology_reference is not None and previous.bus_id == node.bus_id:
                node = replace(node, topology_reference=previous.topology_reference)
        return node

    def preview_node(self) -> None:
        try:
            candidate = self._session.preview_node(self._build_node())  # type: ignore[union-attr]
            self._node_status.setText(
                f"Candidate graph is structurally valid at topology revision {candidate.topology_revision}. "
                "Core ownership and physical-inventory checks are repeated at commit."
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._node_status.setText(f"Candidate rejected: {exc}")

    def create_node(self) -> None:
        try:
            self._require_current_project_scope()
            node = self._build_node()
            self._require_current_project_scope()
            result = self._session.commit_node(node)  # type: ignore[union-attr]
            self._node_status.setText(result.message if result.success else f"Creation rejected: {result.message}")
            if result.success:
                self._node_id.clear()
                self._conductor_id.clear()
                self._source_reference.clear()
                self.refresh()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._node_status.setText(f"Creation rejected: {exc}")

    def update_node(self) -> None:
        try:
            if self._editing_node_id is None:
                raise RuntimeError("Load an existing node before saving changes.")
            self._require_current_project_scope()
            node = self._build_node()
            candidate = self._session.preview_updated_node(node)
            self._node_status.setText(
                f"Replacement candidate is structurally valid at topology revision {candidate.topology_revision}."
            )
            self._require_current_project_scope()
            result = self._session.commit_updated_node(node)
            self._node_status.setText(result.message if result.success else f"Update rejected: {result.message}")
            if result.success:
                self._editing_node_id = None
                self._update_node_button.setEnabled(False)
                self._node_id.setEnabled(True)
                self._create_node_button.setEnabled(True)
                self.refresh()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._node_status.setText(f"Update rejected: {exc}")

    def _build_connection(self) -> PhaseDomainConnection:
        if self._session is None:
            raise RuntimeError("No active Application is bound to the phase-domain editor.")
        connection_id = self._connection_id.text().strip()
        kind_value = self._connection_kind.currentData()
        from_node = self._from_node.currentData()
        to_node = self._to_node.currentData()
        if not connection_id or kind_value is None or not from_node or not to_node:
            raise ValueError("Segment identity, connection kind, source node and target node are required.")
        resistance_text = self._resistance.text().strip()
        reactance_text = self._reactance.text().strip()
        if not resistance_text or not reactance_text:
            raise ValueError("Resistance and reactance must both be entered explicitly in ohms.")
        resistance, reactance = float(resistance_text), float(reactance_text)
        if not math.isfinite(resistance) or not math.isfinite(reactance):
            raise ValueError("Impedance values must be finite.")
        if resistance < 0:
            raise ValueError("Resistance cannot be negative.")
        return PhaseDomainConnection(
            connection_id=connection_id,
            kind=PhaseDomainConnectionKind(str(kind_value)),
            from_node_id=str(from_node),
            to_node_id=str(to_node),
            impedance_ohm=complex(resistance, reactance),
            in_service=self._in_service.isChecked(),
            source_reference=self._connection_source.text().strip() or None,
        )

    def preview_connection(self) -> None:
        try:
            candidate = self._session.preview_connection(self._build_connection())  # type: ignore[union-attr]
            self._segment_status.setText(
                f"Candidate graph is structurally valid at topology revision {candidate.topology_revision}. "
                "Core node/connection and grounding checks are repeated at commit."
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._segment_status.setText(f"Candidate rejected: {exc}")

    def create_connection(self) -> None:
        try:
            self._require_current_project_scope()
            connection = self._build_connection()
            self._require_current_project_scope()
            result = self._session.commit_connection(connection)  # type: ignore[union-attr]
            self._segment_status.setText(result.message if result.success else f"Creation rejected: {result.message}")
            if result.success:
                self._connection_id.clear()
                self._resistance.clear()
                self._reactance.clear()
                self._connection_source.clear()
                self.refresh()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._segment_status.setText(f"Creation rejected: {exc}")

    def update_connection(self) -> None:
        try:
            if self._editing_connection_id is None:
                raise RuntimeError("Load an existing segment before saving changes.")
            self._require_current_project_scope()
            connection = self._build_connection()
            candidate = self._session.preview_updated_connection(connection)
            self._segment_status.setText(
                f"Replacement candidate is structurally valid at topology revision {candidate.topology_revision}."
            )
            self._require_current_project_scope()
            result = self._session.commit_updated_connection(connection)
            self._segment_status.setText(result.message if result.success else f"Update rejected: {result.message}")
            if result.success:
                self._editing_connection_id = None
                self._update_segment_button.setEnabled(False)
                self._connection_id.setEnabled(True)
                self._create_segment_button.setEnabled(True)
                self.refresh()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._segment_status.setText(f"Update rejected: {exc}")

    def refresh(self) -> None:
        session = self._session
        if session is None:
            self._status.setText("Bind an active project to inspect physical conductors.")
            return
        if not self._project_scope_is_current():
            self._records.clear()
            self._details.setText("Select a physical conductor node or segment.")
            self._edit_button.setEnabled(False)
            self._remove_button.setEnabled(False)
            self._update_node_button.setEnabled(False)
            self._update_segment_button.setEnabled(False)
            self._status.setText("Physical conductor view blocked: the originating project activation is no longer active. Rebind the editor.")
            return
        try:
            graph = session.snapshot()
            catalog = session.endpoint_catalog()
        except (RuntimeError, TypeError, ValueError) as exc:
            self._records.clear()
            self._details.setText("Select a physical conductor node or segment.")
            self._edit_button.setEnabled(False)
            self._remove_button.setEnabled(False)
            self._status.setText(f"Physical conductor graph unavailable: {exc}")
            return

        selected = self._records.currentItem()
        selected_key = selected.data(Qt.UserRole) if selected is not None else None
        self._records.clear()
        for node in graph.nodes:
            label = (
                f"NODE · {node.node_id} · {node.kind.value} · {node.conductor_role}"
                f" · conductor={node.conductor_id or '—'}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, ("node", node.node_id))
            item.setToolTip(
                f"Equipment: {node.equipment_id or '—'} | Terminal: {node.terminal_role or '—'}"
                f" | Bus: {node.bus_id or '—'} | Source: {node.source_reference or '—'}"
            )
            self._records.addItem(item)
        for edge in graph.connections:
            impedance = edge.impedance_ohm
            label = (
                f"SEGMENT · {edge.connection_id} · {edge.kind.value}"
                f" · {edge.from_node_id} → {edge.to_node_id}"
            )
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, ("connection", edge.connection_id))
            item.setToolTip(
                f"Impedance: {impedance.real:g} + j{impedance.imag:g} Ω"
                f" | In service: {edge.in_service}"
                f" | Source: {edge.source_reference or '—'}"
            )
            self._records.addItem(item)
        self._status.setText(
            f"Project {graph.project_id} · {len(graph.nodes)} nodes · "
            f"{len(graph.connections)} segments · topology revision {graph.topology_revision}"
        )
        self._terminal_references = tuple(catalog.terminal_references)
        self._reset_combo(
            self._terminal,
            tuple(
                (
                    f"{ref.terminal_reference.equipment_type.value} · "
                    f"{ref.terminal_reference.object_id} / {ref.terminal_reference.terminal_role}",
                    index,
                )
                for index, ref in enumerate(self._terminal_references)
            ),
        )
        self._reset_combo(self._bus_id, tuple((bus_id, bus_id) for bus_id in catalog.bus_ids))
        node_entries = tuple((f"{node.node_id} · {node.conductor_role}", node.node_id) for node in graph.nodes)
        self._reset_combo(self._from_node, node_entries)
        self._reset_combo(self._to_node, node_entries)
        if self._records.count() == 0:
            self._details.setText("No phase-domain nodes or segments have been authored.")
        if selected_key is not None:
            for index in range(self._records.count()):
                item = self._records.item(index)
                if item.data(Qt.UserRole) == selected_key:
                    self._records.setCurrentItem(item)
                    break
        self._on_selection_changed(self._records.currentItem(), None)

    def _on_selection_changed(self, current: QListWidgetItem | None, _previous: QListWidgetItem | None) -> None:
        session = self._session
        if current is None or session is None:
            self._details.setText("Select a physical conductor node or segment.")
            self._edit_button.setEnabled(False)
            self._remove_button.setEnabled(False)
            return
        record_type, record_id = current.data(Qt.UserRole)
        try:
            graph = session.snapshot()
            if record_type == "node":
                node = next(item for item in graph.nodes if item.node_id == record_id)
                session.select_node(record_id)
                self._details.setText(
                    f"Node {node.node_id}\nKind: {node.kind.value}\nRole: {node.conductor_role}"
                    f"\nConductor: {node.conductor_id or '—'}\nEquipment: {node.equipment_id or '—'}"
                    f"\nTerminal: {node.terminal_role or '—'}\nBus: {node.bus_id or '—'}"
                    f"\nTopology reference: {node.topology_reference or '—'}"
                )
            else:
                edge = next(item for item in graph.connections if item.connection_id == record_id)
                session.select_connection(record_id)
                self._details.setText(
                    f"Segment {edge.connection_id}\nKind: {edge.kind.value}"
                    f"\nFrom: {edge.from_node_id}\nTo: {edge.to_node_id}"
                    f"\nImpedance: {edge.impedance_ohm.real:g} + j{edge.impedance_ohm.imag:g} Ω"
                    f"\nIn service: {edge.in_service}\nSource: {edge.source_reference or '—'}"
                )
            self._edit_button.setEnabled(True)
            self._remove_button.setEnabled(True)
        except (KeyError, RuntimeError, StopIteration, TypeError, ValueError) as exc:
            self._details.setText(f"Selection is stale or unavailable: {exc}")
            self._edit_button.setEnabled(False)
            self._remove_button.setEnabled(False)

    def select_record(self, record_type: str, record_id: str) -> bool:
        """Select one exact Core graph record from an external SLD hit."""
        if record_type not in {"node", "connection"}:
            raise ValueError("record_type must be 'node' or 'connection'.")
        if not isinstance(record_id, str) or not record_id.strip():
            raise ValueError("record_id must be a non-empty string.")
        self.refresh()
        identity = (record_type, record_id)
        for index in range(self._records.count()):
            item = self._records.item(index)
            if item.data(Qt.UserRole) == identity:
                self._records.setCurrentItem(item)
                return True
        self.clear_selection()
        return False

    def clear_selection(self) -> None:
        """Clear the inspector and editor-session transient record selection."""
        session = self._session
        if session is not None:
            session.select_node(None)
        self._records.setCurrentRow(-1)
        self._records.clearSelection()
        self._on_selection_changed(None, None)

    def load_selected_for_edit(self) -> None:
        current = self._records.currentItem()
        if current is None or self._session is None:
            return
        record_type, record_id = current.data(Qt.UserRole)
        try:
            graph = self._session.snapshot()
            if record_type == "node":
                node = next(item for item in graph.nodes if item.node_id == record_id)
                self._editing_node_id = node.node_id
                self._editing_connection_id = None
                self._node_id.setText(node.node_id)
                self._node_id.setEnabled(False)
                self._node_kind.setCurrentIndex(max(0, self._node_kind.findData(node.kind.value)))
                self._conductor_role.setCurrentIndex(max(0, self._conductor_role.findData(node.conductor_role)))
                self._conductor_id.setText(node.conductor_id or "")
                if node.bus_id is not None:
                    self._bus_id.setCurrentIndex(self._bus_id.findData(node.bus_id))
                if node.equipment_id is not None and node.terminal_role is not None:
                    index = next((
                        i for i, ref in enumerate(self._terminal_references)
                        if ref.terminal_reference.object_id == node.equipment_id
                        and ref.terminal_reference.terminal_role == node.terminal_role
                    ), -1)
                    self._terminal.setCurrentIndex(index + 1 if index >= 0 else 0)
                self._source_reference.setText(node.source_reference or "")
                self._update_node_button.setEnabled(True)
                self._create_node_button.setEnabled(False)
                self._tabs.setCurrentIndex(1)
            else:
                edge = next(item for item in graph.connections if item.connection_id == record_id)
                self._editing_connection_id = edge.connection_id
                self._editing_node_id = None
                self._connection_id.setText(edge.connection_id)
                self._connection_id.setEnabled(False)
                self._connection_kind.setCurrentIndex(max(0, self._connection_kind.findData(edge.kind.value)))
                self._from_node.setCurrentIndex(self._from_node.findData(edge.from_node_id))
                self._to_node.setCurrentIndex(self._to_node.findData(edge.to_node_id))
                self._resistance.setText(f"{edge.impedance_ohm.real:g}")
                self._reactance.setText(f"{edge.impedance_ohm.imag:g}")
                self._in_service.setChecked(edge.in_service)
                self._connection_source.setText(edge.source_reference or "")
                self._update_segment_button.setEnabled(True)
                self._create_segment_button.setEnabled(False)
                self._tabs.setCurrentIndex(2)
        except (KeyError, StopIteration, TypeError, ValueError) as exc:
            self._status.setText(f"Cannot load selected record for editing: {exc}")

    def remove_selected(self) -> None:
        session = self._session
        if session is None:
            return
        try:
            self._require_current_project_scope()
            result = session.remove_selected()
            self._status.setText(result.message if result.success else f"Removal rejected: {result.message}")
            self.refresh()
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._status.setText(f"Removal rejected: {exc}")


__all__ = ["PhaseDomainConductorPanel"]
