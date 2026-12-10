from __future__ import annotations

import pytest

from core.model.endpoint_reference import EndpointReference
from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainConductorNode,
    PhaseDomainNodeKind,
)
from core.network.topology_endpoint_reference import TopologyEndpointReference
from ui.sld.sld_endpoint_resolver import SLDEndpointResolver
from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind, SLDNode
from ui.phase_domain.phase_domain_sld_projection import PhaseDomainSLDProjection


def _bus_graph() -> PhaseDomainConductorNetwork:
    reference = TopologyEndpointReference.from_bus(
        EndpointReference.bus(bus_id="bus-1", attachment_id="attachment-2")
    )
    node = PhaseDomainConductorNode(
        node_id="bus-1-phase-a",
        kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
        conductor_role="A",
        conductor_id="bus-1-A",
        bus_id="bus-1",
        topology_reference=reference,
    )
    return PhaseDomainConductorNetwork(
        project_id="project-1",
        activation_generation=1,
        topology_revision=0,
        nodes=(node,),
        connections=(),
    )


def test_bus_conductor_projection_preserves_exact_attachment_identity():
    overlay = PhaseDomainSLDProjection.project(
        _bus_graph(),
        (SLDNode(node_id="sld-bus-1", equipment_id="bus-1", x=100.0, y=40.0),),
    )

    assert len(overlay.nodes) == 1
    node = overlay.nodes[0]
    assert node.anchor_node_id == "sld-bus-1"
    assert node.anchor_bus_id == "bus-1"
    assert node.bus_attachment_id == "attachment-2"


class _Point:
    def __init__(self, x: float, y: float):
        self._x = x
        self._y = y

    def x(self) -> float:
        return self._x

    def y(self) -> float:
        return self._y


class _BusItem:
    object_id = "bus-1"

    def snap_points(self):
        return (
            {"object_id": "bus-1", "bus_id": "bus-1", "attachment_id": "attachment-0", "position": _Point(10, 20)},
            {"object_id": "bus-1", "bus_id": "bus-1", "attachment_id": "attachment-2", "position": _Point(30, 40)},
        )


def test_bus_endpoint_resolves_the_requested_attachment_not_bus_centre():
    endpoint = SLDEndpoint(
        kind=SLDEndpointKind.BUS,
        node_id="sld-bus-1",
        bus_id="bus-1",
        attachment_id="attachment-2",
    )

    position = SLDEndpointResolver().resolve(endpoint, {"sld-bus-1": _BusItem()})

    assert (position.x(), position.y()) == (30.0, 40.0)


def test_bus_endpoint_fails_closed_for_missing_or_ambiguous_attachment():
    resolver = SLDEndpointResolver()
    endpoint = SLDEndpoint(
        kind=SLDEndpointKind.BUS,
        node_id="sld-bus-1",
        bus_id="bus-1",
        attachment_id="attachment-2",
    )

    class MissingAttachment(_BusItem):
        def snap_points(self):
            return (_BusItem.snap_points(self)[0],)

    class AmbiguousAttachment(_BusItem):
        def snap_points(self):
            points = _BusItem.snap_points(self)
            return (points[1], points[1])

    with pytest.raises(ValueError, match="resolved to 0 candidates"):
        resolver.resolve(endpoint, {"sld-bus-1": MissingAttachment()})
    with pytest.raises(ValueError, match="resolved to 2 candidates"):
        resolver.resolve(endpoint, {"sld-bus-1": AmbiguousAttachment()})


def test_bus_conductor_node_rejects_missing_exact_attachment_identity():
    with pytest.raises(ValueError, match="exact canonical Bus attachment"):
        PhaseDomainConductorNode(
            node_id="bus-1-phase-a",
            kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
            conductor_role="A",
            conductor_id="bus-1-A",
            bus_id="bus-1",
        )


def test_bus_conductor_node_rejects_attachment_for_another_bus():
    wrong_reference = TopologyEndpointReference.from_bus(
        EndpointReference.bus(bus_id="bus-2", attachment_id="attachment-0")
    )
    with pytest.raises(ValueError, match="identify its canonical Bus"):
        PhaseDomainConductorNode(
            node_id="bus-1-phase-a",
            kind=PhaseDomainNodeKind.BUS_CONDUCTOR,
            conductor_role="A",
            conductor_id="bus-1-A",
            bus_id="bus-1",
            topology_reference=wrong_reference,
        )
