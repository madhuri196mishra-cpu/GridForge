from __future__ import annotations

from types import SimpleNamespace

from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.connectivity import SimpleWireConnection
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
    build_phase_domain_conductor_network_from_sld,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference
from core.network.topology_snapshot import (
    EquipmentBusAttachment,
    InstrumentPrimaryPath,
    TopologySnapshot,
)


def _sort_endpoint(reference):
    if reference.is_bus:
        endpoint = reference.bus_reference
        return (reference.kind.value, "", endpoint.object_id, endpoint.attachment_id or "")
    endpoint = reference.terminal_reference
    return (
        reference.kind.value,
        endpoint.equipment_type.value,
        endpoint.object_id,
        endpoint.terminal_role,
    )


def _terminal(equipment_id, role):
    return TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.CURRENTTRANSFORMER,
            equipment_id=equipment_id,
            terminal_role=role,
        )
    )


def _bus(bus_id):
    return TopologyEndpointReference.from_bus(
        EndpointReference.bus(bus_id, "attachment-0")
    )


def _bus_node(bus_id):
    reference = _bus(bus_id)
    return PhaseDomainConductorNode(
        node_id=f"BUS:{bus_id}:A",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id=f"{bus_id}:attachment-0:A",
        bus_id=bus_id,
        topology_reference=reference,
    )


def _path(equipment_id, first_component, second_component, first_bus, second_bus):
    return InstrumentPrimaryPath(
        equipment_id=equipment_id,
        equipment_type="ct",
        first_terminal_role="P1",
        second_terminal_role="P2",
        first_bus_id=first_bus,
        second_bus_id=second_bus,
        first_bus_attachment_id="attachment-0" if first_bus else None,
        second_bus_attachment_id="attachment-0" if second_bus else None,
        in_service=True,
        first_attachment_component=tuple(sorted(first_component, key=_sort_endpoint)),
        second_attachment_component=tuple(sorted(second_component, key=_sort_endpoint)),
    )


def _snapshot(paths, attachments):
    return TopologySnapshot(
        project_id="PROJECT-CT",
        activation_generation=1,
        topology_revision=8,
        bus_ids=("BUS-A", "BUS-B"),
        bus_adjacency={"BUS-A": (), "BUS-B": ()},
        equipment_bus_attachments=tuple(attachments),
        conductive_edges=(),
        islands=(("BUS-A",), ("BUS-B",)),
        instrument_primary_paths=tuple(sorted(paths, key=lambda item: item.identity)),
    )


def _build(monkeypatch, snapshot, cts, wires):
    from core.network import phase_domain_conductor_network as graph_module
    from core.network import physical_conductor_topology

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
    devices = {item.id: item for item in cts}
    network = SimpleNamespace(
        get_by_identity=lambda identity: devices[identity],
        current_transformers=tuple(cts),
        potential_transformers=(),
        capacitive_voltage_transformers=(),
        connectivity=SimpleNamespace(connections=tuple(wires)),
    )
    return build_phase_domain_conductor_network_from_sld(
        network,
        snapshot,
        additional_nodes=(_bus_node("BUS-A"), _bus_node("BUS-B")),
    )


def test_phase_domain_graph_projects_in_service_ct_primary_path(monkeypatch):
    p1, p2 = _terminal("CT-1", "P1"), _terminal("CT-1", "P2")
    bus_a, bus_b = _bus("BUS-A"), _bus("BUS-B")
    path = _path(
        "CT-1",
        (bus_a, p1),
        (p2, bus_b),
        "BUS-A",
        "BUS-B",
    )
    attachments = (
        EquipmentBusAttachment("CT-1", "ct", "P1", "BUS-A", "attachment-0"),
        EquipmentBusAttachment("CT-1", "ct", "P2", "BUS-B", "attachment-0"),
    )
    snapshot = _snapshot((path,), attachments)
    ct = SimpleNamespace(id="CT-1", in_service=True)
    wires = (
        SimpleWireConnection("WIRE-CT-1-P1", bus_a, p1),
        SimpleWireConnection("WIRE-CT-1-P2", p2, bus_b),
    )

    graph = _build(monkeypatch, snapshot, (ct,), wires)

    terminals = tuple(
        node for node in graph.nodes
        if node.equipment_id == "CT-1"
        and node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    assert {node.terminal_role for node in terminals} == {"P1", "P2"}
    assert {node.conductor_role for node in terminals} == {"A"}
    ct_segments = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.INTERMEDIATE_CONDUCTOR
        and node.source_reference == "CT-PRIMARY:CT-1"
    )
    assert len(ct_segments) == 1
    assert len(graph.connections_for_node(ct_segments[0].node_id)) == 2


