# ============================================================
# Author: Subhendu Mishra
# GridForge V2 — SLD Connection Graphics Projection
# ============================================================
"""Presentation-only realization of one semantic SLD connection."""

from __future__ import annotations

from typing import Iterable
import math

from ui.core.qt import QObject, QGraphicsItem, QGraphicsPathItem, QPainterPath, QPainterPathStroker, QPen, QPointF, QMenu, Signal
from ui.sld.sld_model import SLDEndpoint
from ui.styling.presentation_style import VisualState, visual_pen


class _RouteEditSignalBridge(QObject):
    """Own Qt signals for a graphics item that is not itself a QObject."""

    route_edit_requested = Signal(object)


class SLDConnectionItem(QGraphicsPathItem):
    INTERACTION_WIDTH = 10.0
    """Render resolved semantic endpoints and engineer-owned route geometry."""

    def __init__(
        self,
        object_id: str,
        source_object_id: str,
        target_object_id: str,
        source_endpoint: SLDEndpoint | None = None,
        target_endpoint: SLDEndpoint | None = None,
        connection_kind: str | None = None,
        presentation_owner: str | None = None,
        projection_source: str | None = None,
        core_connection_id: str | None = None,
        instrumentation_route_identity: tuple[str, str, int] | None = None,
    ) -> None:
        for name, value in (("object_id", object_id), ("source_object_id", source_object_id), ("target_object_id", target_object_id)):
            if not isinstance(value, str) or not value:
                raise ValueError(f"{name} must be a non-empty string")
        super().__init__()
        self._route_edit_signal_bridge = _RouteEditSignalBridge()
        self._presentation_id = object_id
        # Presentation and Core identities are independent; never synthesize one from the other.
        self._core_connection_id = str(core_connection_id) if core_connection_id is not None else None
        # SelectionManager uses object_id as the semantic selection key.
        self._object_id = self._core_connection_id or (
            self._presentation_id if projection_source == "draft_network" else None
        )
        self._source_object_id = source_object_id
        self._target_object_id = target_object_id
        self._source_endpoint = source_endpoint
        self._target_endpoint = target_endpoint
        self._connection_kind = connection_kind
        self._presentation_owner = presentation_owner
        self._projection_source = projection_source
        if instrumentation_route_identity is not None:
            kind, carrier_id, segment_index = instrumentation_route_identity
            if not kind or not carrier_id or isinstance(segment_index, bool) or not isinstance(segment_index, int) or segment_index < 1:
                raise ValueError("instrumentation route identity must contain carrier kind, carrier ID and positive segment index")
        self._instrumentation_route_identity = instrumentation_route_identity
        self._route_points: tuple[tuple[float, float], ...] = ()
        self._route_ownership = "auto"
        self._routing_mode = "orthogonal"
        self._visual_source = QPointF()
        self._visual_target = QPointF()
        self._visual_state = VisualState.NORMAL
        self.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable,
            self._core_connection_id is not None or projection_source == "draft_network",
        )
        self.setAcceptHoverEvents(True)

    @property
    def route_edit_requested(self):
        """Return the QObject-owned route-edit signal for this graphics item."""
        return self._route_edit_signal_bridge.route_edit_requested

    @property
    def object_id(self) -> str | None:
        return self._object_id

    @property
    def presentation_id(self) -> str:
        return self._presentation_id

    @property
    def core_connection_id(self) -> str | None:
        return self._core_connection_id

    @property
    def draft_connection_id(self) -> str | None:
        return self._presentation_id if self._projection_source == "draft_network" else None

    @property
    def projection_source(self) -> str | None:
        return self._projection_source

    @property
    def source_object_id(self) -> str:
        return self._source_object_id

    @property
    def target_object_id(self) -> str:
        return self._target_object_id

    @property
    def source_endpoint(self) -> SLDEndpoint | None:
        return self._source_endpoint

    @property
    def target_endpoint(self) -> SLDEndpoint | None:
        return self._target_endpoint

    @property
    def connection_kind(self) -> str | None:
        return self._connection_kind

    @property
    def presentation_owner(self) -> str | None:
        return self._presentation_owner

    @property
    def route_ownership(self) -> str:
        return self._route_ownership

    def set_visual_state(self, state: VisualState | str) -> None:
        self._visual_state = state if isinstance(state, VisualState) else VisualState(str(state).lower())
        self._refresh_pen()

    def _refresh_pen(self) -> None:
        role = "cable" if str(self._connection_kind or "").lower() == "cable" else (
            "line" if str(self._connection_kind or "").lower() == "line" else "connection"
        )
        state = self._visual_state
        if state in {VisualState.NORMAL, VisualState.HOVER}:
            state = VisualState.SELECTED if self.isSelected() else (VisualState.HOVER if self.isUnderMouse() else VisualState.NORMAL)
        elif state == VisualState.PREVIEW and self.isSelected():
            # Draft wires retain their preview identity when idle, but explicit
            # selection must remain visible in the canvas.
            state = VisualState.SELECTED
        self.setPen(visual_pen(role, state, width=2.0))

    def hoverEnterEvent(self, event) -> None:
        if self._visual_state == VisualState.NORMAL:
            self._visual_state = VisualState.HOVER
        self._refresh_pen()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        if self._visual_state == VisualState.HOVER:
            self._visual_state = VisualState.NORMAL
        self._refresh_pen()
        super().hoverLeaveEvent(event)

    def set_pen(self, pen: QPen) -> None:
        self.setPen(QPen(pen))

    def set_visual_route(
        self,
        source: QPointF,
        target: QPointF,
        points: Iterable[tuple[float, float]] = (),
        *,
        ownership: str = "auto",
        routing_mode: str = "orthogonal",
    ) -> None:
        if ownership not in {"auto", "engineer"}:
            raise ValueError("route ownership must be 'auto' or 'engineer'")
        if routing_mode not in {"direct", "orthogonal", "manual"}:
            raise ValueError("routing_mode must be 'orthogonal' or 'manual'")
        self._visual_source = QPointF(float(source.x()), float(source.y()))
        self._visual_target = QPointF(float(target.x()), float(target.y()))
        self._route_points = tuple((float(x), float(y)) for x, y in points)
        self._route_ownership = ownership
        self._routing_mode = routing_mode
        self._rebuild_visual_path()

    def visual_endpoints(self) -> tuple[tuple[float, float], tuple[float, float]]:
        path = self.path()
        return ((path.elementAt(0).x, path.elementAt(0).y),
                (path.elementAt(path.elementCount() - 1).x, path.elementAt(path.elementCount() - 1).y))

    def shape(self):
        """Return the presentation-only interaction envelope for Simple Wires.

        The visible path and 2px pen remain unchanged. QGraphicsScene uses
        shape() for point hit testing, so a wider stroker provides an
        engineer-friendly target that follows the complete routed polyline.
        """
        if str(self._connection_kind or "").upper() != "SIMPLE_WIRE":
            return super().shape()
        path = self.path()
        if path.isEmpty():
            return super().shape()
        stroker = QPainterPathStroker()
        stroker.setWidth(self.INTERACTION_WIDTH)
        return stroker.createStroke(path)

    def boundingRect(self):
        """Include the wider interaction envelope in the scene index bounds."""
        if str(self._connection_kind or "").upper() != "SIMPLE_WIRE":
            return super().boundingRect()
        path = self.path()
        if path.isEmpty():
            return super().boundingRect()
        return self.shape().boundingRect()

    def insertion_target(self, position: tuple[float, float]) -> dict[str, object]:
        """Return immutable insertion-hit data without mutating the graphics item."""
        if str(self._connection_kind or "").upper() != "SIMPLE_WIRE":
            raise ValueError("Only Simple Wire connections are route-edit targets.")
        is_draft = self._projection_source == "draft_network"
        if is_draft:
            if not isinstance(self._presentation_id, str) or not self._presentation_id:
                raise ValueError("Draft route interaction requires a stable draft connection identity.")
        elif not isinstance(self._core_connection_id, str) or not self._core_connection_id:
            raise ValueError("Persistent Simple Wire interaction requires an explicit Core connection identity.")
        if self._source_endpoint is None or self._target_endpoint is None:
            raise ValueError("Persistent Simple Wire insertion requires both canonical SLD endpoint descriptors.")
        if not isinstance(position, (tuple, list)) or len(position) != 2:
            raise TypeError("position must contain exactly two coordinates.")
        px, py = float(position[0]), float(position[1])
        polyline = [
            (float(self._visual_source.x()), float(self._visual_source.y())),
            *self._route_points,
            (float(self._visual_target.x()), float(self._visual_target.y())),
        ]
        best_distance = float("inf")
        best_point = None
        best_segment = None
        for index in range(len(polyline) - 1):
            ax, ay = polyline[index]
            bx, by = polyline[index + 1]
            dx, dy = bx - ax, by - ay
            length_sq = dx * dx + dy * dy
            if length_sq <= 0.0:
                continue
            t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
            qx, qy = ax + t * dx, ay + t * dy
            distance = math.hypot(px - qx, py - qy)
            if distance < best_distance:
                best_distance = distance
                best_point = (qx, qy)
                best_segment = index
        if best_point is None or best_segment is None:
            raise ValueError("SLD connection has no non-zero route segment.")
        source = (float(self._visual_source.x()), float(self._visual_source.y()))
        target = (float(self._visual_target.x()), float(self._visual_target.y()))
        source_endpoint = (
            self._source_endpoint.to_dict()
            if self._source_endpoint is not None
            else None
        )
        target_endpoint = (
            self._target_endpoint.to_dict()
            if self._target_endpoint is not None
            else None
        )
        route_points = tuple(self._route_points)
        route_geometry = {
            "presentation_id": self._presentation_id,
            "core_connection_id": self._core_connection_id,
            "source_endpoint": source_endpoint,
            "target_endpoint": target_endpoint,
            "source": source,
            "target": target,
            "points": route_points,
            "route_ownership": self._route_ownership,
            "routing_mode": self._routing_mode,
        }
        return {
            "connection_id": self._core_connection_id,
            "draft_connection_id": self._presentation_id if is_draft else None,
            "presentation_id": self._presentation_id,
            "route": route_points,
            "closest_point": best_point,
            "distance": best_distance,
            "segment_index": best_segment,
            "source": source,
            "target": target,
            "route_ownership": self._route_ownership,
            "route_geometry": route_geometry,
        }
    def insert_bend(self, index: int, x: float, y: float) -> tuple[tuple[float, float], ...]:
        """Insert one authored bend into a draft or persistent route proposal."""
        is_draft = self._projection_source == "draft_network"
        is_instrumentation = self._projection_source == "instrumentation_wiring" and self._instrumentation_route_identity is not None
        if self._core_connection_id is None and not is_draft and not is_instrumentation:
            raise RuntimeError("Cannot edit route without an explicit Core, DraftNetwork or physical carrier identity.")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index > len(self._route_points):
            raise IndexError(index)
        point = (float(x), float(y))
        if not all(math.isfinite(value) for value in point):
            raise ValueError("Route bend coordinates must be finite.")
        points = list(self._route_points)
        points.insert(index, point)
        proposed_route = tuple(points)
        request = {
            "connection_id": self._presentation_id,
            "core_connection_id": self._core_connection_id,
            "points": proposed_route,
            "routing_mode": "manual" if self._routing_mode == "direct" else self._routing_mode,
            "source_point": (float(self._visual_source.x()), float(self._visual_source.y())),
            "target_point": (float(self._visual_target.x()), float(self._visual_target.y())),
        }
        if is_instrumentation:
            kind, carrier_id, segment_index = self._instrumentation_route_identity
            request.update({"instrumentation_wiring": True, "carrier_kind": kind, "carrier_id": carrier_id, "segment_index": segment_index})
        if is_draft:
            request["draft_connection_id"] = self._presentation_id
        self.route_edit_requested.emit(request)
        return proposed_route

    def set_bend(self, index: int, x: float, y: float) -> tuple[tuple[float, float], ...]:
        """Propose one bend without changing the realized/persisted route.

        The graphics item is a projection of the last accepted canvas snapshot.
        A bend gesture therefore produces an interaction request only; the
        Application command decides whether the persistent SLD route changes.
        """
        is_draft = self._projection_source == "draft_network"
        is_instrumentation = self._projection_source == "instrumentation_wiring" and self._instrumentation_route_identity is not None
        if self._core_connection_id is None and not is_draft and not is_instrumentation:
            raise RuntimeError("Cannot edit route without an explicit Core, DraftNetwork or physical carrier identity.")
        if self._route_ownership != "engineer":
            raise RuntimeError("Only engineer-owned routes can be edited.")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index >= len(self._route_points):
            raise IndexError(index)
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            for value in (x, y)
        ):
            raise ValueError("Route bend coordinates must be finite numbers.")

        points = list(self._route_points)
        points[index] = (float(x), float(y))
        proposed_route = tuple(points)

        # Never assign proposed_route to _route_points here.  That tuple is the
        # last realized route from SLDCanvasProjection/SLDCanvasRenderSystem.
        request = {
            "connection_id": self._presentation_id,
            "core_connection_id": self._core_connection_id,
            "points": proposed_route,
            "routing_mode": self._routing_mode,
            "source_point": (float(self._visual_source.x()), float(self._visual_source.y())),
            "target_point": (float(self._visual_target.x()), float(self._visual_target.y())),
        }
        if is_instrumentation:
            kind, carrier_id, segment_index = self._instrumentation_route_identity
            request.update({"instrumentation_wiring": True, "carrier_kind": kind, "carrier_id": carrier_id, "segment_index": segment_index})
        if is_draft:
            request["draft_connection_id"] = self._presentation_id
        self.route_edit_requested.emit(request)
        return proposed_route

    def remove_bend(self, index: int) -> tuple[tuple[float, float], ...]:
        """Request removal of one engineer-authored intermediate route bend."""
        is_draft = self._projection_source == "draft_network"
        is_instrumentation = (
            self._projection_source == "instrumentation_wiring"
            and self._instrumentation_route_identity is not None
        )
        if self._core_connection_id is None and not is_draft and not is_instrumentation:
            raise RuntimeError("Cannot edit route without an explicit Core, DraftNetwork or physical carrier identity.")
        if self._route_ownership != "engineer":
            raise RuntimeError("Only engineer-owned routes can be edited.")
        if isinstance(index, bool) or not isinstance(index, int) or index < 0 or index >= len(self._route_points):
            raise IndexError(index)
        points = tuple(point for position, point in enumerate(self._route_points) if position != index)
        request = {
            "connection_id": self._presentation_id,
            "core_connection_id": self._core_connection_id,
            "points": points,
            "routing_mode": self._routing_mode,
            "source_point": (float(self._visual_source.x()), float(self._visual_source.y())),
            "target_point": (float(self._visual_target.x()), float(self._visual_target.y())),
        }
        if is_instrumentation:
            kind, carrier_id, segment_index = self._instrumentation_route_identity
            request.update({
                "instrumentation_wiring": True,
                "carrier_kind": kind,
                "carrier_id": carrier_id,
                "segment_index": segment_index,
            })
            if not points:
                request["clear_route"] = True
        if is_draft:
            request["draft_connection_id"] = self._presentation_id
        self.route_edit_requested.emit(request)
        return points

    def insert_bend_at(self, position: QPointF) -> tuple[tuple[float, float], ...]:
        """Insert a bend at the closest projected point on any supported route."""
        px, py = float(position.x()), float(position.y())
        polyline = [
            (float(self._visual_source.x()), float(self._visual_source.y())),
            *self._route_points,
            (float(self._visual_target.x()), float(self._visual_target.y())),
        ]
        best_distance = float("inf")
        best_index = 0
        best_point = None
        for index, (start, end) in enumerate(zip(polyline, polyline[1:])):
            ax, ay = start
            bx, by = end
            dx, dy = bx - ax, by - ay
            length_sq = dx * dx + dy * dy
            if length_sq <= 0.0:
                continue
            ratio = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
            nearest = (ax + ratio * dx, ay + ratio * dy)
            distance = math.hypot(px - nearest[0], py - nearest[1])
            if distance < best_distance:
                best_distance = distance
                best_index = index
                best_point = nearest
        if best_point is None:
            raise ValueError("SLD connection has no non-zero route segment.")
        return self.insert_bend(best_index, best_point[0], best_point[1])

    def insert_instrumentation_bend_at(self, position: QPointF) -> tuple[tuple[float, float], ...]:
        """Insert a bend at a scene position near this physical conductor path."""
        if self._projection_source != "instrumentation_wiring" or self._instrumentation_route_identity is None:
            raise RuntimeError("Only a physical instrumentation wiring segment supports this route action.")
        px, py = float(position.x()), float(position.y())
        polyline = [
            (float(self._visual_source.x()), float(self._visual_source.y())),
            *self._route_points,
            (float(self._visual_target.x()), float(self._visual_target.y())),
        ]
        best_distance = float("inf")
        best_index = 0
        for index, (start, end) in enumerate(zip(polyline, polyline[1:])):
            ax, ay = start
            bx, by = end
            dx, dy = bx - ax, by - ay
            length_sq = dx * dx + dy * dy
            if length_sq <= 0.0:
                continue
            ratio = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length_sq))
            nearest = (ax + ratio * dx, ay + ratio * dy)
            distance = math.hypot(px - nearest[0], py - nearest[1])
            if distance < best_distance:
                best_distance = distance
                best_index = index
        return self.insert_bend(best_index, px, py)

    def contextMenuEvent(self, event) -> None:
        """Expose supported route editing actions on engineer-owned SLD paths."""
        can_edit = (
            self._projection_source == "instrumentation_wiring"
            and self._instrumentation_route_identity is not None
        ) or self._core_connection_id is not None or self._projection_source == "draft_network"
        if not can_edit:
            event.ignore()
            return
        menu = QMenu()
        add_bend_action = menu.addAction("Add bend here")
        remove_bend_action = None
        nearest_index = None
        if self._route_ownership == "engineer" and self._route_points:
            px, py = float(event.scenePos().x()), float(event.scenePos().y())
            distances = [
                math.hypot(px - point[0], py - point[1])
                for point in self._route_points
            ]
            nearest_index = min(range(len(distances)), key=distances.__getitem__)
            if distances[nearest_index] <= 14.0:
                remove_bend_action = menu.addAction(
                    f"Remove bend {nearest_index + 1}"
                )
        reset_action = None
        if (
            self._projection_source == "instrumentation_wiring"
            and self._instrumentation_route_identity is not None
            and self._route_ownership == "engineer"
        ):
            reset_action = menu.addAction("Reset to automatic route")
        selected = menu.exec(event.screenPos())
        if selected is add_bend_action:
            position = event.scenePos()
            if self._projection_source == "instrumentation_wiring":
                self.insert_instrumentation_bend_at(position)
            else:
                self.insert_bend_at(position)
            event.accept()
            return
        if remove_bend_action is not None and selected is remove_bend_action:
            self.remove_bend(nearest_index)
            event.accept()
            return
        if reset_action is not None and selected is reset_action:
            self.reset_instrumentation_route()
            event.accept()
            return
        event.ignore()

    def reset_instrumentation_route(self) -> None:
        """Request removal of engineer-owned bends for this physical segment."""
        if self._projection_source != "instrumentation_wiring" or self._instrumentation_route_identity is None:
            raise RuntimeError("Only a physical instrumentation wiring segment has a resettable route.")
        kind, carrier_id, segment_index = self._instrumentation_route_identity
        self.route_edit_requested.emit({
            "connection_id": self._presentation_id,
            "core_connection_id": None,
            "instrumentation_wiring": True,
            "carrier_kind": kind,
            "carrier_id": carrier_id,
            "segment_index": segment_index,
            "clear_route": True,
            "points": (),
        })

    def _rebuild_visual_path(self) -> None:
        """Rebuild the visible path from the last accepted realized route."""
        path = QPainterPath(QPointF(self._visual_source))
        for x, y in self._route_points:
            path.lineTo(QPointF(float(x), float(y)))
        path.lineTo(QPointF(self._visual_target))
        self.setPath(path)
        self._refresh_pen()

    def visual_state(self) -> str:
        return self._visual_state.value

    def route_points(self) -> tuple[tuple[float, float], ...]:
        return self._route_points


__all__ = ["SLDConnectionItem"]
