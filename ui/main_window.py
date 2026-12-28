# ============================================================
# GridForge V2
# ============================================================
#
# File:
#     ui/main_window.py
#
# Purpose:
#     Main Qt application host.
#
# Author:
#     Subhendu Mishra
#
# Architectural boundary
# ----------------------
#
# MainWindow owns:
#     - Qt window construction;
#     - central application surface hosting;
#     - legacy utility-panel dock mechanics only;
#     - plugin registry reference;
#     - Presentation/UI Controller reference.
#
# MainWindow does NOT own:
#     - WorkspaceDefinition;
#     - WorkspaceLayout;
#     - WorkspaceState;
#     - WorkspaceManager;
#     - WorkspaceController;
#     - WorkspaceRealizer;
#     - Workspace activation;
#     - Workspace construction;
#     - Application/Core state.
#
# Workspace orchestration and the Application read boundary are
# supplied by the Presentation composition boundary. MainWindow
# remains a mechanical Qt host and does not construct Core or
# Application read services.
#
# ============================================================

"""GridForge V2 Main Window.

MainWindow is deliberately a mechanical Qt host.
The supplied central surface is the already-composed shell/root
presentation widget. WorkspaceRealizer translates logical
WorkspaceLayout objects into host operations exposed by this class.
"""

from __future__ import annotations

from typing import Any

from ui.core.qt import (
    QAction,
    QActionGroup,
    QKeySequence,
    QDockWidget,
    QLabel,
    QMainWindow,
    QToolBar,
    Qt,
    QWidget,
)

from ui.core.controller import Controller
from ui.plugins.plugin_registry import PluginRegistry
from ui.styling.presentation_style import resolve_style_tokens

from collections.abc import Callable


