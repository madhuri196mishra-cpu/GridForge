from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.connectivity import SimpleWireConnection
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
    build_phase_domain_conductor_network_from_sld,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference
from core.network.topology_snapshot import TopologySnapshot


def _snapshot() -> TopologySnapshot:
    return TopologySnapshot(
        project_id="PROJECT-1",
        activation_generation=1,
        topology_revision=4,
        bus_ids=("BUS-1",),
        bus_adjacency={"BUS-1": ()},
        equipment_bus_attachments=(),
        conductive_edges=(),
        islands=(("BUS-1",),),
    )


def _terminal_node(equipment_id: str, role: str = "A") -> PhaseDomainConductorNode:
    endpoint = EndpointReference.terminal(
        equipment_type=EquipmentType.GENERATOR,
        equipment_id=equipment_id,
        terminal_role="terminal",
    )
    return PhaseDomainConductorNode(
        node_id=f"terminal:{equipment_id}:{role}",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        conductor_role=role,
        conductor_id=f"conductor:{equipment_id}:{role}",
        equipment_id=equipment_id,
        terminal_role="terminal",
        topology_reference=TopologyEndpointReference.from_terminal(endpoint),
    )


def _bus_node() -> PhaseDomainConductorNode:
    endpoint = EndpointReference.bus("BUS-1", "attachment-0")
    return PhaseDomainConductorNode(
        node_id="bus:BUS-1:attachment-0:A",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="bus-conductor:BUS-1:attachment-0:A",
        bus_id="BUS-1",
        topology_reference=TopologyEndpointReference.from_bus(endpoint),
    )


def _build(monkeypatch, connections, nodes):
    from core.network import phase_domain_conductor_network as graph_module
    from core.network import physical_conductor_topology

    snapshot = _snapshot()
    monkeypatch.setattr(
        graph_module,
        "_require_current_topology_snapshot",
        lambda _network, supplied, consumer: supplied,
    )
    monkeypatch.setattr(
        physical_conductor_topology,
        "build_physical_conductor_topology_snapshot",
        lambda _network, _snapshot: SimpleNamespace(branches=()),
    )
    network = SimpleNamespace(
        get_by_identity=lambda _identity: None,
        connectivity=SimpleNamespace(connections=tuple(connections)),
    )
    return build_phase_domain_conductor_network_from_sld(
        network,
        snapshot,
        additional_nodes=tuple(nodes),
    )


def test_simple_wire_projects_explicit_bus_to_terminal_conductor_segment(monkeypatch):
    bus = _bus_node()
    terminal = _terminal_node("GEN-1")
    wire = SimpleWireConnection(
        "WIRE-1",
        bus.topology_reference,
        terminal.topology_reference,
    )

    graph = _build(monkeypatch, (wire,), (bus, terminal))

    segment = next(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.INTERMEDIATE_CONDUCTOR
    )
    assert segment.conductor_role == "A"
    assert segment.source_reference == "SIMPLE-WIRE:WIRE-1"
    incident = graph.connections_for_node(segment.node_id)
    assert len(incident) == 2
    assert {edge.kind.value for edge in incident} == {"CONTINUITY"}
    assert {bus.node_id, terminal.node_id}.issubset(
        {edge.from_node_id for edge in incident} | {edge.to_node_id for edge in incident}
    )


def test_junction_fanout_projects_one_role_specific_junction_node(monkeypatch):
    first = _terminal_node("GEN-1")
    second = _terminal_node("GEN-2")
    third = _terminal_node("GEN-3")
    junction = TopologyEndpointReference.from_junction("J-1")
    wires = (
        SimpleWireConnection("WIRE-A", first.topology_reference, junction),
        SimpleWireConnection("WIRE-B", second.topology_reference, junction),
        SimpleWireConnection("WIRE-C", third.topology_reference, junction),
    )

    graph = _build(monkeypatch, wires, (first, second, third))

    junction_node = next(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.JUNCTION_CONDUCTOR
    )
    assert junction_node.source_reference == "JUNCTION:J-1"
    assert junction_node.conductor_role == "A"
    assert len(graph.connections_for_node(junction_node.node_id)) == 3


def test_simple_wire_component_rejects_mixed_physical_conductor_roles(monkeypatch):
    phase_a = _terminal_node("GEN-A", "A")
    phase_b = _terminal_node("GEN-B", "B")
    wire = SimpleWireConnection(
        "WIRE-MISMATCH",
        phase_a.topology_reference,
        phase_b.topology_reference,
    )

    with pytest.raises(ValueError, match="one consistent, explicitly declared"):
        _build(monkeypatch, (wire,), (phase_a, phase_b))


def test_simple_wire_component_rejects_ambiguous_terminal_conductor_identity(monkeypatch):
    phase_a = _terminal_node("GEN-1", "A")
    phase_b = _terminal_node("GEN-1", "B")
    junction = TopologyEndpointReference.from_junction("J-AMBIGUOUS")
    wire = SimpleWireConnection("WIRE-AMBIGUOUS", phase_a.topology_reference, junction)

    with pytest.raises(ValueError, match="exactly one explicit physical conductor node"):
        _build(monkeypatch, (wire,), (phase_a, phase_b))
