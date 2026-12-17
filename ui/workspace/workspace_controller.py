# ============================================================
# File: ui/workspace/workspace_controller.py
# GridForge V2 — Presentation Workspace Controller
# Author: Subhendu Mishra
# ============================================================

"""Presentation-level orchestration for Workspace realization.

The controller coordinates WorkspaceManager, WorkspacePreferenceStore and
WorkspaceRealizer. Preferences remain UI presentation state and are committed
only through the existing realization lifecycle.
"""

from __future__ import annotations

from .workspace_layout import WorkspaceLayout
from .workspace_manager import WorkspaceManager
from .workspace_preference_store import WorkspacePreferenceStore
from .workspace_realizer import WorkspaceRealizer
from .workspace_state import WorkspaceState


class WorkspaceController:
    """Coordinate logical Workspace state with UI realization and preferences."""

    def __init__(
        self,
        *,
        manager: WorkspaceManager,
        realizer: WorkspaceRealizer,
        preference_store: WorkspacePreferenceStore | None = None,
    ) -> None:
        if not isinstance(manager, WorkspaceManager):
            raise TypeError("manager must be a WorkspaceManager.")
        if not isinstance(realizer, WorkspaceRealizer):
            raise TypeError("realizer must be a WorkspaceRealizer.")
        if preference_store is not None and not isinstance(preference_store, WorkspacePreferenceStore):
            raise TypeError("preference_store must be a WorkspacePreferenceStore or None.")
        self._manager = manager
        self._realizer = realizer
        self._preference_store = preference_store or WorkspacePreferenceStore()
        self._closed = False

    @property
    def manager(self) -> WorkspaceManager:
        return self._manager

    @property
    def realizer(self) -> WorkspaceRealizer:
        return self._realizer

    @property
    def state(self) -> WorkspaceState | None:
        return self._manager.state

    @property
    def active_workspace_id(self) -> str | None:
        return self._manager.active_workspace_id

    @property
    def realized_layout(self) -> WorkspaceLayout | None:
        return self._realizer.realized_layout

    @property
    def realized_workspace_id(self) -> str | None:
        return self._realizer.realized_workspace_id

    @property
    def closed(self) -> bool:
        return self._closed

    def activate(self, workspace_id: str) -> WorkspaceState:
        self._ensure_open()
        self.save_preferences()
        preferences = self._preference_store.load(workspace_id)
        candidate = self._manager.prepare_activate(workspace_id, preferences=preferences)
        self._realizer.realize(
            candidate.layout,
            workspace_id=candidate.workspace_id,
            preferences=preferences,
        )
        return self._manager.commit(candidate)

    def activate_default(self) -> WorkspaceState:
        """Realize and activate the canonical project workspace."""
        self._ensure_open()
        self.save_preferences()
        workspace_id = self._manager.default_workspace_id
        if workspace_id is None:
            raise RuntimeError("No default workspace is configured.")
        preferences = self._preference_store.load(workspace_id)
        candidate = self._manager.prepare_activate_default(preferences=preferences)
        self._realizer.realize(
            candidate.layout,
            workspace_id=candidate.workspace_id,
            preferences=preferences,
        )
        return self._manager.commit(candidate)

    def apply_layout(self, layout: WorkspaceLayout) -> WorkspaceState:
        self._ensure_open()
        self.save_preferences()
        candidate = self._manager.prepare_layout(layout)
        self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        return self._manager.commit(candidate)

    def save_preferences(self) -> None:
        """Persist active editor presentation state outside the project package."""
        self._ensure_open()
        workspace_id = self._manager.active_workspace_id
        if workspace_id is None:
            return
        preferences = self._realizer.capture_preferences(workspace_id)
        if preferences is not None:
            self._preference_store.save(preferences)
            self._preference_store.sync()

    def reset(self) -> WorkspaceState:
        """Restore canonical defaults; remove overrides only after realization succeeds."""
        self._ensure_open()
        candidate = self._manager.prepare_reset_active()
        self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        committed = self._manager.commit(candidate)
        self._preference_store.reset(candidate.workspace_id)
        self._preference_store.sync()
        return committed

    def deactivate(self) -> None:
        """Persist presentation state, then clear the active project workspace."""
        self._ensure_open()
        self.save_preferences()
        self._realizer.clear_realization()
        self._manager.clear_active()

    def close(self) -> None:
        """Release the realized workspace and detach composition bindings."""
        if self._closed:
            return
        failures: list[BaseException] = []
        try:
            self.deactivate()
        except BaseException as exc:
            failures.append(exc)
        finally:
            try:
                self._realizer.detach_all_docks()
            except BaseException as exc:
                failures.append(exc)
        self._closed = not failures
        if failures:
            raise ExceptionGroup("Workspace teardown failed.", failures)

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("WorkspaceController is closed.")


__all__ = ["WorkspaceController"]
