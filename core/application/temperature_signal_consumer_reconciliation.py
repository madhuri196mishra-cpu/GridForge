"""Read-only reconciliation of temperature sensors, MeasurementChannels and consumers.

Physical continuity, logical channel identity and consumer configuration are
separate authorities. This projection joins their detached evidence only.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping


@dataclass(frozen=True, slots=True)
class TemperatureSignalConsumerEndpointReadModel:
    endpoint_kind: str
    endpoint_id: str
    owner_id: str
    port: str
    binding_id: str
    signal_id: str
    status: str
    diagnostics: tuple[str, ...] = ()
    carrier_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("endpoint_kind", "endpoint_id", "owner_id", "port", "binding_id", "signal_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        status = str(self.status).strip().upper()
        if status not in {"RESOLVED", "UNRESOLVED", "AMBIGUOUS"}:
            raise ValueError("Consumer endpoint status is unsupported.")
        object.__setattr__(self, "status", status)
        object.__setattr__(self, "diagnostics", tuple(str(item) for item in self.diagnostics))
        object.__setattr__(self, "carrier_ids", tuple(sorted(set(self.carrier_ids))))


@dataclass(frozen=True, slots=True)
class TemperatureSignalConsumerReconciliationReadModel:
    project_id: str
    activation_generation: int
    instrument_id: str
    instrument_tag: str
    sensor_equipment_id: str
    sensor_technology: str
    input_mode: str
    interface_equipment_id: str | None
    channel_id: str | None
    expected_source_id: str
    actual_source_id: str | None
    channel_source_status: str
    physical_source_status: str
    acquisition_status: str
    signal_type: str | None
    unit: str | None
    sample_validity: str | None
    sample_available: bool
    sensor_route_status: str
    consumer_status: str
    overall_status: str
    consumers: tuple[TemperatureSignalConsumerEndpointReadModel, ...] = ()
    diagnostics: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("project_id", "instrument_id", "instrument_tag", "sensor_equipment_id",
                     "sensor_technology", "input_mode", "expected_source_id", "channel_source_status",
                     "sensor_route_status", "consumer_status", "overall_status",
                     "physical_source_status", "acquisition_status"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        if isinstance(self.activation_generation, bool) or not isinstance(self.activation_generation, int) or self.activation_generation < 1:
            raise ValueError("activation_generation must be positive.")
        if self.channel_id is not None and (not isinstance(self.channel_id, str) or not self.channel_id.strip()):
            raise ValueError("channel_id must be a non-empty string or None.")
        if not isinstance(self.sample_available, bool):
            raise TypeError("sample_available must be bool.")
        consumers = tuple(self.consumers)
        if any(not isinstance(item, TemperatureSignalConsumerEndpointReadModel) for item in consumers):
            raise TypeError("consumers must contain TemperatureSignalConsumerEndpointReadModel values.")
        object.__setattr__(self, "consumers", consumers)
        object.__setattr__(self, "diagnostics", tuple(str(item) for item in self.diagnostics))


def build_temperature_signal_consumer_reconciliation(
    *,
    project_id: str,
    activation_generation: int,
    inventory: Any,
    sensor_terminals: Iterable[Any],
    route_health: Iterable[Any],
    channel_configurations: Iterable[Any],
    channel_samples: Iterable[Any],
    consumer_endpoints: Iterable[Any],
    acquisition_status: Iterable[Any] = (),
) -> tuple[TemperatureSignalConsumerReconciliationReadModel, ...]:
    """Join active project evidence without mutating any source authority."""
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("project_id must be non-empty.")
    if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
        raise ValueError("activation_generation must be positive.")
    if inventory is None:
        raise TypeError("temperature instrument inventory is required.")

    terminals = tuple(sensor_terminals)
    routes = tuple(route_health)
    configurations = {item.channel_id: item for item in channel_configurations}
    samples = {item.channel_id: item for item in channel_samples}
    endpoints = tuple(consumer_endpoints)
    acquisition_by_sensor = {item.equipment_id: item for item in acquisition_status}
    interfaces = {item.id: item for item in inventory.interfaces}
    route_index = {(item.equipment_id, item.terminal_role): item for item in routes}
    terminal_index = {(item.equipment_id, item.terminal_role): item for item in terminals}
    results = []

    for instrument in inventory.instruments:
        channel_id = instrument.measurement_channel_id
        direct = getattr(getattr(instrument, "input_mode", None), "value", None) == "DIRECT_SENSOR"
        interface = interfaces.get(instrument.interface_equipment_id) if instrument.interface_equipment_id else None
        expected_source = instrument.sensor_equipment_id
        expected_source_terminals = tuple(instrument.sensor_terminals) if direct else ()
        acquisition = acquisition_by_sensor.get(instrument.sensor_equipment_id)
        physical_source_status = (
            getattr(acquisition, "physical_source_status", "UNAVAILABLE")
            if acquisition is not None else "UNAVAILABLE"
        )
        acquisition_status_value = (
            getattr(acquisition, "status", "UNAVAILABLE")
            if acquisition is not None else "UNAVAILABLE"
        )
        diagnostics: list[str] = []
        channel = configurations.get(channel_id) if channel_id else None
        sample = samples.get(channel_id) if channel_id else None
        actual_source = getattr(channel, "source_id", None) if channel is not None else None
        signal_type = getattr(channel, "signal_type", None) if channel is not None else None
        unit = getattr(channel, "unit", None) if channel is not None else None

        if channel_id is None:
            channel_status = "NOT_BOUND"
            diagnostics.append("Temperature instrument has no declared MeasurementChannel association.")
        elif channel is None:
            channel_status = "CHANNEL_MISSING"
            diagnostics.append(f"MeasurementChannel {channel_id!r} is not configured in the active project.")
        else:
            source_ref = getattr(channel, "source_terminal_reference", None)
            source_terminal_id = source_ref.get("object_id") if isinstance(source_ref, Mapping) else None
            source_terminal_role = source_ref.get("terminal_role") if isinstance(source_ref, Mapping) else None
            source_terminal_matches = any(
                item.equipment_id == expected_source and item.terminal_role == source_terminal_role
                for item in expected_source_terminals
            )
            acquisition_channel_id = getattr(acquisition, "channel_id", None) if acquisition is not None else None
            if actual_source != expected_source:
                channel_status = "SOURCE_MISMATCH"
                diagnostics.append("MeasurementChannel source identity does not match the canonical Core temperature sensor.")
            elif acquisition_channel_id is not None and acquisition_channel_id != channel_id:
                channel_status = "ACQUISITION_CHANNEL_MISMATCH"
                diagnostics.append("Canonical acquisition profile resolves to a different MeasurementChannel.")
            elif direct and (
                source_terminal_id != expected_source or not source_terminal_matches
            ):
                channel_status = "SOURCE_TERMINAL_MISMATCH"
                diagnostics.append("Direct sensor MeasurementChannel terminal does not match the declared Core sensor terminal.")
            elif str(signal_type).strip().upper() != "TEMPERATURE":
                channel_status = "SIGNAL_TYPE_MISMATCH"
                diagnostics.append("MeasurementChannel signal type is not TEMPERATURE.")
            else:
                expected_unit = (
                    instrument.unit if direct
                    else (
                        getattr(acquisition, "physical_interface_unit", None)
                        or (interface.output_unit if interface is not None else None)
                    )
                )
                if expected_unit is not None and str(unit).strip().casefold() != str(expected_unit).strip().casefold():
                    channel_status = "UNIT_MISMATCH"
                    diagnostics.append("MeasurementChannel unit does not match the commissioned temperature source interface.")
                elif not direct and physical_source_status != "PHYSICAL_SOURCE_VALIDATED":
                    channel_status = "PHYSICAL_SOURCE_UNVALIDATED"
                    diagnostics.append("Interface-mode MeasurementChannel lacks canonical physical source/interface/installation validation.")
                else:
                    channel_status = "MATCHED"

        sensor_route_states = []
        for reference in tuple(instrument.sensor_terminals):
            route = route_index.get((reference.equipment_id, reference.terminal_role))
            if route is None:
                sensor_route_states.append("NO_EVIDENCE")
            else:
                sensor_route_states.append(route.status)
                if route.status != "HEALTHY":
                    diagnostics.extend(route.diagnostics)
        if not sensor_route_states:
            sensor_route_status = "NO_TERMINAL_MAP"
            diagnostics.append("Sensor has no declared physical terminal map; continuity cannot be inferred.")
        elif all(value == "HEALTHY" for value in sensor_route_states):
            sensor_route_status = "HEALTHY"
        elif "OUT_OF_SERVICE" in sensor_route_states:
            sensor_route_status = "OUT_OF_SERVICE"
        elif "REPLACED" in sensor_route_states:
            sensor_route_status = "REPLACED"
        elif "STALE" in sensor_route_states:
            sensor_route_status = "STALE"
        elif "MISSING" in sensor_route_states:
            sensor_route_status = "MISSING"
        elif "DISCONNECTED" in sensor_route_states:
            sensor_route_status = "DISCONNECTED"
        else:
            sensor_route_status = "UNVERIFIED"

        consumer_records = []
        for endpoint in endpoints:
            if channel_id is None or getattr(endpoint, "channel_id", None) != channel_id:
                continue
            kind = str(getattr(endpoint, "endpoint_kind", ""))
            if kind not in {"CONTROL_INPUT", "PROTECTION_INPUT"}:
                continue
            consumer_records.append(TemperatureSignalConsumerEndpointReadModel(
                endpoint_kind=kind,
                endpoint_id=endpoint.endpoint_id,
                owner_id=endpoint.owner_id,
                port=endpoint.port,
                binding_id=endpoint.binding_id,
                signal_id=endpoint.signal_id,
                status=endpoint.status,
                diagnostics=tuple(endpoint.diagnostics),
                carrier_ids=tuple(endpoint.carrier_ids),
            ))
        consumer_records.sort(key=lambda item: (item.endpoint_kind, item.owner_id, item.endpoint_id, item.port))
        if not consumer_records:
            consumer_status = "UNBOUND"
            diagnostics.append("No Control or Protection consumer endpoint is bound to this MeasurementChannel.")
        elif all(item.status == "RESOLVED" for item in consumer_records):
            consumer_status = "RESOLVED"
        elif any(item.status == "AMBIGUOUS" for item in consumer_records):
            consumer_status = "AMBIGUOUS"
            diagnostics.append("At least one consumer endpoint has ambiguous channel, binding or physical route evidence.")
        else:
            consumer_status = "UNRESOLVED"
            diagnostics.append("At least one consumer endpoint has unresolved channel, compatibility or physical-route evidence.")

        if channel_status != "MATCHED":
            overall = channel_status
        elif sensor_route_status != "HEALTHY":
            overall = "SENSOR_ROUTE_" + sensor_route_status
        elif physical_source_status not in (
            {"PHYSICAL_SOURCE_VALIDATED"} if not direct
            else {"PHYSICAL_SOURCE_VALIDATED", "CORE_TERMINAL_SOURCE"}
        ):
            overall = "PHYSICAL_SOURCE_" + str(physical_source_status)
        elif consumer_status == "AMBIGUOUS":
            overall = "CONSUMER_AMBIGUOUS"
        elif consumer_status == "UNRESOLVED":
            overall = "CONSUMER_UNRESOLVED"
        elif consumer_status == "UNBOUND":
            overall = "NO_CONSUMER_BINDING"
        else:
            overall = "RECONCILED"
        if sample is None and channel_id is not None:
            diagnostics.append("No live MeasurementChannel sample is available; configuration reconciliation does not imply live telemetry.")
        results.append(TemperatureSignalConsumerReconciliationReadModel(
            project_id=project_id,
            activation_generation=activation_generation,
            instrument_id=instrument.id,
            instrument_tag=instrument.tag,
            sensor_equipment_id=instrument.sensor_equipment_id,
            sensor_technology=getattr(instrument.sensor_technology, "value", str(instrument.sensor_technology)),
            input_mode=getattr(instrument.input_mode, "value", str(instrument.input_mode)),
            interface_equipment_id=instrument.interface_equipment_id,
            channel_id=channel_id,
            expected_source_id=expected_source,
            actual_source_id=actual_source,
            channel_source_status=channel_status,
            physical_source_status=str(physical_source_status),
            acquisition_status=str(acquisition_status_value),
            signal_type=signal_type,
            unit=unit,
            sample_validity=getattr(sample, "validity", None) if sample is not None else None,
            sample_available=bool(getattr(sample, "available", False)) if sample is not None else False,
            sensor_route_status=sensor_route_status,
            consumer_status=consumer_status,
            overall_status=overall,
            consumers=tuple(consumer_records),
            diagnostics=tuple(dict.fromkeys(diagnostics)),
        ))
    return tuple(sorted(results, key=lambda item: (item.instrument_tag.casefold(), item.instrument_id)))
