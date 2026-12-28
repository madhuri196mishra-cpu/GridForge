# ============================================================
# File: ui/events/control_update_coordinator.py
# GridForge V2 — Control Update Coordinator
# Author: Subhendu Mishra
# ============================================================
"""Coordinate Application events into Control history and canvas projections.

The coordinator observes the canonical Application event stream. Every event
refreshes project-history affordances; Control-relevant events additionally
rebuild the immutable Control read-model projection. No Core mutation occurs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.application.application import Application
from core.application.events import (
    ApplicationEvent,
    MeasurementChannelChanged,
    InstrumentationWiringChanged,
    ProjectClosed,
    ProjectLoaded,
    ProjectTransitionFailed,
)
from core.application.control_events import (
    ControlComponentCreated,
    ControlComponentRemoved,
    ControlComponentUpdated,
    ControlConnectionCreated,
    ControlConnectionRemoved,
    ControlDependencyCreated,
    ControlDependencyRemoved,
    ControlExecutionCompleted,
    ControlExecutionFailed,
    ControlExecutionStarted,
    ControlProgramChanged,
    ControlStateChanged,
)


CanvasRefresh = Callable[[], None]
HistoryRefresh = Callable[[], None]
StateRefresh = Callable[[], None]
ProjectReset = Callable[[], None]
RuntimeReset = Callable[[], None]
ExecutionStateRefresh = Callable[[], None]

_CONTROL_EVENTS = (
    ControlComponentCreated,
    ControlComponentUpdated,
    ControlComponentRemoved,
    ControlConnectionCreated,
    ControlConnectionRemoved,
    ControlDependencyCreated,
    ControlDependencyRemoved,
    ControlProgramChanged,
    ControlStateChanged,
    ControlExecutionStarted,
    ControlExecutionCompleted,
    ControlExecutionFailed,
    MeasurementChannelChanged,
    InstrumentationWiringChanged,
    ProjectLoaded,
    ProjectClosed,
)


class ControlUpdateCoordinator:
    """Apply authoritative Application Control changes to the open canvas."""

    # Subscribe once to the base event type so project-history controls also
    # track commands initiated by other project workspaces.
    event_types = (ApplicationEvent,)

    def __init__(
        self,
        *,
        application: Application,
        canvas: Any,
        canvas_refresh: CanvasRefresh,
        history_refresh: HistoryRefresh | None = None,
        state_refresh: StateRefresh | None = None,
        project_reset: ProjectReset | None = None,
        runtime_reset: RuntimeReset | None = None,
        execution_state_refresh: ExecutionStateRefresh | None = None,
    ) -> None:
        if not isinstance(application, Application):
            raise TypeError("application must be an Application")
        if canvas is None or not callable(getattr(canvas, "project", None)):
            raise TypeError("canvas must expose a project(read_model) callable")
        if not callable(canvas_refresh):
            raise TypeError("canvas_refresh must be callable")
        if history_refresh is not None and not callable(history_refresh):
            raise TypeError("history_refresh must be callable or None")
        if state_refresh is not None and not callable(state_refresh):
            raise TypeError("state_refresh must be callable or None")
        if project_reset is not None and not callable(project_reset):
            raise TypeError("project_reset must be callable or None")
        if runtime_reset is not None and not callable(runtime_reset):
            raise TypeError("runtime_reset must be callable or None")
        if execution_state_refresh is not None and not callable(execution_state_refresh):
            raise TypeError("execution_state_refresh must be callable or None")

        self._application = application
        self._canvas = canvas
        self._disposed = False
        self._canvas_refresh = canvas_refresh
        self._history_refresh = history_refresh or (lambda: None)
        self._state_refresh = state_refresh or (lambda: None)
        self._project_reset = project_reset or (lambda: None)
        self._runtime_reset = runtime_reset or (lambda: None)
        self._execution_state_refresh = execution_state_refresh or (lambda: None)

    def _capture_project_activation(self) -> tuple[str | None, int]:
        """Capture the active project identity used to fence a Control projection."""
        try:
            lifecycle = self._application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            if (
                lifecycle.state == "ACTIVE"
                and lifecycle.has_project
                and context is not None
                and isinstance(generation, int)
                and not isinstance(generation, bool)
                and generation > 0
            ):
                return str(context.project_id), generation
            return None, int(generation) if isinstance(generation, int) and not isinstance(generation, bool) else -1
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None, -1

    def _event_matches_project_activation(
        self,
        event: ApplicationEvent,
        activation: tuple[str | None, int],
    ) -> bool:
        """Accept only events explicitly owned by the live project activation."""
        # ProjectClosed describes the outgoing activation. The lifecycle has
        # already advanced its generation and cleared the active context before
        # publishing this event. A delayed close is harmless only while no
        # replacement project is active.
        if isinstance(event, ProjectClosed):
            return activation[0] is None

        project_id, generation = activation
        if project_id is None or generation < 1:
            return False

        payload = getattr(event, "payload", None)
        if not hasattr(payload, "get"):
            return False

        event_project_id = payload.get("project_id")
        event_generation = payload.get("activation_generation")
        # Project identity and activation generation are mandatory provenance,
        # not optional hints. Do not coerce strings, floats or booleans into a
        # generation: malformed/legacy events must not refresh another
        # project's history, runtime state or canvas.
        if (
            not isinstance(event_project_id, str)
            or not event_project_id.strip()
            or event_project_id.strip() != project_id
            or isinstance(event_generation, bool)
            or not isinstance(event_generation, int)
            or event_generation < 1
            or event_generation != generation
        ):
            return False
        return True

    def _reset_canvas(self) -> None:
        if self._disposed or self._canvas is None:
            return
        reset = getattr(self._canvas, "reset_scene", None)
        if callable(reset):
            reset()
        else:
            self._canvas.clear()
        self._canvas_refresh()

    def refresh(self, event: ApplicationEvent) -> None:
        """Refresh project history and publish only activation-current Control state."""
        if not isinstance(event, ApplicationEvent):
            raise TypeError("event must be an ApplicationEvent")
        if self._disposed:
            return
        activation = self._capture_project_activation()
        if isinstance(event, ProjectTransitionFailed):
            payload = getattr(event, "payload", {})
            rollback_complete = (
                payload.get("rollback_complete")
                if hasattr(payload, "get")
                else None
            )
            lifecycle_state = getattr(
                getattr(self._application, "project_lifecycle", None),
                "state",
                None,
            )
            if rollback_complete is True:
                if not self._event_matches_project_activation(event, activation):
                    return
                self._history_refresh()
                self._state_refresh()
                self._execution_state_refresh()
                return
            if rollback_complete is False and lifecycle_state == "ROLLBACK_FAILED":
                self._history_refresh()
                self._state_refresh()
                self._project_reset()
                self._runtime_reset()
                self._reset_canvas()
            return
        if not self._event_matches_project_activation(event, activation):
            return
        self._history_refresh()
        self._state_refresh()
        if isinstance(event, (ProjectLoaded, ProjectClosed)):
            self._project_reset()
        if isinstance(event, (ProjectLoaded, ProjectClosed, ControlProgramChanged, ControlExecutionStarted)):
            self._runtime_reset()
        if not isinstance(event, _CONTROL_EVENTS):
            return

        if isinstance(event, ProjectClosed) or activation[0] is None:
            self._reset_canvas()
            return

        try:
            read_model = self._application.read_control()
        except RuntimeError:
            # Do not clear a replacement project's canvas because the failed
            # read may have raced a lifecycle transition.
            if self._capture_project_activation() != activation:
                return
            self._reset_canvas()
            return

        if self._capture_project_activation() != activation:
            return
        self._canvas.project(read_model)
        self._canvas_refresh()

    def refresh_current(self) -> None:
        """Project the active Control read model and synchronize history affordances."""
        if self._disposed:
            return
        activation = self._capture_project_activation()
        self._history_refresh()
        self._state_refresh()
        if activation[0] is None:
            self._reset_canvas()
            return
        try:
            read_model = self._application.read_control()
        except RuntimeError:
            if self._capture_project_activation() != activation:
                return
            self._reset_canvas()
            return
        if self._capture_project_activation() != activation:
            return
        self._canvas.project(read_model)
        self._canvas_refresh()

    def dispose(self) -> None:
        """Release coordinator-owned presentation references exactly once."""
        if self._disposed:
            return
        self._disposed = True
        self._canvas_refresh = lambda: None
        self._history_refresh = lambda: None
        self._state_refresh = lambda: None
        self._project_reset = lambda: None
        self._runtime_reset = lambda: None
        self._execution_state_refresh = lambda: None
        self._canvas = None
        self._application = None


__all__ = ["ControlUpdateCoordinator", "CanvasRefresh", "HistoryRefresh", "StateRefresh", "ProjectReset", "RuntimeReset", "ExecutionStateRefresh"]
