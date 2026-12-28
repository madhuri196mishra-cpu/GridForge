"""
GridForge V2
============

File:
    ui/plugins/toolbar_plugin.py

Purpose
-------
Composition plugin responsible for creating and managing the
application toolbar.

Architectural role
------------------
ToolbarPlugin is a UI composition component.

It:
    - creates the toolbar presentation;
    - registers toolbar actions;
    - exposes the resulting QToolBar;
    - requests tool selection through the authoritative Controller;
    - reflects authoritative tool-selection state.

It does NOT:
    - own application state;
    - own tool state;
    - create or manage ToolManager;
    - create concrete tools;
    - manipulate Core directly;
    - perform electrical calculations;
    - construct controllers or services;
    - maintain a second tool/application-state model;
    - guess service APIs;
    - import Qt directly from PySide6.

Tool selection
--------------
The authoritative tool-selection path is:

    ToolbarPlugin
        |
        v
    PluginContext.controller
        |
        v
    Controller.set_tool(tool_id)
        |
        v
    authoritative application/tool state

The toolbar never treats its QAction state as authoritative.

After requesting a tool change, the toolbar synchronizes its
presentation from:

    Controller.get_current_tool_id()

Concrete tools are frozen at exactly:

    SelectTool
    BusTool
    WireTool

Canonical identifiers:

    select
    bus
    wire

Qt boundary
-----------
All Qt imports come through:

    ui.core.qt

PySide6 must not be imported directly by this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from ui.styling import resolve_style_tokens
from ui.core.qt import (
    QAction,
    QActionGroup,
    QMainWindow,
    QObject,
    QToolBar,
    QSize,
    Qt,
    Signal,
)

from ui.plugins.plugin_context import PluginContext
from ui.core.action_router import UIActionRouter


# ============================================================
# TOOLBAR ACTION SPECIFICATION
# ============================================================


@dataclass(frozen=True, slots=True)
class ToolbarActionSpec:
    """
    Declarative description of one toolbar action.

    ToolbarActionSpec contains presentation metadata only.

    It does not contain application state and does not reference
    controllers, ToolManager instances, or Core objects.
    """

    action_id: str

    text: str

    tool_id: Optional[str] = None

    icon: Any = None

    tooltip: Optional[str] = None

    shortcut: Optional[str] = None

    checkable: bool = False

    checked: bool = False

    enabled: bool = True

    separator_before: bool = False

    metadata: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        if (
            not isinstance(self.action_id, str)
            or not self.action_id.strip()
        ):
            raise ValueError(
                "action_id must be a non-empty string."
            )

        if not isinstance(self.text, str):
            raise TypeError(
                "text must be a string."
            )

        if (
            self.tool_id is not None
            and (
                not isinstance(self.tool_id, str)
                or not self.tool_id.strip()
            )
        ):
            raise ValueError(
                "tool_id must be a non-empty string or None."
            )

        if (
            self.tool_id is not None
            and not self.checkable
        ):
            raise ValueError(
                (
                    f"Toolbar action {self.action_id!r} "
                    "represents a tool and must be checkable."
                )
            )

        if self.checked and not self.checkable:
            raise ValueError(
                (
                    f"Toolbar action {self.action_id!r} "
                    "cannot be checked when checkable=False."
                )
            )

        if not isinstance(self.enabled, bool):
            raise TypeError(
                "enabled must be bool."
            )

        if not isinstance(self.checkable, bool):
            raise TypeError(
                "checkable must be bool."
            )

        if not isinstance(self.checked, bool):
            raise TypeError(
                "checked must be bool."
            )

        if not isinstance(self.separator_before, bool):
            raise TypeError(
                "separator_before must be bool."
            )

        if (
            self.tooltip is not None
            and not isinstance(self.tooltip, str)
        ):
            raise TypeError(
                "tooltip must be a string or None."
            )

        if (
            self.shortcut is not None
            and not isinstance(self.shortcut, str)
        ):
            raise TypeError(
                "shortcut must be a string or None."
            )

        if not isinstance(self.metadata, Mapping):
            raise TypeError(
                "metadata must be a Mapping."
            )


# ============================================================
# TOOLBAR PLUGIN
# ============================================================


class ToolbarPlugin(QObject):
    """
    GridForge toolbar composition plugin.

    Construction
    ------------
    The plugin is constructed without PluginContext.

    Application/UI dependencies are supplied exclusively through
    initialize(context).

    Ownership
    ---------
    The plugin owns toolbar composition and presentation bookkeeping.

    Application state remains outside the plugin.

    Dependency boundary
    -------------------
    The plugin receives the shared PluginContext during initialization.

    Tool selection is delegated through the authoritative Controller:

        context.controller.set_tool(tool_id)

    The current tool is read through:

        context.controller.get_current_tool_id()

    The plugin never manipulates ToolManager directly.
    """

    plugin_id = "toolbar"
    plugin_name = "Toolbar"
    plugin_version = "2.2"
    plugin_description = (
        "GridForge application toolbar composition."
    )

    plugin_dependencies: tuple[str, ...] = ()
    plugin_optional = False

    tool_selected = Signal(str)
    action_triggered = Signal(str)

    def __init__(
        self,
        parent: Optional[QObject] = None,
    ) -> None:
        """
        Construct an uninitialized ToolbarPlugin.

        PluginContext is intentionally not a constructor dependency.
        """

        super().__init__(parent)

        self._context: Optional[
            PluginContext
        ] = None

        self._toolbar: Optional[
            QToolBar
        ] = None

        self._actions: dict[
            str,
            QAction,
        ] = {}

        self._specs: dict[
            str,
            ToolbarActionSpec,
        ] = {}

        self._tool_action_ids: dict[
            str,
            str,
        ] = {}

        self._tool_group: Optional[
            QActionGroup
        ] = None

        self._initialized = False
        self._enabled_state_provider: Any = None

    # ========================================================
    # PROPERTIES
    # ========================================================

    @property
    def context(self) -> Optional[PluginContext]:
        """Return the active shared plugin context."""

        return self._context

    @property
    def toolbar(self) -> Optional[QToolBar]:
        """Return the composed toolbar."""

        return self._toolbar

    @property
    def widget(self) -> Optional[QToolBar]:
        """Return the composed toolbar as the plugin widget."""

        return self._toolbar

    @property
    def initialized(self) -> bool:
        """Return whether the plugin has been initialized."""

        return self._initialized

    @property
    def action_ids(self) -> tuple[str, ...]:
        """Return registered toolbar action identifiers."""

        return tuple(self._actions.keys())

    @property
    def tool_ids(self) -> tuple[str, ...]:
        """Return registered toolbar tool identifiers."""

        return tuple(self._tool_action_ids.keys())

    # ========================================================
    # LIFECYCLE
    # ========================================================

    def initialize(
        self,
        context: PluginContext,
    ) -> QToolBar:
        """
        Initialize and compose the toolbar.

        PluginContext is the sole application dependency boundary.

        Initialization is idempotent for the same lifecycle.
        """

        if not isinstance(
            context,
            PluginContext,
        ):
            raise TypeError(
                "ToolbarPlugin requires PluginContext."
            )

        if self._initialized:
            if self._context is not context:
                raise RuntimeError(
                    (
                        "ToolbarPlugin is already initialized "
                        "with a different PluginContext."
                    )
                )

            if self._toolbar is None:
                raise RuntimeError(
                    "ToolbarPlugin is initialized without a toolbar."
                )

            self._synchronize_tool_presentation()

            return self._toolbar

        self._validate_context(context)

        self._context = context

        try:
            self._create_toolbar()
            self._create_tool_group()
            self._register_default_actions()

            self._initialized = True

            if self._toolbar is None:
                raise RuntimeError(
                    "Toolbar creation produced no toolbar."
                )

            self._synchronize_tool_presentation()

            return self._toolbar

        except Exception:
            self._rollback_initialization()
            raise

    def shutdown(self) -> None:
        """
        Shut down toolbar composition.

        Application services, Controller, ToolManager, Core, and
        application state are never modified.

        Only plugin-owned presentation objects and references are
        released.
        """

        if not self._initialized:
            return

        self._remove_toolbar()

        self._actions.clear()
        self._specs.clear()
        self._tool_action_ids.clear()

        self._tool_group = None
        self._toolbar = None
        self._context = None
        self._initialized = False

    # ========================================================
    # CONTEXT VALIDATION
    # ========================================================

    @staticmethod
    def _validate_context(
        context: PluginContext,
    ) -> None:
        """
        Validate dependencies required by toolbar composition.
        """

        main_window = context.main_window

        if not isinstance(
            main_window,
            QMainWindow,
        ):
            raise TypeError(
                (
                    "PluginContext.main_window must be "
                    "QMainWindow for ToolbarPlugin."
                )
            )

        controller = context.controller

        if controller is None:
            raise RuntimeError(
                "ToolbarPlugin requires PluginContext.controller."
            )

        set_tool = getattr(
            controller,
            "set_tool",
            None,
        )

        if not callable(set_tool):
            raise TypeError(
                (
                    "PluginContext.controller must provide "
                    "set_tool(tool_id)."
                )
            )

        get_current_tool_id = getattr(
            controller,
            "get_current_tool_id",
            None,
        )

        if not callable(get_current_tool_id):
            raise TypeError(
                (
                    "PluginContext.controller must provide "
                    "get_current_tool_id()."
                )
            )

        if not isinstance(context.action_router, UIActionRouter):
            raise TypeError("ToolbarPlugin requires PluginContext.action_router.")

    # ========================================================
    # TOOLBAR CREATION
    # ========================================================

    def _create_toolbar(self) -> None:
        """
        Create and attach the application toolbar.

        MainWindow remains the application-level host.
        """

        context = self._context

        if context is None:
            raise RuntimeError(
                "ToolbarPlugin has no PluginContext."
            )

        main_window = context.main_window

        if not isinstance(
            main_window,
            QMainWindow,
        ):
            raise TypeError(
                (
                    "PluginContext.main_window must be "
                    "QMainWindow for ToolbarPlugin."
                )
            )

        if self._toolbar is not None:
            raise RuntimeError(
                "ToolbarPlugin already contains a toolbar."
            )

        toolbar = QToolBar(
            "GridForge Tools",
            main_window,
        )

        toolbar.setObjectName(
            "gridforge_tool_bar"
        )

        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setIconSize(QSize(16, 16))
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        tokens = resolve_style_tokens()
        toolbar.setMinimumHeight(tokens.toolbar_min_height_px)
        toolbar.setMaximumHeight(tokens.toolbar_max_height_px)

        main_window.addToolBar(
            Qt.ToolBarArea.TopToolBarArea,
            toolbar,
        )

        self._toolbar = toolbar

    def _create_tool_group(self) -> None:
        """
        Create the exclusive QAction group used for tool
        presentation.

        QActionGroup controls presentation exclusivity only.

        It does not own or represent application tool state.
        """

        if self._tool_group is not None:
            raise RuntimeError(
                "Toolbar tool action group already exists."
            )

        self._tool_group = QActionGroup(
            self
        )

        self._tool_group.setExclusive(True)

    # ========================================================
    # ACTION REGISTRATION
    # ========================================================

    def _register_default_actions(self) -> None:
        """Register the canonical GridForge toolbar actions."""

        for spec in default_tool_actions():
            self.add_action(spec)

    def add_action(
        self,
        spec: ToolbarActionSpec,
    ) -> QAction:
        """
        Add one toolbar action.

        The action is presentation-only.

        Tool behavior is delegated through the authoritative
        Controller boundary.
        """

        if not isinstance(
            spec,
            ToolbarActionSpec,
        ):
            raise TypeError(
                "spec must be ToolbarActionSpec."
            )

        if spec.action_id in self._actions:
            raise ValueError(
                (
                    f"Toolbar action "
                    f"{spec.action_id!r} "
                    "is already registered."
                )
            )

        if self._toolbar is None:
            raise RuntimeError(
                "Toolbar has not been initialized."
            )

        if spec.tool_id is not None:
            self._validate_tool_id(spec.tool_id)

        router = self._context.action_router if self._context is not None else None
        if not isinstance(router, UIActionRouter):
            raise RuntimeError("ToolbarPlugin requires the canonical UIActionRouter.")
        definition = router.definition(spec.action_id)

        if spec.separator_before:
            self._toolbar.addSeparator()

        action = QAction(self)
        action.setObjectName(spec.action_id)
        action.setText(spec.text)
        action.setEnabled(router.is_enabled(spec.action_id))
        action.setCheckable(definition.checkable or spec.checkable)

        if action.isCheckable():
            action.setChecked(definition.checked or spec.checked)

        tooltip = spec.tooltip if spec.tooltip is not None else definition.description
        action.setToolTip(tooltip)
        action.setStatusTip(tooltip)

        # Shared canonical shortcuts are menu-owned. A toolbar may set a
        # shortcut only when its own action spec explicitly declares one.
        if spec.shortcut:
            action.setShortcut(spec.shortcut)

        if spec.icon is not None:
            action.setIcon(
                spec.icon
            )

        action.triggered.connect(
            lambda _checked=False,
            action_id=spec.action_id:
                self._on_action_triggered(action_id)
        )

        self._actions[
            spec.action_id
        ] = action

        self._specs[
            spec.action_id
        ] = spec

        self._toolbar.addAction(action)

        try:
            if spec.tool_id is not None:
                self._register_tool_action(
                    spec,
                    action,
                )

        except Exception:
            self._toolbar.removeAction(action)

            self._actions.pop(
                spec.action_id,
                None,
            )

            self._specs.pop(
                spec.action_id,
                None,
            )

            action.deleteLater()

            raise

        return action

    def remove_action(
        self,
        action_id: str,
    ) -> Optional[QAction]:
        """Remove and return a registered toolbar action."""

        if not isinstance(
            action_id,
            str,
        ):
            raise TypeError(
                "action_id must be a string."
            )

        action = self._actions.pop(
            action_id,
            None,
        )

        spec = self._specs.pop(
            action_id,
            None,
        )

        if action is None:
            return None

        if (
            self._tool_group is not None
            and spec is not None
            and spec.tool_id is not None
        ):
            self._tool_group.removeAction(action)

            self._tool_action_ids.pop(
                spec.tool_id,
                None,
            )

        if self._toolbar is not None:
            self._toolbar.removeAction(action)

        action.deleteLater()

        return action

    # ========================================================
    # TOOL ACTIONS
    # ========================================================

    def _register_tool_action(
        self,
        spec: ToolbarActionSpec,
        action: QAction,
    ) -> None:
        """Register one action as a mutually exclusive tool action."""

        if spec.tool_id is None:
            raise ValueError(
                "Tool action must define tool_id."
            )

        if self._tool_group is None:
            raise RuntimeError(
                "Tool action group has not been initialized."
            )

        if spec.tool_id in self._tool_action_ids:
            raise ValueError(
                (
                    f"Tool {spec.tool_id!r} "
                    "already has a toolbar action."
                )
            )

        self._tool_action_ids[
            spec.tool_id
        ] = spec.action_id

        self._tool_group.addAction(action)

    # ========================================================
    # TOOL SELECTION
    # ========================================================

    def select_tool(
        self,
        tool_id: str,
    ) -> None:
        """Compatibility entry point that delegates to the canonical action route."""
        self._require_initialized()
        self._validate_tool_id(tool_id)
        action_id = self._tool_action_ids.get(tool_id)
        if action_id is None:
            raise KeyError(f"No toolbar action registered for tool {tool_id!r}.")
        router = self._context.action_router if self._context is not None else None
        if not isinstance(router, UIActionRouter):
            raise RuntimeError("ToolbarPlugin requires the canonical UIActionRouter.")
        try:
            router.dispatch(action_id)
        finally:
            self._synchronize_tool_presentation()
        authoritative_tool_id = self._context.controller.get_current_tool_id()
        if authoritative_tool_id == tool_id:
            self.tool_selected.emit(authoritative_tool_id)

    def synchronize_tool(self) -> None:
        """
        Synchronize toolbar presentation from the authoritative
        Controller tool state.

        No application state is modified.
        """

        self._require_initialized()

        self._synchronize_tool_presentation()

    def _synchronize_tool_presentation(self) -> None:
        """
        Read the authoritative current tool from Controller and
        synchronize QAction presentation.
        """

        context = self._context

        if context is None:
            raise RuntimeError(
                "ToolbarPlugin has no PluginContext."
            )

        controller = context.controller

        if controller is None:
            raise RuntimeError(
                "PluginContext.controller is required."
            )

        get_current_tool_id = getattr(
            controller,
            "get_current_tool_id",
            None,
        )

        if not callable(get_current_tool_id):
            raise TypeError(
                (
                    "PluginContext.controller must provide "
                    "get_current_tool_id()."
                )
            )

        tool_id = get_current_tool_id()

        if tool_id is None:
            self._clear_tool_presentation()
            return

        # The editor ToolShelf owns the complete tool inventory. The global
        # command toolbar may intentionally omit the active tool; do not let
        # that valid tool state break toolbar presentation synchronization.
        if tool_id not in self._tool_action_ids:
            self._clear_tool_presentation()
            return

        self._set_active_tool_presentation(
            tool_id
        )

    # ========================================================
    # ACTION HANDLING
    # ========================================================

    def trigger_action(
        self,
        action_id: str,
    ) -> None:
        """Programmatically trigger a registered toolbar action."""

        action = self._actions.get(action_id)

        if action is None:
            raise KeyError(
                f"Unknown toolbar action: {action_id!r}"
            )

        action.trigger()

    def _on_action_triggered(
        self,
        action_id: str,
    ) -> None:
        """Route every toolbar action through the canonical UIActionRouter."""
        if action_id not in self._specs:
            return
        router = self._context.action_router if self._context is not None else None
        if not isinstance(router, UIActionRouter):
            raise RuntimeError("ToolbarPlugin requires the canonical UIActionRouter.")
        # QAction enabled state can lag a context transition. Recheck the
        # canonical router before dispatch so a stale click cannot raise from
        # a disabled edit action and then trigger a secondary sync exception.
        if not router.is_enabled(action_id):
            self._synchronize_tool_presentation()
            self.refresh_enabled_states()
            return
        try:
            router.dispatch(action_id)
        finally:
            # QAction checked state is presentation-only. Reconcile it from
            # authoritative Controller/ToolManager state even on failure.
            self._synchronize_tool_presentation()
            self.refresh_enabled_states()

    # ========================================================
    # PRESENTATION SYNCHRONIZATION
    # ========================================================

    def _set_active_tool_presentation(
        self,
        tool_id: str,
    ) -> None:
        """
        Synchronize toolbar presentation with authoritative selection.

        This method changes Qt presentation only.
        """

        action_id = self._tool_action_ids.get(tool_id)

        if action_id is None:
            self._clear_tool_presentation()
            return

        action = self._actions.get(action_id)

        if action is None:
            self._clear_tool_presentation()
            return

        for candidate in self._tool_group.actions():
            candidate.setChecked(
                candidate is action
            )

    def _clear_tool_presentation(self) -> None:
        """Clear all tool-selection presentation state."""

        if self._tool_group is None:
            return

        for action in self._tool_group.actions():
            action.setChecked(False)

    # ========================================================
    # ACTION PRESENTATION
    # ========================================================

    def action(
        self,
        action_id: str,
    ) -> Optional[QAction]:
        """Return a registered QAction."""

        return self._actions.get(action_id)

    def set_action_enabled(
        self,
        action_id: str,
        enabled: bool,
    ) -> None:
        """Change an action's presentation enabled state."""

        if not isinstance(enabled, bool):
            raise TypeError(
                "enabled must be bool."
            )

        action = self._actions.get(action_id)

        if action is None:
            raise KeyError(
                f"Unknown toolbar action: {action_id!r}"
            )

        action.setEnabled(enabled)

    def set_action_checked(
        self,
        action_id: str,
        checked: bool,
    ) -> None:
        """
        Change a non-tool action's presentation checked state.

        Tool actions must use the dedicated tool-selection path.
        """

        if not isinstance(checked, bool):
            raise TypeError(
                "checked must be bool."
            )

        spec = self._specs.get(action_id)

        if spec is None:
            raise KeyError(
                f"Unknown toolbar action: {action_id!r}"
            )

        if spec.tool_id is not None:
            raise ValueError(
                (
                    f"Tool action {action_id!r} "
                    "must be synchronized through select_tool()."
                )
            )

        self._actions[action_id].setChecked(checked)

    def bind_enabled_state_provider(self, provider: Any) -> None:
        """Bind one presentation capability provider for contextual actions."""
        if provider is not None and not callable(provider):
            raise TypeError("provider must be callable or None.")
        self._enabled_state_provider = provider
        self.refresh_enabled_states()

    def refresh_enabled_states(self) -> None:
        """Project application/workspace capability state into QAction enabled state."""
        provider = self._enabled_state_provider
        if provider is None and self._context is not None:
            router = self._context.action_router
            provider = getattr(router, "is_enabled", None)
        if provider is None:
            return
        for action_id, action in tuple(self._actions.items()):
            try:
                enabled = bool(provider(action_id))
            except (RuntimeError, TypeError, ValueError):
                enabled = False
            action.setEnabled(enabled)

    # ========================================================
    # CAPABILITIES
    # ========================================================

    def has_action(
        self,
        action_id: str,
    ) -> bool:
        """Return whether an action is registered."""

        return action_id in self._actions

    def has_tool(
        self,
        tool_id: str,
    ) -> bool:
        """Return whether a tool action is registered."""

        return tool_id in self._tool_action_ids

    def tool_action(
        self,
        tool_id: str,
    ) -> Optional[QAction]:
        """Return the QAction associated with a tool."""

        action_id = self._tool_action_ids.get(tool_id)

        if action_id is None:
            return None

        return self._actions.get(action_id)

    # ========================================================
    # CLEANUP
    # ========================================================

    def _remove_toolbar(self) -> None:
        """
        Remove the plugin-owned toolbar from MainWindow.

        MainWindow itself is never destroyed.
        """

        toolbar = self._toolbar

        if toolbar is None:
            return

        context = self._context

        if context is not None:
            main_window = context.main_window

            if isinstance(
                main_window,
                QMainWindow,
            ):
                main_window.removeToolBar(toolbar)

        for action in tuple(self._actions.values()):
            toolbar.removeAction(action)

        toolbar.deleteLater()

    def _rollback_initialization(self) -> None:
        """
        Roll back partially completed initialization.

        Only plugin-owned presentation state is removed.
        """

        self._remove_toolbar()

        self._actions.clear()
        self._specs.clear()
        self._tool_action_ids.clear()

        self._tool_group = None
        self._toolbar = None
        self._context = None
        self._initialized = False

    # ========================================================
    # VALIDATION
    # ========================================================

    def _require_initialized(self) -> None:
        """Require an active plugin lifecycle."""

        if not self._initialized:
            raise RuntimeError(
                "ToolbarPlugin has not been initialized."
            )

        if self._context is None:
            raise RuntimeError(
                "ToolbarPlugin is initialized without PluginContext."
            )

        if self._toolbar is None:
            raise RuntimeError(
                "ToolbarPlugin is initialized without a toolbar."
            )

    @staticmethod
    def _validate_tool_id(
        tool_id: str,
    ) -> None:
        """
        Validate a canonical GridForge toolbar tool identifier.

        The concrete tool set is intentionally frozen to exactly:

            select
            bus
            wire
        """

        if (
            not isinstance(tool_id, str)
            or not tool_id.strip()
        ):
            raise ValueError(
                "tool_id must be a non-empty string."
            )

        if tool_id not in {
            "select",
            "bus",
            "wire",
        }:
            raise ValueError(
                (
                    f"Unsupported GridForge tool: "
                    f"{tool_id!r}. "
                    "The toolbar tool set is limited to "
                    "select, bus, and wire."
                )
            )


