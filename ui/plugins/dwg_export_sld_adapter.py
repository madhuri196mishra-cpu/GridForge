"""Presentation-side SLD adapter for the backend-neutral DWG export plan.

The adapter reads SLD document geometry only as authored presentation state.
Equipment identity is checked against an immutable Application network read
model, and every symbol/coordinate mapping must be explicitly reviewed.
"""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from math import cos, radians, sin
import re
from types import MappingProxyType

from core.application.read_models import NetworkReadModel
from plugins.dwg_export.application_adapter import ApplicationDrawingSnapshotAdapter
from plugins.dwg_export.coordinate_transform import SLDCoordinateTransform
from plugins.dwg_export.drawing_plan import DrawingEntity, SymbolProfile
from plugins.dwg_export.source_snapshot import ApplicationDrawingSnapshot
from plugins.dwg_export.symbol_registry import SymbolDefinition, SymbolRegistry
from ui.equipment.symbol.symbol_base import SymbolBase
from ui.sld.sld_document import SLDDocument
from ui.sld.sld_model import SLDEndpoint, SLDEndpointKind, SLDNode


class SLDDrawingSnapshotAdapter:
    """Translate an authored SLD document into reviewed CAD-neutral primitives.

    Only engineer-owned routes are exported. Automatically routed paths depend
    on live canvas obstacle geometry and are rejected until a deterministic,
    renderer-neutral route snapshot is supplied. Visible annotation blocks are
    also rejected rather than silently omitted.
    """

    def __init__(
        self,
        application_adapter: ApplicationDrawingSnapshotAdapter,
        *,
        coordinate_transform: SLDCoordinateTransform,
        symbol_registry: SymbolRegistry,
        symbol_id_mapping: Mapping[str, str],
    ) -> None:
        if not isinstance(application_adapter, ApplicationDrawingSnapshotAdapter):
            raise TypeError("application_adapter must be an ApplicationDrawingSnapshotAdapter.")
        if not isinstance(coordinate_transform, SLDCoordinateTransform):
            raise TypeError("coordinate_transform must be a reviewed SLDCoordinateTransform.")
        if not isinstance(symbol_registry, SymbolRegistry):
            raise TypeError("symbol_registry must be a SymbolRegistry.")
        if not isinstance(symbol_id_mapping, Mapping) or not symbol_id_mapping:
            raise TypeError("symbol_id_mapping must be a non-empty mapping of SLD definition IDs to DWG symbol IDs.")
        normalized_mapping: dict[str, str] = {}
        for source_id, target_id in symbol_id_mapping.items():
            if not isinstance(source_id, str) or not source_id.strip():
                raise ValueError("SLD symbol definition mapping keys must be non-empty strings.")
            if not isinstance(target_id, str) or not target_id.strip():
                raise ValueError("DWG symbol mapping values must be non-empty strings.")
            normalized_mapping[source_id.strip()] = target_id.strip()
        if len(normalized_mapping) != len(symbol_id_mapping):
            raise ValueError("symbol_id_mapping contains duplicate normalized SLD definition IDs.")
        self._application_adapter = application_adapter
        self._coordinate_transform = coordinate_transform
        self._symbol_registry = symbol_registry
        self._symbol_id_mapping = MappingProxyType(normalized_mapping)

    def capture(
        self,
        document: SLDDocument,
        *,
        symbol_profile: SymbolProfile,
    ) -> ApplicationDrawingSnapshot:
        """Capture one SLD document against the active project's Application revision."""
        if not isinstance(document, SLDDocument):
            raise TypeError("document must be an SLDDocument.")
        if document.project_id != self._application_adapter.project_id:
            raise RuntimeError("SLD document project does not match the Application adapter scope.")
        try:
            profile = symbol_profile if isinstance(symbol_profile, SymbolProfile) else SymbolProfile(symbol_profile)
        except (TypeError, ValueError) as exc:
            raise ValueError("symbol_profile must be ansi_ieee or iec_60617.") from exc

        return self._application_adapter.capture_sld(
            document_id=document.document_id,
            drawing_types=("sld",),
            symbol_profile=profile,
            entity_builder=lambda network: self._build_entities(document, network, profile),
        )

    def _build_entities(
        self,
        document: SLDDocument,
        network: NetworkReadModel,
        profile: SymbolProfile,
    ) -> tuple[DrawingEntity, ...]:
        elements = {item.object_id: item for item in network.elements}
        layers = {item.layer_id: item for item in document.layers}
        visible_nodes: dict[str, SLDNode] = {}
        entities: list[DrawingEntity] = []

        for node in sorted(document.model.nodes, key=lambda item: item.node_id):
            layer = layers[node.layer_id]
            if not layer.visible:
                continue
            if not node.equipment_id or node.equipment_id not in elements:
                raise RuntimeError(
                    f"SLD node {node.node_id!r} has no matching Application equipment identity."
                )
            if not isinstance(node.presentation, SymbolBase):
                raise RuntimeError(
                    f"SLD node {node.node_id!r} has no explicit symbol presentation; export is blocked."
                )
            if not node.presentation.visible:
                continue
            definition = self._resolve_definition(node.presentation, profile)
            visible_nodes[node.node_id] = node
            entities.append(self._symbol_entity(node, layer.name, definition, profile))

        if not visible_nodes:
            raise RuntimeError("The active SLD has no visible equipment symbols to export.")

        for connection in sorted(document.model.connections, key=lambda item: item.connection_id):
            layer = layers[connection.layer_id]
            if not layer.visible:
                continue
            if (
                connection.source_node_id not in visible_nodes
                or connection.target_node_id not in visible_nodes
            ):
                continue
            if connection.source_endpoint is None or connection.target_endpoint is None:
                raise RuntimeError(
                    f"SLD connection {connection.connection_id!r} has incomplete endpoint identity."
                )
            if connection.route.ownership != "engineer":
                raise RuntimeError(
                    f"SLD connection {connection.connection_id!r} is automatically routed; "
                    "a renderer-neutral route snapshot is required before DWG export."
                )
            source = visible_nodes[connection.source_node_id]
            target = visible_nodes[connection.target_node_id]
            source_definition = self._endpoint_definition(source, connection.source_endpoint, profile)
            target_definition = self._endpoint_definition(target, connection.target_endpoint, profile)
            source_offset = self._terminal_offset(source, source_definition, connection.source_endpoint)
            target_offset = self._terminal_offset(target, target_definition, connection.target_endpoint)
            source_anchor = (source.x + source_offset[0], source.y + source_offset[1])
            target_anchor = (target.x + target_offset[0], target.y + target_offset[1])
            bends = self._route_bends(connection.route.routing_mode, connection.route.points, source_anchor, target_anchor)
            points = ((source.x, source.y), *bends, (target.x, target.y))
            if len(points) < 2 or points[0] == points[-1] and not bends:
                raise RuntimeError(
                    f"SLD connection {connection.connection_id!r} has no exportable route geometry."
                )
            entities.append(DrawingEntity(
                entity_id=self._entity_id("connection", connection.connection_id),
                kind="LWPOLYLINE",
                layer=self._cad_layer(connection.layer_id),
                geometry={"points": points, "closed": False},
                metadata={
                    "source_connection_id": connection.connection_id,
                    "source_endpoint": connection.source_endpoint.to_dict(),
                    "target_endpoint": connection.target_endpoint.to_dict(),
                    "source_terminal_anchor_offset_mm": source_offset,
                    "source_terminal_anchor_offset_mm_coordinate_system": "sld-symbol-instance-mm-vector",
                    "target_terminal_anchor_offset_mm": target_offset,
                    "target_terminal_anchor_offset_mm_coordinate_system": "sld-symbol-instance-mm-vector",
                    "route_ownership": connection.route.ownership,
                    "route_mode": connection.route.routing_mode,
                    "source_layer_id": connection.layer_id,
                    "source_layer_name": layer.name,
                },
            ))

        visible_annotations = tuple(
            block for block in document.annotation_blocks
            if block.visible and layers[block.layer_id].visible
        )
        if visible_annotations:
            identities = ", ".join(sorted(block.block_id for block in visible_annotations))
            raise RuntimeError(
                "Visible SLD annotation blocks require the Application-backed annotation "
                f"projection before export; unresolved blocks: {identities}."
            )

        return self._coordinate_transform.transform_entities(tuple(entities))

    def _symbol_entity(
        self, node: SLDNode, layer_name: str, definition: SymbolDefinition, profile: SymbolProfile
    ) -> DrawingEntity:
        presentation = node.presentation
        if not isinstance(presentation, SymbolBase):
            raise TypeError("SLD node presentation must be a SymbolBase.")
        base_x, base_y = definition.base_point
        base_offset = self._instance_vector(presentation, (base_x, base_y))
        anchor_offsets = {
            name: self._instance_vector(presentation, point)
            for name, point in definition.terminal_anchors.items()
        }
        metadata = {
            "source_node_id": node.node_id,
            "source_equipment_id": node.equipment_id,
            "source_layer_id": node.layer_id,
            "source_layer_name": layer_name,
            "symbol_profile": profile.value,
            "symbol_definition_id": definition.symbol_id,
            "symbol_definition_version": definition.definition_version,
            "symbol_definition_units": definition.units,
            "symbol_definition_base_point": definition.base_point,
            "symbol_source_units": definition.source_units,
            "symbol_unit_to_mm": definition.unit_to_mm,
            "symbol_unit_mapping_reference": definition.unit_mapping_reference,
            "symbol_terminal_anchors": {
                name: definition.terminal_anchors[name]
                for name in sorted(definition.terminal_anchors)
            },
            "symbol_terminal_anchor_coordinate_system": "symbol_local_mm",
            "symbol_terminal_anchor_offsets_mm": anchor_offsets,
            "symbol_terminal_anchor_offsets_coordinate_system": "sld-symbol-instance-mm-vector",
            "symbol_base_point_offset_mm": base_offset,
            "symbol_base_point_offset_coordinate_system": "sld-symbol-instance-mm-vector",
            "symbol_review_status": definition.review_status,
            "symbol_reviewer": definition.reviewer,
            "symbol_reviewed_on": definition.reviewed_on,
            "symbol_review_reference": definition.review_reference,
            "symbol_standard_reference": definition.standard_reference,
            "symbol_registry_schema_version": self._symbol_registry.schema_version,
            "symbol_catalogue_version": self._symbol_registry.catalogue_version,
            "symbol_registry_fingerprint": self._symbol_registry.fingerprint,
        }
        return DrawingEntity(
            entity_id=self._entity_id("node", node.node_id),
            kind="INSERT",
            layer=self._cad_layer(node.layer_id),
            geometry={
                "symbol_id": definition.symbol_id,
                "insert": (node.x, node.y),
                "scale": (presentation.scale, presentation.scale, 1.0),
                "rotation": presentation.rotation,
            },
            metadata=metadata,
        )

    def _endpoint_definition(self, node: SLDNode, endpoint: SLDEndpoint, profile: SymbolProfile):
        if not isinstance(endpoint, SLDEndpoint):
            raise TypeError("connection endpoints must be SLDEndpoint values.")
        if endpoint.node_id != node.node_id:
            raise RuntimeError("SLD endpoint node identity does not match its connection endpoint.")
        if not isinstance(node.presentation, SymbolBase):
            raise RuntimeError(f"SLD endpoint node {node.node_id!r} has no symbol presentation.")
        if endpoint.kind is SLDEndpointKind.EQUIPMENT:
            if endpoint.equipment_id != node.equipment_id:
                raise RuntimeError("SLD equipment endpoint identity does not match its node.")
        elif endpoint.kind is SLDEndpointKind.BUS:
            if endpoint.bus_id != node.equipment_id:
                raise RuntimeError("SLD bus endpoint identity does not match its node.")
        return self._resolve_definition(node.presentation, profile)

    def _resolve_definition(self, presentation: SymbolBase, profile: SymbolProfile) -> SymbolDefinition:
        mapped_symbol_id = self._symbol_id_mapping.get(presentation.definition_id)
        if mapped_symbol_id is None:
            raise RuntimeError(
                f"SLD symbol definition {presentation.definition_id!r} has no explicit DWG symbol mapping."
            )
        return self._symbol_registry.resolve(mapped_symbol_id, profile)

    def _terminal_offset(
        self,
        node: SLDNode,
        definition: SymbolDefinition,
        endpoint: SLDEndpoint,
    ) -> tuple[float, float]:
        anchor_name = (
            endpoint.terminal_role
            if endpoint.kind is SLDEndpointKind.EQUIPMENT
            else endpoint.attachment_id
        )
        if anchor_name not in definition.terminal_anchors:
            raise RuntimeError(
                f"Reviewed symbol {definition.symbol_id!r} has no terminal anchor "
                f"for endpoint {anchor_name!r}."
            )
        anchor_x, anchor_y = definition.terminal_anchors[anchor_name]
        if not isinstance(node.presentation, SymbolBase):
            raise TypeError("node presentation must be a SymbolBase.")
        # Route endpoints and the transform's symbol-anchor provenance are
        # both node-origin-relative. The block base-point offset is applied
        # separately to the INSERT coordinate.
        return self._instance_vector(node.presentation, (anchor_x, anchor_y))

    @staticmethod
    def _instance_vector(presentation: SymbolBase, vector: tuple[float, float]) -> tuple[float, float]:
        angle = radians(presentation.rotation)
        x = vector[0] * presentation.scale
        y = vector[1] * presentation.scale
        return (x * cos(angle) - y * sin(angle), x * sin(angle) + y * cos(angle))

    @staticmethod
    def _route_bends(
        routing_mode: str,
        authored: tuple[tuple[float, float], ...],
        source: tuple[float, float],
        target: tuple[float, float],
    ) -> tuple[tuple[float, float], ...]:
        if routing_mode == "direct":
            return tuple(authored)
        if routing_mode == "manual":
            return tuple(authored)
        if routing_mode != "orthogonal":
            raise ValueError(f"Unsupported SLD route mode {routing_mode!r}.")
        if not authored:
            if source[0] != target[0] and source[1] != target[1]:
                return ((target[0], source[1]),)
            return ()
        effective: list[tuple[float, float]] = []
        first = authored[0]
        if source[0] != first[0] and source[1] != first[1]:
            effective.append((first[0], source[1]))
        effective.extend(authored)
        last = authored[-1]
        if last[0] != target[0] and last[1] != target[1]:
            effective.append((target[0], last[1]))
        normalized: list[tuple[float, float]] = []
        for point in effective:
            if point != source and (not normalized or point != normalized[-1]):
                normalized.append(point)
        while normalized and normalized[-1] == target:
            normalized.pop()
        return tuple(normalized)

    @staticmethod
    def _cad_layer(source_layer_id: str) -> str:
        readable = re.sub(r"[^A-Za-z0-9]+", "_", source_layer_id).strip("_")[:40] or "DEFAULT"
        digest = sha256(source_layer_id.encode("utf-8")).hexdigest()[:8].upper()
        return f"GF_SLD_{readable}_{digest}"

    @staticmethod
    def _entity_id(kind: str, source_id: str) -> str:
        digest = sha256(source_id.encode("utf-8")).hexdigest()[:20]
        return f"sld_{kind}_{digest}"


__all__ = ["SLDDrawingSnapshotAdapter"]
