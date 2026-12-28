# ============================================================
# GridForge V2 — Project Hierarchy Projection
# ============================================================
# Author: Subhendu Mishra
# ============================================================

from __future__ import annotations

from collections.abc import Mapping

from core.application.events import ProjectClosed, ProjectLoaded


class ProjectHierarchyProjection:
    """Project Application workspace state into the Project Explorer panel."""

    event_types = (ProjectLoaded, ProjectClosed)

    def __init__(self, *, adapter, panel, application=None) -> None:
        if adapter is None or not callable(getattr(adapter, "subscribe", None)):
            raise TypeError("adapter must provide subscribe().")
        if not callable(getattr(adapter, "unsubscribe", None)):
            raise TypeError("adapter must provide unsubscribe().")
        if panel is None or not callable(getattr(panel, "set_hierarchy", None)):
            raise TypeError("panel must provide set_hierarchy().")
        self._adapter = adapter
        self._panel = panel
        self._application = application
        self._disposed = False
        self._observed_project_scope = self._active_project_scope()
        adapter.subscribe(self._on_workspace_changed)
        self.refresh_from_state()

    def _active_project_scope(self):
        """Return the active Application project identity and activation generation."""
        if self._application is None:
            return None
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

    def _observe_project_scope(self, scope) -> None:
        if scope == self._observed_project_scope:
            return
        self._observed_project_scope = scope
        # Clear the previous project's hierarchy before validating the event
        # that may have triggered this observation.
        self._panel.clear_hierarchy()

    def refresh(self, event) -> None:
        if self._disposed:
            return
        scope = self._active_project_scope()
        if self._application is not None:
            self._observe_project_scope(scope)
        if isinstance(event, ProjectClosed):
            if self._application is not None and scope is not None:
                return
            self._panel.clear_hierarchy()
            return
        if self._application is not None:
            payload = getattr(event, "payload", None)
            if (
                scope is None
                or not isinstance(payload, Mapping)
                or not isinstance(payload.get("project_id"), str)
                or not payload.get("project_id", "").strip()
                or payload.get("project_id", "").strip() != scope[0]
                or isinstance(payload.get("activation_generation"), bool)
                or not isinstance(payload.get("activation_generation"), int)
                or payload.get("activation_generation") != scope[1]
            ):
                return
        self.refresh_from_state()

    def refresh_from_state(self) -> None:
        if self._disposed:
            return
        scope = self._active_project_scope()
        if self._application is not None:
            self._observe_project_scope(scope)
        state = self._adapter.state
        state_project_id = getattr(getattr(state, "project", None), "project_id", None)
        if scope is not None and (
            not isinstance(state_project_id, str)
            or not state_project_id.strip()
            or state_project_id.strip() != scope[0]
        ):
            return
        if self._application is not None and scope is None:
            self._panel.clear_hierarchy()
            return
        hierarchy = self._hierarchy(state, expected_scope=scope)
        if self._disposed:
            return
        if self._application is not None and self._active_project_scope() != scope:
            return
        self._panel.set_hierarchy(hierarchy)

    def _on_workspace_changed(self, change) -> None:
        if self._disposed:
            return
        # Workspace notifications are snapshots. Ignore an older notification
        # if a newer transition has already become authoritative.
        if getattr(change, "state", None) is not self._adapter.state:
            return
        scope = self._active_project_scope()
        if self._application is not None:
            self._observe_project_scope(scope)
            if scope is None:
                self._panel.clear_hierarchy()
                return
            change_project_id = getattr(
                getattr(change.state, "project", None), "project_id", None
            )
            if (
                not isinstance(change_project_id, str)
                or not change_project_id.strip()
                or change_project_id.strip() != scope[0]
            ):
                return
        hierarchy = self._hierarchy(change.state, expected_scope=scope)
        if self._disposed or getattr(change, "state", None) is not self._adapter.state:
            return
        if self._application is not None and self._active_project_scope() != scope:
            return
        self._panel.set_hierarchy(hierarchy)

    def _hierarchy(self, state, *, expected_scope=None):
        project = getattr(state, "project", None)
        document = getattr(state, "document", None)
        if project is None:
            return None
        # Never combine a stale workspace snapshot with the live network from
        # a different Application project.
        lifecycle = getattr(self._application, "project_lifecycle", None)
        context = getattr(lifecycle, "context", None)
        if lifecycle is not None:
            context_project_id = getattr(context, "project_id", None)
            hierarchy_project_id = getattr(project, "project_id", None)
            if (
                expected_scope is None
                or context is None
                or not isinstance(context_project_id, str)
                or context_project_id.strip() != expected_scope[0]
                or not isinstance(hierarchy_project_id, str)
                or not hierarchy_project_id.strip()
                or hierarchy_project_id.strip() != expected_scope[0]
                or self._active_project_scope() != expected_scope
            ):
                return None
        # Project Explorer represents the complete registered document
        # collection, not only the currently active document. Each row carries
        # the project activation that owns it so a delayed click cannot target
        # a same-named document in a replacement project.
        lifecycle_generation = expected_scope[1] if expected_scope is not None else None
        lifecycle_project_id = expected_scope[0] if expected_scope is not None else None
        document_items = ()
        document_manager = getattr(self._adapter, "documents", None)
        documents_reader = getattr(document_manager, "documents", None)
        if callable(documents_reader):
            document_items = tuple(
                item for item in documents_reader()
                if isinstance(getattr(item, "document_id", None), str)
                and getattr(item, "project_id", None) in (None, lifecycle_project_id)
            )
        if not document_items and document is not None:
            document_items = (document,)
        documents = tuple({
            "id": str(item.document_id),
            "name": str(item.name),
            "type": str(item.document_type),
            "project_id": lifecycle_project_id,
            "activation_generation": lifecycle_generation,
            "active": str(item.document_id) == str(getattr(state, "active_document_id", "")),
        } for item in document_items)
        network_elements = ()
        if self._application is not None and callable(getattr(self._application, "read_network", None)):
            try:
                network = self._application.read_network()
                elements = tuple(network.elements)
                identity_counts: dict[str, int] = {}
                for element in elements:
                    object_id = getattr(element, "object_id", None)
                    if isinstance(object_id, str) and object_id.strip():
                        identity_counts[object_id] = identity_counts.get(object_id, 0) + 1
                network_elements = tuple({
                    "id": element.object_id,
                    "name": str(element.labels.get("name") or element.object_id),
                    "type": str(element.element_type),
                } for element in elements
                    if isinstance(getattr(element, "object_id", None), str)
                    and identity_counts.get(getattr(element, "object_id")) == 1)
            except RuntimeError:
                network_elements = ()
        if lifecycle is not None and self._active_project_scope() != expected_scope:
            return None
        return {
            "project": {
                "id": str(project.project_id),
                "name": str(project.name),
                "documents": documents,
            },
            "workspace_id": state.workspace_id,
            "view_id": state.view_id,
            "network_elements": network_elements,
        }

    def dispose(self) -> None:
        if self._disposed:
            return
        self._adapter.unsubscribe(self._on_workspace_changed)
        unbind_selection = getattr(self._panel, "unbind_selection_manager", None)
        if callable(unbind_selection):
            unbind_selection()
        self._panel.clear_hierarchy()
        self._disposed = True


__all__ = ["ProjectHierarchyProjection"]
