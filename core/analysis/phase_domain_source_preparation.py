"""Fail-closed source primitive preparation for the physical phase-domain solver.

Only canonical, in-service Grid/Generator models and running Motor models
with complete explicit sequence construction data are admitted. Per-unit
impedances are converted from declared equipment bases to SI ohms before
symmetrical-component transformation. No load-flow or nameplate quantity is
used as a substitute.
"""
from __future__ import annotations

import cmath
import math
from typing import Any

from core.model.generator import Generator
from core.model.grid import Grid
from core.model.motor import Motor
from core.model.solar import Solar
from core.model.battery import Battery
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainNodeKind,
    PhaseDomainConnectionKind,
)
from core.solver.short_circuit.phase_domain_solver import (
    PhaseDomainMultiConductorSource,
    PhaseDomainGroundedMultiConductorSource,
)


def _finite_complex(value: Any, name: str) -> complex:
    try:
        result = complex(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite complex impedance.") from exc
    if not math.isfinite(result.real) or not math.isfinite(result.imag):
        raise ValueError(f"{name} must be finite.")
    if result.real <= 0.0:
        raise ValueError(f"{name} must have strictly positive resistance for a passive source primitive.")
    return result


def _sequence_to_phase(z0: complex, z1: complex, z2: complex) -> tuple[tuple[complex, ...], ...]:
    a = cmath.exp(2j * math.pi / 3.0)
    transform = (
        (1.0 + 0j, 1.0 + 0j, 1.0 + 0j),
        (1.0 + 0j, a * a, a),
        (1.0 + 0j, a, a * a),
    )
    inverse = tuple(
        tuple(transform[j][i].conjugate() / 3.0 for j in range(3))
        for i in range(3)
    )
    sequence = (z0, z1, z2)
    return tuple(
        tuple(
            sum(transform[i][k] * sequence[k] * inverse[k][j] for k in range(3))
            for j in range(3)
        )
        for i in range(3)
    )


def require_supported_inverter_source_inventory(network: Any) -> None:
    """Reject active inverter injections until a validated fault-source model exists.

    Static P/Q injection data is not a short-circuit current-limit or sequence
    response contract. This guard prevents phase-domain studies from silently
    omitting in-service Solar/Battery equipment or treating it as synchronous.
    """
    unsupported: list[str] = []
    for collection_name, equipment_label, expected_type in (
        ("solar", "Solar", Solar),
        ("batteries", "Battery", Battery),
    ):
        for equipment in tuple(getattr(network, collection_name, ()) or ()):
            if not isinstance(equipment, expected_type):
                raise TypeError(
                    f"Network {collection_name} inventory contains an unsupported "
                    f"equipment object: {type(equipment).__name__}."
                )
            if getattr(equipment, "in_service", None) is not True:
                continue
            equipment_id = getattr(equipment, "id", None)
            if not isinstance(equipment_id, str) or not equipment_id.strip():
                raise ValueError(
                    f"In-service {equipment_label.lower()} equipment requires a canonical identity."
                )
            if network.get_by_identity(equipment_id) is not equipment:
                raise ValueError(
                    f"In-service inverter injection {equipment_id!r} is not the canonical registered object."
                )
            unsupported.append(f"{equipment_label}:{equipment_id}")
    if unsupported:
        inventory = ", ".join(sorted(unsupported))
        raise ValueError(
            "Phase-domain short-circuit preparation refuses to silently omit "
            "in-service inverter-based injections. No validated Solar/Battery "
            "fault-current limit, sequence-response, control-mode or grounding "
            f"interface model is available. Unsupported in-service devices: {inventory}. "
            "A typed inverter model or an explicit study exclusion policy with "
            "per-equipment diagnostics is required."
        )


def prepare_phase_domain_source_equivalents(
    network: Any,
    graph: PhaseDomainConductorNetwork,
) -> tuple[PhaseDomainMultiConductorSource | PhaseDomainGroundedMultiConductorSource, ...]:
    """Derive ABC source primitives from registered Grid/Generator and running Motor models.

    A source must have one canonical terminal, exactly one A/B/C graph node
    for that terminal, an endpoint Bus with a matching declared impedance
    voltage base, and complete Z0/Z1/Z2 plus explicit source voltage data.
    Running Motors use locked-rotor Z1 and require an explicit physical
    neutral/electrode path; their dynamic decay is not represented here.
    Grid and Generator Z0 values represent source-internal zero-sequence
    impedance only; each source neutral grounding impedance is represented
    by a separate physical GROUND_ELECTRODE connection.
    """
    if not isinstance(graph, PhaseDomainConductorNetwork):
        raise TypeError("graph must be PhaseDomainConductorNetwork.")
    require_supported_inverter_source_inventory(network)
    nodes = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    supported_equipment = tuple(network.grids) + tuple(network.generators) + tuple(network.motors)
    sources: list[PhaseDomainMultiConductorSource | PhaseDomainGroundedMultiConductorSource] = []
    for equipment in supported_equipment:
        equipment_id = str(getattr(equipment, "id", ""))
        if not equipment_id or network.get_by_identity(equipment_id) is not equipment:
            raise ValueError("Automatic phase-domain source preparation requires canonical registered source objects.")
        if getattr(equipment, "in_service", None) is not True:
            continue
        if isinstance(equipment, Motor) and equipment.running is not True:
            continue
        if not isinstance(equipment, (Grid, Generator, Motor)):
            raise TypeError(f"Unsupported registered source model for {equipment_id!r}.")
        terminals = tuple(getattr(equipment, "terminals", ()) or ())
        if len(terminals) != 1 or terminals[0].owner is not equipment or terminals[0].role != "terminal":
            raise ValueError(f"Source {equipment_id!r} must expose exactly one canonical owned terminal.")
        endpoint = terminals[0].endpoint
        bus = endpoint if getattr(endpoint, "nominal_voltage_kv", None) is not None else getattr(endpoint, "bus", None)
        bus_id = str(getattr(bus, "id", ""))
        if not bus_id or network.get_by_identity(bus_id) is not bus:
            raise ValueError(f"Source {equipment_id!r} terminal must resolve to a canonical Bus or explicit Bus endpoint adapter.")
        base_mva = getattr(equipment, "impedance_base_mva", None)
        base_kv = getattr(equipment, "impedance_base_voltage_kv", None)
        if base_mva is None or base_kv is None:
            raise ValueError(f"Source {equipment_id!r} requires explicit impedance MVA and voltage bases.")
        base_mva, base_kv = float(base_mva), float(base_kv)
        if not math.isfinite(base_mva) or base_mva <= 0.0 or not math.isfinite(base_kv) or base_kv <= 0.0:
            raise ValueError(f"Source {equipment_id!r} has invalid impedance bases.")
        bus_kv = getattr(bus, "nominal_voltage_kv", None)
        if bus is None or bus_kv is None or not math.isclose(float(bus_kv), base_kv, rel_tol=1e-8, abs_tol=1e-8):
            raise ValueError(f"Source {equipment_id!r} impedance voltage base must equal its terminal Bus nominal voltage.")
        if isinstance(equipment, Grid):
            if equipment.grounded is not True:
                raise ValueError(f"Grid source {equipment_id!r} is not explicitly grounded; zero-sequence source return is unavailable.")
            z1_pu, z2_pu, z0_pu = equipment.z1_pu, equipment.z2_pu, equipment.z0_pu
            voltage_pu, angle_deg = equipment.voltage_pu, equipment.angle_deg
            if any(value is None for value in (z1_pu, z2_pu, z0_pu)):
                raise ValueError(f"Grid source {equipment_id!r} requires explicit Z1, Z2 and Z0; short-circuit MVA alone is insufficient.")
            internal_voltage_pu = float(voltage_pu)
        elif isinstance(equipment, Generator):
            if equipment.neutral_grounded is not True:
                raise ValueError(f"Generator source {equipment_id!r} neutral is not explicitly grounded; zero-sequence source return is unavailable.")
            z1_pu, z2_pu, z0_pu = equipment.z1_subtransient_pu, equipment.z2_pu, equipment.z0_pu
            internal_voltage_pu = equipment.short_circuit_internal_voltage_pu
            angle_deg = equipment.short_circuit_internal_angle_deg
            if any(value is None for value in (z1_pu, z2_pu, z0_pu, internal_voltage_pu)):
                raise ValueError(f"Generator source {equipment_id!r} requires explicit subtransient Z1, Z2, Z0 and internal voltage.")
        else:
            # Static initial fault-source equivalent only: motor decay and
            # rotor-flux time constants are not inferred from locked-rotor Z.
            z1_pu, z2_pu, z0_pu = equipment.locked_rotor_z1_pu, equipment.z2_pu, equipment.z0_pu
            internal_voltage_pu = equipment.short_circuit_internal_voltage_pu
            angle_deg = equipment.short_circuit_internal_angle_deg
            if any(value is None for value in (z1_pu, z2_pu, z0_pu, internal_voltage_pu)):
                raise ValueError(f"Running Motor source {equipment_id!r} requires explicit locked-rotor Z1, Z2, Z0 and internal voltage.")
        z_base = (base_kv * 1000.0) ** 2 / (base_mva * 1.0e6)
        z1 = _finite_complex(z1_pu, f"{equipment_id}.Z1") * z_base
        z2 = _finite_complex(z2_pu, f"{equipment_id}.Z2") * z_base
        z0 = _finite_complex(z0_pu, f"{equipment_id}.Z0") * z_base
        zabc = _sequence_to_phase(z0, z1, z2)
        phase_nodes: dict[str, str] = {}
        for phase in ("A", "B", "C"):
            matches = [node for node in nodes if node.equipment_id == equipment_id and node.terminal_role == "terminal" and node.conductor_role == phase]
            if len(matches) != 1:
                raise ValueError(f"Source {equipment_id!r} requires exactly one terminal graph node for phase {phase}; found {len(matches)}.")
            phase_nodes[phase] = matches[0].node_id
        if any(node.equipment_id != equipment_id or node.terminal_role != "terminal" for node in nodes if node.node_id in phase_nodes.values()):
            raise ValueError(f"Source {equipment_id!r} graph nodes do not match its canonical terminal.")
        neutral_node_id = None
        if isinstance(equipment, (Grid, Generator, Motor)):
            neutral_matches = [node for node in nodes if node.equipment_id == equipment_id and node.terminal_role == "terminal" and node.conductor_role == "N"]
            if len(neutral_matches) != 1:
                raise ValueError(f"Grounded source {equipment_id!r} requires exactly one explicit N equipment-terminal graph node.")
            neutral_node_id = neutral_matches[0].node_id
            grounding_edges = [edge for edge in graph.connections if edge.in_service and edge.kind is PhaseDomainConnectionKind.GROUND_ELECTRODE and edge.source_reference == equipment_id and neutral_node_id in {edge.from_node_id, edge.to_node_id}]
            if len(grounding_edges) != 1:
                raise ValueError(f"Source {equipment_id!r} requires exactly one source-referenced neutral GROUND_ELECTRODE connection.")
            grounding_edge = grounding_edges[0]
            if isinstance(equipment, Motor):
                # The Motor model has no independent neutral-grounding field;
                # the exact physical graph edge is the grounding authority.
                zn = grounding_edge.impedance_ohm
            else:
                zn = equipment.neutral_grounding_impedance_ohm
                if zn is None:
                    raise ValueError(f"Grounded source {equipment_id!r} requires explicit neutral grounding impedance.")
                zn = complex(zn)
                if not math.isclose(grounding_edge.impedance_ohm.real, zn.real, rel_tol=1e-9, abs_tol=1e-12) or not math.isclose(grounding_edge.impedance_ohm.imag, zn.imag, rel_tol=1e-9, abs_tol=1e-12):
                    raise ValueError(f"Source {equipment_id!r} neutral grounding impedance must match its physical GROUND_ELECTRODE connection.")
            if not math.isfinite(zn.real) or not math.isfinite(zn.imag) or zn.real < 0.0 or zn == 0j:
                raise ValueError(f"Source {equipment_id!r} neutral grounding impedance must be finite and non-zero; ideal grounding current is not individually resolvable.")
            earth_node_id = grounding_edge.to_node_id if grounding_edge.from_node_id == neutral_node_id else grounding_edge.from_node_id
            if graph.node(earth_node_id).kind is not PhaseDomainNodeKind.EARTH_NODE or not graph.earth_reachable(earth_node_id):
                raise ValueError(f"Source {equipment_id!r} requires a local EARTH_NODE with an explicit path to EARTH_REFERENCE.")
        if internal_voltage_pu is None or not math.isfinite(float(internal_voltage_pu)) or float(internal_voltage_pu) <= 0.0:
            raise ValueError(f"Source {equipment_id!r} internal voltage magnitude must be finite and positive.")
        angle = math.radians(float(angle_deg))
        phase_voltage_base = base_kv * 1000.0 / math.sqrt(3.0)
        phase_angles = (0.0, -2.0 * math.pi / 3.0, 2.0 * math.pi / 3.0)
        voltages = tuple(
            phase_voltage_base * float(internal_voltage_pu) * cmath.exp(1j * (angle + offset))
            for offset in phase_angles
        )
        if isinstance(equipment, (Grid, Generator, Motor)):
            sources.append(PhaseDomainGroundedMultiConductorSource(source_id=equipment_id, phase_node_ids=tuple(phase_nodes[phase] for phase in ("A", "B", "C")), neutral_node_id=neutral_node_id, internal_phase_voltage_v=voltages, phase_impedance_matrix_ohm=zabc))
        else:
            sources.append(PhaseDomainMultiConductorSource(source_id=equipment_id, node_ids=tuple(phase_nodes[phase] for phase in ("A", "B", "C")), internal_voltage_v=voltages, impedance_matrix_ohm=zabc))
    if not sources:
        raise ValueError("No supported in-service Grid/Generator or running Motor source with complete explicit phase-domain construction data was found.")
    return tuple(sources)


__all__ = ["prepare_phase_domain_source_equivalents", "require_supported_inverter_source_inventory"]
