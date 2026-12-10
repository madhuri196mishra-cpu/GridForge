from __future__ import annotations

from core.model import Bus
from core.model.endpoint_reference import EndpointReference
from core.network import Network
from core.network.phase_domain_conductor_network import (
    PhaseDomainConnection,
    PhaseDomainConnectionKind,
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference
from core.persistence.network_serializer import (
    NetworkSerializationError,
    deserialize_network,
    serialize_network,
)


def _network_with_phase_domain_graph() -> tuple[Network, PhaseDomainConductorNode, PhaseDomainConductorNode, PhaseDomainConductorNode, PhaseDomainConnection]:
    network = Network()
    network.add_bus(Bus("BUS-1", name="11 kV Bus", nominal_voltage_kv=11.0))

    bus_node = PhaseDomainConductorNode(
        node_id="node-bus-phase-a",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="bus-1-phase-a",
        bus_id="BUS-1",
        source_reference="bus-schedule:BUS-1:phase-A",
        topology_reference=TopologyEndpointReference.from_bus(
            EndpointReference.bus("BUS-1", "attachment-3")
        ),
    )
    earth_node = PhaseDomainConductorNode(
        node_id="node-earth-local",
        kind=PhaseDomainNodeKind.EARTH_NODE,
        conductor_role="EARTH",
        source_reference="earthing-design:local-electrode-01",
    )
    earth_reference = PhaseDomainConductorNode(
        node_id="node-earth-reference",
        kind=PhaseDomainNodeKind.EARTH_REFERENCE,
        conductor_role="EARTH",
        source_reference="earthing-design:earth-grid-reference-01",
    )
    connection = PhaseDomainConnection(
        connection_id="segment-earth-return-01",
        kind=PhaseDomainConnectionKind.EARTH_RETURN,
        from_node_id=earth_node.node_id,
        to_node_id=earth_reference.node_id,
        impedance_ohm=0.012 + 0.034j,
        in_service=True,
        source_reference="earthing-design:earth-return-path-01",
    )
    network.add_phase_domain_node(bus_node)
    network.add_phase_domain_node(earth_node)
    network.add_phase_domain_node(earth_reference)
    network.add_phase_domain_connection(connection)
    return network, bus_node, earth_node, earth_reference, connection


def test_phase_domain_nodes_and_segments_round_trip_with_canonical_provenance():
    network, bus_node, earth_node, earth_reference, connection = _network_with_phase_domain_graph()

    restored = deserialize_network(serialize_network(network))

    assert restored.phase_domain_nodes == (bus_node, earth_node, earth_reference)
    assert restored.phase_domain_connections == (connection,)
    restored_bus_node = next(
        node for node in restored.phase_domain_nodes
        if node.node_id == bus_node.node_id
    )
    assert restored_bus_node.topology_reference == bus_node.topology_reference
    assert restored_bus_node.topology_reference.bus_reference.attachment_id == "attachment-3"
    assert restored_bus_node.source_reference == "bus-schedule:BUS-1:phase-A"
    assert restored.phase_domain_connections[0].source_reference == connection.source_reference
    assert restored.phase_domain_connections[0].impedance_ohm == connection.impedance_ohm


def test_phase_domain_persistence_rejects_noncanonical_bus_attachment_identity():
    network, *_ = _network_with_phase_domain_graph()
    payload = serialize_network(network)
    payload["connectivity"]["phase_domain_nodes"][0]["topology_reference"]["endpoint"]["attachment_id"] = "attachment-03"

    try:
        deserialize_network(payload)
    except NetworkSerializationError as exc:
        assert "phase-domain conductor node" in str(exc).lower()
    else:
        raise AssertionError("Noncanonical Bus attachment identity must not be restored.")
