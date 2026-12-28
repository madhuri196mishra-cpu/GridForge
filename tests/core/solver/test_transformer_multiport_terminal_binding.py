"""Direct typed-case transformer multiport port-binding regressions.

These source tests protect the solver boundary independently of the
ShortCircuitPreparation orchestration path.
"""
from types import SimpleNamespace

import pytest

from core.network.phase_domain_conductor_network import PhaseDomainConnectionKind, PhaseDomainNodeKind
from core.solver.short_circuit.phase_domain_solver import (
    PhaseDomainTransformerMultiport,
    _validate_transformer_multiport_terminal_binding,
    _reconcile_transformer_earth_return,
)


def _multiport(labels, nodes):
    size = len(labels)
    primitive = PhaseDomainTransformerMultiport(
        transformer_id="TX-1",
        node_ids=tuple(node.node_id for node in nodes),
        terminal_labels=tuple(labels),
        admittance_siemens=tuple(
            tuple(0j for _ in range(size)) for _ in range(size)
        ),
    )
    graph = SimpleNamespace(
        node=lambda node_id: next(node for node in nodes if node.node_id == node_id)
    )
    return primitive, graph


def _winding_nodes():
    return tuple(
        SimpleNamespace(
            node_id=f"node-{winding}-{role}",
            kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
            equipment_id="TX-1",
            terminal_role=terminal,
            conductor_role=role,
        )
        for winding, terminal in (("HV", "FROM"), ("LV", "TO"))
        for role in ("A", "B", "C")
    )


