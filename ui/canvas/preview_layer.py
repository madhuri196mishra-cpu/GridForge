# ============================================================
# Author: Subhendu Mishra
# File: ui/canvas/preview_layer.py
# GridForge V2 — Canvas Preview Layer
# ============================================================
"""
Transient preview layer for the GridForge canvas.

PreviewLayer owns temporary graphics used while an interaction
is in progress.

Typical uses include:

    - Simple Wire connection preview;
    - cursor-to-bus preview;
    - placement preview;
    - temporary connection path for Simple Wire or equipment placement;
    - tool-specific transient geometry.

Architecture
------------

    Active Tool
         │
         ▼
    InteractionManager
         │
         ▼
    PreviewLayer
         │
         ▼
    QGraphicsScene
         │
         ▼
    Temporary QGraphicsItems

Ownership
---------
PreviewLayer owns the lifecycle of preview graphics.

Preview graphics:

    - are transient;
    - are never Core model objects;
    - are never persisted;
    - are never authoritative;
    - must be removed when the interaction is cancelled,
      completed, reset, or disposed.

PreviewLayer does NOT:

    - modify Core state;
    - create permanent model graphics;
    - manage tools;
    - manage selection;
    - perform snapping;
    - perform navigation;
    - perform electrical calculations;
    - decide tool behavior.

Renderer relationship
---------------------
Permanent model rendering belongs to RenderSystem and the
RendererRegistry.

PreviewLayer is intentionally separate because preview graphics
do not represent committed application state.

Qt Architecture
---------------
All Qt dependencies must be imported through:

    ui.core.qt

No direct PySide6/PyQt imports are permitted.
"""

from __future__ import annotations

from typing import Any, Iterable
import logging

from ui.core.qt import (
    QBrush,
    QColor,
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QLineF,
    QPainterPath,
    QPen,
    QPointF,
    QRectF,
    Qt,
)


