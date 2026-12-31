# ============================================================
# File: ui/editors/sld/sld_editor.py
# GridForge V2 — SLD Editor
# Author: Subhendu Mishra
# ============================================================

"""Canonical SLD Area editor composed from explicit presentation Regions."""

from __future__ import annotations

import logging

from ui.core.qt import QAction, QComboBox, QEvent, QLabel, QHBoxLayout, QSettings, QSplitter, QToolButton, QVBoxLayout, QWidget, Qt, Signal
from ui.editors.common.editor_host import EditorRegionFrame
from ui.editors.common.tool_shelf import ToolShelf, ToolSettingsPanel
from ui.tools.tool_definition import ToolDefinition, contextual_tool_definitions
from ui.editors.sld.sld_document_tabs import SLDDocumentTabs
from ui.styling.presentation_style import resolve_style_tokens

_LOG = logging.getLogger(__name__)


class SLDEditor(QWidget):
    workspace_preferences_changed = Signal()
    """Professional 2D SLD authoring surface with contextual secondary regions."""

    region_visibility_changed = Signal(str, bool)

    editor_type = "sld"
    DEFAULT_REGION_ID = "canvas"

    def __init__(
        self,
        *,
        canvas: QWidget,
        tool_shelf: QWidget | None = None,
        inspector: QWidget | None = None,
        diagnostics: QWidget | None = None,
        elements: QWidget | None = None,
        tool_settings: QWidget | None = None,
        overlay: QWidget | None = None,
        explorer: QWidget | None = None,
        status: QWidget | None = None,
        document_tabs: SLDDocumentTabs | None = None,
        icon_provider=None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        tokens = resolve_style_tokens()
        self.setAccessibleName("Single-line diagram engineering editor")
        self.setAccessibleDescription(
            "Electrical single-line diagram authoring surface. Use the canvas tools to select, place, "
            "connect and inspect equipment; configure snapping and panel visibility from the editor header."
        )
        if not isinstance(canvas, QWidget):
            raise TypeError("canvas must be QWidget.")

        # Two-tier editor header: canvas acquisition settings remain together,
        # while frequently used canvas and panel toggles occupy a separate action
        # row. This avoids compressing every control into one overflowing strip.
        header = EditorRegionFrame("SLD", parent=self)
        header_layout = QVBoxLayout()
        header_layout.setContentsMargins(
            tokens.space_sm_px,
            tokens.space_xs_px,
            tokens.space_sm_px,
            tokens.space_xs_px,
        )
        header_layout.setSpacing(tokens.space_xs_px)
        header_settings_row = QHBoxLayout()
        header_settings_row.setContentsMargins(0, 0, 0, 0)
        header_settings_row.setSpacing(tokens.space_sm_px)
        header_actions_row = QHBoxLayout()
        header_actions_row.setContentsMargins(0, 0, 0, 0)
        header_actions_row.setSpacing(tokens.space_xs_px)

        title = QLabel("SLD", header)
        title.setObjectName("GridForgeSLDTitle")
        header_settings_row.addWidget(title)
        header_settings_row.addStretch(1)


        self._canvas_surface = canvas
        canvas.setAccessibleName("Electrical single-line diagram canvas")
        canvas.setAccessibleDescription(
            "Interactive electrical network diagram. Use the active SLD tool and keyboard shortcuts "
            "to select equipment, create connections and inspect electrical objects."
        )
        canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # These are user-level presentation preferences, deliberately kept
        # outside project data, Application revisions and Core engineering state.
        self._canvas_preferences = QSettings("GridForge", "GridForge")
        self._canvas_preferences_composition = None
        self._canvas_controls: dict[str, QToolButton] = {}
        self._snap_tolerance_combo = QComboBox(header)
        self._snap_tolerance_combo.setObjectName("SLDSnapTolerance")
        self._snap_tolerance_combo.setAccessibleName("Electrical snap sensitivity")
        self._snap_tolerance_combo.setAccessibleDescription("Set the electrical object and endpoint snap sensitivity in scene units.")
        self._snap_tolerance_combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._snap_tolerance_combo.setToolTip("Electrical endpoint/object snap radius in scene units.")
        for value in (5.0, 10.0, 15.0, 20.0):
            self._snap_tolerance_combo.addItem(f"Snap {value:g}", value)
        self._snap_tolerance_combo.currentIndexChanged.connect(self._set_snap_tolerance)
        header_settings_row.addWidget(self._snap_tolerance_combo)

        self._endpoint_snap_radius_combo = QComboBox(header)
        self._endpoint_snap_radius_combo.setObjectName("SLDEndpointSnapRadius")
        self._endpoint_snap_radius_combo.setAccessibleName("Electrical endpoint snap radius")
        self._endpoint_snap_radius_combo.setAccessibleDescription("Set the terminal and Bus attachment acquisition radius in device-independent pixels.")
        self._endpoint_snap_radius_combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._endpoint_snap_radius_combo.setToolTip(
            "Wire terminal and bus attachment acquisition radius in device-independent pixels (DIP)."
        )
        for value in (5.0, 8.0, 10.0, 12.0, 16.0):
            self._endpoint_snap_radius_combo.addItem(f"Endpoint {value:g} DIP", value)
        self._endpoint_snap_radius_combo.currentIndexChanged.connect(
            self._set_endpoint_snap_radius
        )
        header_settings_row.addWidget(self._endpoint_snap_radius_combo)

        self._terminal_visibility_combo = QComboBox(header)
        self._terminal_visibility_combo.setObjectName("SLDTerminalVisibility")
        self._terminal_visibility_combo.setAccessibleName("Terminal marker visibility")
        self._terminal_visibility_combo.setAccessibleDescription("Choose when electrical terminal markers are visible.")
        self._terminal_visibility_combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._terminal_visibility_combo.setToolTip(
            "Show electrical terminal markers always, on equipment hover, or hide idle markers. "
            "Wire source/target feedback and selected terminals remain visible."
        )
        for label, value in (
            ("Terminals: Always", "always"),
            ("Terminals: On Hover", "on_hover"),
            ("Terminals: Hidden", "hidden"),
            ("Terminals: Auto (Zoom)", "auto"),
        ):
            self._terminal_visibility_combo.addItem(label, value)
        self._terminal_visibility_combo.currentIndexChanged.connect(
            self._set_terminal_visibility_mode
        )
        header_settings_row.addWidget(self._terminal_visibility_combo)
        for key, label, tooltip, shortcut in (
            ("grid_visible", "Grid", "Show/hide the background grid; grid snapping is independent.", "G"),
            ("grid_snap", "Grid Snap", "Enable/disable snapping to grid coordinates.", "Ctrl+G"),
            ("object_snap", "Object Snap", "Enable/disable equipment terminal and bus attachment snapping.", "O"),
        ):
            button = QToolButton(header)
            button.setText(label)
            button.setObjectName(f"SLDControl_{key}")
            button.setAccessibleName(label)
            button.setAccessibleDescription(f"{tooltip} Keyboard shortcut: {shortcut}.")
            button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            button.setToolTip(f"{tooltip} Shortcut: {shortcut}")
            button.setCheckable(True)
            button.setAutoRaise(True)
            button.clicked.connect(lambda checked, control=key: self._set_canvas_control(control, checked))
            self._canvas_controls[key] = button
            header_actions_row.addWidget(button)

        # WidgetWithChildrenShortcut keeps these controls usable while focus is
        # inside the canvas, tool shelf, or sensitivity selector. All paths call
        # the same settings mutation method as the visible toggle buttons.
        self._canvas_control_actions: dict[str, QAction] = {}
        for key, label, shortcut in (
            ("grid_visible", "Toggle grid visibility", "G"),
            ("grid_snap", "Toggle grid snapping", "Ctrl+G"),
            ("object_snap", "Toggle object/terminal snapping", "O"),
        ):
            action = QAction(label, self)
            action.setObjectName(f"SLDShortcut_{key}")
            action.setShortcut(shortcut)
            action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            action.triggered.connect(
                lambda _checked=False, control=key: self._toggle_canvas_control(control)
            )
            self.addAction(action)
            self._canvas_control_actions[key] = action

        canvas_actions_label = QLabel("Canvas", header)
        canvas_actions_label.setObjectName("SLDHeaderGroupLabel")
        canvas_actions_label.setAccessibleName("Canvas display controls")
        header_actions_row.insertWidget(0, canvas_actions_label)

        # Explorer, Inspector, Messages and Tool Shelf visibility are
        # controlled only by MainWindow's canonical right utility rail.
        # Keeping a second set of editor-header toggles made the same panes
        # appear to have competing controls and visibility affordances.
        self._panel_buttons: dict[str, QToolButton] = {}
        self._restore_button = QToolButton(header)
        self._restore_button.setText("Restore")
        self._restore_button.setAccessibleName("Restore SLD workspace panels")
        self._restore_button.setAccessibleDescription("Restore the normal multi-region SLD editor layout.")
        self._restore_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._restore_button.setAutoRaise(True)
        self._restore_button.setToolTip("Restore the SLD workspace panels.")
        self._restore_button.clicked.connect(lambda: self.set_presentation_maximized(False))
        self._restore_button.setVisible(False)
        header_actions_row.addWidget(self._restore_button)
        header_actions_row.addStretch(1)
        header_layout.addLayout(header_settings_row)
        header_layout.addLayout(header_actions_row)
        document_tabs_widget = document_tabs or SLDDocumentTabs(parent=self)
        document_tabs_region = EditorRegionFrame("SLD Documents", parent=self)
        document_tabs_region.set_widget(document_tabs_widget)
        header_content = QWidget(header)
        header_content.setLayout(header_layout)
        header.set_widget(header_content)
        header_focus_sequence = (
            self._snap_tolerance_combo,
            self._endpoint_snap_radius_combo,
            self._terminal_visibility_combo,
            self._canvas_controls["grid_visible"],
            self._canvas_controls["grid_snap"],
            self._canvas_controls["object_snap"],
            self._restore_button,
        )
        for previous, current in zip(header_focus_sequence, header_focus_sequence[1:]):
            QWidget.setTabOrder(previous, current)

        if tool_shelf is None and icon_provider is None:
            _LOG.warning(
                "SLD_TOOL_SHELF_WITHOUT_ICON_PROVIDER: fallback shelf will use readable "
                "glyphs; inject the composition-root ToolIconAdapter.icon_for provider "
                "to resolve canonical equipment symbols."
            )
        # This standalone fallback is presentation-only: without a supplied
        # canonical router or activation callback, ToolShelf intentionally
        # disables every tool button rather than creating its own lifecycle.
        # The application composition path supplies a routed shelf through
        # ControlSurfaceHost; keep this fallback useful for layout/previews,
        # not as an alternate activation entry point.
        shelf = tool_shelf or ToolShelf(
            definitions=contextual_tool_definitions(
                ("select", "wire", "bus", "line", "cable", "transformer", "breaker", "disconnector", "generator", "load", "motor"),
                editor_type="sld",
            ),
            editor_type="sld",
            icon_provider=icon_provider,
            parent=self,
        )
        shelf_region = EditorRegionFrame("Tools", parent=self)
        shelf_region.set_widget(shelf)
        # Preserve a usable compact tool rail while allowing the canvas to
        # remain the dominant workspace surface.
        shelf_region.setMinimumWidth(112)

        settings = tool_settings or ToolSettingsPanel(parent=self)
        settings_region = EditorRegionFrame("Tool Settings", parent=self)
        settings_region.set_widget(settings)

        canvas_region = EditorRegionFrame("Canvas", parent=self)
        canvas_region.set_widget(canvas)
        # Keep enough usable drawing area when secondary panels are opened.
        # These are presentation constraints only; the canvas remains owned
        # by CanvasPlugin and the electrical model is unaffected.
        canvas_region.setMinimumSize(420, 360)

        explorer_region = EditorRegionFrame("Explorer", parent=self)
        explorer_region.set_widget(explorer or QWidget(self))
        explorer_region.setMinimumWidth(160)

        inspector_region = EditorRegionFrame("Inspector", parent=self)
        inspector_region.set_widget(inspector or QWidget(self))
        inspector_region.setMinimumWidth(180)

        # The left workstation column stacks Project Explorer above the
        # engineering Tool Shelf, avoiding two competing full-height columns.
        left = QSplitter(Qt.Orientation.Vertical, self)
        left.setChildrenCollapsible(True)
        left.addWidget(explorer_region)
        left.addWidget(shelf_region)
        left.setStretchFactor(0, 3)
        left.setStretchFactor(1, 2)
        left.setSizes([200, 132])

        # The drawing surface remains the dominant central region.
        center = QSplitter(Qt.Orientation.Vertical, self)
        center.setChildrenCollapsible(True)
        center.addWidget(settings_region)
        center.addWidget(canvas_region)
        center.setStretchFactor(0, 0)
        center.setStretchFactor(1, 1)
        center.setSizes([0, 600])

        sidebar = QSplitter(Qt.Orientation.Vertical, self)
        sidebar.setChildrenCollapsible(True)
        sidebar.addWidget(inspector_region)
        overlay_region = EditorRegionFrame("Overlay", parent=self)
        overlay_region.set_widget(overlay or QWidget(self))
        overlay_region.setVisible(False)
        sidebar.addWidget(overlay_region)
        sidebar.setStretchFactor(0, 1)
        sidebar.setStretchFactor(1, 0)
        sidebar.setSizes([0, 0])

        body = QSplitter(Qt.Orientation.Horizontal, self)
        body.setChildrenCollapsible(True)
        body.addWidget(left)
        body.addWidget(center)
        body.addWidget(sidebar)
        body.setStretchFactor(0, 0)
        body.setStretchFactor(1, 1)
        body.setStretchFactor(2, 0)
        # Match the reference's narrow left engineering-tool palette and
        # preserve the maximum practical width for the SLD drawing surface.
        # The 156 px left column crosses ToolShelf's compact-mode threshold
        # while retaining its 100 px search affordance and 132 px compact
        # minimum; the right inspector column remains independently restorable.
        body.setSizes([156, 900, 220])

        elements_region = EditorRegionFrame("Elements", parent=self)
        elements_region.set_widget(elements or QWidget(self))
        # Bottom utility panes are optional, but must retain enough vertical
        # extent to expose their primary content when opened together.
        elements_region.setMinimumHeight(96)
        elements_region.setVisible(False)

        diagnostics_region = EditorRegionFrame("Messages", parent=self)
        diagnostics_region.set_widget(diagnostics or QWidget(self))
        diagnostics_region.setMinimumHeight(120)
        diagnostics_region.setVisible(False)

        bottom = QSplitter(Qt.Orientation.Vertical, self)
        bottom.setObjectName("SLDBottomUtilitySplitter")
        bottom.setAccessibleName("SLD bottom utility panels")
        bottom.setAccessibleDescription(
            "Resize the optional Elements and Messages panels independently. "
            "Each panel can be hidden or restored from the workspace utility controls."
        )
        bottom.setChildrenCollapsible(True)
        bottom.addWidget(elements_region)
        bottom.addWidget(diagnostics_region)
        bottom.setStretchFactor(0, 1)
        bottom.setStretchFactor(1, 1)
        bottom.setSizes([112, 144])
        bottom.setVisible(False)

        status_region = EditorRegionFrame("Status", parent=self)
        self._status_label = status or QLabel("SLD | Select | Snap ON | Grid ON", status_region)
        status_region.set_widget(self._status_label)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(header, 0)
        root.addWidget(document_tabs_region, 0)
        root.addWidget(body, 1)
        root.addWidget(bottom, 0)
        root.addWidget(status_region, 0)

        self.setObjectName("SLDEditor")
        self._region_widgets = {
            "header": header,
            "document_tabs": document_tabs_region,
            "explorer": explorer_region,
            "tool_shelf": shelf_region,
            "tool_settings": settings_region,
            "canvas": canvas_region,
            "sidebar": inspector_region,
            "overlay": overlay_region,
            "elements": elements_region,
            "diagnostics": diagnostics_region,
            "status": status_region,
        }
        document_tabs_widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        shelf.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        settings.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        for previous, current in ((self._restore_button, document_tabs_widget), (document_tabs_widget, shelf), (shelf, settings), (settings, canvas)):
            QWidget.setTabOrder(previous, current)
        self._tool_shelf = shelf
        self._document_tabs = document_tabs_widget
        self._tool_settings = settings
        self._editor_context = None
        self._region_splitters = {
            "body": body,
            "left": left,
            "center": center,
            "sidebar": sidebar,
            "bottom": bottom,
        }
        for splitter in self._region_splitters.values():
            splitter.splitterMoved.connect(lambda *_args: self.workspace_preferences_changed.emit())
        for frame in (
            header, document_tabs_region, shelf_region, settings_region, canvas_region,
            explorer_region, inspector_region, overlay_region,
            elements_region, diagnostics_region, status_region,
        ):
            frame.set_title_visible(False)

        self._region_user_visibility: dict[str, bool] = {}
        self._region_user_overrides: set[str] = set()
        self._definition_visibility: dict[str, bool] = {}
        self._region_preferred_sizes: dict[str, int] = {}
        # Preserve engineer-adjusted splitter dimensions across collapse/restore.
        # These are transient UI preferences, never project or electrical state.
        self._last_visible_region_sizes: dict[str, int] = {}
        self._editor_definition_applied = False
        self._initial_sizes_pending = True
        self._canonical_initial_sizes_applied = False
        self._pending_workspace_splitter_sizes: dict[str, list[int]] = {}
        # Nested splitters can receive their first usable geometry after the
        # parent editor's show/resize events. Observe their resize events so
        # pending initialization always gets another geometry-ready attempt.
        self._workspace_splitter_user_adjustments: set[str] = set()
        self._workspace_splitter_generation = 0
        self._workspace_splitter_move_slots: dict[str, object] = {}
        self._workspace_splitter_callbacks_disposed = False
        self._workspace_splitter_disposal_complete = False
        self._zoom_listener_disposed = False
        self._canvas_disposed = False
        self._region_disposal_steps: list[tuple[str, object, object]] | None = None
        for splitter_id, splitter in self._region_splitters.items():
            splitter.installEventFilter(self)
        self._bind_workspace_splitter_move_slots()
        self._presentation_maximized = False
        self._maximize_callback = None

        # The NavigationController is the sole zoom authority. Observe its
        # existing change notifications so the editor status strip stays live
        # without introducing another zoom or status state model.
        self._zoom_navigation_controller = getattr(
            self._canvas_surface, "navigation_controller", None
        )
        self._zoom_changed_listener = self._on_canvas_zoom_changed
        add_zoom_listener = getattr(
            self._zoom_navigation_controller, "add_zoom_changed_listener", None
        )
        if callable(add_zoom_listener):
            add_zoom_listener(self._zoom_changed_listener)

        # Start with the drawing surface unobstructed, matching the SLD-first
        # desktop workflow. Explorer, Inspector and Messages are controlled
        # through the single MainWindow utility rail and opened contextually.
        # Tool Settings stays hidden until the active tool contributes settings.
        for region_id in ("explorer", "sidebar", "elements", "diagnostics"):
            self.set_region_visible(region_id, False, user=False)
        self.set_region_visible("tool_settings", False, user=False)

    def deactivate_workspace(self) -> None:
        """Release transient editor focus without clearing the mounted project canvas.

        The editor host may call this during ordinary navigation between Areas
        or Editors. The SLD document, committed projection, draft projection,
        selection and viewport therefore remain intact while this widget is
        hidden and later reactivated.
        """
        return

    @property
    def is_disposed(self) -> bool:
        """Whether this editor has completed its terminal disposal transition."""
        return bool(self._workspace_splitter_callbacks_disposed)

    def clear_project_state(self) -> None:
        """Clear SLD presentation state after an actual project transition."""
        # Disposal is terminal for this editor instance. A late project-change
        # notification must not call into its already-disposed canvas aggregate
        # or refresh presentation controls during teardown.
        if self._workspace_splitter_callbacks_disposed:
            return
        # Project replacement is a lifecycle boundary for the mounted canvas,
        # but splitter dimensions and panel visibility belong to the reusable
        # workbench workspace. Rebind generation-scoped move callbacks without
        # discarding its pending geometry or engineer-adjusted layout state.
        self._advance_workspace_splitter_generation()
        canvas_region = self._region_widgets.get("canvas")
        canvas_surface = canvas_region.contained_widget if canvas_region is not None else None
        clear = getattr(canvas_surface, "clear_project_state", None)
        if callable(clear):
            clear()
        self._refresh_canvas_controls()
        self._refresh_canvas_status()

    def dispose_editor(self) -> None:
        """Permanently dispose owned resources, allowing failed phases to retry."""
        if self._workspace_splitter_disposal_complete:
            return
        if not self._workspace_splitter_callbacks_disposed:
            # Terminally reject activation immediately, even if a later cleanup
            # phase fails and the host must retain this widget for retry.
            self._workspace_splitter_callbacks_disposed = True
            self._workspace_splitter_generation += 1
        self._unbind_workspace_splitter_move_slots()
        for splitter in self._region_splitters.values():
            splitter.removeEventFilter(self)
        self._pending_workspace_splitter_sizes.clear()
        self._workspace_splitter_user_adjustments.clear()

        if not self._zoom_listener_disposed:
            navigation = self._zoom_navigation_controller
            remove_zoom_listener = getattr(
                navigation, "remove_zoom_changed_listener", None
            )
            if callable(remove_zoom_listener):
                remove_zoom_listener(self._zoom_changed_listener)
            self._zoom_listener_disposed = True
            self._zoom_navigation_controller = None

        # The editor is the concrete composition owner of its document-tab
        # widget. Release the retained manager and command callbacks before
        # disposing the canvas presentation.
        self._document_tabs.dispose()
        self._dispose_owned_region_widgets()

        if not self._canvas_disposed:
            canvas_region = self._region_widgets.get("canvas")
            canvas_surface = canvas_region.contained_widget if canvas_region is not None else None
            dispose = getattr(canvas_surface, "dispose_canvas", None)
            if callable(dispose):
                dispose()
            self._canvas_disposed = True

        self._workspace_splitter_disposal_complete = True

    def _dispose_owned_region_widgets(self) -> None:
        """Release exact lifecycle hooks of widgets adopted by SLD Regions."""
        if self._region_disposal_steps is None:
            steps: list[tuple[str, object, object]] = []
            seen: set[int] = set()
            for region_id in ("explorer", "sidebar", "elements", "diagnostics", "overlay"):
                region = self._region_widgets.get(region_id)
                widget = getattr(region, "contained_widget", None) if region is not None else None
                candidates = [widget] if isinstance(widget, QWidget) else []
                # The Explorer is a tab host; its page widgets are also adopted
                # by this editor and may expose their own exact release contract.
                if widget is not None:
                    count = getattr(widget, "count", None)
                    page_at = getattr(widget, "widget", None)
                    if callable(count) and callable(page_at):
                        for index in range(count()):
                            page = page_at(index)
                            if isinstance(page, QWidget):
                                candidates.append(page)
                for candidate in candidates:
                    if id(candidate) in seen:
                        continue
                    seen.add(id(candidate))
                    cleanup = next((
                        getattr(candidate, name, None)
                        for name in ("dispose_editor", "dispose", "unbind_configuration_runtime")
                        if callable(getattr(candidate, name, None))
                    ), None)
                    if callable(cleanup):
                        steps.append((region_id, candidate, cleanup))
            self._region_disposal_steps = steps

        remaining: list[tuple[str, object, object]] = []
        failures: list[BaseException] = []
        for region_id, _widget, cleanup in self._region_disposal_steps:
            try:
                cleanup()
            except BaseException as exc:
                failures.append(exc)
                remaining.append((region_id, _widget, cleanup))
        self._region_disposal_steps = remaining
        if failures:
            raise BaseExceptionGroup(
                "SLD Region widget disposal incomplete; failed owners remain retryable.",
                failures,
            )

    def _on_canvas_zoom_changed(self, _zoom_level: float) -> None:
        """Refresh the existing SLD status strip from authoritative zoom state."""
        self._refresh_canvas_status()

    def set_document_lifecycle(self, document_manager: object, *, activate, new_document, close_document) -> None:
        """Bind the tab strip to the canonical document lifecycle."""
        if self._workspace_splitter_callbacks_disposed:
            return
        self._document_tabs.bind(document_manager, activate=activate, new_document=new_document, close_document=close_document)
        self._refresh_canvas_controls()
        self._refresh_canvas_status()

    def refresh_document_tabs(self) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        self._document_tabs.refresh()
        self._refresh_canvas_controls()
        self._refresh_canvas_status()

    def set_maximize_callback(self, callback) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        if callback is not None and not callable(callback):
            raise TypeError("callback must be callable or None.")
        self._maximize_callback = callback

    def workspace_region_visibility(self) -> dict[str, bool]:
        """Capture effective visibility for canonical workspace regions."""
        if self._workspace_splitter_callbacks_disposed:
            return {}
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
        """Capture splitter geometry while retaining preferred sizes for hidden panes."""
        if self._workspace_splitter_callbacks_disposed:
            return {}
        self._capture_last_visible_splitter_sizes()
        region_keys = {
            "body": ("left", "canvas", "sidebar"),
            "left": ("explorer", "tool_shelf"),
            "center": ("tool_settings", "canvas"),
            "sidebar": ("inspector", "overlay"),
            "bottom": ("elements", "diagnostics"),
        }
        captured: dict[str, tuple[int, ...]] = {}
        for splitter_id, splitter in self._region_splitters.items():
            keys = region_keys.get(splitter_id, ())
            if splitter is None or splitter.count() < 2 or len(keys) != splitter.count():
                continue
            current = [int(value) for value in splitter.sizes()]
            if len(current) != len(keys):
                continue
            values = []
            for index, key in enumerate(keys):
                region_id = {
                    "inspector": "inspector",
                    "left": "left",
                }.get(key, key)
                frame = self._region_widgets.get(region_id)
                if key == "left":
                    visible = any(
                        not self._region_widgets[name].isHidden()
                        for name in ("explorer", "tool_shelf")
                    )
                elif key == "inspector":
                    frame = self._region_widgets.get("sidebar")
                    visible = frame is not None and not frame.isHidden()
                else:
                    visible = frame is not None and not frame.isHidden()
                remembered = self._last_visible_region_sizes.get(key)
                value = current[index] if visible and current[index] > 0 else remembered
                values.append(max(0, int(value)) if value is not None else max(0, current[index]))
            if sum(values) > 0:
                captured[splitter_id] = tuple(values)
        return captured
    def reset_workspace_preferences(self, definition: object) -> None:
        """Discard user overrides so canonical workspace defaults are restored."""
        if self._workspace_splitter_callbacks_disposed:
            return
        if hasattr(self, "_region_user_overrides"):
            self._region_user_overrides.clear()
            self._region_user_visibility.clear()
            self._restore_visibility.clear()
        # Splitter snapshots belong to the workspace whose preferences were
        # last applied. Never carry collapsed-pane history into another layout.
        self._last_visible_region_sizes.clear()
        # Invalidate callbacks already queued by the previous workspace
        # activation before resetting its deferred geometry state.
        self._advance_workspace_splitter_generation()
        # Deferred dimensions are scoped to one workspace realization only.
        self._pending_workspace_splitter_sizes.clear()
        self._workspace_splitter_user_adjustments.clear()
        for region in getattr(definition, "regions", ()) or ():
            region_id = getattr(region, "region_id", "")
            frame = self._region_widgets.get(region_id)
            if frame is not None and region_id not in {"header", "canvas", "status"}:
                if callable(getattr(self, "set_region_visible", None)):
                    self.set_region_visible(region_id, bool(getattr(region, "visible", True)), user=False)
                else:
                    frame.setVisible(bool(getattr(region, "visible", True)))

        # Reapply the target editor definition even when it is identical to
        # the previous workspace's definition. Otherwise Qt's live splitter
        # geometry can survive a preference-free workspace transition.
        self._editor_definition_applied = False
        self._initial_sizes_pending = True
        self._canonical_initial_sizes_applied = False
        self.apply_editor_definition(definition)

    def apply_workspace_preferences(self, *, region_visibility: object = None, splitter_sizes: object = None) -> None:
        """Apply validated, workspace-compatible presentation overrides."""
        if self._workspace_splitter_callbacks_disposed:
            return
        if region_visibility is not None and not isinstance(region_visibility, dict):
            raise TypeError("region_visibility must be a mapping.")
        if splitter_sizes is not None and not isinstance(splitter_sizes, dict):
            raise TypeError("splitter_sizes must be a mapping.")
        visibility = region_visibility or {}
        sizes_by_splitter = splitter_sizes or {}

        # A new preference application supersedes both pending dimensions
        # and splitter-move callbacks queued by an earlier activation.
        self._advance_workspace_splitter_generation()
        self._pending_workspace_splitter_sizes.clear()
        self._workspace_splitter_user_adjustments.clear()

        # The editor widget may be reused across workspaces. Its in-memory
        # collapse/restore snapshots must be rebuilt from the target workspace,
        # not inherited from the previously active workspace.
        self._last_visible_region_sizes.clear()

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
                # Persisted workspace visibility is a preference, not a fresh
                # manual action. Preserve its override semantics without
                # invalidating the saved splitter dimensions loaded alongside it.
                setter(region_id, visible, user=False)
                self._region_user_overrides.add(region_id)
                self._region_user_visibility[region_id] = visible
            else:
                frame.setVisible(visible)

        for splitter_id, supplied_sizes in sizes_by_splitter.items():
            splitter = self._region_splitters.get(splitter_id)
            # Ignore splitter records from a newer/older editor layout. They
            # must not invalidate compatible visibility or geometry records.
            if splitter is None or splitter.count() < 2:
                continue
            if not isinstance(supplied_sizes, (tuple, list)):
                continue
            sizes = list(supplied_sizes)
            if splitter_id == "body" and splitter.count() == 3 and len(sizes) == 4:
                # Migrate the former four-column SLD layout (Tool Shelf, Explorer,
                # Canvas, Inspector) into the stacked left workstation column.
                if any(type(value) is not int or value < 0 or value > 20000 for value in sizes):
                    continue
                sizes = [sizes[0] + sizes[1], sizes[2], sizes[3]]
            if len(sizes) > splitter.count():
                continue
            # Partial records are common after workspace schema evolution.
            # Keep current geometry for omitted or malformed entries and apply
            # every valid supplied dimension independently.
            current_sizes = [int(value) for value in splitter.sizes()]
            sizes = sizes + current_sizes[len(sizes):]
            sizes = [
                value if type(value) is int and 0 <= value <= 20000 else current_sizes[index]
                for index, value in enumerate(sizes)
            ]
            if sum(sizes) <= 0:
                continue
            # Preserve hidden panes' saved preferred extents separately from
            # Qt's zero-sized collapsed geometry so they restore correctly.
            region_keys = {
                "body": ("left", "canvas", "sidebar"),
                "left": ("explorer", "tool_shelf"),
                "center": ("tool_settings", "canvas"),
                "sidebar": ("inspector", "overlay"),
                "bottom": ("elements", "diagnostics"),
            }.get(splitter_id, ())
            if len(region_keys) == len(sizes):
                for region_id, value in zip(region_keys, sizes):
                    frame_id = "sidebar" if region_id == "inspector" else region_id
                    frame = self._region_widgets.get(frame_id)
                    if region_id == "left":
                        hidden = all(
                            self._region_widgets[name].isHidden()
                            for name in ("explorer", "tool_shelf")
                        )
                    else:
                        hidden = frame is not None and frame.isHidden()
                    if hidden and value > 0:
                        self._last_visible_region_sizes[region_id] = int(value)
            # Preferences are persisted across application versions and window
            # geometries. A formerly valid pane size may be smaller than the
            # current editor's minimum after a layout change or on a smaller
            # display. Preserve explicitly collapsed children, but clamp every
            # positive extent to the current hard minimum instead of rejecting
            # the entire workspace activation.
            horizontal = splitter.orientation() == Qt.Orientation.Horizontal
            normalized_sizes = []
            for index, value in enumerate(sizes):
                child = splitter.widget(index)
                minimum = child.minimumWidth() if horizontal else child.minimumHeight()
                normalized_sizes.append(0 if value == 0 else max(value, minimum))
            if (
                self._canonical_initial_sizes_applied
                and splitter.width() > 0
                and splitter.height() > 0
            ):
                splitter.setSizes(normalized_sizes)
            else:
                # Nested splitters can become usable independently. Queue each
                # saved record until its own geometry is available rather than
                # waiting for unrelated visible panes or applying to zero-size
                # hidden splitters.
                self._pending_workspace_splitter_sizes[splitter_id] = normalized_sizes
                self._initial_sizes_pending = True

        # Seed restoration history from the just-applied workspace geometry.
        # This keeps later hide/show operations consistent with its saved sizes.
        self._capture_last_visible_splitter_sizes()

    def region_widget(self, region_id: str) -> QWidget | None:
        return self._region_widgets.get(region_id)

    def region_visibility(self, region_id: str) -> bool | None:
        """Return effective user-visible region state, including maximized restore intent."""
        frame = self._region_widgets.get(region_id)
        if frame is None:
            return None
        if self._presentation_maximized:
            return bool(self._restore_visibility.get(region_id, not frame.isHidden()))
        return not frame.isHidden()

    def apply_editor_definition(self, definition: object) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        preferred: dict[str, int] = {}
        first_application = not self._editor_definition_applied
        old_preferred = self._region_preferred_sizes.copy()
        affected: set[str] = {
            "tool_shelf", "explorer", "sidebar", "overlay", "tool_settings"
        } if first_application else set()

        for region in getattr(definition, "regions", ()) or ():
            region_id = getattr(region, "region_id", "")
            frame = self._region_widgets.get(region_id)
            visible = bool(getattr(region, "visible", True))
            previous_definition_visibility = self._definition_visibility.get(region_id)
            self._definition_visibility[region_id] = visible
            if region_id not in self._region_user_overrides:
                self._region_user_visibility[region_id] = visible
            if region_id in {"header", "canvas", "status"}:
                self._region_user_visibility[region_id] = True
            if frame is not None:
                effective_visible = self._region_user_visibility.get(region_id, visible)
                actual_visible = not frame.isHidden()
                if region_id not in {"header", "canvas", "status"}:
                    if actual_visible != (False if self._presentation_maximized else effective_visible):
                        affected.add(region_id)
                    frame.setVisible(
                        False if self._presentation_maximized else effective_visible
                    )
                minimum = int(getattr(region, "minimum_size", 0) or 0)
                if region_id == "sidebar":
                    # The right inspector is a width-constrained side region.
                    frame.setMinimumWidth(max(frame.minimumWidth(), minimum))
                elif region_id in {"tool_shelf", "explorer", "header", "canvas", "tool_settings", "overlay", "elements", "diagnostics", "status"}:
                    # Explorer and Tool Shelf are vertically stacked in one
                    # left column; their Region minimums therefore constrain height.
                    frame.setMinimumHeight(max(frame.minimumHeight(), minimum))
                if previous_definition_visibility is not None and previous_definition_visibility != visible:
                    affected.add(region_id)
            value = getattr(region, "preferred_size", None)
            if value is not None:
                preferred[region_id] = int(value)

        changed_preferred = {
            region_id for region_id, value in preferred.items()
            if old_preferred.get(region_id) != value
        }
        affected.update(changed_preferred)
        self._region_preferred_sizes = preferred
        self._editor_definition_applied = True
        # Initial realization initializes all splitters. Later definition changes
        # touch only the splitter paths whose visibility/preferred size changed.
        if affected:
            self._apply_splitter_sizes(
                {region_id: preferred[region_id] for region_id in changed_preferred if region_id in preferred},
                affected=affected,
                preferred_regions=changed_preferred | (affected if first_application else set()),
            )
            if self._initial_sizes_pending:
                self._initial_sizes_pending = (
                    not self._canonical_initial_sizes_applied
                    or bool(self._pending_workspace_splitter_sizes)
                )
        self._region_splitters["left"].setVisible(
            not self._region_widgets["explorer"].isHidden() or not self._region_widgets["tool_shelf"].isHidden()
        )
        self._region_widgets["elements"].setVisible(
            False if self._presentation_maximized else self._region_user_visibility.get("elements", not self._region_widgets["elements"].isHidden())
        )
        self._region_widgets["diagnostics"].setVisible(
            False if self._presentation_maximized else self._region_user_visibility.get("diagnostics", not self._region_widgets["diagnostics"].isHidden())
        )
        self._region_splitters["bottom"].setVisible(
            not self._region_widgets["elements"].isHidden() or not self._region_widgets["diagnostics"].isHidden()
        )
        self._sync_panel_buttons()
        for region_id in ("tool_shelf", "explorer", "sidebar", "elements", "diagnostics", "tool_settings"):
            self.region_visibility_changed.emit(
                region_id, bool(self.region_visibility(region_id))
            )

    def _splitters_have_geometry(self) -> bool:
        # The outer body and the visible canvas/tool paths are required for the
        # initial layout. A hidden sidebar/overlay may legitimately have no
        # geometry and must not hold initialization pending forever.
        required = [self._region_splitters["body"], self._region_splitters["center"]]
        if (
            not self._region_widgets["explorer"].isHidden()
            or not self._region_widgets["tool_shelf"].isHidden()
        ):
            required.append(self._region_splitters["left"])
        if (
            not self._region_widgets["sidebar"].isHidden()
            or not self._region_widgets["overlay"].isHidden()
        ):
            required.append(self._region_splitters["sidebar"])
        if (
            not self._region_widgets["elements"].isHidden()
            or not self._region_widgets["diagnostics"].isHidden()
        ):
            required.append(self._region_splitters["bottom"])
        return all(splitter.width() > 0 and splitter.height() > 0 for splitter in required)

    def _realize_pending_initial_sizes(self) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        # Qt can deliver early widget events during construction, before the
        # initial-layout state is established.
        if not getattr(self, "_initial_sizes_pending", False):
            return
        # Workspace hosts commonly hide inactive editor widgets without
        # destroying them. Do not realize queued dimensions against geometry
        # retained from a deactivated workspace; showEvent retries the current
        # workspace's queue after this editor becomes active again.
        if not self.isVisible():
            return

        # The outer body and central canvas establish the usable workbench
        # geometry. Apply canonical defaults once they are ready; nested
        # splitters may receive geometry later and must not block this step.
        required = (
            self._region_splitters["body"],
            self._region_splitters["center"],
        )
        if not self._canonical_initial_sizes_applied:
            if not all(splitter.width() > 0 and splitter.height() > 0 for splitter in required):
                return
            # Mark before setSizes(), since Qt may synchronously deliver resize
            # events while splitter geometry is being recalculated.
            self._canonical_initial_sizes_applied = True
            self._apply_splitter_sizes(self._region_preferred_sizes)

        # Detach only splitter records whose own geometry is usable. Keep the
        # rest queued so a later nested-splitter resize can realize them without
        # reapplying canonical defaults or overwriting an already restored pane.
        pending = self._pending_workspace_splitter_sizes
        remaining: dict[str, list[int]] = {}
        for splitter_id, sizes in pending.items():
            # A user drag takes precedence over a saved dimension that was
            # waiting for this nested splitter to receive usable geometry.
            if splitter_id in self._workspace_splitter_user_adjustments:
                continue
            splitter = self._region_splitters.get(splitter_id)
            if (
                splitter is None
                or len(sizes) != splitter.count()
                or not splitter.isVisible()
                or splitter.width() <= 0
                or splitter.height() <= 0
            ):
                # A splitter hidden by a workspace visibility choice is not
                # geometry-ready, even if Qt retains its previous dimensions.
                # Keep its saved record until the containing pane is shown.
                remaining[splitter_id] = sizes
                continue
            horizontal = splitter.orientation() == Qt.Orientation.Horizontal
            normalized = []
            for index, value in enumerate(sizes):
                child = splitter.widget(index)
                minimum = child.minimumWidth() if horizontal else child.minimumHeight()
                normalized.append(0 if value == 0 else max(int(value), minimum))
            splitter.setSizes(normalized)
        self._pending_workspace_splitter_sizes = remaining
        self._initial_sizes_pending = bool(remaining)
        if self._canonical_initial_sizes_applied and not remaining:
            self._capture_last_visible_splitter_sizes()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._workspace_splitter_callbacks_disposed:
            return
        # The parent layout may assign usable geometry after showEvent.
        self._realize_pending_initial_sizes()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._workspace_splitter_callbacks_disposed:
            return
        # Retry only while initial realization is pending; never reset a user's
        # splitter positions after the first successful realization.
        self._realize_pending_initial_sizes()

    def eventFilter(self, watched, event) -> bool:
        if self._workspace_splitter_callbacks_disposed:
            return super().eventFilter(watched, event)
        if (
            getattr(self, "_initial_sizes_pending", False)
            and watched in getattr(self, "_region_splitters", {}).values()
            and event.type() == QEvent.Type.Resize
        ):
            self._realize_pending_initial_sizes()
        return super().eventFilter(watched, event)

    def _bind_workspace_splitter_move_slots(self) -> None:
        """Bind move callbacks to the current workspace activation generation."""
        if self._workspace_splitter_callbacks_disposed:
            return
        for splitter_id, splitter in self._region_splitters.items():
            previous = self._workspace_splitter_move_slots.get(splitter_id)
            if previous is not None:
                try:
                    splitter.splitterMoved.disconnect(previous)
                except (RuntimeError, TypeError):
                    pass
            generation = self._workspace_splitter_generation
            slot = (
                lambda _position, _index, region_splitter_id=splitter_id,
                activation_generation=generation:
                    self._on_workspace_splitter_moved(
                        region_splitter_id, activation_generation
                    )
            )
            self._workspace_splitter_move_slots[splitter_id] = slot
            splitter.splitterMoved.connect(slot)

    def _unbind_workspace_splitter_move_slots(self) -> None:
        """Disconnect only the callbacks owned by this editor instance."""
        for splitter_id, splitter in self._region_splitters.items():
            slot = self._workspace_splitter_move_slots.pop(splitter_id, None)
            if slot is None:
                continue
            try:
                splitter.splitterMoved.disconnect(slot)
            except (RuntimeError, TypeError):
                pass

    def _advance_workspace_splitter_generation(self) -> None:
        """Reject delayed move callbacks originating in an earlier activation."""
        if self._workspace_splitter_callbacks_disposed:
            return
        self._workspace_splitter_generation += 1
        self._bind_workspace_splitter_move_slots()

    def _on_workspace_splitter_moved(
        self, splitter_id: str, activation_generation: int | None = None
    ) -> None:
        """Give current-workspace engineer drags precedence over saved geometry."""
        if activation_generation != self._workspace_splitter_generation:
            return
        if splitter_id in self._pending_workspace_splitter_sizes:
            self._workspace_splitter_user_adjustments.add(splitter_id)

    def _invalidate_deferred_splitter_preferences(self, region_id: str) -> None:
        """Discard pending sizes invalidated by an explicit panel-layout change."""
        affected = {
            "tool_shelf": {"left", "body"},
            "explorer": {"left", "body"},
            "sidebar": {"sidebar", "body"},
            "overlay": {"sidebar", "body"},
            "tool_settings": {"center"},
            "elements": {"bottom"},
            "diagnostics": {"bottom"},
        }.get(region_id, set())
        for splitter_id in affected:
            if splitter_id in self._pending_workspace_splitter_sizes:
                self._pending_workspace_splitter_sizes.pop(splitter_id, None)
                self._workspace_splitter_user_adjustments.add(splitter_id)
        self._initial_sizes_pending = (
            not self._canonical_initial_sizes_applied
            or bool(self._pending_workspace_splitter_sizes)
        )

    def _capture_last_visible_splitter_sizes(self) -> None:
        """Remember non-collapsed user sizes before a panel is hidden."""
        body_sizes = self._region_splitters["body"].sizes()
        if (
            (not self._region_widgets["explorer"].isHidden() or not self._region_widgets["tool_shelf"].isHidden())
            and body_sizes and body_sizes[0] > 0
        ):
            self._last_visible_region_sizes["left"] = int(body_sizes[0])
        left_sizes = self._region_splitters["left"].sizes()
        if (
            not self._region_widgets["explorer"].isHidden()
            and not self._region_widgets["tool_shelf"].isHidden()
        ):
            for region_id, index in (("explorer", 0), ("tool_shelf", 1)):
                if index < len(left_sizes) and left_sizes[index] > 0:
                    self._last_visible_region_sizes[region_id] = int(left_sizes[index])

        if (
            (not self._region_widgets["sidebar"].isHidden() or not self._region_widgets["overlay"].isHidden())
            and len(body_sizes) > 2 and body_sizes[2] > 0
        ):
            self._last_visible_region_sizes["sidebar"] = int(body_sizes[2])

        center_sizes = self._region_splitters["center"].sizes()
        settings = self._region_widgets["tool_settings"]
        if not settings.isHidden() and center_sizes and center_sizes[0] > 0:
            self._last_visible_region_sizes["tool_settings"] = int(center_sizes[0])

        sidebar_sizes = self._region_splitters["sidebar"].sizes()
        inspector = self._region_widgets["sidebar"]
        overlay = self._region_widgets["overlay"]
        if not inspector.isHidden() and sidebar_sizes and sidebar_sizes[0] > 0:
            self._last_visible_region_sizes["inspector"] = int(sidebar_sizes[0])
        if not overlay.isHidden() and len(sidebar_sizes) > 1 and sidebar_sizes[1] > 0:
            self._last_visible_region_sizes["overlay"] = int(sidebar_sizes[1])

        bottom_sizes = self._region_splitters["bottom"].sizes()
        bottom_both_visible = all(
            not self._region_widgets[region_id].isHidden()
            for region_id in ("elements", "diagnostics")
        )
        for region_id, index in (("elements", 0), ("diagnostics", 1)):
            frame = self._region_widgets[region_id]
            if (
                not frame.isHidden()
                and index < len(bottom_sizes)
                and bottom_sizes[index] > 0
                # When one pane is already collapsed, Qt expands its sibling
                # to consume the available height. Do not mistake that
                # temporary expanded extent for the sibling's preferred size
                # and overwrite the snapshot captured before the first hide.
                and (bottom_both_visible or region_id not in self._last_visible_region_sizes)
            ):
                self._last_visible_region_sizes[region_id] = int(bottom_sizes[index])

    def _restore_region_size(
        self,
        region_id: str,
        preferred: dict[str, int],
        preferred_regions: set[str],
        default: int,
    ) -> int:
        """Resolve explicit workspace size, remembered user size, or default."""
        if region_id in preferred_regions and region_id in preferred:
            return int(preferred[region_id])
        remembered = self._last_visible_region_sizes.get(region_id)
        if remembered is not None and remembered > 0:
            return remembered
        return int(
            preferred.get(
                region_id, self._region_preferred_sizes.get(region_id, default)
            )
        )

    @staticmethod
    def _default_sld_region_widths(available: int) -> tuple[int, int]:
        """Resolve compact left-workstation and right-inspector widths.

        Explorer and Tool Shelf share one vertical column. The central canvas
        receives all remaining width, with a hard 420-DIP drawing allowance.
        """
        available = max(1, int(available))
        minimums = (180, 180)
        targets = (
            min(320, max(minimums[0], round(available * 0.18))),
            min(320, max(minimums[1], round(available * 0.18))),
        )
        budget = max(0, available - 420)
        if sum(targets) <= budget:
            return targets
        minimum_total = sum(minimums)
        if budget <= minimum_total:
            return minimums
        extra_budget = budget - minimum_total
        extras = tuple(target - minimum for target, minimum in zip(targets, minimums))
        extra_total = sum(extras)
        if extra_total <= 0:
            return minimums
        scaled = tuple(
            minimum + round(extra_budget * extra / extra_total)
            for minimum, extra in zip(minimums, extras)
        )
        remainder = budget - sum(scaled)
        return scaled[0], scaled[1] + remainder

    def _apply_splitter_sizes(
        self,
        preferred: dict[str, int] | None = None,
        *,
        affected: set[str] | None = None,
        preferred_regions: set[str] | None = None,
    ) -> None:
        preferred = preferred or {}
        preferred_regions = set(preferred) if preferred_regions is None else preferred_regions
        all_regions = {"tool_shelf", "explorer", "sidebar", "overlay", "tool_settings", "elements", "diagnostics"}
        affected = all_regions if affected is None else affected
        body = self._region_splitters["body"]
        if body.width() > 0 and affected.intersection({"tool_shelf", "explorer", "sidebar", "overlay"}):
            current = body.sizes()
            left_visible = (
                not self._region_widgets["tool_shelf"].isHidden()
                or not self._region_widgets["explorer"].isHidden()
            )
            sidebar_visible = (
                not self._region_widgets["sidebar"].isHidden()
                or not self._region_widgets["overlay"].isHidden()
            )
            handles = body.handleWidth() * max(0, body.count() - 1)
            available = max(1, body.width() - handles)
            responsive_left, responsive_sidebar = self._default_sld_region_widths(available)
            left_default = self._restore_region_size("left", preferred, preferred_regions, responsive_left)
            sidebar_default = self._restore_region_size("sidebar", preferred, preferred_regions, responsive_sidebar)
            left_size = (
                left_default
                if "left" in preferred_regions
                or (affected.intersection({"tool_shelf", "explorer"}) and left_visible and "left" in self._last_visible_region_sizes)
                else current[0] if left_visible and len(current) > 0 and current[0] > 0
                else left_default if left_visible else 0
            )
            sidebar_size = (
                sidebar_default
                if preferred_regions.intersection({"sidebar", "overlay"})
                or ("sidebar" in affected and sidebar_visible and "sidebar" in self._last_visible_region_sizes)
                else current[2] if sidebar_visible and len(current) > 2 and current[2] > 0
                else sidebar_default if sidebar_visible else 0
            )
            center_size = max(1, available - left_size - sidebar_size)
            self._region_splitters["left"].setVisible(left_visible)
            body.setSizes([left_size, center_size, sidebar_size])

        left = self._region_splitters["left"]
        left_visible = (
            not self._region_widgets["explorer"].isHidden()
            or not self._region_widgets["tool_shelf"].isHidden()
        )
        left.setVisible(left_visible)
        if left_visible and affected.intersection({"tool_shelf", "explorer"}):
            current = left.sizes()
            available = max(1, left.height() - left.handleWidth())
            explorer_visible = not self._region_widgets["explorer"].isHidden()
            shelf_visible = not self._region_widgets["tool_shelf"].isHidden()
            explorer_default = self._restore_region_size(
                "explorer", preferred, preferred_regions, max(1, round(available * 0.58))
            )
            shelf_default = self._restore_region_size(
                "tool_shelf", preferred, preferred_regions, max(1, available - explorer_default)
            )
            if explorer_visible and shelf_visible:
                explorer_size = self._restore_region_size(
                    "explorer", preferred, preferred_regions, max(1, round(available * 0.58))
                )
                shelf_size = self._restore_region_size(
                    "tool_shelf", preferred, preferred_regions, max(1, available - explorer_size)
                )
            elif explorer_visible:
                explorer_size, shelf_size = available, 0
            else:
                explorer_size, shelf_size = 0, available
            left.setSizes([explorer_size, shelf_size])

        bottom = self._region_splitters["bottom"]
        bottom_visible = (
            not self._region_widgets["elements"].isHidden()
            or not self._region_widgets["diagnostics"].isHidden()
        )
        bottom.setVisible(bottom_visible)
        if bottom_visible and affected.intersection({"elements", "diagnostics"}):
            current = bottom.sizes()
            elements_visible = not self._region_widgets["elements"].isHidden()
            diagnostics_visible = not self._region_widgets["diagnostics"].isHidden()
            elements_default = self._restore_region_size("elements", preferred, preferred_regions, 140)
            diagnostics_default = self._restore_region_size("diagnostics", preferred, preferred_regions, 160)
            elements_size = (
                elements_default if "elements" in preferred_regions
                else current[0] if elements_visible and len(current) > 0 and current[0] > 0
                else elements_default if elements_visible else 0
            )
            diagnostics_size = (
                diagnostics_default if "diagnostics" in preferred_regions
                else current[1] if diagnostics_visible and len(current) > 1 and current[1] > 0
                else diagnostics_default if diagnostics_visible else 0
            )
            bottom.setSizes([elements_size, diagnostics_size])

        center = self._region_splitters["center"]
        if center.height() > 0 and "tool_settings" in affected:
            current = center.sizes()
            settings_visible = not self._region_widgets["tool_settings"].isHidden()
            settings_default = self._restore_region_size(
                "tool_settings", preferred, preferred_regions, 42
            )
            settings = (
                settings_default
                if "tool_settings" in preferred_regions
                or (
                    "tool_settings" in affected
                    and settings_visible
                    and "tool_settings" in self._last_visible_region_sizes
                )
                else current[0] if settings_visible and len(current) > 0 and current[0] > 0
                else settings_default if settings_visible else 0
            )
            center.setSizes([settings, max(1, center.height() - settings - center.handleWidth())])

        sidebar_splitter = self._region_splitters["sidebar"]
        if sidebar_splitter.height() > 0 and affected.intersection({"sidebar", "overlay"}):
            current = sidebar_splitter.sizes()
            inspector_visible = not self._region_widgets["sidebar"].isHidden()
            overlay_visible = not self._region_widgets["overlay"].isHidden()
            overlay_default = self._restore_region_size(
                "overlay", preferred, preferred_regions, 120
            )
            if "overlay" in preferred_regions:
                overlay_size = overlay_default if overlay_visible else 0
            elif (
                "overlay" in affected
                and overlay_visible
                and "overlay" in self._last_visible_region_sizes
            ):
                overlay_size = overlay_default
            elif overlay_visible and len(current) > 1 and current[1] > 0:
                overlay_size = current[1]
            else:
                overlay_size = overlay_default if overlay_visible else 0
            inspector_size = (
                self._restore_region_size(
                    "inspector",
                    preferred,
                    preferred_regions,
                    max(1, sidebar_splitter.height() - overlay_size - sidebar_splitter.handleWidth()),
                )
                if inspector_visible and "sidebar" in affected
                else current[0]
                if inspector_visible and len(current) > 0 and current[0] > 0
                else self._restore_region_size(
                    "inspector",
                    preferred,
                    preferred_regions,
                    max(1, sidebar_splitter.height() - overlay_size - sidebar_splitter.handleWidth()),
                )
                if inspector_visible else 0
            )
            sidebar_splitter.setSizes([inspector_size, overlay_size])

    def set_region_visible(self, region_id: str, visible: bool, *, user: bool = True) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        if region_id not in self._region_widgets:
            raise KeyError(f"Unknown SLD region: {region_id!r}")
        if region_id in {"header", "canvas", "status"}:
            return
        visible = bool(visible)
        if user:
            self._region_user_overrides.add(region_id)
            self._region_user_visibility[region_id] = visible
        frame = self._region_widgets[region_id]
        if self._presentation_maximized:
            # Option 2: allow choices while maximized, but keep panels hidden.
            # Contextual automation cannot overwrite the user's pending restore state.
            if user:
                previous_restore = self._restore_visibility.get(
                    region_id, not frame.isHidden()
                )
                self._restore_visibility[region_id] = visible
                if previous_restore != visible:
                    self._invalidate_deferred_splitter_preferences(region_id)
            self._sync_panel_buttons()
            self.region_visibility_changed.emit(region_id, bool(self.region_visibility(region_id)))
            return
        was_visible = not frame.isHidden()
        if user and was_visible != visible:
            self._invalidate_deferred_splitter_preferences(region_id)
        if was_visible and not visible:
            self._capture_last_visible_splitter_sizes()
        frame.setVisible(visible)
        if region_id in {"tool_shelf", "explorer"}:
            self._region_splitters["left"].setVisible(
                not self._region_widgets["tool_shelf"].isHidden()
                or not self._region_widgets["explorer"].isHidden()
            )
        if region_id in {"elements", "diagnostics"}:
            self._region_splitters["bottom"].setVisible(
                not self._region_widgets["elements"].isHidden()
                or not self._region_widgets["diagnostics"].isHidden()
            )
        # Repeated contextual refreshes must not reset a deliberate splitter drag.
        if was_visible != visible:
            self._apply_splitter_sizes(affected={region_id})
            # Visibility changes can make a previously deferred nested
            # splitter eligible for saved-size restoration. Its show/resize
            # events retry the queue; keep realization armed in the meantime.
            if self._pending_workspace_splitter_sizes:
                self._initial_sizes_pending = True
                self._realize_pending_initial_sizes()
        self._sync_panel_buttons()
        self.region_visibility_changed.emit(region_id, bool(self.region_visibility(region_id)))

    def update_contextual_regions(self) -> None:
        selected = getattr(getattr(self._editor_context, "engineering", None), "selected_ids", ()) or ()
        # Selection is a useful reason to surface the Inspector on demand.
        # An explicit user visibility choice always wins over contextual
        # automation; with no selection the drawing-first default is retained.
        if "sidebar" not in self._region_user_overrides and selected:
            self.set_region_visible("sidebar", True, user=False)
        self._sync_panel_buttons()

    def _sync_panel_buttons(self) -> None:
        for region_id, button in self._panel_buttons.items():
            visible = (
                self._restore_visibility.get(region_id, False)
                if self._presentation_maximized
                else not self._region_widgets[region_id].isHidden()
            )
            button.blockSignals(True)
            button.setChecked(visible)
            button.blockSignals(False)

    def set_presentation_maximized(self, maximized: bool) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        maximized = bool(maximized)
        if self._presentation_maximized == maximized:
            return
        if maximized:
            self._capture_last_visible_splitter_sizes()
        self._presentation_maximized = maximized
        if maximized:
            self._restore_visibility = {
                # isHidden() reports explicit visibility even when an ancestor
                # editor is temporarily inactive.
                rid: not self._region_widgets[rid].isHidden()
                for rid in ("explorer", "tool_shelf", "tool_settings", "sidebar", "overlay", "elements", "diagnostics")
            }
            for rid in ("explorer", "tool_shelf", "tool_settings", "sidebar", "overlay", "elements", "diagnostics"):
                self._region_widgets[rid].setVisible(False)
            self._restore_button.setVisible(True)
        else:
            for rid, visible in getattr(self, "_restore_visibility", {}).items():
                self._region_widgets[rid].setVisible(visible)
            self._restore_button.setVisible(False)
        changed_regions = set(getattr(self, "_restore_visibility", {}))
        self._apply_splitter_sizes(affected=changed_regions)
        self._sync_panel_buttons()
        self._region_splitters["bottom"].setVisible(
            not self._region_widgets["elements"].isHidden() or not self._region_widgets["diagnostics"].isHidden()
        )
        for region_id in ("explorer", "tool_shelf", "sidebar", "elements", "diagnostics", "tool_settings"):
            self.region_visibility_changed.emit(
                region_id, bool(self.region_visibility(region_id))
            )
        if callable(self._maximize_callback):
            self._maximize_callback(maximized)


    def _canvas_composition(self):
        """Return the active canvas aggregate; do not create a second settings owner."""
        return getattr(self._canvas_surface, "_composition", None)

    def _read_canvas_bool_preference(self, key: str, default: bool) -> bool:
        value = self._canvas_preferences.value(f"sld/canvas/{key}", default)
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"true", "1", "yes", "on"}:
                return True
            if normalized in {"false", "0", "no", "off"}:
                return False
        return bool(default)

    def _read_canvas_float_preference(self, key: str, default: float) -> float:
        value = self._canvas_preferences.value(f"sld/canvas/{key}", default)
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError):
            return float(default)

    def _apply_saved_canvas_preferences(self, composition) -> None:
        """Apply user preferences once to each newly composed SLD canvas."""
        if self._canvas_preferences_composition is composition:
            return
        self._canvas_preferences_composition = composition
        grid = composition.grid_system
        snap = composition.snap_system
        grid.set_visible(self._read_canvas_bool_preference("grid_visible", grid.visible))
        snap.set_grid_enabled(self._read_canvas_bool_preference("grid_snap", snap.grid_enabled))
        snap.set_object_enabled(self._read_canvas_bool_preference("object_snap", snap.object_enabled))
        tolerance = self._read_canvas_float_preference("snap_tolerance", snap.tolerance)
        try:
            snap.set_tolerance(tolerance)
        except (TypeError, ValueError, OverflowError):
            # Invalid/obsolete local preference data must not prevent the SLD
            # editor from opening; retain the composition's validated default.
            pass
        input_adapter = getattr(composition.interaction_manager, "input_adapter", None)
        set_endpoint_radius = getattr(input_adapter, "set_endpoint_snap_radius_dip", None)
        if callable(set_endpoint_radius):
            endpoint_radius = self._read_canvas_float_preference(
                "endpoint_snap_radius_dip", 10.0
            )
            try:
                set_endpoint_radius(endpoint_radius)
            except (TypeError, ValueError, OverflowError):
                # Ignore invalid local preferences and retain the adapter default.
                pass
        terminal_mode = str(
            self._canvas_preferences.value("sld/canvas/terminal_visibility", "on_hover")
        ).strip().lower()
        if terminal_mode not in {"always", "on_hover", "hidden", "auto"}:
            terminal_mode = "on_hover"
        self._apply_terminal_visibility_to_scene(composition, terminal_mode)
        composition.scene.update()

    def _apply_terminal_visibility_to_scene(self, composition, mode: str) -> None:
        """Apply a user-level presentation preference to current and future SLD symbols."""
        scene = composition.scene
        scene.setProperty("gridforge_terminal_visibility_mode", mode)
        navigation = getattr(self._canvas_surface, "navigation_controller", None)
        zoom_level = navigation.get_zoom_level() if navigation is not None else 1.0
        scene.setProperty("gridforge_terminal_zoom_level", float(zoom_level))
        for item in scene.items():
            setter = getattr(item, "set_terminal_visibility_mode", None)
            if callable(setter):
                setter(mode)

    def _set_terminal_visibility_mode(self, index: int) -> None:
        if index < 0:
            return
        mode = str(self._terminal_visibility_combo.itemData(index))
        if mode not in {"always", "on_hover", "hidden", "auto"}:
            return
        composition = self._canvas_composition()
        if composition is None:
            self._refresh_canvas_controls()
            return
        self._apply_terminal_visibility_to_scene(composition, mode)
        self._persist_canvas_preference("terminal_visibility", mode)
        composition.scene.update()
        self._refresh_canvas_status()

    def _persist_canvas_preference(self, key: str, value: object) -> None:
        self._canvas_preferences.setValue(f"sld/canvas/{key}", value)

    def _refresh_canvas_controls(self) -> None:
        composition = self._canvas_composition()
        snap = getattr(composition, "snap_system", None)
        grid = getattr(composition, "grid_system", None)
        if snap is None or grid is None:
            for button in self._canvas_controls.values():
                button.setEnabled(False)
            self._snap_tolerance_combo.setEnabled(False)
            self._endpoint_snap_radius_combo.setEnabled(False)
            self._terminal_visibility_combo.setEnabled(False)
            return
        self._apply_saved_canvas_preferences(composition)
        values = {"grid_visible": bool(grid.visible), "grid_snap": bool(snap.grid_enabled), "object_snap": bool(snap.object_enabled)}
        for key, value in values.items():
            button = self._canvas_controls[key]
            button.blockSignals(True)
            button.setChecked(value)
            button.blockSignals(False)
            button.setEnabled(True)
        self._snap_tolerance_combo.setEnabled(True)
        tolerance = float(snap.tolerance)
        index = self._snap_tolerance_combo.findData(tolerance)
        previous_blocked = self._snap_tolerance_combo.blockSignals(True)
        if index < 0:
            self._snap_tolerance_combo.addItem(f"Snap {tolerance:g}", tolerance)
            index = self._snap_tolerance_combo.findData(tolerance)
        self._snap_tolerance_combo.setCurrentIndex(index)
        self._snap_tolerance_combo.blockSignals(previous_blocked)

        input_adapter = getattr(composition.interaction_manager, "input_adapter", None)
        radius = getattr(input_adapter, "endpoint_snap_radius_dip", None)
        self._endpoint_snap_radius_combo.setEnabled(radius is not None)
        if radius is not None:
            radius = float(radius)
            radius_index = self._endpoint_snap_radius_combo.findData(radius)
            radius_blocked = self._endpoint_snap_radius_combo.blockSignals(True)
            if radius_index < 0:
                self._endpoint_snap_radius_combo.addItem(
                    f"Endpoint {radius:g} DIP", radius
                )
                radius_index = self._endpoint_snap_radius_combo.findData(radius)
            self._endpoint_snap_radius_combo.setCurrentIndex(radius_index)
            self._endpoint_snap_radius_combo.blockSignals(radius_blocked)

        terminal_mode = str(
            self._canvas_preferences.value("sld/canvas/terminal_visibility", "on_hover")
        ).strip().lower()
        if terminal_mode not in {"always", "on_hover", "hidden", "auto"}:
            terminal_mode = "on_hover"
        terminal_index = self._terminal_visibility_combo.findData(terminal_mode)
        terminal_blocked = self._terminal_visibility_combo.blockSignals(True)
        self._terminal_visibility_combo.setCurrentIndex(terminal_index)
        self._terminal_visibility_combo.blockSignals(terminal_blocked)
        self._terminal_visibility_combo.setEnabled(True)

    def _toggle_canvas_control(self, control: str) -> None:
        button = self._canvas_controls[control]
        if button.isEnabled():
            self._set_canvas_control(control, not button.isChecked())

    def _set_canvas_control(self, control: str, enabled: bool) -> None:
        composition = self._canvas_composition()
        if control not in self._canvas_controls:
            raise ValueError(f"Unsupported SLD canvas control: {control!r}")
        button = self._canvas_controls[control]
        previous_blocked = button.blockSignals(True)
        button.setChecked(bool(enabled))
        button.blockSignals(previous_blocked)
        if composition is None:
            self._refresh_canvas_controls()
            return
        if control == "grid_visible":
            composition.grid_system.set_visible(bool(enabled))
            composition.scene.update()
        elif control == "grid_snap":
            composition.snap_system.set_grid_enabled(bool(enabled))
        elif control == "object_snap":
            composition.snap_system.set_object_enabled(bool(enabled))
        else:
            raise ValueError(f"Unsupported SLD canvas control: {control!r}")
        self._persist_canvas_preference(control, bool(enabled))
        self._refresh_canvas_controls()
        self._refresh_canvas_status()

    def _set_snap_tolerance(self, index: int) -> None:
        if index < 0:
            return
        composition = self._canvas_composition()
        if composition is None:
            self._refresh_canvas_controls()
            return
        tolerance = float(self._snap_tolerance_combo.itemData(index))
        composition.snap_system.set_tolerance(tolerance)
        self._persist_canvas_preference("snap_tolerance", tolerance)
        self._refresh_canvas_controls()
        self._refresh_canvas_status()

    def _set_endpoint_snap_radius(self, index: int) -> None:
        if index < 0:
            return
        composition = self._canvas_composition()
        input_adapter = getattr(
            getattr(composition, "interaction_manager", None),
            "input_adapter",
            None,
        )
        setter = getattr(input_adapter, "set_endpoint_snap_radius_dip", None)
        if not callable(setter):
            self._refresh_canvas_controls()
            return
        radius = float(self._endpoint_snap_radius_combo.itemData(index))
        setter(radius)
        self._persist_canvas_preference("endpoint_snap_radius_dip", radius)
        self._refresh_canvas_controls()
        self._refresh_canvas_status()

    def _refresh_canvas_status(self) -> None:
        composition = self._canvas_composition()
        snap = getattr(composition, "snap_system", None)
        grid = getattr(composition, "grid_system", None)
        selected = getattr(getattr(self._editor_context, "engineering", None), "selected_ids", ()) or ()
        if snap is None or grid is None:
            self._status_label.setText("SLD | Canvas settings unavailable")
            return
        input_adapter = getattr(composition.interaction_manager, "input_adapter", None)
        endpoint_radius = getattr(input_adapter, "endpoint_snap_radius_dip", None)
        endpoint_status = (
            f" | Endpoint Snap {float(endpoint_radius):g} DIP"
            if endpoint_radius is not None else ""
        )
        navigation = getattr(self._canvas_surface, "navigation_controller", None)
        get_zoom_level = getattr(navigation, "get_zoom_level", None)
        zoom_status = (
            f" | Zoom {float(get_zoom_level()) * 100.0:.0f}%"
            if callable(get_zoom_level) else ""
        )
        self._status_label.setText(
            f"SLD{zoom_status} | Grid Snap {'ON' if snap.grid_enabled else 'OFF'} | "
            f"Object Snap {'ON' if snap.object_enabled else 'OFF'} | "
            f"Grid {'ON' if grid.visible else 'OFF'} | "
            f"Scene Tolerance {snap.tolerance:g}{endpoint_status} | "
            f"Terminals: {self._terminal_visibility_combo.currentData() or 'on_hover'} | "
            f"Selected: {len(selected)}"
        )

    def set_workbench_mode(self, mode: str) -> None:
        """Keep SLD inspection available while gating authoring-only controls."""
        if self._workspace_splitter_callbacks_disposed:
            return
        normalized = str(mode).strip().lower()
        if normalized not in {"edit", "study"}:
            raise ValueError("mode must be 'edit' or 'study'.")
        editing_enabled = normalized == "edit"
        self._workbench_mode = normalized
        # Selection, canvas navigation, Explorer and Inspector remain usable
        # in Study Mode. Only the equipment/tool catalogue and its settings
        # are disabled; Application authorization remains the final guard.
        self._tool_shelf.setEnabled(editing_enabled)
        self._tool_settings.setEnabled(editing_enabled)

    def set_editor_context(self, context: object | None) -> None:
        if self._workspace_splitter_callbacks_disposed:
            return
        self._editor_context = context
        setter = getattr(self._tool_shelf, "refresh_runtime_state", None)
        if callable(setter):
            setter()
        settings = getattr(self._tool_settings, "set_context", None)
        if callable(settings):
            settings(context)
        active = getattr(context, "active_tool", None) if context is not None else None
        self._tool_shelf.set_active_tool(active)
        tool_settings = getattr(context, "tool_settings", None) if context is not None else None
        has_tool_settings = bool(tool_settings is not None and getattr(tool_settings, "values", {}))
        self.set_region_visible("tool_settings", has_tool_settings, user=False)
        self.update_contextual_regions()
        self._refresh_canvas_controls()
        self._refresh_canvas_status()


__all__ = ["SLDEditor", "ToolDefinition"]