def test_transformer_multiport_binds_complete_hv_lv_phase_inventory_to_distinct_terminals():
    nodes = _winding_nodes()
    labels = tuple(
        f"{winding}:{role}"
        for winding in ("HV", "LV")
        for role in ("A", "B", "C")
    )
    primitive, graph = _multiport(labels, nodes)

    _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_multiport_rejects_label_whose_conductor_role_disagrees_with_graph_node():
    nodes = _winding_nodes()
    labels = ("HV:B", "HV:A", "HV:C", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)

    with pytest.raises(ValueError, match="does not bind to its graph conductor role"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_multiport_rejects_incomplete_winding_phase_inventory():
    nodes = list(_winding_nodes())
    nodes[-1] = SimpleNamespace(
        node_id="node-LV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="TO",
        conductor_role="N",
    )
    nodes = tuple(nodes)
    labels = ("HV:A", "HV:B", "HV:C", "LV:A", "LV:B", "LV:N")
    primitive, graph = _multiport(labels, nodes)

    with pytest.raises(ValueError, match="complete HV/LV A/B/C inventories"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_multiport_rejects_hv_lv_alias_to_same_core_terminal_role():
    nodes = tuple(
        SimpleNamespace(
            node_id=node.node_id,
            kind=node.kind,
            equipment_id=node.equipment_id,
            terminal_role="FROM",
            conductor_role=node.conductor_role,
        )
        for node in _winding_nodes()
    )
    labels = tuple(
        f"{winding}:{role}"
        for winding in ("HV", "LV")
        for role in ("A", "B", "C")
    )
    primitive, graph = _multiport(labels, nodes)

    with pytest.raises(ValueError, match="distinct Core terminal roles"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def _add_explicit_neutral_earth_path(graph, nodes, *, return_path=True, electrode=True):
    earth = SimpleNamespace(
        node_id="earth-local",
        kind=PhaseDomainNodeKind.EARTH_NODE,
        conductor_role="EARTH",
    )
    reference = SimpleNamespace(
        node_id="earth-reference",
        kind=PhaseDomainNodeKind.EARTH_REFERENCE,
        conductor_role="EARTH",
    )
    all_nodes = tuple(nodes) + (earth, reference)
    edges = []
    if electrode:
        edges.append(SimpleNamespace(
            kind=PhaseDomainConnectionKind.GROUND_ELECTRODE,
            from_node_id="node-HV-N",
            to_node_id=earth.node_id,
            in_service=True,
            source_reference="TX-1",
        ))
    if return_path:
        edges.append(SimpleNamespace(
            kind=PhaseDomainConnectionKind.EARTH_RETURN,
            from_node_id=earth.node_id,
            to_node_id=reference.node_id,
            in_service=True,
            source_reference="TRANSFORMER-EARTH-RETURN:TX-1:HV",
        ))
    graph.nodes = all_nodes
    graph.connections = tuple(edges)
    return graph


def test_transformer_neutral_port_requires_explicit_electrode_and_earth_return():
    base_nodes = _winding_nodes()
    neutral_node = SimpleNamespace(
        node_id="node-HV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="FROM",
        conductor_role="N",
    )
    nodes = base_nodes[:3] + (neutral_node,) + base_nodes[3:]
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)
    _add_explicit_neutral_earth_path(graph, nodes)

    _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_neutral_port_rejects_missing_electrode_even_with_earth_return():
    base_nodes = _winding_nodes()
    neutral_node = SimpleNamespace(
        node_id="node-HV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="FROM",
        conductor_role="N",
    )
    nodes = base_nodes[:3] + (neutral_node,) + base_nodes[3:]
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)
    _add_explicit_neutral_earth_path(graph, nodes, electrode=False)

    with pytest.raises(ValueError, match="GROUND_ELECTRODE"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_neutral_port_rejects_electrode_without_earth_return():
    base_nodes = _winding_nodes()
    neutral_node = SimpleNamespace(
        node_id="node-HV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="FROM",
        conductor_role="N",
    )
    nodes = base_nodes[:3] + (neutral_node,) + base_nodes[3:]
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)
    _add_explicit_neutral_earth_path(graph, nodes, return_path=False)

    with pytest.raises(ValueError, match="EARTH_RETURN"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_neutral_port_rejects_inactive_electrode_and_return_edges():
    base_nodes = _winding_nodes()
    neutral_node = SimpleNamespace(
        node_id="node-HV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="FROM",
        conductor_role="N",
    )
    nodes = base_nodes[:3] + (neutral_node,) + base_nodes[3:]
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)
    _add_explicit_neutral_earth_path(graph, nodes)
    graph.connections = tuple(
        SimpleNamespace(
            kind=edge.kind,
            from_node_id=edge.from_node_id,
            to_node_id=edge.to_node_id,
            in_service=False,
        )
        for edge in graph.connections
    )

    with pytest.raises(ValueError, match="GROUND_ELECTRODE"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)



def test_transformer_neutral_rejects_unrelated_electrode_and_return_provenance():
    base_nodes = _winding_nodes()
    neutral_node = SimpleNamespace(
        node_id="node-HV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="FROM",
        conductor_role="N",
    )
    nodes = base_nodes[:3] + (neutral_node,) + base_nodes[3:]
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)
    _add_explicit_neutral_earth_path(graph, nodes)
    graph.connections = tuple(
        SimpleNamespace(
            kind=edge.kind,
            from_node_id=edge.from_node_id,
            to_node_id=edge.to_node_id,
            in_service=edge.in_service,
            source_reference="UNRELATED-EQUIPMENT",
        )
        for edge in graph.connections
    )

    with pytest.raises(ValueError, match="transformer-owned GROUND_ELECTRODE"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_neutral_rejects_earth_return_path_owned_by_another_winding():
    base_nodes = _winding_nodes()
    neutral_node = SimpleNamespace(
        node_id="node-HV-N",
        kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1",
        terminal_role="FROM",
        conductor_role="N",
    )
    nodes = base_nodes[:3] + (neutral_node,) + base_nodes[3:]
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C")
    primitive, graph = _multiport(labels, nodes)
    _add_explicit_neutral_earth_path(graph, nodes)
    graph.connections = tuple(
        SimpleNamespace(
            kind=edge.kind,
            from_node_id=edge.from_node_id,
            to_node_id=edge.to_node_id,
            in_service=edge.in_service,
            source_reference=(
                "TRANSFORMER-EARTH-RETURN:TX-1:LV"
                if edge.kind is PhaseDomainConnectionKind.EARTH_RETURN
                else edge.source_reference
            ),
        )
        for edge in graph.connections
    )

    with pytest.raises(ValueError, match="EARTH_RETURN path"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)



def _earth_return_case(edges):
    graph = SimpleNamespace(
        connections=tuple(edges),
        nodes=(
            SimpleNamespace(node_id="earth-local", kind=PhaseDomainNodeKind.EARTH_NODE),
            SimpleNamespace(node_id="earth-mid", kind=PhaseDomainNodeKind.EARTH_NODE),
            SimpleNamespace(node_id="earth-reference", kind=PhaseDomainNodeKind.EARTH_REFERENCE),
        ),
    )
    return SimpleNamespace(graph=graph)


def _earth_return_edge(connection_id, left, right):
    return SimpleNamespace(
        connection_id=connection_id,
        kind=PhaseDomainConnectionKind.EARTH_RETURN,
        from_node_id=left,
        to_node_id=right,
        in_service=True,
        source_reference="TRANSFORMER-EARTH-RETURN:TX-1:HV",
        impedance_ohm=complex(0.1, 0.0),
    )


def test_transformer_neutral_reconciles_each_owned_earth_return_segment_current():
    edges = (
        _earth_return_edge("return-1", "earth-local", "earth-mid"),
        _earth_return_edge("return-2", "earth-mid", "earth-reference"),
    )
    result = _reconcile_transformer_earth_return(
        _earth_return_case(edges), "TX-1", "HV", "earth-local",
        12.5 + 0j,
        {"return-1": 12.5 + 0j, "return-2": 12.5 + 0j},
        1e-7,
    )

    assert result["status"] == "RECONCILED"
    assert result["earth_return_connection_ids"] == ("return-1", "return-2")
    assert result["earth_return_segment_currents_a"] == (12.5 + 0j, 12.5 + 0j)
    assert result["residual_a"] == 0.0


def test_transformer_neutral_rejects_earth_return_segment_current_mismatch():
    edges = (
        _earth_return_edge("return-1", "earth-local", "earth-mid"),
        _earth_return_edge("return-2", "earth-mid", "earth-reference"),
    )

    with pytest.raises(ValueError, match="earth-return current mismatch"):
        _reconcile_transformer_earth_return(
            _earth_return_case(edges), "TX-1", "HV", "earth-local",
            12.5 + 0j,
            {"return-1": 12.5 + 0j, "return-2": 11.0 + 0j},
            1e-7,
        )


def test_transformer_neutral_rejects_branched_owned_earth_return_path():
    edges = (
        _earth_return_edge("return-1", "earth-local", "earth-mid"),
        _earth_return_edge("return-2", "earth-mid", "earth-reference"),
        _earth_return_edge("return-3", "earth-mid", "earth-side"),
    )

    with pytest.raises(ValueError, match="branched or disconnected"):
        _reconcile_transformer_earth_return(
            _earth_return_case(edges), "TX-1", "HV", "earth-local",
            12.5 + 0j,
            {"return-1": 12.5 + 0j, "return-2": 12.5 + 0j, "return-3": 0j},
            1e-7,
        )



def test_transformer_neutral_rejects_return_segment_shared_with_other_winding_provenance():
    owned = _earth_return_edge("hv-return", "earth-local", "earth-mid")
    foreign = SimpleNamespace(
        connection_id="lv-return",
        kind=PhaseDomainConnectionKind.EARTH_RETURN,
        from_node_id="earth-mid",
        to_node_id="earth-reference",
        in_service=True,
        source_reference="TRANSFORMER-EARTH-RETURN:TX-1:LV",
        impedance_ohm=0.2 + 0j,
    )
    case = _earth_return_case((owned, foreign))

    with pytest.raises(ValueError, match="electrically shared with another return provenance"):
        _reconcile_transformer_earth_return(
            case, "TX-1", "HV", "earth-local",
            8.0 + 0j,
            {"hv-return": 8.0 + 0j, "lv-return": 8.0 + 0j},
            1e-7,
        )


def test_transformer_neutral_rejects_return_path_with_foreign_segment_attached_at_local_earth():
    owned = _earth_return_edge("hv-return", "earth-local", "earth-reference")
    foreign = SimpleNamespace(
        connection_id="lv-return",
        kind=PhaseDomainConnectionKind.EARTH_RETURN,
        from_node_id="earth-local",
        to_node_id="lv-earth-reference",
        in_service=True,
        source_reference="TRANSFORMER-EARTH-RETURN:TX-1:LV",
        impedance_ohm=0.3 + 0j,
    )
    case = _earth_return_case((owned, foreign))

    with pytest.raises(ValueError, match="electrically shared with another return provenance"):
        _reconcile_transformer_earth_return(
            case, "TX-1", "HV", "earth-local",
            8.0 + 0j,
            {"hv-return": 8.0 + 0j, "lv-return": 8.0 + 0j},
            1e-7,
        )



def _dual_neutral_multiport(shared_earth=False, shared_return=False):
    phase_nodes = _winding_nodes()
    hv_neutral = SimpleNamespace(
        node_id="node-HV-N", kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1", terminal_role="FROM", conductor_role="N",
    )
    lv_neutral = SimpleNamespace(
        node_id="node-LV-N", kind=PhaseDomainNodeKind.EQUIPMENT_TERMINAL,
        equipment_id="TX-1", terminal_role="TO", conductor_role="N",
    )
    nodes = phase_nodes[:3] + (hv_neutral,) + phase_nodes[3:] + (lv_neutral,)
    labels = ("HV:A", "HV:B", "HV:C", "HV:N", "LV:A", "LV:B", "LV:C", "LV:N")
    primitive, graph = _multiport(labels, nodes)
    hv_earth = SimpleNamespace(
        node_id="earth-HV", kind=PhaseDomainNodeKind.EARTH_NODE,
        conductor_role="EARTH",
    )
    lv_earth = SimpleNamespace(
        node_id="earth-HV" if shared_earth else "earth-LV",
        kind=PhaseDomainNodeKind.EARTH_NODE, conductor_role="EARTH",
    )
    hv_ref = SimpleNamespace(
        node_id="earth-HV-reference", kind=PhaseDomainNodeKind.EARTH_REFERENCE,
        conductor_role="EARTH",
    )
    lv_ref = SimpleNamespace(
        node_id="earth-LV-reference", kind=PhaseDomainNodeKind.EARTH_REFERENCE,
        conductor_role="EARTH",
    )
    graph.nodes = tuple(nodes) + (hv_earth, lv_earth, hv_ref, lv_ref)
    graph.connections = (
        SimpleNamespace(
            kind=PhaseDomainConnectionKind.GROUND_ELECTRODE,
            from_node_id=hv_neutral.node_id, to_node_id=hv_earth.node_id,
            in_service=True, source_reference="TX-1",
        ),
        SimpleNamespace(
            kind=PhaseDomainConnectionKind.GROUND_ELECTRODE,
            from_node_id=lv_neutral.node_id, to_node_id=lv_earth.node_id,
            in_service=True, source_reference="TX-1",
        ),
        SimpleNamespace(
            kind=PhaseDomainConnectionKind.EARTH_RETURN,
            from_node_id=hv_earth.node_id, to_node_id=hv_ref.node_id,
            in_service=True, source_reference="TRANSFORMER-EARTH-RETURN:TX-1:HV",
        ),
        SimpleNamespace(
            kind=PhaseDomainConnectionKind.EARTH_RETURN,
            from_node_id=lv_earth.node_id,
            to_node_id=hv_ref.node_id if shared_return else lv_ref.node_id,
            in_service=True, source_reference="TRANSFORMER-EARTH-RETURN:TX-1:LV",
        ),
    )
    return primitive, graph


def test_transformer_two_neutral_windings_require_independent_earth_networks():
    primitive, graph = _dual_neutral_multiport()

    _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_two_neutral_windings_reject_shared_local_earth_node():
    primitive, graph = _dual_neutral_multiport(shared_earth=True)

    with pytest.raises(ValueError, match="distinct local EARTH_NODE"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)


def test_transformer_two_neutral_windings_reject_cross_connected_return_networks():
    primitive, graph = _dual_neutral_multiport(shared_return=True)

    with pytest.raises(ValueError, match="shared with another winding provenance"):
        _validate_transformer_multiport_terminal_binding(primitive, graph)
