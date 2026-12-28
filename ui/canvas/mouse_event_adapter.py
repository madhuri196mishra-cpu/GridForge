# ============================================================
# File: ui/canvas/mouse_event_adapter.py
# GridForge V2 — Canvas Mouse Event Adapter
# ============================================================
"""Translate native Qt mouse input into semantic Canvas interaction events."""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any, Optional

from ui.core.qt import QGraphicsItem, QPoint, QPointF, QRectF, Qt
from ui.canvas.canvas_hit import CanvasHitKind, CanvasHitTarget


@dataclass(frozen=True, slots=True)
class CanvasMouseEvent:
    """Semantic mouse event consumed by Canvas tools.

    ``position`` is the viewport-local pointer position and
    ``scene_position`` is its mapped scene coordinate. Qt-specific enum/flag
    values are normalized to integers at the input boundary.
    ``presentation_hit`` contains immutable presentation-only hit metadata.
    ``object_id`` remains the legacy semantic selection key.
    """

    position: QPointF
    scene_position: QPointF
    object_id: Any = None
    presentation_hit: CanvasHitTarget = field(default_factory=CanvasHitTarget.none)
    button: Optional[int] = None
    buttons: int = 0
    modifiers: int = 0
    event_type: Optional[int] = None
    timestamp: Optional[int] = None
    insertion_intent: bool = False
    insertion_tolerance_scene: float = 0.0
    endpoint_snap_tolerance_scene: float | None = None

    @property
    def hit_target(self) -> CanvasHitTarget:
        """Compatibility/readability alias for presentation hit metadata."""
        return self.presentation_hit


