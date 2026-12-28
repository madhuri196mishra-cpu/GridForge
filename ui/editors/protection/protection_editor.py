# ============================================================
# File: ui/editors/protection/protection_editor.py
# GridForge V2 — Protection Editor
# Author: Subhendu Mishra
# ============================================================
"""Canonical Protection Area editor composed from explicit Regions."""

from __future__ import annotations
from ui.core.qt import QLabel, QHBoxLayout, QScrollArea, QSplitter, QVBoxLayout, QWidget, Qt, Signal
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
        header = EditorRegionFrame("Protection Editor", parent=self)
        canvas = EditorRegionFrame("Canvas", parent=self); canvas.set_widget(surface)
        shelf = EditorRegionFrame("Tool Shelf", parent=self)
        shelf_widget = tool_shelf or ToolShelf(definitions=contextual_tool_definitions(("select", "connect_measurement", "inspect", "fit", "diagnostics"), editor_type="protection"), editor_type="protection", parent=self)
        shelf.set_widget(shelf_widget)
        tool_settings_widget = tool_settings or ToolSettingsPanel(parent=self)
        settings = EditorRegionFrame("Tool Settings", parent=self); settings.set_widget(tool_settings_widget); settings.setVisible(False)
        explorer_region = EditorRegionFrame("Explorer", parent=self); explorer_region.set_widget(explorer or QLabel("Protection Explorer", self))
        inspector_region = EditorRegionFrame("Inspector", parent=self)
        inspector_content = inspector or QLabel("Select a protection object.", self)
        inspector_scroll = QScrollArea(inspector_region)
        inspector_scroll.setObjectName("ProtectionInspectorScrollArea")
        inspector_scroll.setWidgetResizable(True)
        inspector_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inspector_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        inspector_scroll.setWidget(inspector_content)
        inspector_region.set_widget(inspector_scroll)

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

        bottom = QSplitter(Qt.Orientation.Vertical, self)
        diagnostics_region = EditorRegionFrame("Diagnostics", parent=self)
        diagnostics_region.set_widget(
            diagnostics or QLabel("No active Protection diagnostics.", diagnostics_region)
        )
        bottom.addWidget(diagnostics_region)
        status_region = EditorRegionFrame("Status", parent=self)
        status_region.set_widget(status or QLabel("Protection workspace ready.", status_region))
        bottom.addWidget(status_region)
        if bottom.count():
            bottom.setStretchFactor(0, 1)
            if bottom.count() > 1:
                bottom.setStretchFactor(1, 0)

        workspace_splitter = QSplitter(Qt.Orientation.Vertical, self)
        workspace_splitter.setObjectName("ProtectionWorkspaceVerticalSplitter")
        workspace_splitter.addWidget(body)
        workspace_splitter.addWidget(bottom)
        workspace_splitter.setStretchFactor(0, 4)
        workspace_splitter.setStretchFactor(1, 1)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addWidget(header)
        root.addWidget(workspace_splitter, 1)

        self.setObjectName("ProtectionEditor")
        self.setAccessibleName("Protection engineering workspace")
        self.setAccessibleDescription(
            "Protection engineering workspace with Explorer, canonical tool shelf, editing canvas, "
            "contextual Inspector, optional Tool Settings and Overlay, Diagnostics and Status regions."
        )
        self._region_widgets = {"header": header, "explorer": explorer_region, "tool_shelf": shelf, "tool_settings": settings, "canvas": canvas, "sidebar": inspector_region, "overlay": overlay_region, "diagnostics": diagnostics_region, "status": status_region}
        region_accessibility = (
            (header, "Protection workspace header", "Protection editor identity and workspace context."),
            (explorer_region, "Protection Explorer region", "Browse Protection relays, functions, zones and related engineering objects."),
            (shelf, "Protection Tool Shelf region", "Select canonical Protection editing, measurement connection, inspection, fit and diagnostics tools."),
            (settings, "Protection Tool Settings region", "Configure the active Protection tool; this region is shown when tool settings are available."),
            (canvas, "Protection editing canvas region", "Interactive Protection engineering surface; edits continue through the canonical workspace controller and Application boundary."),
            (inspector_region, "Protection Inspector region", "Inspect and author the selected Protection engineering object."),
            (overlay_region, "Protection overlay region", "Optional contextual overlay for the Protection engineering surface."),
            (diagnostics_region, "Protection diagnostics region", "Review active Protection validation and execution diagnostics."),
            (status_region, "Protection workspace status region", "Read the current Protection workspace status."),
        )
        for widget, name, description in region_accessibility:
            if widget is not None:
                widget.setAccessibleName(name)
                widget.setAccessibleDescription(description)
        splitter_accessibility = (
            (body, "Protection workspace horizontal splitter", "Resize Explorer and Tool Shelf, the central Protection canvas, and Inspector."),
            (left, "Protection Explorer and Tool Shelf splitter", "Resize the Explorer and canonical Protection Tool Shelf vertically."),
            (center, "Protection Tool Settings and canvas splitter", "Resize contextual Tool Settings and the Protection editing canvas."),
            (sidebar, "Protection Inspector and overlay splitter", "Resize the Inspector and optional overlay."),
            (bottom, "Protection diagnostics and status splitter", "Resize Diagnostics and workspace Status."),
        )
        for splitter, name, description in splitter_accessibility:
            splitter.setAccessibleName(name)
            splitter.setAccessibleDescription(description)
            splitter.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        resolved_tool_shelf = shelf.contained_widget
        if not isinstance(resolved_tool_shelf, ToolShelf):
            raise TypeError("tool_shelf region must contain a ToolShelf instance.")
        self._tool_shelf = resolved_tool_shelf
        self._tool_settings = tool_settings_widget
        self._editor_context = None
        self._region_splitters = {"workspace": workspace_splitter, "body": body, "left": left, "center": center, "sidebar": sidebar, "bottom": bottom}
        for splitter in self._region_splitters.values():
            splitter.splitterMoved.connect(lambda *_args: self.workspace_preferences_changed.emit())

    def workspace_region_visibility(self) -> dict[str, bool]:
        """Capture effective visibility for canonical workspace regions."""
        editor = getattr(self._editor_context, "editor", None)
        allowed = {region.region_id for region in getattr(editor, "regions", ())}
        return {
            region_id: bool(self.region_visibility(region_id))
            if callable(getattr(self, "region_visibility", None))
            else not frame.isHidden()
            for region_id, frame in self._region_widgets.items()
            if frame is not None and region_id in allowed
        }

    def workspace_splitter_sizes(self) -> dict[str, tuple[int, ...]]:
        """Capture actual child dimensions for each stable editor splitter."""
        return {
            splitter_id: tuple(int(value) for value in splitter.sizes())
            for splitter_id, splitter in self._region_splitters.items()
            if splitter is not None and splitter.count() >= 2 and sum(int(value) for value in splitter.sizes()) > 0
        }

    def reset_workspace_preferences(self, definition: object) -> None:
        """Discard user overrides so canonical workspace defaults are restored."""
        if hasattr(self, "_region_user_overrides"):
            self._region_user_overrides.clear()
            self._region_user_visibility.clear()
            self._restore_visibility.clear()
        for region in getattr(definition, "regions", ()) or ():
            region_id = getattr(region, "region_id", "")
            frame = self._region_widgets.get(region_id)
            if frame is not None and region_id not in {"header", "canvas", "status"}:
                if callable(getattr(self, "set_region_visible", None)):
                    self.set_region_visible(region_id, bool(getattr(region, "visible", True)), user=False)
                else:
                    frame.setVisible(bool(getattr(region, "visible", True)))

    def apply_workspace_preferences(self, *, region_visibility: object = None, splitter_sizes: object = None) -> None:
        """Apply validated, workspace-compatible presentation overrides."""
        if region_visibility is not None and not isinstance(region_visibility, dict):
            raise TypeError("region_visibility must be a mapping.")
        if splitter_sizes is not None and not isinstance(splitter_sizes, dict):
            raise TypeError("splitter_sizes must be a mapping.")
        visibility = region_visibility or {}
        sizes_by_splitter = splitter_sizes or {}

        for region_id, visible in visibility.items():
            if type(visible) is not bool:
                raise TypeError(f"Visibility for {region_id!r} must be bool.")
            frame = self._region_widgets.get(region_id)
            if frame is None:
                raise ValueError(f"Workspace region {region_id!r} is not realized.")
            if region_id in {"header", "canvas", "status"}:
                if not visible:
                    raise ValueError(f"Structural region {region_id!r} cannot be hidden.")
                continue
            setter = getattr(self, "set_region_visible", None)
            if callable(setter):
                setter(region_id, visible, user=True)
            else:
                frame.setVisible(visible)

        for splitter_id, supplied_sizes in sizes_by_splitter.items():
            splitter = self._region_splitters.get(splitter_id)
            if splitter is None:
                raise ValueError(f"Unsupported workspace splitter {splitter_id!r}.")
            if not isinstance(supplied_sizes, (tuple, list)):
                raise TypeError(f"Splitter {splitter_id!r} sizes must be a sequence.")
            sizes = list(supplied_sizes)
            if len(sizes) != splitter.count():
                raise ValueError(f"Splitter {splitter_id!r} child count is incompatible.")
            if any(type(value) is not int or value < 0 or value > 20000 for value in sizes):
                raise ValueError(f"Splitter {splitter_id!r} contains invalid dimensions.")
            if sum(sizes) <= 0:
                raise ValueError(f"Splitter {splitter_id!r} dimensions have no positive extent.")
            horizontal = splitter.orientation() == Qt.Orientation.Horizontal
            for index, value in enumerate(sizes):
                child = splitter.widget(index)
                minimum = child.minimumWidth() if horizontal else child.minimumHeight()
                if value > 0 and value < minimum:
                    raise ValueError(
                        f"Splitter {splitter_id!r} child {index} is below its minimum extent."
                    )
            splitter.setSizes(sizes)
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
                if region_id in {"tool_shelf", "explorer", "sidebar"}:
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
