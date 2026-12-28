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
        self._preference_signals = []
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
            state = self._realize_and_commit(candidate, preferences=preferences)
        except WorkspacePreferenceRealizationError:
            self._discard_preferences(workspace_id)
            candidate = self._manager.prepare_activate(workspace_id)
            state = self._realize_and_commit(candidate)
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
            state = self._realize_and_commit(candidate, preferences=preferences)
        except WorkspacePreferenceRealizationError:
            self._discard_preferences(workspace_id)
            candidate = self._manager.prepare_activate_default()
            state = self._realize_and_commit(candidate)
        self._bind_visibility_signal()
        return state

    def apply_layout(self, layout: WorkspaceLayout) -> WorkspaceState:
        self._ensure_open()
        candidate = self._manager.prepare_layout(layout)
        state = self._realize_and_commit(candidate)
        self._bind_visibility_signal()
        self._persist_active_preferences()
        return state

    def reset(self) -> WorkspaceState:
        self._ensure_open()
        workspace_id = self._manager.active_workspace_id
        candidate = self._manager.prepare_reset_active()
        self._disconnect_visibility_signal()
        try:
            state = self._realize_and_commit(candidate, reset_preferences=True)
        except BaseException:
            self._bind_visibility_signal()
            raise
        if workspace_id is not None and self._preference_store is not None:
            self._preference_store.reset(workspace_id)
            self._preference_store.sync()
        self._bind_visibility_signal()
        return state

    def _realize_and_commit(
        self,
        candidate: WorkspaceState,
        *,
        preferences: WorkspacePreferences | None = None,
        reset_preferences: bool = False,
    ) -> WorkspaceState:
        """Commit logical workspace state only after realization succeeds; restore the prior presentation if commit fails."""
        previous_layout = self._realizer.realized_layout
        previous_workspace_id = self._realizer.realized_workspace_id
        previous_focused_area_id = self._realizer.focused_area_id
        previous_maximized_area_id = getattr(self._realizer.editor_host, "maximized_area_id", None)
        previous_preferences = self._realizer.capture_workspace_preferences()

        self._realizer.realize(
            candidate.layout,
            workspace_id=candidate.workspace_id,
            preferences=preferences,
            reset_preferences=reset_preferences,
        )
        try:
            return self._manager.commit(candidate)
        except BaseException as commit_error:
            try:
                if previous_layout is None or previous_workspace_id is None:
                    self._realizer.clear_realization()
                else:
                    self._realizer.realize(
                        previous_layout,
                        workspace_id=previous_workspace_id,
                        preferences=previous_preferences,
                    )
                    self._realizer.restore_focus(previous_focused_area_id)
                    self._realizer.restore_maximized_area(previous_maximized_area_id)
            except BaseException as rollback_error:
                try:
                    self._realizer.clear_realization()
                except BaseException as teardown_error:
                    try:
                        commit_error.add_note(
                            f"Presentation cleanup after workspace commit failure also failed: {teardown_error!r}"
                        )
                    except BaseException:
                        pass
                try:
                    commit_error.add_note(f"Workspace presentation rollback failed: {rollback_error!r}")
                except BaseException:
                    pass
            raise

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
        for signal_name in ("region_visibility_changed", "workspace_preferences_changed"):
            signal = getattr(widget, signal_name, None)
            if signal is not None and callable(getattr(signal, "connect", None)):
                callback = lambda *_args: self._persist_active_preferences()
                signal.connect(callback)
                self._preference_signals.append((signal, callback))

    def _disconnect_visibility_signal(self) -> None:
        for signal, callback in self._preference_signals:
            try:
                signal.disconnect(callback)
            except (RuntimeError, TypeError):
                pass
        self._preference_signals.clear()

    def _ensure_open(self) -> None:
        if self._closed:
            raise RuntimeError("WorkspaceController is closed.")


__all__ = ["WorkspaceController"]
