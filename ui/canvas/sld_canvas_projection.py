# ============================================================
# File: ui/canvas/sld_canvas_projection.py
# GridForge V2 — SLD Canvas Projection Boundary
# Author: Subhendu Mishra
# ============================================================
"""Translate the presentation-owned SLD model into canvas render input.

This boundary deliberately sits between SLD document structure and Canvas
rendering. It consumes only SLD data and produces immutable, renderer-neutral
snapshots. It never receives Core electrical objects and never mutates the
SLD document or the Core network.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from time import perf_counter
from math import isfinite
from types import MappingProxyType
from typing import Any, Callable, Mapping

from core.application.read_models import (
    ElementReadModel,
    MeasurementChannelConfigurationReadModel,
    MeasurementChannelReadModel,
    StudyResultReadModel,
)

from ui.equipment.symbol.symbol_base import SymbolBase
from ui.sld.sld_model import SLDAnnotationBlock, SLDConnection, SLDModel, SLDNode, SLDEndpoint, SLDRoute, SLDPresentationLayer
from ui.sld.instrumentation_wiring_projection import SLDInstrumentationWiringProjection
from ui.canvas.draft_sld_projection import DraftSLDCanvasSnapshot
from core.network.phase_domain_conductor_network import PhaseDomainConductorNetwork
from ui.phase_domain.phase_domain_sld_projection import PhaseDomainCanvasOverlay, PhaseDomainSLDProjection


def _freeze_projection_value(value: Any) -> Any:
    """Detach supported property containers without coercing authored values."""
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_projection_value(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_projection_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_projection_value(item) for item in value)
    return value

def format_engineering_display_value(value: Any) -> str:
    """Format a source value for SLD display without unit conversion or rounding."""
    if isinstance(value, bool): return str(value)
    if isinstance(value, int): return f"{value:,}"
    if isinstance(value, float):
        if not isfinite(value): return str(value)
        try: return format(Decimal(str(value)), ",f")
        except InvalidOperation: return str(value)
    if isinstance(value, Decimal): return format(value, ",f") if value.is_finite() else str(value)
    return str(value)

@dataclass(frozen=True, slots=True)
class SLDCanvasNode:
    """Renderer-neutral visual input for one SLD node."""

    node_id: str
    equipment_id: str | None
    x: float
    y: float
    properties: Mapping[str, Any]
    presentation: SymbolBase | None = None
    read_model: ElementReadModel | None = None
    layer_id: str = "default"
    layer_visible: bool = True
    layer_opacity: float = 1.0
    layer_order: int = 0
    layer_locked: bool = False


@dataclass(frozen=True, slots=True)
class SLDCanvasConnection:
    """Renderer-neutral visual input for one semantic SLD connection."""

    connection_id: str
    source_node_id: str
    target_node_id: str
    source_endpoint: SLDEndpoint | None
    target_endpoint: SLDEndpoint | None
    route: SLDRoute
    connection_kind: str | None
    presentation_owner: str | None
    projection_source: str | None
    properties: Mapping[str, Any]
    layer_id: str = "default"
    layer_visible: bool = True
    layer_opacity: float = 1.0
    layer_order: int = 0
    layer_locked: bool = False


@dataclass(frozen=True, slots=True)
class SLDCanvasAnnotation:
    """Resolved presentation text sourced only from an Application read model."""

    block_id: str
    node_id: str
    x: float
    y: float
    text: str
    visible: bool
    layer_id: str = "default"
    layer_visible: bool = True
    layer_opacity: float = 1.0
    layer_order: int = 0
    layer_locked: bool = False
    priority: int = 100
    selection_kind: str | None = None
    layout_identity: str | None = None
    anchor_x: float | None = None
    anchor_y: float | None = None


@dataclass(frozen=True, slots=True)
class SLDCanvasSnapshot:
    """Immutable canvas projection of one SLD document model."""

    nodes: tuple[SLDCanvasNode, ...]
    connections: tuple[SLDCanvasConnection, ...]
    annotations: tuple[SLDCanvasAnnotation, ...] = ()
    physical_wiring_diagnostics: tuple[str, ...] = ()
    phase_domain_overlay: PhaseDomainCanvasOverlay | None = None


@dataclass(frozen=True, slots=True)
class CompositeSLDCanvasSnapshot:
    """Complete visible SLD canvas state: committed plus uncommitted DraftNetwork presentation."""

    committed: SLDCanvasSnapshot
    draft: DraftSLDCanvasSnapshot

    def __post_init__(self) -> None:
        object.__setattr__(self, "committed", self.committed)
        object.__setattr__(self, "draft", self.draft)


class SLDCanvasProjection:
    """Create renderer-neutral canvas input from an SLDModel and current read projections."""

    def __init__(
        self,
        read_model_provider: Callable[[str], ElementReadModel | None] | None = None,
        *,
        measurement_configuration_provider: Callable[[], tuple[MeasurementChannelConfigurationReadModel, ...]] | None = None,
        measurement_read_model_provider: Callable[[str], MeasurementChannelReadModel | None] | None = None,
    ) -> None:
        if read_model_provider is not None and not callable(read_model_provider):
            raise TypeError("read_model_provider must be callable or None.")
        if measurement_configuration_provider is not None and not callable(measurement_configuration_provider):
            raise TypeError("measurement_configuration_provider must be callable or None.")
        if measurement_read_model_provider is not None and not callable(measurement_read_model_provider):
            raise TypeError("measurement_read_model_provider must be callable or None.")
        if (measurement_configuration_provider is None) != (measurement_read_model_provider is None):
            raise ValueError("Measurement configuration and live read-model providers must be supplied together.")
        self._read_model_provider = read_model_provider
        self._measurement_configuration_provider = measurement_configuration_provider
        self._measurement_read_model_provider = measurement_read_model_provider
        self._study_result: StudyResultReadModel | None = None
        self._last_project_metrics: dict[str, object] = {}

    @property
    def last_project_metrics(self) -> dict[str, object]:
        """Return a defensive copy of the latest successful SLD snapshot projection metrics."""
        return dict(self._last_project_metrics)

    def set_study_result(self, result: StudyResultReadModel | None) -> bool:
        """Set the selected Application result and report whether the canvas must refresh."""
        if result is not None and not isinstance(result, StudyResultReadModel):
            raise TypeError("result must be a StudyResultReadModel or None")
        previous = self._study_result
        self._study_result = result
        if previous is None or result is None:
            return previous is not result
        return not (
            previous.study_id == result.study_id
            and previous.source_revision == result.source_revision
            and previous.status == result.status
            and previous.current == result.current
            and previous.study_type == result.study_type
            and previous.value is result.value
        )

    def project(
        self,
        model: SLDModel,
        annotation_blocks: tuple[SLDAnnotationBlock, ...] | list[SLDAnnotationBlock] = (),
        layers: tuple[SLDPresentationLayer, ...] | list[SLDPresentationLayer] = (),
        instrumentation_wiring: SLDInstrumentationWiringProjection | None = None,
        terminal_block_layouts: Mapping[str, Mapping[str, Any]] | None = None,
        phase_domain_graph: PhaseDomainConductorNetwork | None = None,
    ) -> SLDCanvasSnapshot:
        """Project SLD structure and resolve annotation values from Application read models."""
        if not isinstance(model, SLDModel):
            raise TypeError("model must be an SLDModel.")
        if terminal_block_layouts is None:
            terminal_block_layouts = {}
        if not isinstance(terminal_block_layouts, Mapping):
            raise TypeError("terminal_block_layouts must be a mapping or None.")
        normalized_terminal_layouts: dict[str, dict[str, Any]] = {}
        for block_id, layout in terminal_block_layouts.items():
            if not isinstance(block_id, str) or not block_id or block_id != block_id.strip():
                raise ValueError("Terminal-block layout keys must be canonical non-empty IDs.")
            if not isinstance(layout, Mapping):
                raise TypeError("Terminal-block layout entries must be mappings.")
            offset_x = layout.get("offset_x", 70.0)
            offset_y = layout.get("offset_y", 60.0)
            visible = layout.get("visible", True)
            if (
                isinstance(offset_x, bool) or not isinstance(offset_x, (int, float))
                or not isfinite(float(offset_x))
                or isinstance(offset_y, bool) or not isinstance(offset_y, (int, float))
                or not isfinite(float(offset_y))
            ):
                raise ValueError("Terminal-block layout offsets must be finite numbers.")
            if not isinstance(visible, bool):
                raise ValueError("Terminal-block layout visibility must be boolean.")
            normalized_terminal_layouts[block_id] = {
                "offset_x": float(offset_x),
                "offset_y": float(offset_y),
                "visible": visible,
            }
        project_started = perf_counter()
        if instrumentation_wiring is not None and not isinstance(instrumentation_wiring, SLDInstrumentationWiringProjection):
            raise TypeError("instrumentation_wiring must be an SLDInstrumentationWiringProjection or None.")
        if phase_domain_graph is not None and not isinstance(phase_domain_graph, PhaseDomainConductorNetwork):
            raise TypeError("phase_domain_graph must be an Application-provided PhaseDomainConductorNetwork or None.")
        phase_domain_overlay = (
            PhaseDomainSLDProjection.project(phase_domain_graph, model.nodes)
            if phase_domain_graph is not None else None
        )
        layer_by_id = {layer.layer_id: layer for layer in layers}
        # The SLD document contract always includes a default presentation
        # layer. Standalone projections may receive only the explicitly
        # supplied custom layers, so retain those and synthesize the implicit
        # default instead of treating a non-empty custom registry as complete.
        layer_by_id.setdefault("default", SLDPresentationLayer("default", "Default"))
        nodes = tuple(self._project_node(node, self._require_layer(layer_by_id, node.layer_id)) for node in model.nodes)
        connections = tuple(self._project_connection(connection, self._require_layer(layer_by_id, connection.layer_id)) for connection in model.connections)
        physical_diagnostics: tuple[str, ...] = ()
        physical_connection_count = 0
        if instrumentation_wiring is not None:
            if "default" not in layer_by_id:
                raise ValueError("Physical instrumentation wiring requires the SLD default presentation layer.")
            physical_connections = []
            diagnostics = []
            occupied_connection_ids = {item.connection_id for item in model.connections}
            projected_connection_ids: set[str] = set()
            for record in instrumentation_wiring.records:
                diagnostics.extend(
                    f"{record.carrier_kind} {record.carrier_tag}: {message}"
                    for message in record.diagnostics
                )
                for segment in record.segments:
                    if segment.projection_id in occupied_connection_ids or segment.projection_id in projected_connection_ids:
                        diagnostics.append(
                            f"{record.carrier_kind} {record.carrier_tag}: transient projection identity "
                            f"{segment.projection_id!r} collides with another SLD connection."
                        )
                        continue
                    projected_connection_ids.add(segment.projection_id)
                    physical_connections.append(SLDCanvasConnection(
                        connection_id=segment.projection_id,
                        source_node_id=segment.source.node_id,
                        target_node_id=segment.target.node_id,
                        source_endpoint=segment.source,
                        target_endpoint=segment.target,
                        route=segment.route,
                        connection_kind="instrumentation",
                        presentation_owner="application_projection",
                        projection_source="instrumentation_wiring",
                        properties=MappingProxyType({
                            "carrier_kind": segment.carrier_kind,
                            "carrier_id": segment.carrier_id,
                            "carrier_tag": segment.carrier_tag,
                            "conductor_role": segment.conductor_role,
                            "segment_index": segment.segment_index,
                            "cable_id": segment.cable_id,
                            "cable_tag": segment.cable_tag,
                            "core_id": segment.core_id,
                            "core_number": segment.core_number,
                            "signal_tags": segment.signal_tags,
                            "signal_ids": segment.signal_ids,
                            "source_terminal_point_id": segment.source.terminal_point_id,
                            "target_terminal_point_id": segment.target.terminal_point_id,
                        }),
                        layer_id="default",
                        layer_visible=layer_by_id["default"].visible,
                        layer_opacity=layer_by_id["default"].opacity,
                        layer_order=layer_by_id["default"].order,
                        layer_locked=layer_by_id["default"].locked,
                    ))
            for block in instrumentation_wiring.terminal_blocks:
                diagnostics.extend(block.diagnostics)
                if block.panel_node_id is not None and not any(
                    node.node_id == block.panel_node_id for node in nodes
                ):
                    diagnostics.append(
                        f"Terminal block {block.tag}: panel SLD node "
                        f"{block.panel_node_id} is absent from the projected snapshot."
                    )
            connections += tuple(physical_connections)
            physical_connection_count = len(physical_connections)
            physical_diagnostics = tuple(diagnostics)
        nodes_by_id = {node.node_id: node for node in nodes}
        annotations = tuple(self._project_annotation(block, nodes_by_id, self._require_layer(layer_by_id, block.layer_id)) for block in annotation_blocks)
        annotations += self._project_study_result_annotations(nodes, self._study_result)
        annotations += self._project_live_measurement_annotations(nodes)
        annotations += self._project_nameplate_annotations(nodes)
        if instrumentation_wiring is not None:
            occupied_annotation_ids = {item.block_id for item in annotations}
            terminal_annotations = []
            terminal_row_offset = 0.0
            for block in instrumentation_wiring.terminal_blocks:
                panel_node = nodes_by_id.get(block.panel_node_id) if block.panel_node_id else None
                if panel_node is None or not block.complete:
                    continue
                block_annotation_id = f"__gf_terminal_block__:{block.id}"
                point_annotation_ids = tuple(
                    f"__gf_terminal_point__:{point.id}" for point in block.terminal_points
                )
                candidate_ids = (block_annotation_id, *point_annotation_ids)
                collisions = tuple(value for value in candidate_ids if value in occupied_annotation_ids)
                if collisions:
                    physical_diagnostics += (
                        f"Terminal block {block.tag}: transient annotation identity "
                        f"{collisions[0]!r} collides with an authored SLD annotation.",
                    )
                    continue
                layout = normalized_terminal_layouts.get(block.id, {})
                layout_x = layout.get("offset_x", 70.0)
                layout_y = layout.get("offset_y", 60.0 + terminal_row_offset)
                layout_visible = layout.get("visible", True)
                terminal_annotations.append(SLDCanvasAnnotation(
                    block_id=block_annotation_id,
                    node_id=panel_node.node_id,
                    x=panel_node.x + layout_x,
                    y=panel_node.y + layout_y,
                    text=f"{block.tag} — {block.location}",
                    visible=layout_visible,
                    layer_id=panel_node.layer_id,
                    layer_visible=panel_node.layer_visible,
                    layer_opacity=panel_node.layer_opacity,
                    layer_order=panel_node.layer_order,
                    layer_locked=panel_node.layer_locked,
                    priority=25,
                    selection_kind="terminal_block",
                    layout_identity=block.id,
                    anchor_x=panel_node.x,
                    anchor_y=panel_node.y,
                ))
                for point_index, point in enumerate(block.terminal_points):
                    point_text = (
                        f"{point.terminal_number}: {point.designation}"
                        + (f" ({point.manufacturer_designation})" if point.manufacturer_designation else "")
                        + f" — {point.function}"
                    )
                    terminal_annotations.append(SLDCanvasAnnotation(
                        block_id=f"__gf_terminal_point__:{point.id}",
                        node_id=panel_node.node_id,
                        x=panel_node.x + layout_x,
                        y=panel_node.y + layout_y + 18.0 + (point_index * 16.0),
                        text=point_text,
                        visible=layout_visible,
                        layer_id=panel_node.layer_id,
                        layer_visible=panel_node.layer_visible,
                        layer_opacity=panel_node.layer_opacity,
                        layer_order=panel_node.layer_order,
                        layer_locked=panel_node.layer_locked,
                        priority=26,
                        selection_kind="terminal_point",
                    ))
                occupied_annotation_ids.update(candidate_ids)
                terminal_row_offset += 24.0 + (len(block.terminal_points) * 16.0)
            annotations += tuple(terminal_annotations)
        snapshot = SLDCanvasSnapshot(
            nodes=nodes, connections=connections, annotations=annotations,
            physical_wiring_diagnostics=physical_diagnostics,
            phase_domain_overlay=phase_domain_overlay,
        )
        self._last_project_metrics = {
            "node_count": len(snapshot.nodes),
            "connection_count": len(snapshot.connections),
            "annotation_count": len(snapshot.annotations),
            "physical_wiring_connection_count": physical_connection_count,
            "physical_wiring_diagnostic_count": len(physical_diagnostics),
            "phase_domain_overlay_node_count": 0 if phase_domain_overlay is None else len(phase_domain_overlay.nodes),
            "phase_domain_overlay_segment_count": 0 if phase_domain_overlay is None else len(phase_domain_overlay.segments),
            "phase_domain_overlay_diagnostic_count": 0 if phase_domain_overlay is None else len(phase_domain_overlay.diagnostics),
            "layer_count": len(layer_by_id),
            "project_seconds": max(0.0, perf_counter() - project_started),
        }
        return snapshot

    @staticmethod
    def _require_layer(layers: Mapping[str, SLDPresentationLayer], layer_id: str) -> SLDPresentationLayer:
        try:
            return layers[layer_id]
        except KeyError as exc:
            raise ValueError("SLD projection references an unknown presentation layer: " + str(layer_id)) from exc

    @staticmethod
    def _project_annotation(
        block: SLDAnnotationBlock,
        nodes_by_id: Mapping[str, SLDCanvasNode],
        layer: SLDPresentationLayer,
    ) -> SLDCanvasAnnotation:
        if not isinstance(block, SLDAnnotationBlock):
            raise TypeError("annotation_blocks must contain SLDAnnotationBlock values.")
        node = nodes_by_id.get(block.node_id)
        if node is None:
            raise ValueError("Annotation block references an absent SLD node: " + block.node_id)
        read_model = node.read_model
        lines: list[str] = []
        if read_model is not None:
            for field in block.fields:
                if field == "identity":
                    value, label = read_model.object_id, "ID"
                elif field == "type":
                    value, label = read_model.element_type, "Type"
                elif field.startswith("label:"):
                    label = field[6:]
                    value = read_model.labels.get(label)
                elif field.startswith("attribute:"):
                    label = field[10:]
                    value = read_model.attributes.get(label)
                elif field.startswith("parameter:"):
                    label = field[10:]
                    parameter = next(
                        (item for item in read_model.engineering_parameters if item.parameter_id == label),
                        None,
                    )
                    value = None if parameter is None else parameter.value
                    if parameter is not None and parameter.unit and value is not None:
                        value = f"{format_engineering_display_value(value)} {parameter.unit.strip()}"
                else:
                    continue
                if value is not None:
                    lines.append(f"{label}: {format_engineering_display_value(value)}")
        return SLDCanvasAnnotation(
            block_id=block.block_id,
            node_id=block.node_id,
            x=node.x + block.offset_x,
            y=node.y + block.offset_y,
            text="\n".join(lines),
            visible=block.visible and bool(lines),
            layer_id=layer.layer_id, layer_visible=layer.visible, layer_opacity=layer.opacity,
            layer_order=layer.order, layer_locked=layer.locked,
            priority=SLDCanvasProjection._annotation_priority(block.fields),
        )

    @staticmethod
    def _annotation_priority(fields: tuple[str, ...]) -> int:
        """Return deterministic display priority without changing authored fields."""
        priorities = {
            "identity": 0,
            "type": 10,
        }
        values = [
            priorities.get(field, 20 if field.startswith("parameter:") else
                           30 if field.startswith("label:") else
                           40 if field.startswith("attribute:") else 50)
            for field in fields
        ]
        return min(values, default=100)

    @staticmethod
    def _project_study_result_annotations(
        nodes: tuple[SLDCanvasNode, ...],
        result: StudyResultReadModel | None,
    ) -> tuple[SLDCanvasAnnotation, ...]:
        """Overlay current successful power-flow voltages without changing the SLD document."""
        if (
            result is None
            or result.status != "completed"
            or not result.current
            or result.study_type != "power_flow"
        ):
            return ()

        value = result.value
        numerical_result = getattr(value, "numerical_result", value)
        if not bool(getattr(numerical_result, "success", False)):
            return ()

        engineering_buses = tuple(getattr(value, "buses", ()))
        if engineering_buses:
            result_rows = tuple(
                (
                    getattr(bus, "bus_id", None),
                    getattr(bus, "voltage_pu", None),
                    getattr(bus, "angle_deg", None),
                )
                for bus in engineering_buses
            )
        else:
            bus_ids = tuple(getattr(numerical_result, "bus_ids", ()))
            magnitudes = tuple(getattr(numerical_result, "voltage_magnitudes", ()))
            angles = tuple(getattr(numerical_result, "voltage_angles", ()))
            if not bus_ids or len(bus_ids) != len(magnitudes) or len(bus_ids) != len(angles):
                return ()
            result_rows = tuple(zip(bus_ids, magnitudes, angles))

        nodes_by_bus_id = {
            node.equipment_id: node
            for node in nodes
            if node.equipment_id
            and node.read_model is not None
            and str(node.read_model.element_type).strip().lower() == "bus"
        }
        overlays: list[SLDCanvasAnnotation] = []
        for bus_id, magnitude, angle in result_rows:
            if bus_id is None or magnitude is None or angle is None:
                continue
            try:
                magnitude_value = float(magnitude)
                angle_value = float(angle)
            except (TypeError, ValueError):
                continue
            node = nodes_by_bus_id.get(str(bus_id))
            if node is None:
                continue
            overlays.append(
                SLDCanvasAnnotation(
                    block_id=f"__study_result__:{result.study_id}:{node.node_id}",
                    node_id=node.node_id,
                    x=node.x + 70.0,
                    y=node.y + 20.0,
                    text=f"Study V: {magnitude_value:.5f} pu\nAngle: {angle_value:.3f} deg",
                    visible=True,
                    layer_id="default", layer_visible=True, layer_opacity=1.0, layer_order=0, layer_locked=False,
                    priority=15,
                )
            )
        return tuple(overlays)

    def _project_live_measurement_annotations(
        self,
        nodes: tuple[SLDCanvasNode, ...],
    ) -> tuple[SLDCanvasAnnotation, ...]:
        """Project only qualified, current live samples with explicit endpoint mapping."""
        if self._measurement_configuration_provider is None or self._measurement_read_model_provider is None:
            return ()
        try:
            configurations = tuple(self._measurement_configuration_provider())
        except Exception:
            return ()
        nodes_by_equipment_id = {
            str(node.equipment_id): node
            for node in nodes
            if node.equipment_id is not None
        }
        overlays: list[SLDCanvasAnnotation] = []
        signal_labels = {
            "FREQUENCY": "Frequency",
            "VOLTAGE": "Voltage",
            "CURRENT": "Current",
            "POWER": "Power",
            "PHASE_ANGLE": "Phase angle",
        }
        for configuration in configurations:
            if not isinstance(configuration, MeasurementChannelConfigurationReadModel):
                continue
            reference = configuration.source_terminal_reference
            if not isinstance(reference, Mapping):
                continue
            endpoint = reference.get("endpoint", reference)
            if not isinstance(endpoint, Mapping):
                continue
            equipment_id = endpoint.get("object_id")
            if not isinstance(equipment_id, str) or not equipment_id:
                continue
            node = nodes_by_equipment_id.get(equipment_id)
            if node is None:
                continue
            try:
                sample = self._measurement_read_model_provider(configuration.channel_id)
            except Exception:
                continue
            if not isinstance(sample, MeasurementChannelReadModel) or sample.channel_id != configuration.channel_id:
                continue
            if (
                configuration.source_equipment_type is not None
                and sample.source_equipment_type is not None
                and configuration.source_equipment_type.strip().casefold() != sample.source_equipment_type.strip().casefold()
            ):
                continue
            if (
                configuration.timestamp_domain is not None
                and sample.timestamp_domain is not None
                and configuration.timestamp_domain != sample.timestamp_domain
            ):
                continue
            if (
                configuration.producer_id is not None
                and sample.producer_id is not None
                and configuration.producer_id != sample.producer_id
            ):
                continue
            if (
                not sample.available
                or sample.validity.strip().upper() != "VALID"
                or sample.quality.strip().upper() != "GOOD"
                or sample.commissioning_status not in {"QUALIFIED", "NOT_REQUIRED"}
            ):
                continue
            if isinstance(sample.value, bool) or not isinstance(sample.value, (int, float)):
                continue
            numeric = float(sample.value)
            if not isfinite(numeric):
                continue
            label = signal_labels.get(str(configuration.signal_type).strip().upper())
            unit = str(sample.unit).strip() or str(configuration.unit).strip()
            if label is None or not unit:
                continue
            phase = str(sample.phase).strip().upper()
            phase_text = "" if phase in {"", "NONE", "THREE_PHASE"} else f" {phase}"
            producer = f" · {sample.producer_id}" if sample.producer_id else ""
            sequence = f" · seq {sample.sample_sequence}" if sample.sample_sequence is not None else ""
            overlays.append(
                SLDCanvasAnnotation(
                    block_id=f"__live_measurement__:{sample.channel_id}:{node.node_id}",
                    node_id=node.node_id,
                    x=node.x + 70.0,
                    y=node.y + 42.0 + (len(overlays) % 3) * 16.0,
                    text=f"Live {label}{phase_text}: {format_engineering_display_value(sample.value)} {unit} [{sample.channel_id}{producer}{sequence}]",
                    visible=True,
                    layer_id=node.layer_id,
                    layer_visible=node.layer_visible,
                    layer_opacity=node.layer_opacity,
                    layer_order=node.layer_order,
                    layer_locked=node.layer_locked,
                    priority=18,
                )
            )
        return tuple(overlays)

    @staticmethod
    def _project_nameplate_annotations(
        nodes: tuple[SLDCanvasNode, ...],
    ) -> tuple[SLDCanvasAnnotation, ...]:
        """Project explicit type-specific equipment ratings, never study/live values."""
        profiles = {
            "BUS": (("nominal_voltage_kv", "Nominal voltage", "kV"),),
            "LINE": (("rate_mva", "Rated capacity", "MVA"),),
            "CABLE": (
                ("rated_voltage_kv", "Rated voltage", "kV"),
                ("rated_current_a", "Rated current", "A"),
                ("thermal_limit_mva", "Thermal limit", "MVA"),
            ),
            "TRANSFORMER": (("rate_mva", "Rated power", "MVA"),),
            "SWITCH": (
                ("rated_voltage_kv", "Rated voltage", "kV"),
                ("rated_current_a", "Rated current", "A"),
            ),
            "BREAKER": (("interrupting_ka", "Interrupting rating", "kA"),),
            "DISCONNECTOR": (("rated_current_a", "Rated current", "A"),),
            "FUSE": (
                ("rated_voltage_v", "Rated voltage", "V"),
                ("rated_current_a", "Rated current", "A"),
                ("interrupting_rating_ka", "Interrupting rating", "kA"),
            ),
            "SYNCHRONOUS_MACHINE": (
                ("rated_power_mva", "Rated power", "MVA"),
                ("rated_voltage_kv", "Rated voltage", "kV"),
            ),
            "MOTOR": (
                ("rated_mva", "Rated power", "MVA"),
                ("rated_kv", "Rated voltage", "kV"),
            ),
            "CT": (
                ("primary_rated_current_a", "Primary rated current", "A"),
                ("secondary_rated_current_a", "Secondary rated current", "A"),
                ("burden_va", "Burden", "VA"),
            ),
            "PT": (
                ("primary_voltage_kv", "Primary voltage", "kV"),
                ("secondary_voltage_v", "Secondary voltage", "V"),
                ("burden_va", "Burden", "VA"),
            ),
            "CVT": (
                ("rated_primary_voltage_kv", "Primary rated voltage", "kV"),
                ("rated_secondary_voltage_v", "Secondary rated voltage", "V"),
                ("rated_burden_va", "Burden", "VA"),
            ),
            "GRID": (("nominal_voltage_kv", "Nominal voltage", "kV"),),
            "SOLAR": (("p_max_mw", "Maximum active power", "MW"),),
            "BATTERY": (
                ("max_charge_mw", "Maximum charge power", "MW"),
                ("max_discharge_mw", "Maximum discharge power", "MW"),
                ("energy_capacity_mwh", "Energy capacity", "MWh"),
            ),
        }
        overlays: list[SLDCanvasAnnotation] = []
        for node in nodes:
            read_model = node.read_model
            if read_model is None:
                continue
            profile = profiles.get(str(read_model.element_type).strip().upper(), ())
            fields: list[str] = []
            for key, label, unit in profile:
                raw = read_model.attributes.get(key)
                if isinstance(raw, bool) or not isinstance(raw, (int, float)):
                    continue
                numeric = float(raw)
                if isfinite(numeric) and numeric > 0.0:
                    fields.append(f"{label}: {format_engineering_display_value(raw)} {unit}")
            present_profile_fields = {key for key, _, _ in profile if key in read_model.attributes}
            for parameter in read_model.engineering_parameters:
                parameter_id = str(parameter.parameter_id).strip()
                semantic_id = parameter_id.casefold()
                if parameter.derived or not parameter.unit:
                    continue
                if not any(token in semantic_id for token in ("rated", "rating", "nameplate", "interrupting", "burden", "accuracy")):
                    continue
                if isinstance(parameter.value, bool) or not isinstance(parameter.value, (int, float)):
                    continue
                numeric = float(parameter.value)
                if not isfinite(numeric) or numeric <= 0.0 or parameter_id in present_profile_fields:
                    continue
                label = parameter_id.replace("_", " ").replace("-", " ").title()
                fields.append(f"{label}: {format_engineering_display_value(parameter.value)} {parameter.unit.strip()}")
            if not fields:
                continue
            overlays.append(
                SLDCanvasAnnotation(
                    block_id=f"__nameplate__:{read_model.object_id}:{node.node_id}",
                    node_id=node.node_id,
                    x=node.x + 70.0,
                    y=node.y + 64.0,
                    text="Nameplate " + "  ".join(fields),
                    visible=True,
                    layer_id=node.layer_id,
                    layer_visible=node.layer_visible,
                    layer_opacity=node.layer_opacity,
                    layer_order=node.layer_order,
                    layer_locked=node.layer_locked,
                    priority=20,
                )
            )
        return tuple(overlays)

    def _project_node(self, node: SLDNode, layer: SLDPresentationLayer) -> SLDCanvasNode:
        read_model = None
        projection_errors: dict[str, str] = {}
        if self._read_model_provider is not None and node.equipment_id:
            try:
                read_model = self._read_model_provider(node.equipment_id)
                if read_model is not None:
                    if not isinstance(read_model, ElementReadModel):
                        raise TypeError(
                            f"Read-model provider returned an unsupported value for {node.equipment_id!r}."
                        )
                    if read_model.object_id != node.equipment_id:
                        raise ValueError(
                            f"Read-model provider identity mismatch for {node.equipment_id!r}."
                        )
            except Exception as exc:
                # A stale/unavailable Application projection for one object
                # must not prevent unrelated SLD nodes from being rendered.
                # Keep the failure attached to this presentation snapshot; the
                # renderer can use legacy semantic properties when available
                # and report a node-local realization diagnostic otherwise.
                read_model = None
                projection_errors["_projection_read_model_error"] = (
                    f"{type(exc).__name__}: {exc}"
                )
        # Persisted presentation is user-editable presentation data, not
        # electrical truth. A malformed/obsolete symbol payload must not abort
        # projection of every other node in the document. Leave the presentation
        # absent so SemanticPresentationRealization can rebuild the canonical
        # symbol from the Application read model and equipment registry.
        properties = dict(node.properties)
        properties.update(projection_errors)
        presentation = None
        if node.presentation is not None:
            try:
                presentation = SymbolBase.from_dict(node.presentation.to_dict())
            except Exception as exc:
                properties["_projection_presentation_error"] = (
                    f"{type(exc).__name__}: {exc}"
                )

        return SLDCanvasNode(
            node_id=node.node_id,
            equipment_id=node.equipment_id,
            x=node.x,
            y=node.y,
            presentation=presentation,
            properties=_freeze_projection_value(properties),
            read_model=read_model,
            layer_id=layer.layer_id, layer_visible=layer.visible, layer_opacity=layer.opacity,
            layer_order=layer.order, layer_locked=layer.locked,
        )

    @staticmethod
    def _project_connection(connection: SLDConnection, layer: SLDPresentationLayer) -> SLDCanvasConnection:
        """Preserve the complete semantic/presentation connection descriptor."""
        properties = dict(connection.properties)
        return SLDCanvasConnection(
            connection_id=connection.connection_id,
            source_node_id=connection.source_node_id,
            target_node_id=connection.target_node_id,
            source_endpoint=connection.source_endpoint,
            target_endpoint=connection.target_endpoint,
            route=connection.route,
            connection_kind=SLDCanvasProjection._property_value(properties, "connection_kind", "kind"),
            presentation_owner=SLDCanvasProjection._property_value(properties, "presentation_owner", "owner"),
            projection_source=SLDCanvasProjection._property_value(properties, "projection_source", "source"),
            properties=_freeze_projection_value(properties),
            layer_id=layer.layer_id, layer_visible=layer.visible, layer_opacity=layer.opacity,
            layer_order=layer.order, layer_locked=layer.locked,
        )

    @staticmethod
    def _property_value(properties: Mapping[str, Any], *names: str) -> str | None:
        """Read an existing persisted vocabulary without creating a new identity."""
        for name in names:
            value = properties.get(name)
            if value is not None:
                return str(value)
        return None


__all__ = [
    "SLDCanvasNode",
    "SLDCanvasConnection",
    "SLDCanvasAnnotation",
    "SLDCanvasSnapshot",
    "CompositeSLDCanvasSnapshot",
    "SLDCanvasProjection",
]
