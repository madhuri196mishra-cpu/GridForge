# ============================================================
# File: ui/canvas/symbol_preview_item.py
# GridForge V2 — Transient Symbol Preview Item
# Author: Subhendu Mishra
# ============================================================
"""Transient Qt realization of canonical renderer-neutral SLD symbols."""

from __future__ import annotations

from math import isfinite
from types import MappingProxyType
from typing import Any, Mapping

from ui.core.qt import QBrush, QGraphicsEllipseItem, QGraphicsItem, QLineF, QPainter, QPen, QRectF, QTransform, Qt
from ui.equipment.symbol.symbol_definition import SymbolDefinition
from ui.styling.presentation_style import VisualState, visual_brush, visual_pen, visual_font, token_color
from ui.sld.bus_presentation import SLDBusPresentationDefinition




class DraftEndpointMarkerItem(QGraphicsEllipseItem):
    """Selectable presentation marker for one canonical DraftNetwork endpoint."""

    def __init__(
        self,
        *,
        draft_id: str,
        equipment_type: str,
        endpoint_kind: str,
        endpoint_name: str,
        anchor: tuple[float, float],
        parent: QGraphicsItem,
    ) -> None:
        self.draft_id = str(draft_id)
        self.draft_equipment_type = str(equipment_type).strip().lower()
        self.endpoint_kind = str(endpoint_kind)
        self.equipment_id = self.draft_id
        self.terminal_role = endpoint_name if endpoint_kind == "terminal" else None
        self.attachment_id = endpoint_name if endpoint_kind == "bus_attachment" else None
        self.terminal_id = (
            f"{self.draft_id}:{endpoint_name}" if endpoint_kind == "terminal" else None
        )
        if not self.draft_id or not self.draft_equipment_type or endpoint_kind not in {"terminal", "bus_attachment"}:
            raise ValueError("Draft endpoint marker requires canonical draft identity and endpoint kind.")
        if not isinstance(endpoint_name, str) or not endpoint_name.strip():
            raise ValueError("Draft endpoint marker requires a non-empty role or attachment ID.")
        self.object_id = (
            (self.draft_id, "DRAFT_TERMINAL", endpoint_name)
            if endpoint_kind == "terminal"
            else (self.draft_id, "DRAFT_BUS_ATTACHMENT", endpoint_name)
        )
        self.terminal_selection_kind = (
            "draft_equipment_terminal" if endpoint_kind == "terminal" else "draft_bus_attachment"
        )
        self._interaction_state = "normal"
        self._visibility_mode = "on_hover"
        self._zoom_level = 1.0
        self._parent_active = False
        super().__init__(-3.0, -3.0, 6.0, 6.0, parent)
        self.setPos(float(anchor[0]), float(anchor[1]))
        self.setZValue(6.0)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsFocusable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setAcceptHoverEvents(True)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        label = f"Draft {self.draft_equipment_type} {self.draft_id}"
        if endpoint_kind == "terminal":
            label += f" — terminal {endpoint_name}"
        else:
            label += f" — Bus attachment {endpoint_name}"
        self.setToolTip(label)
        self._refresh_appearance()

    def set_visibility_mode(self, mode: str, *, parent_active: bool = False) -> None:
        if mode not in {"always", "on_hover", "hidden", "auto"}:
            raise ValueError(f"Unsupported draft endpoint visibility mode: {mode!r}.")
        self._visibility_mode = mode
        self._parent_active = bool(parent_active)
        self._refresh_visibility()

    def set_zoom_level(self, level: float) -> None:
        value = float(level)
        if not isfinite(value) or value <= 0.0:
            raise ValueError("Draft endpoint marker zoom level must be finite and positive.")
        self._zoom_level = value
        self._refresh_visibility()

    def set_interaction_state(self, state: str) -> None:
        allowed = {"normal", "hover", "selected", "source", "valid_target", "invalid_target", "ambiguous"}
        if state not in allowed:
            raise ValueError(f"Unsupported draft endpoint marker state: {state!r}.")
        self._interaction_state = state
        self._refresh_appearance()

    def _refresh_visibility(self) -> None:
        transient = self._interaction_state != "normal"
        mode = self._visibility_mode
        if mode == "auto":
            mode = "hidden" if self._zoom_level < 0.60 else "on_hover" if self._zoom_level < 1.35 else "always"
        self.setVisible(mode == "always" or self._parent_active or self.isSelected() or transient)

    def _refresh_appearance(self) -> None:
        state = "selected" if self.isSelected() and self._interaction_state in {"normal", "hover"} else self._interaction_state
        styles = {
            "normal": (Qt.GlobalColor.white, Qt.GlobalColor.darkBlue, 1.4),
            "hover": (Qt.GlobalColor.cyan, Qt.GlobalColor.darkBlue, 1.8),
            "selected": (Qt.GlobalColor.yellow, Qt.GlobalColor.darkBlue, 2.0),
            "source": (Qt.GlobalColor.blue, Qt.GlobalColor.darkBlue, 2.0),
            "valid_target": (Qt.GlobalColor.green, Qt.GlobalColor.darkGreen, 2.0),
            "invalid_target": (Qt.GlobalColor.red, Qt.GlobalColor.darkRed, 2.0),
            "ambiguous": (Qt.GlobalColor.yellow, Qt.GlobalColor.darkRed, 2.0),
        }
        fill, outline, width = styles[state]
        self.setBrush(QBrush(fill))
        self.setPen(QPen(outline, width))
        self._refresh_visibility()

    def itemChange(self, change: Any, value: Any) -> Any:
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self._refresh_appearance()
        return result

    def hoverEnterEvent(self, event: Any) -> None:
        if self._interaction_state == "normal":
            self._interaction_state = "hover"
            self._refresh_appearance()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event: Any) -> None:
        if self._interaction_state == "hover":
            self._interaction_state = "normal"
            self._refresh_appearance()
        super().hoverLeaveEvent(event)