def test_phase_domain_graph_propagates_conductor_role_through_stacked_ct_chain(monkeypatch):
    ct1_p1, ct1_p2 = _terminal("CT-1", "P1"), _terminal("CT-1", "P2")
    ct2_p1, ct2_p2 = _terminal("CT-2", "P1"), _terminal("CT-2", "P2")
    bus_a, bus_b = _bus("BUS-A"), _bus("BUS-B")
    path1 = _path(
        "CT-1",
        (bus_a, ct1_p1),
        (ct1_p2, ct2_p1),
        "BUS-A",
        None,
    )
    path2 = _path(
        "CT-2",
        (ct1_p2, ct2_p1),
        (ct2_p2, bus_b),
        None,
        "BUS-B",
    )
    attachments = (
        EquipmentBusAttachment("CT-1", "ct", "P1", "BUS-A", "attachment-0"),
        EquipmentBusAttachment("CT-2", "ct", "P2", "BUS-B", "attachment-0"),
    )
    snapshot = _snapshot((path1, path2), attachments)
    cts = (
        SimpleNamespace(id="CT-1", in_service=True),
        SimpleNamespace(id="CT-2", in_service=True),
    )
    wires = (
        SimpleWireConnection("WIRE-A-CT1", bus_a, ct1_p1),
        SimpleWireConnection("WIRE-CT1-CT2", ct1_p2, ct2_p1),
        SimpleWireConnection("WIRE-CT2-B", ct2_p2, bus_b),
    )

    graph = _build(monkeypatch, snapshot, cts, wires)

    ct_nodes = tuple(
        node for node in graph.nodes
        if node.equipment_id in {"CT-1", "CT-2"}
        and node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    assert len(ct_nodes) == 4
    assert {node.conductor_role for node in ct_nodes} == {"A"}
    ct_segments = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.INTERMEDIATE_CONDUCTOR
        and node.source_reference in {"CT-PRIMARY:CT-1", "CT-PRIMARY:CT-2"}
    )
    assert len(ct_segments) == 2
    assert all(len(graph.connections_for_node(node.node_id)) == 2 for node in ct_segments)


def test_phase_domain_graph_preserves_three_ct_series_ordered_incidence(monkeypatch):
    ct1_p1, ct1_p2 = _terminal("CT-1", "P1"), _terminal("CT-1", "P2")
    ct2_p1, ct2_p2 = _terminal("CT-2", "P1"), _terminal("CT-2", "P2")
    ct3_p1, ct3_p2 = _terminal("CT-3", "P1"), _terminal("CT-3", "P2")
    bus_a, bus_b = _bus("BUS-A"), _bus("BUS-B")
    paths = (
        _path("CT-1", (bus_a, ct1_p1), (ct1_p2, ct2_p1), "BUS-A", None),
        _path("CT-2", (ct1_p2, ct2_p1), (ct2_p2, ct3_p1), None, None),
        _path("CT-3", (ct2_p2, ct3_p1), (ct3_p2, bus_b), None, "BUS-B"),
    )
    attachments = (
        EquipmentBusAttachment("CT-1", "ct", "P1", "BUS-A", "attachment-0"),
        EquipmentBusAttachment("CT-3", "ct", "P2", "BUS-B", "attachment-0"),
    )
    snapshot = _snapshot(paths, attachments)
    cts = tuple(SimpleNamespace(id=f"CT-{index}", in_service=True) for index in (1, 2, 3))
    wires = (
        SimpleWireConnection("WIRE-A-CT1", bus_a, ct1_p1),
        SimpleWireConnection("WIRE-CT1-CT2", ct1_p2, ct2_p1),
        SimpleWireConnection("WIRE-CT2-CT3", ct2_p2, ct3_p1),
        SimpleWireConnection("WIRE-CT3-B", ct3_p2, bus_b),
    )

    graph = _build(monkeypatch, snapshot, cts, wires)

    terminal_nodes = tuple(
        node for node in graph.nodes
        if node.equipment_id in {"CT-1", "CT-2", "CT-3"}
        and node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    assert len(terminal_nodes) == 6
    assert {node.conductor_role for node in terminal_nodes} == {"A"}
    segments = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.INTERMEDIATE_CONDUCTOR
        and node.source_reference in {"CT-PRIMARY:CT-1", "CT-PRIMARY:CT-2", "CT-PRIMARY:CT-3"}
    )
    assert len(segments) == 3
    assert all(len(graph.connections_for_node(node.node_id)) == 2 for node in segments)
