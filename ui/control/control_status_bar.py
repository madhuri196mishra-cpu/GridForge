"""Control workspace diagnostic/status presentation."""

from __future__ import annotations

from ui.core.qt import QLabel, QHBoxLayout, QWidget


class ControlStatusBar(QWidget):
    def __init__(self, *, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = QLabel("Control: Ready", self)
        self._zoom_label = QLabel("Canvas zoom: 100%", self)
        self._zoom_label.setObjectName("ControlCanvasZoom")
        self._zoom_label.setAccessibleName("Control canvas zoom")
        self._project_state = QLabel("Project: Clean", self)
        self._project_state.setObjectName("ControlProjectDirtyState")
        layout = QHBoxLayout(self)
        layout.addWidget(self._label)
        layout.addStretch(1)
        layout.addWidget(self._zoom_label)
        layout.addWidget(self._project_state)

    def set_status(self, text: str) -> None:
        self._label.setText(str(text))

    def set_zoom_level(self, level: float) -> None:
        """Project the canonical NavigationController scale as a percentage."""
        self._zoom_label.setText(f"Canvas zoom: {int(round(float(level) * 100.0))}%")

    def set_project_dirty(self, dirty: bool, *, active: bool = True) -> None:
        """Display canonical Application dirty state without inferring persistence."""
        if not active:
            self._project_state.setText("Project: No active project")
        else:
            self._project_state.setText("Project: Modified" if dirty else "Project: Saved")


__all__ = ["ControlStatusBar"]
