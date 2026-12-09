from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainNodeKind,
    build_phase_domain_conductor_network,
    build_phase_domain_conductor_network_from_sld,
    build_single_terminal_equipment_conductor_nodes,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference
from core.network.topology_snapshot import (
    EquipmentBusAttachment,
    TopologySnapshot,
)


class FakeNetwork:
    def __init__(self, *devices):
        self._devices = {device.id: device for device in devices}

    def get_by_identity(self, identity):
        return self._devices[identity]


def _device(equipment_type="GENERATOR", equipment_id="G-1", *, in_service=True):
    device = SimpleNamespace(id=equipment_id, TYPE=equipment_type, in_service=in_service)
    terminal = SimpleNamespace(owner=device, role="terminal")
    device.terminal = terminal
    device.terminals = (terminal,)
    return device


def _snapshot(*attachments):
    return TopologySnapshot(
        project_id="PROJECT-1",
        activation_generation=3,
        topology_revision=17,
        bus_ids=("BUS-1",),
        bus_adjacency={"BUS-1": ()},
        equipment_bus_attachments=tuple(sorted(
            attachments,
            key=lambda item: (
                item.equipment_id,
                item.equipment_type,
                item.terminal_role,
                item.bus_id,
            ),
        )),
        conductive_edges=(),
        islands=(("BUS-1",),),
    )


def _attachment(device, equipment_type="generator", bus="BUS-1"):
    return EquipmentBusAttachment(
        equipment_id=device.id,
        equipment_type=equipment_type,
        terminal_role="terminal",
        bus_id=bus,
        bus_attachment_id="attachment-0",
    )


def test_builds_exact_single_terminal_phase_nodes_for_generator_motor_and_load():
    generator = _device("GENERATOR", "G-1")
    motor = _device("MOTOR", "M-1")
    load = _device("LOAD", "L-1")
    network = FakeNetwork(generator, motor, load)
    snapshot = _snapshot(
        _attachment(generator, "generator"),
        _attachment(motor, "motor"),
        _attachment(load, "load"),
    )

    nodes, edges = build_single_terminal_equipment_conductor_nodes(
        network,
        snapshot,
        conductor_roles_by_equipment={
            ("generator", "G-1"): ("A", "B", "C"),
            ("motor", "M-1"): ("A", "B", "C"),
            ("load", "L-1"): ("A", "B", "C"),
        },
    )

    equipment_nodes = tuple(
        node for node in nodes if node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    assert len(equipment_nodes) == 9
    assert {node.equipment_id for node in equipment_nodes} == {"G-1", "M-1", "L-1"}
    assert {node.bus_id for node in equipment_nodes} == {"BUS-1"}
    assert {node.conductor_role for node in equipment_nodes} == {"A", "B", "C"}
    assert all(node.topology_reference.is_terminal for node in equipment_nodes)
    assert len(edges) == 12

    graph = build_phase_domain_conductor_network(
        project_id=snapshot.project_id,
        activation_generation=snapshot.activation_generation,
        topology_revision=snapshot.topology_revision,
        nodes=nodes,
        connections=edges,
    )
    assert isinstance(graph, PhaseDomainConductorNetwork)
    assert graph.topology_revision == 17


def test_single_terminal_builder_rejects_missing_or_ambiguous_bus_attachment():
    generator = _device()
    network = FakeNetwork(generator)

    with pytest.raises(ValueError, match="exactly one canonical"):
        build_single_terminal_equipment_conductor_nodes(
            network,
            _snapshot(),
            conductor_roles_by_equipment={("generator", "G-1"): ("A", "B", "C")},
        )

    with pytest.raises(ValueError, match="exactly one canonical"):
        build_single_terminal_equipment_conductor_nodes(
            network,
            _snapshot(EquipmentBusAttachment(
                equipment_id="G-1",
                equipment_type="generator",
                terminal_role="terminal",
                bus_id="BUS-1",
                bus_attachment_id=None,
            )),
            conductor_roles_by_equipment={("generator", "G-1"): ("A", "B", "C")},
        )


def test_single_terminal_builder_rejects_type_identity_and_role_mismatch():
    generator = _device("GENERATOR", "G-1")
    network = FakeNetwork(generator)
    snapshot = _snapshot(_attachment(generator, "generator"))

    with pytest.raises(ValueError, match="not mapped type"):
        build_single_terminal_equipment_conductor_nodes(
            network,
            snapshot,
            conductor_roles_by_equipment={("motor", "G-1"): ("A", "B", "C")},
        )

    with pytest.raises(ValueError, match="does not support equipment type"):
        build_single_terminal_equipment_conductor_nodes(
            network,
            snapshot,
            conductor_roles_by_equipment={("transformer", "G-1"): ("A", "B", "C")},
        )

    with pytest.raises(ValueError, match="supported physical conductor"):
        build_single_terminal_equipment_conductor_nodes(
            network,
            snapshot,
            conductor_roles_by_equipment={("generator", "G-1"): ("A", "X")},
        )


def test_single_terminal_builder_requires_one_owned_canonical_terminal():
    generator = _device()
    generator.terminals = (
        generator.terminal,
        SimpleNamespace(owner=generator, role="terminal"),
    )
    network = FakeNetwork(generator)
    snapshot = _snapshot(_attachment(generator, "generator"))

    with pytest.raises(ValueError, match="exactly one canonical Terminal"):
        build_single_terminal_equipment_conductor_nodes(
            network,
            snapshot,
            conductor_roles_by_equipment={("generator", "G-1"): ("A", "B", "C")},
        )


def test_out_of_service_single_terminal_equipment_does_not_publish_conductor_nodes():
    generator = _device(in_service=False)
    network = FakeNetwork(generator)
    snapshot = _snapshot(_attachment(generator, "generator"))

    nodes, edges = build_single_terminal_equipment_conductor_nodes(
        network,
        snapshot,
        conductor_roles_by_equipment={("generator", "G-1"): ("A", "B", "C")},
    )

    assert nodes == ()
    assert edges == ()


def test_terminal_nodes_retain_canonical_equipment_terminal_identity():
    generator = _device()
    network = FakeNetwork(generator)
    snapshot = _snapshot(_attachment(generator, "generator"))

    nodes, _ = build_single_terminal_equipment_conductor_nodes(
        network,
        snapshot,
        conductor_roles_by_equipment={("generator", "G-1"): ("A",)},
    )
    terminal_node = next(node for node in nodes if node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL)
    expected = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.GENERATOR,
            equipment_id="G-1",
            terminal_role="terminal",
        )
    )
    assert terminal_node.topology_reference == expected



def test_sld_phase_domain_builder_includes_explicit_single_terminal_equipment_nodes(monkeypatch):
    from core.network import physical_conductor_topology
    from core.network.phase_domain_conductor_network import (
        build_phase_domain_conductor_network_from_sld,
    )

    generator = _device("GENERATOR", "G-1")
    network = FakeNetwork(generator)
    snapshot = _snapshot(_attachment(generator, "generator"))
    monkeypatch.setattr(
        physical_conductor_topology,
        "build_physical_conductor_topology_snapshot",
        lambda *_args: SimpleNamespace(branches=()),
    )

    graph = build_phase_domain_conductor_network_from_sld(
        network,
        snapshot,
        single_terminal_conductor_roles_by_equipment={
            ("generator", "G-1"): ("A", "B", "C"),
        },
    )

    terminal_nodes = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
    )
    assert len(terminal_nodes) == 3
    assert {node.equipment_id for node in terminal_nodes} == {"G-1"}
    assert {node.bus_id for node in terminal_nodes} == {"BUS-1"}
