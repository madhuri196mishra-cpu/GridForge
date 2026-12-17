# ============================================================
# File: ui/workspace/workspace_manager.py
# GridForge V2 — Workspace Manager
# Author: Subhendu Mishra
# ============================================================

"""Toolkit-independent authoritative owner of logical Workspace lifecycle."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING, Mapping

from .workspace_definition import WorkspaceDefinition
from .workspace_layout import WorkspaceLayout
from .workspace_state import WorkspaceState

if TYPE_CHECKING:
    from .workspace_preference_store import WorkspacePreferences


class WorkspaceManager:
    """Manage named logical workspaces and their canonical Area state."""

    def __init__(self, definitions: Mapping[str, WorkspaceDefinition] | None = None, *, default_workspace_id: str | None = None) -> None:
        self._definitions: dict[str, WorkspaceDefinition] = {}
        self._active_workspace_id: str | None = None
        self._state: WorkspaceState | None = None
        self._default_workspace_id = default_workspace_id
        if default_workspace_id is not None:
            self._validate_workspace_id(default_workspace_id)
        if definitions is not None:
            if not isinstance(definitions, Mapping):
                raise TypeError("definitions must be a mapping.")
            for workspace_id, definition in definitions.items():
                if not isinstance(workspace_id, str) or not isinstance(definition, WorkspaceDefinition):
                    raise TypeError("definitions must map string IDs to WorkspaceDefinition objects.")
                if workspace_id != definition.workspace_id:
                    raise ValueError("definition mapping key must match definition.workspace_id.")
                self.register(definition)
        if self._default_workspace_id is not None and self._default_workspace_id not in self._definitions:
            raise KeyError(f"Default workspace is not registered: {self._default_workspace_id!r}")

    @property
    def active_workspace_id(self) -> str | None:
        return self._active_workspace_id

    @property
    def default_workspace_id(self) -> str | None:
        return self._default_workspace_id

    @property
    def state(self) -> WorkspaceState | None:
        return self._state

    @property
    def definitions(self) -> Mapping[str, WorkspaceDefinition]:
        return dict(self._definitions)

    def register(self, definition: WorkspaceDefinition) -> None:
        if not isinstance(definition, WorkspaceDefinition):
            raise TypeError("definition must be WorkspaceDefinition.")
        if definition.workspace_id in self._definitions:
            raise ValueError(f"Workspace already registered: {definition.workspace_id!r}")
        self._definitions[definition.workspace_id] = definition

    def unregister(self, workspace_id: str) -> WorkspaceDefinition | None:
        self._validate_workspace_id(workspace_id)
        if workspace_id in {self._active_workspace_id, self._default_workspace_id}:
            raise RuntimeError("Cannot unregister the active/default workspace.")
        return self._definitions.pop(workspace_id, None)

    def get(self, workspace_id: str) -> WorkspaceDefinition | None:
        self._validate_workspace_id(workspace_id)
        return self._definitions.get(workspace_id)

    def contains(self, workspace_id: str) -> bool:
        self._validate_workspace_id(workspace_id)
        return workspace_id in self._definitions

    def prepare_activate(
        self,
        workspace_id: str,
        *,
        preferences: WorkspacePreferences | None = None,
    ) -> WorkspaceState:
        self._validate_workspace_id(workspace_id)
        definition = self._definitions.get(workspace_id)
        if definition is None:
            raise KeyError(f"Unknown workspace: {workspace_id!r}")
        areas = self._apply_visibility_preferences(
            definition.areas,
            workspace_id=workspace_id,
            preferences=preferences,
        )
        return WorkspaceState(
            workspace_id=definition.workspace_id,
            layout=WorkspaceLayout.from_areas(areas),
        )

    def prepare_activate_default(
        self,
        *,
        preferences: WorkspacePreferences | None = None,
    ) -> WorkspaceState:
        if self._default_workspace_id is None:
            raise RuntimeError("No default workspace is configured.")
        return self.prepare_activate(self._default_workspace_id, preferences=preferences)

    def prepare_layout(
        self,
        layout: WorkspaceLayout,
        *,
        preferences: WorkspacePreferences | None = None,
    ) -> WorkspaceState:
        if not isinstance(layout, WorkspaceLayout):
            raise TypeError("layout must be a WorkspaceLayout.")
        if self._active_workspace_id is None:
            raise RuntimeError("No workspace is currently active.")
        areas = self._apply_visibility_preferences(
            layout.areas,
            workspace_id=self._active_workspace_id,
            preferences=preferences,
        )
        return WorkspaceState(
            workspace_id=self._active_workspace_id,
            layout=WorkspaceLayout.from_areas(areas),
        )

    @staticmethod
    def _apply_visibility_preferences(
        areas: tuple,
        *,
        workspace_id: str,
        preferences: WorkspacePreferences | None,
    ) -> tuple:
        if preferences is None:
            return areas
        preference_workspace = getattr(preferences, "workspace_id", None)
        visibility = getattr(preferences, "region_visibility", None)
        if preference_workspace != workspace_id or not isinstance(visibility, Mapping):
            raise TypeError("preferences must be a validated record for the requested workspace.")
        supported = {
            region.region_id
            for area in areas
            for region in area.editor.regions
        }
        unknown = set(visibility) - supported
        if unknown:
            raise ValueError(f"Preferences reference unknown workspace regions: {sorted(unknown)!r}")
        if any(not isinstance(key, str) or not isinstance(value, bool) for key, value in visibility.items()):
            raise TypeError("Region visibility preferences must map region IDs to bool values.")
        return tuple(
            replace(
                area,
                editor=replace(
                    area.editor,
                    regions=tuple(
                        replace(region, visible=visibility.get(region.region_id, region.visible))
                        for region in area.editor.regions
                    ),
                ),
            )
            for area in areas
        )

    def prepare_reset_active(self) -> WorkspaceState:
        if self._active_workspace_id is None:
            raise RuntimeError("No workspace is currently active.")
        return self.prepare_activate(self._active_workspace_id)

    def commit(self, state: WorkspaceState) -> WorkspaceState:
        if not isinstance(state, WorkspaceState):
            raise TypeError("state must be a WorkspaceState.")
        if state.workspace_id not in self._definitions:
            raise KeyError(f"Cannot commit unknown workspace: {state.workspace_id!r}")
        # A prepared state may intentionally replace the currently active
        # workspace. Realization is the external presentation transaction;
        # commit() publishes the already-realized candidate as authoritative.
        self._active_workspace_id = state.workspace_id
        self._state = state
        return state

    def clear_active(self) -> None:
        self._active_workspace_id = None
        self._state = None

    def activate(self, workspace_id: str) -> WorkspaceState:
        return self.commit(self.prepare_activate(workspace_id))

    def activate_default(self) -> WorkspaceState:
        return self.commit(self.prepare_activate_default())

    def set_layout(self, layout: WorkspaceLayout) -> WorkspaceState:
        return self.commit(self.prepare_layout(layout))

    def reset_active(self) -> WorkspaceState:
        return self.commit(self.prepare_reset_active())

    @staticmethod
    def _validate_workspace_id(workspace_id: str) -> None:
        if not isinstance(workspace_id, str):
            raise TypeError("workspace_id must be a string.")
        if not workspace_id.strip():
            raise ValueError("workspace_id must not be empty.")


__all__ = ["WorkspaceManager"]
