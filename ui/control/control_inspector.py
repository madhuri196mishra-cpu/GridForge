"""Read-model based Control Inspector.
Author: Subhendu Mishra

Persistent changes are routed through immutable Application commands.
"""

from __future__ import annotations

from uuid import uuid4
from typing import Any

from ui.core.qt import QHBoxLayout, QLabel, QListWidget, QPushButton, QVBoxLayout, QWidget, Qt, QLineEdit
from core.control.component_capabilities import control_component_capability
from ui.instrumentation_wiring_provenance import instrumentation_wiring_provenance_lines
from core.application.commands.control_commands import (
    AddControlActionBinding,
    AddControlInterlock,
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
        self._selected_id: str | None = None
        self._selected_type: str | None = None
        self._preset = 1.0
        self._mode = "ton"
        self._pickup = 0.0
        self._pickup_unit = "V"
        self._pickup_input = QLineEdit("0.0", self)
        self._pickup_unit_input = QLineEdit("V", self)
        self._pickup_input.setPlaceholderText("Voltage pickup")
        self._pickup_unit_input.setPlaceholderText("V / kV / mV / pu")
        self._component_label = QLabel("Component: None", self)
        self._configuration_label = QLabel("", self)
        self._rung_label = QLabel("Rung: None", self)
        self._mode_label = QLabel("", self)
        self._apply = QPushButton("Apply Timer Configuration", self)
        self._apply.clicked.connect(lambda _checked=False: self._apply_configuration())
        self._preset_down = QPushButton("Preset -0.5", self)
        self._preset_up = QPushButton("Preset +0.5", self)
        self._preset_down.clicked.connect(lambda _checked=False: self._adjust_preset(-0.5))
        self._preset_up.clicked.connect(lambda _checked=False: self._adjust_preset(0.5))
        self._cycle_mode = QPushButton("Cycle TON / TOF / TP", self)
        self._cycle_mode.clicked.connect(lambda _checked=False: self._cycle_timer_mode())
        self._outputs = QListWidget(self)
        self._targets = QListWidget(self)
        self._actions = QListWidget(self)
        self._targets.currentItemChanged.connect(lambda *_: self._refresh_action_choices())
        self._bind_button = QPushButton("Create Action Binding", self)
        self._bind_button.clicked.connect(lambda _checked=False: self._create_action_binding())
        self._interlock_button = QPushButton("Create Interlock", self)
        self._interlock_button.clicked.connect(lambda _checked=False: self._create_interlock())
        self._signal_sources = QListWidget(self)
        self._signal_inputs = QListWidget(self)
        self._signal_actions = QListWidget(self)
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

        root = QVBoxLayout(self)
        root.addWidget(QLabel("Control Inspector", self))
        root.addWidget(self._component_label)
        root.addWidget(self._configuration_label)
        root.addWidget(self._rung_label)
        root.addWidget(self._mode_label)
        controls = QHBoxLayout()
        controls.addWidget(self._preset_down)
        controls.addWidget(self._preset_up)
        root.addLayout(controls)
        root.addWidget(self._cycle_mode)
        root.addWidget(QLabel("Undervoltage pickup", self))
        root.addWidget(self._pickup_input)
        root.addWidget(QLabel("Pickup unit (V, kV, mV, pu)", self))
        root.addWidget(self._pickup_unit_input)
        root.addWidget(self._apply)
        root.addWidget(QLabel("Logic output", self))
        root.addWidget(self._outputs)
        root.addWidget(QLabel("Action target", self))
        root.addWidget(self._targets)
        root.addWidget(QLabel("Action", self))
        root.addWidget(self._actions)
        root.addWidget(self._bind_button)
        root.addWidget(self._interlock_button)
        root.addWidget(QLabel("Engineering signal source", self))
        root.addWidget(self._signal_sources)
        root.addWidget(QLabel("Selected Control component input", self))
        root.addWidget(self._signal_inputs)
        root.addWidget(QLabel("Control action / interlock destination", self))
        root.addWidget(self._signal_actions)
        root.addWidget(QLabel("Project engineering signal bindings", self))
        root.addWidget(self._signal_bindings)
        root.addWidget(self._add_signal_binding_button)
        root.addWidget(self._remove_signal_binding_button)
        root.addWidget(self._signal_status)
        root.addWidget(QLabel("Selected component physical wiring provenance", self))
        root.addWidget(self._wiring_provenance)
        root.addWidget(self._locate_wiring_button)
        root.addWidget(self._locate_wiring_status)
        self._set_enabled(False)

    def reset_project_context(self) -> None:
        """Clear selection-bound Inspector state before a project is rebound."""
        self._selected_id = None
        self._selected_type = None
        self._preset = 1.0
        self._mode = "ton"
        self._pickup = 0.0
        self._pickup_unit = "V"
        self._component_label.setText("Component: None")
        self._configuration_label.clear()
        self._rung_label.setText("Rung: None")
        self._mode_label.clear()
        self._pickup_input.setText("0.0")
        self._pickup_unit_input.setText("V")
        for widget in (
            self._outputs, self._targets, self._actions,
            self._signal_sources, self._signal_inputs, self._signal_actions,
            self._signal_bindings, self._wiring_provenance,
        ):
            widget.clear()
        self._signal_status.setText(
            "Signal mapping: select a source, Control input and action binding."
        )
        self._locate_wiring_status.clear()
        self._update_locate_wiring_state()
        self._set_enabled(False)
        self._apply.setEnabled(False)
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
        if self._selected_id != component_id:
            self._locate_wiring_status.setText("")
        self._selected_id = component_id
        component = next((c for c in read_model.components if c.component_id == component_id), None) if component_id else None
        if component is None:
            self._selected_type = None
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
        inspector_editor = capability.inspector_editor if capability is not None else None
        configuration = dict(component.configuration)
        self._preset = float(configuration.get("preset", 1.0))
        self._mode = str(configuration.get("mode", "ton")).lower()
        self._pickup = float(configuration.get("pickup", 0.0))
        self._pickup_unit = str(configuration.get("pickup_unit", "V"))
        self._pickup_input.setText(str(self._pickup))
        self._pickup_unit_input.setText(self._pickup_unit)
        self._component_label.setText(f"Component: {component.component_id} ({component.component_type})")
        self._rung_label.setText(f"Rung: {component.rung_id or 'None'} | position={component.position}")
        self._configuration_label.setText(f"Configuration: {configuration}")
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
            "Apply Timer Configuration" if inspector_editor == "timer"
            else "Apply Undervoltage Settings" if inspector_editor == "undervoltage"
            else "Apply Configuration"
        )
        self._apply.setEnabled(
            inspector_editor in {"timer", "undervoltage"}
            and self._application.supports("control.update_component")
        )
        self._pickup_input.setEnabled(inspector_editor == "undervoltage")
        self._pickup_unit_input.setEnabled(inspector_editor == "undervoltage")
        self._bind_button.setEnabled(
            bool(self._outputs.currentItem())
            and bool(self._targets.count())
            and self._application.supports("control.add_action_binding")
        )
        self._interlock_button.setEnabled(
            self._application.supports("control.add_interlock")
        )

    def show_rung(self, read_model: Any, rung_id: str | None) -> None:
        self._selected_id = None
        self._selected_type = None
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

    def enter_control_interlock_mode(self, read_model: Any, component_id: str | None) -> None:
        self._locate_wiring_status.setText("")
        self._selected_id = component_id
        self._selected_type = None
        component = next((item for item in read_model.components if item.component_id == component_id), None)
        self._component_label.setText(
            f"Control Interlock source: {component_id}" if component is not None else "Control Interlock source: select a logic component"
        )
        self._rung_label.setText("Rung: configuration mode")
        self._configuration_label.setText("Control Interlock: selected logic component is the gating input.")
        self._mode_label.setText("Control Interlock mode: distinct from LogicEngine interlocks.")
        self.refresh_wiring_provenance(component_id)
        self._update_locate_wiring_state()
        self._targets.clear()
        self._actions.clear()
        self._set_enabled(False)
        self._interlock_button.setEnabled(self._application.supports("control.add_interlock"))

    def enter_action_binding_mode(self, read_model: Any, component_id: str | None) -> None:
        self._mode_label.setText("Action Binding mode: configure logic output -> equipment action.")
        self.show_read_model(read_model, component_id)
        self._mode_label.setText("Action Binding mode: configure logic output -> equipment action.")

    def _adjust_preset(self, delta: float) -> None:
        self._preset = max(0.0, self._preset + delta)
        self._configuration_label.setText(f"Timer preset: {self._preset:g}; mode: {self._mode}")

    def _cycle_timer_mode(self) -> None:
        modes = ("ton", "tof", "tp")
        self._mode = modes[(modes.index(self._mode) + 1) % len(modes)]
        self._configuration_label.setText(f"Timer preset: {self._preset:g}; mode: {self._mode}")

    def _apply_configuration(self) -> None:
        if self._selected_id is None:
            return
        capability = control_component_capability(self._selected_type or "")
        inspector_editor = capability.inspector_editor if capability is not None else None
        if inspector_editor == "timer":
            component_type = capability.component_type
            configuration = {"preset": self._preset, "mode": self._mode}
        elif inspector_editor == "undervoltage":
            component_type = "undervoltage_comparator"
            try:
                pickup = float(self._pickup_input.text().strip())
                pickup_unit = self._pickup_unit_input.text().strip()
                if pickup_unit.casefold() not in {"v", "kv", "mv", "pu"}:
                    raise ValueError("Pickup unit must be V, kV, mV or pu.")
                self._application.execute(UpdateControlComponent(
                    component_id=self._selected_id,
                    component_type=component_type,
                    configuration={"pickup": pickup, "pickup_unit": pickup_unit},
                ))
                self._signal_status.setText("Undervoltage pickup settings submitted.")
            except (TypeError, ValueError) as exc:
                self._signal_status.setText(f"Invalid undervoltage settings: {exc}")
            return
        else:
            return
        self._application.execute(UpdateControlComponent(
            component_id=self._selected_id,
            component_type=component_type,
            configuration=configuration,
        ))

    def _refresh_action_choices(self) -> None:
        self._actions.clear()
        item = self._targets.currentItem()
        if item is None:
            return
        target_type, _target_id = item.text().split(":", 1)
        for action in _ACTIONS.get(target_type, ()):
            self._actions.addItem(action)

    def _create_action_binding(self) -> None:
        if self._selected_id is None or not self._outputs.currentItem() or not self._targets.currentItem() or not self._actions.currentItem():
            return
        source_output = self._outputs.currentItem().text()
        target_type, target_id = self._targets.currentItem().text().split(":", 1)
        action = self._actions.currentItem().text()
        read_model = self._application.read_control()
        component = next(c for c in read_model.components if c.component_id == self._selected_id)
        self._application.execute(AddControlActionBinding(
            binding={
                "control_id": f"binding-{uuid4().hex[:12]}",
                "source_component": component.component_id,
                "source_output": source_output,
                "target_equipment_id": target_id,
                "target_equipment_type": target_type,
                "action_type": action,
                "reason": "Configured from Control Inspector",
            }
        ))

    def _create_interlock(self) -> None:
        if self._selected_id is None:
            return
        self._application.execute(AddControlInterlock(
            configuration={
                "interlock_id": f"interlock-{uuid4().hex[:12]}",
                "required_inputs": [self._selected_id],
            }
        ))

    def bind_instrumentation_navigator(self, navigator: Any | None) -> None:
        """Bind the composition-root-owned cross-canvas navigation service."""
        if navigator is not None and not callable(
            getattr(navigator, "locate_control_component", None)
        ):
            raise TypeError("navigator must expose locate_control_component().")
        self._instrumentation_navigator = navigator
        self._update_locate_wiring_state()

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

    def _refresh_signal_mapping_lists(self, read_model: Any, component: Any | None) -> None:
        self._signal_sources.clear()
        self._signal_inputs.clear()
        self._signal_actions.clear()
        self._signal_bindings.clear()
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
        for action in getattr(read_model, "action_bindings", ()):
            # binding_id is retained as the human-facing compatibility label;
            # mapping destinations use the canonical Control decision identity.
            self._signal_actions.addItem(f"{action.binding_id} → {action.target_type}:{action.target_id}")
            self._signal_actions.item(self._signal_actions.count() - 1).setData(
                Qt.ItemDataRole.UserRole, str(action.control_id)
            )
        mapping = self._application.control_signal_mapping or ControlSignalMapping()
        for index, binding in enumerate(mapping.bindings):
            self._signal_bindings.addItem(
                f"{binding.source.element_type}:{binding.source.object_id}.{binding.source.signal} → "
                f"{binding.destination.component_id}.{binding.destination.input_name} "
                f"(action {binding.destination.control_id})"
            )
            self._signal_bindings.item(self._signal_bindings.count() - 1).setData(
                Qt.ItemDataRole.UserRole, index
            )
        self._add_signal_binding_button.setEnabled(
            self._signal_sources.count() > 0
            and self._signal_inputs.count() > 0
            and self._signal_actions.count() > 0
        )
        self._remove_signal_binding_button.setEnabled(self._signal_bindings.count() > 0)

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
        mapping_row = next(
            (
                row for row in range(self._signal_bindings.count())
                if self._signal_bindings.item(row).data(Qt.ItemDataRole.UserRole) == mapping_index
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
            return (
                f"mapping {destination.control_id} → {destination.component_id}.{destination.input_name} "
                f"and source {':'.join(source_identity[:3])}.{source_identity[3]} selected"
            )
        if len(source_rows) > 1:
            return "mapping selected; source identity is duplicated in the Inspector source list"
        return (
            f"mapping {destination.control_id} → {destination.component_id}.{destination.input_name} selected; "
            "source is recorded but unavailable in the current source list"
        )

    def _apply_signal_mapping(self, mapping: ControlSignalMapping) -> None:
        result = self._application.execute(SetControlSignalMapping(mapping=mapping.to_dict()))
        if not getattr(result, "success", False):
            message = getattr(result, "message", "Application rejected the signal mapping command.")
            self._signal_status.setText(f"Signal mapping rejected: {message}")
            return
        self._signal_status.setText(f"Signal mapping saved in project configuration ({len(mapping.bindings)} binding(s)).")
        read_model = self._application.read_control()
        selected = next((item for item in read_model.components if item.component_id == self._selected_id), None)
        self._refresh_signal_mapping_lists(read_model, selected)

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
            selected_component = next(
                (item for item in self._application.read_control().components
                 if item.component_id == component_id),
                None,
            )
            if selected_component is None:
                raise ValueError("Selected Control component is no longer present; refresh and retry.")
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
            retained = tuple(
                item for item in current.bindings
                if (item.destination.component_id, item.destination.input_name)
                != (component_id, input_name)
            )
            self._apply_signal_mapping(ControlSignalMapping(bindings=retained + (binding,)))
        except Exception as exc:
            self._signal_status.setText(f"Signal mapping error: {type(exc).__name__}: {exc}")

    def _remove_signal_binding(self) -> None:
        item = self._signal_bindings.currentItem()
        if item is None:
            self._signal_status.setText("Select a project signal binding to remove.")
            return
        try:
            index = int(item.data(Qt.ItemDataRole.UserRole))
            current = self._application.control_signal_mapping or ControlSignalMapping()
            if index < 0 or index >= len(current.bindings):
                raise ValueError("Selected signal binding is stale; refresh the inspector and retry.")
            removed = current.bindings[index]
            updated = ControlSignalMapping(
                bindings=tuple(binding for binding in current.bindings if binding != removed)
            )
            self._apply_signal_mapping(updated)
        except Exception as exc:
            self._signal_status.setText(f"Signal mapping error: {type(exc).__name__}: {exc}")

    def _set_enabled(self, enabled: bool) -> None:
        for widget in (
            self._preset_down, self._preset_up, self._cycle_mode,
            self._bind_button, self._interlock_button,
            self._pickup_input, self._pickup_unit_input,
        ):
            widget.setEnabled(bool(enabled))


__all__ = ["ControlInspector"]
