"""
GridForge V2
============

File:
    ui/plugins/status_plugin.py

Purpose
-------
Composition plugin responsible for creating and managing the
application status-bar presentation.

Architectural role
------------------
StatusPlugin is a UI composition plugin.

It:
    - obtains the application's QStatusBar;
    - creates and manages plugin-owned status fields;
    - exposes status presentation components;
    - provides transient status messages;
    - owns only its presentation composition.

It does NOT:
    - own application state;
    - own project/network state;
    - perform electrical calculations;
    - mutate Core directly;
    - construct application services/controllers;
    - access ToolManager directly;
    - create tools;
    - create another status-bar state model;
    - own QMainWindow;
    - own the application's QStatusBar lifetime;
    - perform service discovery.

Lifecycle
--------
    StatusPlugin()
        |
        +--> initialize(context)
        |       obtain QStatusBar
        |       mark initialized
        |       compose status fields
        |
        +--> shutdown()
                remove plugin-owned fields

PluginContext
-------------
PluginContext is supplied exclusively through initialize().

It is never a constructor dependency.

Dependency graph
----------------
Status composition depends on the other primary UI composition
plugins being available:

    canvas
      |
      +--> panels
      |
      +--> toolbar
      |
      +--> status

StatusPlugin does not directly manipulate those plugins. The
dependencies are declared for PluginManager lifecycle ordering.

Ownership
---------
StatusPlugin owns:
    - StatusSpec definitions;
    - plugin-created QLabel instances;
    - status-field presentation;
    - transient status messages;
    - references to the application's QStatusBar.

MainWindow owns:
    - QMainWindow;
    - QStatusBar lifetime;
    - overall application composition.

Core/domain layers remain authoritative for application state.

Qt boundary
-----------
All Qt imports pass through:

    ui.core.qt

No direct PySide6/PyQt imports are permitted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from core.application.events import ApplicationEvent

from threading import get_ident

from ui.core.qt import (
    QLabel,
    QMainWindow,
    QObject,
    QStatusBar,
    Qt,
    Signal,
)

from .plugin_context import PluginContext


# ============================================================
# STATUS SPECIFICATION
# ============================================================


@dataclass(frozen=True, slots=True)
class StatusSpec:
    """
    Declarative description of one status-bar presentation field.

    StatusSpec contains presentation metadata only.

    It does not own application state and does not reference
    controllers, services, Core objects, or domain models.
    """

    status_id: str

    text: str = ""

    tooltip: Optional[str] = None

    stretch: int = 0

    permanent: bool = False

    visible: bool = True

    metadata: Mapping[str, Any] = field(
        default_factory=dict
    )

    def __post_init__(self) -> None:
        # ----------------------------------------------------
        # status_id
        # ----------------------------------------------------

        if (
            not isinstance(
                self.status_id,
                str,
            )
            or not self.status_id.strip()
        ):
            raise ValueError(
                "status_id must be a non-empty string."
            )

        # ----------------------------------------------------
        # text
        # ----------------------------------------------------

        if not isinstance(
            self.text,
            str,
        ):
            raise TypeError(
                "text must be a string."
            )

        # ----------------------------------------------------
        # stretch
        # ----------------------------------------------------

        if not isinstance(
            self.stretch,
            int,
        ):
            raise TypeError(
                "stretch must be an integer."
            )

        if self.stretch < 0:
            raise ValueError(
                "stretch cannot be negative."
            )

        # ----------------------------------------------------
        # tooltip
        # ----------------------------------------------------

        if (
            self.tooltip is not None
            and not isinstance(
                self.tooltip,
                str,
            )
        ):
            raise TypeError(
                "tooltip must be a string or None."
            )

        # ----------------------------------------------------
        # permanent
        # ----------------------------------------------------

        if not isinstance(
            self.permanent,
            bool,
        ):
            raise TypeError(
                "permanent must be bool."
            )

        # ----------------------------------------------------
        # visible
        # ----------------------------------------------------

        if not isinstance(
            self.visible,
            bool,
        ):
            raise TypeError(
                "visible must be bool."
            )

        # ----------------------------------------------------
        # metadata
        # ----------------------------------------------------

        if not isinstance(
            self.metadata,
            Mapping,
        ):
            raise TypeError(
                "metadata must be a Mapping."
            )


# ============================================================
# STATUS PLUGIN
# ============================================================


class StatusPlugin(QObject):
    """
    GridForge status-bar composition plugin.

    The plugin owns status-field composition only.

    The application's QStatusBar remains owned by QMainWindow.
    """

    plugin_id = "status"

    plugin_name = "Status"

    plugin_version = "1.0"

    plugin_description = (
        "GridForge application status-bar composition."
    )

    plugin_dependencies: tuple[str, ...] = (
        "canvas",
        "panels",
        "toolbar",
    )

    plugin_optional = False

    status_changed = Signal(
        str,
        str,
    )

    _queued_application_event = Signal(object)

    def __init__(
        self,
        parent: Optional[QObject] = None,
    ) -> None:
        """
        Construct an uninitialized StatusPlugin.

        No application context is accepted during construction.

        PluginContext is supplied exclusively through initialize().
        """

        super().__init__(
            parent
        )
        self._owner_thread_id = get_ident()
        self._queued_application_event.connect(
            self._apply_queued_application_event,
            Qt.ConnectionType.QueuedConnection,
        )

        self._context: Optional[
            PluginContext
        ] = None

        self._status_bar: Optional[
            QStatusBar
        ] = None

        self._labels: dict[
            str,
            QLabel,
        ] = {}

        self._specs: dict[
            str,
            StatusSpec,
        ] = {}

        self._initialized = False
        self._status_callbacks: list[tuple[Any, Any]] = []
        self._application_event_handler: Any = None
        self._project_change_handler: Any = None
        self._application_event_subscribed = False
        self._project_change_subscribed = False

    def bind_authoritative_state(
        self,
        *,
        controller: Any,
        application: Any,
        selection_manager: Any,
        graphics_view: Any,
        workspace_controller: Any,
        project_adapter: Any,
    ) -> None:
        """Project authoritative presentation state into existing status fields."""
        self._require_initialized()
        self._unbind_authoritative_state()
        if controller is None or application is None:
            raise ValueError("controller and application are required.")

        refresh = self.refresh_authoritative_state
        bindings = (
            (controller.tool_changed, lambda *_: refresh()),
            (controller.state_changed, lambda: refresh()),
            (selection_manager.selection_state_changed, lambda *_: refresh()),
            (selection_manager.selection_cleared, lambda: refresh()),
            (graphics_view.cursor_scene_position, lambda: refresh()),
        )
        application_event = self._handle_application_event
        project_changed = lambda _change: refresh()
        event_bus = application.event_bus
        self._status_sources = (event_bus, application, project_adapter)
        self._application_event_handler = application_event
        self._project_change_handler = project_changed
        try:
            for signal, callback in bindings:
                signal.connect(callback)
                self._status_callbacks.append((signal, callback))
            # Mark ownership before acquisition so rollback attempts removal
            # even if a bus registers the handler and then raises.
            self._application_event_subscribed = True
            event_bus.subscribe(ApplicationEvent, application_event)
            # Retain attempted ownership before acquisition so rollback also
            # compensates an adapter that registers the handler and then raises.
            self._project_change_subscribed = True
            project_adapter.subscribe(project_changed)
            self.refresh_authoritative_state()
        except BaseException as exc:
            try:
                self._unbind_authoritative_state()
            except BaseException as cleanup_exc:
                raise BaseExceptionGroup(
                    "StatusPlugin authoritative-state binding and compensation failed.",
                    [exc, cleanup_exc],
                ) from exc
            raise

    def _handle_application_event(self, event: ApplicationEvent) -> None:
        if get_ident() != self._owner_thread_id:
            self._queued_application_event.emit(event)
            return
        self._apply_queued_application_event(event)

    def _event_matches_active_project_scope(self, event: ApplicationEvent) -> bool:
        """Return whether a queued status event belongs to the live project activation."""
        sources = self._status_sources
        application = sources[1] if sources is not None and len(sources) > 1 else None
        lifecycle = getattr(application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        project_id = getattr(context, "project_id", None)
        generation = getattr(lifecycle, "activation_generation", None)
        payload = getattr(event, "payload", {}) or {}
        event_project_id = payload.get("project_id")
        event_generation = payload.get("activation_generation")
        return (
            isinstance(project_id, str)
            and bool(project_id.strip())
            and isinstance(generation, int)
            and not isinstance(generation, bool)
            and generation > 0
            and isinstance(event_project_id, str)
            and event_project_id.strip() == project_id
            and isinstance(event_generation, int)
            and not isinstance(event_generation, bool)
            and event_generation == generation
        )

    def _apply_queued_application_event(self, event: ApplicationEvent) -> None:
        """Refresh status fields only on the StatusPlugin's Qt owner thread."""
        if self._application_event_handler is None:
            return
        self.refresh_authoritative_state()
        if event.event_type == "validation.changed":
            # StatusPlugin is a direct event-bus subscriber rather than a
            # UIProjectionCoordinator projection. Revalidate the event's
            # project activation here so a delayed worker notification cannot
            # overwrite the replacement project's validation status.
            if self._event_matches_active_project_scope(event):
                self.set_status("validation", "Validation: Changed")
        elif event.event_type in {"project.saved", "project.loaded", "project.closed"}:
            self.set_status("validation", "Validation: Current")

    def refresh_authoritative_state(self) -> None:
        """Read current Application/UI projection state; never own it."""
        self._require_initialized()
        context = self._context
        if context is None:
            return
        controller = context.controller
        application = context.application
        workspace_controller = context.metadata.get("workspace_controller")
        selection_manager = context.metadata.get("selection_manager")
        graphics_view = context.metadata.get("graphics_view")
        adapter = context.metadata.get("project_workspace_adapter")
        tool_id = controller.get_current_tool_id() if controller is not None else None
        self.set_status("tool", f"Tool: {tool_id or 'Select'}")
        selected = selection_manager.get_selected_ids() if selection_manager is not None else ()
        selection_text = "None" if not selected else (str(selected[0]) if len(selected) == 1 else f"{len(selected)} items")
        self.set_status("selection", f"Selection: {selection_text}")
        point = graphics_view.last_cursor_scene_position if graphics_view is not None else None
        if point is not None:
            self.set_status("coordinates", f"X: {point[0]:.2f}  Y: {point[1]:.2f}")
        project_state = getattr(adapter, "state", None)
        project_context = getattr(project_state, "project", None)
        project_name = getattr(project_context, "name", "No Project")
        dirty = bool(getattr(application, "is_dirty", False)) if application is not None else False
        self.set_status("project", f"Project: {project_name}{' *' if dirty else ''}")
        self.set_status("validation", "Validation: Application events current")
        workspace_id = workspace_controller.active_workspace_id if workspace_controller is not None else None
        self.set_status("workspace", f"Workspace: {workspace_id or 'None'}")

    def _unbind_authoritative_state(self) -> None:
        """Release every observer, retaining failed subscriptions for retry."""
        failures: list[BaseException] = []
        remaining: list[tuple[Any, Any]] = []
        for signal, callback in reversed(getattr(self, "_status_callbacks", ())):
            try:
                signal.disconnect(callback)
            except (RuntimeError, TypeError):
                # Qt reports an already-disconnected signal this way.
                pass
            except BaseException as exc:
                failures.append(exc)
                remaining.append((signal, callback))
        self._status_callbacks = list(reversed(remaining))

        sources = getattr(self, "_status_sources", None)
        if sources is not None:
            event_bus, _application, project_adapter = sources
            if self._application_event_subscribed and self._application_event_handler is not None:
                try:
                    event_bus.unsubscribe(ApplicationEvent, self._application_event_handler)
                except BaseException as exc:
                    failures.append(exc)
                else:
                    self._application_event_subscribed = False
            if self._project_change_subscribed and self._project_change_handler is not None:
                try:
                    project_adapter.unsubscribe(self._project_change_handler)
                except BaseException as exc:
                    failures.append(exc)
                else:
                    self._project_change_subscribed = False
        if not self._status_callbacks and not self._application_event_subscribed and not self._project_change_subscribed:
            self._application_event_handler = None
            self._project_change_handler = None
            self._status_sources = None
        if failures:
            raise BaseExceptionGroup("StatusPlugin observer teardown failed; cleanup remains retryable.", failures)

    # ========================================================
    # PROPERTIES
    # ========================================================

    @property
    def context(
        self,
    ) -> Optional[PluginContext]:
        """
        Return the active PluginContext.

        Returns None before initialization or after shutdown.
        """

        return self._context

    @property
    def status_bar(
        self,
    ) -> Optional[QStatusBar]:
        """
        Return the application's QStatusBar.

        The status bar itself remains owned by QMainWindow.
        """

        return self._status_bar

    @property
    def widget(
        self,
    ) -> Optional[QStatusBar]:
        """
        Return the composed status bar presentation component.
        """

        return self._status_bar

    @property
    def initialized(
        self,
    ) -> bool:
        """Return whether the plugin is initialized."""

        return self._initialized

    @property
    def status_ids(
        self,
    ) -> tuple[str, ...]:
        """
        Return registered status identifiers in registration order.
        """

        return tuple(
            self._labels.keys()
        )

    @property
    def statuses(
        self,
    ) -> tuple[QLabel, ...]:
        """
        Return registered status widgets in registration order.
        """

        return tuple(
            self._labels.values()
        )

    # ========================================================
    # LIFECYCLE
    # ========================================================

    def initialize(
        self,
        context: PluginContext,
    ) -> QStatusBar:
        """
        Initialize status-bar composition.

        PluginContext is the sole application dependency boundary.

        Initialization is idempotent for the same context.
        Reinitialization with a different context is rejected.
        """

        if not isinstance(
            context,
            PluginContext,
        ):
            raise TypeError(
                "StatusPlugin requires PluginContext."
            )

        # ----------------------------------------------------
        # Existing lifecycle
        # ----------------------------------------------------

        if self._initialized:
            if self._context is not context:
                raise RuntimeError(
                    (
                        "StatusPlugin is already initialized "
                        "with a different PluginContext."
                    )
                )

            if self._status_bar is None:
                raise RuntimeError(
                    (
                        "StatusPlugin is initialized without "
                        "a QStatusBar."
                    )
                )

            return self._status_bar

        # ----------------------------------------------------
        # New lifecycle
        # ----------------------------------------------------

        self._context = context

        try:
            self._create_status_bar()

            # ------------------------------------------------
            # IMPORTANT LIFECYCLE ORDER
            # ------------------------------------------------
            #
            # add_status() calls _require_initialized().
            # Therefore the plugin must enter its initialized
            # state before registering the default statuses.
            # ------------------------------------------------

            self._initialized = True

            self._register_default_statuses()

            if self._status_bar is None:
                raise RuntimeError(
                    (
                        "StatusPlugin initialization produced "
                        "no QStatusBar."
                    )
                )

            return self._status_bar

        except Exception as exc:
            # ------------------------------------------------
            # Transactional rollback
            # ------------------------------------------------
            try:
                self._unbind_authoritative_state()
            except BaseException as cleanup_exc:
                raise BaseExceptionGroup(
                    "StatusPlugin initialization and observer compensation failed.",
                    [exc, cleanup_exc],
                ) from exc

            self._remove_plugin_statuses()

            self._status_bar = None
            self._context = None
            self._initialized = False

            raise

    def shutdown(
        self,
    ) -> None:
        """
        Shut down status-bar composition.

        The application's QStatusBar is not destroyed.

        Only status fields created by this plugin are removed.
        """

        self._unbind_authoritative_state()
        if not self._initialized:
            return

        self._remove_plugin_statuses()

        self._status_bar = None
        self._context = None
        self._initialized = False

    # ========================================================
    # STATUS BAR COMPOSITION
    # ========================================================

    def _create_status_bar(
        self,
    ) -> None:
        """
        Obtain the application's QStatusBar.

        QMainWindow remains responsible for its lifetime.
        """

        context = self._context

        if context is None:
            raise RuntimeError(
                "StatusPlugin context is unavailable."
            )

        main_window = context.main_window

        if not isinstance(
            main_window,
            QMainWindow,
        ):
            raise TypeError(
                (
                    "PluginContext.main_window must be "
                    "QMainWindow."
                )
            )

        status_bar = main_window.statusBar()

        if not isinstance(
            status_bar,
            QStatusBar,
        ):
            raise TypeError(
                (
                    "QMainWindow.statusBar() did not return "
                    "a QStatusBar."
                )
            )

        self._status_bar = status_bar

    # ========================================================
    # STATUS REGISTRATION
    # ========================================================

    def _register_default_statuses(
        self,
    ) -> None:
        """
        Register the canonical GridForge baseline status fields.
        """

        for spec in default_statuses():
            self.add_status(
                spec
            )

    def add_status(
        self,
        spec: StatusSpec,
    ) -> QLabel:
        """
        Add one plugin-owned presentation field.

        The plugin must already be initialized.
        """

        self._require_initialized()

        if not isinstance(
            spec,
            StatusSpec,
        ):
            raise TypeError(
                "spec must be StatusSpec."
            )

        if spec.status_id in self._labels:
            raise ValueError(
                (
                    f"Status {spec.status_id!r} "
                    "is already registered."
                )
            )

        status_bar = self._status_bar

        if status_bar is None:
            raise RuntimeError(
                "StatusPlugin has no QStatusBar."
            )

        label = QLabel(
            spec.text,
            status_bar,
        )

        label.setObjectName(
            f"gridforge_status_{spec.status_id}"
        )

        label.setProperty("statusRole", spec.status_id)
        self._apply_status_visual_state(label, spec.status_id, spec.text)

        if spec.tooltip is not None:
            label.setToolTip(
                spec.tooltip
            )

        label.setVisible(
            spec.visible
        )

        if spec.permanent:
            status_bar.addPermanentWidget(
                label,
                spec.stretch,
            )
        else:
            status_bar.addWidget(
                label,
                spec.stretch,
            )

        self._labels[
            spec.status_id
        ] = label

        self._specs[
            spec.status_id
        ] = spec

        return label

    def remove_status(
        self,
        status_id: str,
    ) -> Optional[QLabel]:
        """
        Remove one plugin-owned presentation field.
        """

        self._validate_status_id(
            status_id
        )

        label = self._labels.pop(
            status_id,
            None,
        )

        self._specs.pop(
            status_id,
            None,
        )

        if label is None:
            return None

        status_bar = self._status_bar

        if status_bar is not None:
            status_bar.removeWidget(
                label
            )

        label.deleteLater()

        return label

    def _remove_plugin_statuses(
        self,
    ) -> None:
        """
        Remove every status field composed by this plugin.
        """

        for status_id in tuple(
            self._labels.keys()
        ):
            self.remove_status(
                status_id
            )

        self._labels.clear()
        self._specs.clear()

    # ========================================================
    # STATUS ACCESS
    # ========================================================

    def status(
        self,
        status_id: str,
    ) -> Optional[QLabel]:
        """
        Return a registered status widget, if present.
        """

        self._validate_status_id(
            status_id
        )

        return self._labels.get(
            status_id
        )

    def has_status(
        self,
        status_id: str,
    ) -> bool:
        """
        Return whether a status field is registered.
        """

        self._validate_status_id(
            status_id
        )

        return status_id in self._labels

    def status_count(
        self,
    ) -> int:
        """Return the number of registered status fields."""

        return len(
            self._labels
        )

    # ========================================================
    # STATUS PRESENTATION
    # ========================================================

    @staticmethod
    def _apply_status_visual_state(
        label: QLabel,
        status_id: str,
        text: str,
    ) -> None:
        """Project known status semantics into presentation-only QSS states.

        The status text remains the visible/accessibility value. These
        properties are styling hints only; Application/UI projections remain
        authoritative for the underlying state.
        """
        normalized = text.casefold()
        state = "neutral"
        if status_id == "project":
            if "unsaved" in normalized or "modified" in normalized or normalized.rstrip().endswith("*"):
                state = "warning"
            elif "no project" in normalized:
                state = "neutral"
            elif "saved" in normalized or "ready" in normalized:
                state = "saved"
        elif status_id == "validation":
            if any(token in normalized for token in ("error", "invalid", "failed", "failure")):
                state = "invalid"
            elif any(token in normalized for token in ("warning", "changed", "stale", "incomplete")):
                state = "warning"
            elif any(token in normalized for token in ("current", "ready", "valid", "passed")):
                state = "valid"
            else:
                state = "info"
        label.setProperty("statusState", state)
        style = label.style()
        style.unpolish(label)
        style.polish(label)
        label.update()

    def set_status(
        self,
        status_id: str,
        text: str,
    ) -> None:
        """
        Update only the presentation value of a status field.
        """

        self._validate_status_id(
            status_id
        )

        if not isinstance(
            text,
            str,
        ):
            raise TypeError(
                "text must be a string."
            )

        label = self._labels.get(
            status_id
        )

        if label is None:
            raise KeyError(
                f"Unknown status: {status_id!r}"
            )

        if label.text() == text:
            return

        label.setText(
            text
        )
        self._apply_status_visual_state(label, status_id, text)

        self.status_changed.emit(
            status_id,
            text,
        )

    def set_status_visible(
        self,
        status_id: str,
        visible: bool,
    ) -> None:
        """
        Change only the presentation visibility of a status field.
        """

        self._validate_status_id(
            status_id
        )

        if not isinstance(
            visible,
            bool,
        ):
            raise TypeError(
                "visible must be bool."
            )

        label = self._labels.get(
            status_id
        )

        if label is None:
            raise KeyError(
                f"Unknown status: {status_id!r}"
            )

        label.setVisible(
            visible
        )

    def is_status_visible(
        self,
        status_id: str,
    ) -> bool:
        """
        Return the current presentation visibility of a status field.
        """

        self._validate_status_id(
            status_id
        )

        label = self._labels.get(
            status_id
        )

        if label is None:
            raise KeyError(
                f"Unknown status: {status_id!r}"
            )

        return label.isVisible()

    # ========================================================
    # TRANSIENT MESSAGE
    # ========================================================

    def set_message(
        self,
        text: str,
    ) -> None:
        """
        Display a transient status-bar message.

        This changes presentation only.
        """

        if not isinstance(
            text,
            str,
        ):
            raise TypeError(
                "text must be a string."
            )

        status_bar = self._status_bar

        if status_bar is None:
            return

        status_bar.showMessage(
            text
        )

    def clear_message(
        self,
    ) -> None:
        """Clear the transient status-bar message."""

        status_bar = self._status_bar

        if status_bar is None:
            return

        status_bar.clearMessage()

    # ========================================================
    # CAPABILITIES
    # ========================================================

    def status_available(
        self,
    ) -> bool:
        """Return whether the application's status bar is available."""

        return self._status_bar is not None

    # ========================================================
    # VALIDATION
    # ========================================================

    def _require_initialized(
        self,
    ) -> None:
        """Require an active plugin lifecycle."""

        if not self._initialized:
            raise RuntimeError(
                "StatusPlugin has not been initialized."
            )

        if self._context is None:
            raise RuntimeError(
                (
                    "StatusPlugin is initialized without "
                    "PluginContext."
                )
            )

        if self._status_bar is None:
            raise RuntimeError(
                (
                    "StatusPlugin is initialized without "
                    "QStatusBar."
                )
            )

    @staticmethod
    def _validate_status_id(
        status_id: str,
    ) -> None:
        """Validate a status identifier."""

        if not isinstance(
            status_id,
            str,
        ):
            raise TypeError(
                "status_id must be a string."
            )

        if not status_id.strip():
            raise ValueError(
                "status_id cannot be empty."
            )


