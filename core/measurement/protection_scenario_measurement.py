"""Detached CT-current and PT/CVT-voltage samples from explicit fault contributions.

All scenario samples preserve binding, channel, instrument, topology and study
provenance without mutating live MeasurementChannel state.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite
from numbers import Real
from types import MappingProxyType
from typing import Any, Mapping

from core.measurement.measurement_channel import MeasurementChannel, MeasurementSignalType
from core.measurement.measurement_generation import (
    MeasurementGeneration,
    PreparedMeasurementContext,
)
from core.model import EndpointReference
from core.network import CTMeasurementAssociation, TopologyEndpointReference
from core.network.voltage_instrument_measurement_association import VoltageInstrumentMeasurementAssociationResolver
from core.protection.protection_measurement_binding import ProtectionMeasurementBinding
from core.solver.short_circuit.result import ContributionStatus, ShortCircuitResult


_CBCT_MEMBER_CONVERSION_TOKEN = object()


@dataclass(frozen=True, slots=True)
class ProtectionScenarioMeasurementSample:
    """Immutable CT-current or PT/CVT-voltage sample for one study scenario."""

    scenario_id: str
    binding_id: str
    protection_element_id: str
    relay_input_id: str
    channel_id: str
    instrument_id: str
    quantity_key: str
    phase_or_sequence: str
    value: float | complex
    unit: str
    reference_basis_id: str
    provenance: Mapping[str, Any]

    def __post_init__(self) -> None:
        for name in (
            "scenario_id", "binding_id", "protection_element_id", "relay_input_id",
            "channel_id", "instrument_id", "quantity_key", "phase_or_sequence",
            "unit", "reference_basis_id",
        ):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be a non-empty string.")
            object.__setattr__(self, name, value.strip())
        if isinstance(self.value, bool):
            raise TypeError("Scenario measurement value must be a real scalar or complex phasor.")
        if isinstance(self.value, complex):
            if not isfinite(self.value.real) or not isfinite(self.value.imag):
                raise ValueError("Scenario measurement phasor must be finite.")
        elif isinstance(self.value, Real):
            scalar = float(self.value)
            if not isfinite(scalar):
                raise ValueError("Scenario measurement scalar must be finite.")
            object.__setattr__(self, "value", scalar)
        else:
            raise TypeError("Scenario measurement value must be a real scalar or complex phasor.")
        if self.unit not in {"A", "V", "kV"}:
            raise ValueError("Protection scenario samples must use canonical secondary units A, V or kV.")
        if not isinstance(self.provenance, Mapping):
            raise TypeError("provenance must be a mapping.")
        provenance = dict(self.provenance)
        recorded_scenario_id = provenance.get("scenario_id")
        if recorded_scenario_id is not None and recorded_scenario_id != self.scenario_id:
            raise ValueError(
                "Scenario measurement provenance scenario_id must match the sample scenario_id."
            )
        # Preserve scenario identity in detached provenance as well as the typed
        # field so flattened projections and exports retain scenario correlation.
        provenance["scenario_id"] = self.scenario_id
        object.__setattr__(self, "provenance", MappingProxyType(provenance))


class ProtectionScenarioMeasurementAdapter:
    """Convert explicitly bound CT and PT/CVT contributions into detached samples."""

    def __init__(self, generation: MeasurementGeneration | None = None) -> None:
        self._generation = generation or MeasurementGeneration()
        if not isinstance(self._generation, MeasurementGeneration):
            raise TypeError("generation must be a MeasurementGeneration.")

    @staticmethod
    def _validate_phase_channel(
        binding: ProtectionMeasurementBinding,
        channel: MeasurementChannel,
        *,
        cbct_member_token: object | None = None,
    ) -> None:
        """Reject a CT binding whose declared phase differs from its channel."""
        if cbct_member_token is _CBCT_MEMBER_CONVERSION_TOKEN:
            return
        declared = binding.phase_or_sequence.strip().upper()
        aliases = {
            "IA": "A", "IB": "B", "IC": "C",
            "I1": "POSITIVE_SEQUENCE",
            "I2": "NEGATIVE_SEQUENCE",
            "I0": "ZERO_SEQUENCE",
        }
        expected_phase = aliases.get(declared, declared)
        channel_phase = getattr(channel.phase, "value", channel.phase)
        if expected_phase not in {
            "A", "B", "C", "N",
            "POSITIVE_SEQUENCE", "NEGATIVE_SEQUENCE", "ZERO_SEQUENCE",
        }:
            raise ValueError(
                f"Protection CT binding phase {binding.phase_or_sequence!r} "
                "has no canonical MeasurementChannel phase mapping."
            )
        if channel_phase != expected_phase:
            raise ValueError(
                f"Protection CT binding phase {binding.phase_or_sequence!r} "
                f"does not match MeasurementChannel phase {channel_phase!r}."
            )

    def convert_voltage_pt_cvt_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        network: Any,
    ) -> ProtectionScenarioMeasurementSample:
        """Convert an explicitly bound PT/CVT sequence-voltage result to a detached V sample."""
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be a ProtectionMeasurementBinding.")
        if not isinstance(result, ShortCircuitResult):
            raise TypeError("result must be a ShortCircuitResult.")
        if not isinstance(channel, MeasurementChannel):
            raise TypeError("channel must be a MeasurementChannel.")
        if binding.measurement_type.strip().lower() != "voltage":
            raise ValueError("PT/CVT scenario adapter only accepts voltage bindings.")
        if binding.instrument_id != getattr(instrument, "id", None):
            raise ValueError("Binding instrument identity does not match the supplied PT/CVT.")
        if binding.channel_id != channel.id:
            raise ValueError("Binding channel identity does not match the supplied MeasurementChannel.")
        if binding.result_quantity != "sequence_bus_voltages_pu":
            raise ValueError(
                "PT/CVT post-fault voltage binding must explicitly select sequence_bus_voltages_pu."
            )
        if channel.signal_type is not MeasurementSignalType.VOLTAGE or str(channel.unit).strip().upper() not in {"V", "KV"}:
            raise ValueError("PT/CVT scenario voltage channels must be VOLTAGE signals in V or kV.")
        if getattr(channel, "source_id", None) != instrument.id:
            raise ValueError("MeasurementChannel source identity must match the bound PT/CVT.")
        if not result.success or result.status.value != "COMPLETE":
            raise ValueError("PT/CVT scenario samples require a complete successful short-circuit result.")
        if result.provenance.get("calculation_domain") == "PHASE_DOMAIN":
            raise ValueError(
                "Phase-domain short-circuit results do not publish the sequence Bus-voltage contract."
            )
        sequence_status = result.values.get("sequence_bus_voltage_status")
        if sequence_status is not ContributionStatus.COMPLETE:
            raise ValueError("PT/CVT scenario samples require COMPLETE sequence Bus-voltage coverage.")

        try:
            association = VoltageInstrumentMeasurementAssociationResolver(network).resolve(instrument)
        except (AttributeError, KeyError, TypeError, ValueError, RuntimeError) as exc:
            raise ValueError(f"PT/CVT primary topology could not be resolved: {exc}") from exc
        if not association.in_service:
            raise ValueError("PT/CVT primary association is out of service.")
        topology_revision = result.provenance.get("topology_revision")
        if (
            isinstance(topology_revision, bool)
            or not isinstance(topology_revision, int)
            or topology_revision != association.topology_revision
        ):
            raise ValueError("PT/CVT primary topology revision does not match the solved scenario result.")
        project_id = result.provenance.get("project_id")
        activation_generation = result.provenance.get("activation_generation")
        if not isinstance(project_id, str) or not project_id.strip():
            raise ValueError("PT/CVT scenario result lacks project provenance.")
        if (
            isinstance(activation_generation, bool)
            or not isinstance(activation_generation, int)
            or activation_generation < 1
        ):
            raise ValueError("PT/CVT scenario result lacks valid activation-generation provenance.")

        endpoint = binding.source_endpoint_reference
        if endpoint.is_bus:
            selected_topology_endpoint = TopologyEndpointReference.from_bus(endpoint)
            expected_side = "bus"
        elif endpoint.is_terminal:
            selected_topology_endpoint = TopologyEndpointReference.from_terminal(endpoint)
            expected_side = (
                "from" if endpoint.terminal_role.upper() == "FROM"
                else "to" if endpoint.terminal_role.upper() == "TO"
                else "equipment"
            )
        else:
            raise ValueError("PT/CVT voltage binding source must be an explicit Bus attachment or equipment terminal.")
        if binding.electrical_side.strip().lower() != expected_side:
            raise ValueError(
                f"Voltage binding electrical_side must be {expected_side!r} for its configured source endpoint."
            )
        primary_components = {
            "primary_a": association.primary_a_component,
            "primary_b": association.primary_b_component,
        }
        matching_primary_sides = tuple(
            side for side, component in primary_components.items()
            if selected_topology_endpoint in component
        )
        if len(matching_primary_sides) != 1:
            raise ValueError(
                "Configured measured Bus/line endpoint must belong to exactly one PT/CVT primary topology component."
            )
        selected_primary_side = matching_primary_sides[0]
        if selected_primary_side == "primary_a":
            selected_primary_terminal = association.primary_a_terminal_reference
        else:
            selected_primary_terminal = association.primary_b_terminal_reference
        primary_bus_endpoints = (
            association.primary_a_network_endpoint,
            association.primary_b_network_endpoint,
        )
        if any(not item.is_bus for item in primary_bus_endpoints):
            raise ValueError(
                "PT/CVT sequence-voltage measurement requires both primary leads to resolve directly to Core Buses."
            )
        measurement_bus_id = (
            association.primary_a_network_endpoint.bus_reference.object_id
            if selected_primary_side == "primary_a"
            else association.primary_b_network_endpoint.bus_reference.object_id
        )

        phase_pair = frozenset((
            association.primary_a_conductor_role,
            association.primary_b_conductor_role,
        ))
        phase_designation = {
            frozenset(("A", "B")): "AB",
            frozenset(("B", "C")): "BC",
            frozenset(("C", "A")): "CA",
        }.get(phase_pair)
        if phase_designation is None:
            raise ValueError("PT/CVT voltage binding requires an explicit phase-to-phase A/B/C primary pair.")
        bound_phase = binding.phase_or_sequence.strip().upper()
        channel_phase = str(getattr(channel.phase, "value", channel.phase)).upper()
        if bound_phase != phase_designation or binding.phase_or_sequence != phase_designation or channel_phase != phase_designation:
            raise ValueError(
                f"PT/CVT voltage binding and channel phase must both use canonical {phase_designation}."
            )
        secondary_pair = (
            association.secondary_a_terminal_reference,
            association.secondary_b_terminal_reference,
        )
        if (channel.source_terminal, channel.secondary_terminal) != secondary_pair:
            raise ValueError(
                "PT/CVT voltage channel must reference the canonical secondary A/X1 then B/X2 terminal pair."
            )

        ratio = float(getattr(instrument, "voltage_ratio"))
        if (
            not isfinite(ratio)
            or ratio <= 0.0
            or abs(ratio - binding.instrument_ratio) > max(1e-9, ratio * 1e-9)
        ):
            raise ValueError("Configured binding ratio does not match the authoritative PT/CVT voltage ratio.")

        context = PreparedMeasurementContext(
            source_id=instrument.id,
            source_terminal=selected_primary_terminal,
            bus_id=measurement_bus_id,
            electrical_side=binding.electrical_side,
            quantity=result,
        )
        secondary_voltage_phasor_v = self._generation.generate_short_circuit_voltage_phasor(
            context,
            instrument,
            channel,
            network=network,
            update_channel=False,
        )
        unit_key = str(channel.unit).strip().upper()
        if unit_key not in {"V", "KV"}:
            raise ValueError(
                f"PT/CVT voltage channel unit must be V or kV; received {channel.unit!r}."
            )
        channel_scale = float(channel.scale)
        channel_polarity = float(channel.polarity)
        if (
            not isfinite(channel_scale)
            or not isfinite(channel_polarity)
            or channel_scale == 0.0
            or abs(channel_polarity) != 1.0
        ):
            raise ValueError("PT/CVT channel scale must be finite/nonzero and polarity must be +1 or -1.")
        output_unit = "V" if unit_key == "V" else "kV"
        # Keep the sample in raw instrument-secondary units. The owning
        # Application snapshot boundary applies channel scale/polarity once.
        value = (
            secondary_voltage_phasor_v
            if unit_key == "V"
            else secondary_voltage_phasor_v / 1000.0
        )
        ordered_primary_phases = (
            f"{association.primary_a_conductor_role}-{association.primary_b_conductor_role}"
        )
        provenance = {
            "project_id": project_id,
            "activation_generation": activation_generation,
            "topology_revision": topology_revision,
            "fault_bus_id": result.fault_bus_id,
            "fault_type": getattr(result.fault_type, "value", str(result.fault_type)),
            "calculation_domain": result.provenance.get("calculation_domain", "SEQUENCE_DOMAIN"),
            "sequence_bus_voltage_status": sequence_status.value,
            "sequence_bus_voltage_diagnostics": tuple(
                result.values.get("sequence_bus_voltage_diagnostics", ())
            ),
            "measurement_bus_id": measurement_bus_id,
            "pt_cvt_id": instrument.id,
            "pt_cvt_type": association.instrument_type,
            "primary_terminal_role": selected_primary_terminal.terminal_role,
            "source_equipment_id": binding.source_equipment_id,
            "source_endpoint_reference": str(endpoint),
            "electrical_side": binding.electrical_side.strip().lower(),
            "primary_phase_order": ordered_primary_phases,
            "measurement_phase_pair": phase_designation,
            "primary_a_bus_id": association.primary_a_network_endpoint.bus_reference.object_id,
            "primary_b_bus_id": association.primary_b_network_endpoint.bus_reference.object_id,
            "secondary_a_terminal": str(association.secondary_a_terminal_reference),
            "secondary_b_terminal": str(association.secondary_b_terminal_reference),
            "instrument_ratio": ratio,
            "secondary_voltage_v": abs(secondary_voltage_phasor_v),
            "secondary_voltage_phasor_v": secondary_voltage_phasor_v,
            "secondary_voltage_unit": output_unit,
            "channel_scale": channel_scale,
            "channel_polarity": channel_polarity,
            "instrument_polarity": str(
                getattr(getattr(instrument, "polarity", "NORMAL"), "value",
                        getattr(instrument, "polarity", "NORMAL"))
            ).strip().upper(),
            "pt_phase_displacement_deg": float(
                getattr(instrument, "phase_displacement_deg", 0.0)
            ),
            "voltage_base_a_kv": result.provenance.get("bus_voltage_bases_kv", {}).get(
                association.primary_a_network_endpoint.bus_reference.object_id
            ),
            "voltage_base_b_kv": result.provenance.get("bus_voltage_bases_kv", {}).get(
                association.primary_b_network_endpoint.bus_reference.object_id
            ),
        }
        basis_id = (
            f"PT_CVT_SECONDARY_{output_unit}:{instrument.id}:{channel.id}:"
            f"{ratio:.12g}:{phase_designation}:S{channel_scale:.12g}:"
            f"P{channel_polarity:+.0f}:I{provenance['instrument_polarity']}"
        )
        return ProtectionScenarioMeasurementSample(
            scenario_id=scenario_id,
            binding_id=binding.binding_id,
            protection_element_id=binding.protection_element_id,
            relay_input_id=binding.relay_input_id,
            channel_id=channel.id,
            instrument_id=instrument.id,
            quantity_key=binding.result_quantity,
            phase_or_sequence=phase_designation,
            value=value,
            unit=output_unit,
            reference_basis_id=basis_id,
            provenance=provenance,
        )

    def convert_physical_conductor_ct_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        ct_association: CTMeasurementAssociation,
        conductor_id: str,
        positive_current_direction: str,
    ) -> ProtectionScenarioMeasurementSample:
        """Convert a phase-isolated physical conductor CT sample."""
        return self._convert_physical_conductor_ct_sample(
            scenario_id=scenario_id, binding=binding, result=result,
            instrument=instrument, channel=channel, ct_association=ct_association,
            conductor_id=conductor_id,
            positive_current_direction=positive_current_direction,
        )

    def _convert_physical_conductor_ct_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        ct_association: CTMeasurementAssociation,
        conductor_id: str,
        positive_current_direction: str,
        _cbct_member_token: object | None = None,
    ) -> ProtectionScenarioMeasurementSample:
        """Internal converter; CBCT bypass is reserved for validated aggregation."""
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be a ProtectionMeasurementBinding.")
        if not isinstance(result, ShortCircuitResult):
            raise TypeError("result must be a ShortCircuitResult.")
        if not isinstance(channel, MeasurementChannel):
            raise TypeError("channel must be a MeasurementChannel.")
        if not isinstance(ct_association, CTMeasurementAssociation):
            raise TypeError("ct_association must be a CTMeasurementAssociation.")
        if not result.success or result.status.value != "COMPLETE":
            raise ValueError("Physical conductor CT samples require a complete successful short-circuit result.")
        if result.provenance.get("calculation_domain") != "PHASE_DOMAIN":
            raise ValueError("Physical conductor CT samples require an explicitly identified PHASE_DOMAIN result.")
        if result.conductor_current_status is not ContributionStatus.COMPLETE:
            raise ValueError("Neutral CT/CBCT execution requires COMPLETE physical conductor-current coverage.")
        result_revision = result.provenance.get("topology_revision")
        if (
            isinstance(result_revision, bool)
            or not isinstance(result_revision, int)
            or result_revision < 0
            or ct_association.topology_revision != result_revision
        ):
            raise ValueError(
                "CT primary association topology revision does not match the solved "
                "phase-domain conductor-current result."
            )
        result_project = result.provenance.get("project_id")
        if not isinstance(result_project, str) or not result_project.strip():
            raise ValueError("Phase-domain conductor-current result lacks project provenance.")
        result_generation = result.provenance.get("activation_generation")
        if (
            isinstance(result_generation, bool)
            or not isinstance(result_generation, int)
            or result_generation < 1
        ):
            raise ValueError("Phase-domain conductor-current result lacks valid activation provenance.")
        if binding.measurement_type.strip().lower() != "current":
            raise ValueError("Physical conductor adapter only accepts current bindings.")
        if binding.instrument_id != getattr(instrument, "id", None):
            raise ValueError("Binding instrument identity does not match the supplied CT.")
        if binding.channel_id != channel.id:
            raise ValueError("Binding channel identity does not match the supplied MeasurementChannel.")
        self._validate_phase_channel(binding, channel, cbct_member_token=_cbct_member_token)
        endpoint = binding.source_endpoint_reference
        if not isinstance(endpoint, EndpointReference) or not endpoint.is_terminal:
            raise ValueError("Physical conductor CT requires an explicit equipment-terminal endpoint.")
        if endpoint.object_id != binding.source_equipment_id:
            raise ValueError("Physical conductor CT endpoint must identify the configured source equipment.")
        if not endpoint.terminal_role or any(ch.isspace() for ch in endpoint.terminal_role):
            raise ValueError("Physical conductor CT endpoint must use a canonical terminal role.")
        if not isinstance(conductor_id, str) or not conductor_id.strip():
            raise ValueError("conductor_id must be explicit.")
        conductor_id = conductor_id.strip()
        expected_quantity = f"conductor_currents.{conductor_id}"
        if binding.result_quantity != expected_quantity:
            raise ValueError("Binding result_quantity must exactly identify the configured physical conductor record.")
        record_key = f"{endpoint.object_id}:{endpoint.terminal_role}:{conductor_id}"
        try:
            record = result.conductor_currents[record_key]
        except KeyError as exc:
            raise ValueError(f"Short-circuit result has no physical conductor-current record {record_key!r}.") from exc
        if record.phase_or_sequence != binding.phase_or_sequence.strip().upper():
            raise ValueError("Binding conductor role does not match the physical current record.")
        if record.equipment_id != endpoint.object_id or record.terminal_role != endpoint.terminal_role:
            raise ValueError("Physical current record identity does not match the configured terminal.")
        ct_side = ct_association.locate_measurement_endpoint(endpoint)
        ct_terminal = ct_association.p1_terminal_reference if ct_side == "P1_SIDE" else ct_association.p2_terminal_reference
        context = PreparedMeasurementContext(
            source_id=ct_association.ct_id,
            source_terminal=ct_terminal,
            bus_id=record.bus_id,
            electrical_side=ct_side,
            quantity=result,
        )
        value = self._generation.convert_short_circuit_conductor_current(
            context,
            instrument,
            channel,
            equipment_terminal_reference=endpoint,
            conductor_current=record,
            positive_current_direction=positive_current_direction,
            ct_association=ct_association,
        )
        ratio = float(getattr(instrument, "ratio"))
        if not isfinite(ratio) or ratio <= 0.0 or abs(ratio - binding.instrument_ratio) > max(1e-9, ratio * 1e-9):
            raise ValueError("Configured binding ratio does not match the authoritative CT ratio.")
        provenance = {
            "project_id": result.provenance.get("project_id"),
            "activation_generation": result.provenance.get("activation_generation"),
            "topology_revision": result.provenance.get("topology_revision"),
            "calculation_domain": result.provenance.get("calculation_domain"),
            "fault_bus_id": result.fault_bus_id,
            "equipment_id": endpoint.object_id,
            "equipment_terminal_role": endpoint.terminal_role,
            "conductor_id": conductor_id,
            "conductor_role": record.phase_or_sequence,
            "physical_node_id": record.provenance.get("physical_node_id"),
            "conductor_current_reference_direction": record.reference_direction,
            "conductor_current_units": record.current_units,
            "terminal_current_reference_direction": record.reference_direction,
            "current_units": record.current_units,
            "conductor_current_a": record.provenance.get("current_a"),
            "measurement_bus_id": record.bus_id,
            "ct_id": ct_association.ct_id,
            "ct_primary_side": ct_side,
            "ct_topology_revision": ct_association.topology_revision,
            "instrument_ratio": ratio,
            "ct_positive_current_direction": ct_association.positive_current_direction,
            "positive_current_direction": positive_current_direction,
        }
        measurement_point_id = binding.metadata.get("measurement_point_id")
        residual_source_mode = binding.metadata.get("residual_source_mode")
        if measurement_point_id is not None:
            provenance["measurement_point_id"] = measurement_point_id
        if residual_source_mode is not None:
            provenance["residual_source_mode"] = residual_source_mode
        basis_id = f"CT_SECONDARY_A:{ct_association.ct_id}:{channel.id}:{ratio:.12g}"
        return ProtectionScenarioMeasurementSample(
            scenario_id=scenario_id,
            binding_id=binding.binding_id,
            protection_element_id=binding.protection_element_id,
            relay_input_id=binding.relay_input_id,
            channel_id=channel.id,
            instrument_id=ct_association.ct_id,
            quantity_key=expected_quantity,
            phase_or_sequence=binding.phase_or_sequence,
            value=complex(value),
            unit="A",
            reference_basis_id=basis_id,
            provenance=provenance,
        )

    def convert_neutral_ct_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        ct_association: CTMeasurementAssociation,
        construction: Any,
    ) -> ProtectionScenarioMeasurementSample:
        """Execute a direct Neutral CT from its configured physical neutral node."""
        endpoint = binding.source_endpoint_reference
        if construction.equipment_id != binding.source_equipment_id or construction.terminal_role != endpoint.terminal_role:
            raise ValueError("Neutral CT construction equipment/terminal does not match its measurement binding.")
        sample = self.convert_physical_conductor_ct_sample(
            scenario_id=scenario_id, binding=binding, result=result, instrument=instrument,
            channel=channel, ct_association=ct_association,
            conductor_id=construction.conductor_id,
            positive_current_direction=construction.positive_current_direction,
        )
        if sample.phase_or_sequence.strip().upper() != "N":
            raise ValueError("Neutral CT construction must resolve to an N conductor-current record.")
        if sample.provenance.get("physical_node_id") != construction.neutral_node_id:
            raise ValueError("Configured neutral_node_id does not match the solved physical conductor node.")
        provenance = dict(sample.provenance)
        point = binding.metadata.get("measurement_point_id")
        if not isinstance(point, str) or not point.strip():
            raise ValueError("Direct Neutral CT binding requires an explicit measurement_point_id.")
        provenance.update({
            "residual_source_mode": "NEUTRAL_CT",
            "measurement_point_id": point.strip(),
            "neutral_node_id": construction.neutral_node_id,
        })
        return ProtectionScenarioMeasurementSample(
            scenario_id=sample.scenario_id, binding_id=sample.binding_id,
            protection_element_id=sample.protection_element_id, relay_input_id=sample.relay_input_id,
            channel_id=sample.channel_id, instrument_id=sample.instrument_id,
            quantity_key=sample.quantity_key, phase_or_sequence="N", value=sample.value,
            unit=sample.unit, reference_basis_id=sample.reference_basis_id, provenance=provenance,
        )

    def convert_cbct_window_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        ct_association: CTMeasurementAssociation,
        construction: Any,
    ) -> ProtectionScenarioMeasurementSample:
        """Sum only the explicitly enclosed, co-terminal CBCT conductor records."""
        conductors = tuple(getattr(construction, "conductors", ()))
        if not conductors or not getattr(construction, "window_id", None):
            raise ValueError("CBCT requires an explicit physical window and conductor membership.")
        if binding.result_quantity != f"conductor_currents.CBCT:{construction.window_id}":
            raise ValueError("CBCT binding result_quantity must identify its exact physical window.")
        endpoint = binding.source_endpoint_reference
        if not endpoint.is_terminal:
            raise ValueError("CBCT measurement binding must identify one equipment terminal.")
        if any(item.equipment_id != endpoint.object_id or item.terminal_role != endpoint.terminal_role for item in conductors):
            raise ValueError("Every CBCT enclosed conductor must belong to the same configured equipment terminal.")
        samples = []
        for item in conductors:
            member_binding = replace(
                binding,
                phase_or_sequence=item.phase_or_sequence,
                result_quantity=f"conductor_currents.{item.conductor_id}",
            )
            samples.append(self._convert_physical_conductor_ct_sample(
                scenario_id=scenario_id, binding=member_binding, result=result,
                instrument=instrument, channel=channel, ct_association=ct_association,
                conductor_id=item.conductor_id,
                positive_current_direction=item.positive_current_direction,
                _cbct_member_token=_CBCT_MEMBER_CONVERSION_TOKEN,
            ))
        if len({(x.provenance.get("topology_revision"), x.provenance.get("measurement_bus_id")) for x in samples}) != 1:
            raise ValueError("CBCT enclosed conductor records do not share one topology revision and measurement Bus.")
        point = binding.metadata.get("measurement_point_id")
        if not isinstance(point, str) or not point.strip():
            raise ValueError("CBCT binding requires an explicit measurement_point_id.")
        provenance = dict(samples[0].provenance)
        provenance.update({
            "residual_source_mode": "CBCT",
            "measurement_point_id": point.strip(),
            "cbct_window_id": construction.window_id,
            "cbct_enclosed_conductor_ids": tuple(item.conductor_id for item in conductors),
            "cbct_neutral_included": construction.neutral_included,
            "cbct_member_provenance": tuple(dict(sample.provenance) for sample in samples),
        })
        return ProtectionScenarioMeasurementSample(
            scenario_id=scenario_id, binding_id=binding.binding_id,
            protection_element_id=binding.protection_element_id, relay_input_id=binding.relay_input_id,
            channel_id=channel.id, instrument_id=ct_association.ct_id,
            quantity_key=f"conductor_currents.CBCT:{construction.window_id}",
            phase_or_sequence="RESIDUAL",
            value=complex(sum((sample.value for sample in samples), 0j)),
            unit="A", reference_basis_id=samples[0].reference_basis_id, provenance=provenance,
        )

    def convert_terminal_ct_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        ct_association: CTMeasurementAssociation,
    ) -> ProtectionScenarioMeasurementSample:
        """Convert the exact configured equipment-terminal current without channel mutation."""
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be a ProtectionMeasurementBinding.")
        if not isinstance(result, ShortCircuitResult):
            raise TypeError("result must be a ShortCircuitResult.")
        if not isinstance(channel, MeasurementChannel):
            raise TypeError("channel must be a MeasurementChannel.")
        if not isinstance(ct_association, CTMeasurementAssociation):
            raise TypeError("ct_association must be a CTMeasurementAssociation.")
        if binding.measurement_type.strip().lower() != "current":
            raise ValueError("Terminal-current adapter only accepts current bindings.")
        if binding.instrument_id != getattr(instrument, "id", None):
            raise ValueError("Binding instrument identity does not match the supplied CT.")
        if binding.channel_id != channel.id:
            raise ValueError("Binding channel identity does not match the supplied MeasurementChannel.")
        endpoint = binding.source_endpoint_reference
        if not isinstance(endpoint, EndpointReference) or not endpoint.is_terminal:
            raise ValueError("This adapter requires an explicit equipment-terminal endpoint; Bus attachments are not terminal-current records.")
        if endpoint.object_id != binding.source_equipment_id:
            raise ValueError("Configured terminal endpoint does not match the source equipment identity.")
        parts = binding.result_quantity.split(".", 1)
        if len(parts) != 2 or parts[0] not in {"phase_currents", "sequence_currents"}:
            raise ValueError("Binding result_quantity must name an explicit phase_currents or sequence_currents member.")
        phase_member = {
            "A": "Ia", "B": "Ib", "C": "Ic",
            "POSITIVE_SEQUENCE": "I1",
            "NEGATIVE_SEQUENCE": "I2",
            "ZERO_SEQUENCE": "I0",
        }.get(binding.phase_or_sequence.strip().upper(), binding.phase_or_sequence)
        if parts[1] != phase_member:
            raise ValueError("Binding phase_or_sequence does not map to its result_quantity member.")
        ct_side = ct_association.locate_measurement_endpoint(endpoint)
        ct_terminal = ct_association.p1_terminal_reference if ct_side == "P1_SIDE" else ct_association.p2_terminal_reference
        terminal_key = f"{endpoint.object_id}:{endpoint.terminal_role}"
        try:
            terminal = result.terminal_currents[terminal_key]
        except KeyError as exc:
            raise ValueError(f"Short-circuit result has no terminal-current record for {terminal_key!r}.") from exc
        context = PreparedMeasurementContext(
            source_id=ct_association.ct_id,
            source_terminal=ct_terminal,
            bus_id=terminal.bus_id,
            electrical_side=ct_side,
            quantity=result,
        )
        value = self._generation.convert_short_circuit_terminal_current(
            context, instrument, channel,
            equipment_terminal_reference=endpoint,
            quantity_key=binding.result_quantity,
            ct_association=ct_association,
        )
        ratio = float(getattr(instrument, "ratio"))
        if not isfinite(ratio) or ratio <= 0.0 or abs(ratio - binding.instrument_ratio) > max(1e-9, ratio * 1e-9):
            raise ValueError("Configured binding ratio does not match the authoritative CT ratio.")
        provenance = {
            "project_id": result.provenance.get("project_id"),
            "activation_generation": result.provenance.get("activation_generation"),
            "topology_revision": result.provenance.get("topology_revision"),
            "fault_bus_id": result.fault_bus_id,
            "equipment_id": endpoint.object_id,
            "equipment_type": terminal.equipment_type,
            "equipment_terminal_role": endpoint.terminal_role,
            "terminal_current_reference_direction": terminal.reference_direction,
            "measurement_bus_id": terminal.bus_id,
            "ct_id": ct_association.ct_id,
            "ct_primary_side": ct_side,
            "ct_topology_revision": ct_association.topology_revision,
            "current_units": result.provenance.get("current_units"),
            "base_mva": result.provenance.get("base_mva"),
            "bus_voltage_base_kv": result.provenance.get("bus_voltage_bases_kv", {}).get(terminal.bus_id),
            "instrument_ratio": ratio,
            "ct_positive_current_direction": ct_association.positive_current_direction,
            "terminal_sequence_provenance": dict(terminal.sequence_provenance),
        }
        # Residual-current mode and measurement point are persisted binding
        # declarations, never inferred from CT location or channel phase.
        for metadata_key in ("measurement_point_id", "residual_source_mode"):
            declared = binding.metadata.get(metadata_key)
            if declared is not None:
                provenance[metadata_key] = declared
        basis_id = f"CT_SECONDARY_A:{ct_association.ct_id}:{channel.id}:{ratio:.12g}"
        return ProtectionScenarioMeasurementSample(
            scenario_id=scenario_id, binding_id=binding.binding_id,
            protection_element_id=binding.protection_element_id,
            relay_input_id=binding.relay_input_id, channel_id=channel.id,
            instrument_id=ct_association.ct_id, quantity_key=binding.result_quantity,
            phase_or_sequence=binding.phase_or_sequence, value=complex(value),
            unit="A", reference_basis_id=basis_id, provenance=provenance,
        )
    def convert_branch_ct_sample(
        self,
        *,
        scenario_id: str,
        binding: ProtectionMeasurementBinding,
        result: ShortCircuitResult,
        instrument: Any,
        channel: MeasurementChannel,
        ct_association: CTMeasurementAssociation,
    ) -> ProtectionScenarioMeasurementSample:
        """Convert one configured phase/sequence member without channel mutation."""
        if not isinstance(binding, ProtectionMeasurementBinding):
            raise TypeError("binding must be a ProtectionMeasurementBinding.")
        if not isinstance(result, ShortCircuitResult):
            raise TypeError("result must be a ShortCircuitResult.")
        if result.status.value != "COMPLETE" or not result.success:
            raise ValueError("Only a complete successful short-circuit result can feed a scenario sample.")
        if result.contribution_status is not ContributionStatus.COMPLETE:
            raise ValueError("Incomplete short-circuit contributions cannot feed protection samples.")
        if not isinstance(ct_association, CTMeasurementAssociation):
            raise TypeError("ct_association must be a CTMeasurementAssociation.")
        if not isinstance(channel, MeasurementChannel):
            raise TypeError("channel must be a MeasurementChannel.")
        if binding.measurement_type.strip().lower() != "current":
            raise ValueError("This adapter only accepts current measurement bindings.")
        if binding.instrument_id != getattr(instrument, "id", None):
            raise ValueError("Binding instrument identity does not match the supplied CT.")
        if binding.channel_id != channel.id:
            raise ValueError("Binding channel identity does not match the supplied MeasurementChannel.")
        if binding.source_equipment_id not in result.branch_currents:
            raise ValueError("Current adapter requires an explicit Branch contribution identity.")
        endpoint = binding.source_endpoint_reference
        if not isinstance(endpoint, EndpointReference) or not endpoint.is_terminal:
            raise ValueError("Branch CT measurement requires an explicit Branch terminal endpoint.")
        if endpoint.object_id != binding.source_equipment_id:
            raise ValueError("Branch terminal endpoint does not match the configured Branch identity.")
        side = binding.electrical_side.strip().lower()
        if side not in {"from", "to"} or endpoint.terminal_role != side.upper():
            raise ValueError("Branch CT binding must explicitly identify matching FROM or TO terminal side.")
        branch = result.branch_currents[binding.source_equipment_id]
        bus_id = branch.from_bus_id if side == "from" else branch.to_bus_id
        ct_side = ct_association.locate_measurement_endpoint(endpoint)
        ct_terminal = (
            ct_association.p1_terminal_reference
            if ct_side == "P1_SIDE"
            else ct_association.p2_terminal_reference
        )
        context = PreparedMeasurementContext(
            source_id=ct_association.ct_id,
            source_terminal=ct_terminal,
            bus_id=bus_id,
            electrical_side=side,
            quantity=result,
        )
        value = self._generation.convert_short_circuit_branch_current(
            context,
            instrument,
            channel,
            branch_id=binding.source_equipment_id,
            branch_terminal_reference=endpoint,
            quantity_key=binding.result_quantity,
            ct_association=ct_association,
        )
        quantity_parts = binding.result_quantity.split(".", 1)
        if len(quantity_parts) != 2 or quantity_parts[0] not in {"phase_currents", "sequence_currents"}:
            raise ValueError("Binding result_quantity must explicitly name a phase_currents or sequence_currents member.")
        phase_member = {
            "A": "Ia", "B": "Ib", "C": "Ic",
            "POSITIVE_SEQUENCE": "I1",
            "NEGATIVE_SEQUENCE": "I2",
            "ZERO_SEQUENCE": "I0",
        }.get(binding.phase_or_sequence.strip().upper(), binding.phase_or_sequence)
        if quantity_parts[1] != phase_member:
            raise ValueError("Binding phase_or_sequence does not map to its explicit result_quantity member.")
        ratio = float(getattr(instrument, "ratio"))
        if not isfinite(ratio) or ratio <= 0.0 or abs(ratio - binding.instrument_ratio) > max(1e-9, ratio * 1e-9):
            raise ValueError("Configured binding ratio does not match the authoritative CT ratio.")
        provenance = {
            "project_id": result.provenance.get("project_id"),
            "activation_generation": result.provenance.get("activation_generation"),
            "topology_revision": result.provenance.get("topology_revision"),
            "fault_bus_id": result.fault_bus_id,
            "branch_id": binding.source_equipment_id,
            "branch_side": side,
            "measurement_bus_id": bus_id,
            "ct_id": ct_association.ct_id,
            "ct_topology_revision": ct_association.topology_revision,
            "current_units": result.provenance.get("current_units"),
            "base_mva": result.provenance.get("base_mva"),
            "bus_voltage_base_kv": result.provenance.get("bus_voltage_bases_kv", {}).get(bus_id),
            "instrument_ratio": ratio,
            "ct_positive_current_direction": ct_association.positive_current_direction,
        }
        basis_id = f"CT_SECONDARY_A:{ct_association.ct_id}:{channel.id}:{ratio:.12g}"
        return ProtectionScenarioMeasurementSample(
            scenario_id=scenario_id,
            binding_id=binding.binding_id,
            protection_element_id=binding.protection_element_id,
            relay_input_id=binding.relay_input_id,
            channel_id=channel.id,
            instrument_id=ct_association.ct_id,
            quantity_key=binding.result_quantity,
            phase_or_sequence=binding.phase_or_sequence,
            value=complex(value),
            unit="A",
            reference_basis_id=basis_id,
            provenance=provenance,
        )


__all__ = [
    "ProtectionScenarioMeasurementSample",
    "ProtectionScenarioMeasurementAdapter",
]
