# ============================================================
# GridForge V2 — Presentation Canvas Hit Target
# ============================================================
"""Immutable presentation-side pointer hit metadata.

This module contains no Qt or Core dependencies. It describes what the
presentation/input boundary found under the pointer; it does not own selection,
SLD persistence, or electrical topology.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Any, Mapping

Point = tuple[float, float]
RoutePoints = tuple[Point, ...]

class CanvasHitKind(str, Enum):
    """Semantic presentation categories produced by canvas hit testing."""

    NONE = "none"
    NODE = "node"
    CONNECTION = "connection"
    SIMPLE_WIRE_SEGMENT = "simple_wire_segment"
    TERMINAL = "terminal"
    AMBIGUOUS_TERMINALS = "ambiguous_terminals"

@dataclass(frozen=True, slots=True)
class CanvasHitTarget:
    """Immutable presentation hit result carried by CanvasMouseEvent."""

    kind: CanvasHitKind = CanvasHitKind.NONE
    object_id: Any = None
    presentation_id: str | None = None
    core_connection_id: str | None = None
    draft_connection_id: str | None = None
    segment_index: int | None = None
    closest_point: Point | None = None
    distance: float | None = None
    source_point: Point | None = None
    target_point: Point | None = None
    route_points: RoutePoints = ()
    route_ownership: str | None = None
    terminal_kind: str | None = None
    equipment_id: str | None = None
    terminal_id: str | None = None
    terminal_role: str | None = None
    attachment_id: str | None = None
    draft_equipment_type: str | None = None
    terminal_candidates: tuple["CanvasHitTarget", ...] = ()

    @classmethod
    def none(cls) -> "CanvasHitTarget":
        """Return the canonical no-hit value."""
        return cls()

    @classmethod
    def node(cls, object_id: Any) -> "CanvasHitTarget":
        """Create a node/object hit without inventing a Core identity."""
        if object_id is None:
            return cls.none()
        return cls(kind=CanvasHitKind.NODE, object_id=object_id, presentation_id=str(object_id) if isinstance(object_id, str) else None)

    @classmethod
    def bus_body(cls, bus_id: str) -> "CanvasHitTarget":
        """Identify a committed Bus body so endpoint tools can resolve only its attachments."""
        if not isinstance(bus_id, str) or not bus_id.strip():
            return cls.none()
        identity = bus_id.strip()
        return cls(
            kind=CanvasHitKind.NODE,
            object_id=identity,
            presentation_id=identity,
            terminal_kind="bus_body",
            equipment_id=identity,
        )

    @classmethod
    def terminal(
        cls,
        object_id: Any,
        terminal_kind: str,
        *,
        equipment_id: str | None = None,
        terminal_id: str | None = None,
        terminal_role: str | None = None,
        attachment_id: str | None = None,
        draft_equipment_type: str | None = None,
    ) -> "CanvasHitTarget":
        """Create a selectable canonical terminal or draft Bus attachment hit."""
        supported = {
            "terminal_block", "terminal_point", "equipment_terminal",
            "draft_equipment_terminal", "draft_bus_attachment",
        }
        if terminal_kind not in supported:
            return cls.none()
        if terminal_kind == "equipment_terminal":
            if (
                not isinstance(equipment_id, str) or not equipment_id
                or not isinstance(terminal_role, str) or not terminal_role
                or object_id != (equipment_id, terminal_role)
            ):
                return cls.none()
            presentation_id = None
        elif terminal_kind == "draft_equipment_terminal":
            if (
                not isinstance(equipment_id, str) or not equipment_id
                or not isinstance(terminal_role, str) or not terminal_role
                or not isinstance(terminal_id, str) or not terminal_id
                or not isinstance(draft_equipment_type, str) or not draft_equipment_type
                or object_id != (equipment_id, "DRAFT_TERMINAL", terminal_role)
            ):
                return cls.none()
            presentation_id = None
        elif terminal_kind == "draft_bus_attachment":
            if (
                not isinstance(equipment_id, str) or not equipment_id
                or not isinstance(attachment_id, str) or not attachment_id
                or str(draft_equipment_type).strip().lower() != "bus"
                or object_id != (equipment_id, "DRAFT_BUS_ATTACHMENT", attachment_id)
            ):
                return cls.none()
            presentation_id = None
        else:
            if not isinstance(object_id, str) or not object_id:
                return cls.none()
            presentation_id = object_id
        return cls(
            kind=CanvasHitKind.TERMINAL,
            object_id=object_id,
            presentation_id=presentation_id,
            terminal_kind=terminal_kind,
            equipment_id=equipment_id,
            terminal_id=terminal_id,
            terminal_role=terminal_role,
            attachment_id=attachment_id,
            draft_equipment_type=draft_equipment_type,
        )

    @classmethod
    def ambiguous_terminals(cls, candidates: tuple["CanvasHitTarget", ...]) -> "CanvasHitTarget":
        """Represent overlapping canonical terminal/attachment markers without z-order choice."""
        normalized = tuple(candidates)
        supported = {
            "equipment_terminal", "draft_equipment_terminal", "draft_bus_attachment",
        }
        if len(normalized) < 2 or any(
            not isinstance(candidate, cls)
            or candidate.kind is not CanvasHitKind.TERMINAL
            or candidate.terminal_kind not in supported
            for candidate in normalized
        ):
            return cls.none()
        identities = {
            (
                candidate.terminal_kind,
                candidate.equipment_id,
                candidate.terminal_role,
                candidate.terminal_id,
                candidate.attachment_id,
                candidate.draft_equipment_type,
            )
            for candidate in normalized
        }
        if len(identities) < 2:
            return normalized[0] if normalized else cls.none()
        return cls(
            kind=CanvasHitKind.AMBIGUOUS_TERMINALS,
            terminal_kind="electrical_endpoint",
            terminal_candidates=normalized,
        )

    @classmethod
    def connection(
        cls,
        core_connection_id: str | None = None,
        *,
        object_id: Any = None,
        presentation_id: str | None = None,
    ) -> "CanvasHitTarget":
        """Create a presentation connection hit.

        The optional positional identity is the canonical Core connection ID.
        Keyword metadata remains available to the canvas adapter. This factory
        deliberately creates a generic CONNECTION hit; it never upgrades a
        connection to SIMPLE_WIRE_SEGMENT or supplies a DraftNetwork identity.
        """
        if core_connection_id is not None and (
            not isinstance(core_connection_id, str) or not core_connection_id.strip()
        ):
            return cls.none()
        if object_id is None and core_connection_id is None:
            return cls.none()
        return cls(
            kind=CanvasHitKind.CONNECTION,
            object_id=object_id,
            presentation_id=presentation_id,
            core_connection_id=core_connection_id,
        )

    @classmethod
    def simple_wire_segment(
        cls, *, object_id: Any, presentation_id: str, core_connection_id: str | None,
        segment_index: int, closest_point: Point, distance: float,
        source_point: Point, target_point: Point, route_points: RoutePoints,
        route_ownership: str | None, draft_connection_id: str | None = None,
    ) -> "CanvasHitTarget":
        """Create a validated routed Simple Wire segment hit."""
        has_core_identity = isinstance(core_connection_id, str) and bool(core_connection_id)
        has_draft_identity = isinstance(draft_connection_id, str) and bool(draft_connection_id)
        if has_core_identity == has_draft_identity:
            return cls.none()
        if not isinstance(presentation_id, str) or not presentation_id:
            return cls.none()
        if isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 0:
            return cls.none()
        if not isinstance(distance, (int, float)) or isinstance(distance, bool) or not math.isfinite(float(distance)) or distance < 0:
            return cls.none()
        try:
            normalized_route = tuple((float(point[0]), float(point[1])) for point in route_points)
            normalized_closest = (float(closest_point[0]), float(closest_point[1]))
            normalized_source = (float(source_point[0]), float(source_point[1]))
            normalized_target = (float(target_point[0]), float(target_point[1]))
            if any(not math.isfinite(value) for point in (normalized_route, normalized_closest, normalized_source, normalized_target) for value in point):
                return cls.none()
        except (TypeError, ValueError, IndexError):
            return cls.none()
        return cls(kind=CanvasHitKind.SIMPLE_WIRE_SEGMENT, object_id=object_id, presentation_id=presentation_id, core_connection_id=core_connection_id, draft_connection_id=draft_connection_id, segment_index=segment_index, closest_point=normalized_closest, distance=float(distance), source_point=normalized_source, target_point=normalized_target, route_points=normalized_route, route_ownership=None if route_ownership is None else str(route_ownership))

    @classmethod
    def from_connection_item(cls, item: Any, hit: Mapping[str, Any]) -> "CanvasHitTarget":
        """Convert the existing connection hit capability into this value object."""
        object_id = getattr(item, "object_id", None)
        presentation_id = getattr(item, "presentation_id", None)
        core_connection_id = getattr(item, "core_connection_id", None)
        is_draft = getattr(item, "projection_source", None) == "draft_network"
        draft_connection_id = presentation_id if is_draft else None
        if not is_draft and (not isinstance(core_connection_id, str) or not core_connection_id):
            return cls.none()
        connection_kind = str(getattr(item, "connection_kind", "") or "").upper()
        if connection_kind == "SIMPLE_WIRE":
            return cls.simple_wire_segment(object_id=object_id, presentation_id=presentation_id, core_connection_id=core_connection_id, draft_connection_id=draft_connection_id, segment_index=hit.get("segment_index"), closest_point=hit.get("closest_point"), distance=hit.get("distance"), source_point=hit.get("source"), target_point=hit.get("target"), route_points=hit.get("route", ()), route_ownership=hit.get("route_ownership"))
        return cls.connection(object_id=object_id, presentation_id=presentation_id, core_connection_id=core_connection_id)

__all__ = ["CanvasHitKind", "CanvasHitTarget"]
