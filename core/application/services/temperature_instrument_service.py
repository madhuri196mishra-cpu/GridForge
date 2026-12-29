"""Project-scoped Application authority for BTD/OTD/WTD inventory."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from core.application.command import Command
from core.application.commands.temperature_instrument_commands import (
    SET_TEMPERATURE_INSTRUMENT_INVENTORY, SetTemperatureInstrumentInventoryCommand,
)
from core.application.results import ApplicationResult
from core.application.read_models import TemperatureSensorTerminalReadModel, TemperatureSensorRouteHealthReadModel
from core.application.transaction import Transaction
from core.model.temperature_instrument import (
    TemperatureAlarmTripBinding, TemperatureInstrument, TemperatureInstrumentInventory,
    TemperatureInterfaceDevice,
)


@dataclass(frozen=True, slots=True)
class TemperatureInstrumentServiceState:
    project_id: str | None
    activation_generation: int
    network: Any | None
    inventory: TemperatureInstrumentInventory


class TemperatureInstrumentService:
    """Own temperature inventory activation, terminal resolution and mutation."""

    def __init__(self, instrumentation_wiring_service: Any | None = None) -> None:
        if instrumentation_wiring_service is not None and not hasattr(instrumentation_wiring_service, "inventory"):
            raise TypeError("instrumentation_wiring_service must expose the canonical wiring inventory.")
        self._instrumentation_wiring_service = instrumentation_wiring_service
        self._measurement_channels_provider: Any | None = None
        self._project_id: str | None = None
        self._activation_generation = 0
        self._network: Any | None = None
        self._inventory = TemperatureInstrumentInventory()

    def bind_measurement_channels_provider(self, provider: Any | None) -> None:
        if provider is not None and not callable(provider):
            raise TypeError("measurement channels provider must be callable or None.")
        self._measurement_channels_provider = provider

    def unbind_measurement_channels_provider(self, provider: Any) -> bool:
        """Release only the matching measurement-channel provider owner."""
        if not callable(provider):
            raise TypeError("measurement channels provider must be callable.")
        if self._measurement_channels_provider != provider:
            return False
        self._measurement_channels_provider = None
        return True

    def validate_measurement_channels(self, channels: Any | None = None) -> None:
        if channels is None:
            provider = self._measurement_channels_provider
            channels = provider() if provider is not None else {}
        if not isinstance(channels, dict):
            channels = dict(channels)
        interfaces = {item.id: item for item in self._inventory.interfaces}
        for instrument in self._inventory.instruments:
            if instrument.input_mode.value != "DIRECT_SENSOR" and instrument.sensor_input_mappings:
                interface = interfaces[instrument.interface_equipment_id]
                mapped_inputs = {item.interface_terminal.canonical_identity for item in instrument.sensor_input_mappings}
                declared_inputs = {item.canonical_identity for item in interface.input_terminals}
                mapped_sensors = {item.sensor_terminal.canonical_identity for item in instrument.sensor_input_mappings}
                declared_sensors = {item.canonical_identity for item in instrument.sensor_terminals}
                if mapped_inputs != declared_inputs or mapped_sensors != declared_sensors:
                    raise ValueError(
                        f"Temperature instrument '{instrument.id}' terminal map must cover every declared sensor and interface input pin exactly once."
                    )
                if any(item.interface_terminal not in interface.input_terminals for item in instrument.sensor_input_mappings):
                    raise ValueError(f"Temperature instrument '{instrument.id}' maps to an undeclared interface input pin.")
            channel_id = instrument.measurement_channel_id
            if channel_id is None:
                continue
            channel = channels.get(channel_id)
            if channel is None:
                raise ValueError(f"Temperature instrument '{instrument.id}' references missing MeasurementChannel '{channel_id}'.")
            if getattr(getattr(channel, "signal_type", None), "value", None) != "TEMPERATURE":
                raise ValueError(f"Temperature instrument '{instrument.id}' requires a TEMPERATURE MeasurementChannel.")
            if instrument.unit is None or channel.unit != instrument.unit:
                raise ValueError(f"Temperature instrument '{instrument.id}' requires an explicit unit matching its MeasurementChannel.")
            expected_source = instrument.sensor_equipment_id
            expected_terminals = instrument.sensor_terminals
            if instrument.input_mode.value != "DIRECT_SENSOR":
                interface = interfaces[instrument.interface_equipment_id]
                expected_source = interface.id
                expected_terminals = interface.output_terminals
                if interface.measurement_channel_id not in (None, channel_id):
                    raise ValueError(f"Temperature interface '{interface.id}' references a different MeasurementChannel.")
                if channel.unit != interface.output_unit:
                    raise ValueError(f"Temperature channel unit does not match interface '{interface.id}' output unit.")
            if getattr(channel, "source_id", None) != expected_source:
                raise ValueError(f"Temperature channel '{channel_id}' source does not match the declared sensor/interface.")
            source_terminal = getattr(channel, "source_terminal", None)
            if source_terminal is None or not any(
                item.equipment_id == expected_source and item.terminal_role == source_terminal.terminal_role
                for item in expected_terminals
            ):
                raise ValueError(f"Temperature channel '{channel_id}' source terminal is not one of the declared physical output terminals.")

    @property
    def project_id(self) -> str | None:
        return self._project_id

    @property
    def activation_generation(self) -> int:
        return self._activation_generation

    @property
    def inventory(self) -> TemperatureInstrumentInventory:
        return self._inventory

    def sensor_terminal_catalog(self) -> tuple[TemperatureSensorTerminalReadModel, ...]:
        """Expose exact active Network RTD/Thermocouple terminals as detached values."""
        if self._project_id is None or self._network is None or self._activation_generation < 1:
            raise RuntimeError("Sensor terminal catalogue requires an active project.")
        records: list[TemperatureSensorTerminalReadModel] = []
        for equipment_type, collection_name in (("RTD", "rtds"), ("THERMOCOUPLE", "thermocouples")):
            collection = getattr(self._network, collection_name, None)
            if collection is None:
                raise RuntimeError(f"Canonical Network does not expose {collection_name}.")
            for equipment in tuple(collection):
                if self._network.get_by_identity(equipment.id) is not equipment:
                    raise ValueError(f"Sensor {equipment.id!r} is not the exact registered Network object.")
                configuration_value = (
                    getattr(equipment, "wiring_configuration", None)
                    if equipment_type == "RTD" else getattr(equipment, "thermocouple_type", None)
                )
                configuration = getattr(configuration_value, "value", configuration_value)
                if not isinstance(configuration, str) or not configuration.strip():
                    raise ValueError(f"Sensor {equipment.id!r} has no canonical configuration.")
                incarnation_id = equipment.equipment_incarnation_id
                if not isinstance(incarnation_id, str) or not incarnation_id.strip():
                    raise ValueError(
                        f"Sensor {equipment.id!r} has no qualified equipment incarnation; "
                        "recommission it before using it as a new physical route endpoint."
                    )
                for order, terminal in enumerate(tuple(getattr(equipment, "terminals", ()))):
                    if getattr(terminal, "owner", None) is not equipment:
                        raise ValueError(f"Sensor terminal {equipment.id!r}:{getattr(terminal, 'role', None)!r} has a mismatched Core owner.")
                    role = getattr(terminal, "role", None)
                    if not isinstance(role, str) or not role.strip():
                        raise ValueError(f"Sensor {equipment.id!r} has a terminal without a canonical role.")
                    records.append(TemperatureSensorTerminalReadModel(
                        project_id=self._project_id,
                        activation_generation=self._activation_generation,
                        equipment_id=equipment.id,
                        equipment_incarnation_id=incarnation_id,
                        equipment_type=equipment_type,
                        equipment_name=equipment.name or equipment.id,
                        terminal_role=role,
                        terminal_order=order,
                        configuration=configuration,
                        in_service=equipment.in_service,
                        connected=terminal.is_connected,
                    ))
        identities = tuple(item.canonical_identity for item in records)
        if len(identities) != len(set(identities)):
            raise ValueError("Canonical sensor terminal catalogue contains duplicate equipment/role identities.")
        return tuple(sorted(records, key=lambda item: (item.equipment_type, item.equipment_id, item.terminal_order)))


    def sensor_route_health_catalog(self) -> tuple[TemperatureSensorRouteHealthReadModel, ...]:
        """Project active and historical RTD/Thermocouple route evidence without mutation."""
        if self._project_id is None or self._network is None or self._activation_generation < 1:
            raise RuntimeError("Sensor route-health reads require an active project.")
        terminals = self.sensor_terminal_catalog()
        wiring_inventory = (
            self._instrumentation_wiring_service.inventory
            if self._instrumentation_wiring_service is not None else None
        )
        carriers = (
            tuple(getattr(wiring_inventory, "cores", ()))
            + tuple(getattr(wiring_inventory, "panel_wires", ()))
            if wiring_inventory is not None else ()
        )
        carrier_refs: list[tuple[Any, Any]] = []
        for carrier in carriers:
            for reference in tuple(getattr(carrier, "terminal_path", ())):
                carrier_refs.append((carrier, reference))

        known_sensor_types = {item.equipment_id: item.equipment_type for item in terminals}
        for instrument in self._inventory.instruments:
            sensor_id = getattr(instrument, "sensor_equipment_id", None)
            technology = getattr(getattr(instrument, "sensor_technology", None), "value", None)
            if isinstance(sensor_id, str) and technology in {"RTD", "THERMOCOUPLE"}:
                known_sensor_types.setdefault(sensor_id, technology)

        records: list[TemperatureSensorRouteHealthReadModel] = []
        represented: set[tuple[str, str, str | None]] = set()
        for terminal in terminals:
            matches = [
                (carrier, reference) for carrier, reference in carrier_refs
                if reference.equipment_id == terminal.equipment_id
                and reference.terminal_role == terminal.terminal_role
            ]
            active_exact: list[Any] = []
            historical_exact: list[Any] = []
            stale: list[Any] = []
            replaced: list[Any] = []
            for carrier, reference in matches:
                status = str(getattr(carrier, "lifecycle_status", "PLANNED")).upper()
                if reference.equipment_incarnation_id is None:
                    stale.append(carrier)
                elif reference.equipment_incarnation_id != terminal.equipment_incarnation_id:
                    replaced.append(carrier)
                elif status in {"PLANNED", "INSTALLED"}:
                    active_exact.append(carrier)
                elif status in {"RETIRED", "REPLACED"}:
                    historical_exact.append(carrier)
            if not terminal.in_service:
                health = "OUT_OF_SERVICE"
                diagnostics = ("Sensor is marked out of service; route evidence is retained unchanged.",)
            elif active_exact:
                health = "HEALTHY"
                diagnostics = ()
            elif stale:
                health = "STALE"
                diagnostics = ("An active or historical route reference lacks equipment-incarnation evidence.",)
            elif replaced:
                health = "REPLACED"
                diagnostics = ("Route references a different equipment incarnation; the current sensor is not silently substituted.",)
            elif historical_exact:
                health = "HISTORICAL"
                diagnostics = ("Only retired or replaced physical route records reference this terminal.",)
            else:
                health = "DISCONNECTED"
                diagnostics = ("No active canonical cable-core or panel-wire route references this terminal.",)
            route_carriers = active_exact + historical_exact + stale + replaced
            route_ids = tuple(
                str(getattr(carrier, "id", "")) for carrier in route_carriers
                if getattr(carrier, "id", None) is not None
            )
            records.append(TemperatureSensorRouteHealthReadModel(
                project_id=terminal.project_id,
                activation_generation=terminal.activation_generation,
                equipment_id=terminal.equipment_id,
                equipment_incarnation_id=terminal.equipment_incarnation_id,
                equipment_type=terminal.equipment_type,
                equipment_name=terminal.equipment_name,
                terminal_role=terminal.terminal_role,
                status=health,
                route_ids=route_ids,
                diagnostics=diagnostics,
            ))
            represented.add((terminal.equipment_id, terminal.terminal_role, terminal.equipment_incarnation_id))

        # Preserve route evidence for endpoints no longer represented by the active
        # Network catalogue. These records are explicitly historical/stale, never
        # promoted to an active endpoint or used to synthesize a Core identity.
        grouped: dict[tuple[str, str, str | None], list[tuple[Any, Any]]] = {}
        for carrier, reference in carrier_refs:
            equipment_type = known_sensor_types.get(reference.equipment_id)
            if equipment_type not in {"RTD", "THERMOCOUPLE"}:
                continue
            key = (reference.equipment_id, reference.terminal_role, reference.equipment_incarnation_id)
            if key not in represented:
                grouped.setdefault(key, []).append((carrier, reference))
        for (equipment_id, role, incarnation_id), matches in grouped.items():
            try:
                equipment = self._network.get_by_identity(equipment_id)
            except (KeyError, TypeError, ValueError):
                equipment = None
            if equipment is None:
                health = "MISSING"
                name = equipment_id
                diagnostics = ("Referenced sensor is not present in the active Network; historical route data is preserved.",)
            elif incarnation_id is None:
                health = "STALE"
                name = getattr(equipment, "name", "") or equipment_id
                diagnostics = ("Legacy route reference has no equipment-incarnation evidence.",)
            elif getattr(equipment, "equipment_incarnation_id", None) != incarnation_id:
                health = "REPLACED"
                name = getattr(equipment, "name", "") or equipment_id
                diagnostics = ("Route reference belongs to a retired sensor incarnation.",)
            elif not bool(getattr(equipment, "in_service", False)):
                health = "OUT_OF_SERVICE"
                name = getattr(equipment, "name", "") or equipment_id
                diagnostics = ("Sensor is out of service; route evidence is retained unchanged.",)
            else:
                health = "HISTORICAL"
                name = getattr(equipment, "name", "") or equipment_id
                diagnostics = ("Only non-current route evidence references this terminal.",)
            records.append(TemperatureSensorRouteHealthReadModel(
                project_id=self._project_id,
                activation_generation=self._activation_generation,
                equipment_id=equipment_id,
                equipment_incarnation_id=incarnation_id,
                equipment_type=known_sensor_types[equipment_id],
                equipment_name=name,
                terminal_role=role,
                status=health,
                route_ids=tuple(str(getattr(carrier, "id", "")) for carrier, _ in matches if getattr(carrier, "id", None) is not None),
                diagnostics=diagnostics,
            ))
        return tuple(sorted(records, key=lambda item: (item.equipment_type, item.equipment_name.casefold(), item.equipment_id, item.terminal_role, item.equipment_incarnation_id or "")))

    def snapshot_state(self) -> TemperatureInstrumentServiceState:
        return TemperatureInstrumentServiceState(
            self._project_id, self._activation_generation, self._network, self._inventory,
        )

    def restore_state(self, state: TemperatureInstrumentServiceState) -> None:
        if not isinstance(state, TemperatureInstrumentServiceState):
            raise TypeError("state must be a TemperatureInstrumentServiceState.")
        self._project_id, self._activation_generation = state.project_id, state.activation_generation
        self._network, self._inventory = state.network, state.inventory

    @staticmethod
    def _validate_terminal(network: Any, reference: Any, wiring_inventory: Any | None = None) -> None:
        terminal_blocks = {
            item.id: item for item in getattr(wiring_inventory, "terminal_blocks", ())
        }
        terminal_points = {
            item.id: item for item in getattr(wiring_inventory, "terminal_points", ())
        }
        block = terminal_blocks.get(reference.equipment_id)
        if reference.terminal_point_id is not None:
            point = terminal_points.get(reference.terminal_point_id)
            if point is None:
                raise ValueError(
                    f"Temperature terminal point '{reference.terminal_point_id}' is not registered in the active wiring inventory."
                )
            if (
                block is None
                or point.terminal_block_id != reference.equipment_id
                or point.terminal_number != reference.terminal_role
                or point.designation != reference.designation
            ):
                raise ValueError(
                    f"Temperature terminal point '{reference.terminal_point_id}' does not match its declared terminal-block reference."
                )
            if block.lifecycle_status not in {"PLANNED", "INSTALLED"}:
                raise ValueError(
                    f"Temperature terminal point '{reference.terminal_point_id}' belongs to a non-active terminal block."
                )
            if point.lifecycle_status not in {"PLANNED", "INSTALLED"}:
                raise ValueError(
                    f"Temperature terminal point '{reference.terminal_point_id}' is not active."
                )
            return
        if block is not None:
            raise ValueError(
                f"Temperature terminal-block reference '{reference.equipment_id}:{reference.terminal_role}' "
                "must carry a stable terminal_point_id."
            )
        try:
            equipment = network.get_by_identity(reference.equipment_id)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Temperature terminal owner '{reference.equipment_id}' is not registered in the active Network."
            ) from exc
        if getattr(equipment, "id", None) != reference.equipment_id:
            raise ValueError("Temperature terminal resolved to a different Core equipment identity.")
        if reference.equipment_incarnation_id is not None and getattr(
            equipment, "equipment_incarnation_id", None
        ) != reference.equipment_incarnation_id:
            raise ValueError(
                "Temperature terminal belongs to a different equipment incarnation; recommission the endpoint."
            )
        terminals = getattr(equipment, "terminals", None)
        if terminals is None:
            raise ValueError(f"Temperature terminal owner '{reference.equipment_id}' exposes no Core terminals.")
        matches = [t for t in terminals if t.role == reference.terminal_role and t.owner is equipment]
        if len(matches) != 1:
            raise ValueError(
                f"Temperature terminal {reference.equipment_id}:{reference.terminal_role} "
                f"resolved to {len(matches)} Core terminals; exactly one is required."
            )

    @classmethod
    def _validate_inventory(
        cls, network: Any, inventory: TemperatureInstrumentInventory, wiring_inventory: Any | None = None
    ) -> None:
        refs = []
        for instrument in inventory.instruments:
            refs.extend(instrument.sensor_terminals)
            refs.extend(instrument.receiver_terminals)
            for mapping in instrument.sensor_input_mappings:
                refs.extend((mapping.sensor_terminal, mapping.interface_terminal))
        for interface in inventory.interfaces:
            refs.extend(interface.input_terminals)
            refs.extend(interface.output_terminals)
        for receiver in inventory.receiver_inputs:
            refs.extend(receiver.terminals)
        seen = set()
        for reference in refs:
            if reference.canonical_identity in seen:
                continue
            seen.add(reference.canonical_identity)
            cls._validate_terminal(network, reference, wiring_inventory)

    @staticmethod
    def _has_physical_route(
        wiring_inventory: Any, starts: tuple[Any, ...], ends: tuple[Any, ...], *,
        thermocouple_type: str | None = None, polarity: str | None = None,
        thermocouple_cable_specs: tuple[Any, ...] = (),
    ) -> bool:
        """Return whether every declared terminal has a path to the opposite endpoint set.

        Edges come only from ordered terminal paths in canonical cable cores and
        panel wires. Signal bindings and MeasurementChannel IDs are not treated
        as evidence of physical continuity.
        """
        adjacency: dict[tuple[str, str, str | None], set[tuple[str, str, str | None]]] = {}
        cable_by_id = {item.id: item for item in wiring_inventory.cables}
        for carrier in tuple(wiring_inventory.cores) + tuple(wiring_inventory.panel_wires):
            if getattr(carrier, "lifecycle_status", "PLANNED") not in {"PLANNED", "INSTALLED"}:
                continue
            role = getattr(getattr(carrier, "role", None), "value", getattr(carrier, "role", None))
            if role not in {"SIGNAL", "RETURN", "COMMUNICATION"}:
                continue
            if thermocouple_type is not None:
                if (getattr(carrier, "thermocouple_type", None) != thermocouple_type
                        or getattr(carrier, "thermocouple_polarity", None) != polarity
                        or not getattr(carrier, "conductor_material", None)):
                    continue
                if hasattr(carrier, "cable_id"):
                    cable = cable_by_id.get(carrier.cable_id)
                    if cable is None or not cable.cable_type or not cable.conductor_material:
                        continue
                    designation = cable.cable_type.strip().upper()
                else:
                    designation = getattr(carrier, "thermocouple_cable_designation", None)
                    designation = designation.strip().upper() if designation else None
                spec = next((item for item in thermocouple_cable_specs
                             if item.thermocouple_type == thermocouple_type
                             and item.cable_designation == designation), None)
                if spec is None:
                    continue
                expected_material = (spec.positive_conductor_material if polarity == "POSITIVE"
                                     else spec.negative_conductor_material)
                if carrier.conductor_material.casefold() != expected_material.casefold():
                    continue
            path = tuple(carrier.terminal_path)
            for left, right in zip(path, path[1:]):
                a, b = left.canonical_identity, right.canonical_identity
                adjacency.setdefault(a, set()).add(b)
                adjacency.setdefault(b, set()).add(a)

        def reachable(start: tuple[str, str, str | None], targets: set[tuple[str, str, str | None]]) -> bool:
            pending = [start]
            visited = {start}
            while pending:
                current = pending.pop()
                if current in targets:
                    return True
                for neighbour in adjacency.get(current, ()):
                    if neighbour not in visited:
                        visited.add(neighbour)
                        pending.append(neighbour)
            return False

        start_ids = {item.canonical_identity for item in starts}
        end_ids = {item.canonical_identity for item in ends}
        if not start_ids or not end_ids:
            return False
        return (
            all(reachable(item, end_ids) for item in start_ids)
            and all(reachable(item, start_ids) for item in end_ids)
        )

    @classmethod
    def _validate_physical_continuity(
        cls, inventory: TemperatureInstrumentInventory, wiring_inventory: Any
    ) -> tuple[str, ...]:
        """Fail closed on declared but physically discontinuous temperature loops.

        Records with no terminal map remain explicitly unverified and are
        returned to the caller; this method never invents terminal assignments.
        """
        unverified: list[str] = []
        interfaces = {item.id: item for item in inventory.interfaces}
        for instrument in inventory.instruments:
            interface = interfaces.get(instrument.interface_equipment_id)
            if not instrument.sensor_terminals or not instrument.receiver_terminals:
                unverified.append(instrument.id)
                continue
            if instrument.input_mode.value == "DIRECT_SENSOR":
                if instrument.sensor_technology.value in {"RTD", "THERMOCOUPLE"}:
                    if not instrument.sensor_input_mappings:
                        unverified.append(instrument.id)
                        continue
                    for mapping in instrument.sensor_input_mappings:
                        if instrument.sensor_technology.value == "THERMOCOUPLE":
                            if not instrument.thermocouple_type:
                                raise ValueError(
                                    f"Temperature instrument '{instrument.id}' has mapped thermocouple leads "
                                    "but no explicit thermocouple_type."
                                )
                            continuous = cls._has_physical_route(
                                wiring_inventory, (mapping.sensor_terminal,), (mapping.interface_terminal,),
                                thermocouple_type=instrument.thermocouple_type,
                                polarity=mapping.polarity,
                                thermocouple_cable_specs=inventory.thermocouple_cable_specs,
                            )
                        else:
                            continuous = cls._has_physical_route(
                                wiring_inventory, (mapping.sensor_terminal,), (mapping.interface_terminal,)
                            )
                        if not continuous:
                            lead = mapping.polarity.lower() if mapping.polarity else mapping.sensor_terminal.designation
                            raise ValueError(
                                f"Temperature instrument '{instrument.id}' direct sensor lead '{lead}' "
                                "has no continuous canonical physical route to its mapped receiver terminal."
                            )
                elif not cls._has_physical_route(
                    wiring_inventory, tuple(instrument.sensor_terminals), tuple(instrument.receiver_terminals)
                ):
                    raise ValueError(
                        f"Temperature instrument '{instrument.id}' has no continuous canonical cable-core/"
                        "panel-wire route for sensor-to-receiver."
                    )
                continue
            if interface is None:
                raise ValueError(
                    f"Temperature instrument '{instrument.id}' has no declared interface for its physical route."
                )
            if (instrument.sensor_technology.value == "THERMOCOUPLE"
                    and instrument.sensor_input_mappings):
                if not instrument.thermocouple_type:
                    raise ValueError(
                        f"Temperature instrument '{instrument.id}' has mapped thermocouple terminals "
                        "but no explicit thermocouple_type."
                    )
                for mapping in instrument.sensor_input_mappings:
                    if not cls._has_physical_route(
                        wiring_inventory, (mapping.sensor_terminal,), (mapping.interface_terminal,),
                        thermocouple_type=instrument.thermocouple_type, polarity=mapping.polarity,
                        thermocouple_cable_specs=inventory.thermocouple_cable_specs,
                    ):
                        raise ValueError(
                            f"Temperature instrument '{instrument.id}' thermocouple {mapping.polarity.lower()} "
                            "conductor path lacks matching type, polarity, conductor material, or declared cable construction."
                        )
            elif instrument.sensor_input_mappings:
                for mapping in instrument.sensor_input_mappings:
                    if not cls._has_physical_route(
                        wiring_inventory, (mapping.sensor_terminal,), (mapping.interface_terminal,)
                    ):
                        raise ValueError(
                            f"Temperature instrument '{instrument.id}' has no continuous canonical "
                            "per-lead sensor-to-interface terminal path."
                        )
            elif not cls._has_physical_route(
                wiring_inventory, tuple(instrument.sensor_terminals), tuple(interface.input_terminals)
            ):
                raise ValueError(
                    f"Temperature instrument '{instrument.id}' has no continuous canonical "
                    "sensor-to-interface-input terminal path."
                )
            if not cls._has_physical_route(
                wiring_inventory, tuple(interface.output_terminals), tuple(instrument.receiver_terminals)
            ):
                raise ValueError(
                    f"Temperature instrument '{instrument.id}' has no continuous canonical "
                    "interface-output-to-receiver terminal path."
                )
        return tuple(unverified)

    def validate_wiring_inventory(self, wiring_inventory: Any) -> tuple[str, ...]:
        """Protect active declared temperature loops from physical wiring edits."""
        if self._project_id is None:
            return ()
        return self._validate_physical_continuity(self._inventory, wiring_inventory)

    def create_replace_command(
        self, replacement: TemperatureInstrumentInventory
    ) -> SetTemperatureInstrumentInventoryCommand:
        if not isinstance(replacement, TemperatureInstrumentInventory):
            raise TypeError("replacement must be a TemperatureInstrumentInventory.")
        return SetTemperatureInstrumentInventoryCommand(
            expected_inventory=self._inventory, replacement_inventory=replacement,
        )

    def create_add_record_command(self, record: Any) -> SetTemperatureInstrumentInventoryCommand:
        if isinstance(record, TemperatureInstrument):
            field = "instruments"
        elif isinstance(record, TemperatureInterfaceDevice):
            field = "interfaces"
        elif isinstance(record, TemperatureAlarmTripBinding):
            field = "alarm_trip_bindings"
        else:
            raise TypeError(f"Unsupported temperature instrument record type: {type(record)!r}.")
        records = getattr(self._inventory, field)
        if any(item.id == record.id for item in records):
            raise ValueError(f"Temperature record ID {record.id!r} already exists.")
        return self.create_replace_command(replace(self._inventory, **{field: records + (record,)}))

    def create_update_record_command(self, record: Any) -> SetTemperatureInstrumentInventoryCommand:
        if isinstance(record, TemperatureInstrument):
            field = "instruments"
        elif isinstance(record, TemperatureInterfaceDevice):
            field = "interfaces"
        elif isinstance(record, TemperatureAlarmTripBinding):
            field = "alarm_trip_bindings"
        else:
            raise TypeError(f"Unsupported temperature instrument record type: {type(record)!r}.")
        records = list(getattr(self._inventory, field))
        matches = [i for i, item in enumerate(records) if item.id == record.id]
        if len(matches) != 1:
            raise KeyError(f"Temperature record {record.id!r} does not exist uniquely.")
        records[matches[0]] = record
        return self.create_replace_command(replace(self._inventory, **{field: tuple(records)}))

    def create_remove_record_command(self, record_type: type, record_id: str) -> SetTemperatureInstrumentInventoryCommand:
        field_by_type = {
            TemperatureInstrument: "instruments",
            TemperatureInterfaceDevice: "interfaces",
            TemperatureAlarmTripBinding: "alarm_trip_bindings",
        }
        try:
            field = field_by_type[record_type]
        except KeyError as exc:
            raise TypeError(f"Unsupported temperature record type: {record_type!r}.") from exc
        records = getattr(self._inventory, field)
        remaining = tuple(item for item in records if item.id != record_id)
        if len(remaining) == len(records):
            raise KeyError(f"Temperature record {record_id!r} does not exist.")
        return self.create_replace_command(replace(self._inventory, **{field: remaining}))

    def supports(self, command: Command) -> bool:
        return command.command_type == SET_TEMPERATURE_INSTRUMENT_INVENTORY

    def execute(self, command: Command, context: Any, transaction: Transaction) -> ApplicationResult:
        if not isinstance(command, SetTemperatureInstrumentInventoryCommand):
            raise TypeError("command must be SetTemperatureInstrumentInventoryCommand.")
        if not isinstance(transaction, Transaction) or not transaction.active:
            raise ValueError("Temperature instrument mutations require an active transaction.")
        network = getattr(context, "network", None)
        if self._project_id is None or network is not self._network:
            raise ValueError("Temperature command does not target the active project Network.")
        if command.payload["expected_inventory"] is not self._inventory:
            raise ValueError("Temperature inventory changed since command preparation.")
        replacement = command.payload["replacement_inventory"]
        wiring_inventory = (
            self._instrumentation_wiring_service.inventory
            if self._instrumentation_wiring_service is not None else None
        )
        self._validate_inventory(network, replacement, wiring_inventory)
        if wiring_inventory is not None:
            self._validate_physical_continuity(replacement, wiring_inventory)
        previous_inventory = self._inventory
        self._inventory = replacement
        try:
            self.validate_measurement_channels()
        except Exception:
            self._inventory = previous_inventory
            raise
        self._inventory = previous_inventory
        previous = self._inventory
        project_id, generation = self._project_id, self._activation_generation
        self._inventory = replacement

        def undo() -> None:
            if (self._project_id != project_id or self._activation_generation != generation
                    or self._network is not network or self._inventory is not replacement):
                raise RuntimeError("Stale temperature inventory undo rejected.")
            self._inventory = previous

        try:
            transaction.record_undo(undo)
        except Exception:
            self._inventory = previous
            raise
        return ApplicationResult.success_result(
            value=replacement, message="Temperature instrument inventory updated.",
            metadata={"project_id": project_id, "activation_generation": generation,
                      "instruments": len(replacement.instruments),
                      "interfaces": len(replacement.interfaces),
                      "alarm_trip_bindings": len(replacement.alarm_trip_bindings)},
        )

    def handlers(self) -> dict[str, Any]:
        return {SET_TEMPERATURE_INSTRUMENT_INVENTORY: self.execute}

    def activate(self, context: Any | None, inventory: TemperatureInstrumentInventory | None = None,
                 *, network: Any | None = None, generation: int = 0) -> TemperatureInstrumentServiceState:
        candidate = inventory if inventory is not None else TemperatureInstrumentInventory()
        if not isinstance(candidate, TemperatureInstrumentInventory):
            raise TypeError("inventory must be a TemperatureInstrumentInventory.")
        if context is None:
            if candidate != TemperatureInstrumentInventory():
                raise ValueError("A project-less activation cannot contain temperature instruments.")
            next_project, next_generation, next_network = None, 0, None
        else:
            project_id = getattr(context, "project_id", None)
            if not isinstance(project_id, str) or not project_id.strip():
                raise ValueError("Project context must expose a non-empty project_id.")
            if isinstance(generation, bool) or not isinstance(generation, int) or generation < 1:
                raise ValueError("generation must be a positive integer.")
            if network is None or not callable(getattr(network, "get_by_identity", None)):
                raise ValueError("Active temperature instruments require the canonical Core Network.")
            wiring_inventory = (
                self._instrumentation_wiring_service.inventory
                if self._instrumentation_wiring_service is not None else None
            )
            self._validate_inventory(network, candidate, wiring_inventory)
            if wiring_inventory is not None:
                self._validate_physical_continuity(candidate, wiring_inventory)
            next_project, next_generation, next_network = project_id.strip(), generation, network
        previous = self.snapshot_state()
        self._project_id, self._activation_generation = next_project, next_generation
        self._network, self._inventory = next_network, candidate
        return previous


class TemperatureInstrumentCommandHandlers:
    def __init__(self, service: TemperatureInstrumentService) -> None:
        if not isinstance(service, TemperatureInstrumentService):
            raise TypeError("service must be a TemperatureInstrumentService.")
        self._service = service

    def handlers(self) -> dict[str, Any]:
        return self._service.handlers()


__all__ = ["TemperatureInstrumentService", "TemperatureInstrumentServiceState", "TemperatureInstrumentCommandHandlers"]
