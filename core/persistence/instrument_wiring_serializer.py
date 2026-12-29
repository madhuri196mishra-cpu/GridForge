"""Lossless JSON codec for canonical instrumentation wiring inventory."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.model.instrument_wiring import (
    CableAssembly, CableCore, CarrierKind, InstrumentationWiringInventory, PhysicalConnectionHop,
    PanelWire, SignalCarrierBinding, SignalDefinition, SignalKind,
    SignalEndpointBinding, SignalEndpointKind, SignalEndpointReference,
    WiringConductorRole, WiringTerminalReference, WiringTagSeries, WiringTagPolicy,
    TerminalAccessoryKind, TerminalAccessoryState, TerminalBlock, TerminalPoint, TerminalAccessory,
    CTSecondaryCircuitState, CTSecondaryCircuit,
    VoltageTransformerKind, VoltageTransformerSecondaryState, VoltageTransformerSecondaryCircuit,
)

WIRING_SCHEMA_VERSION = 12


class InstrumentationWiringSerializationError(ValueError):
    """Raised when a wiring inventory cannot be serialized without loss."""


def _terminal_to_dict(item: WiringTerminalReference) -> dict[str, Any]:
    return {
        "equipment_id": item.equipment_id,
        "terminal_role": item.terminal_role,
        "designation": item.designation,
        "terminal_point_id": item.terminal_point_id,
        "equipment_incarnation_id": item.equipment_incarnation_id,
    }


def _terminal_from_dict(data: Mapping[str, Any], *, schema: int) -> WiringTerminalReference:
    expected = {"equipment_id", "terminal_role", "designation"}
    if schema >= 5:
        expected.add("terminal_point_id")
    if schema >= 12:
        expected.add("equipment_incarnation_id")
    if not isinstance(data, Mapping) or set(data) != expected:
        raise InstrumentationWiringSerializationError("Malformed wiring terminal reference.")
    return WiringTerminalReference(**dict(data))


def _check_record_fields(data: Mapping[str, Any], *, required: set[str], optional: set[str], label: str) -> None:
    keys = set(data)
    missing = required - keys
    unknown = keys - required - optional
    if missing or unknown:
        details = []
        if missing:
            details.append("missing " + ", ".join(sorted(missing)))
        if unknown:
            details.append("unknown " + ", ".join(sorted(str(item) for item in unknown)))
        raise InstrumentationWiringSerializationError(
            label + " fields are not canonical: " + "; ".join(details)
        )


def serialize_instrumentation_wiring(
    inventory: InstrumentationWiringInventory,
) -> dict[str, Any]:
    """Serialize the complete immutable inventory; never include canvas geometry."""
    if not isinstance(inventory, InstrumentationWiringInventory):
        raise TypeError("inventory must be an InstrumentationWiringInventory.")
    return {
        "schema": WIRING_SCHEMA_VERSION,
        "cables": [
            {
                "id": item.id, "tag": item.tag, "service": item.service,
                "core_count": item.core_count, "cable_type": item.cable_type,
                "conductor_material": item.conductor_material,
                "cross_section_mm2": item.cross_section_mm2,
                "rated_voltage_v": item.rated_voltage_v, "length_m": item.length_m,
                "from_location": item.from_location, "to_location": item.to_location,
                "revision": item.revision, "lifecycle_status": item.lifecycle_status,
            }
            for item in inventory.cables
        ],
        "cores": [
            {
                "id": item.id, "cable_id": item.cable_id,
                "core_number": item.core_number, "role": item.role.value,
                "terminal_path": [_terminal_to_dict(ref) for ref in item.terminal_path],
                "colour": item.colour, "pair_id": item.pair_id, "core_tag": item.core_tag,
                "revision": item.revision,
                "conductor_material": item.conductor_material,
                "thermocouple_type": item.thermocouple_type,
                "thermocouple_polarity": item.thermocouple_polarity,
                "lifecycle_status": item.lifecycle_status,
            }
            for item in inventory.cores
        ],
        "panel_wires": [
            {
                "id": item.id, "tag": item.tag, "role": item.role.value,
                "terminal_path": [_terminal_to_dict(ref) for ref in item.terminal_path],
                "cross_section_mm2": item.cross_section_mm2, "colour": item.colour,
                "conductor_material": item.conductor_material,
                "thermocouple_type": item.thermocouple_type,
                "thermocouple_polarity": item.thermocouple_polarity,
                "thermocouple_cable_designation": item.thermocouple_cable_designation,
                "revision": item.revision,
                "lifecycle_status": item.lifecycle_status,
            }
            for item in inventory.panel_wires
        ],
        "signals": [
            {
                "id": item.id, "tag": item.tag, "description": item.description,
                "kind": item.kind.value, "unit": item.unit, "phase": item.phase,
                "measurement_channel_id": item.measurement_channel_id,
            }
            for item in inventory.signals
        ],
        "tag_policy": [
            {
                "record_kind": item.record_kind, "prefix": item.prefix,
                "separator": item.separator, "minimum_digits": item.minimum_digits,
                "next_number": item.next_number,
            }
            for item in inventory.tag_policy.series
        ],
        "signal_bindings": [
            {
                "id": item.id, "signal_id": item.signal_id,
                "carrier_kind": item.carrier_kind.value,
                "carrier_id": item.carrier_id, "direction": item.direction,
            }
            for item in inventory.signal_bindings
        ],
        "terminal_blocks": [
            {
                "id": item.id, "tag": item.tag, "panel_id": item.panel_id,
                "location": item.location, "terminal_count": item.terminal_count,
                "terminal_type": item.terminal_type, "manufacturer": item.manufacturer,
                "part_number": item.part_number, "revision": item.revision,
                "lifecycle_status": item.lifecycle_status,
            }
            for item in inventory.terminal_blocks
        ],
        "terminal_points": [
            {
                "id": item.id, "terminal_block_id": item.terminal_block_id,
                "terminal_number": item.terminal_number, "designation": item.designation,
                "function": item.function, "side": item.side,
                "manufacturer_designation": item.manufacturer_designation,
                "lifecycle_status": item.lifecycle_status,
                "revision": item.revision,
            }
            for item in inventory.terminal_points
        ],
        "terminal_accessories": [
            {
                "id": item.id, "tag": item.tag, "terminal_block_id": item.terminal_block_id,
                "kind": item.kind.value, "state": item.state.value,
                "terminal_point_ids": list(item.terminal_point_ids),
                "conductive_pairs": [list(pair) for pair in item.conductive_pairs],
                "rated_voltage_v": item.rated_voltage_v, "rated_current_a": item.rated_current_a,
                "manufacturer": item.manufacturer, "part_number": item.part_number,
            }
            for item in inventory.terminal_accessories
        ],
        "ct_secondary_circuits": [
            {
                "id": item.id, "ct_id": item.ct_id, "phase": item.phase,
                "s1_terminal": _terminal_to_dict(item.s1_terminal),
                "s2_terminal": _terminal_to_dict(item.s2_terminal),
                "s1_carrier_ids": list(item.s1_carrier_ids),
                "s2_carrier_ids": list(item.s2_carrier_ids),
                "shorting_accessory_id": item.shorting_accessory_id,
                "shorting_s1_terminal_point_id": item.shorting_s1_terminal_point_id,
                "shorting_s2_terminal_point_id": item.shorting_s2_terminal_point_id,
                "secondary_state": item.secondary_state.value,
                "test_disconnect_accessory_id": item.test_disconnect_accessory_id,
                "test_disconnect_ct_s1_terminal_point_id": item.test_disconnect_ct_s1_terminal_point_id,
                "test_disconnect_ct_s2_terminal_point_id": item.test_disconnect_ct_s2_terminal_point_id,
                "test_disconnect_burden_s1_terminal_point_id": item.test_disconnect_burden_s1_terminal_point_id,
                "test_disconnect_burden_s2_terminal_point_id": item.test_disconnect_burden_s2_terminal_point_id,
            }
            for item in inventory.ct_secondary_circuits
        ],
        "voltage_transformer_secondary_circuits": [
            {
                "id": item.id,
                "transformer_kind": item.transformer_kind.value,
                "transformer_id": item.transformer_id,
                "phase": item.phase,
                "secondary_a_terminal": _terminal_to_dict(item.secondary_a_terminal),
                "secondary_b_terminal": _terminal_to_dict(item.secondary_b_terminal),
                "a_carrier_ids": list(item.a_carrier_ids),
                "b_carrier_ids": list(item.b_carrier_ids),
                "a_destination_terminal_point_id": item.a_destination_terminal_point_id,
                "b_destination_terminal_point_id": item.b_destination_terminal_point_id,
                "fused_leg": item.fused_leg,
                "fuse_accessory_id": item.fuse_accessory_id,
                "fuse_input_terminal_point_id": item.fuse_input_terminal_point_id,
                "fuse_output_terminal_point_id": item.fuse_output_terminal_point_id,
                "earth_accessory_id": item.earth_accessory_id,
                "earth_secondary_terminal_point_id": item.earth_secondary_terminal_point_id,
                "earth_pe_terminal_point_id": item.earth_pe_terminal_point_id,
                "state": item.state.value,
            }
            for item in inventory.voltage_transformer_secondary_circuits
        ],
        "connection_hops": [
            {
                "id": item.id,
                "from_terminal": _terminal_to_dict(item.from_terminal),
                "to_terminal": _terminal_to_dict(item.to_terminal),
                "carrier_kind": item.carrier_kind.value,
                "carrier_id": item.carrier_id,
                "revision": item.revision,
                "lifecycle_status": item.lifecycle_status,
                "supersedes_hop_id": item.supersedes_hop_id,
            }
            for item in inventory.connection_hops
        ],
        "endpoint_bindings": [
            {
                "id": item.id,
                "signal_id": item.signal_id,
                "endpoint": {
                    "kind": item.endpoint.kind.value,
                    "endpoint_id": item.endpoint.endpoint_id,
                    "owner_id": item.endpoint.owner_id,
                    "port": item.endpoint.port,
                    "physical_terminal": _terminal_to_dict(item.endpoint.physical_terminal),
                },
                "direction": item.direction,
            }
            for item in inventory.endpoint_bindings
        ],
    }


def deserialize_instrumentation_wiring(data: Mapping[str, Any] | None) -> InstrumentationWiringInventory:
    """Validate and reconstruct a project-owned wiring inventory."""
    if data is None:
        return InstrumentationWiringInventory()
    if not isinstance(data, Mapping):
        raise InstrumentationWiringSerializationError("Instrumentation wiring payload must be an object.")
    schema = data.get("schema")
    if isinstance(schema, bool) or schema not in {2, 3, 4, 5, 6, 7, 8, 9, 10, 11, WIRING_SCHEMA_VERSION}:
        raise InstrumentationWiringSerializationError(
            f"Unsupported instrumentation wiring schema {schema!r}."
        )
    expected = {"schema", "cables", "cores", "panel_wires", "signals", "signal_bindings", "tag_policy"}
    if schema >= 4:
        expected.add("connection_hops")
    if schema >= 5:
        expected.update({"terminal_blocks", "terminal_points", "terminal_accessories"})
    if schema >= 6:
        expected.add("endpoint_bindings")
    if schema >= 8:
        expected.add("ct_secondary_circuits")
    if schema >= 11:
        expected.add("voltage_transformer_secondary_circuits")
    if set(data) != expected:
        raise InstrumentationWiringSerializationError(
            "Instrumentation wiring payload fields are not canonical: "
            + ", ".join(sorted(str(key) for key in set(data) ^ expected))
        )
    collection_keys = ("cables", "cores", "panel_wires", "signals", "signal_bindings", "tag_policy")
    if schema >= 4:
        collection_keys += ("connection_hops",)
    if schema >= 5:
        collection_keys += ("terminal_blocks", "terminal_points", "terminal_accessories")
    if schema >= 6:
        collection_keys += ("endpoint_bindings",)
    if schema >= 8:
        collection_keys += ("ct_secondary_circuits",)
    if schema >= 11:
        collection_keys += ("voltage_transformer_secondary_circuits",)
    for key in collection_keys:
        if not isinstance(data.get(key), list) or any(not isinstance(item, Mapping) for item in data[key]):
            raise InstrumentationWiringSerializationError(f"Instrumentation wiring {key} must be an array of objects.")

    try:
        terminal_point_optional_fields = {
            "function", "side", "manufacturer_designation", "lifecycle_status",
        }
        if schema >= 7:
            terminal_point_optional_fields.add("revision")
        _field_contracts = (
            ("cables", {"id", "tag", "service", "core_count"}, {"cable_type", "conductor_material", "cross_section_mm2", "rated_voltage_v", "length_m", "from_location", "to_location", "revision", "lifecycle_status"}, "Cable assembly"),
            ("cores", {"id", "cable_id", "core_number", "role"}, {"terminal_path", "colour", "pair_id", "core_tag", "conductor_material", "thermocouple_type", "thermocouple_polarity", "revision", "lifecycle_status"}, "Cable core"),
            ("panel_wires", {"id", "tag", "role", "terminal_path"}, {"cross_section_mm2", "colour", "conductor_material", "thermocouple_type", "thermocouple_polarity", "thermocouple_cable_designation", "revision", "lifecycle_status"}, "Panel wire"),
            ("signals", {"id", "tag", "description", "kind"}, {"unit", "phase", "measurement_channel_id"}, "Signal definition"),
            ("signal_bindings", {"id", "signal_id", "carrier_kind", "carrier_id"}, {"direction"}, "Signal carrier binding"),
            ("connection_hops", {"id", "from_terminal", "to_terminal", "carrier_kind", "carrier_id"}, {"revision", "lifecycle_status", "supersedes_hop_id"}, "Physical connection hop"),

            ("tag_policy", {"record_kind", "prefix"}, {"separator", "minimum_digits", "next_number"}, "Wiring tag series"),
        )
        if schema >= 9:
            _field_contracts = tuple(
                (name, required | {"lifecycle_status"}, optional - {"lifecycle_status"}, label)
                if name in {"cores", "panel_wires"}
                else (name, required, optional, label)
                for name, required, optional, label in _field_contracts
            )
        if schema < 4:
            _field_contracts = tuple(item for item in _field_contracts if item[0] != "connection_hops")
        if schema >= 6:
            _field_contracts += ((
                "endpoint_bindings", {"id", "signal_id", "endpoint"}, {"direction"}, "Signal endpoint binding",
            ),)
        if schema >= 8:
            _field_contracts += ((
                "ct_secondary_circuits",
                {"id", "ct_id", "phase", "s1_terminal", "s2_terminal", "s1_carrier_ids", "s2_carrier_ids", "shorting_accessory_id", "shorting_s1_terminal_point_id", "shorting_s2_terminal_point_id"},
                {"secondary_state", "test_disconnect_accessory_id",
                 "test_disconnect_ct_s1_terminal_point_id", "test_disconnect_ct_s2_terminal_point_id",
                 "test_disconnect_burden_s1_terminal_point_id", "test_disconnect_burden_s2_terminal_point_id"},
                "CT secondary circuit",
            ),)

        if schema >= 11:
            _field_contracts += ((
                "voltage_transformer_secondary_circuits",
                {"id", "transformer_kind", "transformer_id", "phase",
                 "secondary_a_terminal", "secondary_b_terminal", "a_carrier_ids", "b_carrier_ids",
                 "a_destination_terminal_point_id", "b_destination_terminal_point_id", "fused_leg",
                 "fuse_accessory_id", "fuse_input_terminal_point_id", "fuse_output_terminal_point_id",
                 "earth_accessory_id", "earth_secondary_terminal_point_id", "earth_pe_terminal_point_id"},
                {"state"}, "PT/CVT secondary circuit",
            ),)
        if schema >= 5:
            _field_contracts += (
                ("terminal_blocks", {"id", "tag", "panel_id", "location", "terminal_count"},
                 {"terminal_type", "manufacturer", "part_number", "revision", "lifecycle_status"}, "Terminal block"),
                ("terminal_points", {"id", "terminal_block_id", "terminal_number", "designation"},
                 terminal_point_optional_fields, "Terminal point"),
                ("terminal_accessories", {"id", "tag", "terminal_block_id", "kind", "state", "terminal_point_ids"},
                 {"conductive_pairs", "rated_voltage_v", "rated_current_a", "manufacturer", "part_number"}, "Terminal accessory"),
            )
            for item in data["terminal_accessories"]:
                if not isinstance(item["terminal_point_ids"], list) or any(not isinstance(value, str) for value in item["terminal_point_ids"]):
                    raise InstrumentationWiringSerializationError("Terminal accessory terminal_point_ids must be an array of strings.")
                pairs = item.get("conductive_pairs", [])
                if not isinstance(pairs, list) or any(
                    not isinstance(pair, list) or len(pair) != 2 or any(not isinstance(value, str) for value in pair)
                    for pair in pairs
                ):
                    raise InstrumentationWiringSerializationError("Terminal accessory conductive_pairs must be an array of two-string arrays.")
        if schema >= 8:
            for item in data["ct_secondary_circuits"]:
                _check_record_fields(
                    item,
                    required={
                        "id", "ct_id", "phase", "s1_terminal", "s2_terminal",
                        "s1_carrier_ids", "s2_carrier_ids", "shorting_accessory_id",
                        "shorting_s1_terminal_point_id", "shorting_s2_terminal_point_id",
                    },
                    optional={"secondary_state", "test_disconnect_accessory_id", "test_disconnect_ct_s1_terminal_point_id", "test_disconnect_ct_s2_terminal_point_id", "test_disconnect_burden_s1_terminal_point_id", "test_disconnect_burden_s2_terminal_point_id"},
                    label="CT secondary circuit",
                )
                _terminal_from_dict(item["s1_terminal"], schema=schema)
                _terminal_from_dict(item["s2_terminal"], schema=schema)
                for field_name in ("s1_carrier_ids", "s2_carrier_ids"):
                    values = item[field_name]
                    if (
                        not isinstance(values, list)
                        or not values
                        or any(not isinstance(value, str) or not value.strip() for value in values)
                        or len(values) != len(set(values))
                    ):
                        raise InstrumentationWiringSerializationError(
                            f"CT secondary circuit {field_name} must be a non-empty array of unique strings."
                        )
        if schema >= 11:
            for item in data["voltage_transformer_secondary_circuits"]:
                for name in ("secondary_a_terminal", "secondary_b_terminal"):
                    _terminal_from_dict(item[name], schema=schema)
                for name in ("a_carrier_ids", "b_carrier_ids"):
                    values = item[name]
                    if not isinstance(values, list) or not values or any(
                        not isinstance(value, str) or not value.strip() for value in values
                    ) or len(values) != len(set(values)):
                        raise InstrumentationWiringSerializationError(
                            f"PT/CVT secondary circuit {name} must be a non-empty array of unique strings."
                        )
        if schema >= 6:
            for item in data["endpoint_bindings"]:
                endpoint = item.get("endpoint")
                if not isinstance(endpoint, Mapping):
                    raise InstrumentationWiringSerializationError("Signal endpoint reference must be an object.")
                _check_record_fields(
                    endpoint,
                    required={"kind", "endpoint_id", "owner_id", "port", "physical_terminal"},
                    optional=set(),
                    label="Signal endpoint reference",
                )
                _terminal_from_dict(endpoint["physical_terminal"], schema=schema)
        for collection_name, required, optional, label in _field_contracts:
            for item in data[collection_name]:
                _check_record_fields(item, required=required, optional=optional, label=label)
        cables = tuple(CableAssembly(**dict(item)) for item in data["cables"])
        cores = tuple(
            CableCore(
                id=item["id"], cable_id=item["cable_id"], core_number=item["core_number"],
                role=WiringConductorRole(item["role"]),
                terminal_path=tuple(_terminal_from_dict(ref, schema=schema) for ref in item.get("terminal_path", ())),
                colour=item.get("colour"), pair_id=item.get("pair_id"), core_tag=item.get("core_tag"),
                conductor_material=item.get("conductor_material"),
                thermocouple_type=item.get("thermocouple_type"),
                thermocouple_polarity=item.get("thermocouple_polarity"),
                revision=item.get("revision", 1),
                lifecycle_status=item.get("lifecycle_status", "PLANNED"),
            )
            for item in data["cores"]
        )
        panel_wires = tuple(
            PanelWire(
                id=item["id"], tag=item["tag"], role=WiringConductorRole(item["role"]),
                terminal_path=tuple(_terminal_from_dict(ref, schema=schema) for ref in item["terminal_path"]),
                cross_section_mm2=item.get("cross_section_mm2"), colour=item.get("colour"),
                conductor_material=item.get("conductor_material"),
                thermocouple_type=item.get("thermocouple_type"),
                thermocouple_polarity=item.get("thermocouple_polarity"),
                thermocouple_cable_designation=item.get("thermocouple_cable_designation"),
                revision=item.get("revision", 1),
                lifecycle_status=item.get("lifecycle_status", "PLANNED"),
            )
            for item in data["panel_wires"]
        )
        signals = tuple(
            SignalDefinition(
                id=item["id"], tag=item["tag"], description=item["description"],
                kind=SignalKind(item["kind"]), unit=item.get("unit"), phase=item.get("phase"),
                measurement_channel_id=item.get("measurement_channel_id"),
            )
            for item in data["signals"]
        )
        tag_policy = WiringTagPolicy(series=tuple(
            WiringTagSeries(**dict(item)) for item in data["tag_policy"]
        ))
        terminal_blocks = tuple(
            TerminalBlock(**dict(item)) for item in data.get("terminal_blocks", ())
        )
        terminal_points = tuple(
            TerminalPoint(**dict(item)) for item in data.get("terminal_points", ())
        )
        terminal_accessories = tuple(
            TerminalAccessory(
                id=item["id"], tag=item["tag"], terminal_block_id=item["terminal_block_id"],
                kind=TerminalAccessoryKind(item["kind"]),
                state=TerminalAccessoryState(item["state"]),
                terminal_point_ids=tuple(item["terminal_point_ids"]),
                conductive_pairs=tuple(tuple(pair) for pair in item.get("conductive_pairs", ())),
                rated_voltage_v=item.get("rated_voltage_v"),
                rated_current_a=item.get("rated_current_a"),
                manufacturer=item.get("manufacturer"), part_number=item.get("part_number"),
            )
            for item in data.get("terminal_accessories", ())
        )
        ct_secondary_circuits = tuple(
            CTSecondaryCircuit(
                id=item["id"], ct_id=item["ct_id"], phase=item["phase"],
                s1_terminal=_terminal_from_dict(item["s1_terminal"], schema=schema),
                s2_terminal=_terminal_from_dict(item["s2_terminal"], schema=schema),
                s1_carrier_ids=tuple(item["s1_carrier_ids"]),
                s2_carrier_ids=tuple(item["s2_carrier_ids"]),
                shorting_accessory_id=item["shorting_accessory_id"],
                shorting_s1_terminal_point_id=item["shorting_s1_terminal_point_id"],
                shorting_s2_terminal_point_id=item["shorting_s2_terminal_point_id"],
                secondary_state=CTSecondaryCircuitState(item.get("secondary_state", "UNKNOWN")),
                test_disconnect_accessory_id=item.get("test_disconnect_accessory_id"),
                test_disconnect_ct_s1_terminal_point_id=item.get("test_disconnect_ct_s1_terminal_point_id"),
                test_disconnect_ct_s2_terminal_point_id=item.get("test_disconnect_ct_s2_terminal_point_id"),
                test_disconnect_burden_s1_terminal_point_id=item.get("test_disconnect_burden_s1_terminal_point_id"),
                test_disconnect_burden_s2_terminal_point_id=item.get("test_disconnect_burden_s2_terminal_point_id"),
            )
            for item in data.get("ct_secondary_circuits", ())
        )
        voltage_transformer_secondary_circuits = tuple(
            VoltageTransformerSecondaryCircuit(
                id=item["id"],
                transformer_kind=VoltageTransformerKind(item["transformer_kind"]),
                transformer_id=item["transformer_id"],
                phase=item["phase"],
                secondary_a_terminal=_terminal_from_dict(item["secondary_a_terminal"], schema=schema),
                secondary_b_terminal=_terminal_from_dict(item["secondary_b_terminal"], schema=schema),
                a_carrier_ids=tuple(item["a_carrier_ids"]),
                b_carrier_ids=tuple(item["b_carrier_ids"]),
                a_destination_terminal_point_id=item["a_destination_terminal_point_id"],
                b_destination_terminal_point_id=item["b_destination_terminal_point_id"],
                fused_leg=item["fused_leg"],
                fuse_accessory_id=item["fuse_accessory_id"],
                fuse_input_terminal_point_id=item["fuse_input_terminal_point_id"],
                fuse_output_terminal_point_id=item["fuse_output_terminal_point_id"],
                earth_accessory_id=item["earth_accessory_id"],
                earth_secondary_terminal_point_id=item["earth_secondary_terminal_point_id"],
                earth_pe_terminal_point_id=item["earth_pe_terminal_point_id"],
                state=VoltageTransformerSecondaryState(item.get("state", "UNKNOWN")),
            )
            for item in data.get("voltage_transformer_secondary_circuits", ())
        )
        bindings = tuple(
            SignalCarrierBinding(
                id=item["id"], signal_id=item["signal_id"],
                carrier_kind=CarrierKind(item["carrier_kind"]),
                carrier_id=item["carrier_id"], direction=item.get("direction", "BIDIRECTIONAL"),
            )
            for item in data["signal_bindings"]
        )
        hops = tuple(
            PhysicalConnectionHop(
                id=item["id"],
                from_terminal=_terminal_from_dict(item["from_terminal"], schema=schema),
                to_terminal=_terminal_from_dict(item["to_terminal"], schema=schema),
                carrier_kind=CarrierKind(item["carrier_kind"]),
                carrier_id=item["carrier_id"],
                revision=item.get("revision", 1),
                lifecycle_status=item.get("lifecycle_status", "PLANNED"),
                supersedes_hop_id=item.get("supersedes_hop_id"),
            )
            for item in data.get("connection_hops", ())
        )
        endpoint_bindings = tuple(
            SignalEndpointBinding(
                id=item["id"],
                signal_id=item["signal_id"],
                endpoint=SignalEndpointReference(
                    kind=SignalEndpointKind(item["endpoint"]["kind"]),
                    endpoint_id=item["endpoint"]["endpoint_id"],
                    owner_id=item["endpoint"]["owner_id"],
                    port=item["endpoint"]["port"],
                    physical_terminal=_terminal_from_dict(item["endpoint"]["physical_terminal"], schema=schema),
                ),
                direction=item.get("direction", "SOURCE_TO_SINK"),
            )
            for item in data.get("endpoint_bindings", ())
        )
        return InstrumentationWiringInventory(
            cables=cables, cores=cores, panel_wires=panel_wires,
            signals=signals, signal_bindings=bindings, connection_hops=hops, tag_policy=tag_policy,
            terminal_blocks=terminal_blocks, terminal_points=terminal_points,
            terminal_accessories=terminal_accessories,
            endpoint_bindings=endpoint_bindings,
            ct_secondary_circuits=ct_secondary_circuits,
            voltage_transformer_secondary_circuits=voltage_transformer_secondary_circuits,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise InstrumentationWiringSerializationError(
            f"Invalid instrumentation wiring inventory: {exc}"
        ) from exc


__all__ = [
    "WIRING_SCHEMA_VERSION",
    "InstrumentationWiringSerializationError",
    "serialize_instrumentation_wiring",
    "deserialize_instrumentation_wiring",
]
