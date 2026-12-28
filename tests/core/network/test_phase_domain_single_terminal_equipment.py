from __future__ import annotations

from types import SimpleNamespace

import pytest

from core.model.endpoint_reference import EndpointReference, EquipmentType
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainConnection,
    PhaseDomainConnectionKind,
    PhaseDomainConductorNode,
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



@pytest.mark.parametrize(("left_role", "right_role"), (("A", "B"), ("A", "N"), ("B", "PE")))
def test_phase_continuity_rejects_mismatched_physical_conductor_roles(left_role, right_role):
    left = PhaseDomainConductorNode(
        node_id=f"left-{left_role}",
        kind=PhaseDomainNodeKind.BRANCH_TERMINAL,
        conductor_role=left_role,
        conductor_id=f"left-conductor-{left_role}",
        equipment_id="LINE-LEFT",
        terminal_role="FROM",
    )
    right = PhaseDomainConductorNode(
        node_id=f"right-{right_role}",
        kind=PhaseDomainNodeKind.BRANCH_TERMINAL,
        conductor_role=right_role,
        conductor_id=f"right-conductor-{right_role}",
        equipment_id="LINE-RIGHT",
        terminal_role="TO",
    )
    with pytest.raises(ValueError, match="same physical conductor role"):
        PhaseDomainConductorNetwork(
            project_id="PROJECT-1",
            activation_generation=3,
            topology_revision=17,
            nodes=(left, right),
            connections=(PhaseDomainConnection(
                connection_id="invalid-phase-continuity",
                kind=PhaseDomainConnectionKind.CONTINUITY,
                from_node_id=left.node_id,
                to_node_id=right.node_id,
                impedance_ohm=0j,
            ),),
        )


def test_transformer_hv_lv_terminals_cannot_be_joined_by_galvanic_continuity():
    def winding_terminal(node_id, terminal_role):
        endpoint = EndpointReference.terminal(
            equipment_type=EquipmentType.TRANSFORMER,
            equipment_id="TX-1",
            terminal_role=terminal_role,
        )
        return PhaseDomainConductorNode(
            node_id=node_id,
            kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
            conductor_role="A",
            conductor_id=f"TX-1-{terminal_role}-A",
            equipment_id="TX-1",
            terminal_role=terminal_role,
            topology_reference=TopologyEndpointReference.from_terminal(endpoint),
        )

    hv = winding_terminal("tx-hv-a", "FROM")
    lv = winding_terminal("tx-lv-a", "TO")
    with pytest.raises(ValueError, match="Transformer HV/LV winding terminals"):
        PhaseDomainConductorNetwork(
            project_id="PROJECT-1",
            activation_generation=3,
            topology_revision=17,
            nodes=(hv, lv),
            connections=(PhaseDomainConnection(
                connection_id="invalid-transformer-winding-short",
                kind=PhaseDomainConnectionKind.CONTINUITY,
                from_node_id=hv.node_id,
                to_node_id=lv.node_id,
                impedance_ohm=0j,
            ),),
        )


def test_transformer_hv_lv_windings_remain_independent_without_explicit_coupling_edge():
    def winding_terminal(node_id, terminal_role):
        endpoint = EndpointReference.terminal(
            equipment_type=EquipmentType.TRANSFORMER,
            equipment_id="TX-2",
            terminal_role=terminal_role,
        )
        return PhaseDomainConductorNode(
            node_id=node_id,
            kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
            conductor_role="A",
            conductor_id=f"TX-2-{terminal_role}-A",
            equipment_id="TX-2",
            terminal_role=terminal_role,
            topology_reference=TopologyEndpointReference.from_terminal(endpoint),
        )

    graph = PhaseDomainConductorNetwork(
        project_id="PROJECT-1",
        activation_generation=3,
        topology_revision=17,
        nodes=(winding_terminal("tx2-hv-a", "FROM"), winding_terminal("tx2-lv-a", "TO")),
        connections=(),
    )
    assert graph.connections == ()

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
    busbar_nodes = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.BUSBAR_CONDUCTOR
    )
    assert len(busbar_nodes) == 3
    assert {node.conductor_role for node in busbar_nodes} == {"A", "B", "C"}
    assert all(node.bus_id == "BUS-1" and node.topology_reference is None for node in busbar_nodes)
    assert all(
        node.topology_reference is not None
        for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.BUS_CONDUCTOR
    )


