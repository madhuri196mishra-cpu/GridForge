from types import SimpleNamespace

import pytest

from core.model.endpoint_reference import EndpointReference
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
    build_phase_domain_conductor_network_from_sld,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference
from core.network.topology_snapshot import EquipmentBusAttachment, TopologySnapshot


def _topology_snapshot():
    return TopologySnapshot(
        project_id="PROJECT-1",
        activation_generation=1,
        topology_revision=3,
        bus_ids=("BUS-A", "BUS-B"),
        bus_adjacency={"BUS-A": ("BUS-B",), "BUS-B": ("BUS-A",)},
        equipment_bus_attachments=(
            EquipmentBusAttachment("LINE-1", "line", "FROM", "BUS-A", "attachment-0"),
            EquipmentBusAttachment("LINE-1", "line", "TO", "BUS-B", "attachment-0"),
        ),
        conductive_edges=(),
        islands=(("BUS-A", "BUS-B"),),
    )


def _physical_branch():
    return SimpleNamespace(
        equipment_id="LINE-1",
        equipment_type="line",
        in_service=True,
        from_bus_id="BUS-A",
        to_bus_id="BUS-B",
        conductor_system=SimpleNamespace(
            conductors=(SimpleNamespace(
                conductor_id="LINE-1:A",
                role=SimpleNamespace(value="A"),
            ),)
        ),
    )


def _explicit_bus_node():
    reference = TopologyEndpointReference.from_bus(
        EndpointReference.bus("BUS-A", "attachment-0")
    )
    return PhaseDomainConductorNode(
        node_id="EXPLICIT-BUS-A-ATTACHMENT-0-A",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="BUS-A:attachment-0:A",
        bus_id="BUS-A",
        topology_reference=reference,
    )


def test_phase_domain_branch_graph_reuses_explicit_bus_attachment_conductor_node(monkeypatch):
    from core.network import physical_conductor_topology

    monkeypatch.setattr(
        physical_conductor_topology,
        "build_physical_conductor_topology_snapshot",
        lambda _network, _snapshot: SimpleNamespace(branches=(_physical_branch(),)),
    )
    network = SimpleNamespace(get_by_identity=lambda _identity: None)
    explicit = _explicit_bus_node()

    graph = build_phase_domain_conductor_network_from_sld(
        network,
        _topology_snapshot(),
        additional_nodes=(explicit,),
    )

    matches = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.BUS_CONDUCTOR
        and node.topology_reference == explicit.topology_reference
        and node.conductor_role == "A"
    )
    assert len(matches) == 1
    assert matches[0].node_id == explicit.node_id
    assert any(
        explicit.node_id in {edge.from_node_id, edge.to_node_id}
        for edge in graph.connections
    )


def test_phase_domain_graph_rejects_duplicate_explicit_bus_attachment_role(monkeypatch):
    from core.network import physical_conductor_topology

    monkeypatch.setattr(
        physical_conductor_topology,
        "build_physical_conductor_topology_snapshot",
        lambda _network, _snapshot: SimpleNamespace(branches=()),
    )
    first = _explicit_bus_node()
    second = PhaseDomainConductorNode(
        node_id="DUPLICATE-BUS-A-ATTACHMENT-0-A",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="BUS-A:attachment-0:A:DUPLICATE",
        bus_id="BUS-A",
        topology_reference=first.topology_reference,
    )

    with pytest.raises(ValueError, match="Multiple explicit physical conductor nodes"):
        build_phase_domain_conductor_network_from_sld(
            SimpleNamespace(get_by_identity=lambda _identity: None),
            _topology_snapshot(),
            additional_nodes=(first, second),
        )
