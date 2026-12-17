# ============================================================
# File: ui/editors/protection/protection_editor.py
# GridForge V2 — Protection Editor
# Author: Subhendu Mishra
# ============================================================
"""Canonical Protection Area editor composed from explicit Regions."""

from __future__ import annotations
from ui.core.qt import QLabel, QHBoxLayout, QSplitter, QVBoxLayout, QWidget, Qt, Signal
from ui.editors.common.editor_host import EditorRegionFrame
from ui.editors.common.tool_shelf import ToolShelf, ToolSettingsPanel
from ui.tools.tool_definition import contextual_tool_definitions


class ProtectionEditor(QWidget):
    workspace_preferences_changed = Signal()
    editor_type = "protection"
    DEFAULT_REGION_ID = "canvas"

    def __init__(
        self,
        *,
        surface: QWidget,
        explorer: QWidget | None = None,
        tool_shelf: QWidget | None = None,
        inspector: QWidget | None = None,
        tool_settings: QWidget | None = None,
        diagnostics: QWidget | None = None,
        status: QWidget | None = None,
        overlay: QWidget | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        header = EditorRegionFrame("Protection Header", parent=self); header.set_widget(QLabel("Protection Editor", header))
        canvas = EditorRegionFrame("Canvas", parent=self); canvas.set_widget(surface)
        shelf = EditorRegionFrame("Tool Shelf", parent=self)
        shelf_widget = tool_shelf or ToolShelf(definitions=contextual_tool_definitions(("select", "connect_measurement", "inspect", "fit", "diagnostics"), editor_type="protection"), editor_type="protection", parent=self)
        shelf.set_widget(shelf_widget)
        tool_settings_widget = tool_settings or ToolSettingsPanel(parent=self)
        settings = EditorRegionFrame("Tool Settings", parent=self); settings.set_widget(tool_settings_widget); settings.setVisible(False)
        explorer_region = EditorRegionFrame("Explorer", parent=self); explorer_region.set_widget(explorer or QLabel("Protection Explorer", self))
        inspector_region = EditorRegionFrame("Inspector", parent=self); inspector_region.set_widget(inspector or QLabel("Select a protection object.", self))

        left = QSplitter(Qt.Orientation.Vertical, self)
        left.addWidget(explorer_region)
        left.addWidget(shelf)
        left.setStretchFactor(0, 1)
        left.setStretchFactor(1, 2)

        center = QSplitter(Qt.Orientation.Vertical, self)
        center.addWidget(settings)
        center.addWidget(canvas)
        center.setStretchFactor(0, 0)
        center.setStretchFactor(1, 1)

        sidebar = QSplitter(Qt.Orientation.Vertical, self)
        sidebar.addWidget(inspector_region)
        overlay_region = None
        if overlay is not None:
            overlay_region = EditorRegionFrame("Overlay", parent=self)
            overlay_region.set_widget(overlay)
            sidebar.addWidget(overlay_region)
            sidebar.setStretchFactor(0, 3)
            sidebar.setStretchFactor(1, 1)

        body = QSplitter(Qt.Orientation.Horizontal, self)
        body.addWidget(left)
        body.addWidget(center)
        body.addWidget(sidebar)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setStretchFactor(2, 0)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(header)
        root.addWidget(body, 1)

        bottom = QSplitter(Qt.Orientation.Vertical, self)
        diagnostics_region = None
        status_region = None
        if diagnostics is not None:
            diagnostics_region = EditorRegionFrame("Diagnostics", parent=self)
            diagnostics_region.set_widget(diagnostics)
            bottom.addWidget(diagnostics_region)
        if status is not None:
            status_region = EditorRegionFrame("Status", parent=self)
            status_region.set_widget(status)
            bottom.addWidget(status_region)
        if bottom.count():
            bottom.setStretchFactor(0, 1)
            if bottom.count() > 1:
                bottom.setStretchFactor(1, 0)
            root.addWidget(bottom, 0)

        self.setObjectName("ProtectionEditor")
        self._region_widgets = {"header": header, "explorer": explorer_region, "tool_shelf": shelf, "tool_settings": settings, "canvas": canvas, "sidebar": inspector_region, "overlay": overlay_region, "diagnostics": diagnostics_region, "status": status_region}
        resolved_tool_shelf = shelf.contained_widget
        if not isinstance(resolved_tool_shelf, ToolShelf):
            raise TypeError("tool_shelf region must contain a ToolShelf instance.")
        self._tool_shelf = resolved_tool_shelf
        self._tool_settings = tool_settings_widget
        self._editor_context = None
        self._region_splitters = {"body": body, "left": left, "center": center, "sidebar": sidebar, "bottom": bottom}
        for splitter in self._region_splitters.values():
            splitter.splitterMoved.connect(
                lambda _position, _index: self.workspace_preferences_changed.emit()
            )

    def region_widget(self, region_id: str) -> QWidget | None:
        return self._region_widgets.get(region_id)

    def apply_editor_definition(self, definition: object) -> None:
        """Apply canonical RegionDefinition minimum/preferred sizing hints."""
        preferred: dict[str, int] = {}
        for region in getattr(definition, "regions", ()) or ():
            region_id = getattr(region, "region_id", "")
            frame = self._region_widgets.get(region_id)
            if frame is not None and region_id not in {"header", "canvas", "status"}:
                frame.setVisible(bool(getattr(region, "visible", True)))
            minimum = int(getattr(region, "minimum_size", 0) or 0)
            if frame is not None:
                if region_id in {"tool_shelf", "sidebar"}:
                    frame.setMinimumWidth(minimum)
                elif region_id in {"header", "tool_settings", "diagnostics", "status"}:
                    frame.setMinimumHeight(minimum)
            value = getattr(region, "preferred_size", None)
            if value is not None:
                preferred[region_id] = int(value)

        body = self._region_splitters["body"]
        shelf = preferred.get("tool_shelf")
        sidebar = preferred.get("sidebar")
        if body.width() > 0 and shelf is not None and sidebar is not None:
            center_size = max(1, body.width() - shelf - sidebar)
            body.setSizes([shelf, center_size, sidebar])

        left = self._region_splitters["left"]
        shelf_height = preferred.get("tool_shelf")
        if left.height() > 0 and shelf_height is not None:
            left.setSizes([max(1, left.height() - shelf_height), shelf_height])

        center = self._region_splitters["center"]
        settings_height = preferred.get("tool_settings")
        if center.height() > 0 and settings_height is not None:
            center.setSizes([settings_height, max(1, center.height() - settings_height)])

        bottom = self._region_splitters["bottom"]
        diagnostics_height = preferred.get("diagnostics")
        status_height = preferred.get("status")
        if bottom.height() > 0 and diagnostics_height is not None and status_height is not None:
            bottom.setSizes([diagnostics_height, status_height])

    def set_region_visible(self, region_id: str, visible: bool, *, user: bool = True) -> None:
        frame = self._region_widgets.get(region_id)
        if frame is None:
            raise KeyError(f"Unknown editor region: {region_id!r}")
        if region_id in {"header", "canvas", "status"}:
            return
        frame.setVisible(bool(visible))
        if user:
            self.workspace_preferences_changed.emit()

    def reset_workspace_preferences(self) -> None:
        """Canonical EditorDefinition reapplies defaults during realization."""
        return

    def capture_workspace_preferences(self) -> dict[str, object]:
        region_visibility = {
            region_id: not frame.isHidden()
            for region_id, frame in self._region_widgets.items()
            if frame is not None and region_id in {"tool_shelf", "tool_settings", "sidebar", "overlay", "diagnostics"}
        }
        splitter_sizes: dict[str, list[int]] = {}
        splitter_proportions: dict[str, list[float]] = {}
        for splitter_id, splitter in self._region_splitters.items():
            sizes = [int(value) for value in splitter.sizes()]
            total = sum(sizes)
            if splitter.count() >= 2 and len(sizes) == splitter.count() and total > 0:
                splitter_sizes[splitter_id] = sizes
                splitter_proportions[splitter_id] = [value / total for value in sizes]
        return {"region_visibility": region_visibility, "splitter_sizes": splitter_sizes, "splitter_proportions": splitter_proportions}

    def apply_workspace_preferences(self, preferences: object) -> None:
        values = preferences.to_dict() if callable(getattr(preferences, "to_dict", None)) else preferences
        if not isinstance(values, dict):
            raise TypeError("Workspace preferences must be a validated mapping.")
        visibility = values.get("region_visibility", {})
        sizes_by_splitter = values.get("splitter_sizes", {})
        proportions_by_splitter = values.get("splitter_proportions", {})
        if not isinstance(visibility, dict) or not isinstance(sizes_by_splitter, dict) or not isinstance(proportions_by_splitter, dict):
            raise TypeError("Workspace preference sections must be mappings.")
        for region_id, visible in visibility.items():
            frame = self._region_widgets.get(region_id)
            if frame is None:
                raise ValueError(f"Workspace region {region_id!r} is not realized by this editor.")
            if region_id not in {"header", "canvas", "status"}:
                if type(visible) is not bool:
                    raise TypeError(f"Visibility for {region_id!r} must be bool.")
                frame.setVisible(visible)
        for splitter_id in set(sizes_by_splitter) | set(proportions_by_splitter):
            splitter = self._region_splitters.get(splitter_id)
            if splitter is None:
                raise ValueError(f"Unsupported editor splitter: {splitter_id!r}")
            supplied = sizes_by_splitter.get(splitter_id)
            if supplied is not None:
                sizes = list(supplied)
                if len(sizes) != splitter.count():
                    raise ValueError(f"Splitter {splitter_id!r} child count changed.")
            else:
                proportions = list(proportions_by_splitter[splitter_id])
                if len(proportions) != splitter.count():
                    raise ValueError(f"Splitter {splitter_id!r} child count changed.")
                horizontal = splitter.orientation() == Qt.Orientation.Horizontal
                extent = splitter.width() if horizontal else splitter.height()
                extent = max(1, extent - splitter.handleWidth() * max(0, splitter.count() - 1))
                sizes = [int(round(extent * value)) for value in proportions]
                sizes[-1] = max(0, extent - sum(sizes[:-1]))
            if any(type(value) is not int or value < 0 for value in sizes) or sum(sizes) <= 0:
                raise ValueError(f"Splitter {splitter_id!r} has infeasible dimensions.")
            horizontal = splitter.orientation() == Qt.Orientation.Horizontal
            for index, value in enumerate(sizes):
                child = splitter.widget(index)
                minimum = child.minimumWidth() if horizontal else child.minimumHeight()
                if value > 0 and value < minimum:
                    raise ValueError(f"Splitter {splitter_id!r} child {index} is below its minimum extent.")
            splitter.setSizes(sizes)

    def set_editor_context(self, context: object | None) -> None:
        self._editor_context = context
        self._tool_shelf.refresh_runtime_state()
        settings = getattr(self._tool_settings, "set_context", None)
        if callable(settings): settings(context)
        tool_settings = getattr(context, "tool_settings", None) if context is not None else None
        has_tool_settings = bool(tool_settings is not None and getattr(tool_settings, "values", {}))
        self._region_widgets["tool_settings"].setVisible(has_tool_settings)
        self._tool_shelf.set_active_tool(getattr(context, "active_tool", None) if context is not None else None)


__all__ = ["ProtectionEditor"]
