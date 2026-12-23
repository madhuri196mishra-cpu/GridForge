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
from core.network.topology_snapshot import (
    EquipmentBusAttachment,
    InstrumentPrimaryPath,
    TopologySnapshot,
)


@pytest.mark.parametrize(
    "equipment_type,enum_type,roles",
    (
        ("pt", EquipmentType.PT, ("primary_a", "primary_b")),
        ("cvt", EquipmentType.CVT, ("H1", "H2")),
    ),
)
def test_pt_cvt_shunt_primary_projects_two_distinct_non_galvanic_terminals(
    monkeypatch, equipment_type, enum_type, roles
):
    from core.network import phase_domain_conductor_network as graph_module
    from core.network import physical_conductor_topology

    def bus_reference(bus_id):
        return TopologyEndpointReference.from_bus(
            EndpointReference.bus(bus_id, "attachment-0")
        )

    def terminal_reference(role):
        return TopologyEndpointReference.from_terminal(
            EndpointReference.terminal(
                equipment_type=enum_type,
                equipment_id="VT-1",
                terminal_role=role,
            )
        )

    bus_a, bus_b = bus_reference("BUS-A"), bus_reference("BUS-B")
    terminal_a, terminal_b = (terminal_reference(role) for role in roles)

    def endpoint_sort(reference):
        if reference.is_bus:
            item = reference.bus_reference
            return (reference.kind.value, "", item.object_id, item.attachment_id or "")
        item = reference.terminal_reference
        return (reference.kind.value, item.equipment_type.value, item.object_id, item.terminal_role)

    path = InstrumentPrimaryPath(
        equipment_id="VT-1",
        equipment_type=equipment_type,
        first_terminal_role=roles[0],
        second_terminal_role=roles[1],
        first_bus_id="BUS-A",
        second_bus_id="BUS-B",
        first_bus_attachment_id="attachment-0",
        second_bus_attachment_id="attachment-0",
        in_service=True,
        first_attachment_component=tuple(sorted((bus_a, terminal_a), key=endpoint_sort)),
        second_attachment_component=tuple(sorted((bus_b, terminal_b), key=endpoint_sort)),
    )
    snapshot = TopologySnapshot(
        project_id="PROJECT-VT",
        activation_generation=1,
        topology_revision=9,
        bus_ids=("BUS-A", "BUS-B"),
        bus_adjacency={"BUS-A": (), "BUS-B": ()},
        equipment_bus_attachments=(
            EquipmentBusAttachment("VT-1", equipment_type, roles[0], "BUS-A", "attachment-0"),
            EquipmentBusAttachment("VT-1", equipment_type, roles[1], "BUS-B", "attachment-0"),
        ),
        conductive_edges=(),
        islands=(("BUS-A",), ("BUS-B",)),
        instrument_primary_paths=(path,),
    )
    instrument = SimpleNamespace(id="VT-1", in_service=True)
    collection = (
        {"potential_transformers": (instrument,)}
        if equipment_type == "pt"
        else {"capacitive_voltage_transformers": (instrument,)}
    )
    network = SimpleNamespace(
        get_by_identity=lambda identity: instrument if identity == "VT-1" else None,
        current_transformers=(),
        potential_transformers=collection.get("potential_transformers", ()),
        capacitive_voltage_transformers=collection.get("capacitive_voltage_transformers", ()),
        connectivity=SimpleNamespace(connections=(
            SimpleWireConnection(f"WIRE-{equipment_type}-A", bus_a, terminal_a),
            SimpleWireConnection(f"WIRE-{equipment_type}-B", terminal_b, bus_b),
        )),
    )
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
    bus_nodes = tuple(
        PhaseDomainConductorNode(
            node_id=f"BUS:{bus_id}:A",
            kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
            conductor_role=role,
            conductor_id=f"{bus_id}:attachment-0:{role}",
            bus_id=bus_id,
            topology_reference=bus_reference(bus_id),
        )
        for bus_id, role in (("BUS-A", "A"), ("BUS-B", "B"))
    )

    graph = build_phase_domain_conductor_network_from_sld(
        network,
        snapshot,
        additional_nodes=bus_nodes,
    )

    terminal_nodes = tuple(
        node for node in graph.nodes
        if node.equipment_id == "VT-1"
        and node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    assert {node.terminal_role for node in terminal_nodes} == set(roles)
    assert {node.conductor_role for node in terminal_nodes} == {"A", "B"}
    assert all(
        node.source_reference.startswith(f"{equipment_type.upper()}-SHUNT:VT-1:")
        for node in terminal_nodes
    )
    assert not any(
        {edge.from_node_id, edge.to_node_id}
        == {terminal_nodes[0].node_id, terminal_nodes[1].node_id}
        for edge in graph.connections
    )
