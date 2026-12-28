# ============================================================
# GridForge V2 — Application Event Messages Projection
# Author: Subhendu Mishra
# ============================================================
"""Project concise semantic Application events into Messages / Events."""
from __future__ import annotations
from collections import deque
from typing import Any
from core.application.events import (
    ApplicationEvent, ElementCreated, ElementUpdated, ElementRemoved,
    NetworkChanged, TopologyChanged, SimpleWireConnectionCreated,
    SimpleWireConnectionRemoved, ProjectLoaded, ProjectSaved, ProjectClosed,
    ValidationChanged, StudyStarted, StudyCompleted, StudyFailed, StudyCancelled,
    SLDPresentationChanged,
)

class ApplicationEventMessagesProjection:
    """Single read-only event-to-panel adapter using the existing Application event bus."""
    event_types = (
        ElementCreated, ElementUpdated, ElementRemoved, NetworkChanged, TopologyChanged,
        SimpleWireConnectionCreated, SimpleWireConnectionRemoved,
        ProjectLoaded, ProjectSaved, ProjectClosed, ValidationChanged,
        StudyStarted, StudyCompleted, StudyFailed, StudyCancelled, SLDPresentationChanged,
    )
    def __init__(
        self,
        *,
        panel: Any,
        limit: int = 250,
        project_id_provider: Any | None = None,
        activation_generation_provider: Any | None = None,
    ) -> None:
        if panel is None or not callable(getattr(panel, "set_event_messages", None)):
            raise TypeError("panel must provide set_event_messages().")
        if project_id_provider is not None and not callable(project_id_provider):
            raise TypeError("project_id_provider must be callable or None.")
        if activation_generation_provider is not None and not callable(activation_generation_provider):
            raise TypeError("activation_generation_provider must be callable or None.")
        self._panel = panel
        self._messages = deque(maxlen=max(20, int(limit)))
        self._project_id_provider = project_id_provider
        self._activation_generation_provider = activation_generation_provider
        self._active_project_id = self._read_active_project_id()
        self._active_generation = self._read_active_generation()
        self._disposed = False

    @property
    def messages(self) -> tuple[str, ...]:
        return tuple(self._messages)

    def _read_active_project_id(self) -> str | None:
        if self._project_id_provider is None:
            return None
        value = self._project_id_provider()
        return value.strip() if isinstance(value, str) and value.strip() else None

    def _read_active_generation(self) -> int | None:
        if self._activation_generation_provider is None:
            return None
        value = self._activation_generation_provider()
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < 1
        ):
            return None
        return value

    def _clear_project_messages(self) -> None:
        self._messages.clear()
        clear_targets = getattr(self._panel, "clear_targeted_diagnostics", None)
        if callable(clear_targets):
            clear_targets()
        self._panel.set_event_messages(())

    def refresh(self, event: ApplicationEvent) -> None:
        if self._disposed:
            return
        payload = getattr(event, "payload", {}) or {}
        current_project_id = self._read_active_project_id()
        current_generation = self._read_active_generation()
        event_project_id = payload.get("project_id")
        event_generation = payload.get("activation_generation")
        if event_generation is not None and (
            isinstance(event_generation, bool)
            or not isinstance(event_generation, int)
            or event_generation < 1
        ):
            return

        if isinstance(event, ProjectClosed):
            # If the Application already has an active project, this queued
            # close belongs to an earlier transition and must not clear it.
            if current_project_id is not None:
                return
            self._clear_project_messages()
            self._active_project_id = None
            self._active_generation = None
            return
        if isinstance(event, ProjectLoaded):
            # ProjectLoaded is a scoped lifecycle fact, not a hint. Do not
            # infer missing provenance from the currently active project: a
            # delayed or legacy notification must not reset another activation.
            if not isinstance(event_project_id, str) or not event_project_id.strip():
                return
            if event_generation is None:
                return
            resolved_project_id = event_project_id.strip()
            resolved_generation = event_generation
            # Ignore an out-of-order activation notification. The live
            # Application lifecycle, not queued event order, is authoritative.
            if (
                resolved_project_id is None
                or current_project_id != resolved_project_id
                or current_generation != resolved_generation
            ):
                return
            self._clear_project_messages()
            self._active_project_id = resolved_project_id
            self._active_generation = resolved_generation
        else:
            if (
                self._active_project_id is None
                or current_project_id != self._active_project_id
                or not isinstance(event_project_id, str)
                or event_project_id.strip() != self._active_project_id
                or self._active_generation is None
                or current_generation != self._active_generation
                or event_generation is None
                or event_generation != self._active_generation
            ):
                # Events without explicit matching project and activation
                # identity cannot safely be attributed to the active project.
                return
        self._messages.append(self._format(event))
        self._panel.set_event_messages(tuple(self._messages))
    def dispose(self) -> None:
        if self._disposed: return
        self._clear_project_messages()
        self._active_project_id = None
        self._active_generation = None
        self._disposed=True
    @staticmethod
    def _format(event: ApplicationEvent) -> str:
        p = getattr(event, "payload", {}) or {}
        metadata = getattr(event, "metadata", {}) or {}
        raw_severity = str(metadata.get("severity") or p.get("severity") or "INFO").upper()
        severity = "WARNING" if raw_severity == "WARN" else raw_severity
        if severity not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            severity = "INFO"
        occurred_at = getattr(event, "occurred_at", None)
        if occurred_at is not None and getattr(occurred_at, "tzinfo", None) is not None:
            timestamp = occurred_at.astimezone().strftime("%H:%M:%S")
        else:
            timestamp = "time-unavailable"
        event_type = str(getattr(event, "event_type", type(event).__name__))
        identity = (
            p.get("object_id")
            or p.get("element_id")
            or p.get("connection_id")
            or p.get("project_id")
            or p.get("study_id")
            or ""
        )
        if isinstance(event, ElementCreated):
            message = f"Element created: {p.get('element_type','element')}"
        elif isinstance(event, ElementUpdated):
            message = f"Element updated: {p.get('element_type','element')}"
        elif isinstance(event, ElementRemoved):
            message = f"Element removed: {p.get('element_type','element')}"
        elif isinstance(event, SimpleWireConnectionCreated):
            message = "Connection created"
        elif isinstance(event, SimpleWireConnectionRemoved):
            message = "Connection removed"
        elif isinstance(event, SLDPresentationChanged):
            message = f"SLD presentation: {p.get('operation','updated')}"
        elif isinstance(event, ValidationChanged):
            message = "Validation state updated"
        elif isinstance(event, ProjectLoaded):
            message = f"Project loaded: {p.get('name') or p.get('project_id','project')}"
        elif isinstance(event, ProjectSaved):
            message = "Project saved"
        elif isinstance(event, ProjectClosed):
            message = "Project closed"
        elif isinstance(event, StudyStarted):
            message = f"Study started: {p.get('study_type',p.get('study_id','study'))}"
        elif isinstance(event, StudyCompleted):
            message = f"Study completed: {p.get('study_type',p.get('study_id','study'))}"
        elif isinstance(event, StudyFailed):
            message = f"Study failed: {p.get('study_type',p.get('study_id','study'))}"
        elif isinstance(event, StudyCancelled):
            message = f"Study cancelled: {p.get('study_type',p.get('study_id','study'))}"
        elif isinstance(event, TopologyChanged):
            message = f"Topology changed: {p.get('operation','updated')}"
        elif isinstance(event, NetworkChanged):
            message = f"Network changed: {p.get('operation','updated')}"
        else:
            message = event_type
        suffix_parts: list[str] = []
        if identity:
            suffix_parts.append(f"identity={identity}")
        source = next((
            str(p.get(key)).strip()
            for key in ("source", "producer", "subsystem", "service")
            if isinstance(p.get(key), str) and p.get(key).strip()
        ), None)
        if source:
            suffix_parts.append(f"source={source}")
        command_id = p.get("command_id")
        if isinstance(command_id, str) and command_id.strip():
            suffix_parts.append(f"command={command_id.strip()}")
        correlation_id = getattr(event, "correlation_id", None)
        if correlation_id is not None:
            suffix_parts.append(f"correlation={correlation_id}")
        causation_id = getattr(event, "causation_id", None)
        if causation_id is not None:
            suffix_parts.append(f"causation={causation_id}")
        suffix = f" [{'; '.join(suffix_parts)}]" if suffix_parts else ""
        return f"{timestamp} | {severity:<8} | {event_type} | {message}{suffix}"
__all__=["ApplicationEventMessagesProjection"]
