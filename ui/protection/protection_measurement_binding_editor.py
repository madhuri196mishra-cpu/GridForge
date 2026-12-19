# Author: Subhendu Mishra
"""Explicit CT/PT/CVT-to-RelayInput protection measurement binding editor."""

from __future__ import annotations

import math
from typing import Any, Mapping
from uuid import uuid4

from core.model import EndpointReference, EquipmentType
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding
from core.protection.instrument_commissioning import ProtectionInstrumentCommissioning
from core.application.commands.protection_configuration_commands import (
    CommissionProtectionMeasurementBindingCommand,
    CreateProtectionMeasurementBindingCommand,
)
from ui.core.qt import (
    QComboBox,
    QDoubleValidator,
    QFormLayout,
    QGroupBox,
    QLabel,
    QLineEdit,
    QPushButton,
    QListWidget,
    QVBoxLayout,
    Qt,
)


def _active_project_scope(application: Any) -> tuple[str, int] | None:
    try:
        lifecycle = application.project_lifecycle
        context = lifecycle.context
        if not lifecycle.has_project or lifecycle.state != "ACTIVE" or context is None:
            return None
        generation = int(lifecycle.activation_generation)
        if generation <= 0:
            return None
        return str(context.project_id), generation
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return None


class ProtectionMeasurementBindingEditor(QGroupBox):
    """Author explicit CT/PT/CVT source-to-RelayInput associations through Application."""

    _SOURCE_TYPES = frozenset({"bus", "line", "cable"})
    _INSTRUMENT_TYPES = {
        "pt": "PT",
        "potential_transformer": "PT",
        "cvt": "CVT",
        "ct": "CT",
        "current_transformer": "CT",
    }

    def __init__(self, *, application: Any, parent: Any | None = None) -> None:
        super().__init__("CT/PT/CVT Protection Measurement Binding", parent)
        if application is None or not callable(getattr(application, "execute", None)):
            raise TypeError("Protection binding editor requires Application.execute().")
        self._application = application
        self._refreshing = False
        self._project_scope: tuple[str, int] | None = None
        self._network_elements: dict[str, Any] = {}
        self._functions: dict[str, Any] = {}
        self._function_configurations: dict[str, Any] = {}
        self._channels: dict[str, Any] = {}
        self._instruments: dict[str, Any] = {}
        self._persisted_bindings: dict[str, Any] = {}

        self._element = QComboBox(self)
        self._element.setObjectName("ProtectionBindingElement")
        self._relay_input = QComboBox(self)
        self._relay_input.setObjectName("ProtectionBindingRelayInput")
        self._instrument = QComboBox(self)
        self._instrument.setObjectName("ProtectionBindingInstrument")
        self._channel = QComboBox(self)
        self._channel.setObjectName("ProtectionBindingChannel")
        self._source_endpoint = QComboBox(self)
        self._source_endpoint.setObjectName("ProtectionBindingSourceEndpoint")
        self._electrical_side = QComboBox(self)
        self._electrical_side.setObjectName("ProtectionBindingElectricalSide")
        self._phase = QComboBox(self)
        self._phase.setObjectName("ProtectionBindingPhase")
        self._result_quantity = QLineEdit(self)
        self._result_quantity.setObjectName("ProtectionBindingResultQuantity")
        self._result_quantity.setPlaceholderText("Exact result quantity key expected by the protection input")
        self._ratio = QLineEdit(self)
        self._ratio.setObjectName("ProtectionBindingInstrumentRatio")
        self._ratio.setValidator(QDoubleValidator(0.000000001, 1.0e15, 9, self))
        self._ratio.setPlaceholderText("Enter the physical instrument ratio explicitly")
        self._ratio_reference = QLabel("Select a CT/PT/CVT to inspect its authoritative model ratio.", self)
        self._status = QLabel("", self)
        self._status.setWordWrap(True)
        self._existing_bindings = QListWidget(self)
        self._existing_bindings.setObjectName("ProtectionMeasurementBindingInventory")
        self._existing_bindings.currentItemChanged.connect(self._select_binding_for_commissioning)
        self._commission_primary = QLineEdit(self)
        self._commission_primary.setObjectName("ProtectionCommissioningPrimaryRating")
        self._commission_primary.setValidator(QDoubleValidator(0.000000001, 1.0e15, 9, self))
        self._commission_secondary = QLineEdit(self)
        self._commission_secondary.setObjectName("ProtectionCommissioningSecondaryRating")
        self._commission_secondary.setValidator(QDoubleValidator(0.000000001, 1.0e15, 9, self))
        self._commission_primary_unit = QComboBox(self)
        self._commission_primary_unit.setObjectName("ProtectionCommissioningPrimaryDisplayUnit")
        self._commission_secondary_unit = QComboBox(self)
        self._commission_secondary_unit.setObjectName("ProtectionCommissioningSecondaryDisplayUnit")
        self._commission_display_factors = {"primary": 1.0, "secondary": 1.0}
        self._commission_primary_unit.currentIndexChanged.connect(
            lambda *_: self._convert_commission_display_value("primary", self._commission_primary, self._commission_primary_unit)
        )
        self._commission_secondary_unit.currentIndexChanged.connect(
            lambda *_: self._convert_commission_display_value("secondary", self._commission_secondary, self._commission_secondary_unit)
        )
        self._commission_polarity = QComboBox(self)
        self._commission_revision = QLineEdit(self)
        self._commission_revision.setObjectName("ProtectionCommissioningRevision")
        self._commission_revision.setPlaceholderText("Approved commissioning revision / record reference")
        self._commission_ratio = QLabel("Select a persisted binding.", self)
        self._commission_status = QLabel("Select a terminal or Bus attachment binding to commission.", self)
        self._commission_status.setWordWrap(True)
        self._commission = QPushButton("Record Instrument Commissioning", self)
        self._commission.setObjectName("RecordProtectionInstrumentCommissioning")
        self._commission.setEnabled(False)
        self._commission.clicked.connect(self._record_commissioning)
        self._create = QPushButton("Create Protection Measurement Binding", self)
        self._create.setObjectName("CreateProtectionMeasurementBinding")
        self._create.clicked.connect(self._create_binding)

        form = QFormLayout()
        form.addRow("Protection element", self._element)
        form.addRow("RelayInput", self._relay_input)
        form.addRow("Physical CT/PT/CVT", self._instrument)
        form.addRow("Configured measurement channel", self._channel)
        form.addRow("Measured equipment endpoint", self._source_endpoint)
        form.addRow("Electrical side", self._electrical_side)
        form.addRow("Phase / sequence", self._phase)
        form.addRow("Result quantity key", self._result_quantity)
        form.addRow("Instrument ratio", self._ratio)
        form.addRow("Model ratio reference", self._ratio_reference)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._create)
        layout.addWidget(QLabel("Persisted physical measurement bindings", self))
        layout.addWidget(self._existing_bindings)
        commissioning_form = QFormLayout()
        commissioning_form.addRow("Primary rating", self._commission_primary)
        commissioning_form.addRow("Primary display unit", self._commission_primary_unit)
        commissioning_form.addRow("Secondary rating", self._commission_secondary)
        commissioning_form.addRow("Secondary display unit", self._commission_secondary_unit)
        commissioning_form.addRow("Polarity convention", self._commission_polarity)
        commissioning_form.addRow("Commissioning revision", self._commission_revision)
        commissioning_form.addRow("Binding ratio", self._commission_ratio)
        layout.addLayout(commissioning_form)
        layout.addWidget(self._commission)
        layout.addWidget(self._commission_status)
        layout.addWidget(self._status)

        self._element.currentIndexChanged.connect(self._refresh_inputs)
        self._relay_input.currentIndexChanged.connect(self._refresh_input_channel)
        self._instrument.currentIndexChanged.connect(self._refresh_ratio_reference)
        self._source_endpoint.currentIndexChanged.connect(self._refresh_side_choices)
        for control in (self._element, self._relay_input, self._instrument, self._channel, self._source_endpoint, self._electrical_side, self._phase):
            control.currentIndexChanged.connect(self._update_create_enabled)
        self._ratio.textChanged.connect(self._update_create_enabled)
        self._result_quantity.textChanged.connect(self._update_create_enabled)
        self.refresh()

    @staticmethod
    def _normalized_type(value: Any) -> str:
        normalized = str(value or "").strip().lower().replace("-", "_").replace(" ", "_")
        return {
            "buses": "bus",
            "lines": "line",
            "cables": "cable",
            "pts": "pt",
            "potential_transformers": "potential_transformer",
            "capacitive_voltage_transformers": "cvt",
            "cvts": "cvt",
        }.get(normalized, normalized)

    @classmethod
    def _instrument_kind(cls, element: Any) -> str | None:
        kind = cls._normalized_type(getattr(element, "element_type", ""))
        if kind in cls._INSTRUMENT_TYPES:
            return cls._INSTRUMENT_TYPES[kind]
        labels = getattr(element, "labels", {}) or {}
        for key in ("type", "equipment_type", "family"):
            candidate = cls._normalized_type(labels.get(key))
            if candidate in cls._INSTRUMENT_TYPES:
                return cls._INSTRUMENT_TYPES[candidate]
        return None

    def _add_placeholder(self, combo: QComboBox, label: str = "Select explicitly…") -> None:
        combo.clear()
        combo.addItem(label, None)

    def refresh(self) -> None:
        """Rebuild all choices from detached active-project Application read models."""
        self._refreshing = True
        self._create.setEnabled(False)
        self._existing_bindings.clear()
        self._project_scope = None
        self._persisted_bindings = {}
        self._commission.setEnabled(False)
        self._commission_primary.clear()
        self._commission_secondary.clear()
        self._commission_primary_unit.clear()
        self._commission_secondary_unit.clear()
        self._commission_display_factors = {"primary": 1.0, "secondary": 1.0}
        self._commission_revision.clear()
        self._commission_polarity.clear()
        self._commission_ratio.setText("Select a persisted binding.")
        self._commission_status.setText("Select a terminal or Bus attachment binding to commission.")
        self._ratio.clear()
        self._result_quantity.clear()
        has_eligible_elements = False
        try:
            self._add_placeholder(self._element)
            self._add_placeholder(self._relay_input)
            self._add_placeholder(self._instrument)
            self._add_placeholder(self._channel)
            self._add_placeholder(self._source_endpoint)
            self._add_placeholder(self._electrical_side)
            self._add_placeholder(self._phase)
            self._network_elements = {}
            self._functions = {}
            self._function_configurations = {}
            self._channels = {}
            self._instruments = {}
            try:
                lifecycle = self._application.project_lifecycle
                context = lifecycle.context
                if not lifecycle.has_project or lifecycle.state != "ACTIVE" or context is None:
                    raise RuntimeError("An active project is required for PT/CVT protection binding authoring.")
                project_scope = (str(context.project_id), int(lifecycle.activation_generation))
                network = self._application.read_network()
                functions = self._application.read_protection_function_configurations()
                channel_configs = self._application.read_measurement_channel_configurations()
                current_lifecycle = self._application.project_lifecycle
                current_context = current_lifecycle.context
                current_scope = (
                    (str(current_context.project_id), int(current_lifecycle.activation_generation))
                    if current_lifecycle.has_project and current_lifecycle.state == "ACTIVE" and current_context is not None
                    else None
                )
                if current_scope != project_scope:
                    raise RuntimeError("Project activation changed while binding editor choices were being loaded.")
                self._project_scope = project_scope
            except (RuntimeError, AttributeError) as exc:
                self._status.setText(f"Binding editor unavailable: {exc}")
                self._create.setEnabled(False)
                return

            self._network_elements = {str(item.object_id): item for item in network.elements}
            self._channels = {str(item.channel_id): item for item in channel_configs}
            self._instruments = {
                object_id: item for object_id, item in self._network_elements.items()
                if self._instrument_kind(item) in {"CT", "PT", "CVT"}
            }
            for configuration in sorted(functions, key=lambda item: (str(item.relay_id), str(item.element_id))):
                self._function_configurations[str(configuration.element_id)] = configuration
                eligible = False
                for channel_id in configuration.input_channel_ids.values():
                    channel = self._channels.get(str(channel_id))
                    instrument = self._instruments.get(str(getattr(channel, "source_id", ""))) if channel else None
                    if (
                        channel is not None
                        and str(channel.signal_type).strip().lower() == "voltage"
                        and instrument is not None
                    ):
                        eligible = True
                        break
                if eligible:
                    self._functions[str(configuration.element_id)] = configuration
                    self._element.addItem(
                        f"{configuration.function_code} | {configuration.element_id} | Relay {configuration.relay_id}",
                        str(configuration.element_id),
                    )

            self._populate_source_endpoints(network)
            has_eligible_elements = self._element.count() > 1
            if not has_eligible_elements:
                self._status.setText(
                    "No configured protection RelayInput is currently backed by a compatible CT current or PT/CVT voltage channel. "
                    "Configure the function input and physical instrument secondary channel first."
                )
            self._refresh_existing_bindings()
        finally:
            self._refreshing = False
        if has_eligible_elements:
            self._refresh_inputs()

    def _bus_attachment_count(self, bus_id: str) -> int:
        """Read the active SLD Bus presentation's configured attachment count."""
        from ui.sld.bus_presentation import DEFAULT_SLD_BUS_PRESENTATION

        lifecycle = getattr(self._application, "project_lifecycle", None)
        presentation = getattr(lifecycle, "presentation", None)
        document = getattr(presentation, "active_document", presentation)
        model = getattr(document, "model", None)
        nodes = tuple(getattr(model, "nodes", ()))
        matches = tuple(
            node for node in nodes
            if str(getattr(node, "equipment_id", "")) == bus_id
        )
        if len(matches) != 1:
            return DEFAULT_SLD_BUS_PRESENTATION.attachment_count
        properties = getattr(matches[0], "properties", {})
        try:
            return DEFAULT_SLD_BUS_PRESENTATION.from_mapping(properties).attachment_count
        except (TypeError, ValueError, OverflowError):
            # A malformed presentation must not make the entire protection
            # editor unavailable. The renderer uses the same canonical default.
            return DEFAULT_SLD_BUS_PRESENTATION.attachment_count

    def _populate_source_endpoints(self, network: Any) -> None:
        self._add_placeholder(self._source_endpoint)
        roles_by_type = getattr(self._application, "TERMINAL_ROLES_BY_TYPE", {})
        for element in sorted(network.elements, key=lambda item: (str(item.element_type), str(item.object_id))):
            kind = self._normalized_type(element.element_type)
            if kind == "bus":
                attachment_count = self._bus_attachment_count(str(element.object_id))
                for slot in range(attachment_count):
                    endpoint = EndpointReference.bus(
                        bus_id=str(element.object_id),
                        attachment_id=f"attachment-{slot}",
                    )
                    self._source_endpoint.addItem(
                        f"BUS {element.object_id} | attachment-{slot}", endpoint
                    )
                continue
            if kind not in roles_by_type:
                continue
            try:
                equipment_type = EquipmentType(kind)
            except (TypeError, ValueError):
                continue
            for role in roles_by_type.get(kind, ()):
                endpoint = EndpointReference.terminal(
                    equipment_type=equipment_type,
                    equipment_id=str(element.object_id),
                    terminal_role=str(role),
                )
                self._source_endpoint.addItem(
                    f"{kind.upper()} {element.object_id} | {role}", endpoint
                )

    def _refresh_inputs(self, *_: Any) -> None:
        if self._refreshing:
            return
        self._refreshing = True
        try:
            self._add_placeholder(self._relay_input)
            self._add_placeholder(self._channel)
            self._add_placeholder(self._instrument)
            self._add_placeholder(self._phase)
            element_id = self._element.currentData()
            configuration = self._functions.get(str(element_id)) if element_id else None
            if configuration is None:
                return
            for input_name, channel_id in sorted(configuration.input_channel_ids.items()):
                channel = self._channels.get(str(channel_id))
                instrument = self._instruments.get(str(getattr(channel, "source_id", ""))) if channel else None
                if (
                    channel is None
                    or instrument is None
                    or str(channel.signal_type).strip().lower() != (
                        "current" if self._instrument_kind(instrument) == "CT" else "voltage"
                    )
                ):
                    continue
                self._relay_input.addItem(str(input_name), (str(input_name), str(channel_id)))
            self._create.setEnabled(False)
            self._status.setText("Select a RelayInput, its configured channel, and the physical CT/PT/CVT explicitly.")
        finally:
            self._refreshing = False

    def _refresh_input_channel(self, *_: Any) -> None:
        if self._refreshing:
            return
        self._refreshing = True
        try:
            self._add_placeholder(self._channel)
            self._add_placeholder(self._instrument)
            self._add_placeholder(self._phase)
            selection = self._relay_input.currentData()
            if not selection:
                self._create.setEnabled(False)
                return
            _, channel_id = selection
            channel = self._channels.get(str(channel_id))
            if channel is None:
                self._create.setEnabled(False)
                return
            self._channel.addItem(
                f"{channel.channel_id} | {channel.name} | {channel.signal_type} / {channel.unit}",
                str(channel.channel_id),
            )
            instrument_id = str(channel.source_id or "")
            instrument = self._instruments.get(instrument_id)
            if instrument is not None:
                self._instrument.addItem(
                    f"{self._instrument_kind(instrument)} | {instrument_id}",
                    instrument_id,
                )
            self._phase.addItem(str(channel.phase), str(channel.phase))
            self._create.setEnabled(False)
            self._refresh_ratio_reference()
            self._status.setText(
                "Channel and physical instrument are identified from the configured source; "
                "select each explicitly and enter the exact phase and instrument ratio."
            )
        finally:
            self._refreshing = False

    def _refresh_ratio_reference(self, *_: Any) -> None:
        instrument_id = self._instrument.currentData()
        instrument = self._instruments.get(str(instrument_id)) if instrument_id else None
        if instrument is None:
            self._ratio_reference.setText("Select a CT/PT/CVT to inspect its authoritative model ratio.")
            return
        instrument_kind = self._instrument_kind(instrument)
        ratio_key = "ratio" if instrument_kind == "CT" else "voltage_ratio"
        ratio_label = "current" if instrument_kind == "CT" else "voltage"
        ratio = instrument.attributes.get(ratio_key)
        self._ratio_reference.setText(
            f"Authoritative model {ratio_label} ratio: "
            + (str(ratio) if ratio is not None else "not exposed — Application validation will reject unavailable ratio")
        )

    def _refresh_side_choices(self, *_: Any) -> None:
        if self._refreshing:
            return
        endpoint = self._source_endpoint.currentData()
        self._add_placeholder(self._electrical_side)
        if endpoint is None:
            return
        if endpoint.is_bus:
            self._electrical_side.addItem("Bus side", "bus")
        elif endpoint.terminal_role == "FROM":
            self._electrical_side.addItem("From side", "from")
        elif endpoint.terminal_role == "TO":
            self._electrical_side.addItem("To side", "to")
        else:
            self._electrical_side.addItem("Equipment terminal side", "equipment")

    def _update_create_enabled(self, *_: Any) -> None:
        if self._refreshing:
            return
        complete = all((
            self._element.currentData(), self._relay_input.currentData(),
            self._instrument.currentData(), self._channel.currentData(),
            self._source_endpoint.currentData(), self._electrical_side.currentData(),
            self._phase.currentData(), self._result_quantity.text().strip(),
            self._ratio.text().strip(),
        ))
        self._create.setEnabled(bool(complete))

    def _create_binding(self) -> None:
        scope = self._project_scope
        current_scope = _active_project_scope(self._application)
        if scope is None or current_scope != scope:
            self._status.setText("Binding authoring stopped: the active project changed. Reload the editor and reselect every source.")
            self.refresh()
            return
        element_id = self._element.currentData()
        input_selection = self._relay_input.currentData()
        instrument_id = self._instrument.currentData()
        channel_id = self._channel.currentData()
        endpoint = self._source_endpoint.currentData()
        electrical_side = self._electrical_side.currentData()
        phase = self._phase.currentData()
        result_quantity = self._result_quantity.text().strip()
        ratio_text = self._ratio.text().strip()
        if not all((element_id, input_selection, instrument_id, channel_id, endpoint, electrical_side, phase, result_quantity, ratio_text)):
            self._status.setText("Every binding field is explicit and required; complete all selections and numeric entries.")
            return
        try:
            ratio = float(ratio_text)
            if ratio <= 0:
                raise ValueError("Instrument ratio must be positive.")
            channel = self._channels[str(channel_id)]
            instrument = self._instruments[str(instrument_id)]
            instrument_kind = self._instrument_kind(instrument)
            expected_measurement_type = "current" if instrument_kind == "CT" else "voltage"
            if instrument_kind not in {"CT", "PT", "CVT"}:
                raise ValueError("Selected physical instrument is not a supported CT/PT/CVT.")
            if str(channel.source_id) != str(instrument_id):
                raise ValueError("Selected channel is not sourced by the selected physical CT/PT/CVT.")
            if str(channel.signal_type).strip().lower() != expected_measurement_type:
                raise ValueError("Selected channel signal type does not match the physical instrument family.")
            if str(channel.phase).strip().upper() != str(phase).strip().upper():
                raise ValueError("Selected phase/sequence does not match the configured physical channel.")
            binding = ProtectionMeasurementBinding(
                binding_id=str(uuid4()),
                protection_element_id=str(element_id),
                source_equipment_id=str(endpoint.object_id),
                source_endpoint_reference=endpoint,
                electrical_side=str(electrical_side),
                measurement_type=expected_measurement_type,
                phase_or_sequence=str(phase),
                result_quantity=result_quantity,
                instrument_id=str(instrument_id),
                instrument_ratio=ratio,
                channel_id=str(channel_id),
                relay_input_id=str(input_selection[0]),
            )
            if _active_project_scope(self._application) != scope:
                raise RuntimeError("Project activation changed before the binding command could be submitted.")
            result = self._application.execute(
                CreateProtectionMeasurementBindingCommand(binding=binding)
            )
            if _active_project_scope(self._application) != scope:
                self._status.setText("Binding command returned after the project activation changed; reload the editor before continuing.")
                return
        except Exception as exc:
            self._status.setText(f"Binding rejected: {exc}")
            return
        if not getattr(result, "success", False):
            self._status.setText(
                getattr(result, "message", "Application rejected the protection measurement binding.")
            )
            return
        self._ratio.clear()
        self._result_quantity.clear()
        self.refresh()
        self._status.setText(
            getattr(result, "message", "Protection measurement binding created and validated.")
        )

    def _refresh_existing_bindings(self) -> None:
        """Project persisted bindings against current project read models."""
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        current_scope = (
            (str(context.project_id), int(lifecycle.activation_generation))
            if lifecycle is not None
            and lifecycle.has_project
            and lifecycle.state == "ACTIVE"
            and context is not None
            else None
        )
        if self._project_scope is None or current_scope != self._project_scope:
            self._existing_bindings.addItem(
                "Binding inventory withheld: project activation changed; refresh the editor."
            )
            return
        try:
            bindings = self._application.read_protection_measurement_bindings()
        except (RuntimeError, AttributeError) as exc:
            if _active_project_scope(self._application) == self._project_scope:
                self._existing_bindings.addItem(f"Binding inventory unavailable: {exc}")
            return
        if _active_project_scope(self._application) != self._project_scope:
            self._existing_bindings.clear()
            self._persisted_bindings = {}
            self._existing_bindings.addItem("Binding inventory withheld: project activation changed during the read.")
            return

        self._existing_bindings.clear()
        self._persisted_bindings = {str(item.binding_id): item for item in bindings}
        if not bindings:
            self._existing_bindings.addItem("No persisted Protection measurement bindings.")
            return

        for binding in bindings:
            issues: list[str] = []
            review: list[str] = []
            configuration = self._function_configurations.get(
                str(binding.protection_element_id)
            )
            if configuration is None:
                issues.append("protection element is not configured")
            else:
                configured_channel = configuration.input_channel_ids.get(
                    str(binding.relay_input_id)
                )
                if configured_channel is None:
                    issues.append("RelayInput is absent from the function configuration")
                elif str(configured_channel) != str(binding.channel_id):
                    issues.append("binding channel differs from the configured RelayInput channel")

            channel = self._channels.get(str(binding.channel_id))
            if channel is None:
                issues.append("measurement channel is missing")
            else:
                if str(getattr(channel, "source_id", "")) != str(binding.instrument_id):
                    issues.append("channel source does not match the physical instrument")
                if str(getattr(channel, "signal_type", "")).strip().lower() != str(
                    binding.measurement_type
                ).strip().lower():
                    issues.append("channel signal type does not match the binding measurement")
                if str(getattr(channel, "phase", "")).strip().upper() != str(
                    binding.phase_or_sequence
                ).strip().upper():
                    issues.append("channel phase/sequence does not match the binding")

            instrument = self._network_elements.get(str(binding.instrument_id))
            if instrument is None:
                issues.append("physical instrument is missing from the active project")
            elif str(getattr(instrument, "object_id", "")) != str(binding.instrument_id):
                issues.append("physical instrument identity does not match the binding")
            else:
                instrument_kind = self._instrument_kind(instrument)
                if str(binding.measurement_type).strip().lower() == "voltage" and instrument_kind not in {"PT", "CVT"}:
                    issues.append("voltage binding instrument is not a PT/CVT")
                elif str(binding.measurement_type).strip().lower() == "current" and instrument_kind != "CT":
                    issues.append("current binding instrument is not a CT")
                model_ratio = (getattr(instrument, "attributes", {}) or {}).get(
                    "voltage_ratio" if str(binding.measurement_type).lower() == "voltage"
                    else "ratio"
                )
                if model_ratio is None:
                    review.append("model ratio not exposed; explicit ratio retained without inference")
                else:
                    try:
                        if float(model_ratio) != float(binding.instrument_ratio):
                            issues.append("explicit binding ratio differs from the instrument model ratio")
                    except (TypeError, ValueError, OverflowError):
                        review.append("instrument model ratio is not numeric; manual engineering review required")

            endpoint = binding.source_endpoint_reference
            endpoint_kind = str(endpoint.get("kind", "")).strip().lower()
            endpoint_id = str(endpoint.get("object_id", ""))
            endpoint_role = str(endpoint.get("terminal_role", ""))
            endpoint_type = str(endpoint.get("equipment_type", ""))
            source_id = str(binding.source_equipment_id)
            source = self._network_elements.get(source_id)
            if source is None:
                issues.append("measured source equipment is missing")
            if endpoint_id != source_id:
                issues.append("source endpoint identity differs from source equipment")
            if source is not None:
                source_kind = self._normalized_type(getattr(source, "element_type", ""))
                if endpoint_kind == "bus" and source_kind != "bus":
                    issues.append("Bus attachment endpoint does not reference Bus equipment")
                elif endpoint_kind == "terminal" and endpoint_type:
                    if self._normalized_type(endpoint_type) != source_kind:
                        issues.append("terminal equipment family differs from source equipment")
            if endpoint_kind == "terminal":
                expected_side = {"FROM": "from", "TO": "to"}.get(endpoint_role, "equipment")
                if not endpoint_role:
                    issues.append("source terminal role is missing")
                elif str(binding.electrical_side).strip().lower() != expected_side:
                    issues.append("electrical side does not match the terminal role")
            elif endpoint_kind == "bus":
                if str(binding.electrical_side).strip().lower() != "bus":
                    issues.append("electrical side does not match the Bus attachment endpoint")
            else:
                issues.append("source endpoint kind is unsupported")

            if issues:
                state = "INVALID"
                detail = "; ".join(issues)
            elif review:
                state = "REVIEW"
                detail = "; ".join(review)
            else:
                state = "CONSISTENT"
                detail = "Current project links and explicit instrument ratio agree."

            commissioning_record = (getattr(binding, "metadata", {}) or {}).get("instrument_commissioning")
            commissioning_state = (
                "LEGACY-UNQUALIFIED" if isinstance(commissioning_record, Mapping)
                and int(commissioning_record.get("schema_version", 1)) == 1
                else "COMMISSIONED" if isinstance(commissioning_record, Mapping)
                else "NOT COMMISSIONED"
            )
            endpoint_label = (
                f"{endpoint_kind}:{endpoint_id}:{endpoint_role}"
                if endpoint_kind == "terminal"
                else f"bus:{endpoint_id}:{endpoint.get('attachment_id', '')}"
            )
            ratio_label = f"{float(binding.instrument_ratio):g}"
            primary_side = getattr(binding, "instrument_primary_side", None)
            if primary_side:
                ratio_label += f" · primary {primary_side}"
            self._existing_bindings.addItem(
                f"[{state} · {commissioning_state}] Binding {binding.binding_id} | "
                f"{binding.protection_element_id}:{binding.relay_input_id} | "
                f"{binding.measurement_type} {binding.result_quantity} | "
                f"Instrument {binding.instrument_id} ratio {ratio_label} | "
                f"Channel {binding.channel_id} phase {binding.phase_or_sequence}\n"
                f"Source {source_id} / {binding.electrical_side} / {endpoint_label}\n"
                f"{detail}"
            )
            self._existing_bindings.item(self._existing_bindings.count() - 1).setData(
                Qt.ItemDataRole.UserRole, str(binding.binding_id)
            )



    def _populate_commission_unit_choices(self, instrument_type: str) -> None:
        """Offer explicit display units while keeping stored ratings canonical."""
        choices = (("A", 1.0), ("kA", 1000.0)) if instrument_type == "CT" else (("V", 1.0), ("kV", 1000.0))
        self._commission_primary.clear()
        self._commission_secondary.clear()
        self._commission_display_factors = {"primary": 1.0, "secondary": 1.0}
        for combo in (self._commission_primary_unit, self._commission_secondary_unit):
            combo.clear()
            for label, factor in choices:
                combo.addItem(label, (choices[0][0], factor))
            combo.setCurrentIndex(0)

    def _convert_commission_display_value(self, field: str, line: QLineEdit, combo: QComboBox) -> None:
        """Change the displayed unit without changing the canonical physical quantity."""
        try:
            new_factor = self._display_unit_factor(combo)
        except (TypeError, ValueError):
            return
        old_factor = float(self._commission_display_factors.get(field, 1.0))
        raw = line.text().strip()
        if raw:
            try:
                canonical_value = float(raw) * old_factor
                line.setText(f"{canonical_value / new_factor:.12g}")
            except (TypeError, ValueError, OverflowError):
                line.clear()
        self._commission_display_factors[field] = new_factor

    @staticmethod
    def _display_unit_factor(combo: QComboBox) -> float:
        data = combo.currentData()
        if not isinstance(data, (tuple, list)) or len(data) != 2:
            raise ValueError("Select an explicit commissioning display unit.")
        return float(data[1])

    def _select_binding_for_commissioning(self, *_: Any) -> None:
        if self._refreshing:
            return
        item = self._existing_bindings.currentItem()
        binding_id = str(item.data(Qt.ItemDataRole.UserRole)) if item is not None else ""
        binding = self._persisted_bindings.get(binding_id)
        if binding is None:
            self._commission.setEnabled(False)
            self._commission_status.setText("Select a persisted binding.")
            return
        endpoint = binding.source_endpoint_reference
        endpoint_kind = str(endpoint.get("kind", "")).strip().lower()
        if endpoint_kind not in {"terminal", "bus"}:
            self._commission.setEnabled(False)
            self._commission_status.setText("Commissioning requires an explicit terminal or Bus attachment endpoint.")
            return
        instrument = self._network_elements.get(str(binding.instrument_id))
        instrument_type = self._instrument_kind(instrument) if instrument is not None else None
        if instrument_type not in {"CT", "PT", "CVT"}:
            self._commission.setEnabled(False)
            self._commission_status.setText("The physical instrument is unavailable or unsupported.")
            return
        choices = (
            ("P1_TO_P2", "P2_TO_P1")
            if instrument_type == "CT"
            else ("H1_TO_H2", "H2_TO_H1")
        )
        self._populate_commission_unit_choices(instrument_type)
        self._commission_polarity.clear()
        self._commission_polarity.addItem("Select explicitly…", None)
        for choice in choices:
            self._commission_polarity.addItem(choice, choice)
        record = (getattr(binding, "metadata", {}) or {}).get("instrument_commissioning")
        if isinstance(record, Mapping) and int(record.get("schema_version", 1)) == 2:
            entry_units = (record.get("metadata", {}) or {}).get("entry_display_units", {})
            primary_display = str(entry_units.get("primary", self._commission_primary_unit.currentText()))
            secondary_display = str(entry_units.get("secondary", self._commission_secondary_unit.currentText()))
            self._commission_primary_unit.setCurrentText(primary_display)
            self._commission_secondary_unit.setCurrentText(secondary_display)
            self._commission_primary.setText(
                str(float(record.get("primary_rating", 0.0)) / self._display_unit_factor(self._commission_primary_unit))
            )
            self._commission_secondary.setText(
                str(float(record.get("secondary_rating", 0.0)) / self._display_unit_factor(self._commission_secondary_unit))
            )
            self._commission_revision.setText(str(record.get("commissioning_revision", "")))
            self._commission_polarity.setCurrentText(str(record.get("polarity_convention", "")))
            self._commission_status.setText(
                "Qualified schema-v2 evidence loaded. Ratings are stored canonically; display units are explicit."
            )
        elif isinstance(record, Mapping):
            self._commission_primary.clear()
            self._commission_secondary.clear()
            self._commission_revision.clear()
            self._commission_status.setText(
                "LEGACY-UNQUALIFIED schema-v1 evidence retained unchanged. Re-enter and explicitly confirm both ratings and canonical unit basis to recommission."
            )
        else:
            self._commission_primary.clear()
            self._commission_secondary.clear()
            self._commission_revision.clear()
            self._commission_status.setText(
                f"{instrument_type} commissioning requires explicit primary/secondary ratings, polarity and revision."
            )
        self._commission_ratio.setText(
            f"{instrument_type} {binding.instrument_id} | required ratio: "
            f"{binding.instrument_ratio:g} | phase {binding.phase_or_sequence}"
        )
        self._commission.setEnabled(True)

    def _record_commissioning(self) -> None:
        scope = self._project_scope
        if scope is None or _active_project_scope(self._application) != scope:
            self._commission_status.setText("Commissioning stopped: the active project changed. Reload the editor and reselect the binding.")
            self.refresh()
            return
        item = self._existing_bindings.currentItem()
        binding_id = str(item.data(Qt.ItemDataRole.UserRole)) if item is not None else ""
        binding = self._persisted_bindings.get(binding_id)
        if binding is None:
            self._commission_status.setText("Select a current persisted binding.")
            return
        endpoint = binding.source_endpoint_reference
        endpoint_kind = str(endpoint.get("kind", "")).strip().lower()
        if endpoint_kind not in {"terminal", "bus"}:
            self._commission_status.setText("Commissioning requires a terminal or Bus attachment binding.")
            return
        instrument = self._network_elements.get(str(binding.instrument_id))
        instrument_type = self._instrument_kind(instrument) if instrument is not None else None
        try:
            primary_display = self._commission_primary_unit.currentText()
            secondary_display = self._commission_secondary_unit.currentText()
            primary_unit = str(self._commission_primary_unit.currentData()[0])
            secondary_unit = str(self._commission_secondary_unit.currentData()[0])
            primary_rating = float(self._commission_primary.text().strip()) * self._display_unit_factor(self._commission_primary_unit)
            secondary_rating = float(self._commission_secondary.text().strip()) * self._display_unit_factor(self._commission_secondary_unit)
            if not math.isfinite(primary_rating) or not math.isfinite(secondary_rating):
                raise ValueError("Primary and secondary ratings must be finite.")
            if primary_rating <= 0 or secondary_rating <= 0:
                raise ValueError("Primary and secondary ratings must be positive.")
            if self._commission_polarity.currentData() is None:
                raise ValueError("Select the commissioning polarity convention explicitly.")
            ratio = primary_rating / secondary_rating
            if not math.isfinite(ratio) or not math.isclose(
                ratio, float(binding.instrument_ratio), rel_tol=1e-9, abs_tol=1e-9
            ):
                raise ValueError(
                    f"Commissioned ratio {ratio:g} does not match the persisted binding ratio {binding.instrument_ratio:g}."
                )
            commissioning = ProtectionInstrumentCommissioning(
                commissioning_id=str(uuid4()),
                schema_version=2,
                instrument_type=str(instrument_type),
                instrument_id=str(binding.instrument_id),
                binding_id=str(binding.binding_id),
                channel_id=str(binding.channel_id),
                primary_rating=primary_rating,
                secondary_rating=secondary_rating,
                ratio=ratio,
                polarity_convention=str(self._commission_polarity.currentData()),
                phase_or_sequence=str(binding.phase_or_sequence),
                terminal_id=str(endpoint.get("object_id", "")),
                terminal_role=(
                    f"BUS_ATTACHMENT:{endpoint.get('attachment_id', '')}"
                    if endpoint_kind == "bus"
                    else str(endpoint.get("terminal_role", ""))
                ),
                commissioning_revision=self._commission_revision.text().strip(),
                metadata={
                    "source": "ProtectionMeasurementBindingEditor",
                    "entry_display_units": {
                        "primary": primary_display,
                        "secondary": secondary_display,
                    },
                },
                primary_unit=primary_unit,
                secondary_unit=secondary_unit,
            )
            if _active_project_scope(self._application) != scope:
                raise RuntimeError("Project activation changed before commissioning could be submitted.")
            result = self._application.execute(
                CommissionProtectionMeasurementBindingCommand(
                    binding_id=binding_id,
                    commissioning=commissioning,
                )
            )
            if _active_project_scope(self._application) != scope:
                self._commission_status.setText("Commissioning command returned after the project activation changed; reload the editor before continuing.")
                return
            if not getattr(result, "success", False):
                raise RuntimeError(
                    getattr(result, "message", "Application rejected instrument commissioning.")
                )
        except (KeyError, RuntimeError, TypeError, ValueError, OverflowError) as exc:
            self._commission_status.setText(
                f"Commissioning rejected: {type(exc).__name__}: {exc}"
            )
            return
        self.refresh()
        self._commission_status.setText(
            getattr(result, "message", "CT/PT/CVT commissioning evidence recorded.")
        )


__all__ = ["ProtectionMeasurementBindingEditor"]
