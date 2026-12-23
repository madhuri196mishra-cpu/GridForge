from __future__ import annotations

import pytest

from core.analysis.phase_domain_network_preparation import assemble_phase_domain_admittance
from core.analysis.physical_conductor_preparation import PhysicalConductorImpedanceSnapshot
from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainConductorNode,
    PhaseDomainConnection,
    PhaseDomainConnectionKind,
    PhaseDomainNodeKind,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference


@pytest.mark.parametrize(
    "equipment_type,terminal_role,source_reference",
    (
        (EquipmentType.CURRENTTRANSFORMER, "P1", "CT-PRIMARY:CT-1:P1"),
        (EquipmentType.PT, "primary_a", "PT-SHUNT:PT-1:primary_a"),
        (EquipmentType.CVT, "H1", "CVT-SHUNT:CVT-1:H1"),
    ),
)
def test_phase_domain_solver_rejects_topology_only_instrument_primary_nodes(
    equipment_type, terminal_role, source_reference
):
    bus_reference = TopologyEndpointReference.from_bus(
        EndpointReference.bus("BUS-1", "attachment-0")
    )
    terminal_reference = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=equipment_type,
            equipment_id=source_reference.split(":")[1],
            terminal_role=terminal_role,
        )
    )
    bus_node = PhaseDomainConductorNode(
        node_id="BUS-1:A",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="BUS-1:attachment-0:A",
        bus_id="BUS-1",
        topology_reference=bus_reference,
    )
    instrument_node = PhaseDomainConductorNode(
        node_id="INSTRUMENT-TERMINAL",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        conductor_role="A",
        conductor_id="INSTRUMENT-CONDUCTOR",
        equipment_id=source_reference.split(":")[1],
        terminal_role=terminal_role,
        source_reference=source_reference,
        topology_reference=terminal_reference,
    )
    segment_node = PhaseDomainConductorNode(
        node_id="WIRE-SEGMENT",
        kind=PhaseDomainNodeKind.INTERMEDIATE_CONDUCTOR,
        conductor_role="A",
        conductor_id="WIRE-CONDUCTOR",
        source_reference="SIMPLE-WIRE:WIRE-1",
    )
    connections = (
        PhaseDomainConnection(
            connection_id="WIRE-ENDPOINT-A",
            kind=PhaseDomainConnectionKind.CONTINUITY,
            from_node_id=bus_node.node_id,
            to_node_id=segment_node.node_id,
            impedance_ohm=0j,
        ),
        PhaseDomainConnection(
            connection_id="WIRE-ENDPOINT-B",
            kind=PhaseDomainConnectionKind.CONTINUITY,
            from_node_id=segment_node.node_id,
            to_node_id=instrument_node.node_id,
            impedance_ohm=0j,
        ),
    )
    graph = PhaseDomainConductorNetwork(
        project_id="PROJECT-1",
        activation_generation=1,
        topology_revision=1,
        nodes=(bus_node, instrument_node, segment_node),
        connections=connections,
    )
    impedances = PhysicalConductorImpedanceSnapshot(
        project_id="PROJECT-1",
        activation_generation=1,
        topology_revision=1,
        branches=(),
    )

    with pytest.raises(ValueError, match="explicit commissioned phase-domain electrical equivalents"):
        assemble_phase_domain_admittance(graph, impedances)
