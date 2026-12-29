# ============================================================
# File: ui/instrumentation_workspace.py
# GridForge V2 — Instrumentation Equipment Projection
# ============================================================

"""Read-only Instrumentation workspace over Application/Core identities."""

from __future__ import annotations

from ui.core.qt import QLabel, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, Signal
from core.application.events import (
    ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged,
    NetworkCommitted, ProjectClosed, ProjectLoaded, ProjectTransitionFailed,
    TopologyChanged, MeasurementChannelChanged, AcquisitionAdapterChanged,
    InstrumentationWiringChanged, TemperatureInstrumentInventoryChanged,
    AcquisitionProfileChanged, ProtectionChanged,
    ControlComponentCreated, ControlComponentUpdated, ControlComponentRemoved,
    ControlConnectionCreated, ControlConnectionRemoved,
    ControlDependencyCreated, ControlDependencyRemoved, ControlProgramChanged,
)


class InstrumentationWorkspace(QWidget):
    """Project-scoped RTD/Thermocouple projection; never owns Core equipment or wiring."""

    refresh_requested = Signal()

    # The joined route/consumer projection is read-through; events invalidate
    # only the visible snapshot and never rewrite engineering authorities.
    _EVENT_TYPES = (
        ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged,
        NetworkCommitted, TopologyChanged, ProjectLoaded, ProjectClosed,
        ProjectTransitionFailed, MeasurementChannelChanged, AcquisitionAdapterChanged,
        InstrumentationWiringChanged, TemperatureInstrumentInventoryChanged,
        AcquisitionProfileChanged, ProtectionChanged, ControlComponentCreated,
        ControlComponentUpdated, ControlComponentRemoved, ControlConnectionCreated,
        ControlConnectionRemoved, ControlDependencyCreated, ControlDependencyRemoved,
        ControlProgramChanged,
    )

    def __init__(self, *, application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if (
            application is None
            or not callable(getattr(application, "read_instrumentation_equipment", None))
            or not callable(getattr(application, "read_instrumentation_acquisition_status", None))
        ):
            raise TypeError("InstrumentationWorkspace requires Application instrumentation equipment and acquisition read models.")
        self._application = application
        self._disposed = False
        self._subscriptions: list[tuple[type, object]] = []
        self._scope_label = QLabel("Instrumentation inventory", self)
        self._scope_label.setObjectName("InstrumentationProjectScope")
        self._refresh_button = QPushButton("Refresh inventory and acquisition status", self)
        self._refresh_button.clicked.connect(self.refresh)
        self._table = QTableWidget(0, 31, self)
        self._table.setObjectName("InstrumentationEquipmentTerminalTable")
        self._table.setHorizontalHeaderLabels((
            "Equipment", "Equipment ID", "Equipment incarnation", "Type",
            "Configuration", "In service", "Terminal index", "Terminal role",
            "Terminal identity key", "Core endpoint", "Measurement channel",
            "Acquisition profile", "Adapter ID", "Adapter registered",
            "Channel quality", "Sample validity", "Sample age (s)",
            "Latest producer diagnostic", "Physical source family",
            "Physical interface", "Interface quantity", "Interface unit",
            "Installation", "Monitored equipment", "Monitored point",
            "Physical source status", "Acquisition status",
            "Sensor route health", "Signal / unit", "Control / Protection consumers",
            "Consumer reconciliation",
        ))
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._scope_label)
        layout.addWidget(self._refresh_button)
        layout.addWidget(self._table)
        self.refresh_requested.connect(self.refresh)
        event_bus = getattr(application, "event_bus", None)
        if event_bus is not None:
            subscribe = getattr(event_bus, "subscribe", None)
            if not callable(subscribe):
                raise TypeError("Application event_bus must expose subscribe().")
            for event_type in self._EVENT_TYPES:
                subscribe(event_type, self._on_application_event)
                self._subscriptions.append((event_type, self._on_application_event))
        self.refresh()

    def _on_application_event(self, _event: object) -> None:
        """Queue all event-triggered widget updates onto this QWidget's Qt thread."""
        if not self._disposed:
            self.refresh_requested.emit()

    def refresh(self) -> None:
        """Replace the visible inventory from one current Application snapshot."""
        if self._disposed:
            return
        try:
            snapshot = self._application.read_instrumentation_equipment()
        except RuntimeError:
            self._table.setRowCount(0)
            self._scope_label.setText("No active instrumentation project")
            return
        try:
            acquisition_snapshot = self._application.read_instrumentation_acquisition_status()
            if (
                acquisition_snapshot.project_id != snapshot.project_id
                or acquisition_snapshot.activation_generation != snapshot.activation_generation
            ):
                raise RuntimeError("Acquisition status belongs to a different project activation.")
            acquisition_by_equipment = {
                item.equipment_id: item for item in acquisition_snapshot.items
            }
            diagnostics_by_channel: dict[str, list[Any]] = {}
            for diagnostic in acquisition_snapshot.diagnostics:
                diagnostics_by_channel.setdefault(diagnostic.channel_id, []).append(diagnostic)
            acquisition_unavailable = False
        except (RuntimeError, ValueError):
            acquisition_by_equipment = {}
            diagnostics_by_channel = {}
            acquisition_unavailable = True
        try:
            consumer_reconciliation = tuple(
                self._application.read_temperature_signal_consumer_reconciliation()
            )
            if any(
                item.project_id != snapshot.project_id
                or item.activation_generation != snapshot.activation_generation
                for item in consumer_reconciliation
            ):
                raise RuntimeError("Consumer reconciliation belongs to a different project activation.")
            consumer_by_sensor: dict[str, list[Any]] = {}
            for item in consumer_reconciliation:
                consumer_by_sensor.setdefault(item.sensor_equipment_id, []).append(item)
            consumer_reconciliation_error = None
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            consumer_by_sensor = {}
            consumer_reconciliation_error = str(exc)
        try:
            route_health = tuple(self._application.read_temperature_sensor_route_health())
            if any(
                item.project_id != snapshot.project_id
                or item.activation_generation != snapshot.activation_generation
                for item in route_health
            ):
                raise RuntimeError("Sensor route health belongs to a different project activation.")
            route_by_terminal = {
                (item.equipment_id, item.terminal_role): item for item in route_health
            }
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError):
            route_by_terminal = {}
        self._scope_label.setText(
            f"Project {snapshot.project_id} · activation {snapshot.activation_generation}"
        )
        rows = [
            (equipment, terminal, acquisition_by_equipment.get(equipment.equipment_id))
            for equipment in snapshot.equipment
            for terminal in equipment.terminals
        ]
        self._table.setRowCount(len(rows))
        for row, (equipment, terminal, acquisition) in enumerate(rows):
            values = (
                equipment.name,
                equipment.equipment_id,
                equipment.equipment_incarnation_id or "Legacy / unqualified",
                equipment.equipment_type,
                equipment.configuration,
                "Yes" if equipment.in_service else "No",
                terminal.display_index,
                terminal.terminal_role,
                terminal.terminal_key,
                "Attached" if terminal.connected else "Unattached",
                acquisition.channel_id if acquisition is not None and acquisition.channel_id else "—",
                acquisition.profile_id if acquisition is not None and acquisition.profile_id else "—",
                acquisition.adapter_id if acquisition is not None and acquisition.adapter_id else "—",
                (
                    "Yes" if acquisition.adapter_registered else "No"
                ) if acquisition is not None and acquisition.adapter_id else "—",
                acquisition.channel_quality if acquisition is not None and acquisition.channel_quality else "—",
                acquisition.channel_validity if acquisition is not None and acquisition.channel_validity else "—",
                (
                    f"{acquisition.sample_age_seconds:.3f}"
                    if acquisition is not None and acquisition.sample_age_seconds is not None else "—"
                ),
                (
                    f"{diagnostics_by_channel[acquisition.channel_id][-1].severity}: "
                    f"{diagnostics_by_channel[acquisition.channel_id][-1].code} — "
                    f"{diagnostics_by_channel[acquisition.channel_id][-1].message}"
                    if acquisition is not None and acquisition.channel_id in diagnostics_by_channel else "—"
                ),
                acquisition.physical_source_family if acquisition is not None and acquisition.physical_source_family else "—",
                acquisition.physical_interface_id if acquisition is not None and acquisition.physical_interface_id else "—",
                acquisition.physical_interface_quantity if acquisition is not None and acquisition.physical_interface_quantity else "—",
                acquisition.physical_interface_unit if acquisition is not None and acquisition.physical_interface_unit else "—",
                acquisition.physical_installation_id if acquisition is not None and acquisition.physical_installation_id else "—",
                acquisition.monitored_equipment_id if acquisition is not None and acquisition.monitored_equipment_id else "—",
                acquisition.monitored_point_id if acquisition is not None and acquisition.monitored_point_id else "—",
                acquisition.physical_source_status if acquisition is not None else "—",
                (
                    acquisition.status if acquisition is not None
                    else "Unavailable" if acquisition_unavailable else "No status"
                ),
                (
                    route_by_terminal[(equipment.equipment_id, terminal.terminal_role)].status
                    if (equipment.equipment_id, terminal.terminal_role) in route_by_terminal
                    else "No route evidence"
                ),
                "; ".join(sorted({
                    f"{item.signal_type or 'Unknown'} · {item.unit or 'Unit not declared'}"
                    for item in consumer_by_sensor.get(equipment.equipment_id, ())
                    if item.channel_id
                })) or "No channel contract",
                "; ".join(sorted({
                    f"{consumer.endpoint_kind.replace('_', ' ').title()}: "
                    f"{consumer.owner_id}/{consumer.port} [{consumer.status}]"
                    for item in consumer_by_sensor.get(equipment.equipment_id, ())
                    for consumer in item.consumers
                })) or "No Control/Protection consumer",
                ", ".join(sorted({
                    item.overall_status
                    for item in consumer_by_sensor.get(equipment.equipment_id, ())
                })) or (
                    "Unavailable" if consumer_reconciliation_error else "No instrument mapping"
                ),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column >= 27 and consumer_reconciliation_error:
                    cell.setToolTip(consumer_reconciliation_error)
                self._table.setItem(row, column, cell)
        self._table.resizeColumnsToContents()

    def dispose(self) -> None:
        """Release only this projection's event subscriptions."""
        if self._disposed:
            return
        event_bus = getattr(self._application, "event_bus", None)
        unsubscribe = getattr(event_bus, "unsubscribe", None)
        failures: list[BaseException] = []
        remaining: list[tuple[type, object]] = []
        if callable(unsubscribe):
            for event_type, handler in reversed(self._subscriptions):
                try:
                    unsubscribe(event_type, handler)
                except BaseException as exc:
                    failures.append(exc)
                    remaining.append((event_type, handler))
        else:
            remaining.extend(self._subscriptions)
            if self._subscriptions:
                failures.append(RuntimeError("Application event_bus no longer exposes unsubscribe()."))
        self._subscriptions = list(reversed(remaining))
        if failures:
            raise BaseExceptionGroup(
                "InstrumentationWorkspace event subscription cleanup failed; failed subscriptions remain retryable.",
                failures,
            )
        self._disposed = True


__all__ = ["InstrumentationWorkspace"]
