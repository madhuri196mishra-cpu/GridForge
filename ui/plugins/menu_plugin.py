# ============================================================
# File: ui/plugins/menu_plugin.py
# GridForge V2 — Application Menu Composition
# Author: Subhendu Mishra
# ============================================================
"""Canonical, hierarchical application menu composition boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, TypeAlias

from ui.core.qt import QAction, QMainWindow, QMenu, QMenuBar, QObject, Qt
from ui.core.action_router import UIActionRouter
from ui.plugins.plugin_context import PluginContext


@dataclass(frozen=True, slots=True)
class MenuActionSpec:
    """One leaf menu entry routed through the canonical action router."""

    action_id: str
    text: str
    shortcut: str | None = None
    separator_before: bool = False


@dataclass(frozen=True, slots=True)
class MenuSubmenuSpec:
    """A named submenu containing further menu entries."""

    menu_id: str
    title: str
    items: tuple["MenuItemSpec", ...]
    separator_before: bool = False


MenuItemSpec: TypeAlias = MenuActionSpec | MenuSubmenuSpec


@dataclass(frozen=True, slots=True)
class MenuSpec:
    menu_id: str
    title: str
    actions: tuple[MenuItemSpec, ...]


class MenuPlugin(QObject):
    """Compose hierarchical menus; route every leaf through UIActionRouter."""

    plugin_id = "menu"
    plugin_name = "Menu"
    plugin_version = "1.1"
    plugin_description = "Canonical hierarchical GridForge application menu composition."
    plugin_dependencies: tuple[str, ...] = ()
    plugin_optional = False

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._context: PluginContext | None = None
        self._menu_bar: QMenuBar | None = None
        self._menus: dict[str, QMenu] = {}
        self._actions: dict[str, QAction] = {}
        self._shortcut_owners: dict[tuple[str, str], str] = {}
        self._owned_top_level_menus: list[QMenu] = []
        self._initialized = False

    @property
    def menu_bar(self) -> QMenuBar | None:
        return self._menu_bar

    @property
    def initialized(self) -> bool:
        return self._initialized

    def initialize(self, context: PluginContext) -> QMenuBar:
        if not isinstance(context, PluginContext):
            raise TypeError("MenuPlugin requires PluginContext.")
        if self._initialized:
            if self._context is not context:
                raise RuntimeError("MenuPlugin is already initialized with a different PluginContext.")
            return self._require_menu_bar()

        main_window = context.main_window
        router = context.action_router
        if not isinstance(main_window, QMainWindow):
            raise TypeError("PluginContext.main_window must be QMainWindow for MenuPlugin.")
        if not isinstance(router, UIActionRouter):
            raise TypeError("MenuPlugin requires PluginContext.action_router.")

        # MainWindow owns the menu bar and its Modes menu. The plugin adds and
        # removes only its own top-level menus.
        menu_bar = main_window.menuBar()
        menu_bar.setObjectName("GridForgeMenuBar")
        menu_bar.setAccessibleName("GridForge application menu")
        menu_bar.setAccessibleDescription("Native workbench menus: File, Edit, View, Project, Default, Rev Control, Library, Warehouse, Rules, Real-Time, Data-X, Tools, Window and Help.")
        self._context = context
        self._menu_bar = menu_bar
        try:
            for spec in default_menus():
                menu = menu_bar.addMenu(spec.title)
                menu.setObjectName(f"menu.{spec.menu_id}")
                menu.setAccessibleName(spec.title)
                menu.setAccessibleDescription(f"{spec.title} commands")
                self._menus[spec.menu_id] = menu
                self._owned_top_level_menus.append(menu)
                menu.aboutToShow.connect(self.refresh_enabled_states)
                self._populate_menu(menu, spec.actions, router)
            # Keep the MainWindow-owned Modes menu inside Window so the
            # requested native top-level menu sequence remains exact.
            modes_action = next((
                action for action in menu_bar.actions()
                if action.menu() is not None
                and action.menu().objectName() == "GridForgeModesMenu"
            ), None)
            window_menu = self._menus.get("window")
            if modes_action is not None and window_menu is not None:
                menu_bar.removeAction(modes_action)
                window_menu.addAction(modes_action)
            self._initialized = True
            return menu_bar
        except Exception:
            self.shutdown()
            raise

    def _populate_menu(
        self,
        menu: QMenu,
        items: tuple[MenuItemSpec, ...],
        router: UIActionRouter,
    ) -> None:
        for item in items:
            if item.separator_before:
                menu.addSeparator()
            if isinstance(item, MenuSubmenuSpec):
                if not item.menu_id.strip() or not item.title.strip():
                    raise ValueError("Submenu IDs and titles must be non-empty.")
                if item.menu_id in self._menus:
                    raise ValueError(f"Duplicate menu ID: {item.menu_id!r}")
                submenu = menu.addMenu(item.title)
                submenu.setObjectName(f"menu.{item.menu_id}")
                submenu.setAccessibleName(item.title)
                submenu.setAccessibleDescription(f"{item.title} commands")
                self._menus[item.menu_id] = submenu
                submenu.aboutToShow.connect(self.refresh_enabled_states)
                self._populate_menu(submenu, item.items, router)
                continue

            if not isinstance(item, MenuActionSpec):
                raise TypeError("Menu entries must be MenuActionSpec or MenuSubmenuSpec.")
            if not item.action_id:
                action = QAction(item.text, self)
                action.setEnabled(False)
                action.setToolTip(item.shortcut or "This command is unavailable until its domain provider is registered.")
                action.setStatusTip(action.toolTip())
                menu.addAction(action)
                continue
            if item.action_id in self._actions:
                raise ValueError(f"Duplicate menu action ID: {item.action_id!r}")
            router.require(item.action_id)
            definition = router.definition(item.action_id)
            action = QAction(item.text, self)
            action.setObjectName(item.action_id)
            action.setToolTip(definition.description)
            action.setStatusTip(definition.description)
            action.setCheckable(definition.checkable)
            action.setEnabled(router.is_enabled(item.action_id))
            if definition.checkable:
                action.setChecked(router.is_checked(item.action_id))
            shortcut = item.shortcut or definition.shortcut
            if shortcut:
                editor_type = definition.metadata.get("editor_type")
                shortcut_context = (
                    "sld-widget"
                    if definition.scope == "sld" or editor_type == "sld"
                    else "window"
                )
                shortcut_identity = self._normalize_shortcut(shortcut)
                shortcut_key = (shortcut_context, shortcut_identity)
                previous_owner = self._shortcut_owners.get(shortcut_key)
                if previous_owner is not None and previous_owner != item.action_id:
                    raise ValueError(
                        f"Shortcut conflict for {shortcut!r} in {shortcut_context}: "
                        f"{previous_owner!r} and {item.action_id!r}."
                    )
                self._shortcut_owners[shortcut_key] = item.action_id
                action.setShortcut(shortcut)
                # SLD shortcuts are installed on the focused SLD canvas. Keep
                # their menu QAction in the SLD widget context rather than
                # competing with application-window shortcuts.
                if shortcut_context == "sld-widget":
                    action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
            action.triggered.connect(
                lambda _checked=False, action_id=item.action_id: self._dispatch_action(action_id)
            )
            menu.addAction(action)
            self._actions[item.action_id] = action

    @staticmethod
    def _normalize_shortcut(shortcut: str) -> str:
        """Normalize modifier order and case for deterministic collision checks."""
        aliases = {"control": "ctrl", "cmd": "meta"}
        parts = [
            aliases.get(part.strip().casefold(), part.strip().casefold())
            for part in shortcut.split("+")
            if part.strip()
        ]
        if not parts:
            raise ValueError("Menu shortcuts must contain a key.")
        modifier_order = ("ctrl", "alt", "shift", "meta")
        supplied = set(parts[:-1])
        normalized_modifiers = [name for name in modifier_order if name in supplied]
        return "+".join((*normalized_modifiers, parts[-1]))

    def shutdown(self) -> None:
        # Remove only menus created by this plugin. Preserve MainWindow's
        # menu bar and its Application-owned Modes menu across teardown/retry.
        if self._menu_bar is not None:
            for menu in tuple(self._owned_top_level_menus):
                self._menu_bar.removeAction(menu.menuAction())
                menu.deleteLater()
        self._owned_top_level_menus.clear()
        self._actions.clear()
        self._menus.clear()
        self._shortcut_owners.clear()
        self._menu_bar = None
        self._context = None
        self._initialized = False

    def refresh_enabled_states(self) -> None:
        if self._context is None:
            return
        router = self._context.action_router
        for action_id, action in tuple(self._actions.items()):
            definition = router.definition(action_id)
            action.setEnabled(router.is_enabled(action_id))
            action.setCheckable(definition.checkable)
            if definition.checkable:
                action.blockSignals(True)
                action.setChecked(router.is_checked(action_id))
                action.blockSignals(False)

    def _dispatch_action(self, action_id: str) -> None:
        """Recheck canonical availability and refresh presentation around dispatch."""
        if self._context is None:
            return
        router = self._context.action_router
        if not router.is_enabled(action_id):
            self.refresh_enabled_states()
            return
        try:
            router.dispatch(action_id)
        finally:
            self.refresh_enabled_states()

    def action(self, action_id: str) -> QAction | None:
        return self._actions.get(action_id)

    def menu(self, menu_id: str) -> QMenu | None:
        """Return a top-level menu or nested submenu by its stable ID."""
        return self._menus.get(menu_id)

    def _require_menu_bar(self) -> QMenuBar:
        if self._menu_bar is None:
            raise RuntimeError("MenuPlugin is initialized without a menu bar.")
        return self._menu_bar


def default_menus() -> tuple[MenuSpec, ...]:
    """Return the native engineering menu sequence using canonical action IDs."""
    def a(
        action_id: str,
        text: str,
        shortcut: str | None = None,
        separator_before: bool = False,
    ) -> MenuActionSpec:
        return MenuActionSpec(action_id, text, shortcut, separator_before)

    def unavailable(text: str, reason: str) -> MenuActionSpec:
        # Empty IDs are rendered as disabled explanatory entries by _populate_menu.
        return MenuActionSpec("", text, reason)

    def sub(
        menu_id: str,
        title: str,
        *items: MenuItemSpec,
        separator_before: bool = False,
    ) -> MenuSubmenuSpec:
        return MenuSubmenuSpec(menu_id, title, tuple(items), separator_before)

    return (
        MenuSpec("file", "File", (
            a("project.new", "New Project", "Ctrl+N"),
            a("project.open", "Open Project…", "Ctrl+O"),
            a("project.save", "Save Project", "Ctrl+S"),
            a("project.save_as", "Save Project As…", "Ctrl+Shift+S"),
            a("project.close", "Close Project", "Ctrl+W", True),
            a("application.exit", "Exit", "Alt+F4", True),
        )),
        MenuSpec("edit", "Edit", (
            a("edit.undo", "Undo", "Ctrl+Z"),
            a("edit.redo", "Redo", "Ctrl+Y"),
            a("edit.undo_project", "Undo Project Change", separator_before=True),
            a("edit.redo_project", "Redo Project Change"),
            a("edit.cut", "Cut", "Ctrl+X", True),
            a("edit.copy", "Copy", "Ctrl+C"),
            a("edit.paste", "Paste", "Ctrl+V"),
            a("edit.delete_selection", "Delete Selection", "Delete"),
            a("edit.select_all", "Select All", "Ctrl+A", True),
            a("edit.rotate", "Rotate 90° Clockwise", "R", True),
            a("edit.rotate_ccw", "Rotate 90° Counter-clockwise", "Shift+R"),
            a("edit.mirror_horizontal", "Mirror Horizontally"),
            a("edit.mirror_vertical", "Mirror Vertically"),
        )),
        MenuSpec("view", "View", (
            sub("view.panels", "Panels",
                a("view.toggle_explorer", "Project Explorer"),
                a("view.toggle_tool_shelf", "Tool Shelf"),
                a("view.toggle_elements", "Elements"),
                a("view.layers", "SLD Layers"),
                a("view.equipment_browser", "Equipment Browser"),
                a("view.toggle_inspector", "Inspector"),
                a("view.toggle_tool_settings", "Tool Settings"),
                a("view.toggle_messages", "Messages & Diagnostics"),
            ),
            sub("view.navigation", "Canvas Navigation",
                a("fit_view", "Fit View", "F"),
                a("zoom_in", "Zoom In", "Ctrl+="),
                a("zoom_out", "Zoom Out", "Ctrl+-"),
                a("pan", "Pan"),
            ),
            sub("view.network", "Network Views",
                a("view.topology", "Network Topology"),
                a("view.map", "Geographic / Layout Map"),
            ),
            a("view.maximize_editor", "Maximize / Restore Editor", "Ctrl+Space", True),
        )),
        MenuSpec("project", "Project", (
            sub("project.lifecycle", "Project Lifecycle",
                a("project.clone", "Clone Project…"),
                a("project.fork", "Fork Project…"),
            ),
            sub("project.network", "Network",
                a("network.commit_draft", "Commit Network Draft", "Ctrl+Shift+Enter"),
            ),
            sub("project.workspaces", "Engineering Workspaces",
                a("view.sld_workspace", "Single Line Diagram"),
                a("view.control_workspace", "Control"),
                a("view.protection_workspace", "Protection"),
                a("view.study_workspace", "Studies"),
            ),
        )),
        MenuSpec("default", "Default", (
            sub("default.project", "Project Defaults",
                unavailable("Project template defaults — provider unavailable", "Default settings provider is not registered."),
                unavailable("Project naming and numbering — provider unavailable", "Default settings provider is not registered."),
            ),
            sub("default.drawing", "Drawing Defaults",
                unavailable("Sheet and page defaults — provider unavailable", "Drawing defaults provider is not registered."),
                unavailable("Symbol and annotation defaults — provider unavailable", "Drawing defaults provider is not registered."),
            ),
            sub("default.electrical", "Electrical Defaults",
                unavailable("Engineering units and frequency — provider unavailable", "Electrical defaults provider is not registered."),
                unavailable("Voltage and system conventions — provider unavailable", "Electrical defaults provider is not registered."),
            ),
        )),
        MenuSpec("rev_control", "Rev Control", (
            a("project.merge_preview", "Compare / Merge Revisions…"),
            unavailable("Revision history and tagging — provider unavailable", "Revision history provider is not registered."),
            unavailable("Release / approval workflow — provider unavailable", "Revision approval provider is not registered."),
        )),
        MenuSpec("library", "Library", (
            a("view.libraries_workspace", "Engineering Libraries"),
            unavailable("Library package import / management — provider unavailable", "Library package provider is not registered."),
            unavailable("Equipment catalogue management — provider unavailable", "Library catalogue management provider is not registered."),
        )),
        MenuSpec("warehouse", "Warehouse", (
            unavailable("Warehouse inventory — provider unavailable", "Warehouse domain provider is not registered."),
            unavailable("Material requisitions — provider unavailable", "Warehouse domain provider is not registered."),
            unavailable("Stock and issue transactions — provider unavailable", "Warehouse domain provider is not registered."),
        )),
        MenuSpec("rules", "Rules", (
            unavailable("Rule catalogue — provider unavailable", "Rules provider is not registered."),
            unavailable("Validation profiles — provider unavailable", "Rules provider is not registered."),
            unavailable("Compliance checks — provider unavailable", "Rules provider is not registered."),
        )),
        MenuSpec("real_time", "Real-Time", (
            unavailable("Live monitoring — provider unavailable", "Real-Time provider is not registered."),
            unavailable("Live measurements — provider unavailable", "Real-Time provider is not registered."),
            unavailable("Alarm and event console — provider unavailable", "Real-Time provider is not registered."),
        )),
        MenuSpec("data_x", "Data-X", (
            unavailable("Import data — provider unavailable", "Data-X provider is not registered."),
            unavailable("Export data — provider unavailable", "Data-X provider is not registered."),
            unavailable("Data mapping and exchange profiles — provider unavailable", "Data-X provider is not registered."),
        )),
        MenuSpec("tools", "Tools", (
            a("help.command_palette", "Command Palette", "Ctrl+K"),
            unavailable("Engineering utilities — provider unavailable", "Engineering utility provider is not registered."),
            unavailable("Preferences and diagnostics — provider unavailable", "Engineering utility provider is not registered."),
        )),
        MenuSpec("window", "Window", (
            sub("window.panels", "Workspace Panels",
                unavailable("Project Explorer visibility is managed from View → Panels", "Use the canonical View panel command."),
                unavailable("Inspector visibility is managed from View → Panels", "Use the canonical View panel command."),
                unavailable("Messages visibility is managed from View → Panels", "Use the canonical View panel command."),
            ),
            unavailable("Arrange Windows — provider unavailable", "Window arrangement provider is not registered."),
            a("window.reset_workspace_layout", "Reset Workspace Layout"),
        )),
        MenuSpec("help", "Help", (
            a("help.getting_started", "Getting Started"),
            a("help.recovery_artifacts", "Recovery Artifact Evidence…", separator_before=True),
            a("help.about", "About GridForge"),
        )),
    )

def create_menu_plugin(parent: Optional[QObject] = None) -> MenuPlugin:
    return MenuPlugin(parent=parent)


__all__ = [
    "MenuActionSpec",
    "MenuItemSpec",
    "MenuPlugin",
    "MenuSpec",
    "MenuSubmenuSpec",
    "create_menu_plugin",
    "default_menus",
]