def test_busbar_aggregate_is_distinct_from_exact_bus_attachment_identity():
    from core.network.phase_domain_conductor_network import PhaseDomainConductorNode

    busbar = PhaseDomainConductorNode(
        node_id="busbar-bus-1-phase-a",
        kind=PhaseDomainNodeKind.BUSBAR_CONDUCTOR,
        conductor_role="A",
        conductor_id="busbar-conductor-a",
        bus_id="BUS-1",
    )
    assert busbar.topology_reference is None
    assert PhaseDomainConductorNode.from_dict(busbar.to_dict()) == busbar

    with pytest.raises(ValueError, match="cannot claim an SLD endpoint"):
        PhaseDomainConductorNode(
            node_id="invalid-busbar-bus-1-phase-a",
            kind=PhaseDomainNodeKind.BUSBAR_CONDUCTOR,
            conductor_role="A",
            conductor_id="busbar-conductor-a",
            bus_id="BUS-1",
            topology_reference=TopologyEndpointReference.from_bus(
                EndpointReference.bus(bus_id="BUS-1", attachment_id="attachment-0")
            ),
        )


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


def test_phase_graph_resolves_stable_conductor_identity_at_exact_terminal_endpoint():
    generator = _device()
    network = FakeNetwork(generator)
    snapshot = _snapshot(_attachment(generator, "generator"))
    nodes, edges = build_single_terminal_equipment_conductor_nodes(
        network,
        snapshot,
        conductor_roles_by_equipment={("generator", "G-1"): ("A", "B", "C")},
    )
    graph = build_phase_domain_conductor_network(
        project_id=snapshot.project_id,
        activation_generation=snapshot.activation_generation,
        topology_revision=snapshot.topology_revision,
        nodes=nodes,
        connections=edges,
    )
    endpoint = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.GENERATOR,
            equipment_id="G-1",
            terminal_role="terminal",
        )
    )
    phase_a = next(
        node for node in nodes
        if node.topology_reference == endpoint and node.conductor_role == "A"
    )

    resolved = graph.require_unique_topology_conductor(
        endpoint,
        conductor_id=phase_a.conductor_id,
    )
    assert resolved == phase_a
    assert resolved.conductor_role == "A"

    with pytest.raises(ValueError, match="found 0"):
        graph.require_unique_topology_conductor(
            endpoint,
            conductor_id="UNKNOWN-CONDUCTOR",
        )

    wrong_endpoint = TopologyEndpointReference.from_terminal(
        EndpointReference.terminal(
            equipment_type=EquipmentType.GENERATOR,
            equipment_id="G-OTHER",
            terminal_role="terminal",
        )
    )
    with pytest.raises(ValueError, match="found 0"):
        graph.require_unique_topology_conductor(
            wrong_endpoint,
            conductor_id=phase_a.conductor_id,
        )


def _transformer_phase_domain_fixture(*, hv_attachment="attachment-0", lv_attachment="attachment-1",
                                      hv_neutral=False, lv_neutral=False):
    transformer = SimpleNamespace(id="TX-PHASE-1", in_service=True)
    terminal_roles = ["FROM", "TO"]
    if hv_neutral:
        terminal_roles.append("HV-N")
    if lv_neutral:
        terminal_roles.append("LV-N")
    transformer.terminals = tuple(
        SimpleNamespace(owner=transformer, role=role) for role in terminal_roles
    )
    hv = SimpleNamespace(
        winding="HV", terminal_role="FROM", phase_roles=("A", "B", "C"),
        neutral_terminal_role="HV-N" if hv_neutral else None,
        neutral_grounding_impedance_ohm=0.25 + 0j if hv_neutral else None,
        earth_return_impedance_ohm=0.1 + 0j if hv_neutral else None,
    )
    lv = SimpleNamespace(
        winding="LV", terminal_role="TO", phase_roles=("A", "B", "C"),
        neutral_terminal_role="LV-N" if lv_neutral else None,
        neutral_grounding_impedance_ohm=0.5 + 0j if lv_neutral else None,
        earth_return_impedance_ohm=0.2 + 0j if lv_neutral else None,
    )
    transformer.physical_conductor_construction = SimpleNamespace(hv=hv, lv=lv)
    attachments = [
        EquipmentBusAttachment("TX-PHASE-1", "transformer", "FROM", "BUS-1", hv_attachment),
        EquipmentBusAttachment("TX-PHASE-1", "transformer", "TO", "BUS-1", lv_attachment),
    ]
    if hv_neutral:
        attachments.append(EquipmentBusAttachment(
            "TX-PHASE-1", "transformer", "HV-N", "BUS-1", "attachment-2"
        ))
    if lv_neutral:
        attachments.append(EquipmentBusAttachment(
            "TX-PHASE-1", "transformer", "LV-N", "BUS-1", "attachment-3"
        ))
    network = FakeNetwork()
    network.transformers = (transformer,)
    snapshot = _snapshot(*attachments)
    return network, snapshot