class PreviewLayer:
    """
    Owner of transient canvas preview graphics.

    The class provides a small, deterministic API for tools and
    InteractionManager without exposing scene-management policy
    to individual tools.
    """

    # ========================================================
    # INITIALIZATION
    # ========================================================

    def __init__(
        self,
        scene: QGraphicsScene,
    ) -> None:
        """
        Initialize the preview layer.

        Parameters
        ----------
        scene:
            QGraphicsScene in which transient preview items are
            displayed.
        """

        if scene is None:
            raise ValueError(
                "scene must not be None."
            )

        self.scene = scene

        self._items: list[QGraphicsItem] = []
        self._owner_items: dict[str, list[QGraphicsItem]] = {}

    # ========================================================
    # SCENE ACCESS
    # ========================================================

    def get_scene(
        self,
    ) -> QGraphicsScene:
        """
        Return the scene managed by the preview layer.
        """

        return self.scene

    # ========================================================
    # ADD PREVIEW
    # ========================================================

    def add(
        self,
        item: QGraphicsItem,
    ) -> QGraphicsItem:
        """
        Add one transient graphics item to the preview layer.

        The item must either:

            - not currently belong to a scene; or
            - already belong to this preview layer's scene.

        An item belonging to another scene is rejected because a
        QGraphicsItem cannot be owned by two scenes.

        Duplicate ownership by this PreviewLayer is ignored.

        Returns
        -------
        QGraphicsItem
            The supplied item.

        Raises
        ------
        ValueError
            If item is None.

        TypeError
            If item is not a QGraphicsItem.

        RuntimeError
            If item already belongs to another scene.
        """

        if item is None:
            raise ValueError(
                "item must not be None."
            )

        if not isinstance(
            item,
            QGraphicsItem,
        ):
            raise TypeError(
                "item must be a QGraphicsItem."
            )

        # ----------------------------------------------------
        # Scene ownership invariant.
        #
        # A graphics item may be adopted when unattached or
        # when it already belongs to this exact scene.
        # ----------------------------------------------------

        item_scene = item.scene()

        if (
            item_scene is not None
            and item_scene is not self.scene
        ):
            raise RuntimeError(
                "Preview item is already attached "
                "to a different scene."
            )

        # ----------------------------------------------------
        # Prevent accidental duplicate ownership.
        # ----------------------------------------------------

        if item not in self._items:
            self._items.append(
                item
            )

        # ----------------------------------------------------
        # Attach unattached item to the managed scene.
        # ----------------------------------------------------

        if item_scene is None:
            self.scene.addItem(
                item
            )

        return item

    # --------------------------------------------------------

    def add_items(
        self,
        items: Iterable[QGraphicsItem],
    ) -> tuple[QGraphicsItem, ...]:
        """
        Add multiple transient graphics items.

        If an item violates the scene-ownership invariant,
        ``add()`` raises and the operation stops at that item.
        """

        if items is None:
            raise ValueError(
                "items must not be None."
            )

        added = []

        for item in items:
            added.append(
                self.add(
                    item
                )
            )

        return tuple(
            added
        )

    # ========================================================
    # SEMANTIC PLACEMENT PREVIEW
    # ========================================================

    def show_polyline(self, owner: str, points: Iterable[Any]) -> tuple[QGraphicsItem, ...]:
        """Replace one owner's preview with a transient polyline.

        The owner token isolates an interaction from previews owned by other
        tools. Coordinates are presentation-only and are never persisted here.
        """
        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("preview owner must be a non-empty string.")
        normalized = tuple(self._point(point) for point in points)
        if len(normalized) < 2:
            raise ValueError("A preview polyline requires at least two points.")
        self.clear_owner(owner)
        created = []
        for start, end in zip(normalized, normalized[1:]):
            if start == end:
                continue
            item = QGraphicsLineItem(QLineF(start, end))
            self.add(item)
            created.append(item)
        self._owner_items[owner] = created
        return tuple(created)

    def show_connection_preview(
        self,
        owner: str,
        points: Iterable[Any],
        *,
        target_position: Any,
        state: str,
        reason: str = "",
    ) -> tuple[QGraphicsItem, ...]:
        """Render a transient route and an explicit, accessible endpoint state."""
        if state not in {"pending_source", "valid_target", "invalid_target", "ambiguous", "no_target"}:
            raise ValueError(f"Unsupported connection preview state: {state!r}")
        normalized = tuple(self._point(point) for point in points)
        if normalized and len(normalized) < 2:
            raise ValueError("A connection preview route must contain at least two points.")
        target = self._point(target_position)
        palette = {
            "pending_source": "#2f80ed",
            "valid_target": "#16834a",
            "invalid_target": "#c0392b",
            "ambiguous": "#b7791f",
            "no_target": "#718096",
        }
        color = QColor(palette[state])
        scene = self.get_scene()
        scale = 1.0
        views_getter = getattr(scene, "views", None)
        if callable(views_getter):
            views = tuple(views_getter())
            if views:
                try:
                    candidate = abs(float(views[0].transform().m11()))
                    if candidate > 1e-9:
                        scale = candidate
                except (AttributeError, TypeError, ValueError, RuntimeError):
                    pass
        radius = 6.0 / scale
        self.clear_owner(owner)
        created: list[QGraphicsItem] = []
        line_pen = QPen(color, 2.2 / scale, Qt.PenStyle.DashLine)
        for start, end in zip(normalized, normalized[1:]):
            if start == end:
                continue
            line = QGraphicsLineItem(QLineF(start, end))
            line.setPen(line_pen)
            line.setZValue(100000.0)
            line.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            if reason:
                line.setToolTip(reason)
            self.add(line)
            created.append(line)

        marker_rect = QRectF(
            target.x() - radius,
            target.y() - radius,
            radius * 2.0,
            radius * 2.0,
        )
        marker_pen = QPen(color, 2.0 / scale)
        no_brush = QBrush(Qt.BrushStyle.NoBrush)
        if state in {"pending_source", "valid_target"}:
            marker: QGraphicsItem = QGraphicsEllipseItem(marker_rect)
            marker.setBrush(QBrush(color) if state == "valid_target" else no_brush)
        elif state == "invalid_target":
            marker = QGraphicsRectItem(marker_rect)
            marker.setBrush(no_brush)
        elif state == "ambiguous":
            diamond = QPainterPath()
            diamond.moveTo(target.x(), target.y() - radius * 1.35)
            diamond.lineTo(target.x() + radius * 1.35, target.y())
            diamond.lineTo(target.x(), target.y() + radius * 1.35)
            diamond.lineTo(target.x() - radius * 1.35, target.y())
            diamond.closeSubpath()
            marker = QGraphicsPathItem(diamond)
            marker.setBrush(no_brush)
        else:
            cross = QPainterPath()
            cross.moveTo(target.x() - radius, target.y())
            cross.lineTo(target.x() + radius, target.y())
            cross.moveTo(target.x(), target.y() - radius)
            cross.lineTo(target.x(), target.y() + radius)
            marker = QGraphicsPathItem(cross)
            marker.setBrush(no_brush)
        marker.setPen(marker_pen)
        marker.setZValue(100001.0)
        marker.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        marker.setToolTip(reason or state.replace("_", " ").title())
        self.add(marker)
        created.append(marker)
        self._owner_items[owner] = created
        return tuple(created)

    def clear_owner(self, owner: str) -> int:
        """Remove only the transient graphics registered to one owner."""
        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("preview owner must be a non-empty string.")
        items = tuple(self._owner_items.pop(owner, ()))
        return self.remove_items(items)

    def items_for_owner(self, owner: str) -> tuple[QGraphicsItem, ...]:
        """Return the currently owned preview items for one interaction."""
        return tuple(self._owner_items.get(owner, ()))

    def add_items_for_owner(
        self,
        owner: str,
        items: Iterable[QGraphicsItem],
    ) -> tuple[QGraphicsItem, ...]:
        """Add transient graphics under one interaction's cleanup ownership."""
        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("preview owner must be a non-empty string.")
        added = self.add_items(items)
        owned = self._owner_items.setdefault(owner, [])
        for item in added:
            if item not in owned:
                owned.append(item)
        return added

    def show_segment(self, start: Any, end: Any) -> None:
        """Show one transient cursor-to-endpoint placement segment."""
        self.clear()
        self.add(
            QGraphicsLineItem(
                QLineF(
                    self._point(start),
                    self._point(end),
                )
            )
        )

    def show_bus(self, center: Any, *, presentation: Any = None) -> None:
        """Show transient Bus geometry from the same canonical definition as commit."""
        from ui.sld.bus_presentation import DEFAULT_SLD_BUS_PRESENTATION
        definition = DEFAULT_SLD_BUS_PRESENTATION if presentation is None else presentation
        if not hasattr(definition, "start") or not hasattr(definition, "end"):
            raise TypeError("presentation must provide canonical Bus start/end geometry")
        point = self._point(center)
        start = definition.start
        end = definition.end
        self.show_segment(
            (point.x() + float(start[0]), point.y() + float(start[1])),
            (point.x() + float(end[0]), point.y() + float(end[1])),
        )

    @staticmethod
    def _point(value: Any) -> QPointF:
        if hasattr(value, "x") and hasattr(value, "y"):
            x = value.x() if callable(value.x) else value.x
            y = value.y() if callable(value.y) else value.y
            return QPointF(float(x), float(y))
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            return QPointF(float(value[0]), float(value[1]))
        raise TypeError("Preview position must expose x/y coordinates.")

    # ========================================================
    # REMOVE PREVIEW
    # ========================================================

    def remove(
        self,
        item: QGraphicsItem,
    ) -> bool:
        """
        Remove one preview item.

        Returns
        -------
        bool
            True when the item was owned by this preview layer.
        """

        if item is None:
            return False

        owned = any(candidate is item for candidate in self._items) or any(
            candidate is item
            for owned_items in self._owner_items.values()
            for candidate in owned_items
        )
        if not owned:
            return False

        # Detach from Qt while the wrapper is still reachable. A deleted
        # C++ object raises RuntimeError/ReferenceError; that wrapper no longer
        # has a scene representation, so its Python ownership can be released.
        # For any other failure, retain ownership so a later cleanup attempt
        # can retry instead of losing the only record of a possibly live item.
        try:
            item_scene = item.scene()
            if item_scene is self.scene:
                self.scene.removeItem(item)
        except (RuntimeError, ReferenceError):
            self._forget_owned_item(item)
            return True

        self._forget_owned_item(item)
        return True

    def _forget_owned_item(self, item: QGraphicsItem) -> None:
        """Remove one item from Python ownership indexes by object identity."""
        self._items[:] = [
            candidate for candidate in self._items if candidate is not item
        ]
        for owner, owned_items in tuple(self._owner_items.items()):
            owned_items[:] = [
                candidate for candidate in owned_items if candidate is not item
            ]
            if not owned_items:
                self._owner_items.pop(owner, None)

    # --------------------------------------------------------

    def remove_items(
        self,
        items: Iterable[QGraphicsItem],
    ) -> int:
        """
        Remove multiple preview items.

        Returns
        -------
        int
            Number of items removed from this preview layer.
        """

        if items is None:
            raise ValueError(
                "items must not be None."
            )

        removed = 0

        for item in tuple(
            items
        ):
            if self.remove(
                item
            ):
                removed += 1

        return removed

    # ========================================================
    # CLEAR
    # ========================================================

    def clear_preview(
        self,
    ) -> None:
        """Remove transient preview graphics without touching committed items.

        Failed detach operations retain their ownership entries for a later
        retry. One failing item must not prevent independent previews from
        being cleaned up.
        """
        for item in tuple(self._items):
            try:
                self.remove(item)
            except Exception:
                # Do not discard ownership when a live Qt item could not be
                # detached. The retained entry is the only safe retry handle.
                logging.getLogger(__name__).exception(
                    "Preview item cleanup failed; ownership retained for retry."
                )

    def clear(
        self,
    ) -> None:
        """Backward-compatible preview-only cleanup alias."""
        self.clear_preview()

    # ========================================================
    # QUERY
    # ========================================================

    def items(
        self,
    ) -> tuple[QGraphicsItem, ...]:
        """
        Return a snapshot of currently owned preview items.
        """

        return tuple(
            self._items
        )

    # --------------------------------------------------------

    def count(
        self,
    ) -> int:
        """
        Return the number of active preview items.
        """

        return len(
            self._items
        )

    # --------------------------------------------------------

    def is_empty(
        self,
    ) -> bool:
        """
        Return True when no preview graphics are active.
        """

        return not self._items

    # --------------------------------------------------------

    def contains(
        self,
        item: QGraphicsItem,
    ) -> bool:
        """
        Return True when the item belongs to this preview layer.
        """

        return item in self._items

    # ========================================================
    # REPLACE
    # ========================================================

    def replace(
        self,
        items: Iterable[QGraphicsItem],
    ) -> tuple[QGraphicsItem, ...]:
        """
        Replace the complete transient preview set.

        Existing preview graphics are removed before the new
        items are added.
        """

        if items is None:
            raise ValueError(
                "items must not be None."
            )

        self.clear()

        return self.add_items(
            items
        )

    # ========================================================
    # VISIBILITY
    # ========================================================

    def set_visible(
        self,
        visible: bool,
    ) -> None:
        """
        Set visibility of all preview graphics.
        """

        if not isinstance(
            visible,
            bool,
        ):
            raise TypeError(
                "visible must be a bool."
            )

        for item in tuple(
            self._items
        ):
            item.setVisible(
                visible
            )

    # --------------------------------------------------------

    def is_visible(
        self,
    ) -> bool:
        """
        Return True when at least one preview item is visible.

        If the layer contains no items, this returns False.
        """

        if not self._items:
            return False

        return any(
            item.isVisible()
            for item in self._items
        )

    # ========================================================
    # UPDATE
    # ========================================================

    def update(
        self,
    ) -> None:
        """
        Request a visual update for all preview items.
        """

        for item in tuple(
            self._items
        ):
            item.update()

    # ========================================================
    # RESET / DISPOSE
    # ========================================================

    def reset(
        self,
    ) -> None:
        """
        Reset transient preview state.
        """

        self.clear()

    # --------------------------------------------------------

    def dispose(
        self,
    ) -> None:
        """
        Release all transient preview graphics.

        The scene itself is not owned by PreviewLayer and is not
        destroyed.
        """

        self.clear()

    # ========================================================
    # DEBUG STATE
    # ========================================================

    def get_state(
        self,
    ) -> dict[str, Any]:
        """
        Return diagnostic preview state.
        """

        return {
            "scene": self.scene is not None,
            "item_count": len(
                self._items
            ),
            "visible": self.is_visible(),
        }

    # ========================================================
    # REPRESENTATION
    # ========================================================

    def __repr__(
        self,
    ) -> str:
        """
        Return a concise diagnostic representation.
        """

        return (
            "PreviewLayer("
            f"items={len(self._items)}"
            ")"
        )


# ============================================================
# PUBLIC API
# ============================================================

__all__ = [
    "PreviewLayer",
]