class SymbolPreviewItem(QGraphicsItem):
    """Temporary canvas realization driven exclusively by SymbolDefinition."""

    def __init__(
        self,
        definition: SymbolDefinition,
        *,
        position: Any,
        rotation: float = 0.0,
        presentation_state: Mapping[str, Any] | None = None,
        draft_id: str | None = None,
        terminal_names: tuple[str, ...] = (),
        element_type: str = "",
        preview_opacity: float | None = None,
    ) -> None:
        if not isinstance(definition, SymbolDefinition):
            raise TypeError("definition must be a SymbolDefinition.")
        super().__init__()
        self._definition = definition
        self._draft_id = draft_id
        self._terminal_names = tuple(terminal_names)
        self._element_type = str(element_type)
        self._presentation_state = MappingProxyType(dict(presentation_state or {}))
        self._visual_state = VisualState.PREVIEW
        if preview_opacity is not None:
            preview_opacity = float(preview_opacity)
            if not isfinite(preview_opacity) or not 0.0 <= preview_opacity <= 1.0:
                raise ValueError("preview_opacity must be finite and between zero and one.")
            self.setOpacity(preview_opacity)
        self._solid_preview = preview_opacity is not None
        state = self._presentation_state
        mirror_x = bool(state.get("mirror_x", False))
        mirror_y = bool(state.get("mirror_y", False))
        scale = float(state.get("scale", 1.0))
        if not isfinite(scale) or scale <= 0.0:
            raise ValueError("Draft symbol scale must be finite and greater than zero.")
        self.setPos(self._point(position))
        self.setTransform(
            QTransform.fromScale(
                -1.0 if mirror_x else 1.0,
                -1.0 if mirror_y else 1.0,
            )
        )
        self.setScale(scale)
        self.setRotation(float(rotation))
        self.setVisible(bool(state.get("visible", True)))
        selectable = self._draft_id is not None
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, selectable)
        # Committed draft symbols are selectable. Identity-free clipboard
        # previews remain non-interactive and cannot enter domain selection.
        self.setAcceptedMouseButtons(
            Qt.MouseButton.LeftButton if selectable else Qt.MouseButton.NoButton
        )
        self.setAcceptHoverEvents(selectable)
        self._terminal_visibility_mode = "on_hover"
        self._terminal_zoom_level = 1.0
        self._terminal_parent_active = False
        self._terminal_markers = self._create_endpoint_markers() if selectable else ()
        self._refresh_terminal_marker_visibility()

    @property
    def object_id(self) -> str | None:
        return self._draft_id

    @property
    def is_draft_presentation(self) -> bool:
        return self._draft_id is not None

    def _create_endpoint_markers(self) -> tuple[DraftEndpointMarkerItem, ...]:
        markers = []
        if self._element_type.strip().lower() == "bus":
            bus_definition = SLDBusPresentationDefinition.from_mapping(
                self._presentation_state
            )
            for index in range(bus_definition.attachment_count):
                attachment_id = f"attachment-{index}"
                anchor = bus_definition.attachment_position(attachment_id)
                markers.append(DraftEndpointMarkerItem(
                    draft_id=str(self._draft_id),
                    equipment_type=self._element_type,
                    endpoint_kind="bus_attachment",
                    endpoint_name=attachment_id,
                    anchor=(float(anchor[0]), float(anchor[1])),
                    parent=self,
                ))
            return tuple(markers)
        for role in self._terminal_names:
            anchor = self._definition.get_terminal_anchor(role)
            markers.append(DraftEndpointMarkerItem(
                draft_id=str(self._draft_id),
                equipment_type=self._element_type,
                endpoint_kind="terminal",
                endpoint_name=role,
                anchor=(float(anchor[0]), float(anchor[1])),
                parent=self,
            ))
        return tuple(markers)

    @property
    def terminal_markers(self) -> tuple[DraftEndpointMarkerItem, ...]:
        return self._terminal_markers

    def set_terminal_visibility_mode(self, mode: str) -> None:
        if mode not in {"always", "on_hover", "hidden", "auto"}:
            raise ValueError(f"Unsupported draft terminal visibility mode: {mode!r}.")
        self._terminal_visibility_mode = mode
        self._refresh_terminal_marker_visibility()

    def set_terminal_zoom_level(self, level: float) -> None:
        value = float(level)
        if not isfinite(value) or value <= 0.0:
            raise ValueError("Draft terminal marker zoom level must be finite and positive.")
        self._terminal_zoom_level = value
        self._refresh_terminal_marker_visibility()

    def _refresh_terminal_marker_visibility(self) -> None:
        for marker in self._terminal_markers:
            marker.set_visibility_mode(
                self._terminal_visibility_mode,
                parent_active=self._terminal_parent_active,
            )
            marker.set_zoom_level(self._terminal_zoom_level)

    def hoverEnterEvent(self, event: Any) -> None:
        self._terminal_parent_active = True
        self._refresh_terminal_marker_visibility()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event: Any) -> None:
        self._terminal_parent_active = bool(self.isSelected())
        self._refresh_terminal_marker_visibility()
        super().hoverLeaveEvent(event)

    def itemChange(self, change: Any, value: Any) -> Any:
        result = super().itemChange(change, value)
        if change == QGraphicsItem.GraphicsItemChange.ItemSelectedHasChanged:
            self._terminal_parent_active = bool(value)
            self._refresh_terminal_marker_visibility()
        elif change == QGraphicsItem.GraphicsItemChange.ItemSceneHasChanged:
            # Draft symbols can be realized after the SLD editor's saved
            # visibility/zoom preferences have already been applied. Inherit
            # the scene policy on attachment just like committed EquipmentItem
            # projections, rather than silently reverting to on-hover/1.0.
            scene = self.scene()
            mode = scene.property("gridforge_terminal_visibility_mode") if scene is not None else None
            if mode in {"always", "on_hover", "hidden", "auto"}:
                self.set_terminal_visibility_mode(mode)
            zoom_level = scene.property("gridforge_terminal_zoom_level") if scene is not None else None
            if isinstance(zoom_level, (int, float)) and not isinstance(zoom_level, bool):
                self.set_terminal_zoom_level(float(zoom_level))
        return result

    def snap_points(self):
        if self._draft_id is None:
            return ()
        from ui.core.qt import QPointF

        if self._element_type.strip().lower() == "bus":
            # Bus placement is represented by electrical attachment
            # boundaries, not by the Core Bus terminal role "bus". Use the
            # same presentation state as the visible endpoint markers.
            definition = SLDBusPresentationDefinition.from_mapping(
                self._presentation_state
            )
            points = []
            for index in range(definition.attachment_count):
                attachment_id = f"attachment-{index}"
                anchor = definition.attachment_position(attachment_id)
                point = self.mapToScene(
                    QPointF(float(anchor[0]), float(anchor[1]))
                )
                points.append({
                    "position": point,
                    "object_id": self._draft_id,
                    "draft_id": self._draft_id,
                    "draft_equipment_type": self._element_type,
                    "bus_id": self._draft_id,
                    "attachment_id": attachment_id,
                })
            return tuple(points)

        points = []
        for role in self._terminal_names:
            anchor = self._definition.get_terminal_anchor(role)
            point = self.mapToScene(QPointF(float(anchor[0]), float(anchor[1])))
            points.append({
                "position": point,
                "object_id": self._draft_id,
                "draft_id": self._draft_id,
                "terminal_id": f"{self._draft_id}:{role}",
                "terminal_name": role,
                "draft_terminal_role": role,
                "draft_equipment_type": self._element_type,
            })
        return tuple(points)

    def boundingRect(self) -> QRectF:
        return QRectF(
            -self._definition.width / 2.0,
            -self._definition.height / 2.0,
            self._definition.width,
            self._definition.height,
        )

    def paint(self, painter: QPainter, option: Any, widget: Any = None) -> None:
        del option, widget
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        visual_state = VisualState.SELECTED if self.isSelected() else self._visual_state
        brush = visual_brush("symbol", visual_state)
        if self._solid_preview:
            # Insertion shadows are deliberately translucent, solid silhouettes;
            # dense hatching/dashed strokes make the proposed equipment hard to read.
            brush.setStyle(Qt.BrushStyle.SolidPattern)
        painter.setBrush(brush)
        painter.setFont(visual_font("engineering"))
        for primitive in self._definition.primitives:
            # Honour the renderer-neutral catalogue's per-primitive stroke
            # width (e.g. the heavier IEEE/ANSI busbar), while preserving the
            # common visual-state pen styling for every primitive.
            stroke_width = float(primitive.get("stroke_width", 1.8))
            pen = visual_pen("symbol", visual_state, width=stroke_width)
            if self._solid_preview:
                pen.setStyle(Qt.PenStyle.SolidLine)
            painter.setPen(pen)
            kind = primitive.get("kind")
            if kind == "line":
                painter.drawLine(
                    QLineF(
                        float(primitive["x1"]), float(primitive["y1"]),
                        float(primitive["x2"]), float(primitive["y2"]),
                    )
                )
            elif kind == "rect":
                painter.drawRect(
                    QRectF(
                        float(primitive["x"]), float(primitive["y"]),
                        float(primitive["width"]), float(primitive["height"]),
                    )
                )
            elif kind == "circle":
                radius = float(primitive["r"])
                painter.drawEllipse(
                    QRectF(
                        float(primitive["cx"]) - radius,
                        float(primitive["cy"]) - radius,
                        radius * 2.0,
                        radius * 2.0,
                    )
                )
            elif kind == "text":
                # Match committed EquipmentItem: drafting labels and numbers
                # remain readable when the symbol geometry is mirrored.
                painter.setPen(QPen(token_color("text_inverse")))
                painter.setFont(visual_font("engineering"))
                text_x = float(primitive["x"])
                text_y = float(primitive["y"])
                text_width = float(primitive["width"])
                text_height = float(primitive["height"])
                text_rect = QRectF(text_x, text_y, text_width, text_height)
                mirror_x = bool(self._presentation_state.get("mirror_x", False))
                mirror_y = bool(self._presentation_state.get("mirror_y", False))
                # The parent graphics transform reflects X for X-only and Y
                # for the combined X+Y state; cancel that reflection locally
                # around the text rectangle, exactly as the committed renderer.
                reflect_text_x = mirror_x and not mirror_y
                reflect_text_y = mirror_x and mirror_y
                painter.save()
                if reflect_text_x or reflect_text_y:
                    center_x = text_x + text_width / 2.0
                    center_y = text_y + text_height / 2.0
                    painter.translate(center_x, center_y)
                    painter.scale(
                        -1.0 if reflect_text_x else 1.0,
                        -1.0 if reflect_text_y else 1.0,
                    )
                    painter.translate(-center_x, -center_y)
                painter.drawText(
                    text_rect,
                    Qt.AlignmentFlag.AlignCenter,
                    str(primitive["text"]),
                )
                painter.restore()

    @staticmethod
    def _point(value: Any):
        if hasattr(value, "x") and hasattr(value, "y"):
            x = value.x() if callable(value.x) else value.x
            y = value.y() if callable(value.y) else value.y
            from ui.core.qt import QPointF
            return QPointF(float(x), float(y))
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            from ui.core.qt import QPointF
            return QPointF(float(value[0]), float(value[1]))
        raise TypeError("Preview position must expose x/y coordinates.")


__all__ = ["DraftEndpointMarkerItem", "SymbolPreviewItem"]
