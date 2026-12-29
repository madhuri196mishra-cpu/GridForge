"""Shared viewport mechanics for GridForge engineering canvases.

This widget standardizes presentation-only navigation across SLD, Control,
Protection and diagram-oriented Study surfaces. Discipline-specific views
retain ownership of selection, tool dispatch and engineering interactions.
"""

from __future__ import annotations

from typing import Any

from ui.core.qt import QGraphicsView, Qt
from ui.canvas.navigation_controller import NavigationController


class EngineeringCanvasView(QGraphicsView):
    """QGraphicsView with the common GridForge zoom, fit and pan contract."""

    def __init__(self, scene: Any, parent: Any = None) -> None:
        if scene is None:
            raise ValueError("scene must not be None.")
        super().__init__(scene, parent)
        self.setObjectName("EngineeringCanvasView")
        self.setMouseTracking(True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._navigation = NavigationController(self)
        self._navigation_disposed = False

    @property
    def navigation_controller(self) -> NavigationController:
        """Expose the single navigation authority to workspace presentation owners."""
        return self._navigation

    @property
    def is_panning(self) -> bool:
        return bool(self._navigation.is_panning)

    def wheelEvent(self, event: Any) -> None:
        if self._navigation.handle_wheel(event):
            return
        super().wheelEvent(event)

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.MouseButton.MiddleButton:
            self._navigation.start_pan(event.position())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:
        if self._navigation.is_panning:
            self._navigation.update_pan(event.position())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        if (
            event.button() == Qt.MouseButton.MiddleButton
            and self._navigation.is_panning
        ):
            self._navigation.end_pan()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def zoom_in(self) -> None:
        self._navigation.zoom_in()

    def zoom_out(self) -> None:
        self._navigation.zoom_out()

    def fit_content(self) -> None:
        self._navigation.fit_content()

    def reset_view(self) -> None:
        self._navigation.reset_view()

    def dispose(self) -> None:
        if self._navigation_disposed:
            return
        self._navigation_disposed = True
        self._navigation.dispose()


__all__ = ["EngineeringCanvasView"]
