"""Canonical Libraries workspace editor."""
from __future__ import annotations

from ui.core.qt import QLabel, QHBoxLayout, QSplitter, QVBoxLayout, QWidget, Qt
from ui.editors.common.editor_host import EditorRegionFrame


class LibraryEditor(QWidget):
    """Area → Editor → Region realization for equipment and model libraries."""

    editor_type = "library"
    DEFAULT_REGION_ID = "canvas"

    def __init__(self, *, surface: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if not isinstance(surface, QWidget):
            raise TypeError("surface must be a QWidget.")
        self._editor_context = None
        self._region_widgets = {}
        header = EditorRegionFrame("Library Header", parent=self)
        header.set_widget(QLabel("Engineering Libraries", header))
        explorer = EditorRegionFrame("Library Explorer", parent=self)
        explorer.set_widget(QLabel("Equipment and model definitions", explorer))
        canvas = EditorRegionFrame("Library Canvas", parent=self)
        canvas.set_widget(surface)
        inspector = EditorRegionFrame("Library Inspector", parent=self)
        inspector.set_widget(QLabel(
            "Select a definition to inspect its engineering schema. "
            "Project instance values remain in the Properties Inspector.",
            inspector,
        ))
        diagnostics = EditorRegionFrame("Library Diagnostics", parent=self)
        diagnostics.set_widget(QLabel(
            "Library definitions are project-independent; project inventory is read from Application.",
            diagnostics,
        ))
        status = EditorRegionFrame("Library Status", parent=self)
        status.set_widget(QLabel("Ready", status))
        left = QSplitter(Qt.Orientation.Vertical, self)
        left.addWidget(explorer)
        body = QSplitter(Qt.Orientation.Horizontal, self)
        body.addWidget(left)
        body.addWidget(canvas)
        body.addWidget(inspector)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setStretchFactor(2, 0)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(header)
        root.addWidget(body, 1)
        root.addWidget(diagnostics)
        root.addWidget(status)
        self._region_widgets = {
            "header": header, "explorer": explorer, "canvas": canvas,
            "sidebar": inspector, "diagnostics": diagnostics, "status": status,
        }
        self._region_splitters = {"body": body, "left": left}

    def region_widget(self, region_id: str) -> QWidget | None:
        return self._region_widgets.get(region_id)

    def workspace_region_visibility(self) -> dict[str, bool]:
        return {key: not value.isHidden() for key, value in self._region_widgets.items()}

    def workspace_splitter_sizes(self) -> dict[str, tuple[int, ...]]:
        return {
            key: tuple(int(value) for value in splitter.sizes())
            for key, splitter in self._region_splitters.items()
            if splitter.count() >= 2 and sum(splitter.sizes()) > 0
        }

    def apply_editor_definition(self, definition: object) -> None:
        for region in getattr(definition, "regions", ()) or ():
            region_id = getattr(region, "region_id", "")
            frame = self._region_widgets.get(region_id)
            if frame is not None:
                frame.setVisible(bool(getattr(region, "visible", True)))
                frame.setMinimumWidth(int(getattr(region, "minimum_size", 0) or 0))
        body = self._region_splitters["body"]
        if body.width() > 0:
            body.setSizes([220, max(1, body.width() - 520), 300])

    def reset_workspace_preferences(self, definition: object) -> None:
        self.apply_editor_definition(definition)

    def apply_workspace_preferences(self, *, region_visibility: object = None, splitter_sizes: object = None) -> None:
        if region_visibility is not None:
            if not isinstance(region_visibility, dict):
                raise TypeError("region_visibility must be a mapping.")
            for region_id, visible in region_visibility.items():
                if type(visible) is not bool or region_id not in self._region_widgets:
                    raise ValueError(f"Invalid library region preference: {region_id!r}.")
                if region_id in {"header", "canvas", "status"} and not visible:
                    raise ValueError(f"Structural region {region_id!r} cannot be hidden.")
                self._region_widgets[region_id].setVisible(visible)
        if splitter_sizes is not None:
            if not isinstance(splitter_sizes, dict):
                raise TypeError("splitter_sizes must be a mapping.")
            for splitter_id, values in splitter_sizes.items():
                splitter = self._region_splitters.get(splitter_id)
                if splitter is None or not isinstance(values, (tuple, list)) or len(values) != splitter.count():
                    raise ValueError(f"Invalid library splitter preference: {splitter_id!r}.")
                if any(type(value) is not int or value < 0 for value in values) or sum(values) <= 0:
                    raise ValueError("Library splitter dimensions must be non-negative with positive extent.")
                splitter.setSizes(list(values))

    def set_editor_context(self, context: object | None) -> None:
        self._editor_context = context
        refresh = getattr(self._region_widgets["canvas"].contained_widget, "set_editor_context", None)
        if callable(refresh):
            refresh(context)

    def bind_diagnostics_widget(self, widget: QWidget) -> None:
        """Mount an independent Messages projection in this editor's Diagnostics Region."""
        if not isinstance(widget, QWidget):
            raise TypeError("diagnostics widget must be a QWidget.")
        self._region_widgets["diagnostics"].set_widget(widget)

    def deactivate_workspace(self) -> None:
        self._editor_context = None


__all__ = ["LibraryEditor"]
