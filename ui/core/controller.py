# ============================================================
# File: ui/core/controller.py
# GridForge V2 — UI Controller
# Author: Subhendu Mishra
# ============================================================
"""UI coordination controller for GridForge V2.

The Controller owns presentation/interaction coordination only. Core
authority, command execution, transactions, and history remain behind the
headless ``core.application.Application`` boundary.
"""

from __future__ import annotations

from typing import Any

from ui.tools.tool_settings import ToolSettings

from core.application import Application
from ui.core.qt import QObject, Signal


class Controller(QObject):
    """Coordinate UI state while delegating mutation/history actions to Application."""

    tool_changed = Signal(object, object)
    state_changed = Signal()
    project_changed = Signal(object)
    reset_requested = Signal()
    status_message_reported = Signal(str)
    targeted_diagnostic_reported = Signal(str, object, str)

    _SIGNAL_NAMES = frozenset(
        {"tool_changed", "state_changed", "project_changed", "reset_requested", "status_message_reported", "targeted_diagnostic_reported"}
    )

    def __init__(
        self,
        application: Application | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        if application is not None and not isinstance(application, Application):
            raise TypeError("application must be a core.application.Application.")
        self.application = application
        self._tool_manager: Any | None = None
        self._sld_controller: Any | None = None
        self._status_plugin: Any | None = None
        self._project: Any | None = None
        self._disposed = False
        self._subscriptions: dict[str, list[Any]] = {
            signal_name: [] for signal_name in self._SIGNAL_NAMES
        }

    def get_application(self) -> Application | None:
        """Return the configured Application boundary."""
        return self.application

    def set_application(self, application: Application | None) -> None:
        """Set the Application boundary used for mutation/history delegation."""
        self._ensure_active()
        if application is not None and not isinstance(application, Application):
            raise TypeError("application must be a core.application.Application.")
        if self.application is application:
            return
        self.application = application
        self.state_changed.emit()

    def bind_tool_manager(self, tool_manager: Any) -> None:
        """Bind the authoritative ToolManager runtime state."""
        self._ensure_active()
        if tool_manager is None:
            raise ValueError("tool_manager must not be None.")
        if not callable(getattr(tool_manager, "activate", None)) or not callable(getattr(tool_manager, "deactivate", None)):
            raise TypeError("tool_manager must provide activate() and deactivate().")
        if self._tool_manager is not None and self._tool_manager is not tool_manager:
            raise RuntimeError("Controller is already bound to a different ToolManager.")
        self._tool_manager = tool_manager
        self.state_changed.emit()

    def bind_sld_controller(self, sld_controller: Any) -> None:
        """Bind the canonical SLD deletion capability for canvas tool dispatch."""
        self._ensure_active()
        if sld_controller is None or not callable(getattr(sld_controller, "delete_selection", None)):
            raise TypeError("sld_controller must provide delete_selection().")
        if self._sld_controller is not None and self._sld_controller is not sld_controller:
            raise RuntimeError("Controller is already bound to a different SLDController.")
        self._sld_controller = sld_controller

    def get_sld_controller(self) -> Any | None:
        """Return the bound canonical SLD presentation controller."""
        self._ensure_active()
        return self._sld_controller

    def delete_selection(self) -> bool:
        """Dispatch the active canvas selection to the canonical SLD controller."""
        self._ensure_active()
        controller = self._sld_controller
        if controller is None:
            raise RuntimeError("Controller has no canonical SLDController deletion capability.")
        try:
            return bool(controller.delete_selection())
        except ValueError as exc:
            # Lock-aware deletion preflight is a user interaction result, not
            # an unhandled canvas exception. Preserve selection for inspection.
            self.show_status_message(str(exc))
            return False
        finally:
            self.state_changed.emit()

    def bind_status_plugin(self, status_plugin: Any) -> None:
        """Bind the canonical StatusPlugin presentation capability."""
        self._ensure_active()
        if status_plugin is None or not callable(getattr(status_plugin, "set_message", None)):
            raise TypeError("status_plugin must provide set_message().")
        if self._status_plugin is not None and self._status_plugin is not status_plugin:
            raise RuntimeError("Controller is already bound to a different StatusPlugin.")
        self._status_plugin = status_plugin

    def show_targeted_diagnostic(self, message: str, identity: Any, domain: str) -> None:
        """Publish an actionable UI diagnostic with canonical selection identity."""
        self._ensure_active()
        if identity is None or not isinstance(domain, str) or not domain.strip():
            raise ValueError("A targeted diagnostic requires an identity and selection domain.")
        normalized = str(message).strip()
        if not normalized:
            return
        plugin = self._status_plugin
        if plugin is not None:
            plugin.set_message(normalized)
        self.targeted_diagnostic_reported.emit(normalized, identity, domain.strip())

    def show_status_message(self, message: str) -> None:
        """Route transient tool feedback to the canonical status presentation."""
        self._ensure_active()
        if not isinstance(message, str) or not message.strip():
            return
        normalized = message.strip()
        self.status_message_reported.emit(normalized)
        plugin = self._status_plugin
        if plugin is not None:
            plugin.set_message(normalized)

    def _on_tool_manager_changed(self, tool_id: str | None, previous_tool_id: str | None) -> None:
        """Receive authoritative tool lifecycle changes from ToolManager."""
        self._ensure_active()
        # A same-ID notification is meaningful when ToolManager starts a
        # fresh CreationDraft for the already-active equipment tool. The panel
        # uses this signal to refresh its creation form; ordinary activation
        # paths notify only when the active tool actually changes.
        self.tool_changed.emit(tool_id, previous_tool_id)
        self.state_changed.emit()

    def get_tool_manager(self) -> Any | None:
        """Return the authoritative ToolManager for interaction delegation."""
        return self._tool_manager

    @property
    def tool_id(self) -> str | None:
        manager = self._tool_manager
        return None if manager is None else manager.active_tool_id

    def get_tool_id(self) -> str | None:
        return self.tool_id

    def get_current_tool_id(self) -> str | None:
        return self.tool_id

    def set_tool(
        self,
        tool_id: str | None,
        *,
        cancel_active_creation: bool = True,
    ) -> None:
        """Activate through the canonical lifecycle-aware UI path.

        Normal UI activation ends only transient CreationContext state.
        DraftNetwork and SLDDocument remain authoritative and untouched.
        Strict programmatic callers may pass cancel_active_creation=False.
        """
        self._ensure_active()
        manager = self._tool_manager
        if manager is None:
            raise RuntimeError("Controller requires the canonical ToolManager for tool activation.")
        manager.activate(tool_id, cancel_active_creation=cancel_active_creation)

    def apply_active_tool_settings(self, settings: ToolSettings) -> None:
        """Route a validated settings snapshot to the existing active tool."""
        self._ensure_active()
        manager = self._tool_manager
        if manager is None:
            raise RuntimeError("Controller requires the canonical ToolManager for tool settings.")
        manager.apply_active_tool_settings(settings)
        self.state_changed.emit()

    def commit_network(self) -> Any:
        """Commit the complete Application DraftNetwork through the canonical Application boundary."""
        self._ensure_active()
        result = self._require_application().commit_draft_network()
        self.state_changed.emit()
        return result

    def commit_network_async(self) -> Any:
        """Schedule the canonical DraftNetwork commit on the Application worker."""
        self._ensure_active()
        return self._require_application().commit_draft_network_async()

    def complete_network_commit(self, result: Any) -> Any:
        """Finalize an asynchronous commit on the UI thread and refresh projections."""
        self._ensure_active()
        completed = self._require_application().complete_async_commit(result)
        self.state_changed.emit()
        return completed

    def abort_network_commit(self) -> None:
        """Release Application commit state after a failed background operation."""
        application = self._require_application()
        abort = getattr(application, "abort_async_commit", None)
        if callable(abort):
            abort()

    def place_creation_draft(self) -> bool:
        """Persist the active placement into the Application DraftNetwork."""
        self._ensure_active()
        manager = self._tool_manager
        if manager is None:
            raise RuntimeError("Controller requires the canonical ToolManager for draft placement.")
        place = getattr(manager, "place_creation_draft", None)
        if not callable(place):
            raise RuntimeError("ToolManager does not expose place_creation_draft().")
        result = bool(place())
        self.state_changed.emit()
        return result

    def clear_tool(self) -> None:
        self._ensure_active()
        manager = self._tool_manager
        if manager is None:
            raise RuntimeError("Controller requires the canonical ToolManager for tool deactivation.")
        manager.deactivate()

    @property
    def project(self) -> Any | None:
        return self._project

    def get_project(self) -> Any | None:
        return self._project

    def set_project(self, project: Any | None) -> None:
        self._ensure_active()
        if self._project is project:
            return
        self._project = project
        self.project_changed.emit(project)
        self.state_changed.emit()

    def execute_command(self, command: Any) -> Any:
        """Delegate command execution to Application."""
        application = self._require_application()
        if command is None:
            raise ValueError("command must not be None.")
        try:
            return application.execute(command)
        finally:
            # Failure can still change the command manager's integrity state
            # (for example, rollback/history restoration may fail). Refresh
            # presentation state without masking the original exception.
            self.state_changed.emit()

    def undo(self) -> Any:
        """Delegate undo to Application."""
        try:
            return self._require_application().undo()
        finally:
            self.state_changed.emit()

    def redo(self) -> Any:
        """Delegate redo to Application."""
        try:
            return self._require_application().redo()
        finally:
            self.state_changed.emit()

    def undo_project(self) -> Any:
        """Delegate project-scoped Core history independently of the active SLD tab."""
        try:
            return self._require_application().undo_project()
        finally:
            self.state_changed.emit()

    def redo_project(self) -> Any:
        """Delegate project-scoped Core history independently of the active SLD tab."""
        try:
            return self._require_application().redo_project()
        finally:
            self.state_changed.emit()

    def can_undo_project(self) -> bool:
        return self._require_application().can_undo_project()

    def can_redo_project(self) -> bool:
        return self._require_application().can_redo_project()

    def can_undo(self) -> bool:
        return self._require_application().can_undo()

    def can_redo(self) -> bool:
        return self._require_application().can_redo()

    def undo_count(self) -> int:
        return self._require_application().undo_count()

    def redo_count(self) -> int:
        return self._require_application().redo_count()

    def get_command_state(self) -> dict[str, int | bool]:
        """Expose UI-relevant history state without exposing the history implementation."""
        application = self._require_application()
        return {
            "can_undo": application.can_undo(),
            "can_redo": application.can_redo(),
            "undo_count": application.undo_count(),
            "redo_count": application.redo_count(),
            "can_undo_project": application.can_undo_project(),
            "can_redo_project": application.can_redo_project(),
        }

    def reset_state(self) -> None:
        self._ensure_active()
        manager = self._tool_manager
        had_project = self._project is not None
        if manager is not None:
            manager.deactivate()
        self._project = None

        if had_project:
            self.project_changed.emit(None)
        self.reset_requested.emit()
        self.state_changed.emit()

    def subscribe(self, signal_name: str, callback: Any) -> None:
        self._ensure_active()
        self._validate_subscription(signal_name, callback)
        callbacks = self._subscriptions[signal_name]
        if callback in callbacks:
            return
        getattr(self, signal_name).connect(callback)
        callbacks.append(callback)

    def unsubscribe(self, signal_name: str, callback: Any) -> None:
        self._ensure_active()
        self._validate_subscription(signal_name, callback)
        callbacks = self._subscriptions[signal_name]
        if callback not in callbacks:
            return
        signal = getattr(self, signal_name)
        try:
            signal.disconnect(callback)
        except (RuntimeError, TypeError):
            pass
        finally:
            if callback in callbacks:
                callbacks.remove(callback)

    @classmethod
    def _validate_subscription(cls, signal_name: str, callback: Any) -> None:
        if not isinstance(signal_name, str):
            raise TypeError("signal_name must be a string.")
        if signal_name not in cls._SIGNAL_NAMES:
            raise ValueError(f"Unknown Controller signal: {signal_name!r}")
        if not callable(callback):
            raise TypeError("callback must be callable.")

    def get_state(self) -> dict[str, Any]:
        return {
            "tool_id": self.tool_id,
            "has_application": self.application is not None,
            "has_sld_controller": self._sld_controller is not None,
            "has_project": self._project is not None,
            "disposed": self._disposed,
        }

    def dispose(self) -> None:
        if self._disposed:
            return
        for signal_name, callbacks in self._subscriptions.items():
            signal = getattr(self, signal_name)
            for callback in tuple(callbacks):
                try:
                    signal.disconnect(callback)
                except (RuntimeError, TypeError):
                    pass
            callbacks.clear()
        self._tool_manager = None
        self._sld_controller = None
        self._status_plugin = None
        self._project = None
        self.application = None
        self._disposed = True

    def _require_application(self) -> Application:
        self._ensure_active()
        if self.application is None:
            raise RuntimeError("Application is required for mutation/history operations.")
        return self.application

    def _ensure_active(self) -> None:
        if self._disposed:
            raise RuntimeError("Controller has been disposed.")


__all__ = ["Controller"]
