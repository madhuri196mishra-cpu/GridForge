"""Renderer-neutral projection of explicit phase-domain conductors onto the SLD.

The graph remains Application/Core-owned. This module derives only transient
screen positions from SLD equipment placement; it never writes coordinates
back to Core or treats geometry as electrical connectivity.
"""
from __future__ import annotations

from dataclasses import dataclass
import math

from core.network.phase_domain_conductor_network import (
    PhaseDomainConductorNetwork,
    PhaseDomainNodeKind,
)
from ui.sld.sld_model import SLDNode


@dataclass(frozen=True, slots=True)
class PhaseDomainCanvasNode:
    node_id: str
    x: float
    y: float
    conductor_role: str
    kind: str
    anchored: bool
    anchor_node_id: str | None = None
    anchor_equipment_id: str | None = None
    terminal_role: str | None = None
    anchor_bus_id: str | None = None
    bus_attachment_id: str | None = None


@dataclass(frozen=True, slots=True)
class PhaseDomainCanvasSegment:
    connection_id: str
    source_node_id: str
    target_node_id: str
    source: tuple[float, float]
    target: tuple[float, float]
    conductor_role: str
    connection_kind: str
    in_service: bool
    impedance_ohm: complex
    source_reference: str | None


@dataclass(frozen=True, slots=True)
class PhaseDomainCanvasOverlay:
    nodes: tuple[PhaseDomainCanvasNode, ...]
    segments: tuple[PhaseDomainCanvasSegment, ...]
    diagnostics: tuple[str, ...] = ()


class PhaseDomainSLDProjection:
    """Project graph identities to transient SLD positions without mutating either model."""

    @staticmethod
    def project(
        graph: PhaseDomainConductorNetwork,
        sld_nodes: tuple[SLDNode, ...] | list[SLDNode],
    ) -> PhaseDomainCanvasOverlay:
        if not isinstance(graph, PhaseDomainConductorNetwork):
            raise TypeError("graph must be an Application-provided PhaseDomainConductorNetwork.")
        if not isinstance(sld_nodes, (tuple, list)) or any(not isinstance(n, SLDNode) for n in sld_nodes):
            raise TypeError("sld_nodes must contain SLDNode records.")
        equipment_nodes: dict[str, list[SLDNode]] = {}
        for item in sld_nodes:
            point = (float(item.x), float(item.y))
            if not all(math.isfinite(v) for v in point):
                continue
            if item.equipment_id:
                equipment_nodes.setdefault(item.equipment_id, []).append(item)

        projected: dict[str, PhaseDomainCanvasNode] = {}
        diagnostics: list[str] = []
        anchored_points: list[tuple[float, float]] = []
        for node in graph.nodes:
            anchor = None
            anchor_node_id = None
            anchor_equipment_id = None
            terminal_role = None
            anchor_bus_id = None
            bus_attachment_id = None
            reference = node.topology_reference
            if reference is not None and reference.is_terminal:
                terminal = reference.terminal_reference
                candidates = equipment_nodes.get(terminal.equipment_id, ())
                if len(candidates) == 1:
                    anchor_node = candidates[0]
                    anchor = (float(anchor_node.x), float(anchor_node.y))
                    anchor_node_id = anchor_node.node_id
                    anchor_equipment_id = terminal.equipment_id
                    terminal_role = terminal.terminal_role
                elif len(candidates) > 1:
                    diagnostics.append(
                        f"Phase-domain node {node.node_id}: equipment {terminal.equipment_id!r} maps to multiple SLD symbols; terminal anchor is ambiguous."
                    )
            elif reference is not None and reference.is_bus:
                bus_id = reference.bus_reference.object_id
                candidates = equipment_nodes.get(bus_id, ())
                attachment_id = reference.bus_reference.attachment_id
                if len(candidates) == 1:
                    anchor_node = candidates[0]
                    anchor = (float(anchor_node.x), float(anchor_node.y))
                    anchor_node_id = anchor_node.node_id
                    anchor_bus_id = str(bus_id)
                    bus_attachment_id = str(attachment_id)
                elif len(candidates) > 1:
                    diagnostics.append(
                        f"Phase-domain node {node.node_id}: Bus {bus_id!r} maps to multiple SLD symbols; Bus attachment anchor is ambiguous."
                    )
            if anchor is not None:
                projected[node.node_id] = PhaseDomainCanvasNode(
                    node.node_id, anchor[0], anchor[1], node.conductor_role,
                    node.kind.value, True, anchor_node_id,
                    anchor_equipment_id, terminal_role,
                    anchor_bus_id, bus_attachment_id,
                )
                anchored_points.append(anchor)

        # Layout unanchored physical nodes as a deterministic presentation-only
        # halo around the anchored graph. The stable ordering avoids jitter.
        unanchored = sorted(
            (node for node in graph.nodes if node.node_id not in projected),
            key=lambda node: node.node_id,
        )
        layout_nodes = [
            node for node in unanchored
            if node.kind in {
                PhaseDomainNodeKind.EARTH_NODE,
                PhaseDomainNodeKind.EARTH_REFERENCE,
                PhaseDomainNodeKind.FAULT_NODE,
            }
        ]
        unresolved_endpoints = [
            node for node in unanchored if node not in layout_nodes
        ]
        for node in unresolved_endpoints:
            diagnostics.append(
                f"Phase-domain node {node.node_id}: canonical SLD terminal/Bus anchor is missing or ambiguous; node and dependent segments are withheld."
            )
        if layout_nodes and anchored_points:
            center_x = sum(p[0] for p in anchored_points) / len(anchored_points)
            center_y = sum(p[1] for p in anchored_points) / len(anchored_points)
            radius = max(54.0, 24.0 * len(layout_nodes))
            for index, node in enumerate(layout_nodes):
                angle = (2.0 * math.pi * index) / max(1, len(layout_nodes))
                x = center_x + radius * math.cos(angle)
                y = center_y + radius * math.sin(angle)
                projected[node.node_id] = PhaseDomainCanvasNode(
                    node.node_id, x, y, node.conductor_role, node.kind.value, False,
                )
        elif layout_nodes:
            diagnostics.append(
                "Phase-domain earth/fault nodes have no SLD-anchored terminal or Bus; "
                "presentation layout is withheld until a canonical graph anchor exists."
            )

        segments: list[PhaseDomainCanvasSegment] = []
        for connection in graph.connections:
            source = projected.get(connection.from_node_id)
            target = projected.get(connection.to_node_id)
            if source is None or target is None:
                diagnostics.append(
                    f"Phase-domain connection {connection.connection_id}: endpoint position unavailable; overlay segment withheld."
                )
                continue
            source_core = next(n for n in graph.nodes if n.node_id == connection.from_node_id)
            segments.append(PhaseDomainCanvasSegment(
                connection.connection_id, connection.from_node_id, connection.to_node_id,
                (source.x, source.y), (target.x, target.y),
                source_core.conductor_role, connection.kind.value,
                connection.in_service, connection.impedance_ohm,
                connection.source_reference,
            ))
        return PhaseDomainCanvasOverlay(
            tuple(projected[key] for key in sorted(projected)),
            tuple(segments),
            tuple(diagnostics),
        )


__all__ = [
    "PhaseDomainCanvasNode",
    "PhaseDomainCanvasSegment",
    "PhaseDomainCanvasOverlay",
    "PhaseDomainSLDProjection",
]
