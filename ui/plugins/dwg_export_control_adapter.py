"""Application-backed Control/Ladder read-model adapter for DWG snapshots.

The adapter shares the canonical Control canvas placement/port geometry policy,
but never reads Qt graphics items or instantiates/evaluates Core logic. Every
Control component and port must map to a reviewed CAD symbol definition.
"""
from __future__ import annotations

from collections.abc import Mapping
from hashlib import sha256
from math import isclose
from types import MappingProxyType

from core.application.services.control_service import (
    ControlComponentReadModel,
    ControlProgramReadModel,
    LadderRungReadModel,
)
from plugins.dwg_export.application_adapter import ApplicationDrawingSnapshotAdapter
from plugins.dwg_export.control_coordinate_transform import ControlCoordinateTransform
from plugins.dwg_export.drawing_plan import DrawingEntity, SymbolProfile
from plugins.dwg_export.source_snapshot import ApplicationDrawingSnapshot
from plugins.dwg_export.symbol_registry import SymbolDefinition, SymbolRegistry
from ui.control.ladder.ladder_geometry import LadderGeometryPolicy


class ControlDrawingSnapshotAdapter:
    """Translate the immutable Application Control program into CAD primitives.

    Symbol mappings are explicit from Control component type to reviewed DWG
    symbol ID. Each symbol's terminal anchors must be named exactly
    input:<port-name> and output:<port-name>. No component shape or port
    location is inferred when the reviewed definition lacks an anchor.
    """

    def __init__(
        self,
        application_adapter: ApplicationDrawingSnapshotAdapter,
        *,
        coordinate_transform: ControlCoordinateTransform,
        symbol_registry: SymbolRegistry,
        component_symbol_mapping: Mapping[str, str],
    ) -> None:
        if not isinstance(application_adapter, ApplicationDrawingSnapshotAdapter):
            raise TypeError("application_adapter must be an ApplicationDrawingSnapshotAdapter.")
        if not isinstance(coordinate_transform, ControlCoordinateTransform):
            raise TypeError("coordinate_transform must be a reviewed ControlCoordinateTransform.")
        if not isinstance(symbol_registry, SymbolRegistry):
            raise TypeError("symbol_registry must be a SymbolRegistry.")
        if not isinstance(component_symbol_mapping, Mapping) or not component_symbol_mapping:
            raise TypeError("component_symbol_mapping must be a non-empty mapping.")
        normalized: dict[str, str] = {}
        for component_type, symbol_id in component_symbol_mapping.items():
            if not isinstance(component_type, str) or not component_type.strip():
                raise ValueError("Control component mapping keys must be non-empty strings.")
            if not isinstance(symbol_id, str) or not symbol_id.strip():
                raise ValueError("DWG symbol mapping values must be non-empty strings.")
            normalized[component_type.strip()] = symbol_id.strip()
        if len(normalized) != len(component_symbol_mapping):
            raise ValueError("component_symbol_mapping contains duplicate normalized component types.")
        self._application_adapter = application_adapter
        self._coordinate_transform = coordinate_transform
        self._symbol_registry = symbol_registry
        self._component_symbol_mapping = MappingProxyType(normalized)

    def capture(self, *, symbol_profile: SymbolProfile) -> ApplicationDrawingSnapshot:
        """Capture the active project's Control program through Application.read_control()."""
        try:
            profile = symbol_profile if isinstance(symbol_profile, SymbolProfile) else SymbolProfile(symbol_profile)
        except (TypeError, ValueError) as exc:
            raise ValueError("symbol_profile must be ansi_ieee or iec_60617.") from exc
        return self._application_adapter.capture_control(
            drawing_types=("control",),
            symbol_profile=profile,
            entity_builder=lambda read_model: self._build_entities(read_model, profile),
        )

    def _build_entities(
        self,
        read_model: ControlProgramReadModel,
        profile: SymbolProfile,
    ) -> tuple[DrawingEntity, ...]:
        if not read_model.rungs:
            raise RuntimeError("The active Control program has no ladder rungs to export.")
        if not read_model.components:
            raise RuntimeError("The active Control program has no components to export.")

        rungs_by_id = {rung.rung_id: rung for rung in read_model.rungs}
        if len(rungs_by_id) != len(read_model.rungs):
            raise RuntimeError("Control program contains duplicate rung identities.")
        if len({rung.order for rung in read_model.rungs}) != len(read_model.rungs):
            raise RuntimeError("Control program contains duplicate rung order values.")
        if any(isinstance(rung.order, bool) or not isinstance(rung.order, int) or rung.order < 0 for rung in read_model.rungs):
            raise RuntimeError("Control program contains an invalid rung order.")
        components_by_id = {component.component_id: component for component in read_model.components}
        if len(components_by_id) != len(read_model.components):
            raise RuntimeError("Control program contains duplicate component identities.")
        for rung in read_model.rungs:
            missing_components = sorted(set(rung.component_ids) - set(components_by_id))
            if missing_components:
                raise RuntimeError(
                    f"Control rung {rung.rung_id!r} references absent components: "
                    + ", ".join(missing_components)
                )

        locations: dict[str, tuple[LadderRungReadModel, int]] = {}
        definitions: dict[str, SymbolDefinition] = {}
        entities: list[DrawingEntity] = []

        for component in sorted(read_model.components, key=lambda item: item.component_id):
            rung = self._resolve_rung(component, read_model.rungs)
            position = component.position
            if position is None:
                position = rung.positions.get(component.component_id)
            if isinstance(position, bool) or not isinstance(position, int) or position < 0:
                raise RuntimeError(
                    f"Control component {component.component_id!r} has no valid persisted ladder position."
                )
            locations[component.component_id] = (rung, position)
            definition = self._resolve_definition(component.component_type, profile)
            self._validate_component_anchors(component, definition)
            definitions[component.component_id] = definition
            entities.extend(self._component_entities(component, rung, position, definition, profile))

        max_order = max(rung.order for rung in read_model.rungs)
        top_y = LadderGeometryPolicy.rung_line_y(0) - 26.0
        bottom_y = LadderGeometryPolicy.rung_line_y(max_order) + 26.0
        entities.extend((
            self._line_entity("left_rail", (0.0, top_y), (0.0, bottom_y), "GF_CTRL_RAIL"),
            self._line_entity("right_rail", (900.0, top_y), (900.0, bottom_y), "GF_CTRL_RAIL"),
        ))

        for rung in sorted(read_model.rungs, key=lambda item: item.order):
            y = LadderGeometryPolicy.rung_line_y(rung.order)
            layer = "GF_CTRL_RUNG_ENABLED" if rung.enabled else "GF_CTRL_RUNG_DISABLED"
            entities.append(self._line_entity(
                f"rung:{rung.rung_id}", (0.0, y), (900.0, y), layer,
                metadata={"source_rung_id": rung.rung_id, "rung_order": rung.order, "enabled": rung.enabled},
            ))
            entities.append(DrawingEntity(
                entity_id=self._entity_id("rung_label", rung.rung_id),
                kind="TEXT",
                layer="GF_CTRL_TEXT",
                geometry={
                    "text": f"Rung {rung.order + 1:03d}",
                    "insert": (-80.0, y - 14.0),
                    "height": 2.5,
                },
                metadata={"source_rung_id": rung.rung_id, "rung_order": rung.order},
            ))

        for connection in read_model.connections:
            source = components_by_id.get(connection.source_component)
            target = components_by_id.get(connection.target_component)
            if source is None or target is None:
                raise RuntimeError(
                    "Control connection references a component absent from the active read model."
                )
            source_definition = definitions[source.component_id]
            target_definition = definitions[target.component_id]
            if connection.source_output not in source.outputs:
                raise RuntimeError(
                    f"Control connection references unknown output {connection.source_output!r} "
                    f"on {source.component_id!r}."
                )
            if connection.target_input not in target.inputs:
                raise RuntimeError(
                    f"Control connection references unknown input {connection.target_input!r} "
                    f"on {target.component_id!r}."
                )
            source_anchor = source_definition.terminal_anchors[f"output:{connection.source_output}"]
            target_anchor = target_definition.terminal_anchors[f"input:{connection.target_input}"]
            source_rung, source_position = locations[source.component_id]
            target_rung, target_position = locations[target.component_id]
            source_origin = (
                LadderGeometryPolicy.component_x(source_position),
                LadderGeometryPolicy.rung_y(source_rung.order),
            )
            target_origin = (
                LadderGeometryPolicy.component_x(target_position),
                LadderGeometryPolicy.rung_y(target_rung.order),
            )
            start = (source_origin[0] + source_anchor[0], source_origin[1] + source_anchor[1])
            end = (target_origin[0] + target_anchor[0], target_origin[1] + target_anchor[1])
            if start == end:
                raise RuntimeError("Control connection resolves to a zero-length CAD line.")
            entities.append(self._line_entity(
                f"connection:{connection.source_component}:{connection.source_output}:"
                f"{connection.target_component}:{connection.target_input}",
                start,
                end,
                "GF_CTRL_CONNECTION",
                metadata={
                    "source_component_id": connection.source_component,
                    "source_output": connection.source_output,
                    "target_component_id": connection.target_component,
                    "target_input": connection.target_input,
                    "source_program_id": read_model.program_id,
                },
            ))

        return self._coordinate_transform.transform_entities(tuple(entities))

    @staticmethod
    def _resolve_rung(
        component: ControlComponentReadModel,
        rungs: tuple[LadderRungReadModel, ...],
    ) -> LadderRungReadModel:
        if component.rung_id is not None:
            rung = next((item for item in rungs if item.rung_id == component.rung_id), None)
            if rung is not None:
                return rung
        matches = tuple(item for item in rungs if component.component_id in item.component_ids)
        if len(matches) != 1:
            raise RuntimeError(
                f"Control component {component.component_id!r} does not resolve to exactly one ladder rung."
            )
        return matches[0]

    def _resolve_definition(self, component_type: str, profile: SymbolProfile) -> SymbolDefinition:
        symbol_id = self._component_symbol_mapping.get(component_type)
        if symbol_id is None:
            raise RuntimeError(
                f"Control component type {component_type!r} has no explicit reviewed DWG symbol mapping."
            )
        return self._symbol_registry.resolve(symbol_id, profile)

    @staticmethod
    def _validate_component_anchors(
        component: ControlComponentReadModel,
        definition: SymbolDefinition,
    ) -> None:
        required = {
            *(f"input:{name}" for name in component.inputs),
            *(f"output:{name}" for name in component.outputs),
        }
        missing = sorted(required - set(definition.terminal_anchors))
        if missing:
            raise RuntimeError(
                f"Reviewed Control symbol {definition.symbol_id!r} lacks port anchors: "
                + ", ".join(missing)
            )
        expected_ports = {
            **{
                f"input:{name}": (
                    0.0,
                    LadderGeometryPolicy.port_local_y(index, len(component.inputs)),
                )
                for index, name in enumerate(component.inputs)
            },
            **{
                f"output:{name}": (
                    LadderGeometryPolicy.COMPONENT_WIDTH,
                    LadderGeometryPolicy.port_local_y(index, len(component.outputs)),
                )
                for index, name in enumerate(component.outputs)
            },
        }
        for port_name, expected in expected_ports.items():
            actual = definition.terminal_anchors[port_name]
            if not (
                isclose(float(actual[0]), expected[0], rel_tol=0.0, abs_tol=1e-6)
                and isclose(float(actual[1]), expected[1], rel_tol=0.0, abs_tol=1e-6)
            ):
                raise RuntimeError(
                    f"Reviewed Control symbol {definition.symbol_id!r} port {port_name!r} "
                    f"does not match canonical ControlCanvas port geometry {expected!r}."
                )

    def _component_entities(
        self,
        component: ControlComponentReadModel,
        rung: LadderRungReadModel,
        position: int,
        definition: SymbolDefinition,
        profile: SymbolProfile,
    ) -> tuple[DrawingEntity, ...]:
        x = LadderGeometryPolicy.component_x(position)
        y = LadderGeometryPolicy.rung_y(rung.order)
        base_x, base_y = definition.base_point
        component_layer = "GF_CTRL_COMPONENT" if rung.enabled else "GF_CTRL_COMPONENT_DISABLED"
        metadata = self._symbol_metadata(definition, profile)
        metadata.update({
            "source_component_id": component.component_id,
            "source_component_type": component.component_type,
            "source_rung_id": rung.rung_id,
            "source_rung_order": rung.order,
            "source_ladder_position": position,
            "rung_enabled": rung.enabled,
        })
        insert = DrawingEntity(
            entity_id=self._entity_id("component", component.component_id),
            kind="INSERT",
            layer=component_layer,
            geometry={
                "symbol_id": definition.symbol_id,
                "insert": (x + base_x, y + base_y),
                "scale": (1.0, 1.0, 1.0),
                "rotation": 0.0,
            },
            metadata=metadata,
        )
        labels = (
            DrawingEntity(
                entity_id=self._entity_id("component_id", component.component_id),
                kind="TEXT",
                layer="GF_CTRL_TEXT",
                geometry={"text": component.component_id, "insert": (x + 4.0, y + 4.0), "height": 2.5},
                metadata={"source_component_id": component.component_id, "label_kind": "identity"},
            ),
            DrawingEntity(
                entity_id=self._entity_id("component_type", component.component_id),
                kind="TEXT",
                layer="GF_CTRL_TEXT",
                geometry={"text": component.component_type, "insert": (x + 4.0, y + 20.0), "height": 2.5},
                metadata={"source_component_id": component.component_id, "label_kind": "component_type"},
            ),
        )
        return (insert, *labels)

    def _symbol_metadata(self, definition: SymbolDefinition, profile: SymbolProfile) -> dict[str, object]:
        base_x, base_y = definition.base_point
        return {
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
            "symbol_terminal_anchor_offsets_mm": {
                name: (point[0] - base_x, point[1] - base_y)
                for name, point in definition.terminal_anchors.items()
            },
            "symbol_review_status": definition.review_status,
            "symbol_reviewer": definition.reviewer,
            "symbol_reviewed_on": definition.reviewed_on,
            "symbol_review_reference": definition.review_reference,
            "symbol_standard_reference": definition.standard_reference,
            "symbol_registry_schema_version": self._symbol_registry.schema_version,
            "symbol_catalogue_version": self._symbol_registry.catalogue_version,
            "symbol_registry_fingerprint": self._symbol_registry.fingerprint,
        }

    def _line_entity(
        self,
        source_id: str,
        start: tuple[float, float],
        end: tuple[float, float],
        layer: str,
        *,
        metadata: Mapping[str, object] | None = None,
    ) -> DrawingEntity:
        return DrawingEntity(
            entity_id=self._entity_id("line", source_id),
            kind="LINE",
            layer=layer,
            geometry={"start": start, "end": end},
            metadata=dict(metadata or {}),
        )

    @staticmethod
    def _entity_id(kind: str, source_id: str) -> str:
        digest = sha256(source_id.encode("utf-8")).hexdigest()[:20]
        return f"control_{kind}_{digest}"


__all__ = ["ControlDrawingSnapshotAdapter"]
