"""Read-model based Control Inspector.
Author: Subhendu Mishra

Persistent changes are routed through immutable Application commands.
"""

from __future__ import annotations

import math
from uuid import uuid4
from typing import Any

from ui.core.qt import (
    QComboBox, QFormLayout, QHBoxLayout, QLabel, QListWidget, QPushButton,
    QVBoxLayout, QWidget, Qt, QLineEdit, QScrollArea, QTabWidget, QFrame,
)
from core.application.errors import ApplicationError
from core.control.component_capabilities import control_component_capability
from ui.instrumentation_wiring_provenance import instrumentation_wiring_provenance_lines
from core.application.commands.control_commands import (
    AddControlActionBinding,
    AddControlInterlock,
    RemoveControlInterlock,
    RemoveControlActionBinding,
    UpdateControlActionBinding,
    UpdateControlComponent,
    SetControlSignalMapping,
)
from core.application.control_signal_mapping import (
    ControlSignalBinding, ControlSignalDestination, ControlSignalMapping, ControlSignalSource,
)


_ACTIONS = {
    "breaker": ("trip", "open", "close", "put_in_service", "take_out_of_service"),
    "switch": ("open", "close", "put_in_service", "take_out_of_service"),
    "disconnector": ("open", "close", "put_in_service", "take_out_of_service"),
    "fuse": ("trip", "blow", "reset", "put_in_service", "take_out_of_service"),
    "motor": ("start", "stop", "put_in_service", "take_out_of_service"),
}