class MouseEventAdapter:
    """Convert a native QMouseEvent into a semantic CanvasMouseEvent."""

    DEFAULT_ENDPOINT_SNAP_RADIUS_DIP = 10.0
    MAX_ENDPOINT_SNAP_RADIUS_DIP = 64.0
    WIRE_SELECTION_TOLERANCE_DIP = 6.0

    def __init__(
        self,
        *,
        view: Any,
        scene: Any,
        endpoint_snap_radius_dip: float = DEFAULT_ENDPOINT_SNAP_RADIUS_DIP,
    ) -> None:
        if view is None:
            raise ValueError("view must not be None.")
        if scene is None:
            raise ValueError("scene must not be None.")
        self._view = view
        self._scene = scene
        self._endpoint_snap_radius_dip = self._validate_endpoint_snap_radius_dip(
            endpoint_snap_radius_dip
        )

    @classmethod
    def _validate_endpoint_snap_radius_dip(cls, value: float) -> float:
        try:
            radius = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise TypeError("endpoint snap radius must be a finite number of DIPs.") from exc
        if not math.isfinite(radius) or not 0.0 < radius <= cls.MAX_ENDPOINT_SNAP_RADIUS_DIP:
            raise ValueError(
                f"endpoint snap radius must be greater than zero and no more than "
                f"{cls.MAX_ENDPOINT_SNAP_RADIUS_DIP:g} DIPs."
            )
        return radius

    @property
    def endpoint_snap_radius_dip(self) -> float:
        """Return the interactive electrical endpoint acquisition radius in DIPs."""
        return self._endpoint_snap_radius_dip

    def set_endpoint_snap_radius_dip(self, value: float) -> None:
        """Set the viewport-space wire endpoint acquisition radius in DIPs."""
        self._endpoint_snap_radius_dip = self._validate_endpoint_snap_radius_dip(value)

    @property
    def view(self) -> Any:
        return self._view

    @property
    def scene(self) -> Any:
        return self._scene

    def adapt(self, event: Any) -> CanvasMouseEvent:
        if event is None:
            raise ValueError("event must not be None.")
        if isinstance(event, CanvasMouseEvent):
            return event
        viewport_position = self._event_position(event)
        scene_position = self._map_to_scene(viewport_position)
        endpoint_snap_tolerance_scene = self._scene_radius_for_viewport_pixels(
            viewport_position, self._endpoint_snap_radius_dip
        )
        viewport_point = self._point(viewport_position)
        scene_point = self._point(scene_position)
        hit = self._hit_test(scene_point)
        modifiers = self._event_flag(event, "modifiers", default=0)
        shift_mask = int(Qt.KeyboardModifier.ShiftModifier.value)
        return CanvasMouseEvent(
            position=viewport_point,
            scene_position=scene_point,
            object_id=hit.object_id,
            presentation_hit=hit,
            button=self._event_flag(event, "button", allow_none=True),
            buttons=self._event_flag(event, "buttons", default=0),
            modifiers=modifiers,
            insertion_intent=bool(modifiers & shift_mask),
            event_type=self._event_flag(event, "type", allow_none=True),
            timestamp=self._event_integer(event, "timestamp", allow_none=True),
            endpoint_snap_tolerance_scene=endpoint_snap_tolerance_scene,
        )

    @staticmethod
    def _point(value: Any) -> QPointF:
        if isinstance(value, QPointF):
            return QPointF(value)
        try:
            return QPointF(value)
        except (TypeError, ValueError):
            x = getattr(value, "x", None)
            y = getattr(value, "y", None)
            if callable(x) and callable(y):
                return QPointF(float(x()), float(y()))
            if isinstance(value, (tuple, list)) and len(value) >= 2:
                return QPointF(float(value[0]), float(value[1]))
            raise TypeError("mouse position must be QPointF-compatible.")

    def _map_to_scene(self, position: Any) -> Any:
        """Map a fractional viewport point without integer QPoint conversion."""
        viewport_transform = getattr(self._view, "viewportTransform", None)
        if callable(viewport_transform):
            try:
                inverted = viewport_transform().inverted()
                if isinstance(inverted, tuple):
                    inverse, invertible = inverted
                else:
                    inverse, invertible = inverted, True
                if invertible:
                    point = self._point(position)
                    return inverse.map(point)
            except (AttributeError, TypeError, ValueError):
                # Lightweight/legacy adapters may expose an incomplete transform.
                pass

        mapper = getattr(self._view, "mapToScene", None)
        if not callable(mapper):
            raise TypeError("view must provide viewportTransform() or mapToScene().")
        # Legacy mapToScene adapters accept integer viewport coordinates.
        # Use explicit truncation rather than QPointF.toPoint(), which rounds
        # fractional coordinates and can shift a pointer by one pixel.
        point = self._point(position)
        return mapper(QPoint(int(point.x()), int(point.y())))

    def _scene_radius_for_viewport_pixels(self, position: Any, pixels: float) -> float:
        """Convert a device-independent viewport-pixel radius to scene units."""
        radius = float(pixels)
        if not math.isfinite(radius) or radius <= 0.0:
            raise ValueError("viewport snap radius must be finite and positive.")
        transform_getter = getattr(self._view, "viewportTransform", None)
        if not callable(transform_getter):
            raise TypeError("view must provide viewportTransform() for zoom-aware snapping.")
        inverse, invertible = transform_getter().inverted()
        if not invertible:
            raise ValueError("Cannot convert viewport snap tolerance through a singular view transform.")
        # The scene-space snap resolver accepts one scalar Euclidean
        # tolerance. Use the largest singular value of the inverse affine
        # transform so the converted radius bounds every viewport direction,
        # including rotated non-uniform scale/shear. Sampling only the four
        # viewport axes can underestimate the true radius when the principal
        # stretch direction lies diagonally.
        a = float(inverse.m11())
        b = float(inverse.m12())
        c = float(inverse.m21())
        d = float(inverse.m22())
        frobenius_squared = a * a + b * b + c * c + d * d
        determinant = a * d - b * c
        discriminant = max(
            0.0,
            frobenius_squared * frobenius_squared
            - 4.0 * determinant * determinant,
        )
        maximum_stretch = math.sqrt(
            0.5 * (frobenius_squared + math.sqrt(discriminant))
        )
        result = radius * maximum_stretch
        if not math.isfinite(result) or result <= 0.0:
            raise ValueError("Converted scene snap tolerance is invalid.")
        return result

    def _hit_test(self, scene_position: Any) -> CanvasHitTarget:
        x = float(scene_position.x())
        y = float(scene_position.y())
        point = QPointF(x, y)
        transform = self._view.viewportTransform()

        # itemAt() returns only the topmost graphics item. At a wire crossing
        # or overlapping route this can silently select an arbitrary wire.
        # Enumerate every item whose shape contains the pointer, preserving
        # Qt's z-order for node/non-wire priority, then resolve wire identity
        # from the actual routed-segment distance.
        items_at = getattr(self._scene, "items", None)
        candidates = None
        if callable(items_at):
            try:
                candidates = items_at(
                    point,
                    Qt.ItemSelectionMode.IntersectsItemShape,
                    Qt.SortOrder.DescendingOrder,
                    transform,
                )
            except (TypeError, ValueError, AttributeError):
                candidates = None

        if candidates is None:
            item_at = getattr(self._scene, "itemAt", None)
            if not callable(item_at):
                raise TypeError("scene must provide items() or itemAt().")
            try:
                candidates = (item_at(point, transform),)
            except (TypeError, ValueError, AttributeError):
                return CanvasHitTarget.none()

        # The graphics item's shape remains a broad scene-space envelope for
        # Qt's spatial index, but it cannot define the actual pointer tolerance:
        # a fixed scene width changes apparent size as the viewport zoom changes.
        # Query a conservative scene-space rectangle derived from the desired
        # viewport-space tolerance, then perform the authoritative distance test
        # after mapping each route's closest point back into viewport coordinates.
        wire_candidates = list(candidates)
        try:
            broad_phase_radius = self._scene_radius_for_viewport_pixels(
                point, self.WIRE_SELECTION_TOLERANCE_DIP
            )
            broad_phase = self._scene.items(
                QRectF(
                    x - broad_phase_radius,
                    y - broad_phase_radius,
                    2.0 * broad_phase_radius,
                    2.0 * broad_phase_radius,
                ),
                Qt.ItemSelectionMode.IntersectsItemBoundingRect,
                Qt.SortOrder.DescendingOrder,
                transform,
            )
        except (TypeError, ValueError, AttributeError):
            # Lightweight scene adapters may not implement the rectangle
            # overload. Enumerating their items still preserves the exact
            # viewport-space acceptance test below.
            try:
                broad_phase = self._scene.items()
            except (TypeError, ValueError, AttributeError):
                broad_phase = ()
        known_wire_items = {id(item) for item in wire_candidates}
        for item in tuple(broad_phase or ()):
            if (
                id(item) not in known_wire_items
                and str(getattr(item, "connection_kind", "") or "").upper() == "SIMPLE_WIRE"
                and callable(getattr(item, "insertion_target", None))
            ):
                wire_candidates.append(item)
                known_wire_items.add(id(item))

        viewport_pointer = transform.map(point)
        wire_hits = []
        terminal_hits = []
        for item in tuple(wire_candidates):
            current = item
            while current is not None and not self._is_selectable(current):
                parent = getattr(current, "parentItem", None)
                current = parent() if callable(parent) else None
            if current is None:
                continue
            hit = self._presentation_hit_for_item(current, (x, y))
            if hit.kind == CanvasHitKind.TERMINAL and hit.terminal_kind in {"equipment_terminal", "draft_equipment_terminal", "draft_bus_attachment"}:
                terminal_hits.append(hit)
                continue
            if hit.kind == CanvasHitKind.SIMPLE_WIRE_SEGMENT:
                if hit.closest_point is None:
                    continue
                closest_viewport = transform.map(
                    QPointF(float(hit.closest_point[0]), float(hit.closest_point[1]))
                )
                viewport_distance = math.hypot(
                    float(closest_viewport.x()) - float(viewport_pointer.x()),
                    float(closest_viewport.y()) - float(viewport_pointer.y()),
                )
                if viewport_distance <= self.WIRE_SELECTION_TOLERANCE_DIP:
                    wire_hits.append((viewport_distance, hit))
                continue
            # A terminal marker is above its owning equipment body in the
            # scene's z-order. Once one is found, lower-z symbol bodies must
            # not mask it; distinct overlapping terminal markers are resolved
            # together below instead of accepting the first stacked marker.
            if terminal_hits:
                # Continue collecting terminal markers even when an
                # overlapping equipment body appears between them in Qt's
                # stacking order. This deliberately fails closed for
                # coincident endpoints hidden beneath another symbol.
                continue
            # A selectable node or non-wire connection remains higher
            # priority than wires beneath its visual footprint.
            return hit

        if terminal_hits:
            # Qt returns overlapping marker shapes in stacking order. Never
            # turn that order into electrical endpoint identity: a pointer
            # hit is usable only when exactly one distinct canonical terminal
            # occupies the hit area. Duplicate projections of the same
            # endpoint are collapsed; different endpoints fail closed.
            unique_terminals = {}
            for hit in terminal_hits:
                identity = (
                    hit.terminal_kind,
                    hit.equipment_id,
                    hit.terminal_role,
                    hit.terminal_id,
                    hit.attachment_id,
                    hit.draft_equipment_type,
                )
                unique_terminals.setdefault(identity, hit)
            if len(unique_terminals) != 1:
                return CanvasHitTarget.ambiguous_terminals(
                    tuple(unique_terminals.values())
                )
            return next(iter(unique_terminals.values()))

        if not wire_hits:
            return CanvasHitTarget.none()
        wire_hits.sort(
            key=lambda candidate: (
                candidate[0],
                str(candidate[1].core_connection_id or candidate[1].draft_connection_id),
            )
        )
        nearest_distance, nearest = wire_hits[0]
        if (
            len(wire_hits) > 1
            and abs(wire_hits[1][0] - nearest_distance) <= 1e-6
        ):
            # A true crossing/overlap has no uniquely implied electrical
            # target. Fail closed instead of choosing by Qt stacking order.
            return CanvasHitTarget.none()
        return nearest

    @classmethod
    def _presentation_hit_for_item(cls, item: Any, position: tuple[float, float]) -> CanvasHitTarget:
        object_id = getattr(item, "object_id", None)
        terminal_kind = getattr(item, "terminal_selection_kind", None)
        if terminal_kind is not None:
            return CanvasHitTarget.terminal(
                object_id, str(terminal_kind),
                equipment_id=getattr(item, "equipment_id", None),
                terminal_id=getattr(item, "terminal_id", None),
                terminal_role=getattr(item, "terminal_role", None),
                attachment_id=getattr(item, "attachment_id", None),
                draft_equipment_type=getattr(item, "draft_equipment_type", None),
            )
        connection_kind = str(getattr(item, "connection_kind", "") or "").upper()
        resolver = getattr(item, "insertion_target", None)
        if connection_kind == "SIMPLE_WIRE" and callable(resolver):
            try:
                raw_hit = resolver(position)
            except (TypeError, ValueError):
                return CanvasHitTarget.none()
            if not isinstance(raw_hit, dict):
                return CanvasHitTarget.none()
            return CanvasHitTarget.from_connection_item(item, raw_hit)
        if connection_kind:
            return CanvasHitTarget.connection(
                object_id=object_id,
                presentation_id=getattr(item, "presentation_id", None),
                core_connection_id=getattr(item, "core_connection_id", None),
            )
        return CanvasHitTarget.node(
            object_id,
            node_kind=getattr(item, "sld_node_kind", None),
        )

    @staticmethod
    def _is_selectable(item: Any) -> bool:
        if item is None or getattr(item, "object_id", None) is None:
            return False

        is_visible = getattr(item, "isVisible", None)
        is_enabled = getattr(item, "isEnabled", None)
        flags = getattr(item, "flags", None)
        if not callable(is_visible) or not callable(is_enabled) or not callable(flags):
            return False

        try:
            return bool(
                is_visible()
                and is_enabled()
                and flags() & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            )
        except (TypeError, AttributeError):
            return False

    @staticmethod
    def _event_position(event: Any) -> Any:
        position = getattr(event, "position", None)
        if callable(position):
            return position()
        if position is not None:
            return position
        if isinstance(event, dict) and "position" in event:
            return event["position"]
        raise AttributeError("event does not expose position().")

    @staticmethod
    def _event_value(event: Any, name: str) -> Any:
        value = getattr(event, name, None)
        if callable(value):
            value = value()
        if isinstance(event, dict):
            value = event.get(name, value)
        return value

    @classmethod
    def _event_flag(cls, event: Any, name: str, *, default: Optional[int] = None, allow_none: bool = False) -> Optional[int]:
        value = cls._event_value(event, name)
        if value is None:
            if allow_none:
                return None
            if default is not None:
                return default
            raise TypeError(f"event {name} must provide an integer flag.")
        if isinstance(value, bool):
            raise TypeError(f"event {name} must be an integer flag, not bool.")
        if isinstance(value, int):
            return value
        raw_value = getattr(value, "value", None)
        if isinstance(raw_value, bool):
            raise TypeError(f"event {name} must be an integer flag, not bool.")
        if isinstance(raw_value, int):
            return raw_value
        raise TypeError(f"event {name} must be an integer or expose an integer .value.")

    @classmethod
    def _event_integer(cls, event: Any, name: str, *, default: Optional[int] = None, allow_none: bool = False) -> Optional[int]:
        value = cls._event_value(event, name)
        if value is None:
            if allow_none:
                return None
            return default
        if isinstance(value, bool):
            raise TypeError(f"event {name} must be an integer, not bool.")
        if isinstance(value, int):
            return value
        raw_value = getattr(value, "value", None)
        if isinstance(raw_value, bool):
            raise TypeError(f"event {name} must be an integer, not bool.")
        if isinstance(raw_value, int):
            return raw_value
        raise TypeError(f"event {name} must be an integer.")

    def dispose(self) -> None:
        self._view = None
        self._scene = None


__all__ = ["CanvasMouseEvent", "MouseEventAdapter"]