class MainWindow(QMainWindow):
    """Main GridForge application window.

    This class provides the host surface required by the UI
    subsystem and WorkspaceRealizer. It never constructs or
    activates a Workspace and does not own Application/Core state.
    """

    WINDOW_TITLE = "GridForge V2"
    WINDOW_MINIMUM_WIDTH = 1200
    WINDOW_MINIMUM_HEIGHT = 800

    def __init__(
        self,
        controller: Controller | None = None,
        plugin_registry: PluginRegistry | None = None,
        central_surface: QWidget | None = None,
        parent: QWidget | None = None,
        close_handler: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(parent)

        self._controller = controller
        self._plugin_registry = plugin_registry
        self._close_handler = close_handler

        self._central_widget: QWidget | None = None

        self._initialize_window()
        self._initialize_central_surface(central_surface)
        self._workspace_actions: dict[str, QAction] = {}
        self._workspace_navigation_group: QActionGroup | None = None
        self._workspace_navigation_toolbar: QToolBar | None = None
        self._project_state_label: QLabel | None = None
        self._workspace_activation_handler: Callable[[str], None] | None = None
        self._contextual_toolbar: QToolBar | None = None
        self._contextual_action_router: Any | None = None
        self._contextual_action_ids: dict[str, tuple[str, ...]] = {}
        self._contextual_actions: dict[str, QAction] = {}
        self._active_workspace_id: str | None = None
        self._active_navigation_id: str | None = None
        self._navigation_workspace_ids: dict[str, str] = {}

    def configure_engineering_chrome(
        self,
        workspaces: tuple[tuple[str, str], ...],
        *,
        activate_workspace: Callable[[str], None],
        active_workspace_id: str | None = None,
        navigation_workspace_ids: dict[str, str] | None = None,
    ) -> None:
        """Install persistent navigation aliases and project-state chrome.

        Navigation IDs may represent focused surfaces inside a canonical
        workspace (for example Project and Libraries inside the SLD Explorer,
        or Reports inside Studies). The active workspace remains the
        authoritative editor context used by contextual actions.

        The window owns only Qt presentation. Workspace activation and project
        state remain supplied by the composition root.
        """
        if not isinstance(workspaces, tuple) or not workspaces:
            raise ValueError("workspaces must be a non-empty tuple.")
        if not callable(activate_workspace):
            raise TypeError("activate_workspace must be callable.")
        normalized: list[tuple[str, str]] = []
        seen: set[str] = set()
        for item in workspaces:
            if (
                not isinstance(item, tuple)
                or len(item) != 2
                or not all(isinstance(value, str) and value.strip() for value in item)
            ):
                raise ValueError("Each workspace entry must contain a non-empty ID and label.")
            workspace_id, label = item
            if workspace_id in seen:
                raise ValueError(f"Duplicate workspace navigation ID: {workspace_id!r}")
            seen.add(workspace_id)
            normalized.append((workspace_id, label))
        if navigation_workspace_ids is not None and not isinstance(navigation_workspace_ids, dict):
            raise TypeError("navigation_workspace_ids must be a mapping or None.")
        if active_workspace_id is not None and active_workspace_id not in seen and active_workspace_id not in (navigation_workspace_ids or {}).values():
            raise KeyError(f"Unknown active workspace: {active_workspace_id!r}")
        normalized_targets: dict[str, str] = {}
        for navigation_id, target_workspace_id in (navigation_workspace_ids or {}).items():
            if navigation_id not in seen:
                raise KeyError(f"Navigation alias {navigation_id!r} is not configured.")
            if not isinstance(target_workspace_id, str) or not target_workspace_id.strip():
                raise ValueError("Navigation targets must be non-empty workspace IDs.")
            normalized_targets[navigation_id] = target_workspace_id

        if self._workspace_navigation_toolbar is not None:
            self.removeToolBar(self._workspace_navigation_toolbar)
            self._workspace_navigation_toolbar.deleteLater()

        toolbar = QToolBar("Engineering Workspaces", self)
        toolbar.setObjectName("GridForgeEngineeringNavigation")
        toolbar.setAccessibleName("Engineering workspace navigation")
        toolbar.setAccessibleDescription("Use Tab to move between workspaces; Alt+1 through Alt+7 activates the corresponding navigation entry.")
        toolbar.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        group = QActionGroup(self)
        group.setExclusive(True)
        actions: dict[str, QAction] = {}
        self._workspace_activation_handler = activate_workspace
        for navigation_index, (workspace_id, label) in enumerate(normalized, start=1):
            action = QAction(label, self)
            action.setObjectName(f"GridForgeWorkspace_{workspace_id}")
            action.setCheckable(True)
            action.setToolTip(f"Open the {label} workspace (Alt+{navigation_index})")
            action.setStatusTip(f"Open the {label} workspace with Alt+{navigation_index}")
            action.setShortcut(QKeySequence(f"Alt+{navigation_index}"))
            action.setShortcutContext(Qt.ShortcutContext.WindowShortcut)
            action.triggered.connect(
                lambda _checked=False, selected_id=workspace_id: self._activate_workspace_from_navigation(selected_id)
            )
            group.addAction(action)
            toolbar.addAction(action)
            navigation_button = toolbar.widgetForAction(action)
            if navigation_button is not None:
                navigation_button.setAccessibleName(f"{label} workspace")
                navigation_button.setAccessibleDescription(
                    f"Activate the {label} workspace. Keyboard shortcut: Alt+{navigation_index}."
                )
                navigation_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            actions[workspace_id] = action

        navigation_buttons = [
            toolbar.widgetForAction(action)
            for action in actions.values()
            if toolbar.widgetForAction(action) is not None
        ]
        for previous, current in zip(navigation_buttons, navigation_buttons[1:]):
            QWidget.setTabOrder(previous, current)
        toolbar.addSeparator()
        state_label = QLabel("No project", toolbar)
        state_label.setObjectName("GridForgeProjectState")
        state_label.setProperty("saveState", "inactive")
        state_label.setMinimumWidth(resolve_style_tokens().project_state_min_width_px)
        state_label.setAccessibleName("Project, revision and save state")
        state_label.setAccessibleDescription("Read-only active project identity, revision and persistence status.")
        toolbar.addWidget(state_label)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        self._workspace_navigation_toolbar = toolbar
        self._workspace_navigation_group = group
        self._workspace_actions = actions
        self._project_state_label = state_label
        self._navigation_workspace_ids = normalized_targets
        self._active_navigation_id = None
        self.set_active_workspace(active_workspace_id)

    def configure_contextual_toolbar(
        self,
        action_router: Any,
        workspace_action_ids: dict[str, tuple[str, ...]],
        *,
        active_workspace_id: str | None = None,
    ) -> None:
        """Build the workspace toolbar from canonical routed action definitions."""
        if not callable(getattr(action_router, "dispatch", None)):
            raise TypeError("action_router must expose canonical dispatch().")
        if not isinstance(workspace_action_ids, dict):
            raise TypeError("workspace_action_ids must be a dictionary.")
        normalized: dict[str, tuple[str, ...]] = {}
        for workspace_id, action_ids in workspace_action_ids.items():
            if not isinstance(workspace_id, str) or not workspace_id.strip():
                raise ValueError("Workspace IDs must be non-empty strings.")
            if not isinstance(action_ids, tuple) or any(
                not isinstance(action_id, str) or not action_id.strip()
                for action_id in action_ids
            ):
                raise ValueError("Each workspace action list must be a tuple of action IDs.")
            if len(set(action_ids)) != len(action_ids):
                raise ValueError(f"Duplicate contextual action in {workspace_id!r}.")
            missing = tuple(action_id for action_id in action_ids if not action_router.has(action_id))
            if missing:
                raise KeyError(f"Contextual actions are not routed: {missing!r}")
            normalized[workspace_id] = action_ids

        if self._contextual_toolbar is not None:
            self.removeToolBar(self._contextual_toolbar)
            self._contextual_toolbar.deleteLater()

        toolbar = QToolBar("Workspace Tools", self)
        toolbar.setObjectName("GridForgeContextualToolbar")
        toolbar.setAccessibleName("Workspace contextual actions")
        toolbar.setAccessibleDescription(
            "Actions available in the active engineering workspace. Use Tab to move between actions."
        )
        toolbar.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        actions: dict[str, QAction] = {}
        all_ids = tuple(dict.fromkeys(
            action_id
            for action_ids in normalized.values()
            for action_id in action_ids
        ))
        for action_id in all_ids:
            definition = action_router.definition(action_id)
            action = QAction(definition.title, self)
            action.setObjectName(f"GridForgeAction_{action_id.replace('.', '_')}")
            tooltip = definition.description or definition.title
            if definition.shortcut:
                tooltip = f"{tooltip} ({definition.shortcut})"
            action.setToolTip(tooltip)
            action.setStatusTip(tooltip)
            action.setCheckable(definition.checkable)
            action.triggered.connect(
                lambda _checked=False, selected_id=action_id: action_router.dispatch(selected_id)
            )
            toolbar.addAction(action)
            action_button = toolbar.widgetForAction(action)
            if action_button is not None:
                action_button.setAccessibleName(definition.title)
                action_button.setAccessibleDescription(definition.description or definition.title)
                action_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            actions[action_id] = action
        contextual_buttons = [
            toolbar.widgetForAction(actions[action_id])
            for action_id in all_ids
            if toolbar.widgetForAction(actions[action_id]) is not None
        ]
        for previous, current in zip(contextual_buttons, contextual_buttons[1:]):
            QWidget.setTabOrder(previous, current)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)
        self._contextual_toolbar = toolbar
        self._contextual_action_router = action_router
        self._contextual_action_ids = normalized
        self._contextual_actions = actions
        self.set_active_workspace(active_workspace_id)

    def refresh_contextual_toolbar(self) -> None:
        """Re-project enabled and checked states from the canonical action router."""
        self._refresh_contextual_toolbar()

    def _refresh_contextual_toolbar(self) -> None:
        router = self._contextual_action_router
        active = self._active_workspace_id
        visible_ids = set(self._contextual_action_ids.get(active or "", ()))
        for action_id, action in self._contextual_actions.items():
            visible = action_id in visible_ids
            action.setVisible(visible)
            if not visible:
                continue
            try:
                action.setEnabled(bool(router.is_enabled(action_id)))
                if action.isCheckable():
                    action.setChecked(bool(router.is_checked(action_id)))
            except (KeyError, RuntimeError, TypeError, ValueError):
                action.setEnabled(False)
                if action.isCheckable():
                    action.setChecked(False)

    def _activate_workspace_from_navigation(self, workspace_id: str) -> None:
        handler = self._workspace_activation_handler
        if handler is None:
            return
        # Do not change the checked navigation item until the composition-owned
        # transition succeeds. A failed activation leaves the previous route
        # and contextual toolbar intact.
        handler(workspace_id)
        self._active_workspace_id = self._navigation_workspace_ids.get(
            workspace_id, workspace_id
        )
        self._active_navigation_id = workspace_id
        self._sync_workspace_navigation()
        self._refresh_contextual_toolbar()
        self._focus_active_workspace_entry()

    def _focus_active_workspace_entry(self) -> None:
        """Move keyboard focus to the active workspace's first available action."""
        toolbar = self._contextual_toolbar
        if toolbar is not None and toolbar.isVisible():
            for action_id in self._contextual_action_ids.get(self._active_workspace_id or "", ()):
                action = self._contextual_actions.get(action_id)
                if action is None or not action.isVisible() or not action.isEnabled():
                    continue
                button = toolbar.widgetForAction(action)
                if button is not None and button.isVisible() and button.isEnabled():
                    button.setFocus(Qt.FocusReason.ShortcutFocusReason)
                    return
        central = self._central_widget
        if central is not None and central.isVisible():
            central.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def _sync_workspace_navigation(self) -> None:
        for candidate_id, action in self._workspace_actions.items():
            action.setChecked(candidate_id == self._active_navigation_id)

    def set_active_workspace(self, workspace_id: str | None) -> None:
        """Reflect the committed editor while retaining a valid focused-surface alias."""
        self._active_workspace_id = workspace_id
        current_navigation = self._active_navigation_id
        if (
            current_navigation is not None
            and self._navigation_workspace_ids.get(current_navigation, current_navigation)
            == workspace_id
        ):
            # A project/library/report surface can be hosted by a canonical
            # discipline editor. Routine project-state refresh must not replace
            # the engineer's selected navigation destination with that editor.
            pass
        elif workspace_id in self._workspace_actions:
            self._active_navigation_id = workspace_id
        else:
            self._active_navigation_id = next(
                (
                    navigation_id
                    for navigation_id, target in self._navigation_workspace_ids.items()
                    if target == workspace_id
                ),
                None,
            )
        self._sync_workspace_navigation()
        self._refresh_contextual_toolbar()

    def set_workspace_navigation_enabled(
        self,
        workspace_id: str,
        enabled: bool,
        *,
        reason: str | None = None,
    ) -> None:
        """Enable only workspaces with a concrete registered activation route."""
        action = self._workspace_actions.get(workspace_id)
        if action is None:
            raise KeyError(f"Unknown workspace navigation ID: {workspace_id!r}")
        action.setEnabled(bool(enabled))
        if reason:
            action.setToolTip(reason)
        elif enabled:
            action.setToolTip(f"Open the {action.text()} workspace")

    def refresh_engineering_chrome(
        self,
        *,
        project_name: str | None,
        revision: str | int | None,
        dirty: bool,
        project_id: str | None = None,
        active_workspace_id: str | None,
    ) -> None:
        """Refresh the project/revision/save indicator from authoritative state."""
        if self._project_state_label is not None:
            name = project_name.strip() if isinstance(project_name, str) and project_name.strip() else "No project"
            identity = project_id.strip() if isinstance(project_id, str) and project_id.strip() else None
            identity_text = f"ID: {identity[:8]}" if identity else "ID: —"
            revision_text = f"Revision: {revision}" if revision is not None else "Revision: —"
            save_text = "Unsaved changes" if dirty else "Saved"
            self._project_state_label.setText(
                f"{name}  |  {identity_text}  |  {revision_text}  |  {save_text}"
            )
            state = (
                "inactive"
                if name.casefold() == "no project" and identity is None
                else "dirty" if dirty else "saved"
            )
            self._project_state_label.setProperty("saveState", state)
            style = self._project_state_label.style()
            style.unpolish(self._project_state_label)
            style.polish(self._project_state_label)
            self._project_state_label.update()
            self._project_state_label.setToolTip(
                f"Project: {name}; Project ID: {identity or 'unavailable'}; "
                f"{revision_text}; {save_text}"
            )
            self._project_state_label.setAccessibleDescription(
                f"Active project {name}; project ID {identity or 'unavailable'}; "
                f"{revision_text}; {save_text}. This is read-only Application lifecycle state."
            )
        self.set_active_workspace(active_workspace_id)

    @property
    def controller(self) -> Controller | None:
        """Return the Presentation/UI controller reference."""
        return self._controller

    @property
    def plugin_registry(self) -> PluginRegistry | None:
        """Return the plugin registry reference."""
        return self._plugin_registry

    @property
    def central_surface(self) -> QWidget | None:
        """Return the canonical central presentation surface."""
        return self._central_widget

    def set_close_handler(self, close_handler: Callable[[], bool] | None) -> None:
        """Install the composition-owned project shutdown decision boundary."""
        if close_handler is not None and not callable(close_handler):
            raise TypeError("close_handler must be callable or None.")
        self._close_handler = close_handler

    def closeEvent(self, event: Any) -> None:
        """Resolve dirty-project shutdown before allowing the Qt window to close."""
        if self._close_handler is None:
            # Closing without the composition-owned transition boundary could
            # bypass dirty-project resolution; fail closed.
            event.ignore()
            return
        if self._close_handler():
            event.accept()
        else:
            event.ignore()

    def _initialize_window(self) -> None:
        """Initialize basic Qt window properties."""
        self.setWindowTitle(self.WINDOW_TITLE)
        self.setMinimumSize(
            self.WINDOW_MINIMUM_WIDTH,
            self.WINDOW_MINIMUM_HEIGHT,
        )

    def _initialize_central_surface(
        self,
        central_surface: QWidget | None,
    ) -> None:
        """Install the already-composed shell/root presentation surface."""
        if central_surface is None:
            raise ValueError(
                "MainWindow requires the canonical shell/root composition widget."
            )
        if not isinstance(central_surface, QWidget):
            raise TypeError("central_surface must be a QWidget.")

        self._central_widget = central_surface
        self.setCentralWidget(central_surface)

    # ========================================================
    # Mechanical Dock Host Contract
    # ========================================================

    def add_dock_widget(
        self,
        area: Qt.DockWidgetArea,
        dock: QDockWidget,
    ) -> None:
        """Host an already-created dock widget in a Qt dock area."""
        self.addDockWidget(area, dock)

    def remove_dock_widget(
        self,
        dock: QDockWidget,
    ) -> None:
        """Remove a dock widget from the Qt host."""
        self.removeDockWidget(dock)

    def set_dock_visible(
        self,
        dock: QDockWidget,
        visible: bool,
    ) -> None:
        """Set dock visibility without owning workspace policy."""
        dock.setVisible(visible)

    def set_dock_floating(
        self,
        dock: QDockWidget,
        floating: bool,
    ) -> None:
        """Set the Qt floating state of an existing dock."""
        dock.setFloating(floating)

    def tabify_dock_widgets(
        self,
        first: QDockWidget,
        second: QDockWidget,
    ) -> None:
        """Tabify two existing docks through the Qt host API."""
        self.tabifyDockWidget(first, second)

    def resize_docks(
        self,
        docks: list[QDockWidget],
        sizes: list[int],
        orientation: Qt.Orientation,
    ) -> None:
        """Apply user-resizable default dock proportions through the Qt host."""
        if len(docks) != len(sizes):
            raise ValueError("docks and sizes must have equal lengths.")
        self.resizeDocks(docks, sizes, orientation)


__all__ = ["MainWindow"]
