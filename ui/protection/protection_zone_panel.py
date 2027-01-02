from __future__ import annotations

from typing import Any
from uuid import uuid4

from core.application.errors import DomainError
from core.application.commands.protection_configuration_commands import (
    CreateProtectionZoneCommand,
    UpdateProtectionZoneCommand,
    DeleteProtectionZoneCommand,
)
from core.protection.project_configuration import (
    ProtectionZoneConfiguration,
    ProtectionZoneDirectionalGrading,
    ProtectionZoneTimeGrading,
)
from core.model import EquipmentType
from core.model.endpoint_reference import EndpointReference
from core.network.topology_endpoint_reference import TopologyEndpointReference
from ui.core.qt import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    Qt,
)


class ProtectionZonePanel(QGroupBox):
    """Author project-scoped Protection zones through the canonical Application command path."""

    def __init__(self, *, application: Any, parent: Any | None = None) -> None:
        super().__init__("Protection Zones", parent)
        if application is None or not callable(getattr(application, "execute", None)):
            raise TypeError("ProtectionZonePanel requires Application.execute().")
        self._application = application
        self._scope: tuple[str, int] | None = None
        self._zones_by_id: dict[str, ProtectionZoneConfiguration] = {}
        self._selected_zone_id: str | None = None

        self._target_type = QLineEdit(self)
        self._target_type.setObjectName("ProtectionZoneTargetType")
        self._target_type.setPlaceholderText("Canonical Core type, e.g. bus or branch")
        self._target_id = QLineEdit(self)
        self._target_id.setObjectName("ProtectionZoneTargetIdentity")
        self._target_id.setPlaceholderText("Exact Core object identity")
        self._feeder_root = QComboBox(self)
        self._feeder_root.setObjectName("ProtectionZoneFeederRootEndpoint")
        self._feeder_root.addItem("Select exact feeder-root terminal", None)
        self._ct_sequence = QLineEdit(self)
        self._ct_sequence.setObjectName("ProtectionZoneOrderedCTSequence")
        self._ct_sequence.setPlaceholderText("Ordered CT equipment IDs, comma-separated from feeder root")
        self._directional_grading = QLineEdit(self)
        self._directional_grading.setObjectName("ProtectionZoneDirectionalGrading")
        self._directional_grading.setPlaceholderText("primary|backup|FORWARD|scenario|0|0; ...")
        self._time_grading = QLineEdit(self)
        self._time_grading.setObjectName("ProtectionZoneTimeGrading")
        self._time_grading.setPlaceholderText(
            "primary|backup|study|project|activation|scenario|topology|required-CTI-s|evaluated-CTI-s; ..."
        )
        self._relay_ids = self._membership_list("ProtectionZoneRelayMembership")
        self._element_ids = self._membership_list("ProtectionZoneElementMembership")
        self._binding_ids = self._membership_list("ProtectionZoneMeasurementMembership")
        self._trip_target_ids = self._membership_list("ProtectionZoneTripTargets")
        self._membership_catalogs: dict[str, tuple[tuple[str, str], ...]] = {
            "relay": (), "element": (), "binding": (), "breaker": (),
        }

        form = QFormLayout()
        form.addRow("Protected object type", self._target_type)
        form.addRow("Protected object ID", self._target_id)
        form.addRow("Feeder root (exact topology terminal)", self._feeder_root)
        form.addRow("Ordered CT sequence", self._ct_sequence)
        form.addRow("Directional grading records", self._directional_grading)
        form.addRow("Inverse-time CTI grading records", self._time_grading)
        form.addRow("Relay membership (select all that apply)", self._relay_ids)
        form.addRow("Protection elements (select all that apply)", self._element_ids)
        form.addRow("Measurement bindings (required for commissioning)", self._binding_ids)
        form.addRow("Breaker trip targets (required for commissioning)", self._trip_target_ids)

        self._create = QPushButton("Create uncommissioned zone", self)
        self._create.setObjectName("CreateProtectionZone")
        self._create.setAccessibleName("Create Protection zone")
        self._create.setAccessibleDescription(
            "Create a disabled, uncommissioned project-scoped Protection zone "
            "using explicit Core object, relay, element and measurement identities."
        )
        self._create.clicked.connect(self._create_zone)
        self._update = QPushButton("Update selected zone", self)
        self._update.setObjectName("UpdateProtectionZone")
        self._update.setEnabled(False)
        self._update.clicked.connect(self._update_zone)
        self._delete = QPushButton("Delete selected zone", self)
        self._delete.setObjectName("DeleteProtectionZone")
        self._delete.setEnabled(False)
        self._delete.clicked.connect(self._delete_zone)
        self._commission = QPushButton("Commission from current Protection Study", self)
        self._commission.setObjectName("CommissionProtectionZone")
        self._commission.setEnabled(False)
        self._commission.setAccessibleName("Commission Protection zone from current Protection Study")
        self._commission.setAccessibleDescription(
            "Prepare actual ANSI 67 directional operating/polarization evidence, "
            "ANSI 51/51N scenario-bound inverse-time CTI grading, exact Breaker terminal "
            "current duty evidence, and ordered feeder CT evidence "
            "from the active project Study, then persist through the Application command manager."
        )
        self._commission.clicked.connect(self._commission_zone)

        self._table = QTableWidget(0, 8, self)
        self._table.setObjectName("ProtectionZoneInventory")
        self._table.setHorizontalHeaderLabels(
            ("Zone", "Protected object", "Relays", "Elements", "Bindings", "Trip targets", "State", "Topology")
        )
        self._table.setAccessibleName("Protection zone inventory")
        self._table.setAccessibleDescription(
            "Read-only list of project-scoped Protection zones and their explicit memberships."
        )
        self._table.setWordWrap(True)
        self._table.cellClicked.connect(self._select_zone)

        self._status = QLabel(
            "Zone authoring is disabled until an active project is available.", self
        )
        self._status.setObjectName("ProtectionZoneStatus")
        self._status.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        actions = QHBoxLayout()
        actions.addWidget(self._create)
        actions.addWidget(self._update)
        actions.addWidget(self._delete)
        actions.addWidget(self._commission)
        layout.addLayout(actions)
        layout.addWidget(self._table, 1)
        layout.addWidget(self._status)
        self.refresh()

    def _active_scope(self) -> tuple[str, int] | None:
        try:
            lifecycle = self._application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            if (
                lifecycle.state != "ACTIVE"
                or not lifecycle.has_project
                or context is None
                or not isinstance(context.project_id, str)
                or not context.project_id.strip()
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 1
            ):
                return None
            return context.project_id.strip(), generation
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    @staticmethod
    def _membership_list(object_name: str) -> QListWidget:
        widget = QListWidget()
        widget.setObjectName(object_name)
        widget.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        widget.setMaximumHeight(112)
        widget.setAccessibleDescription("Check canonical identities from the active project catalog.")
        return widget

    @staticmethod
    def _checked_identities(widget: QListWidget, *, required: bool, field_name: str) -> tuple[str, ...]:
        values = tuple(
            str(widget.item(index).data(Qt.ItemDataRole.UserRole))
            for index in range(widget.count())
            if widget.item(index).checkState() == Qt.CheckState.Checked
        )
        if required and not values:
            raise ValueError(f"{field_name} requires at least one catalog identity.")
        if len(values) != len(set(values)):
            raise ValueError(f"{field_name} contains duplicate catalog identities.")
        return values

    @staticmethod
    def _populate_membership_list(
        widget: QListWidget, catalog: tuple[tuple[str, str], ...], selected: tuple[str, ...] = ()
    ) -> None:
        widget.clear()
        selected_ids = set(selected)
        available_ids = set()
        for identity, label in catalog:
            available_ids.add(identity)
            item = QListWidgetItem(f"{label}  [{identity}]")
            item.setData(Qt.ItemDataRole.UserRole, identity)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(
                Qt.CheckState.Checked if identity in selected_ids else Qt.CheckState.Unchecked
            )
            widget.addItem(item)
        for identity in sorted(selected_ids - available_ids):
            item = QListWidgetItem(f"UNAVAILABLE — persisted identity  [{identity}]")
            item.setData(Qt.ItemDataRole.UserRole, identity)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            widget.addItem(item)

    def _load_membership_catalogs(self) -> None:
        protection = self._application.read_protection()
        configurations = tuple(self._application.read_protection_function_configurations())
        bindings = tuple(self._application.read_protection_measurement_bindings())
        network = self._application.read_network()
        relay_ids = {
            str(relay.object_id): str(relay.name or relay.object_id)
            for relay in protection.relays
        }
        element_catalog = {
            str(item.element_id): f"{item.function_code} · Relay {item.relay_id}"
            for item in configurations
            if str(item.relay_id) in relay_ids
        }
        binding_catalog = {
            str(item.binding_id): f"{item.measurement_type} {item.phase_or_sequence} · {item.protection_element_id}"
            for item in bindings
            if str(item.protection_element_id) in element_catalog
        }
        breaker_catalog = {}
        for item in network.elements:
            kind = str(item.element_type).strip().upper()
            if "BREAKER" in kind or kind in {"CB", "CIRCUITBREAKER"}:
                breaker_catalog[str(item.object_id)] = str(
                    item.labels.get("name") or item.labels.get("label") or item.object_id
                )
        self._feeder_root.clear()
        self._feeder_root.addItem("Select exact feeder-root terminal", None)
        active_network = getattr(self._application.project_lifecycle, "network", None)
        snapshot = getattr(active_network, "topology_snapshot", None) or getattr(network, "topology_snapshot", None)
        if snapshot is not None:
            seen_bus_roots: set[tuple[str, str]] = set()
            for attachment in snapshot.equipment_bus_attachments:
                endpoint = TopologyEndpointReference.from_terminal(EndpointReference.terminal(
                    equipment_type=EquipmentType(attachment.equipment_type),
                    equipment_id=attachment.equipment_id,
                    terminal_role=attachment.terminal_role,
                ))
                self._feeder_root.addItem(
                    f"{attachment.equipment_type}:{attachment.equipment_id}:{attachment.terminal_role} → {attachment.bus_id}",
                    endpoint,
                )
                if attachment.bus_attachment_id is not None:
                    bus_key = (str(attachment.bus_id), str(attachment.bus_attachment_id))
                    if bus_key not in seen_bus_roots:
                        seen_bus_roots.add(bus_key)
                        bus_endpoint = TopologyEndpointReference.from_bus(EndpointReference.bus(
                            bus_id=attachment.bus_id,
                            attachment_id=attachment.bus_attachment_id,
                        ))
                        self._feeder_root.addItem(
                            f"BUS:{attachment.bus_id}:{attachment.bus_attachment_id}",
                            bus_endpoint,
                        )
        self._membership_catalogs = {
            "relay": tuple(sorted(relay_ids.items())),
            "element": tuple(sorted(element_catalog.items())),
            "binding": tuple(sorted(binding_catalog.items())),
            "breaker": tuple(sorted(breaker_catalog.items())),
        }

    def _render_membership_catalogs(
        self, *, relay_ids: tuple[str, ...] = (), element_ids: tuple[str, ...] = (),
        binding_ids: tuple[str, ...] = (), trip_target_ids: tuple[str, ...] = (),
    ) -> None:
        self._populate_membership_list(self._relay_ids, self._membership_catalogs["relay"], relay_ids)
        self._populate_membership_list(self._element_ids, self._membership_catalogs["element"], element_ids)
        self._populate_membership_list(self._binding_ids, self._membership_catalogs["binding"], binding_ids)
        self._populate_membership_list(self._trip_target_ids, self._membership_catalogs["breaker"], trip_target_ids)

    @staticmethod
    def _identities(value: str, *, required: bool, field_name: str) -> tuple[str, ...]:
        if not isinstance(value, str):
            raise TypeError(f"{field_name} must be text.")
        values = tuple(part.strip() for part in value.split(",") if part.strip())
        if required and not values:
            raise ValueError(f"{field_name} requires at least one explicit identity.")
        if len(values) != len(set(values)):
            raise ValueError(f"{field_name} cannot contain duplicate identities.")
        return values

    def refresh(self) -> None:
        """Refresh only from the current project's immutable Application zone snapshot."""
        scope = self._active_scope()
        self._scope = scope
        self._table.setRowCount(0)
        self._zones_by_id = {}
        self._selected_zone_id = None
        self._create.setEnabled(scope is not None)
        self._update.setEnabled(False)
        self._delete.setEnabled(False)
        self._commission.setEnabled(False)
        if scope is None:
            self._feeder_root.clear()
            self._feeder_root.addItem("Select exact feeder-root terminal", None)
            self._membership_catalogs = {"relay": (), "element": (), "binding": (), "breaker": ()}
            self._render_membership_catalogs()
            self._status.setText("No active project; Protection zone authoring is unavailable.")
            return
        try:
            self._load_membership_catalogs()
            zones = self._application.read_protection_zones()
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            self._membership_catalogs = {"relay": (), "element": (), "binding": (), "breaker": ()}
            self._render_membership_catalogs()
            self._status.setText(f"Protection zone/catalog read failed: {exc}")
            self._create.setEnabled(False)
            return
        if self._active_scope() != scope:
            self._scope = None
            self._create.setEnabled(False)
            self._status.setText("Project activation changed while catalogs/zones were loading; refresh required.")
            return
        self._render_membership_catalogs()
        self._create.setEnabled(bool(self._membership_catalogs["relay"]) and bool(self._membership_catalogs["element"]))
        if any(getattr(zone, "project_id", None) != scope[0] for zone in zones):
            self._scope = None
            self._create.setEnabled(False)
            self._status.setText("A Protection zone belongs to a different project; inventory withheld.")
            return
        for zone in zones:
            if not isinstance(zone, ProtectionZoneConfiguration) or zone.zone_id in self._zones_by_id:
                self._scope = None
                self._create.setEnabled(False)
                self._status.setText("Invalid or duplicate zone identity; inventory withheld.")
                self._table.setRowCount(0)
                self._zones_by_id = {}
                return
            self._zones_by_id[zone.zone_id] = zone
            row = self._table.rowCount()
            self._table.insertRow(row)
            state = "ENABLED" if zone.enabled else "COMMISSIONED" if zone.commissioned else "UNCOMMISSIONED"
            values = (
                zone.zone_id,
                f"{zone.protected_object_type}:{zone.protected_object_id}",
                ", ".join(zone.relay_ids),
                ", ".join(zone.protection_element_ids),
                ", ".join(zone.measurement_binding_ids),
                ", ".join(zone.trip_target_ids),
                state,
                "CURRENT" if zone.topology_revision == self._application.revision.topology_revision
                else f"STALE · stored {zone.topology_revision}",
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, zone.zone_id)
                self._table.setItem(row, column, item)
        self._status.setText(
            f"Project {scope[0]} · activation {scope[1]} · "
            f"{len(zones)} configured Protection zone(s). New zones are created disabled and uncommissioned."
        )

    def _select_zone(self, row: int, _column: int) -> None:
        item = self._table.item(row, 0)
        zone_id = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        zone = self._zones_by_id.get(zone_id)
        if zone is None or self._active_scope() != self._scope:
            self._selected_zone_id = None
            self._update.setEnabled(False)
            self._delete.setEnabled(False)
            self._status.setText("Selected zone is stale; refresh the inventory.")
            return
        self._selected_zone_id = zone.zone_id
        self._target_type.setText(zone.protected_object_type)
        self._target_id.setText(zone.protected_object_id)
        root_index = self._feeder_root.findData(zone.feeder_root_endpoint)
        self._feeder_root.setCurrentIndex(root_index if root_index >= 0 else 0)
        self._ct_sequence.setText(", ".join(zone.expected_ct_sequence_ids))
        self._directional_grading.setText("; ".join(
            "|".join((item.primary_element_id, item.backup_element_id, item.direction,
                      item.scenario_id, str(item.minimum_margin_s), str(item.evaluated_margin_s)))
            for item in zone.directional_grading
        ))
        self._time_grading.setText("; ".join(
            "|".join((item.primary_element_id, item.backup_element_id, item.study_id,
                      item.project_id, str(item.activation_generation), item.scenario_id,
                      str(item.topology_revision), str(item.required_cti_s), str(item.evaluated_cti_s)))
            for item in zone.time_grading
        ))
        self._render_membership_catalogs(
            relay_ids=zone.relay_ids, element_ids=zone.protection_element_ids,
            binding_ids=zone.measurement_binding_ids, trip_target_ids=zone.trip_target_ids,
        )
        editable = not zone.enabled and not zone.commissioned
        fresh = zone.topology_revision == self._application.revision.topology_revision
        self._update.setEnabled(editable and fresh)
        self._delete.setEnabled(editable)
        self._commission.setEnabled(editable and fresh)
        if not editable:
            message = f"Zone {zone.zone_id} is commissioned or enabled; edit/delete are withheld."
        elif not fresh:
            message = (
                f"Zone {zone.zone_id} has stale topology revision {zone.topology_revision}; "
                "editing is withheld pending topology/coverage reconciliation. Deletion remains available."
            )
        else:
            message = f"Selected zone {zone.zone_id}; topology revision is current."
        self._status.setText(message)

    def _build_replacement(self, existing: ProtectionZoneConfiguration) -> ProtectionZoneConfiguration:
        scope = self._scope
        if scope is None or self._active_scope() != scope:
            raise RuntimeError("Project activation is stale; refresh before changing a zone.")
        target_type = self._target_type.text().strip().lower()
        target_id = self._target_id.text().strip()
        if not target_type or not target_id:
            raise ValueError("Protected object type and exact Core object ID are required.")
        relay_ids = self._checked_identities(self._relay_ids, required=True, field_name="Relay membership")
        element_ids = self._checked_identities(self._element_ids, required=True, field_name="Protection element membership")
        binding_ids = self._checked_identities(self._binding_ids, required=False, field_name="Measurement binding membership")
        trip_ids = self._checked_identities(self._trip_target_ids, required=False, field_name="Breaker trip targets")
        current_topology_revision = self._application.revision.topology_revision
        if current_topology_revision != existing.topology_revision:
            raise RuntimeError(
                "Zone topology revision is stale; reconcile topology/coverage before editing this zone."
            )
        root_endpoint = self._feeder_root.currentData()
        if root_endpoint is not None and not isinstance(root_endpoint, TopologyEndpointReference):
            raise TypeError("Feeder root selection is not a canonical topology endpoint.")
        ct_sequence = tuple(part.strip() for part in self._ct_sequence.text().split(",") if part.strip())
        if len(ct_sequence) != len(set(ct_sequence)):
            raise ValueError("Ordered CT sequence contains duplicate equipment identities.")
        grading = self._parse_directional_grading(existing.zone_id)
        time_grading = self._parse_time_grading(existing.zone_id)
        return ProtectionZoneConfiguration(
            zone_id=existing.zone_id, project_id=scope[0],
            protected_object_type=target_type, protected_object_id=target_id,
            relay_ids=relay_ids, protection_element_ids=element_ids,
            measurement_binding_ids=binding_ids,
            topology_revision=existing.topology_revision,
            trip_target_ids=trip_ids, feeder_root_endpoint=root_endpoint,
            expected_ct_sequence_ids=ct_sequence, directional_grading=grading,
            time_grading=time_grading,
            enabled=False, commissioned=False, metadata=existing.metadata,
        )

    def _parse_directional_grading(self, zone_id: str) -> tuple[ProtectionZoneDirectionalGrading, ...]:
        records = []
        raw = self._directional_grading.text().strip()
        if not raw:
            return ()
        for index, entry in enumerate(raw.split(";"), start=1):
            fields = tuple(part.strip() for part in entry.split("|"))
            if len(fields) != 6 or any(not value for value in fields):
                raise ValueError(
                    f"Directional grading entry {index} must contain primary|backup|direction|scenario|min-margin-s|evaluated-margin-s."
                )
            primary, backup, direction, scenario_id, minimum, evaluated = fields
            records.append(ProtectionZoneDirectionalGrading(
                primary_element_id=primary,
                backup_element_id=backup,
                direction=direction,
                scenario_id=scenario_id,
                minimum_margin_s=float(minimum),
                evaluated_margin_s=float(evaluated),
                evidence_id=f"zone-grade:{zone_id}:{scenario_id}:{primary}:{backup}",
            ))
        return tuple(records)

    def _parse_time_grading(self, zone_id: str) -> tuple[ProtectionZoneTimeGrading, ...]:
        records = []
        raw = self._time_grading.text().strip()
        if not raw:
            return ()
        for index, entry in enumerate(raw.split(";"), start=1):
            fields = tuple(part.strip() for part in entry.split("|"))
            if len(fields) != 9 or any(not value for value in fields):
                raise ValueError(
                    f"Time grading entry {index} must contain primary|backup|study|project|activation|scenario|topology|required-CTI-s|evaluated-CTI-s."
                )
            primary, backup, study_id, project_id, activation, scenario_id, topology, required, evaluated = fields
            records.append(ProtectionZoneTimeGrading(
                primary_element_id=primary,
                backup_element_id=backup,
                study_id=study_id,
                project_id=project_id,
                activation_generation=int(activation),
                scenario_id=scenario_id,
                topology_revision=int(topology),
                required_cti_s=float(required),
                evaluated_cti_s=float(evaluated),
                evidence_id=f"protection-study-cti:{study_id}:{scenario_id}:{primary}:{backup}",
            ))
        return tuple(records)

    def _commission_zone(self) -> None:
        zone = self._zones_by_id.get(self._selected_zone_id or "")
        if zone is None or zone.enabled or zone.commissioned:
            self._status.setText("Select an editable, uncommissioned zone before commissioning.")
            return
        try:
            candidate = self._build_replacement(zone)
            if candidate.feeder_root_endpoint is None or not candidate.expected_ct_sequence_ids:
                raise ValueError("Select the exact feeder-root terminal and enter the ordered CT sequence before commissioning.")
            if not candidate.directional_grading:
                raise ValueError("At least one explicit primary/backup directional grading relationship is required.")
            inverse_time_ids = {
                item.element_id for item in self._application.read_protection_function_configurations()
                if item.element_id in candidate.protection_element_ids
                and str(item.function_code).strip().upper() in {"51", "51N"}
            }
            if inverse_time_ids and not candidate.time_grading:
                raise ValueError(
                    "ANSI 51/51N zone members require explicit scenario-bound primary/backup CTI grading records."
                )
            if not candidate.trip_target_ids:
                raise ValueError("At least one explicit Breaker trip target is required for duty commissioning.")
            if self._active_scope() != self._scope:
                raise RuntimeError("Project activation changed before commissioning preparation.")
            commissioned = self._application.prepare_protection_zone_commissioning(candidate)
            result = self._application.execute(UpdateProtectionZoneCommand(zone=commissioned))
            if not getattr(result, "success", False):
                self._status.setText(str(getattr(result, "message", None) or "Protection Zone commissioning was rejected."))
                return
            self._status.setText(
                f"Protection zone {zone.zone_id} commissioned from current Study evidence. "
                "The zone remains disabled until separately enabled by an authorized workflow."
            )
            self.refresh()
        except (AttributeError, DomainError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._status.setText(f"Protection Zone commissioning refused: {exc}")

    def _update_zone(self) -> None:
        zone = self._zones_by_id.get(self._selected_zone_id or "")
        if zone is None or zone.enabled or zone.commissioned:
            self._status.setText("Select an editable, uncommissioned zone before updating.")
            return
        try:
            replacement = self._build_replacement(zone)
            if self._active_scope() != self._scope:
                raise RuntimeError("Project activation changed before update submission.")
            result = self._application.execute(UpdateProtectionZoneCommand(zone=replacement))
            if not getattr(result, "success", False):
                self._status.setText(str(getattr(result, "message", None) or "Zone update rejected."))
                return
            self._status.setText(f"Updated zone {zone.zone_id}; it remains disabled and uncommissioned.")
            self.refresh()
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._status.setText(f"Protection zone was not updated: {exc}")

    def _delete_zone(self) -> None:
        zone = self._zones_by_id.get(self._selected_zone_id or "")
        if zone is None or zone.enabled or zone.commissioned:
            self._status.setText("Select an editable, uncommissioned zone before deleting.")
            return
        answer = QMessageBox.question(
            self, "Delete Protection zone",
            f"Delete uncommissioned Protection zone {zone.zone_id}?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self._active_scope() != self._scope:
            self._status.setText("Project activation is stale; refresh before deletion.")
            return
        try:
            result = self._application.execute(DeleteProtectionZoneCommand(zone_id=zone.zone_id))
            if not getattr(result, "success", False):
                self._status.setText(str(getattr(result, "message", None) or "Zone deletion rejected."))
                return
            self._status.setText(f"Deleted Protection zone {zone.zone_id}.")
            self.refresh()
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._status.setText(f"Protection zone was not deleted: {exc}")

    def _create_zone(self) -> None:
        scope = self._scope
        if scope is None or self._active_scope() != scope:
            self._create.setEnabled(False)
            self._status.setText("Project activation is stale; refresh before creating a Protection zone.")
            return
        try:
            target_type = self._target_type.text().strip().lower()
            target_id = self._target_id.text().strip()
            if not target_type or not target_id:
                raise ValueError("Protected object type and exact Core object ID are required.")
            relay_ids = self._checked_identities(self._relay_ids, required=True, field_name="Relay membership")
            element_ids = self._checked_identities(
                self._element_ids, required=True, field_name="Protection element membership"
            )
            binding_ids = self._checked_identities(
                self._binding_ids, required=False, field_name="Measurement binding membership"
            )
            trip_target_ids = self._checked_identities(
                self._trip_target_ids, required=False, field_name="Breaker trip targets"
            )
            root_endpoint = self._feeder_root.currentData()
            if root_endpoint is not None and not isinstance(root_endpoint, TopologyEndpointReference):
                raise TypeError("Feeder root selection is not a canonical topology endpoint.")
            ct_sequence = tuple(part.strip() for part in self._ct_sequence.text().split(",") if part.strip())
            if len(ct_sequence) != len(set(ct_sequence)):
                raise ValueError("Ordered CT sequence contains duplicate equipment identities.")
            zone_id = str(uuid4())
            grading = self._parse_directional_grading(zone_id)
            time_grading = self._parse_time_grading(zone_id)
            revision = self._application.revision
            topology_revision = revision.topology_revision
            zone = ProtectionZoneConfiguration(
                zone_id=zone_id,
                project_id=scope[0],
                protected_object_type=target_type,
                protected_object_id=target_id,
                relay_ids=relay_ids,
                protection_element_ids=element_ids,
                measurement_binding_ids=binding_ids,
                topology_revision=topology_revision,
                trip_target_ids=trip_target_ids,
                feeder_root_endpoint=root_endpoint,
                expected_ct_sequence_ids=ct_sequence,
                directional_grading=grading,
                time_grading=time_grading,
                enabled=False,
                commissioned=False,
            )
            if self._active_scope() != scope:
                raise RuntimeError("Project activation changed before the zone command was submitted.")
            result = self._application.execute(CreateProtectionZoneCommand(zone=zone))
            if not getattr(result, "success", False):
                message = getattr(result, "message", None) or "Application rejected the Protection zone command."
                self._status.setText(str(message))
                return
            self._status.setText(
                f"Created uncommissioned Protection zone {zone.zone_id}. "
                "The zone remains disabled pending explicit commissioning."
            )
            self.refresh()
        except (AttributeError, KeyError, RuntimeError, TypeError, ValueError) as exc:
            self._status.setText(f"Protection zone was not created: {exc}")

    def dispose(self) -> None:
        """Release the Application reference and clear project-scoped UI state."""
        self._scope = None
        self._selected_zone_id = None
        self._zones_by_id.clear()
        self._membership_catalogs = {
            "relay": (), "element": (), "binding": (), "breaker": (),
        }
        self._application = None
        self._create.setEnabled(False)
        self._update.setEnabled(False)
        self._delete.setEnabled(False)
        self._commission.setEnabled(False)
        self._table.setRowCount(0)
