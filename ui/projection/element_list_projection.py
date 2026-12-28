# ============================================================
# GridForge V2 — Element List Projection
# ============================================================
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.application.events import (
    ElementCreated,
    ElementRemoved,
    ElementUpdated,
    NetworkChanged,
    ProjectClosed,
    ProjectLoaded,
    TopologyChanged,
)


class ElementListProjection:
    """Project the Application network read model into the Element List panel."""

    event_types = (
        ElementCreated,
        ElementUpdated,
        ElementRemoved,
        NetworkChanged,
        TopologyChanged,
        ProjectLoaded,
        ProjectClosed,
    )

    def __init__(self, *, application: Any, panel: Any) -> None:
        if application is None or not callable(getattr(application, "read_network", None)):
            raise TypeError("application must provide read_network().")
        if panel is None or not callable(getattr(panel, "set_rows", None)):
            raise TypeError("panel must provide set_rows().")
        self._application = application
        self._panel = panel
        self._disposed = False
        self._rows: tuple[dict[str, Any], ...] = ()
        self._observed_project_scope: tuple[str, int] | None = None
        self._project_scope_initialized = False

    @property
    def rows(self) -> tuple[dict[str, str], ...]:
        return self._rows

    def _active_project_scope(self) -> tuple[str, int] | None:
        """Capture the active project identity before projecting live inventory."""
        try:
            lifecycle = self._application.project_lifecycle
            context = lifecycle.context
            generation = lifecycle.activation_generation
            project_id = getattr(context, "project_id", None)
            if (
                lifecycle.state != "ACTIVE"
                or not lifecycle.has_project
                or context is None
                or not isinstance(project_id, str)
                or not project_id.strip()
                or isinstance(generation, bool)
                or not isinstance(generation, int)
                or generation < 1
            ):
                return None
            return project_id.strip(), generation
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return None

    def refresh(self, event: Any = None) -> None:
        if self._disposed:
            return
        project_scope = self._active_project_scope()
        if (
            not self._project_scope_initialized
            or project_scope != self._observed_project_scope
        ):
            self._project_scope_initialized = True
            self._observed_project_scope = project_scope
            # Clear immediately on activation change, before inspecting event
            # provenance or reading the replacement project's inventory.
            self._rows = ()
            self._panel.set_rows(self._rows)

        # A delayed close event must not clear the inventory of a newly
        # activated project. Conversely, no live inventory survives a close.
        if isinstance(event, ProjectClosed):
            if project_scope is not None:
                return
            self._rows = ()
            self._panel.set_rows(self._rows)
            return
        if event is not None:
            payload = getattr(event, "payload", None)
            if project_scope is None or not isinstance(payload, Mapping):
                return
            event_project_id = payload.get("project_id")
            event_generation = payload.get("activation_generation")
            if (
                not isinstance(event_project_id, str)
                or not event_project_id.strip()
                or event_project_id.strip() != project_scope[0]
                or isinstance(event_generation, bool)
                or not isinstance(event_generation, int)
                or event_generation != project_scope[1]
            ):
                return
        if project_scope is None:
            self._rows = ()
            self._panel.set_rows(self._rows)
            return

        network = self._application.read_network()
        elements = tuple(getattr(network, "elements", ()))
        identity_counts: dict[str, int] = {}
        for element in elements:
            object_id = getattr(element, "object_id", None)
            if isinstance(object_id, str) and object_id.strip():
                identity_counts[object_id] = identity_counts.get(object_id, 0) + 1
        # Do not expose duplicate IDs as separate clickable rows: navigation
        # cannot safely disambiguate them using an unqualified object ID.
        presentation = getattr(self._application, "presentation", None)
        document_id = getattr(presentation, "document_id", None)
        document_project_id = getattr(presentation, "project_id", None)
        if (
            not isinstance(document_id, str) or not document_id.strip()
            or document_project_id not in (None, project_scope[0])
        ):
            self._rows = ()
            self._panel.set_rows(self._rows)
            return
        rows = tuple(
            {
                **self._row(element),
                "document_id": document_id,
                "project_id": project_scope[0],
                "activation_generation": project_scope[1],
            }
            for element in elements
            if isinstance(getattr(element, "object_id", None), str)
            and identity_counts.get(getattr(element, "object_id")) == 1
        )
        if self._disposed or self._active_project_scope() != project_scope:
            return
        self._rows = rows
        self._panel.set_rows(self._rows)

    @staticmethod
    def _row(element: Any) -> dict[str, str]:
        labels = getattr(element, "labels", {})
        name = labels.get("name") if hasattr(labels, "get") else None
        if name is None or not str(name).strip():
            name = labels.get("type") if hasattr(labels, "get") else None
        if name is None or not str(name).strip():
            name = getattr(element, "element_type", "element")
        attributes = getattr(element, "attributes", {})
        nominal_voltage = None
        status = None
        in_service = None
        if hasattr(attributes, "get"):
            nominal_voltage = attributes.get("nominal_voltage", attributes.get("nominalVoltage"))
            status = attributes.get("status")
            in_service = attributes.get("in_service")
        if nominal_voltage is None and hasattr(labels, "get"):
            nominal_voltage = labels.get("nominal_voltage", labels.get("nominalVoltage"))
        if status is None and hasattr(labels, "get"):
            status = labels.get("status")
        if status is None and in_service is not None:
            status = "In Service" if bool(in_service) else "Out of Service"
        return {
            "id": str(element.object_id),
            "type": str(element.element_type),
            "name": str(name),
            "nominal_voltage": "" if nominal_voltage is None else str(nominal_voltage),
            "status": "Unknown" if status is None else str(status),
        }

    def dispose(self) -> None:
        if self._disposed:
            return
        self._panel.set_rows(())
        self._rows = ()
        self._disposed = True


__all__ = ["ElementListProjection"]
