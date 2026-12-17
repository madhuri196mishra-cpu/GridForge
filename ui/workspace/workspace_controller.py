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
from .workspace_realizer import WorkspacePreferenceRealizationError, WorkspaceRealizer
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
        self._preference_signal_source = None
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
        try:
            self._realizer.realize(
                candidate.layout,
                workspace_id=candidate.workspace_id,
                preferences=preferences,
            )
        except WorkspacePreferenceRealizationError:
            # Reject stale/incompatible presentation overrides without making
            # the canonical engineering workspace unavailable.
            self._preference_store.reset(workspace_id)
            self._preference_store.sync()
            candidate = self._manager.prepare_activate(workspace_id)
            self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        committed = self._manager.commit(candidate)
        self._bind_preference_changes()
        return committed

    def activate_default(self) -> WorkspaceState:
        """Realize and activate the canonical project workspace."""
        self._ensure_open()
        self.save_preferences()
        workspace_id = self._manager.default_workspace_id
        if workspace_id is None:
            raise RuntimeError("No default workspace is configured.")
        preferences = self._preference_store.load(workspace_id)
        candidate = self._manager.prepare_activate_default(preferences=preferences)
        try:
            self._realizer.realize(
                candidate.layout,
                workspace_id=candidate.workspace_id,
                preferences=preferences,
            )
        except WorkspacePreferenceRealizationError:
            self._preference_store.reset(workspace_id)
            self._preference_store.sync()
            candidate = self._manager.prepare_activate_default()
            self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        committed = self._manager.commit(candidate)
        self._bind_preference_changes()
        return committed

    def apply_layout(self, layout: WorkspaceLayout) -> WorkspaceState:
        self._ensure_open()
        self.save_preferences()
        candidate = self._manager.prepare_layout(layout)
        self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        committed = self._manager.commit(candidate)
        self._bind_preference_changes()
        return committed

    def _bind_preference_changes(self) -> None:
        """Subscribe to the active editor's presentation-preference signal."""
        if self._preference_signal_source is not None:
            try:
                self._preference_signal_source.disconnect(self.save_preferences)
            except (RuntimeError, TypeError):
                pass
            self._preference_signal_source = None
        host = self._realizer.editor_host
        editor_id = getattr(host, "active_editor_id", None)
        getter = getattr(host, "editor_widget", None)
        widget = getter(editor_id) if editor_id and callable(getter) else None
        signal = getattr(widget, "workspace_preferences_changed", None)
        if signal is not None and callable(getattr(signal, "connect", None)):
            signal.connect(self.save_preferences)
            self._preference_signal_source = signal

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
        self._realizer.realize(
            candidate.layout,
            workspace_id=candidate.workspace_id,
            reset_preferences=True,
        )
        committed = self._manager.commit(candidate)
        self._preference_store.reset(candidate.workspace_id)
        self._preference_store.sync()
        self._bind_preference_changes()
        return committed

    def deactivate(self) -> None:
        """Persist presentation state, then clear the active project workspace."""
        self._ensure_open()
        self.save_preferences()
        if self._preference_signal_source is not None:
            try:
                self._preference_signal_source.disconnect(self.save_preferences)
            except (RuntimeError, TypeError):
                pass
            self._preference_signal_source = None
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
