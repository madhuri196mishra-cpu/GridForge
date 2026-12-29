# ============================================================
# File: ui/instrumentation_workspace.py
# GridForge V2 — Instrumentation Equipment Projection
# ============================================================

"""Read-only Instrumentation workspace over Application/Core identities."""

from __future__ import annotations

from ui.core.qt import QLabel, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, Signal
from core.application.events import (
    ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged,
    NetworkCommitted, ProjectClosed, ProjectLoaded, ProjectTransitionFailed,
    TopologyChanged, MeasurementChannelChanged, InstrumentationWiringChanged,
    TemperatureInstrumentInventoryChanged, AcquisitionProfileChanged, ProtectionChanged,
    ControlComponentCreated, ControlComponentUpdated, ControlComponentRemoved,
    ControlConnectionCreated, ControlConnectionRemoved,
    ControlDependencyCreated, ControlDependencyRemoved, ControlProgramChanged,
)


class InstrumentationWorkspace(QWidget):
    """Project-scoped RTD/Thermocouple projection; never owns Core equipment or wiring."""

    refresh_requested = Signal()

    # The joined view is read-through, never cached. Dependency events
    # invalidate only this visible snapshot; Application/Core authorities remain unchanged.
    _EVENT_TYPES = (
        ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged,
        NetworkCommitted, TopologyChanged, ProjectLoaded, ProjectClosed,
        ProjectTransitionFailed, MeasurementChannelChanged,
        InstrumentationWiringChanged, TemperatureInstrumentInventoryChanged,
        AcquisitionProfileChanged, ProtectionChanged, ControlComponentCreated,
        ControlComponentUpdated, ControlComponentRemoved, ControlConnectionCreated,
        ControlConnectionRemoved, ControlDependencyCreated, ControlDependencyRemoved,
        ControlProgramChanged,
    )

    def __init__(self, *, application, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if application is None or not callable(getattr(application, "read_instrumentation_equipment", None)):
            raise TypeError("InstrumentationWorkspace requires Application.read_instrumentation_equipment().")
        self._application = application
        self._disposed = False
        self._subscriptions: list[tuple[type, object]] = []
        self._scope_label = QLabel("Instrumentation inventory", self)
        self._scope_label.setObjectName("InstrumentationProjectScope")
        self._table = QTableWidget(0, 18, self)
        self._table.setObjectName("InstrumentationEquipmentTerminalTable")
        self._table.setHorizontalHeaderLabels((
            "Equipment", "Equipment ID", "Equipment incarnation", "Type",
            "Configuration", "In service", "Terminal index", "Terminal role",
            "Terminal identity key", "Core endpoint",
        ))
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._scope_label)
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
        self._scope_label.setText(
            f"Project {snapshot.project_id} · activation {snapshot.activation_generation}"
        )
        try:
            reconciliations = tuple(self._application.read_temperature_signal_consumer_reconciliation())
            reconciliation_error = None
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            reconciliations = ()
            reconciliation_error = str(exc)
        try:
            route_records = tuple(self._application.read_temperature_sensor_route_health())
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError):
            route_records = ()
        by_sensor: dict[str, list[object]] = {}
        for item in reconciliations:
            by_sensor.setdefault(item.sensor_equipment_id, []).append(item)
        by_terminal = {(item.equipment_id, item.terminal_role): item for item in route_records}
        rows = [
            (equipment, terminal)
            for equipment in snapshot.equipment
            for terminal in equipment.terminals
        ]
        self._table.setRowCount(len(rows))
        for row, (equipment, terminal) in enumerate(rows):
            linked = by_sensor.get(equipment.equipment_id, ())
            channel_ids = sorted({item.channel_id for item in linked if item.channel_id})
            signal_units = sorted({
                f"{item.signal_type or 'Unknown'} · {item.unit or 'Unit not declared'}"
                for item in linked if item.channel_id
            })
            profile_states = sorted({
                f"{item.acquisition_profile_id or 'No profile'} [{item.acquisition_profile_status}]"
                for item in linked
            })
            producer_states = sorted({
                f"{item.producer_health_status} · {item.producer_health_quality or 'quality unknown'}"
                for item in linked
            })
            sample_states = sorted({
                f"{item.sample_validity or 'No sample'} ({'available' if item.sample_available else 'unavailable'})"
                for item in linked
            })
            consumers = sorted({
                f"{consumer.endpoint_kind.replace('_', ' ').title()}: {consumer.owner_id}/{consumer.port} [{consumer.status}]"
                for item in linked for consumer in item.consumers
            })
            overall = sorted({item.overall_status for item in linked})
            route = by_terminal.get((equipment.equipment_id, terminal.terminal_role))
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
                ", ".join(channel_ids) or "Not assigned",
                "; ".join(signal_units) or "No channel contract",
                route.status if route is not None else "No route evidence",
                "; ".join(profile_states) or "No instrument mapping",
                "; ".join(producer_states) or "No producer health evidence",
                "; ".join(sample_states) or "No channel sample",
                "; ".join(consumers) or "No Control/Protection consumer",
                ", ".join(overall) if overall else (
                    "Unavailable" if reconciliation_error else "No instrument mapping"
                ),
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column in {13, 14, 17} and reconciliation_error:
                    cell.setToolTip(reconciliation_error)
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