def _build_transformer_phase_domain(monkeypatch, network, snapshot):
    from core.network import physical_conductor_topology

    monkeypatch.setattr(
        physical_conductor_topology,
        "build_physical_conductor_topology_snapshot",
        lambda *_args: SimpleNamespace(branches=()),
    )
    return build_phase_domain_conductor_network_from_sld(network, snapshot)


def test_transformer_winding_terminals_reject_reused_canonical_bus_attachment_slot(monkeypatch):
    network, snapshot = _transformer_phase_domain_fixture(
        hv_attachment="attachment-0", lv_attachment="attachment-0"
    )
    with pytest.raises(ValueError, match="reuses canonical Bus attachment slot"):
        _build_transformer_phase_domain(monkeypatch, network, snapshot)


def test_transformer_valid_multiphase_windings_keep_distinct_attachment_slots(monkeypatch):
    network, snapshot = _transformer_phase_domain_fixture()
    graph = _build_transformer_phase_domain(monkeypatch, network, snapshot)

    terminals = tuple(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
        and node.equipment_id == "TX-PHASE-1"
    )
    assert {(node.terminal_role, node.conductor_role) for node in terminals} == {
        ("FROM", "A"), ("FROM", "B"), ("FROM", "C"),
        ("TO", "A"), ("TO", "B"), ("TO", "C"),
    }
    bus_nodes = tuple(node for node in graph.nodes if node.kind is PhaseDomainNodeKind.BUS_CONDUCTOR)
    assert {
        node.topology_reference.bus_reference.attachment_id
        for node in bus_nodes
        if node.topology_reference is not None and node.topology_reference.is_bus
    } == {"attachment-0", "attachment-1"}
    assert not any(
        edge.kind in {PhaseDomainConnectionKind.GROUND_ELECTRODE, PhaseDomainConnectionKind.EARTH_RETURN}
        for edge in graph.connections
    )


def test_transformer_declared_neutral_requires_its_own_explicit_bus_attachment(monkeypatch):
    network, snapshot = _transformer_phase_domain_fixture(lv_neutral=True)
    snapshot = _snapshot(*(
        item for item in snapshot.equipment_bus_attachments
        if item.terminal_role != "LV-N"
    ))
    with pytest.raises(ValueError, match="exactly one canonical SLD Bus attachment slot"):
        _build_transformer_phase_domain(monkeypatch, network, snapshot)


def test_transformer_explicit_grounded_neutral_maps_to_own_slot_and_declared_earth_path(monkeypatch):
    network, snapshot = _transformer_phase_domain_fixture(lv_neutral=True)
    graph = _build_transformer_phase_domain(monkeypatch, network, snapshot)

    neutral = next(
        node for node in graph.nodes
        if node.kind is PhaseDomainNodeKind.EQUIPMENT_TERMINAL
        and node.equipment_id == "TX-PHASE-1"
        and node.terminal_role == "LV-N"
        and node.conductor_role == "N"
    )
    assert neutral.bus_id == "BUS-1"
    assert any(
        edge.kind is PhaseDomainConnectionKind.GROUND_ELECTRODE
        and edge.from_node_id == neutral.node_id
        and edge.impedance_ohm == 0.5 + 0j
        for edge in graph.connections
    )
    assert any(
        edge.kind is PhaseDomainConnectionKind.EARTH_RETURN
        and edge.impedance_ohm == 0.2 + 0j
        for edge in graph.connections
    )
    assert not any(
        edge.kind is PhaseDomainConnectionKind.CONTINUITY
        and graph.node(edge.from_node_id).equipment_id == "TX-PHASE-1"
        and graph.node(edge.to_node_id).equipment_id == "TX-PHASE-1"
        and {graph.node(edge.from_node_id).terminal_role, graph.node(edge.to_node_id).terminal_role}
        == {"FROM", "TO"}
        for edge in graph.connections
    )
