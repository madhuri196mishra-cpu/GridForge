"""Detached per-instrument temperature engineering projection builder.

The builder joins immutable Application evidence. It never mutates Core,
TemperatureInstrumentInventory, InstrumentationWiringService or MeasurementChannels.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping

from .read_models import TemperatureInstrumentReadModel


def _value(value: Any) -> Any:
    return getattr(value, "value", value)


def _terminal(reference: Any) -> Mapping[str, Any]:
    return {
        "equipment_id": reference.equipment_id,
        "terminal_role": reference.terminal_role,
        "designation": reference.designation,
        "terminal_point_id": getattr(reference, "terminal_point_id", None),
        "equipment_incarnation_id": getattr(reference, "equipment_incarnation_id", None),
    }


def _interface(record: Any | None) -> Mapping[str, Any] | None:
    if record is None:
        return None
    return {
        "id": record.id,
        "tag": record.tag,
        "equipment_kind": _value(record.equipment_kind),
        "supported_sensor_technologies": tuple(_value(item) for item in record.supported_sensor_technologies),
        "supported_sensor_configurations": tuple(record.supported_sensor_configurations),
        "input_terminals": tuple(_terminal(item) for item in record.input_terminals),
        "output_terminals": tuple(_terminal(item) for item in record.output_terminals),
        "output_signal_kind": record.output_signal_kind,
        "output_unit": record.output_unit,
        "output_range_min": record.output_range_min,
        "output_range_max": record.output_range_max,
        "output_range_unit": record.output_range_unit,
        "measurement_channel_id": record.measurement_channel_id,
    }


def _receiver(record: Any | None) -> Mapping[str, Any] | None:
    if record is None:
        return None
    return {
        "id": record.id,
        "module_equipment_id": record.module_equipment_id,
        "channel_designation": record.channel_designation,
        "input_kind": _value(record.input_kind),
        "terminals": tuple(_terminal(item) for item in record.terminals),
        "engineering_unit": record.engineering_unit,
        "supported_sensor_technologies": tuple(_value(item) for item in record.supported_sensor_technologies),
        "supported_sensor_configurations": tuple(record.supported_sensor_configurations),
        "range_min": record.range_min,
        "range_max": record.range_max,
        "range_unit": record.range_unit,
    }


def _calibration(record: Any | None) -> Mapping[str, Any] | None:
    if record is None:
        return None
    return {
        "id": record.id,
        "instrument_id": record.instrument_id,
        "revision": record.revision,
        "input_unit": record.input_unit,
        "output_unit": record.output_unit,
        "points": tuple({
            "raw_value": point.raw_value,
            "engineering_value": point.engineering_value,
        } for point in record.points),
        "calibration_standard": record.calibration_standard,
        "calibrated_at": record.calibrated_at,
        "valid_until": record.valid_until,
        "expanded_uncertainty": record.expanded_uncertainty,
    }


def _reconciliation(record: Any | None) -> Mapping[str, Any] | None:
    if record is None:
        return None
    return {
        "channel_id": record.channel_id,
        "expected_source_id": record.expected_source_id,
        "actual_source_id": record.actual_source_id,
        "channel_source_status": record.channel_source_status,
        "signal_type": record.signal_type,
        "unit": record.unit,
        "sample_validity": record.sample_validity,
        "sample_available": record.sample_available,
        "sensor_route_status": record.sensor_route_status,
        "consumer_status": record.consumer_status,
        "overall_status": record.overall_status,
        "consumers": tuple({
            "endpoint_kind": item.endpoint_kind,
            "endpoint_id": item.endpoint_id,
            "owner_id": item.owner_id,
            "port": item.port,
            "binding_id": item.binding_id,
            "signal_id": item.signal_id,
            "status": item.status,
            "diagnostics": tuple(item.diagnostics),
            "carrier_ids": tuple(item.carrier_ids),
        } for item in record.consumers),
        "diagnostics": tuple(record.diagnostics),
    }


def _acquisition(record: Any | None, diagnostics: Iterable[Any]) -> Mapping[str, Any] | None:
    if record is None:
        return None
    return {
        "equipment_id": record.equipment_id,
        "channel_id": record.channel_id,
        "profile_id": record.profile_id,
        "adapter_id": record.adapter_id,
        "adapter_registered": record.adapter_registered,
        "channel_quality": record.channel_quality,
        "channel_validity": record.channel_validity,
        "sample_age_seconds": record.sample_age_seconds,
        "physical_source_family": record.physical_source_family,
        "physical_interface_id": record.physical_interface_id,
        "physical_interface_quantity": record.physical_interface_quantity,
        "physical_interface_unit": record.physical_interface_unit,
        "physical_installation_id": record.physical_installation_id,
        "monitored_equipment_id": record.monitored_equipment_id,
        "monitored_point_id": record.monitored_point_id,
        "physical_source_status": record.physical_source_status,
        "status": record.status,
        "diagnostics": tuple({
            "profile_id": item.profile_id,
            "channel_id": item.channel_id,
            "code": item.code,
            "message": item.message,
            "timestamp": item.timestamp,
            "severity": item.severity,
        } for item in diagnostics if item.channel_id == record.channel_id),
    }


def build_temperature_instrument_read_models(
    *,
    project_id: str,
    activation_generation: int,
    inventory: Any,
    sensor_equipment: Iterable[Any],
    sensor_terminals: Iterable[Any],
    continuity: Mapping[str, tuple[str, tuple[str, ...], tuple[str, ...]]],
    channel_reconciliation: Iterable[Any],
    measurement_channels: Iterable[Any],
    acquisition_status: Any,
    projection_diagnostics: Iterable[str] = (),
) -> tuple[TemperatureInstrumentReadModel, ...]:
    """Join per-instrument declarations to exact project-scoped engineering evidence."""
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("project_id must be non-empty.")
    if isinstance(activation_generation, bool) or not isinstance(activation_generation, int) or activation_generation < 1:
        raise ValueError("activation_generation must be positive.")
    if inventory is None:
        raise TypeError("TemperatureInstrumentInventory is required.")
    equipment = tuple(sensor_equipment)
    terminals = tuple(sensor_terminals)
    reconciliations = tuple(channel_reconciliation)
    measurement_channel_records = tuple(measurement_channels)
    if acquisition_status is not None and (
        getattr(acquisition_status, "project_id", None) != project_id
        or getattr(acquisition_status, "activation_generation", None) != activation_generation
    ):
        raise ValueError("Acquisition status belongs to a different project activation.")
    if any(
        getattr(item, "project_id", None) != project_id
        or getattr(item, "activation_generation", None) != activation_generation
        for item in terminals
    ):
        raise ValueError("Core sensor terminal evidence belongs to a different project activation.")
    if any(
        getattr(item, "project_id", None) != project_id
        or getattr(item, "activation_generation", None) != activation_generation
        for item in reconciliations
    ):
        raise ValueError("Temperature channel reconciliation belongs to a different project activation.")

    equipment_by_id = {item.equipment_id: item for item in equipment}
    terminals_by_sensor: dict[str, list[Any]] = {}
    for item in terminals:
        terminals_by_sensor.setdefault(item.equipment_id, []).append(item)
    reconciliation_by_instrument = {item.instrument_id: item for item in reconciliations}
    measurement_channels_by_id = {item.channel_id: item for item in measurement_channel_records}
    acquisition_items = tuple(getattr(acquisition_status, "items", ())) if acquisition_status is not None else ()
    acquisition_by_sensor = {item.equipment_id: item for item in acquisition_items}
    acquisition_diagnostics = tuple(getattr(acquisition_status, "diagnostics", ())) if acquisition_status is not None else ()
    projection_diagnostics = tuple(str(item).strip() for item in projection_diagnostics if str(item).strip())
    interfaces = {item.id: item for item in inventory.interfaces}
    receiver_inputs = {item.id: item for item in inventory.receiver_inputs}
    calibrations = {item.id: item for item in inventory.calibrations}
    results = []

    for instrument in inventory.instruments:
        equipment_item = equipment_by_id.get(instrument.sensor_equipment_id)
        interface_record = interfaces.get(instrument.interface_equipment_id) if instrument.interface_equipment_id else None
        receiver_record = receiver_inputs.get(instrument.receiver_input_id) if instrument.receiver_input_id else None
        calibration_record = calibrations.get(instrument.calibration_id) if instrument.calibration_id else None
        reconciliation = reconciliation_by_instrument.get(instrument.id)
        measurement_channel = measurement_channels_by_id.get(instrument.measurement_channel_id) if instrument.measurement_channel_id else None
        acquisition_item = acquisition_by_sensor.get(instrument.sensor_equipment_id)
        continuity_status, continuity_diagnostics, route_ids = continuity.get(
            instrument.id,
            ("UNVERIFIED", ("No physical continuity assessment was supplied.",), ()),
        )
        specs = tuple({
            "id": item.id,
            "thermocouple_type": item.thermocouple_type,
            "cable_designation": item.cable_designation,
            "cable_class": _value(item.cable_class),
            "positive_conductor_material": item.positive_conductor_material,
            "negative_conductor_material": item.negative_conductor_material,
            "standard_reference": item.standard_reference,
            "tolerance_class": item.tolerance_class,
        } for item in inventory.thermocouple_cable_specs
          if instrument.thermocouple_type is not None
          and item.thermocouple_type == instrument.thermocouple_type)
        alarms = tuple({
            "id": item.id,
            "signal_id": item.signal_id,
            "consumer_kind": _value(item.consumer_kind),
            "consumer_id": item.consumer_id,
            "function_id": item.function_id,
            "stage": item.stage,
            "threshold": item.threshold,
            "unit": item.unit,
            "latching": item.latching,
            "reset_policy": item.reset_policy,
        } for item in inventory.alarm_trip_bindings if item.instrument_id == instrument.id)
        commissioning_history = tuple({
            "record_id": item.id,
            "instrument_id": item.instrument_id,
            "measurement_channel_id": item.measurement_channel_id,
            "action": item.action,
            "revision": item.revision,
            "evidence_revision": item.evidence_revision,
            "evidence_fingerprint": item.evidence_fingerprint,
            "evidence_snapshot": json.loads(item.evidence_snapshot_json),
            "policy_id": item.policy_id,
            "actor_id": item.actor_id,
            "recorded_at": item.recorded_at,
            "prepared_by": item.prepared_by,
            "verified_by": item.verified_by,
            "approved_by": item.approved_by,
            "reason": item.reason,
        } for item in inventory.commissioning_records if item.instrument_id == instrument.id)
        acquisition_view = _acquisition(acquisition_item, acquisition_diagnostics)
        channel_view = _reconciliation(reconciliation)
        joined = (
            str(continuity_status).upper() == "HEALTHY"
            and channel_view is not None
            and channel_view.get("channel_source_status") == "MATCHED"
            and channel_view.get("sensor_route_status") == "HEALTHY"
            and acquisition_view is not None
            and acquisition_view.get("status") == "ACQUISITION_READY"
            and receiver_record is not None
            and (instrument.input_mode.value == "DIRECT_SENSOR" or interface_record is not None)
        )
        results.append(TemperatureInstrumentReadModel(
            project_id=project_id,
            activation_generation=activation_generation,
            instrument_id=instrument.id,
            tag=instrument.tag,
            service=_value(instrument.service),
            asset_id=instrument.asset_id,
            location=instrument.location,
            sensor_equipment_id=instrument.sensor_equipment_id,
            sensor_equipment_incarnation_id=(
                equipment_item.equipment_incarnation_id if equipment_item is not None else None
            ),
            sensor_technology=_value(instrument.sensor_technology),
            sensor_configuration=instrument.sensor_configuration,
            input_mode=_value(instrument.input_mode),
            thermocouple_type=instrument.thermocouple_type,
            measurement_channel_id=instrument.measurement_channel_id,
            unit=instrument.unit,
            range_min=instrument.range_min,
            range_max=instrument.range_max,
            sensor_terminals=tuple(_terminal(item) for item in instrument.sensor_terminals),
            core_sensor_terminals=tuple({
                "terminal_role": item.terminal_role,
                "terminal_order": item.terminal_order,
                "equipment_incarnation_id": item.equipment_incarnation_id,
                "configuration": item.configuration,
                "in_service": item.in_service,
                "connected": item.connected,
            } for item in terminals_by_sensor.get(instrument.sensor_equipment_id, ())),
            sensor_input_mappings=tuple({
                "sensor_terminal": _terminal(item.sensor_terminal),
                "interface_terminal": _terminal(item.interface_terminal),
                "polarity": item.polarity,
            } for item in instrument.sensor_input_mappings),
            interface=_interface(interface_record),
            receiver_input=_receiver(receiver_record),
            receiver_terminals=tuple(_terminal(item) for item in instrument.receiver_terminals),
            calibration=_calibration(calibration_record),
            thermocouple_cable_specs=specs,
            alarm_trip_bindings=alarms,
            physical_continuity_status=continuity_status,
            physical_route_ids=route_ids,
            physical_continuity_diagnostics=continuity_diagnostics,
            projection_diagnostics=projection_diagnostics,
            channel_reconciliation=channel_view,
            channel_commissioning_status=(
                measurement_channel.commissioning_status if measurement_channel is not None else "NOT COMMISSIONED"
            ),
            channel_commissioning_diagnostics=(
                measurement_channel.commissioning_diagnostics if measurement_channel is not None
                else ("No matching MeasurementChannel read model is available.",)
            ),
            commissioning_history=commissioning_history,
            acquisition=acquisition_view,
            join_status="JOINED" if joined else "PARTIAL",
        ))
    return tuple(sorted(results, key=lambda item: (item.service, item.tag.casefold(), item.instrument_id)))


__all__ = ["build_temperature_instrument_read_models"]