# ============================================================
# DEFAULT STATUS SPECIFICATIONS
# ============================================================


def default_statuses() -> tuple[
    StatusSpec,
    ...,
]:
    """
    Return the canonical GridForge baseline status fields.

    These are presentation defaults only.

    Runtime application state must be supplied by the appropriate
    application/UI coordination layer.
    """

    return (
        StatusSpec(
            status_id="tool",
            text="Tool: Select",
            tooltip="Currently active tool.",
            stretch=0,
        ),
        StatusSpec(
            status_id="selection",
            text="Selection: None",
            tooltip="Current canvas selection.",
            stretch=0,
        ),
        StatusSpec(
            status_id="coordinates",
            text="X: —  Y: —",
            tooltip="Current canvas coordinates.",
            stretch=1,
        ),
        StatusSpec(
            status_id="project",
            text="Project: Ready",
            tooltip="Current project state.",
            stretch=0,
            permanent=True,
        ),
        StatusSpec(status_id="validation", text="Validation: Ready", tooltip="Current validation state."),
        StatusSpec(status_id="workspace", text="Workspace: None", tooltip="Current workspace context."),
    )


# ============================================================
# FACTORY
# ============================================================


def create_status_plugin(
    parent: Optional[QObject] = None,
) -> StatusPlugin:
    """
    Create an uninitialized StatusPlugin.

    PluginContext is supplied exclusively during initialize().
    """

    return StatusPlugin(
        parent=parent
    )


# ============================================================
# PUBLIC API
# ============================================================


__all__ = [
    "StatusSpec",
    "StatusPlugin",
    "default_statuses",
    "create_status_plugin",
]