class ControlInspector(QWidget):
    def __init__(self, *, application: Any, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("ControlInspector")
        self._application = application
        self._editing_enabled = True
        self._selected_id: str | None = None
        self._selected_instance_id: str | None = None
        self._selected_type: str | None = None
        self._configuration_fields: dict[str, tuple[str, QWidget]] = {}
        self._required_configuration_fields: set[str] = set()
        self._component_label = QLabel("Component: None", self)
        self._configuration_label = QLabel("", self)
        self._rung_label = QLabel("Rung: None", self)
        self._mode_label = QLabel("", self)
        self._configuration_editor = QWidget(self)
        self._configuration_form = QFormLayout(self._configuration_editor)
        self._apply = QPushButton("Apply Configuration", self)
        self._apply.clicked.connect(lambda _checked=False: self._apply_configuration())
        self._outputs = QListWidget(self)
        self._targets = QListWidget(self)
        self._actions = QListWidget(self)
        self._targets.currentItemChanged.connect(lambda *_: self._refresh_action_choices())
        self._bind_button = QPushButton("Create Action Binding", self)
        self._bind_button.clicked.connect(lambda _checked=False: self._create_action_binding())
        self._interlocks = QListWidget(self)
        self._interlocks.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self._interlocks.currentItemChanged.connect(lambda *_: self._refresh_interlock_remove_state())
        self._interlock_button = QPushButton("Create Interlock", self)
        self._interlock_button.clicked.connect(lambda _checked=False: self._create_interlock())
        self._remove_interlock_button = QPushButton("Remove Selected Interlock", self)
        self._remove_interlock_button.clicked.connect(lambda _checked=False: self._remove_interlock())
        self._signal_sources = QListWidget(self)
        self._signal_inputs = QListWidget(self)
        self._signal_inputs.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self._signal_actions = QListWidget(self)
        self._remove_action_binding_button = QPushButton("Remove Selected Action Binding", self)
        self._remove_action_binding_button.clicked.connect(
            lambda _checked=False: self._remove_action_binding()
        )
        self._update_action_binding_button = QPushButton(
            "Update Selected Action Binding from Choices", self
        )
        self._update_action_binding_button.clicked.connect(
            lambda _checked=False: self._update_action_binding()
        )
        self._signal_actions.currentItemChanged.connect(
            lambda *_: self._refresh_action_binding_edit_state()
        )
        self._signal_bindings = QListWidget(self)
        self._signal_status = QLabel("Signal mapping: select a source, Control input and action binding.", self)
        self._wiring_provenance = QListWidget(self)
        self._instrumentation_navigator: Any | None = None
        self._locate_wiring_button = QPushButton("Locate physical wiring in SLD", self)
        self._locate_wiring_button.setEnabled(False)
        self._locate_wiring_status = QLabel("", self)
        self._locate_wiring_button.clicked.connect(
            lambda _checked=False: self._locate_selected_wiring()
        )
        self._add_signal_binding_button = QPushButton("Add / Update Engineering Signal Binding", self)
        self._add_signal_binding_button.clicked.connect(lambda _checked=False: self._add_signal_binding())
        self._remove_signal_binding_button = QPushButton("Remove Selected Signal Binding", self)
        self._remove_signal_binding_button.clicked.connect(lambda _checked=False: self._remove_signal_binding())

        self.setAccessibleName("Control Inspector")
        self.setAccessibleDescription(
            "Inspect the selected Control component, edit its configuration, manage action "
            "bindings and interlocks, map engineering signals, and locate physical wiring."
        )
        accessible_controls = (
            (self._component_label, "Selected Control component", "Displays the selected component identity."),
            (self._configuration_label, "Control configuration summary", "Displays the selected component configuration state."),
            (self._rung_label, "Selected Control rung", "Displays the selected ladder rung identity."),
            (self._mode_label, "Control Inspector mode", "Displays whether the Inspector is in an editable or read-only state."),
            (self._apply, "Apply Control configuration", "Submits configuration changes through the Application command boundary."),
            (self._outputs, "Control logic outputs", "Lists the selected component's projected logic outputs."),
            (self._targets, "Control action targets", "Lists canonical action targets available to the selected component."),
            (self._actions, "Control actions", "Lists actions available for the selected action target."),
            (self._bind_button, "Create Control action binding", "Creates an action binding through the Application command boundary."),
            (self._interlocks, "Control action interlocks", "Lists interlocks associated with the selected component."),
            (self._interlock_button, "Create Control interlock", "Creates an interlock for the selected component."),
            (self._remove_interlock_button, "Remove selected Control interlock", "Removes the selected interlock through the Application command boundary."),
            (self._signal_sources, "Engineering signal sources", "Lists available project engineering signal sources."),
            (self._signal_inputs, "Selected Control component inputs", "Lists signal inputs on the selected Control component."),
            (self._signal_actions, "Control action and interlock destinations", "Lists valid action and interlock destinations for signal mapping."),
            (self._remove_action_binding_button, "Remove selected action binding", "Removes the selected Control action binding."),
            (self._update_action_binding_button, "Update selected action binding", "Updates the selected action binding from the current choices."),
            (self._signal_bindings, "Project engineering signal bindings", "Lists persisted project signal-to-Control mappings."),
            (self._add_signal_binding_button, "Add or update engineering signal binding", "Persists the selected engineering signal mapping."),
            (self._remove_signal_binding_button, "Remove selected engineering signal binding", "Removes the selected project signal mapping."),
            (self._signal_status, "Engineering signal mapping status", "Reports signal mapping validation and command outcomes."),
            (self._wiring_provenance, "Selected component physical wiring provenance", "Lists authoritative instrumentation wiring provenance for this component."),
            (self._locate_wiring_button, "Locate physical wiring in SLD", "Navigates to the exact physical wiring target when its provenance is current and unambiguous."),
            (self._locate_wiring_status, "Physical wiring navigation status", "Reports whether the physical wiring target can be located."),
        )
        for widget, name, description in accessible_controls:
            widget.setAccessibleName(name)
            widget.setAccessibleDescription(description)
            if isinstance(widget, (QListWidget, QPushButton)):
                widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        root = QVBoxLayout(self)
        heading = QLabel("Control Inspector", self)
        heading.setAccessibleName("Control Inspector heading")
        heading.setAccessibleDescription("Inspector for the currently selected Control component.")
        root.addWidget(heading)

        self._sections = QTabWidget(self)
        self._sections.setObjectName("ControlInspectorSections")
        self._sections.setAccessibleName("Control Inspector engineering sections")
        self._sections.setAccessibleDescription(
            "Organized component configuration, logic, actions, signal mappings and diagnostics."
        )

        def add_section(title: str, accessible_name: str) -> QVBoxLayout:
            page = QWidget(self._sections)
            page.setObjectName(f"ControlInspector{accessible_name}")
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(8, 8, 8, 8)
            page_layout.setSpacing(6)
            scroll = QScrollArea(self._sections)
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setWidget(page)
            scroll.setAccessibleName(f"{title} section")
            self._sections.addTab(scroll, title)
            return page_layout

        component_section = add_section("Component", "ComponentSection")
        component_section.addWidget(self._component_label)
        component_section.addWidget(self._configuration_label)
        component_section.addWidget(self._rung_label)
        component_section.addWidget(self._mode_label)
        component_section.addWidget(self._configuration_editor)
        component_section.addWidget(self._apply)
        component_section.addStretch(1)

        logic_section = add_section("Logic", "LogicSection")
        logic_section.addWidget(QLabel("Projected logic outputs", self))
        logic_section.addWidget(self._outputs)
        logic_section.addStretch(1)

        actions_section = add_section("Actions", "ActionsSection")
        actions_section.addWidget(QLabel("Canonical action target", self))
        actions_section.addWidget(self._targets)
        actions_section.addWidget(QLabel("Available action", self))
        actions_section.addWidget(self._actions)
        actions_section.addWidget(self._bind_button)
        actions_section.addWidget(QLabel("Action interlocks", self))
        actions_section.addWidget(self._interlocks)
        actions_section.addWidget(self._interlock_button)
        actions_section.addWidget(self._remove_interlock_button)
        actions_section.addStretch(1)

        signals_section = add_section("Signals", "SignalsSection")
        signals_section.addWidget(QLabel("Engineering signal source", self))
        signals_section.addWidget(self._signal_sources)
        signals_section.addWidget(QLabel("Selected Control component input", self))
        signals_section.addWidget(self._signal_inputs)
        signals_section.addWidget(QLabel("Control action / interlock destination", self))
        signals_section.addWidget(self._signal_actions)
        signals_section.addWidget(self._remove_action_binding_button)
        signals_section.addWidget(self._update_action_binding_button)
        signals_section.addWidget(QLabel(
            "To edit: select an action binding, then choose its output, target, action and optional interlock.",
            self,
        ))
        signals_section.addWidget(QLabel("Project engineering signal bindings", self))
        signals_section.addWidget(self._signal_bindings)
        signals_section.addWidget(self._add_signal_binding_button)
        signals_section.addWidget(self._remove_signal_binding_button)
        signals_section.addWidget(self._signal_status)
        signals_section.addStretch(1)

        diagnostics_section = add_section("Diagnostics", "DiagnosticsSection")
        diagnostics_section.addWidget(QLabel("Selected component physical wiring provenance", self))
        diagnostics_section.addWidget(self._wiring_provenance)
        diagnostics_section.addWidget(self._locate_wiring_button)
        diagnostics_section.addWidget(self._locate_wiring_status)
        diagnostics_section.addStretch(1)

        root.addWidget(self._sections, 1)
        self._set_enabled(False)

    def set_editing_enabled(self, enabled: bool) -> None:
        """Keep Control properties inspectable while gating all base-data editors."""
        if not isinstance(enabled, bool):
            raise TypeError("enabled must be bool.")
        self._editing_enabled = enabled
        self._configuration_editor.setEnabled(enabled)
        mutation_controls = (
            self._apply,
            self._bind_button,
            self._interlock_button,
            self._remove_interlock_button,
            self._remove_action_binding_button,
            self._update_action_binding_button,
            self._add_signal_binding_button,
            self._remove_signal_binding_button,
        )
        if not enabled:
            for widget in mutation_controls:
                widget.setEnabled(False)
            self._mode_label.setText("Study Mode — base Control data is read-only.")
            return
        self._mode_label.setText("Edit Mode — Control authoring enabled.")
        if self._selected_id is not None:
            try:
                self.show_read_model(self._application.read_control(), self._selected_id)
            except (RuntimeError, TypeError, ValueError):
                self._set_enabled(False)

    def reset_project_context(self) -> None:
        """Clear selection-bound Inspector state before a project is rebound."""
        self._selected_id = None
        self._selected_instance_id = None
        self._selected_type = None
        self._clear_configuration_editor()
        self._component_label.setText("Component: None")
        self._configuration_label.clear()
        self._rung_label.setText("Rung: None")
        self._mode_label.clear()
        for widget in (
            self._outputs, self._targets, self._actions,
            self._signal_sources, self._signal_inputs, self._signal_actions,
            self._signal_bindings, self._wiring_provenance, self._interlocks,
        ):
            widget.clear()
        self._signal_status.setText(
            "Signal mapping: select a source, Control input and action binding."
        )
        self._locate_wiring_status.clear()
        self._update_locate_wiring_state()
        self._set_enabled(False)
        self._apply.setEnabled(False)
        self._remove_interlock_button.setEnabled(False)
        self._remove_action_binding_button.setEnabled(False)
        self._update_action_binding_button.setEnabled(False)
        self._add_signal_binding_button.setEnabled(False)
        self._remove_signal_binding_button.setEnabled(False)

    def show_connection(
        self,
        read_model: Any,
        identity: tuple[str, str, str, str],
    ) -> None:
        """Refresh the Inspector for one canonical Control signal connection."""
        source_component, source_output, target_component, target_input = identity
        self._selected_id = None
        self._selected_type = None
        self._clear_configuration_editor()
        self._component_label.setText("Component: None")
        self._rung_label.setText(
            f"Connection: {source_component}.{source_output} -> "
            f"{target_component}.{target_input}"
        )
        self._configuration_label.setText(
            "Canonical Control signal identity: "
            f"{(source_component, source_output, target_component, target_input)!r}"
        )
        self._mode_label.setText("Control signal connection")
        self._outputs.clear()
        self._targets.clear()
        self._actions.clear()
        self._refresh_signal_mapping_lists(read_model, None)
        self.refresh_wiring_provenance(None)
        self._update_locate_wiring_state()
        self._set_enabled(False)

    def show_read_model(self, read_model: Any, component_id: str | None) -> None:
        self._refresh_interlock_choices(read_model)
        if self._selected_id != component_id:
            self._locate_wiring_status.setText("")
        component = next((c for c in read_model.components if c.component_id == component_id), None) if component_id else None
        if (
            component is not None
            and self._selected_id == component_id
            and self._selected_instance_id is not None
            and str(component.component_instance_id) != self._selected_instance_id
        ):
            self._selected_id = None
            self._selected_instance_id = None
            self._selected_type = None
            self._clear_configuration_editor()
            self._component_label.setText("Component selection is stale; select the replacement component again.")
            self._signal_status.setText("Inspector mutation blocked: the selected component incarnation changed.")
            self._set_enabled(False)
            self._apply.setEnabled(False)
            return
        self._selected_id = component_id
        self._selected_instance_id = (
            str(component.component_instance_id) if component is not None else None
        )
        if component is None:
            self._selected_type = None
            self._clear_configuration_editor()
            self._component_label.setText("Component: None")
            self._configuration_label.setText("")
            self._rung_label.setText("Rung: None")
            self._outputs.clear()
            self._targets.clear()
            self._actions.clear()
            self._refresh_signal_mapping_lists(read_model, None)
            self.refresh_wiring_provenance(None)
            self._update_locate_wiring_state()
            self._set_enabled(False)
            return

        self._selected_type = component.component_type
        capability = control_component_capability(component.component_type)
        configuration = dict(component.configuration)
        self._build_configuration_editor(capability, configuration)
        self._component_label.setText(f"Component: {component.component_id} ({component.component_type})")
        self._rung_label.setText(f"Rung: {component.rung_id or 'None'} | position={component.position}")
        commissioning_note = (
            " | Commissioning required before execution"
            if capability is not None and capability.commissioning_required
            else ""
        )
        self._configuration_label.setText(
            f"Configuration: {configuration}{commissioning_note}"
        )
        self._outputs.clear()
        for output in component.outputs:
            self._outputs.addItem(output)
        self._targets.clear()
        try:
            network = self._application.read_network()
            for element in network.elements:
                target_type = str(element.element_type).lower()
                if target_type in _ACTIONS:
                    self._targets.addItem(f"{target_type}:{element.object_id}")
        except RuntimeError:
            pass
        self._refresh_action_choices()
        self._refresh_signal_mapping_lists(read_model, component)
        self.refresh_wiring_provenance(component.component_id)
        self._update_locate_wiring_state()
        self._set_enabled(True)
        self._apply.setText(
            "Apply Configuration" if self._configuration_fields else "No Editable Configuration"
        )
        self._apply.setEnabled(
            self._editing_enabled
            and bool(self._configuration_fields)
            and self._application.supports("control.update_component")
        )
        self._bind_button.setEnabled(
            self._editing_enabled
            and bool(self._outputs.currentItem())
            and bool(self._targets.count())
            and self._application.supports("control.add_action_binding")
        )
        self._interlock_button.setEnabled(
            self._editing_enabled
            and self._application.supports("control.add_interlock")
        )

    def show_rung(self, read_model: Any, rung_id: str | None) -> None:
        self._selected_id = None
        self._selected_type = None
        self._clear_configuration_editor()
        self._set_enabled(False)
        self._outputs.clear()
        self._targets.clear()
        self._actions.clear()
        rung = next((item for item in read_model.rungs if item.rung_id == rung_id), None) if rung_id else None
        if rung is None:
            self._rung_label.setText("Rung: None")
            self._configuration_label.setText("")
            self._refresh_signal_mapping_lists(read_model, None)
            self.refresh_wiring_provenance(None)
            self._update_locate_wiring_state()
            return
        self._rung_label.setText(
            f"Rung: {rung.rung_id} | order={rung.order} | "
            f"{'enabled' if rung.enabled else 'disabled'} | components={len(rung.component_ids)}"
        )
        self._configuration_label.setText(f"Positions: {dict(rung.positions)}")
        self._refresh_signal_mapping_lists(read_model, None)
        self.refresh_wiring_provenance(None)
        self._update_locate_wiring_state()

    def enter_control_interlock_mode(
        self,
        read_model: Any,
        component_id: str | None,
        component_instance_id: str | None = None,
    ) -> None:
        self._locate_wiring_status.setText("")
        component = next(
            (item for item in read_model.components if item.component_id == component_id),
            None,
        )
        # A semantic ID alone cannot rebind a stale canvas selection to a
        # replacement component. Require the exact incarnation captured by the
        # interaction before entering this component-owned mutation mode.
        if (
            component is None
            or component_instance_id is None
            or str(component.component_instance_id) != str(component_instance_id)
        ):
            component = None
        self._selected_id = component.component_id if component is not None else None
        self._selected_instance_id = (
            str(component.component_instance_id) if component is not None else None
        )
        self._selected_type = None
        self._clear_configuration_editor()
        self._component_label.setText(
            f"Control Interlock source: {component_id}" if component is not None else "Control Interlock source: select a logic component"
        )
        self._refresh_interlock_choices(read_model)
        self._refresh_signal_mapping_lists(read_model, component)
        self._rung_label.setText("Rung: configuration mode")
        self._configuration_label.setText("Control Interlock: selected logic component is the gating input.")
        self._mode_label.setText("Control Interlock mode: distinct from LogicEngine interlocks.")
        self.refresh_wiring_provenance(component_id)
        self._update_locate_wiring_state()
        self._targets.clear()
        self._actions.clear()
        self._set_enabled(False)
        self._interlock_button.setEnabled(
            self._editing_enabled
            and component is not None and bool(component.inputs)
            and self._application.supports("control.add_interlock")
        )
        self._interlocks.setEnabled(True)

    def enter_action_binding_mode(self, read_model: Any, component_id: str | None) -> None:
        self._mode_label.setText("Action Binding mode: configure logic output -> equipment action.")
        self.show_read_model(read_model, component_id)
        self._mode_label.setText("Action Binding mode: configure logic output -> equipment action.")

    def _resolve_selected_component(self, read_model: Any | None = None) -> Any:
        """Resolve the selected component only if its projected incarnation is unchanged."""
        if self._selected_id is None or self._selected_instance_id is None:
            raise ValueError("Select a current Control component before editing.")
        current = read_model if read_model is not None else self._application.read_control()
        component = next(
            (item for item in current.components if item.component_id == self._selected_id),
            None,
        )
        if component is None or str(component.component_instance_id) != self._selected_instance_id:
            raise ValueError(
                "Selected Control component was removed or replaced; select the current component again."
            )
        return component

    def _clear_configuration_editor(self) -> None:
        while self._configuration_form.rowCount():
            self._configuration_form.removeRow(0)
        self._configuration_fields.clear()
        self._required_configuration_fields.clear()
        self._apply.setText("Apply Configuration")
        self._apply.setEnabled(False)

    def _build_configuration_editor(self, capability: Any, configuration: dict[str, Any]) -> None:
        self._clear_configuration_editor()
        if capability is None:
            self._configuration_form.addRow(
                QLabel("Configuration unavailable for this component type.", self)
            )
            return

        identity_fields = (
            set(capability.configuration_fields)
            if capability.inspector_editor == "identity"
            else set()
        )
        for field_name, value_type, required in capability.configuration_contract():
            value = configuration.get(
                field_name,
                capability.default_configuration.get(field_name),
            )
            value = getattr(value, "value", value)
            if field_name in identity_fields:
                self._configuration_form.addRow(
                    field_name.replace("_", " ").title(),
                    QLabel(str(value if value is not None else "Fixed by component type"), self),
                )
                continue

            if value_type.startswith("enum:"):
                editor = QComboBox(self)
                editor.setAccessibleName(field_name.replace("_", " ").title())
                editor.setAccessibleDescription(
                    f"Control component {self._selected_id or 'unknown'} configuration parameter {field_name}. "
                    f"Allowed values: {', '.join(value_type.removeprefix('enum:').split('|'))}."
                    + (" Required parameter." if required else " Optional parameter.")
                    + " Changes are applied through the Control Application command boundary."
                )
                editor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                choices = tuple(value_type.removeprefix("enum:").split("|"))
                editor.addItems(choices)
                if value is not None and str(value) in choices:
                    editor.setCurrentText(str(value))
            else:
                editor = QLineEdit("" if value is None else str(value), self)
                editor.setObjectName(f"ControlConfiguration_{field_name}")
                editor.setAccessibleName(field_name.replace("_", " ").title())
                editor.setAccessibleDescription(
                    f"Control component {self._selected_id or 'unknown'} configuration parameter {field_name}; "
                    f"data type {value_type}." + (" Required parameter." if required else " Optional parameter.")
                    + " Changes are applied through the Control Application command boundary."
                )
                editor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
                editor.setPlaceholderText(field_name.replace("_", " ").title())

            self._configuration_fields[field_name] = (value_type, editor)
            if required:
                self._required_configuration_fields.add(field_name)
            field_label = field_name.replace("_", " ").title()
            if required:
                field_label = f"{field_label} (required)"
            self._configuration_form.addRow(field_label, editor)

        if not self._configuration_fields:
            self._configuration_form.addRow(
                QLabel("No editable parameters; behavior is fixed by component type.", self)
            )
        else:
            focus_widgets = [editor for _value_type, editor in self._configuration_fields.values()]
            focus_widgets.append(self._apply)
            for previous, current in zip(focus_widgets, focus_widgets[1:]):
                if previous.window() is current.window():
                    QWidget.setTabOrder(previous, current)

    def _configuration_values(self) -> dict[str, Any]:
        values: dict[str, Any] = {}
        for field_name, (value_type, editor) in self._configuration_fields.items():
            if value_type.startswith("enum:"):
                if not isinstance(editor, QComboBox):
                    raise TypeError(f"Configuration field {field_name!r} requires an enum editor.")
                value = editor.currentText()
                choices = value_type.removeprefix("enum:").split("|")
                if value not in choices:
                    raise ValueError(f"{field_name} must be one of {', '.join(choices)}.")
            else:
                if not isinstance(editor, QLineEdit):
                    raise TypeError(f"Configuration field {field_name!r} requires a text editor.")
                raw = editor.text().strip()
                if field_name in self._required_configuration_fields and not raw:
                    raise ValueError(f"{field_name} is required.")
                if value_type == "number":
                    value = float(raw)
                    if not math.isfinite(value):
                        raise ValueError(f"{field_name} must be a finite number.")
                elif value_type == "integer":
                    value = int(raw)
                else:
                    value = raw
            values[field_name] = value
        return values

    def _apply_configuration(self) -> None:
        if self._selected_id is None or self._selected_type is None or not self._configuration_fields:
            return
        try:
            component = self._resolve_selected_component()
            configuration = self._configuration_values()
            result = self._application.execute(UpdateControlComponent(
                component_id=component.component_id,
                component_type=component.component_type,
                configuration=configuration,
                component_instance_id=component.component_instance_id,
            ))
            if not getattr(result, "success", False):
                raise RuntimeError(getattr(result, "message", "Application rejected Control configuration update."))
        except ApplicationError as exc:
            self._signal_status.setText(
                f"Control configuration rejected [{exc.code}]: {exc.message}"
            )
            return
        except (RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(f"Invalid Control configuration: {exc}")
            return

        component_id = self._selected_id
        self.show_read_model(self._application.read_control(), component_id)
        self._signal_status.setText(f"Control component {component_id} configuration saved.")

    def _refresh_action_choices(self) -> None:
        self._actions.clear()
        item = self._targets.currentItem()
        if item is None:
            return
        target_type, _target_id = item.text().split(":", 1)
        for action in _ACTIONS.get(target_type, ()):
            self._actions.addItem(action)

    def _create_action_binding(self) -> None:
        output_item = self._outputs.currentItem()
        target_item = self._targets.currentItem()
        action_item = self._actions.currentItem()
        if self._selected_id is None or output_item is None or target_item is None or action_item is None:
            self._signal_status.setText("Select a current logic output, equipment target and supported action.")
            return

        try:
            # Re-resolve every identity from the authoritative Application read
            # models immediately before command construction. The list widgets
            # are projections and may outlive component/equipment replacement.
            read_model = self._application.read_control()
            component = self._resolve_selected_component(read_model)

            source_output = output_item.text().strip()
            if not source_output or source_output not in component.outputs:
                raise ValueError("Selected logic output is stale or no longer available.")

            target_text = target_item.text()
            if ":" not in target_text:
                raise ValueError("Selected equipment target has an invalid identity.")
            target_type, target_id = target_text.split(":", 1)
            target_type, target_id = target_type.strip().lower(), target_id.strip()
            network = self._application.read_network()
            target = next(
                (
                    element for element in network.elements
                    if str(element.object_id) == target_id
                    and str(element.element_type).lower() == target_type
                ),
                None,
            )
            if target is None:
                raise ValueError("Selected equipment target no longer exists in the active project.")
            action = action_item.text().strip()
            if action not in _ACTIONS.get(target_type, ()):
                raise ValueError(
                    f"Action {action!r} is not supported for equipment type {target_type!r}."
                )

            selected_interlock = self._interlocks.currentItem()
            interlock_id = (
                str(selected_interlock.data(Qt.ItemDataRole.UserRole))
                if selected_interlock is not None else None
            )
            if interlock_id is not None:
                interlock = next(
                    (item for item in read_model.interlocks if item.interlock_id == interlock_id),
                    None,
                )
                if interlock is None:
                    raise ValueError("Selected interlock is stale; refresh the Control Inspector.")
                if (
                    interlock.source_component_id != component.component_id
                    or str(interlock.source_component_instance_id or "")
                    != str(component.component_instance_id)
                ):
                    raise ValueError(
                        "Selected interlock belongs to another Control component or component incarnation."
                    )
                missing_ports = set(interlock.required_inputs) - set(component.inputs)
                if missing_ports:
                    raise ValueError(
                        "Selected interlock inputs are not present on this logic component: "
                        + ", ".join(sorted(missing_ports))
                    )

            result = self._application.execute(AddControlActionBinding(
                binding={
                    "control_id": f"binding-{uuid4().hex[:12]}",
                    "source_component": component.component_id,
                    "source_component_instance_id": component.component_instance_id,
                    "source_output": source_output,
                    "target_equipment_id": target_id,
                    "target_equipment_type": target_type,
                    "action_type": action,
                    "reason": "Configured from Control Inspector",
                    "interlock_id": interlock_id,
                }
            ))
            if not getattr(result, "success", False):
                raise RuntimeError(
                    getattr(result, "message", "Application rejected the Control action binding.")
                )
            refreshed = self._application.read_control()
            self._refresh_interlock_choices(refreshed)
            selected = next(
                (item for item in refreshed.components if item.component_id == self._selected_id),
                None,
            )
            self._refresh_signal_mapping_lists(refreshed, selected)
            self._signal_status.setText(
                f"Action binding created: {component.component_id}.{source_output} → "
                f"{target_type}:{target_id}.{action}."
            )
        except ApplicationError as exc:
            self._signal_status.setText(
                f"Action binding rejected [{exc.code}]: {exc.message}"
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(f"Action binding rejected: {type(exc).__name__}: {exc}")

    def _refresh_action_binding_edit_state(self) -> None:
        self._update_action_binding_button.setEnabled(
            self._editing_enabled
            and self._selected_id is not None
            and self._signal_actions.currentItem() is not None
            and self._application.supports("control.update_action_binding")
        )

    def _update_action_binding(self) -> None:
        selected = self._signal_actions.currentItem()
        output_item = self._outputs.currentItem()
        target_item = self._targets.currentItem()
        action_item = self._actions.currentItem()
        if selected is None or output_item is None or target_item is None or action_item is None:
            self._signal_status.setText(
                "Select an action binding and choose its logic output, equipment target and supported action."
            )
            return
        binding_id = selected.data(Qt.ItemDataRole.UserRole)
        if not isinstance(binding_id, str) or not binding_id.strip():
            self._signal_status.setText("Action-binding update rejected: selected identity is invalid.")
            return
        try:
            read_model = self._application.read_control()
            component = self._resolve_selected_component(read_model)
            binding = next(
                (
                    item for item in read_model.action_bindings
                    if str(item.control_id) == binding_id
                    and str(item.source_component_id) == str(component.component_id)
                ),
                None,
            )
            if binding is None:
                raise ValueError("Selected action binding is stale or belongs to another component.")
            if str(binding.source_component_instance_id) != str(component.component_instance_id):
                raise ValueError("Selected action binding belongs to a replaced Control component incarnation.")

            source_output = output_item.text().strip()
            if not source_output or source_output not in component.outputs:
                raise ValueError("Selected logic output is stale or no longer available.")
            target_text = target_item.text()
            if ":" not in target_text:
                raise ValueError("Selected equipment target has an invalid identity.")
            target_type, target_id = target_text.split(":", 1)
            target_type, target_id = target_type.strip().lower(), target_id.strip()
            network = self._application.read_network()
            target = next(
                (
                    element for element in network.elements
                    if str(element.object_id) == target_id
                    and str(element.element_type).lower() == target_type
                ),
                None,
            )
            if target is None:
                raise ValueError("Selected equipment target no longer exists in the active project.")
            action_type = action_item.text().strip()
            if action_type not in _ACTIONS.get(target_type, ()):
                raise ValueError(
                    f"Action {action_type!r} is not supported for equipment type {target_type!r}."
                )

            selected_interlock = self._interlocks.currentItem()
            interlock_id = (
                str(selected_interlock.data(Qt.ItemDataRole.UserRole))
                if selected_interlock is not None else None
            )
            if interlock_id is not None:
                interlock = next(
                    (item for item in read_model.interlocks if item.interlock_id == interlock_id),
                    None,
                )
                if interlock is None:
                    raise ValueError("Selected interlock is stale; refresh the Control Inspector.")
                if (
                    interlock.source_component_id != component.component_id
                    or str(interlock.source_component_instance_id or "")
                    != str(component.component_instance_id)
                ):
                    raise ValueError(
                        "Selected interlock belongs to another Control component or component incarnation."
                    )
                missing_ports = set(interlock.required_inputs) - set(component.inputs)
                if missing_ports:
                    raise ValueError(
                        "Selected interlock inputs are not present on this logic component: "
                        + ", ".join(sorted(missing_ports))
                    )

            result = self._application.execute(UpdateControlActionBinding(
                binding_id=binding_id,
                source_component_instance_id=component.component_instance_id,
                changes={
                    "source_output": source_output,
                    "target_equipment_id": target_id,
                    "target_equipment_type": target_type,
                    "action_type": action_type,
                    "interlock_id": interlock_id,
                },
            ))
            if not getattr(result, "success", False):
                raise RuntimeError(
                    getattr(result, "message", "Application rejected the Control action-binding update.")
                )
            refreshed = self._application.read_control()
            current_component = next(
                (
                    item for item in refreshed.components
                    if item.component_id == self._selected_id
                ),
                None,
            )
            self._refresh_interlock_choices(refreshed)
            self._refresh_signal_mapping_lists(refreshed, current_component)
            self._signal_status.setText(
                f"Updated Control action binding {binding_id}: "
                f"{component.component_id}.{source_output} → {target_type}:{target_id}.{action_type}."
            )
        except ApplicationError as exc:
            self._signal_status.setText(
                f"Action-binding update rejected [{exc.code}]: {exc.message}"
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(
                f"Action-binding update rejected: {type(exc).__name__}: {exc}"
            )

    def _remove_action_binding(self) -> None:
        selected = self._signal_actions.currentItem()
        if selected is None:
            self._signal_status.setText("Select a Control action binding to remove.")
            return
        binding_id = selected.data(Qt.ItemDataRole.UserRole)
        if not isinstance(binding_id, str) or not binding_id.strip():
            self._signal_status.setText("Action-binding removal rejected: selected identity is invalid.")
            return
        try:
            read_model = self._application.read_control()
            selected_component = self._resolve_selected_component(read_model)
            binding = next(
                (
                    item for item in read_model.action_bindings
                    if str(item.control_id) == binding_id
                    and str(item.source_component_id) == str(self._selected_id)
                ),
                None,
            )
            if binding is not None and str(binding.source_component_instance_id) != str(selected_component.component_instance_id):
                raise ValueError("Selected action binding belongs to a replaced Control component incarnation.")
            if binding is None:
                self._refresh_signal_mapping_lists(read_model, next(
                    (
                        item for item in read_model.components
                        if item.component_id == self._selected_id
                    ),
                    None,
                ))
                raise ValueError(
                    "Selected action binding is stale or belongs to another component; "
                    "the Inspector projection was refreshed."
                )
            mapping = self._application.control_signal_mapping or ControlSignalMapping()
            dependent = tuple(
                item for item in mapping.bindings
                if item.destination.control_id == binding_id
            )
            if dependent:
                raise ValueError(
                    "Action binding still has "
                    f"{len(dependent)} engineering signal mapping(s). "
                    "Remove those mappings first, then retry action-binding removal."
                )
            result = self._application.execute(
                RemoveControlActionBinding(binding_id=binding_id, source_component_instance_id=binding.source_component_instance_id)
            )
            if not getattr(result, "success", False):
                raise RuntimeError(
                    getattr(result, "message", "Application rejected action-binding removal.")
                )
            refreshed = self._application.read_control()
            component = next(
                (
                    item for item in refreshed.components
                    if item.component_id == self._selected_id
                ),
                None,
            )
            self._refresh_signal_mapping_lists(refreshed, component)
            self._refresh_interlock_choices(refreshed)
            self._signal_status.setText(f"Removed Control action binding {binding_id}.")
        except (ApplicationError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(
                f"Action-binding removal rejected: {type(exc).__name__}: {exc}"
            )

    def _create_interlock(self) -> None:
        if self._selected_id is None:
            return
        try:
            read_model = self._application.read_control()
            component = self._resolve_selected_component(read_model)
            selected_ports = tuple(
                item.data(Qt.ItemDataRole.UserRole)
                for item in self._signal_inputs.selectedItems()
            )
            required_inputs = tuple(
                dict.fromkeys(
                    str(port[1])
                    for port in selected_ports
                    if isinstance(port, (tuple, list)) and len(port) >= 2
                    and str(port[0]) == component.component_id
                )
            )
            if not required_inputs:
                raise ValueError("Select one or more Control input ports to require for this action interlock.")
            result = self._application.execute(AddControlInterlock(
                configuration={
                    "interlock_id": f"interlock-{uuid4().hex[:12]}",
                    "required_inputs": required_inputs,
                    "condition": "all_required_inputs_true",
                    "quality_policy": "require_valid_fresh",
                    "metadata": {
                        "source_component_id": component.component_id,
                        "source_component_instance_id": component.component_instance_id,
                    },
                }
            ))
            if not getattr(result, "success", False):
                raise RuntimeError(getattr(result, "message", "Application rejected the interlock configuration."))
            self._refresh_interlock_choices(self._application.read_control())
            self._signal_status.setText(
                "Fail-closed interlock created. Attach it to an action binding and map every required input."
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(f"Interlock configuration rejected: {type(exc).__name__}: {exc}")

    def _refresh_interlock_choices(self, read_model: Any) -> None:
        selected = self._interlocks.currentItem()
        selected_id = (
            str(selected.data(Qt.ItemDataRole.UserRole))
            if selected is not None else None
        )
        self._interlocks.clear()
        for interlock in getattr(read_model, "interlocks", ()):
            item = f"{interlock.interlock_id} — inputs: {', '.join(interlock.required_inputs)}"
            self._interlocks.addItem(item)
            created = self._interlocks.item(self._interlocks.count() - 1)
            created.setData(Qt.ItemDataRole.UserRole, interlock.interlock_id)
            if interlock.interlock_id == selected_id:
                self._interlocks.setCurrentItem(created)
        self._refresh_interlock_remove_state()

    def _refresh_interlock_remove_state(self) -> None:
        self._remove_interlock_button.setEnabled(
            self._editing_enabled
            and self._interlocks.currentItem() is not None
            and self._application.supports("control.remove_interlock")
        )

    def _remove_interlock(self) -> None:
        selected = self._interlocks.currentItem()
        if selected is None:
            self._signal_status.setText("Select a Control interlock to remove.")
            return
        interlock_id = selected.data(Qt.ItemDataRole.UserRole)
        if not isinstance(interlock_id, str) or not interlock_id.strip():
            self._signal_status.setText("Interlock removal rejected: selected identity is invalid.")
            return
        try:
            read_model = self._application.read_control()
            current = next(
                (
                    item for item in read_model.interlocks
                    if item.interlock_id == interlock_id
                ),
                None,
            )
            if current is None:
                self._refresh_interlock_choices(read_model)
                raise ValueError(
                    "Selected interlock no longer exists; the Inspector list was refreshed."
                )
            references = tuple(
                binding.control_id
                for binding in read_model.action_bindings
                if binding.interlock_id == interlock_id
            )
            if references:
                raise ValueError(
                    "Interlock is still attached to action binding(s): "
                    + ", ".join(references)
                    + ". Reconfigure or remove those bindings first."
                )
            selected_component = self._resolve_selected_component(read_model)
            result = self._application.execute(
                RemoveControlInterlock(
                    interlock_id=interlock_id,
                    source_component_id=selected_component.component_id,
                    source_component_instance_id=selected_component.component_instance_id,
                )
            )
            if not getattr(result, "success", False):
                raise RuntimeError(
                    getattr(result, "message", "Application rejected interlock removal.")
                )
            self._refresh_interlock_choices(self._application.read_control())
            self._signal_status.setText(f"Removed Control interlock {interlock_id}.")
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(
                f"Interlock removal rejected: {type(exc).__name__}: {exc}"
            )

    def bind_instrumentation_navigator(self, navigator: Any | None) -> None:
        """Bind the composition-root-owned cross-canvas navigation service."""
        if navigator is not None and not callable(
            getattr(navigator, "locate_control_component", None)
        ):
            raise TypeError("navigator must expose locate_control_component().")
        self._instrumentation_navigator = navigator
        self._update_locate_wiring_state()

    def bind_instrumentation_navigator(self, navigator: Any | None) -> None:
        """Bind the host-composed Control-to-SLD navigation service."""
        if navigator is not None and not callable(
            getattr(navigator, "locate_control_component", None)
        ):
            raise TypeError("navigator must expose locate_control_component().")
        self._instrumentation_navigator = navigator
        self._update_locate_wiring_state()
        self.refresh_wiring_provenance(self._selected_id)

    def _update_locate_wiring_state(self) -> None:
        enabled = self._instrumentation_navigator is not None and self._selected_id is not None
        self._locate_wiring_button.setEnabled(enabled)
        if self._selected_id is None:
            self._locate_wiring_status.setText("")

    def _locate_selected_wiring(self) -> None:
        navigator = self._instrumentation_navigator
        component_id = self._selected_id
        if navigator is None or component_id is None:
            return
        result = navigator.locate_control_component(component_id)
        self._locate_wiring_status.setText(
            str(getattr(result, "message", result))
        )

    def refresh_wiring_provenance(self, component_id: str | None) -> None:
        """Refresh the selected Control input's read-only physical wiring trace."""
        self._wiring_provenance.clear()
        if component_id is None:
            self._wiring_provenance.addItem("Select a Control component to inspect its input wiring.")
            return
        for line in instrumentation_wiring_provenance_lines(
            self._application,
            endpoint_kind="CONTROL_INPUT",
            endpoint_ids=(component_id,),
        ):
            self._wiring_provenance.addItem(line)
        try:
            resolutions = tuple(self._application.resolve_instrumentation_signal_endpoints())
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            self._wiring_provenance.addItem(
                f"Endpoint reconciliation unavailable: {type(exc).__name__}: {exc}"
            )
            return
        for item in resolutions:
            if item.endpoint_kind != "CONTROL_INPUT" or item.endpoint_id != component_id:
                continue
            status = str(item.status).upper()
            diagnostics = "; ".join(item.diagnostics)
            self._wiring_provenance.addItem(
                f"{status} | signal {item.signal_id} | binding {item.binding_id} | "
                f"input {item.port}"
                + (f" | {diagnostics}" if diagnostics else "")
            )

    def _refresh_signal_mapping_lists(self, read_model: Any, component: Any | None) -> None:
        selected_action = self._signal_actions.currentItem()
        selected_action_id = (
            selected_action.data(Qt.ItemDataRole.UserRole)
            if selected_action is not None else None
        )
        component_id = str(component.component_id) if component is not None else None
        component_instance_id = (
            str(component.component_instance_id) if component is not None else None
        )
        self._signal_sources.clear()
        self._signal_inputs.clear()
        self._signal_actions.clear()
        self._signal_bindings.clear()
        self._remove_action_binding_button.setEnabled(False)
        try:
            network = self._application.read_network()
            for element in network.elements:
                for signal_name in element.attributes:
                    self._signal_sources.addItem(f"Core {element.element_type}:{element.object_id}.{signal_name}")
                    self._signal_sources.item(self._signal_sources.count() - 1).setData(
                        Qt.ItemDataRole.UserRole,
                        ("core", str(element.element_type).lower(), str(element.object_id), str(signal_name), (), (), ()),
                    )
            for channel in self._application.read_measurement_channels():
                availability = "available" if channel.available else "unavailable"
                self._signal_sources.addItem(
                    f"Measurement {channel.channel_id}.{channel.signal_type} "
                    f"[{channel.phase}, {channel.unit}, {channel.quality}/{availability}, "
                    f"t={channel.timestamp!r} {channel.timestamp_domain or 'no-domain'}, "
                    f"seq={channel.sample_sequence!r}, stale_after={channel.stale_after!r}]"
                )
                self._signal_sources.item(self._signal_sources.count() - 1).setData(
                    Qt.ItemDataRole.UserRole,
                    (
                        "measurement", "measurement_channel", channel.channel_id, "value",
                        (channel.signal_type,), (channel.phase,), (channel.unit,),
                    ),
                )
        except RuntimeError as exc:
            self._signal_status.setText(f"Signal mapping unavailable: {exc}")
        if component is not None:
            for input_name in component.inputs:
                type_name = str(component.input_signal_types.get(input_name, "")).strip().lower()
                self._signal_inputs.addItem(f"{component.component_id}.{input_name} [{type_name or 'any'}]")
                self._signal_inputs.item(self._signal_inputs.count() - 1).setData(
                    Qt.ItemDataRole.UserRole,
                    (str(component.component_id), str(input_name), type_name),
                )
        mapping = self._application.control_signal_mapping or ControlSignalMapping()
        for action in getattr(read_model, "action_bindings", ()):
            # binding_id is retained as the human-facing compatibility label;
            # mapping destinations use the canonical Control decision identity.
            interlock_label = ""
            if action.interlock_id:
                interlock = next(
                    (item for item in read_model.interlocks if item.interlock_id == action.interlock_id),
                    None,
                )
                if interlock is None:
                    interlock_label = f" [INVALID interlock {action.interlock_id}]"
                else:
                    mapped_inputs = {
                        item.destination.input_name
                        for item in mapping.bindings
                        if item.destination.control_id == action.control_id
                    }
                    missing_inputs = set(interlock.required_inputs) - mapped_inputs
                    interlock_label = (
                        f" [interlock {action.interlock_id}; "
                        + (
                            "missing mapped inputs: " + ", ".join(sorted(missing_inputs))
                            if missing_inputs else "inputs mapped"
                        )
                        + "]"
                    )
            self._signal_actions.addItem(
                f"{action.binding_id} → {action.target_type}:{action.target_id}{interlock_label}"
            )
            action_item = self._signal_actions.item(self._signal_actions.count() - 1)
            action_item.setData(Qt.ItemDataRole.UserRole, str(action.control_id))
            if (
                component_id is not None
                and selected_action_id == str(action.control_id)
                and str(action.source_component_id) == component_id
                and str(action.source_component_instance_id) == component_instance_id
            ):
                self._signal_actions.setCurrentItem(action_item)
        self._remove_action_binding_button.setEnabled(
            self._editing_enabled
            and self._selected_id is not None and self._signal_actions.count() > 0
        )
        self._refresh_action_binding_edit_state()
        for index, binding in enumerate(mapping.bindings):
            self._signal_bindings.addItem(
                f"{binding.source.element_type}:{binding.source.object_id}.{binding.source.signal} → "
                f"{binding.destination.component_id}.{binding.destination.input_name} "
                f"(action {binding.destination.control_id})"
            )
            self._signal_bindings.item(self._signal_bindings.count() - 1).setData(
                Qt.ItemDataRole.UserRole, binding
            )
        self._add_signal_binding_button.setEnabled(
            self._editing_enabled
            and self._signal_sources.count() > 0
            and self._signal_inputs.count() > 0
            and self._signal_actions.count() > 0
        )
        self._remove_signal_binding_button.setEnabled(
            self._editing_enabled and self._signal_bindings.count() > 0
        )

    def focus_diagnostic_mapping(
        self,
        *,
        component_id: str,
        control_id: str | None = None,
        input_names: tuple[str, ...] = (),
        source_identities: tuple[tuple[str, str, str, str], ...] = (),
    ) -> str:
        """Focus one exact project mapping and its source in the Inspector."""
        requested_inputs = {str(value) for value in input_names}
        requested_sources = set()
        for identity in source_identities:
            parts = tuple(str(part) for part in identity)
            if len(parts) == 4 and all(parts):
                requested_sources.add(parts)
        mapping = self._application.control_signal_mapping or ControlSignalMapping()
        matches = []
        for index, binding in enumerate(mapping.bindings):
            destination = binding.destination
            if str(destination.component_id) != str(component_id):
                continue
            if control_id is not None and str(destination.control_id) != str(control_id):
                continue
            if requested_inputs and str(destination.input_name) not in requested_inputs:
                continue
            source = binding.source
            source_identity = (
                str(source.domain), str(source.element_type),
                str(source.object_id), str(source.signal),
            )
            if requested_sources and source_identity not in requested_sources:
                continue
            matches.append((index, source_identity, destination))

        if len(matches) != 1:
            if len(matches) > 1:
                return "mapping/source target is ambiguous; Inspector selection unchanged"
            return "no exact project mapping/source matched this diagnostic"

        mapping_index, source_identity, destination = matches[0]
        mapping_binding = mapping.bindings[mapping_index]
        mapping_row = next(
            (
                row for row in range(self._signal_bindings.count())
                if self._signal_bindings.item(row).data(Qt.ItemDataRole.UserRole) == mapping_binding
            ),
            -1,
        )
        if mapping_row < 0:
            return "mapping exists but is not present in the current Inspector projection"
        self._signal_bindings.setCurrentRow(mapping_row)

        source_rows = []
        for row in range(self._signal_sources.count()):
            data = self._signal_sources.item(row).data(Qt.ItemDataRole.UserRole)
            if (
                isinstance(data, (tuple, list))
                and len(data) >= 4
                and tuple(str(part) for part in data[:4]) == source_identity
            ):
                source_rows.append(row)
        if len(source_rows) == 1:
            self._signal_sources.setCurrentRow(source_rows[0])
            self._signal_sources.setFocus()
            return (
                f"mapping {destination.control_id} → {destination.component_id}.{destination.input_name} "
                f"and source {':'.join(source_identity[:3])}.{source_identity[3]} selected"
            )
        self._signal_bindings.setFocus()
        if len(source_rows) > 1:
            return "mapping selected; source identity is duplicated in the Inspector source list"
        return (
            f"mapping {destination.control_id} → {destination.component_id}.{destination.input_name} selected; "
            "source is recorded but unavailable in the current source list"
        )

    def _apply_signal_mapping(
        self,
        mapping: ControlSignalMapping,
        *,
        success_message: str | None = None,
    ) -> bool:
        try:
            result = self._application.execute(SetControlSignalMapping(mapping=mapping.to_dict()))
            if not getattr(result, "success", False):
                message = getattr(result, "message", "Application rejected the signal mapping command.")
                self._signal_status.setText(f"Signal mapping rejected: {message}")
                return False
            read_model = self._application.read_control()
            selected = next(
                (item for item in read_model.components if item.component_id == self._selected_id),
                None,
            )
            self._refresh_signal_mapping_lists(read_model, selected)
            self._signal_status.setText(
                success_message
                or f"Signal mapping saved in project configuration ({len(mapping.bindings)} binding(s))."
            )
            return True
        except ApplicationError as exc:
            self._signal_status.setText(
                f"Signal mapping rejected [{exc.code}]: {exc.message}"
            )
        except (KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._signal_status.setText(
                f"Signal mapping rejected: {type(exc).__name__}: {exc}"
            )
        return False

    def _add_signal_binding(self) -> None:
        source_item = self._signal_sources.currentItem()
        input_item = self._signal_inputs.currentItem()
        action_item = self._signal_actions.currentItem()
        if source_item is None or input_item is None or action_item is None:
            self._signal_status.setText("Select a signal source, Control input and action binding.")
            return
        try:
            (
                source_domain, source_type, source_id, signal_name,
                expected_signal_types, expected_phases, accepted_units,
            ) = source_item.data(Qt.ItemDataRole.UserRole)
            component_id, input_name, input_type_name = input_item.data(Qt.ItemDataRole.UserRole)
            action_id = str(action_item.data(Qt.ItemDataRole.UserRole))
            read_model = self._application.read_control()
            selected_component = self._resolve_selected_component(read_model)
            if str(selected_component.component_id) != str(component_id):
                raise ValueError("Selected Control input belongs to a different component than the current Inspector selection.")
            if input_name not in selected_component.inputs:
                raise ValueError("Selected Control input is stale or no longer available.")
            current_input_type = str(
                selected_component.input_signal_types.get(input_name, "")
            ).strip().lower()
            if current_input_type != str(input_type_name).strip().lower():
                raise ValueError("Selected Control input type changed; refresh the Inspector and retry.")
            action_binding = next(
                (
                    item for item in read_model.action_bindings
                    if str(item.control_id) == action_id
                    and str(item.source_component_id) == str(component_id)
                ),
                None,
            )
            if action_binding is None:
                raise ValueError(
                    "Selected action binding no longer belongs to this Control component."
                )
            if str(action_binding.source_component_instance_id) != str(selected_component.component_instance_id):
                raise ValueError("Selected action binding belongs to a replaced Control component incarnation.")
            if str(action_binding.target_type).lower() not in _ACTIONS:
                raise ValueError("Selected action binding targets an unsupported equipment type.")
            network = self._application.read_network()
            target_exists = any(
                str(element.object_id) == str(action_binding.target_id)
                and str(element.element_type).lower() == str(action_binding.target_type).lower()
                for element in network.elements
            )
            if not target_exists:
                raise ValueError("Selected action binding equipment target no longer exists.")
            if action_binding.action not in _ACTIONS[str(action_binding.target_type).lower()]:
                raise ValueError("Selected action binding no longer has a supported equipment action.")
            if source_domain == "core":
                source_element = next(
                    (
                        element for element in network.elements
                        if str(element.object_id) == str(source_id)
                        and str(element.element_type).lower() == str(source_type).lower()
                    ),
                    None,
                )
                if source_element is None or signal_name not in source_element.attributes:
                    raise ValueError("Selected Core signal source is stale or no longer available.")
            elif source_domain == "measurement":
                channel = next(
                    (
                        item for item in self._application.read_measurement_channels()
                        if str(item.channel_id) == str(source_id)
                    ),
                    None,
                )
                if channel is None:
                    raise ValueError("Selected MeasurementChannel no longer exists.")
                actual_contract = (
                    str(channel.signal_type).upper(),
                    str(channel.phase).upper(),
                    str(channel.unit).casefold(),
                )
                selected_contract = (
                    tuple(str(item).upper() for item in expected_signal_types),
                    tuple(str(item).upper() for item in expected_phases),
                    tuple(str(item).casefold() for item in accepted_units),
                )
                if (
                    actual_contract[0] not in selected_contract[0]
                    or actual_contract[1] not in selected_contract[1]
                    or actual_contract[2] not in selected_contract[2]
                ):
                    raise ValueError(
                        "MeasurementChannel signal type, phase or unit changed; refresh and remap."
                    )
            else:
                raise ValueError(f"Unsupported signal source domain {source_domain!r}.")
            if (
                selected_component.component_type == "undervoltage_comparator"
                and source_domain == "measurement"
            ):
                configured_pickup = float(selected_component.configuration.get("pickup", 0.0))
                pickup_unit = str(selected_component.configuration.get("pickup_unit", "")).strip()
                signal_family = tuple(str(item).upper() for item in expected_signal_types)
                phase_basis = tuple(str(item).upper() for item in expected_phases)
                source_units = tuple(str(item).casefold() for item in accepted_units)
                if configured_pickup <= 0.0:
                    raise ValueError("Configure a positive undervoltage pickup before binding a source.")
                if signal_family != ("VOLTAGE",):
                    raise ValueError("UndervoltageComparator VALUE accepts VOLTAGE MeasurementChannels only.")
                if not phase_basis or any(item in {"", "NONE"} for item in phase_basis):
                    raise ValueError("UndervoltageComparator requires an explicit voltage phase/basis.")
                if not pickup_unit or pickup_unit.casefold() not in source_units:
                    raise ValueError(
                        f"Measurement unit must match the configured comparator pickup unit {pickup_unit!r}; "
                        "implicit conversion is not permitted."
                    )
                expected_signal_types = ("VOLTAGE",)
                expected_phases = tuple(expected_phases)
                accepted_units = (pickup_unit,)
            supported_types = {"bool": bool, "float": float, "int": int, "str": str}
            expected_type = supported_types.get(input_type_name)
            if expected_type is None:
                raise ValueError(
                    f"Control input '{component_id}.{input_name}' has unsupported value type "
                    f"{input_type_name!r}; an explicit source type contract is required."
                )
            if source_domain == "measurement" and expected_signal_types == ("DIGITAL",) and expected_type is not bool:
                raise ValueError(
                    "DIGITAL MeasurementChannels can only bind to Boolean Control inputs."
                )
            binding = ControlSignalBinding(
                source=ControlSignalSource(
                    domain=source_domain, element_type=source_type, object_id=source_id,
                    signal=signal_name, expected_type=expected_type,
                ),
                destination=ControlSignalDestination(
                    control_id=action_id, component_id=component_id, input_name=input_name,
                    expected_signal_types=expected_signal_types,
                    expected_phases=expected_phases,
                    accepted_units=accepted_units,
                ),
            )
            current = self._application.control_signal_mapping or ControlSignalMapping()
            existing = next(
                (
                    item for item in current.bindings
                    if (item.destination.component_id, item.destination.input_name)
                    == (component_id, input_name)
                ),
                None,
            )
            if existing == binding:
                self._signal_status.setText(
                    f"{component_id}.{input_name} already has this exact engineering signal mapping; "
                    "no project change was made."
                )
                return

            if existing is not None and existing.destination.control_id != action_id:
                previous_action = next(
                    (
                        item for item in read_model.action_bindings
                        if str(item.control_id) == str(existing.destination.control_id)
                        and str(item.source_component_id) == str(component_id)
                    ),
                    None,
                )
                if previous_action is None:
                    raise ValueError(
                        f"Cannot replace the existing mapping for {component_id}.{input_name}: "
                        f"previous action binding {existing.destination.control_id} is stale. "
                        "Refresh the Control configuration before remapping."
                    )
                previous_interlock = None
                if previous_action.interlock_id is not None:
                    previous_interlock = next(
                        (
                            item for item in getattr(read_model, "interlocks", ())
                            if item.interlock_id == previous_action.interlock_id
                        ),
                        None,
                    )
                    if previous_interlock is None:
                        raise ValueError(
                            f"Cannot replace the existing mapping for {component_id}.{input_name}: "
                            f"interlock {previous_action.interlock_id} on previous action "
                            f"{existing.destination.control_id} is stale. Refresh the Control "
                            "configuration before remapping."
                        )
                if (
                    previous_interlock is not None
                    and input_name in tuple(previous_interlock.required_inputs)
                ):
                    raise ValueError(
                        f"Cannot move {component_id}.{input_name} from action "
                        f"{existing.destination.control_id} to {action_id}: the input is required "
                        f"by interlock {previous_interlock.interlock_id} on the existing action. "
                        "Reconfigure that interlock before replacing the mapping."
                    )

            retained = tuple(
                item for item in current.bindings
                if (item.destination.component_id, item.destination.input_name)
                != (component_id, input_name)
            )
            outcome = (
                f"Replaced the existing source mapping for {component_id}.{input_name} "
                f"and assigned it to action {action_id}."
                if existing is not None
                else f"Added engineering signal mapping for {component_id}.{input_name} "
                f"to action {action_id}."
            )
            self._apply_signal_mapping(
                ControlSignalMapping(bindings=retained + (binding,)),
                success_message=outcome,
            )
        except Exception as exc:
            self._signal_status.setText(f"Signal mapping error: {type(exc).__name__}: {exc}")

    def _remove_signal_binding(self) -> None:
        item = self._signal_bindings.currentItem()
        if item is None:
            self._signal_status.setText("Select a project signal binding to remove.")
            return
        try:
            selected_binding = item.data(Qt.ItemDataRole.UserRole)
            selected_component = self._resolve_selected_component()
            current = self._application.control_signal_mapping or ControlSignalMapping()
            if not isinstance(selected_binding, ControlSignalBinding) or selected_binding not in current.bindings:
                raise ValueError("Selected signal binding is stale; refresh the Inspector and retry.")
            destination = selected_binding.destination
            if str(destination.component_id) != str(selected_component.component_id):
                raise ValueError("Selected signal binding belongs to a different Control component.")
            read_model = self._application.read_control()
            action_binding = next(
                (
                    binding for binding in read_model.action_bindings
                    if str(binding.control_id) == str(destination.control_id)
                    and str(binding.source_component_id) == str(selected_component.component_id)
                ),
                None,
            )
            if (
                action_binding is None
                or str(action_binding.source_component_instance_id)
                != str(selected_component.component_instance_id)
            ):
                raise ValueError("Selected signal binding belongs to a stale Control component incarnation.")
            updated = ControlSignalMapping(
                bindings=tuple(binding for binding in current.bindings if binding != selected_binding)
            )
            self._apply_signal_mapping(updated)
        except Exception as exc:
            self._signal_status.setText(f"Signal mapping error: {type(exc).__name__}: {exc}")

    def _set_enabled(self, enabled: bool) -> None:
        active = bool(enabled)
        self._bind_button.setEnabled(active and self._editing_enabled)
        self._interlock_button.setEnabled(active and self._editing_enabled)
        # Keep the interlock list selectable for inspection in either mode.
        self._interlocks.setEnabled(active)
        if not self._editing_enabled:
            for widget in (
                self._apply,
                self._remove_interlock_button,
                self._remove_action_binding_button,
                self._update_action_binding_button,
                self._add_signal_binding_button,
                self._remove_signal_binding_button,
            ):
                widget.setEnabled(False)


__all__ = ["ControlInspector"]