# ============================================================
# DEFAULT TOOLBAR SPECIFICATIONS
# ============================================================


def default_tool_actions() -> tuple[ToolbarActionSpec, ...]:
    """Return a compact global command bar; discipline tools remain in ToolShelf."""
    return (
        ToolbarActionSpec(
            action_id="edit.undo",
            text="Undo",
            tooltip="Undo the last application command.",
        ),
        ToolbarActionSpec(
            action_id="edit.redo",
            text="Redo",
            tooltip="Redo the last application command.",
        ),
        ToolbarActionSpec(
            action_id="edit.delete_selection",
            text="Delete",
            tooltip="Delete the selected engineering object.",
            separator_before=True,
        ),
        ToolbarActionSpec(
            action_id="network.commit_draft",
            text="Commit",
            tooltip="Commit the active validated network draft.",
            separator_before=True,
        ),
        ToolbarActionSpec(
            action_id="view.equipment_browser",
            text="Equipment",
            tooltip="Open the Equipment tab in the SLD Explorer.",
            separator_before=True,
        ),
        ToolbarActionSpec(
            action_id="study.cases",
            text="Studies",
            tooltip="Open Study Cases.",
            separator_before=True,
        ),
    )



# ============================================================
# FACTORY
# ============================================================


def create_toolbar_plugin(
    parent: Optional[QObject] = None,
) -> ToolbarPlugin:
    """
    Create an uninitialized ToolbarPlugin.

    PluginContext is supplied during initialize().
    """

    return ToolbarPlugin(
        parent=parent
    )


# ============================================================
# PUBLIC API
# ============================================================


__all__ = [
    "ToolbarActionSpec",
    "ToolbarPlugin",
    "default_tool_actions",
    "create_toolbar_plugin",
]
