# ============================================================
# File: ui/instrumentation_workspace.py
# GridForge V2 — Instrumentation Equipment Projection
# ============================================================

"""Read-only Instrumentation workspace over Application/Core identities."""

from __future__ import annotations

from ui.core.qt import (QComboBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, Signal)
from core.application.events import (
    ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged,
    NetworkCommitted, ProjectClosed, ProjectLoaded, ProjectTransitionFailed,
    TopologyChanged, MeasurementChannelChanged, AcquisitionAdapterChanged,
    AcquisitionProfileChanged, TemperatureInstrumentInventoryChanged,
    InstrumentationWiringChanged, ProtectionChanged,
    ControlComponentCreated, ControlComponentUpdated, ControlComponentRemoved,
    ControlConnectionCreated, ControlConnectionRemoved,
    ControlDependencyCreated, ControlDependencyRemoved, ControlProgramChanged,
)


class InstrumentationWorkspace(QWidget):
    """Project-scoped RTD/Thermocouple projection; never owns Core equipment or wiring."""

    refresh_requested = Signal()

    # The workspace composes a read-through sensor/channel/consumer projection.
    # Every owning domain invalidates presentation; none of these events mutates data.
    _EVENT_TYPES = (
        ElementCreated, ElementRemoved, ElementUpdated, NetworkChanged,
        NetworkCommitted, TopologyChanged, ProjectLoaded, ProjectClosed,
        ProjectTransitionFailed, MeasurementChannelChanged, AcquisitionAdapterChanged,
        AcquisitionProfileChanged, TemperatureInstrumentInventoryChanged,
        InstrumentationWiringChanged, ProtectionChanged, ControlComponentCreated,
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
        self._commissioning_instrument = QComboBox(self)
        self._commissioning_instrument.setObjectName("TemperatureCommissioningInstrument")
        self._commissioning_reason = QLineEdit(self)
        self._commissioning_reason.setObjectName("TemperatureCommissioningRevocationReason")
        self._commissioning_reason.setPlaceholderText("Reason required for revocation")
        self._approve_commissioning = QPushButton("Approve current evidence", self)
        self._approve_commissioning.setObjectName("ApproveTemperatureCommissioning")
        self._approve_commissioning.clicked.connect(self._approve_selected_commissioning)
        self._revoke_commissioning = QPushButton("Revoke approval", self)
        self._revoke_commissioning.setObjectName("RevokeTemperatureCommissioning")
        self._revoke_commissioning.clicked.connect(self._revoke_selected_commissioning)
        self._commissioning_status = QLabel(
            "Commissioning actions require Edit Mode and a configured organisational identity provider.",
            self,
        )
        self._commissioning_status.setObjectName("TemperatureCommissioningActionStatus")
        self._table = QTableWidget(0, 32, self)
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
            "Physical source status", "Acquisition status", "Route health",
            "Live sample", "Control / Protection consumers", "Reconciliation",
            "Commissioning history",
        ))
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._scope_label)
        layout.addWidget(self._refresh_button)
        commissioning_row = QHBoxLayout()
        commissioning_row.addWidget(QLabel("Temperature instrument", self))
        commissioning_row.addWidget(self._commissioning_instrument, 1)
        commissioning_row.addWidget(self._approve_commissioning)
        commissioning_row.addWidget(self._commissioning_reason, 1)
        commissioning_row.addWidget(self._revoke_commissioning)
        layout.addLayout(commissioning_row)
        layout.addWidget(self._commissioning_status)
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
            acquisition_by_equipment = {
                item.equipment_id: item for item in acquisition_snapshot.items
            }
            diagnostics_by_channel: dict[str, list[Any]] = {}
            for diagnostic in acquisition_snapshot.diagnostics:
                diagnostics_by_channel.setdefault(diagnostic.channel_id, []).append(diagnostic)
            acquisition_unavailable = False
        except (RuntimeError, ValueError):
            acquisition_by_equipment = {}
            acquisition_unavailable = True
        try:
            reconciliations = tuple(self._application.read_temperature_signal_consumer_reconciliation())
            reconciliation_error = None
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            reconciliations = ()
            reconciliation_error = str(exc)
        try:
            route_records = tuple(self._application.read_temperature_sensor_route_health())
            route_health_unavailable = False
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError):
            route_records = ()
            route_health_unavailable = True
        try:
            instrument_details = tuple(self._application.read_temperature_instrument_details())
            instrument_details_error = None
        except (AttributeError, RuntimeError, TypeError, ValueError, KeyError) as exc:
            instrument_details = ()
            instrument_details_error = str(exc)
        by_instrument_sensor: dict[str, list[Any]] = {}
        selected_instrument_id = self._commissioning_instrument.currentData()
        self._commissioning_instrument.clear()
        for item in instrument_details:
            by_instrument_sensor.setdefault(item.sensor_equipment_id, []).append(item)
            self._commissioning_instrument.addItem(
                f"{item.tag} · {item.service} · {item.channel_commissioning_status}",
                item.instrument_id,
            )
        if selected_instrument_id is not None:
            selected_index = self._commissioning_instrument.findData(selected_instrument_id)
            if selected_index >= 0:
                self._commissioning_instrument.setCurrentIndex(selected_index)
        self._approve_commissioning.setEnabled(bool(instrument_details))
        self._revoke_commissioning.setEnabled(bool(instrument_details))
        by_sensor: dict[str, list[Any]] = {}
        for item in reconciliations:
            by_sensor.setdefault(item.sensor_equipment_id, []).append(item)
        by_terminal = {
            (item.equipment_id, item.terminal_role, item.equipment_incarnation_id): item
            for item in route_records
        }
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
            linked = by_sensor.get(equipment.equipment_id, ())
            route = by_terminal.get((equipment.equipment_id, terminal.terminal_role, equipment.equipment_incarnation_id))
            sample_states = sorted({
                f"{item.sample_validity or 'No sample'} ({'available' if item.sample_available else 'unavailable'})"
                for item in linked
            })
            consumers = sorted({
                f"{consumer.endpoint_kind.replace('_', ' ').title()}: {consumer.owner_id}/{consumer.port} [{consumer.status}]"
                for item in linked for consumer in item.consumers
            })
            overall = sorted({item.overall_status for item in linked})
            instrument_rows = by_instrument_sensor.get(equipment.equipment_id, ())
            instrument_status = sorted({
                f"{item.tag}: {item.physical_continuity_status}/{item.join_status}"
                for item in instrument_rows
            })
            instrument_tooltip = "\n".join(
                f"{item.tag} ({item.service}) | sensor={item.sensor_equipment_id} | "
                f"interface={item.interface.get('id') if item.interface else '—'} | "
                f"receiver={item.receiver_input.get('channel_designation') if item.receiver_input else '—'} | "
                f"calibration={item.calibration.get('revision') if item.calibration else '—'} | "
                f"channel={item.measurement_channel_id or '—'} | "
                f"TC type={item.thermocouple_type or '—'} | "
                f"range={item.range_min if item.range_min is not None else '—'}..{item.range_max if item.range_max is not None else '—'} {item.unit or ''} | "
                f"sample={item.channel_reconciliation.get('sample_validity') if item.channel_reconciliation else '—'} | "
                f"commissioning qualification={item.channel_commissioning_status} | "
                f"physical={item.physical_continuity_status} | join={item.join_status} | "
                f"commissioning history: "
                + ("; ".join(
                    f"r{record['revision']} {record['action']} at {record['recorded_at']} "
                    f"(evidence r{record['evidence_revision']}, sha256={record['evidence_fingerprint']}, "
                    f"policy={record['policy_id']}, actor={record['actor_id']}, "
                    f"prepared={record.get('prepared_by') or '—'}, "
                    f"verified={record.get('verified_by') or '—'}, "
                    f"approved={record.get('approved_by') or '—'}, "
                    f"reason={record.get('reason') or '—'}, "
                    f"snapshot={record['evidence_snapshot']})"
                    for record in item.commissioning_history
                ) or "No persisted approval/revocation record") + " | "
                f"projection diagnostics={'; '.join(item.projection_diagnostics) or '—'}"
                for item in instrument_rows
            )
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
                route.status if route is not None else ("Unavailable" if route_health_unavailable else "No route evidence"),
                "; ".join(sample_states) or "No channel sample",
                "; ".join(consumers) or "No Control/Protection consumer",
                " · ".join(part for part in (
                    ", ".join(overall),
                    ", ".join(instrument_status),
                    "Unavailable" if instrument_details_error else "",
                ) if part) or ("No instrument mapping" if not linked and not instrument_rows else "Partial"),
                "; ".join(
                    f"{item.tag}: " + (
                        f"latest r{item.commissioning_history[-1]['revision']} "
                        f"{item.commissioning_history[-1]['action']} "
                        f"({len(item.commissioning_history)} records)"
                        if item.commissioning_history else "No persisted approval/revocation record"
                    )
                    for item in instrument_rows
                ) or "No temperature instrument commissioning history",
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(str(value))
                if column in {30, 31}:
                    tooltip_parts = [part for part in (
                        reconciliation_error, instrument_details_error, instrument_tooltip
                    ) if part]
                    if tooltip_parts:
                        cell.setToolTip("\n".join(tooltip_parts))
                self._table.setItem(row, column, cell)
        self._table.resizeColumnsToContents()


    def _selected_commissioning_instrument_id(self) -> str:
        instrument_id = self._commissioning_instrument.currentData()
        if not isinstance(instrument_id, str) or not instrument_id.strip():
            raise ValueError("Select a temperature instrument before commissioning.")
        return instrument_id

    def _approve_selected_commissioning(self) -> None:
        """Append approval for the selected instrument's freshly captured evidence."""
        if self._disposed:
            return
        try:
            record = self._application.approve_temperature_instrument_commissioning(
                self._selected_commissioning_instrument_id()
            )
        except Exception as exc:
            self._commissioning_status.setText(
                f"Approval not recorded: {type(exc).__name__}: {exc}"
            )
            return
        self._commissioning_status.setText(
            f"Approval appended: record {record.id}, evidence revision {record.evidence_revision}."
        )
        self.refresh()

    def _revoke_selected_commissioning(self) -> None:
        """Append a reasoned provider-authorized revocation; never erase prior approval."""
        if self._disposed:
            return
        reason = self._commissioning_reason.text().strip()
        if not reason:
            self._commissioning_status.setText(
                "Revocation not recorded: enter a reason before revoking approval."
            )
            return
        try:
            record = self._application.revoke_temperature_instrument_commissioning(
                self._selected_commissioning_instrument_id(), reason
            )
        except Exception as exc:
            self._commissioning_status.setText(
                f"Revocation not recorded: {type(exc).__name__}: {exc}"
            )
            return
        self._commissioning_reason.clear()
        self._commissioning_status.setText(
            f"Revocation appended: record {record.id}, evidence revision {record.evidence_revision}."
        )
        self.refresh()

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
