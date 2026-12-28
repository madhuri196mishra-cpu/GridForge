# ============================================================
# File: ui/items/bus_item.py
# GridForge V2 — Bus Graphics Item
# Author: Subhendu Mishra
# ============================================================

"""Presentation-only Bus graphics realization.

BusItem is a specialized SLD graphics projection. It receives stable identity
and presentation geometry; it does not retain or depend on an authoritative
Core Bus object.

Architecture
------------

    SLDCanvasSnapshot / presentation data
                    │
                    ▼
                 BusItem
                    │
                    ▼
              QGraphicsScene

BusItem owns graphical state only: geometry, appearance, selection projection,
and graphical movement. Electrical truth and application mutation remain
outside the graphics item.
"""

from __future__ import annotations

from typing import Any, Optional

from core.model.endpoint_reference import is_canonical_bus_attachment_id
from ui.core.qt import (
    QBrush,
    QGraphicsItem,
    QGraphicsObject,
    QPainter,
    QPen,
    QPointF,
    QRectF,
    Qt,
    Signal,
)

from .base_item import BaseItem
from ui.sld.bus_presentation import DEFAULT_SLD_BUS_PRESENTATION
from ui.styling.presentation_style import VisualState, visual_brush, visual_pen


class BusItem(BaseItem):
    """Specialized presentation projection for one SLD bus node."""

    # Consumed by the semantic canvas hit adapter; electrical identity remains
    # the existing object_id and attachment_id pair.
    sld_node_kind = "bus"

    DEFAULT_RADIUS = 8.0
    DEFAULT_LINE_WIDTH = 1.5

    position_changed = Signal(object)
    geometry_changed = Signal()

    def __init__(
        self,
        object_id: Any,
        position: Optional[QPointF] = None,
        radius: float = DEFAULT_RADIUS,
        parent: Optional[QGraphicsObject] = None,
        start: Optional[QPointF] = None,
        end: Optional[QPointF] = None,
        attachment_count: int = DEFAULT_SLD_BUS_PRESENTATION.attachment_count,
    ) -> None:
        super().__init__(object_id=object_id, parent=parent)
        self._validate_radius(radius)
        self._radius = float(radius)
        if isinstance(attachment_count, bool) or not isinstance(attachment_count, int) or attachment_count < 2:
            raise ValueError("attachment_count must be at least two")
        self._attachment_count = int(attachment_count)
        self._start = QPointF(*DEFAULT_SLD_BUS_PRESENTATION.start) if start is None else QPointF(float(start.x()), float(start.y()))
        self._end = QPointF(*DEFAULT_SLD_BUS_PRESENTATION.end) if end is None else QPointF(float(end.x()), float(end.y()))
        self._validate_bus_span()

        self.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemIsSelectable,
            True,
        )
        self.setFlag(
            QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges,
            True,
        )

        self._visual_state = VisualState.NORMAL
        self.setAcceptHoverEvents(True)
        self._pen = visual_pen("bus", VisualState.NORMAL, width=self.DEFAULT_LINE_WIDTH)
        self._brush = visual_brush("bus", VisualState.NORMAL)
        self._suppress_position_signal = False

        if position is not None:
            self._validate_point(position, "position")
            self.set_scene_position(float(position.x()), float(position.y()))

    def get_scene_position(self) -> tuple[float, float]:
        """Return graphical scene position only."""
        position = self.scenePos()
        return float(position.x()), float(position.y())

    def set_scene_position(self, x: float, y: float) -> None:
        """Set graphical position without touching Core state."""
        self._validate_coordinate(x, "x")
        self._validate_coordinate(y, "y")

        old_x, old_y = self.get_scene_position()
        new_x, new_y = float(x), float(y)
        if old_x == new_x and old_y == new_y:
            return

        self._suppress_position_signal = True
        try:
            super().set_scene_position(new_x, new_y)
        finally:
            self._suppress_position_signal = False

        self.position_changed.emit(QPointF(new_x, new_y))

    def itemChange(self, change: Any, value: Any) -> Any:
        """Observe Qt-driven graphical position changes only."""
        result = super().itemChange(change, value)
        if (
            change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged
            and value is not None
            and not self._suppress_position_signal
        ):
            self._validate_point(value, "position")
            self.position_changed.emit(QPointF(value.x(), value.y()))
        elif change in {
            QGraphicsItem.GraphicsItemChange.ItemTransformHasChanged,
            QGraphicsItem.GraphicsItemChange.ItemRotationHasChanged,
            QGraphicsItem.GraphicsItemChange.ItemScaleHasChanged,
            QGraphicsItem.GraphicsItemChange.ItemTransformOriginPointHasChanged,
        }:
            # Qt reports rotation, scale and transform-origin mutations with
            # dedicated change enums; they do not necessarily emit the generic
            # ItemTransformHasChanged notification. SnapSystem relies on this
            # signal to rebuild scene-space Bus bounds and attachment anchors.
            self.geometry_changed.emit()
        return result

    @property
    def start(self) -> QPointF:
        return QPointF(self._start)

    @property
    def end(self) -> QPointF:
        return QPointF(self._end)

    def set_span(self, start: QPointF, end: QPointF) -> None:
        self._validate_point(start, "start")
        self._validate_point(end, "end")
        self.prepareGeometryChange()
        self._start = QPointF(float(start.x()), float(start.y()))
        self._end = QPointF(float(end.x()), float(end.y()))
        self._validate_bus_span()
        self.update()
        self.geometry_changed.emit()

    def set_orientation(self, angle_deg: float) -> None:
        self.setRotation(float(angle_deg))

    def attachment_position(self, attachment_id: str) -> QPointF:
        if not is_canonical_bus_attachment_id(attachment_id):
            raise ValueError(
                "attachment_id must use the canonical non-negative 'attachment-N' form"
            )
        index = int(attachment_id.removeprefix("attachment-"))
        if index >= self._attachment_count:
            raise ValueError(f"attachment index {index} is outside the configured range")
        span = self._end - self._start
        length_sq = span.x() * span.x() + span.y() * span.y()
        if length_sq <= 0.0:
            return QPointF(self._start)
        fraction = index / float(self._attachment_count - 1)
        local = QPointF(self._start.x() + span.x() * fraction, self._start.y() + span.y() * fraction)
        return self.mapToScene(local)

    def snap_points(self) -> tuple[dict[str, Any], ...]:
        """Expose deterministic Bus attachment candidates, not only the Bus center."""
        candidates = []
        for index in range(0, self._attachment_count):
            attachment_id = f"attachment-{index}"
            candidates.append({
                "position": self.attachment_position(attachment_id),
                "object_id": self.object_id,
                "attachment_id": attachment_id,
                "bus_id": str(self.object_id),
            })
        return tuple(candidates)

    def boundingRect(self) -> QRectF:
        """Return the local Bus-bar bounds including the configured span."""
        left = min(self._start.x(), self._end.x()) - self._radius
        top = min(self._start.y(), self._end.y()) - self._radius
        width = abs(self._end.x() - self._start.x()) + 2.0 * self._radius
        height = abs(self._end.y() - self._start.y()) + 2.0 * self._radius
        return QRectF(left, top, width, height)

    def paint(
        self,
        painter: QPainter,
        option: Any,
        widget: Optional[Any] = None,
    ) -> None:
        """Paint the Bus symbol without evaluating engineering semantics."""
        del option, widget
        if painter is None:
            return
        state = self._visual_state
        if state in {VisualState.NORMAL, VisualState.HOVER}:
            state = VisualState.SELECTED if self.isSelected() else (
                VisualState.HOVER if self.isUnderMouse() else VisualState.NORMAL
            )
        painter.setPen(visual_pen("bus", state, width=self.DEFAULT_LINE_WIDTH))
        painter.setBrush(visual_brush("bus", state))
        painter.drawLine(self._start, self._end)
        painter.drawEllipse(QRectF(self._start.x() - self._radius, self._start.y() - self._radius, self._radius * 2.0, self._radius * 2.0))
        painter.drawEllipse(QRectF(self._end.x() - self._radius, self._end.y() - self._radius, self._radius * 2.0, self._radius * 2.0))


    def set_visual_state(self, state: VisualState | str) -> None:
        self._visual_state = state if isinstance(state, VisualState) else VisualState(str(state).lower())
        self.update()

    def hoverEnterEvent(self, event: Any) -> None:
        if self._visual_state == VisualState.NORMAL:
            self._visual_state = VisualState.HOVER
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event: Any) -> None:
        if self._visual_state == VisualState.HOVER:
            self._visual_state = VisualState.NORMAL
        self.update()
        super().hoverLeaveEvent(event)

    def set_radius(self, radius: float) -> None:
        """Change visual Bus radius."""
        self._validate_radius(radius)
        radius = float(radius)
        if radius == self._radius:
            return
        self.prepareGeometryChange()
        self._radius = radius
        self.update()
        self.geometry_changed.emit()

    def get_radius(self) -> float:
        """Return visual Bus radius."""
        return self._radius

    def set_pen(self, pen: QPen) -> None:
        """Set visual outline pen."""
        if not isinstance(pen, QPen):
            raise TypeError("pen must be a QPen.")
        self._pen = QPen(pen)
        self.update()

    def get_pen(self) -> QPen:
        """Return a copy of the visual outline pen."""
        return QPen(self._pen)

    def set_brush(self, brush: QBrush) -> None:
        """Set visual fill brush."""
        if not isinstance(brush, QBrush):
            raise TypeError("brush must be a QBrush.")
        self._brush = QBrush(brush)
        self.update()

    def get_brush(self) -> QBrush:
        """Return a copy of the visual fill brush."""
        return QBrush(self._brush)

    def set_visual_selected(self, selected: bool) -> None:
        """Set graphical selection projection only."""
        self.set_graphical_selected(selected)

    def is_visual_selected(self) -> bool:
        """Return graphical selection state."""
        return self.is_selected()

    def get_state(self) -> dict[str, Any]:
        """Return presentation-only diagnostic state."""
        state = super().get_state()
        state.update(
            {
                "radius": self._radius,
                "start": (self._start.x(), self._start.y()),
                "end": (self._end.x(), self._end.y()),
                "orientation": float(self.rotation()),
                "movable": bool(
                    self.flags() & QGraphicsItem.GraphicsItemFlag.ItemIsMovable
                ),
                "visual_state": self._visual_state.value,
                "selectable": bool(
                    self.flags()
                    & QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
                ),
            }
        )
        return state

    def _validate_bus_span(self) -> None:
        for point, name in ((self._start, "start"), (self._end, "end")):
            self._validate_point(point, name)
        if self._start.x() == self._end.x() and self._start.y() == self._end.y():
            raise ValueError("Bus span must have non-zero length.")

    @staticmethod
    def _validate_coordinate(value: Any, name: str) -> None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise TypeError(f"{name} must be a numeric value.")

    @staticmethod
    def _validate_radius(radius: Any) -> None:
        if isinstance(radius, bool) or not isinstance(radius, (int, float)):
            raise TypeError("radius must be a numeric value.")
        if radius <= 0:
            raise ValueError("radius must be greater than zero.")

    @staticmethod
    def _validate_point(point: Any, name: str) -> None:
        if point is None:
            raise ValueError(f"{name} must not be None.")
        if not callable(getattr(point, "x", None)):
            raise TypeError(f"{name} must provide x().")
        if not callable(getattr(point, "y", None)):
            raise TypeError(f"{name} must provide y().")

    def __repr__(self) -> str:
        """Return a concise diagnostic representation."""
        x, y = self.get_scene_position()
        return (
            "BusItem("
            f"object_id={self.object_id!r}, "
            f"position=({x:.2f}, {y:.2f}), "
            f"radius={self._radius:.2f}, "
            f"selected={self.is_selected()}"
            ")"
        )


__all__ = ["BusItem"]
