# ============================================================
# File: ui/workspace/workspace_realizer.py
# GridForge V2 — Area/Editor/Region Realizer
# Author: Subhendu Mishra
# ============================================================

"""Canonical Workspace → Area → Editor → Region Qt realization boundary.

Dock/panel bindings remain only as an explicit compatibility surface for
legacy utility panels. They are never read from WorkspaceDefinition or
WorkspaceLayout and therefore cannot define workspace policy.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping

from ui.core.qt import QDockWidget, Qt

from .workspace_layout import WorkspaceLayout
from .engineering_context import EditorContext, EngineeringContext
from .workspace_preference_store import WorkspacePreferences


class WorkspaceRealizationError(RuntimeError):
    """Raised when a canonical workspace cannot be realized."""


class WorkspacePreferenceRealizationError(WorkspaceRealizationError):
    """Raised when stored presentation preferences are incompatible with an editor."""


@dataclass(frozen=True, slots=True)
class DockBinding:
    """Legacy panel/dock binding isolated from canonical workspace state."""

    panel_id: str
    dock_widget: QDockWidget


class WorkspaceRealizer:
    """Realize canonical Areas and their Editors through the editor host."""

    def __init__(self, *, main_window=None, editor_host: Any | None = None, context_factory: Callable[[str, Any, Any, str], EditorContext] | None = None) -> None:
        if editor_host is None:
            raise ValueError("WorkspaceRealizer requires an EngineeringEditorHost.")
        self._main_window = main_window
        self._editor_host = editor_host
        self._bindings: dict[str, DockBinding] = {}
        self._realized_layout: WorkspaceLayout | None = None
        self._focused_area_id: str | None = None
        self._context_factory = context_factory
        self._realized_workspace_id: str | None = None
        self._realized_preferences: WorkspacePreferences | None = None

    @property
    def editor_host(self) -> Any:
        return self._editor_host

    @property
    def main_window(self):
        return self._main_window

    @property
    def bindings(self) -> Mapping[str, DockBinding]:
        """Return compatibility bindings; canonical workspace state never uses them."""
        return dict(self._bindings)

    @property
    def realized_layout(self) -> WorkspaceLayout | None:
        return self._realized_layout

    @property
    def realized_workspace_id(self) -> str | None:
        """Workspace identity of the currently realized layout."""
        return self._realized_workspace_id

    @property
    def focused_area_id(self) -> str | None:
        return self._focused_area_id

    # ------------------------------------------------------------------
    # Explicit legacy compatibility API
    # ------------------------------------------------------------------

    def register_dock(self, *, panel_id: str, dock_widget: QDockWidget, replace: bool = False) -> None:
        if not isinstance(panel_id, str) or not panel_id.strip():
            raise ValueError("panel_id must be a non-empty string.")
        if not isinstance(dock_widget, QDockWidget):
            raise TypeError("dock_widget must be a QDockWidget.")
        if panel_id in self._bindings and not replace:
            raise ValueError(f"Dock already registered for panel: {panel_id!r}")
        self._bindings[panel_id] = DockBinding(panel_id, dock_widget)

    def unregister_dock(self, panel_id: str) -> DockBinding | None:
        return self._bindings.pop(panel_id, None)

    def get_dock(self, panel_id: str) -> QDockWidget | None:
        binding = self._bindings.get(panel_id)
        return binding.dock_widget if binding is not None else None

    def detach_all_docks(self) -> tuple[DockBinding, ...]:
        detached = tuple(self._bindings.values())
        self._bindings.clear()
        return detached

    # ------------------------------------------------------------------
    # Canonical realization
    # ------------------------------------------------------------------

    def realize(
        self,
        layout: WorkspaceLayout,
        *,
        workspace_id: str | None = None,
        preferences: WorkspacePreferences | None = None,
        reset_preferences: bool = False,
    ) -> None:
        if not isinstance(layout, WorkspaceLayout):
            raise TypeError("layout must be a WorkspaceLayout.")
        if not layout.areas:
            raise WorkspaceRealizationError("Workspace layout contains no Areas.")
        if workspace_id is None or not isinstance(workspace_id, str) or not workspace_id.strip():
            raise WorkspaceRealizationError("Workspace realization requires a non-empty workspace_id.")

        if preferences is not None:
            if not isinstance(preferences, WorkspacePreferences):
                raise TypeError("preferences must be WorkspacePreferences or None.")
            if preferences.workspace_id != workspace_id:
                raise ValueError("Workspace preferences do not match the realization target.")

        previous = self._realized_layout
        previous_workspace_id = self._realized_workspace_id
        previous_focused_area_id = self._focused_area_id
        previous_preferences = self.capture_preferences(previous_workspace_id) if previous_workspace_id else self._realized_preferences
        try:
            self._realize_areas(layout, workspace_id=workspace_id, preferences=preferences, reset_preferences=reset_preferences)
        except BaseException:
            if previous is not None and previous_workspace_id is not None:
                try:
                    self._realize_areas(previous, workspace_id=previous_workspace_id, preferences=previous_preferences)
                except BaseException as restore_exc:
                    self._realized_layout = previous
                    self._realized_workspace_id = previous_workspace_id
                    self._focused_area_id = previous_focused_area_id
                    raise WorkspaceRealizationError(
                        "Workspace realization failed and previous editor state could not be restored."
                    ) from restore_exc
            else:
                deactivate = getattr(self._editor_host, "deactivate", None)
                if callable(deactivate):
                    deactivate()
                self._realized_layout = None
                self._realized_workspace_id = None
                self._focused_area_id = None
                self._realized_preferences = None
            raise

        self._realized_layout = layout
        self._realized_workspace_id = workspace_id
        self._realized_preferences = preferences

    def _realize_areas(
        self,
        layout: WorkspaceLayout,
        *,
        workspace_id: str | None = None,
        preferences: WorkspacePreferences | None = None,
        reset_preferences: bool = False,
    ) -> None:
        main_areas = [
            area for area in layout.areas
            if area.visible and area.metadata.get("role") == "main"
        ]
        if not main_areas:
            raise WorkspaceRealizationError("Workspace must declare a visible main Area.")

        for area in sorted(layout.areas, key=lambda item: item.order):
            if not area.visible:
                continue
            editor = area.editor
            editor_id = editor.editor_id
            if area.metadata.get("role") == "main":
                region_id = next((region.region_id for region in editor.regions if region.visible and region.region_id == "canvas"), None)
                if region_id is None:
                    region_id = next((region.region_id for region in editor.regions if region.visible), None)
                if region_id is None:
                    raise WorkspaceRealizationError(f"Editor {editor_id!r} has no visible Region.")
                widget_getter = getattr(self._editor_host, "editor_widget", None)
                widget = widget_getter(editor_id) if callable(widget_getter) else None
                if reset_preferences:
                    reset_editor_preferences = getattr(widget, "reset_workspace_preferences", None)
                    if callable(reset_editor_preferences):
                        reset_editor_preferences()
                activate = getattr(self._editor_host, "activate", None)
                if not callable(activate):
                    raise WorkspaceRealizationError("Editor host does not expose activate().")
                context = (
                    self._context_factory(workspace_id or "", area, editor, region_id)
                    if self._context_factory is not None
                    else EditorContext(workspace=workspace_id, area=area, editor=editor, region=next(region for region in editor.regions if region.region_id == region_id), engineering=EngineeringContext(discipline=editor.editor_type))
                )
                activate(editor_id, area=area, region_id=region_id, context=context)
                if preferences is not None:
                    widget_getter = getattr(self._editor_host, "editor_widget", None)
                    widget = widget_getter(editor_id) if callable(widget_getter) else None
                    apply_preferences = getattr(widget, "apply_workspace_preferences", None)
                    has_splitter_preferences = bool(preferences.splitter_sizes or preferences.splitter_proportions)
                    if callable(apply_preferences):
                        try:
                            apply_preferences(preferences)
                        except (KeyError, TypeError, ValueError, OverflowError) as exc:
                            raise WorkspacePreferenceRealizationError(
                                f"Stored preferences are incompatible with editor {editor_id!r}."
                            ) from exc
                    elif has_splitter_preferences:
                        raise WorkspacePreferenceRealizationError(
                            f"Editor {editor_id!r} does not support persisted splitter preferences."
                        )
                self._focused_area_id = area.area_id

    def focus_area(self, area_id: str) -> None:
        if self._realized_layout is None:
            raise RuntimeError("No workspace is realized.")
        area = self._realized_layout.get_area(area_id)
        if area is None:
            raise KeyError(f"Unknown Area: {area_id!r}")
        if not area.visible:
            raise RuntimeError(f"Area {area_id!r} is not visible.")
        activate = getattr(self._editor_host, "activate", None)
        if not callable(activate):
            raise WorkspaceRealizationError("Editor host does not expose activate().")
        region_id = next((region.region_id for region in area.editor.regions if region.visible and region.region_id == "canvas"), None)
        if region_id is None:
            raise WorkspaceRealizationError(f"Editor {area.editor.editor_id!r} has no visible Region.")
        context = (
            self._context_factory(self._realized_workspace_id or "", area, area.editor, region_id)
            if self._context_factory is not None
            else EditorContext(workspace=self._realized_workspace_id, area=area, editor=area.editor, region=next(region for region in area.editor.regions if region.region_id == region_id), engineering=EngineeringContext(discipline=area.editor.editor_type))
        )
        activate(area.editor.editor_id, area=area, region_id=region_id, context=context)
        self._focused_area_id = area.area_id

    def focus_region(self, area_id: str, region_id: str) -> None:
        if self._realized_layout is None:
            raise RuntimeError("No workspace is realized.")
        area = self._realized_layout.get_area(area_id)
        if area is None:
            raise KeyError(f"Unknown Area: {area_id!r}")
        region = next((item for item in area.editor.regions if item.region_id == region_id and item.visible), None)
        if region is None:
            raise KeyError(f"Unknown visible Region {region_id!r} in Area {area_id!r}")
        activate = getattr(self._editor_host, "activate", None)
        if not callable(activate):
            raise WorkspaceRealizationError("Editor host does not expose activate().")
        context = (
            self._context_factory(self._realized_workspace_id or "", area, area.editor, region_id)
            if self._context_factory is not None
            else EditorContext(workspace=self._realized_workspace_id, area=area, editor=area.editor, region=region, engineering=EngineeringContext(discipline=area.editor.editor_type))
        )
        activate(area.editor.editor_id, area=area, region_id=region_id, context=context)
        self._focused_area_id = area.area_id

    def maximize_area(self, area_id: str) -> None:
        self.focus_area(area_id)
        maximize = getattr(self._editor_host, "set_area_maximized", None)
        if callable(maximize):
            maximize(area_id, True)

    def restore_area(self) -> None:
        restore = getattr(self._editor_host, "set_area_maximized", None)
        if callable(restore):
            restore(self._focused_area_id, False)

    def clear_realization(self) -> None:
        deactivate = getattr(self._editor_host, "deactivate", None)
        if callable(deactivate):
            deactivate()
        self._realized_layout = None
        self._realized_workspace_id = None
        self._focused_area_id = None
        self._realized_preferences = None

    def capture_preferences(self, workspace_id: str | None = None) -> WorkspacePreferences | None:
        """Capture presentation preferences from the currently active editor, if supported."""
        target_workspace = workspace_id or self._realized_workspace_id
        editor_id = getattr(self._editor_host, "active_editor_id", None)
        if not target_workspace or not editor_id:
            return None
        widget_getter = getattr(self._editor_host, "editor_widget", None)
        widget = widget_getter(editor_id) if callable(widget_getter) else None
        capture = getattr(widget, "capture_workspace_preferences", None)
        if not callable(capture):
            return None
        values = capture()
        if not isinstance(values, Mapping):
            raise WorkspaceRealizationError("Editor preference capture must return a mapping.")
        try:
            return WorkspacePreferences(
                workspace_id=target_workspace,
                region_visibility=values.get("region_visibility", {}),
                splitter_sizes=values.get("splitter_sizes", {}),
                splitter_proportions=values.get("splitter_proportions", {}),
            )
        except (TypeError, ValueError) as exc:
            raise WorkspaceRealizationError("Active editor returned invalid workspace preferences.") from exc


__all__ = ["DockBinding", "WorkspaceRealizationError", "WorkspacePreferenceRealizationError", "WorkspaceRealizer"]
