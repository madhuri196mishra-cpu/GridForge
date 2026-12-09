"""Application composition of a validated Power Flow operating point.

This module bridges a detached, solved Power Flow snapshot into the initial
exchange frame consumed by independently implemented dynamic solver plugins.
It deliberately does not infer conductor phases or synthesize current
injections from load/generator power envelopes.
"""
from __future__ import annotations

from cmath import rect
from math import isfinite, sqrt
from typing import Mapping

from core.analysis.power_flow_preparation import PreparedPowerFlow
from core.network.topology_snapshot import TopologySnapshot
from core.solver.power_flow.result import PowerFlowResult

from .solver_provider import ElectricalExchangeFrame


class PowerFlowExchangeCompositionError(ValueError):
    """Raised when a Power Flow result cannot safely seed a dynamic composition."""


def build_initial_electrical_exchange_frame(
    prepared: PreparedPowerFlow,
    result: PowerFlowResult,
    topology_snapshot: TopologySnapshot,
    *,
    phase_ids_by_bus: Mapping[str, tuple[str, ...]],
    phase_graph_topology_revision: int,
    current_base_a_by_bus: Mapping[str, float] | None = None,
    initial_time: float = 0.0,
) -> ElectricalExchangeFrame:
    """Build the first dynamic exchange frame from one solved Power Flow study.

    Phase identities must come from the caller's validated phase-domain
    conductor graph, whose topology revision must match this prepared study.
    This function never guesses phases from bus names or equipment labels.
    Three-phase current bases are derived from the prepared three-phase MVA
    and line-to-line kV bases. Other phase counts require caller-supplied
    current bases.

    The resulting frame contains bus voltages and study provenance only.
    It does not manufacture terminal-current injections.
    """
    if not isinstance(prepared, PreparedPowerFlow):
        raise TypeError("prepared must be a PreparedPowerFlow instance.")
    if not isinstance(result, PowerFlowResult):
        raise TypeError("result must be a PowerFlowResult instance.")
    if not isinstance(topology_snapshot, TopologySnapshot):
        raise TypeError("topology_snapshot must be a TopologySnapshot instance.")
    if not isinstance(phase_ids_by_bus, Mapping):
        raise TypeError("phase_ids_by_bus must be an explicit bus-to-phase mapping.")

    if not result.success:
        raise PowerFlowExchangeCompositionError(
            "An unsuccessful Power Flow result cannot seed dynamic simulation."
        )
    if result.snapshot_id != prepared.input.snapshot_id:
        raise PowerFlowExchangeCompositionError(
            "Power Flow result does not belong to the supplied prepared input snapshot."
        )
    if result.bus_ids != prepared.input.bus_ids:
        raise PowerFlowExchangeCompositionError(
            "Power Flow result bus ordering does not match the prepared snapshot."
        )

    provenance = (
        prepared.project_id,
        prepared.activation_generation,
        prepared.topology_revision,
        prepared.canonical_topology_fingerprint,
    )
    if any(value is None for value in provenance):
        raise PowerFlowExchangeCompositionError(
            "Prepared Power Flow is missing project activation or topology provenance."
        )
    if (
        topology_snapshot.project_id != prepared.project_id
        or topology_snapshot.activation_generation != prepared.activation_generation
        or topology_snapshot.topology_revision != prepared.topology_revision
        or topology_snapshot.structural_fingerprint != prepared.canonical_topology_fingerprint
    ):
        raise PowerFlowExchangeCompositionError(
            "Topology snapshot provenance does not match the prepared Power Flow study."
        )

    bus_ids = tuple(prepared.input.bus_ids)
    if tuple(topology_snapshot.bus_ids) != bus_ids:
        raise PowerFlowExchangeCompositionError(
            "Topology snapshot Bus ordering does not match the prepared Power Flow study."
        )
    if (
        isinstance(phase_graph_topology_revision, bool)
        or not isinstance(phase_graph_topology_revision, int)
        or phase_graph_topology_revision != prepared.topology_revision
    ):
        raise PowerFlowExchangeCompositionError(
            "Phase-domain conductor graph revision must match the prepared topology revision."
        )

    if len(result.voltage_magnitudes) != len(bus_ids) or len(result.voltage_angles) != len(bus_ids):
        raise PowerFlowExchangeCompositionError(
            "Power Flow voltage arrays do not cover every prepared Bus."
        )
    if isinstance(initial_time, bool) or not isinstance(initial_time, (int, float)):
        raise TypeError("initial_time must be numeric.")
    initial_time = float(initial_time)
    if not isfinite(initial_time) or initial_time < 0.0:
        raise ValueError("initial_time must be finite and non-negative.")

    phases: dict[str, tuple[str, ...]] = {}
    if set(phase_ids_by_bus) != set(bus_ids):
        raise PowerFlowExchangeCompositionError(
            "Explicit phase-domain metadata must identify every prepared Bus exactly once."
        )
    for bus_id in bus_ids:
        raw = phase_ids_by_bus[bus_id]
        if isinstance(raw, (str, bytes)):
            raise TypeError(f"Phase identities for Bus {bus_id!r} must be an ordered collection.")
        values = tuple(str(item).strip() for item in raw)
        if not values or any(not item for item in values) or len(values) != len(set(values)):
            raise PowerFlowExchangeCompositionError(
                f"Phase identities for Bus {bus_id!r} must be non-empty and unique."
            )
        phases[bus_id] = values

    supplied_current_bases = current_base_a_by_bus
    if supplied_current_bases is not None and not isinstance(supplied_current_bases, Mapping):
        raise TypeError("current_base_a_by_bus must be a mapping when supplied.")
    if supplied_current_bases is not None and set(supplied_current_bases) != set(bus_ids):
        raise PowerFlowExchangeCompositionError(
            "Explicit current bases must identify every prepared Bus exactly once."
        )

    current_bases: dict[str, float] = {}
    for bus_id in bus_ids:
        if supplied_current_bases is not None:
            raw_base = supplied_current_bases[bus_id]
        elif len(phases[bus_id]) == 3:
            # S_base is three-phase MVA and V_base is line-to-line kV.
            raw_base = prepared.base_mva * 1000.0 / (
                sqrt(3.0) * prepared.bus_voltage_bases[bus_id]
            )
        else:
            raise PowerFlowExchangeCompositionError(
                f"Bus {bus_id!r} has {len(phases[bus_id])} phases; "
                "an explicit current base is required."
            )
        if isinstance(raw_base, bool) or not isinstance(raw_base, (int, float)):
            raise TypeError(f"Current base for Bus {bus_id!r} must be numeric.")
        numeric_base = float(raw_base)
        if not isfinite(numeric_base) or numeric_base <= 0.0:
            raise PowerFlowExchangeCompositionError(
                f"Current base for Bus {bus_id!r} must be positive and finite."
            )
        current_bases[bus_id] = numeric_base

    voltages = {}
    for bus_id, magnitude, angle in zip(
        bus_ids, result.voltage_magnitudes, result.voltage_angles
    ):
        magnitude = float(magnitude)
        angle = float(angle)
        if not isfinite(magnitude) or magnitude <= 0.0 or not isfinite(angle):
            raise PowerFlowExchangeCompositionError(
                f"Power Flow voltage for Bus {bus_id!r} is invalid."
            )
        voltages[bus_id] = rect(magnitude, angle)

    provenance_record = {
        "project_id": prepared.project_id,
        "activation_generation": prepared.activation_generation,
        "topology_revision": prepared.topology_revision,
        "topology_fingerprint": prepared.canonical_topology_fingerprint,
        "phase_graph_topology_revision": phase_graph_topology_revision,
        "source_revision": prepared.source_revision,
        "power_flow_snapshot_id": prepared.input.snapshot_id,
        "current_base_source": (
            "explicit" if supplied_current_bases is not None else "three_phase_base_derivation"
        ),
    }
    return ElectricalExchangeFrame(
        epoch=0,
        time=initial_time,
        bus_voltages_pu=voltages,
        voltage_base_kv_by_bus=prepared.bus_voltage_bases,
        current_base_a_by_bus=current_bases,
        phase_ids_by_bus=phases,
        power_base_mva=prepared.base_mva,
        frequency_hz=prepared.nominal_frequency_hz,
        topology_revision=prepared.topology_revision,
        channels={"power_flow_operating_point": provenance_record},
        current_sign_convention="positive_into_network",
    )


__all__ = [
    "PowerFlowExchangeCompositionError",
    "build_initial_electrical_exchange_frame",
]
