# ============================================================
# GridForge V2 — CT Secondary Measurement Channel Editor
# ============================================================

"""Engineer-facing CT/PT/CVT secondary-channel authoring surface.

The editor stages presentation values, reads detached configuration and
telemetry snapshots, and submits immutable Application commands. It never
mutates Core equipment or MeasurementChannel objects directly.
"""

from __future__ import annotations

from typing import Any
from threading import get_ident
from weakref import ref

from core.application.errors import ExecutionError
from core.application.events import MeasurementChannelChanged
from core.application.commands.measurement_commands import (
    CreateMeasurementChannelCommand,
    DeleteMeasurementChannelCommand,
    UpdateMeasurementChannelCommand,
)
from ui.projection.projection_state import active_project_document_scope, projection_target_scope
from ui.core.qt import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
    Qt,
    Signal,
)


class CTSecondaryChannelEditor(QGroupBox):
    """Create, inspect, update and delete channels for one selected CT."""

    _queued_measurement_event = Signal(object)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("CT Secondary Measurement Channels", parent)
        self.setObjectName("CTSecondaryChannelEditor")
        self._owner_thread_id = get_ident()
        self._queued_measurement_event.connect(
            self._apply_queued_measurement_event,
            Qt.ConnectionType.QueuedConnection,
        )
        self._application: Any | None = None
        self._target_id: str | None = None
        self._target_type: str | None = None
        self._target_scope: tuple[str, int, str] | None = None
        self._refreshing = False
        self._channels_by_id: dict[str, Any] = {}
        self._samples_by_id: dict[str, Any] = {}
        self._event_callback: Any | None = None
        self._event_bus: Any | None = None
        self._subscription_active = False

        self._channel_selector = QComboBox(self)
        self._channel_selector.setObjectName("CTSecondaryChannelSelector")
        self._channel_selector.setAccessibleName("Existing measurement channel")
        self._channel_selector.setAccessibleDescription("Select an existing CT/PT/CVT secondary measurement channel to inspect or update.")
        self._channel_selector.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._channel_selector.currentIndexChanged.connect(self._load_selected_channel)

        self._channel_id = QLineEdit(self)
        self._channel_id.setObjectName("CTSecondaryChannelId")
        self._channel_id.setPlaceholderText("Unique channel identity")
        self._channel_id.setAccessibleName("Measurement channel ID")
        self._channel_id.setAccessibleDescription("Unique persistent identity for the measurement channel.")
        self._channel_id.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._name = QLineEdit(self)
        self._name.setObjectName("CTSecondaryChannelName")
        self._name.setPlaceholderText("Optional engineer-facing name")
        self._name.setAccessibleName("Measurement channel name")
        self._name.setAccessibleDescription("Optional engineer-facing display name for this channel.")
        self._name.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._terminal = QComboBox(self)
        self._terminal.setObjectName("CTSecondaryTerminal")
        for label, role in (
            ("S1 — CT secondary", "S1"), ("S2 — CT secondary", "S2"),
            ("secondary_a — PT secondary", "secondary_a"),
            ("secondary_b — PT secondary", "secondary_b"),
            ("X1 — CVT secondary", "X1"), ("X2 — CVT secondary", "X2"),
        ):
            self._terminal.addItem(label, role)

        self._phase = QComboBox(self)
        self._terminal.setAccessibleName("Physical instrument secondary terminal")
        self._terminal.setAccessibleDescription("Select the exact CT, PT or CVT physical secondary terminal represented by this channel.")
        self._terminal.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._phase.setObjectName("CTSecondaryChannelPhase")
        for phase in ("A", "B", "C", "N", "AB", "BC", "CA", "THREE_PHASE", "POSITIVE_SEQUENCE", "NEGATIVE_SEQUENCE", "ZERO_SEQUENCE"):
            self._phase.addItem(phase, phase)

        self._nominal = self._number("CTSecondaryNominalValue", 5.0, 0.000001, 100000000.0, 6)
        self._scale = self._number("CTSecondaryScale", 1.0, 0.000001, 100000000.0, 9)
        self._polarity = QComboBox(self)
        self._polarity.setObjectName("CTSecondaryPolarity")
        self._phase.setAccessibleName("Measurement phase or sequence")
        self._phase.setAccessibleDescription("Select the phase, phase pair, neutral or sequence represented by this measurement channel.")
        self._phase.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._polarity.setAccessibleName("Secondary channel polarity")
        self._polarity.setAccessibleDescription("Choose normal or reversed instrument secondary polarity.")
        self._polarity.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._polarity.addItem("+1.0 — normal", 1.0)
        self._polarity.addItem("-1.0 — reversed", -1.0)

        self._producer = QLineEdit(self)
        self._producer.setObjectName("CTSecondaryProducerId")
        self._producer.setPlaceholderText("Exact trusted producer identity")
        self._producer.setAccessibleName("Trusted measurement producer identity")
        self._producer.setAccessibleDescription("Exact producer identity accepted by the Application measurement trust boundary.")
        self._producer.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._timestamp_domain = QLineEdit(self)
        self._timestamp_domain.setObjectName("CTSecondaryTimestampDomain")
        self._timestamp_domain.setPlaceholderText("Must match trusted Application clock domain")
        self._timestamp_domain.setAccessibleName("Measurement timestamp domain")
        self._timestamp_domain.setAccessibleDescription("Timestamp clock domain; it must match the trusted Application clock domain.")
        self._timestamp_domain.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self._stale_after = self._number("CTSecondaryStaleAfter", 2.0, 0.001, 86400.0, 3)

        form = QFormLayout()
        form.addRow("Existing channel", self._channel_selector)
        form.addRow("Channel ID", self._channel_id)
        form.addRow("Name", self._name)
        form.addRow("Physical instrument secondary", self._terminal)
        self._signal_unit = QLabel("CURRENT / A", self)
        form.addRow("Signal / unit", self._signal_unit)
        form.addRow("Phase / sequence", self._phase)
        self._unit = QComboBox(self)
        self._unit.setObjectName("MeasurementChannelUnit")
        self._unit.addItem("A", "A")
        self._unit.addItem("V", "V")
        self._unit.addItem("kV", "kV")
        self._unit.setAccessibleName("Measurement engineering unit")
        self._unit.setAccessibleDescription("Engineering unit used for the secondary measurement values.")
        self._unit.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        form.addRow("Engineering unit", self._unit)
        form.addRow("Nominal secondary value", self._nominal)
        form.addRow("Channel scale", self._scale)
        form.addRow("Polarity", self._polarity)
        form.addRow("Producer identity", self._producer)
        form.addRow("Timestamp domain", self._timestamp_domain)
        form.addRow("Stale after (seconds)", self._stale_after)

        self._status = QLabel(
            "Select a committed Current Transformer to author its S1/S2 channels.",
            self,
        )
        self._status.setObjectName("CTSecondaryChannelStatus")
        self._status.setWordWrap(True)
        self.setAccessibleName("Instrument secondary measurement channel editor")
        self.setAccessibleDescription("Create, inspect, update and delete project-scoped CT/PT/CVT secondary measurement channels.")
        self._signal_unit.setAccessibleName("Measurement signal type and unit")
        self._signal_unit.setAccessibleDescription("Displays the measurement quantity and current engineering unit.")
        self._status.setAccessibleName("Measurement channel editor status")
        self._status.setAccessibleDescription("Reports channel validation, lifecycle and Application command outcomes.")

        self._new_button = QPushButton("New Channel", self)
        self._new_button.setObjectName("NewCTSecondaryChannel")
        self._create_button = QPushButton("Create Channel", self)
        self._create_button.setObjectName("CreateCTSecondaryChannel")
        self._update_button = QPushButton("Update Selected", self)
        self._update_button.setObjectName("UpdateCTSecondaryChannel")
        self._delete_button = QPushButton("Delete Selected", self)
        self._delete_button.setObjectName("DeleteCTSecondaryChannel")
        for button, name, description in (
            (self._new_button, "New measurement channel", "Clear the staged fields to author a new secondary channel."),
            (self._create_button, "Create measurement channel", "Create the staged channel through the Application command boundary."),
            (self._update_button, "Update selected measurement channel", "Update the selected channel through the Application command boundary."),
            (self._delete_button, "Delete selected measurement channel", "Delete the selected channel through the Application command boundary."),
        ):
            button.setAccessibleName(name)
            button.setAccessibleDescription(description)
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        actions = QHBoxLayout()
        actions.addWidget(self._new_button)
        actions.addWidget(self._create_button)
        actions.addWidget(self._update_button)
        actions.addWidget(self._delete_button)

        root = QVBoxLayout(self)
        root.addLayout(form)
        root.addLayout(actions)
        root.addWidget(self._status)

        self._new_button.clicked.connect(self._new_channel)
        self._create_button.clicked.connect(self._create_channel)
        self._update_button.clicked.connect(self._update_channel)
        self._delete_button.clicked.connect(self._delete_channel)
        self._set_enabled(False)
        self.hide()

    @staticmethod
    def _number(
        object_name: str,
        default: float,
        minimum: float,
        maximum: float,
        decimals: int,
    ) -> QDoubleSpinBox:
        control = QDoubleSpinBox()
        control.setObjectName(object_name)
        control.setRange(minimum, maximum)
        control.setDecimals(decimals)
        control.setValue(default)
        control.setAccessibleName(object_name.replace("CTSecondary", "").replace("_", " ").title())
        control.setAccessibleDescription(
            f"Engineering numeric setting {object_name}; permitted range {minimum} to {maximum}."
        )
        control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        return control

    def bind_application(self, application: Any) -> None:
        if application is None or not callable(getattr(application, "execute", None)):
            raise TypeError("CT channel editor requires the canonical Application.execute() boundary.")
        if not callable(getattr(application, "read_measurement_channel_configurations", None)) or not callable(getattr(application, "read_measurement_channels", None)):
            raise TypeError("Application must expose detached channel configuration and telemetry read APIs.")
        self.unbind_application()
        event_bus = getattr(application, "event_bus", None)
        subscribe = getattr(event_bus, "subscribe", None)
        unsubscribe = getattr(event_bus, "unsubscribe", None)
        if not callable(subscribe) or not callable(unsubscribe):
            raise TypeError("Application event bus must expose subscribe() and unsubscribe().")
        owner_ref = ref(self)

        def refresh_owner(event: MeasurementChannelChanged) -> None:
            owner = owner_ref()
            if owner is not None:
                owner._on_measurement_channel_changed(event)

        self._application = application
        self._event_bus = event_bus
        self._event_callback = refresh_owner
        # Retain attempted ownership before acquisition because a custom bus
        # may register the callback and then raise.
        self._subscription_active = True
        try:
            subscribe(MeasurementChannelChanged, refresh_owner)
        except BaseException as subscribe_error:
            try:
                self.unbind_application()
            except BaseException as cleanup_error:
                raise BaseExceptionGroup(
                    "CT measurement-channel subscription failed and rollback remains pending.",
                    [subscribe_error, cleanup_error],
                ) from subscribe_error
            raise
        self._refresh_channels()

    def unbind_application(self) -> None:
        """Release the exact Application event subscription; retain failed ownership for retry."""
        if self._subscription_active:
            event_bus = self._event_bus
            if event_bus is None:
                raise RuntimeError("CT measurement-channel subscription has no retained event bus.")
            event_bus.unsubscribe(MeasurementChannelChanged, self._event_callback)
            self._subscription_active = False
        self._event_callback = None
        self._event_bus = None
        self._application = None
        self._target_scope = None

    def _on_measurement_channel_changed(self, event: MeasurementChannelChanged) -> None:
        if get_ident() != self._owner_thread_id:
            self._queued_measurement_event.emit(event)
            return
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None) if lifecycle is not None else None
        project_id = getattr(context, "project_id", None)
        generation = getattr(lifecycle, "activation_generation", None)
        payload = getattr(event, "payload", {})
        if (
            not isinstance(project_id, str)
            or not project_id.strip()
            or isinstance(generation, bool)
            or not isinstance(generation, int)
            or generation < 1
            or not callable(getattr(payload, "get", None))
            or payload.get("project_id") != project_id
            or payload.get("activation_generation") != generation
        ):
            return
        source_id = payload.get("source_id") if callable(getattr(payload, "get", None)) else None
        previous_source_id = payload.get("previous_source_id") if callable(getattr(payload, "get", None)) else None
        operation = payload.get("operation") if callable(getattr(payload, "get", None)) else None
        if (
            self._target_id is not None
            and (
                operation in {"undo", "redo"}
                or source_id in {None, self._target_id}
                or previous_source_id == self._target_id
            )
        ):
            self._refresh_channels()

    def _apply_queued_measurement_event(self, event: object) -> None:
        if isinstance(event, MeasurementChannelChanged):
            self._on_measurement_channel_changed(event)

    def set_target(self, projection: Any | None) -> None:
        """Show only for a committed CurrentTransformer projection."""
        target_id = None
        if projection is not None and getattr(projection, "identity_kind", None) == "element":
            display_type = str(getattr(projection, "display_type", "")).strip().lower()
            attributes = getattr(projection, "attributes", {}) or {}
            equipment_type = str(attributes.get("equipment_type", "")).strip().lower()
            normalized = display_type.replace(" ", "_").replace("-", "_")
            aliases = {
                "current_transformer": "ct", "currenttransformer": "ct", "ct": "ct",
                "potential_transformer": "pt", "voltage_transformer": "pt", "pt": "pt",
                "capacitive_voltage_transformer": "cvt", "capacitivevoltagetransformer": "cvt", "cvt": "cvt",
            }
            candidate_type = aliases.get(normalized) or aliases.get(equipment_type)
            if candidate_type in {"ct", "pt", "cvt"}:
                candidate = str(getattr(projection, "object_id", "")).strip()
                target_id = candidate or None
                self._target_type = candidate_type
        if target_id is None:
            self._target_type = None
        self._target_id = target_id
        self._target_scope = projection_target_scope(projection) if target_id is not None else None
        if target_id is not None:
            self.setTitle({"ct": "CT Secondary Measurement Channels", "pt": "PT Voltage Secondary Channels", "cvt": "CVT Voltage Secondary Channels"}[self._target_type])
        self.setVisible(target_id is not None)
        self._configure_quantity()
        self._refresh_channels()

    def _configure_quantity(self) -> None:
        is_current = self._target_type == "ct"
        self._signal_unit.setText("CURRENT / A" if is_current else "VOLTAGE / V or kV")
        self._unit.clear()
        if is_current:
            self._unit.addItem("A", "A")
        else:
            self._unit.addItem("V", "V")
            self._unit.addItem("kV", "kV")
        self._nominal.setValue(5.0 if is_current else 110.0)
        self._terminal.setCurrentIndex(0 if is_current else (2 if self._target_type == "pt" else 4))
        self._phase.setCurrentIndex(max(0, self._phase.findData("A")))

    def _set_enabled(self, enabled: bool) -> None:
        for control in (
            self._channel_selector, self._channel_id, self._name, self._terminal,
            self._phase, self._unit, self._nominal, self._scale, self._polarity,
            self._producer, self._timestamp_domain, self._stale_after,
        ):
            control.setEnabled(enabled)
        self._new_button.setEnabled(enabled)
        self._create_button.setEnabled(enabled)
        self._update_button.setEnabled(False)
        self._delete_button.setEnabled(False)

    def _refresh_channels(self) -> None:
        if self._application is None or self._target_id is None:
            self._channels_by_id = {}
            self._samples_by_id = {}
            self._set_enabled(False)
            self._refreshing = True
            try:
                self._channel_selector.clear()
            finally:
                self._refreshing = False
            return
        if self._target_scope is None or active_project_document_scope(self._application) != self._target_scope:
            self._channels_by_id = {}
            self._samples_by_id = {}
            self._set_enabled(False)
            self._refreshing = True
            try:
                self._channel_selector.clear()
            finally:
                self._refreshing = False
            self._status.setText("Measurement-channel view blocked: selected equipment belongs to a stale project activation or SLD document.")
            return
        try:
            channels = tuple(
                item for item in self._application.read_measurement_channel_configurations()
                if item.source_id == self._target_id
                and item.source_equipment_type == self._target_type
                and item.source_terminal_reference is not None
                and item.source_terminal_reference.get("terminal_role") in (
                    {"S1", "S2"} if self._target_type == "ct"
                    else {"secondary_a", "secondary_b"} if self._target_type == "pt"
                    else {"X1", "X2"}
                )
                and item.signal_type == ("CURRENT" if self._target_type == "ct" else "VOLTAGE")
            )
            samples = {
                item.channel_id: item
                for item in self._application.read_measurement_channels()
            }
        except (RuntimeError, TypeError, ValueError) as exc:
            self._channels_by_id = {}
            self._samples_by_id = {}
            self._refreshing = True
            try:
                self._channel_selector.clear()
            finally:
                self._refreshing = False
            self._status.setText(f"Measurement channels unavailable: {exc}")
            self._set_enabled(False)
            return

        self._channels_by_id = {item.channel_id: item for item in channels}
        self._samples_by_id = samples
        self._refreshing = True
        try:
            selected_id = self._channel_selector.currentData()
            self._channel_selector.clear()
            for channel in channels:
                label = (
                    f"{channel.channel_id} · {channel.source_terminal_reference.get('terminal_role')} · "
                    f"{channel.phase}"
                )
                self._channel_selector.addItem(label, channel.channel_id)
            selected_index = self._channel_selector.findData(selected_id)
            if selected_index >= 0:
                self._channel_selector.setCurrentIndex(selected_index)
            elif self._channel_selector.count():
                self._channel_selector.setCurrentIndex(0)
        finally:
            self._refreshing = False

        self._set_enabled(True)
        self._channel_id.setReadOnly(self._channel_selector.currentIndex() >= 0)
        self._update_button.setEnabled(self._channel_selector.currentIndex() >= 0)
        self._delete_button.setEnabled(self._channel_selector.currentIndex() >= 0)
        if channels:
            self._load_selected_channel()
        else:
            self._reset_definition()
            self._status.setText(
                f"{self._target_type.upper()} {self._target_id}: no secondary measurement channels are authored yet. "
                "A channel remains unavailable until a trusted producer publishes an authenticated sample."
            )

    def _load_selected_channel(self, *_args: Any) -> None:
        if self._refreshing or self._application is None:
            return
        channel_id = self._channel_selector.currentData()
        if not channel_id:
            self._channel_id.setReadOnly(False)
            self._update_button.setEnabled(False)
            self._delete_button.setEnabled(False)
            return
        channel = self._channels_by_id.get(str(channel_id))
        if channel is None:
            return
        self._channel_id.setText(channel.channel_id)
        self._channel_id.setReadOnly(True)
        self._name.setText(channel.name or "")
        self._terminal.setCurrentIndex(max(0, self._terminal.findData(channel.source_terminal_reference.get("terminal_role"))))
        self._phase.setCurrentIndex(max(0, self._phase.findData(channel.phase)))
        self._unit.setCurrentIndex(max(0, self._unit.findData(channel.unit)))
        self._nominal.setValue(float(channel.nominal_value or (5.0 if self._target_type == "ct" else 110.0)))
        self._scale.setValue(float(channel.scale or 1.0))
        self._polarity.setCurrentIndex(max(0, self._polarity.findData(float(channel.polarity or 1.0))))
        self._producer.setText(channel.producer_id or "")
        self._producer.setReadOnly(True)
        self._timestamp_domain.setText(channel.timestamp_domain or "")
        self._timestamp_domain.setReadOnly(True)
        self._stale_after.setValue(float(channel.stale_after or 2.0))
        self._update_button.setEnabled(True)
        self._delete_button.setEnabled(True)
        sample = getattr(self, "_samples_by_id", {}).get(channel.channel_id)
        self._status.setText(
            f"{channel.channel_id} · {channel.source_terminal_reference.get('terminal_role')} · "
            + (
                f"{sample.quality} / {sample.validity} · "
                + ("live sample available" if sample.available else "awaiting trusted sample")
                if sample is not None else "sample telemetry unavailable"
            )
        )

    def _new_channel(self) -> None:
        self._refreshing = True
        try:
            self._channel_selector.setCurrentIndex(-1)
        finally:
            self._refreshing = False
        self._reset_definition()
        self._status.setText("Enter a channel ID and explicit producer identity, then create the selected instrument's voltage/current secondary channel.")

    def _reset_definition(self) -> None:
        self._channel_id.clear()
        self._channel_id.setReadOnly(False)
        self._name.clear()
        self._configure_quantity()
        self._scale.setValue(1.0)
        self._polarity.setCurrentIndex(0)
        self._producer.clear()
        self._producer.setReadOnly(False)
        self._timestamp_domain.setText(
            str(getattr(self._application, "measurement_clock_domain", None) or "")
        )
        self._timestamp_domain.setReadOnly(True)
        self._stale_after.setValue(2.0)
        self._update_button.setEnabled(False)
        self._delete_button.setEnabled(False)

    def _definition(self) -> dict[str, Any]:
        if not self._target_id or self._target_type not in {"ct", "pt", "cvt"}:
            raise RuntimeError("Select a committed CT, PT or CVT first.")
        channel_id = self._channel_id.text().strip()
        producer_id = self._producer.text().strip()
        timestamp_domain = self._timestamp_domain.text().strip()
        if not channel_id:
            raise ValueError("Channel ID is required.")
        if not producer_id:
            raise ValueError("Producer identity is required; it is never inferred.")
        if not timestamp_domain:
            raise ValueError("A trusted Application measurement clock domain must be configured before authoring channels.")
        if self._application is not None and timestamp_domain != getattr(self._application, "measurement_clock_domain", None):
            raise ValueError("Channel timestamp domain must match the configured trusted Application clock domain.")
        terminal_role = str(self._terminal.currentData())
        return {
            "channel_id": channel_id,
            "name": self._name.text().strip(),
            "source": self._target_id,
            "source_terminal": {
                "kind": "terminal",
                "equipment_type": self._target_type,
                "object_id": self._target_id,
                "terminal_role": terminal_role,
            },
            "signal_type": "CURRENT" if self._target_type == "ct" else "VOLTAGE",
            "phase": str(self._phase.currentData()),
            "unit": str(self._unit.currentData()),
            "nominal_value": float(self._nominal.value()),
            "scale": float(self._scale.value()),
            "polarity": float(self._polarity.currentData()),
            "producer_id": producer_id,
            "timestamp_domain": timestamp_domain,
            "stale_after": float(self._stale_after.value()),
        }

    def _submit(self, command: Any, success_message: str) -> None:
        target_scope = self._target_scope
        target_id = self._target_id
        target_type = self._target_type
        try:
            if (
                target_scope is None
                or active_project_document_scope(self._application) != target_scope
                or (self._target_scope, self._target_id, self._target_type) != (target_scope, target_id, target_type)
            ):
                raise RuntimeError("Measurement-channel edit blocked: selected equipment belongs to a stale project activation or SLD document.")
            result = self._application.execute(command)
            if not getattr(result, "success", False):
                raise ValueError(getattr(result, "message", None) or "Application rejected the channel command.")
        except (ExecutionError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._status.setText(f"Channel change rejected: {exc}")
            return
        self._status.setText(success_message)
        self._refresh_channels()

    def _create_channel(self) -> None:
        try:
            definition = self._definition()
            command = CreateMeasurementChannelCommand(definition=definition)
        except (TypeError, ValueError, RuntimeError) as exc:
            self._status.setText(f"Channel definition invalid: {exc}")
            return
        self._submit(command, f"Created {self._target_type.upper()} secondary channel {definition['channel_id']}.")

    def _update_channel(self) -> None:
        channel_id = self._channel_selector.currentData()
        if not channel_id:
            self._status.setText("Select an existing channel to update.")
            return
        try:
            definition = self._definition()
            command = UpdateMeasurementChannelCommand(
                channel_id=str(channel_id),
                definition=definition,
            )
        except (TypeError, ValueError, RuntimeError) as exc:
            self._status.setText(f"Channel definition invalid: {exc}")
            return
        self._submit(command, f"Updated {self._target_type.upper()} secondary channel {channel_id}.")

    def _delete_channel(self) -> None:
        channel_id = self._channel_selector.currentData()
        if not channel_id:
            self._status.setText("Select an existing channel to delete.")
            return
        self._submit(
            DeleteMeasurementChannelCommand(channel_id=str(channel_id)),
            f"Deleted CT secondary channel {channel_id}.",
        )


MeasurementSecondaryChannelEditor = CTSecondaryChannelEditor

__all__ = ["CTSecondaryChannelEditor", "MeasurementSecondaryChannelEditor"]
