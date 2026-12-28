"""Regression coverage for shared Bus attachment connectivity lifecycle."""

import pytest

from core.model import Breaker, Bus, EndpointReference
from core.model.endpoint_reference import EquipmentType
from core.network import (
    ConnectivityError,
    Network,
    SimpleWireConnection,
    TopologyEndpointReference,
)


def _network_with_buses():
    network = Network()
    for bus_id in ("BUS-A", "BUS-B", "BUS-C"):
        network.add_bus(Bus(bus_id, nominal_voltage_kv=11.0))
    return network


def _bus_endpoint(bus_id, attachment="attachment-0"):
    return TopologyEndpointReference.from_bus(
        EndpointReference.bus(bus_id, attachment)
    )


def _wire(connection_id, bus_a, bus_b):
    return SimpleWireConnection(
        connection_id,
        _bus_endpoint(*bus_a),
        _bus_endpoint(*bus_b),
    )


def test_one_bus_attachment_can_serve_multiple_independent_bus_connections():
    network = _network_with_buses()
    shared = _bus_endpoint("BUS-A", "attachment-0")
    first = _wire("WIRE-A-B", ("BUS-A", "attachment-0"), ("BUS-B", "attachment-0"))
    second = _wire("WIRE-A-C", ("BUS-A", "attachment-0"), ("BUS-C", "attachment-0"))

    network.add_simple_wire_connection(first)
    network.add_simple_wire_connection(second)

    incident = network.connectivity.connections_for_endpoint(shared)
    assert {item.connection_id for item in incident} == {"WIRE-A-B", "WIRE-A-C"}
    assert network.connectivity.contains("WIRE-A-B")
    assert network.connectivity.contains("WIRE-A-C")
    network.connectivity.validate(network)

    graph = network.rebuild_topology()
    assert {bus.id for bus in graph[network.get_by_identity("BUS-A")]} == {"BUS-B", "BUS-C"}


def test_duplicate_bus_connection_is_rejected_without_disturbing_existing_incidence():
    network = _network_with_buses()
    first = _wire("WIRE-A-B", ("BUS-A", "attachment-0"), ("BUS-B", "attachment-0"))
    reverse_duplicate = _wire("WIRE-B-A", ("BUS-B", "attachment-0"), ("BUS-A", "attachment-0"))
    network.add_simple_wire_connection(first)

    with pytest.raises(ConnectivityError, match="Duplicate Simple Wire relationship"):
        network.add_simple_wire_connection(reverse_duplicate)

    assert tuple(item.connection_id for item in network.connectivity.connections) == ("WIRE-A-B",)
    network.connectivity.validate(network)


def test_removing_one_bus_connection_preserves_other_shared_attachment_connections():
    network = _network_with_buses()
    shared = _bus_endpoint("BUS-A", "attachment-0")
    network.add_simple_wire_connection(
        _wire("WIRE-A-B", ("BUS-A", "attachment-0"), ("BUS-B", "attachment-0"))
    )
    network.add_simple_wire_connection(
        _wire("WIRE-A-C", ("BUS-A", "attachment-0"), ("BUS-C", "attachment-0"))
    )

    removed = network.remove_simple_wire_connection("WIRE-A-B")

    assert removed.connection_id == "WIRE-A-B"
    remaining = network.connectivity.connections_for_endpoint(shared)
    assert tuple(item.connection_id for item in remaining) == ("WIRE-A-C",)
    assert network.connectivity.contains("WIRE-A-C")
    network.connectivity.validate(network)

    graph = network.rebuild_topology()
    assert {bus.id for bus in graph[network.get_by_identity("BUS-A")]} == {"BUS-C"}


def test_shared_bus_attachment_connections_survive_network_save_reopen():
    from core.persistence.network_serializer import deserialize_network, serialize_network

    network = _network_with_buses()
    network.add_simple_wire_connection(
        _wire("WIRE-A-B", ("BUS-A", "attachment-0"), ("BUS-B", "attachment-0"))
    )
    network.add_simple_wire_connection(
        _wire("WIRE-A-C", ("BUS-A", "attachment-0"), ("BUS-C", "attachment-0"))
    )

    reopened = deserialize_network(serialize_network(network))
    shared = _bus_endpoint("BUS-A", "attachment-0")

    assert {
        item.connection_id
        for item in reopened.connectivity.connections_for_endpoint(shared)
    } == {"WIRE-A-B", "WIRE-A-C"}
    reopened.connectivity.validate(reopened)
    graph = reopened.rebuild_topology()
    assert {bus.id for bus in graph[reopened.get_by_identity("BUS-A")]} == {
        "BUS-B",
        "BUS-C",
    }


@pytest.mark.parametrize(("closed", "connected"), [(True, True), (False, False)])
def test_bus_breaker_bus_simple_wires_build_expected_switching_topology(closed, connected):
    network = _network_with_buses()
    breaker = Breaker("CB-001", closed=closed)
    network.add_breaker(breaker)

    from_terminal = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.BREAKER,
            equipment_id="CB-001",
            terminal_role="from",
        )
    )
    to_terminal = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.BREAKER,
            equipment_id="CB-001",
            terminal_role="to",
        )
    )
    network.add_simple_wire_connection(
        SimpleWireConnection(
            "WIRE-BUS-A-CB",
            _bus_endpoint("BUS-A", "attachment-0"),
            from_terminal,
        )
    )
    network.add_simple_wire_connection(
        SimpleWireConnection(
            "WIRE-CB-BUS-B",
            to_terminal,
            _bus_endpoint("BUS-B", "attachment-0"),
        )
    )

    graph = network.rebuild_topology()
    bus_a = network.get_by_identity("BUS-A")
    bus_b = network.get_by_identity("BUS-B")
    assert (bus_b in graph[bus_a]) is connected
    assert (bus_a in graph[bus_b]) is connected
    # Simple Wire is a separate connectivity aggregate; it does not mutate
    # the Breaker's direct physical Terminal.endpoint field.
    assert len(network.connectivity.connections_for_endpoint(from_terminal)) == 1
    assert len(network.connectivity.connections_for_endpoint(to_terminal)) == 1
    network.connectivity.validate(network)
