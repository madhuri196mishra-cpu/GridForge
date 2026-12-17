# ============================================================
# File: ui/workspace/workspace_controller.py
# GridForge V2 — Presentation Workspace Controller
# Author: Subhendu Mishra
# ============================================================

"""Presentation-level orchestration for Workspace realization.

The controller coordinates WorkspaceManager and WorkspaceRealizer.
It does not own logical workspace state or Qt realization state.
"""

from __future__ import annotations

from .workspace_preference_store import WorkspacePreferenceStore, WorkspacePreferences

from .workspace_layout import WorkspaceLayout
from .workspace_manager import WorkspaceManager
from .workspace_realizer import WorkspacePreferenceRealizationError, WorkspaceRealizer
from .workspace_state import WorkspaceState


class WorkspaceController:
    """Coordinate logical Workspace state with UI realization."""

    def __init__(self, *, manager: WorkspaceManager, realizer: WorkspaceRealizer, preference_store: WorkspacePreferenceStore | None = None) -> None:
        if not isinstance(manager, WorkspaceManager):
            raise TypeError("manager must be a WorkspaceManager.")
        if not isinstance(realizer, WorkspaceRealizer):
            raise TypeError("realizer must be a WorkspaceRealizer.")
        self._manager = manager
        self._realizer = realizer
        if preference_store is not None and not isinstance(preference_store, WorkspacePreferenceStore):
            raise TypeError("preference_store must be a WorkspacePreferenceStore or None.")
        self._preference_store = preference_store
        self._visibility_signal = None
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
        self._persist_active_preferences()
        preferences = self._load_preferences(workspace_id)
        candidate = self._manager.prepare_activate(workspace_id, preferences=preferences)
        try:
            self._realizer.realize(
                candidate.layout,
                workspace_id=candidate.workspace_id,
                preferences=preferences,
            )
        except WorkspacePreferenceRealizationError:
            self._discard_preferences(workspace_id)
            candidate = self._manager.prepare_activate(workspace_id)
            self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        state = self._manager.commit(candidate)
        self._bind_visibility_signal()
        return state

    def activate_default(self) -> WorkspaceState:
        """Realize and activate the canonical project workspace."""
        self._ensure_open()
        self._persist_active_preferences()
        workspace_id = self._manager.default_workspace_id
        if workspace_id is None:
            raise RuntimeError("No default workspace is configured.")
        preferences = self._load_preferences(workspace_id)
        candidate = self._manager.prepare_activate_default(preferences=preferences)
        try:
            self._realizer.realize(
                candidate.layout,
                workspace_id=candidate.workspace_id,
                preferences=preferences,
            )
        except WorkspacePreferenceRealizationError:
            self._discard_preferences(workspace_id)
            candidate = self._manager.prepare_activate_default()
            self._realizer.realize(candidate.layout, workspace_id=candidate.workspace_id)
        state = self._manager.commit(candidate)
        self._bind_visibility_signal()
        return state

    def apply_layout(self, layout: WorkspaceLayout) -> WorkspaceState:
        self._ensure_open()
        workspace_id = self._manager.active_workspace_id
        preferences = self._load_preferences(workspace_id) if workspace_id is not None else None
        candidate = self._manager.prepare_layout(layout, preferences=preferences)
        self._realizer.realize(
            candidate.layout,
            workspace_id=candidate.workspace_id,
            preferences=preferences,
        )
        state = self._manager.commit(candidate)
        self._bind_visibility_signal()
        self._persist_active_preferences()
        return state

    def reset(self) -> WorkspaceState:
        self._ensure_open()
        workspace_id = self._manager.active_workspace_id
        candidate = self._manager.prepare_reset_active()
        self._disconnect_visibility_signal()
        try:
            self._realizer.realize(
                candidate.layout,
                workspace_id=candidate.workspace_id,
                reset_preferences=True,
            )
        except BaseException:
            # The realizer has restored the previous editor state; restore its
            # persistence notification binding as part of controller rollback.
            self._bind_visibility_signal()
            raise
        state = self._manager.commit(candidate)
        if workspace_id is not None and self._preference_store is not None:
            self._preference_store.reset(workspace_id)
            self._preference_store.sync()
        self._bind_visibility_signal()
        return state

    def deactivate(self) -> None:
        """Clear the active project workspace while keeping the controller reusable."""
        self._ensure_open()
        self._persist_active_preferences()
        self._disconnect_visibility_signal()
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

    def _load_preferences(self, workspace_id: str) -> WorkspacePreferences | None:
        return self._preference_store.load(workspace_id) if self._preference_store is not None else None

    def _discard_preferences(self, workspace_id: str) -> None:
        if self._preference_store is not None:
            self._preference_store.reset(workspace_id)
            self._preference_store.sync()

    def _persist_active_preferences(self) -> None:
        workspace_id = self._manager.active_workspace_id
        if self._preference_store is None or workspace_id is None:
            return
        captured = self._realizer.capture_workspace_preferences()
        visibility = captured.get("region_visibility", {})
        splitters = captured.get("splitter_sizes", {})
        if not isinstance(visibility, dict) or not isinstance(splitters, dict):
            return
        proportions = {
            splitter_id: tuple(value / sum(values) for value in values)
            for splitter_id, values in splitters.items()
            if isinstance(values, (tuple, list)) and values and sum(values) > 0
        }
        preferences = WorkspacePreferences(
            workspace_id=workspace_id,
            region_visibility=visibility,
            splitter_sizes=splitters,
            splitter_proportions=proportions,
        )
        self._preference_store.save(preferences)
        self._preference_store.sync()

    def _bind_visibility_signal(self) -> None:
        self._disconnect_visibility_signal()
        layout = self._realizer.realized_layout
        if layout is None:
            return
        main = next((area for area in layout.areas if area.visible and area.metadata.get("role") == "main"), None)
        if main is None:
            return
        widget = self._realizer.editor_host.widget(main.editor.editor_id)
        signal = getattr(widget, "workspace_preferences_changed", None)
        if signal is None:
            signal = getattr(widget, "workspace_preferences_changed", None)
        if signal is None:
            signal = getattr(widget, "region_visibility_changed", None)
        if signal is not None and callable(getattr(signal, "connect", None)):
            callback = lambda *_args: self._persist_active_preferences()
            signal.connect(callback)
            self._visibility_signal = (signal, callback)

    def _disconnect_visibility_signal(self) -> None:
        if self._visibility_signal is None:
            return
        signal, callback = self._visibility_signal
        try:
            signal.disconnect(callback)
        except (RuntimeError, TypeError):
            pass
        self._visibility_signal = None

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("WorkspaceController is closed.")


__all__ = ["WorkspaceController"]
