# ============================================================
# GridForge V2 — Project Workspace Lifecycle
# Author: Subhendu Mishra
# ============================================================
"""UI-only lifecycle boundary between project identity and workspace state."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import uuid4

from .document import Document
from .document_manager import DocumentManager
from .project import Project
from .view_manager import ViewManager, ViewRecord
from .workspace_controller import WorkspaceController
from .workspace_layout import WorkspaceLayout


@dataclass(frozen=True, slots=True)
class ProjectWorkspaceState:
    project: Project | None
    document: Document | None
    active_document_id: str | None
    workspace_id: str | None
    view_id: str | None


@dataclass(frozen=True, slots=True)
class _WorkspaceTransitionSnapshot:
    project: Project | None
    documents: tuple[Document, ...]
    dirty_document_ids: tuple[str, ...]
    active_document_id: str | None
    views: tuple[ViewRecord, ...]
    active_view_id: str | None
    workspace_id: str | None
    workspace_state: object | None
    realized_layout: WorkspaceLayout | None
    focused_area_id: str | None
    maximized_area_id: str | None


class ProjectWorkspaceLifecycle:
    """Coordinate canonical UI project/document/view/workspace transitions."""

    def __init__(self, workspace_controller: WorkspaceController) -> None:
        if not isinstance(workspace_controller, WorkspaceController):
            raise TypeError("workspace_controller must be a WorkspaceController.")
        self._workspace_controller = workspace_controller
        self._documents = DocumentManager()
        self._views = ViewManager()
        self._project: Project | None = None

    @property
    def project(self) -> Project | None: return self._project
    @property
    def document(self) -> Document | None: return self._documents.active_document
    @property
    def active_view(self) -> ViewRecord | None: return self._views.active_view
    @property
    def documents(self) -> DocumentManager: return self._documents
    @property
    def views(self) -> ViewManager: return self._views
    @property
    def workspace_controller(self) -> WorkspaceController: return self._workspace_controller
    @property
    def state(self) -> ProjectWorkspaceState:
        document = self._documents.active_document
        view = self._views.active_view
        return ProjectWorkspaceState(
            project=self._project,
            document=document,
            active_document_id=self._documents.active_document_id,
            workspace_id=self._workspace_controller.active_workspace_id,
            view_id=view.view_id if view is not None else None,
        )

    def new_project(
        self,
        project: Project,
        *,
        document: Document | None = None,
        document_type: str = "sld",
        document_name: str = "Untitled",
        workspace_id: str | None = None,
        activate_workspace: bool = True,
    ) -> ProjectWorkspaceState:
        if not isinstance(project, Project): raise TypeError("project must be a Project.")
        if document is not None and not isinstance(document, Document): raise TypeError("document must be a Document or None.")
        if not document_type or not document_name: raise ValueError("document_type and document_name must not be empty.")
        if document is not None and document.project_id not in (None, project.project_id): raise ValueError("document belongs to a different project.")
        snapshot = self._capture_transition_snapshot()
        try:
            self._clear_active_presentation()
            self._project = project
            if document is None:
                document = Document(
                    document_id=str(uuid4()),
                    project_id=project.project_id,
                    document_type=document_type,
                    name=document_name,
                )
            self.register_document(document)
            if activate_workspace:
                self._activate_workspace(workspace_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def open_project(
        self,
        project: Project,
        *,
        document: Document | None = None,
        workspace_id: str | None = None,
        activate_workspace: bool = True,
    ) -> ProjectWorkspaceState:
        if not isinstance(project, Project): raise TypeError("project must be a Project.")
        if document is not None and not isinstance(document, Document): raise TypeError("document must be a Document or None.")
        if document is not None and document.project_id not in (None, project.project_id): raise ValueError("document belongs to a different project.")
        snapshot = self._capture_transition_snapshot()
        try:
            self._clear_active_presentation()
            self._project = project
            if document is not None:
                self.register_document(document)
            if activate_workspace:
                self._activate_workspace(workspace_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def close_project(self) -> ProjectWorkspaceState:
        snapshot = self._capture_transition_snapshot()
        try:
            self._clear_active_presentation()
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def close_document(self) -> ProjectWorkspaceState:
        document = self._documents.active_document
        if document is not None: self.remove_document(document.document_id)
        return self.state

    def activate_document(self, document: Document) -> ProjectWorkspaceState:
        if not isinstance(document, Document): raise TypeError("document must be a Document.")
        if self._project is None: raise RuntimeError("Cannot activate a document without an active project.")
        if document.project_id not in (None, self._project.project_id): raise ValueError("document belongs to a different project.")
        existing = self._documents.get(document.document_id)
        if existing is not None:
            return self.activate_document_id(document.document_id)

        # Registration can make the new document active immediately. Keep the
        # view registry synchronized within the same rollback boundary so the
        # previous document's view is never left active by itself.
        snapshot = self._capture_transition_snapshot()
        try:
            self._documents.register(document)
            # register() only auto-activates when the collection was empty.
            # This API explicitly activates the supplied document, so update
            # the document registry before selecting its corresponding view.
            self._documents.activate(document.document_id)
            self._activate_document_view(document.document_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def activate_document_id(self, document_id: str) -> ProjectWorkspaceState:
        if self._project is None:
            raise RuntimeError("Cannot activate a document without an active project.")
        document = self._documents.require(document_id)
        if document.project_id not in (None, self._project.project_id):
            raise ValueError("document belongs to a different project.")
        snapshot = self._capture_transition_snapshot()
        try:
            self._documents.activate(document_id)
            self._activate_document_view(document_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def activate_view(self, view_id: str) -> ProjectWorkspaceState:
        """Activate a view together with its owning document as one transition."""
        if self._project is None:
            raise RuntimeError("Cannot activate a view without an active project.")
        view = self._views.require(view_id)
        document = self._documents.require(view.document_id)
        if document.project_id not in (None, self._project.project_id):
            raise ValueError("view belongs to a document in a different project.")
        if (
            not isinstance(document.document_type, str)
            or not isinstance(view.view_type, str)
            or view.view_type.strip().lower()
            != document.document_type.strip().lower()
        ):
            raise ValueError(
                "view_type must match the owning document's document_type."
            )

        snapshot = self._capture_transition_snapshot()
        try:
            self._documents.activate(document.document_id)
            self._views.activate(view.view_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def register_document(self, document: Document) -> ProjectWorkspaceState:
        """Register a document without stealing focus from an existing document."""
        if not isinstance(document, Document):
            raise TypeError("document must be a Document.")
        if self._project is None:
            raise RuntimeError("Cannot register a document without an active project.")
        if document.project_id not in (None, self._project.project_id):
            raise ValueError("document belongs to a different project.")
        if not isinstance(document.document_type, str) or not document.document_type.strip():
            raise ValueError("document_type must be a non-empty string.")

        previous_active_document_id = self._documents.active_document_id
        snapshot = self._capture_transition_snapshot()
        try:
            self._documents.register(document)
            if previous_active_document_id is None:
                self._activate_document_view(document.document_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def create_document(
        self,
        document_type: str,
        *,
        name: str = "Untitled",
        document_id: str | None = None,
        factory=None,
    ) -> Document:
        if self._project is None:
            raise RuntimeError("Cannot create a document without an active project.")
        if not document_type or not str(document_type).strip():
            raise ValueError("document_type must not be empty.")
        document_id = document_id or str(uuid4())
        document = (
            factory(document_id, self._project.project_id, name)
            if callable(factory)
            else Document(
                document_id=document_id,
                project_id=self._project.project_id,
                document_type=document_type,
                name=name,
            )
        )
        if not isinstance(document, Document):
            raise TypeError("document factory must return a Document.")
        if document.document_id != document_id:
            raise ValueError("document factory must preserve the requested document_id.")
        if (
            not isinstance(document.document_type, str)
            or document.document_type.strip().lower()
            != str(document_type).strip().lower()
        ):
            raise ValueError(
                "document factory must preserve the requested document_type."
            )
        if document.project_id not in (None, self._project.project_id):
            raise ValueError("document factory returned a document for a different project.")

        previous_active_document_id = self._documents.active_document_id
        snapshot = self._capture_transition_snapshot()
        try:
            self._documents.register(document)
            # Registration activates the first document automatically. Keep
            # the view registry aligned only when that registration actually
            # changes the active document; adding a background tab must not
            # disturb the currently displayed SLD view.
            if previous_active_document_id is None:
                self._activate_document_view(document.document_id)
            return document
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def remove_document(self, document_id: str) -> Document:
        if self._documents.get(document_id) is None:
            raise KeyError(document_id)
        snapshot = self._capture_transition_snapshot()
        try:
            self._remove_document_views(document_id)
            removed = self._documents.unregister(document_id)
            active_document_id = self._documents.active_document_id
            if active_document_id is None:
                self._views.deactivate()
            else:
                self._activate_document_view(active_document_id)
            return removed
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def replace_document(self, document: Document) -> ProjectWorkspaceState:
        if not isinstance(document, Document): raise TypeError("document must be a Document.")
        if self._project is None: raise RuntimeError("Cannot replace a document without an active project.")
        if document.project_id not in (None, self._project.project_id): raise ValueError("document belongs to a different project.")
        existing = self._documents.get(document.document_id)
        if existing is not None:
            attached_views = self._views.views_for_document(document.document_id)
            incompatible_views = tuple(
                view.view_id
                for view in attached_views
                if (
                    not isinstance(document.document_type, str)
                    or view.view_type.strip().lower()
                    != document.document_type.strip().lower()
                )
            )
            if incompatible_views:
                raise ValueError(
                    "Replacement document type is incompatible with its "
                    f"registered views: {', '.join(incompatible_views)}"
                )
        was_active = (
            existing is not None
            and self._documents.active_document_id == document.document_id
        )
        snapshot = self._capture_transition_snapshot()
        try:
            if existing is None:
                self._documents.register(document)
                self._documents.activate(document.document_id)
                self._activate_document_view(document.document_id)
            else:
                self._documents.replace(document)
                if was_active:
                    # Keep the coordinator's canonical active-document provider
                    # resolving to the replacement while preserving the active
                    # tab/view identity. Inactive replacements must not switch tabs.
                    self._documents.activate(document.document_id)
                    self._activate_document_view(document.document_id)
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def add_view(self, view: ViewRecord) -> ProjectWorkspaceState:
        if not isinstance(view, ViewRecord):
            raise TypeError("view must be a ViewRecord.")
        document = self._documents.get(view.document_id)
        if document is None:
            raise KeyError(f"Document does not exist: {view.document_id}")
        if not isinstance(view.view_id, str) or not view.view_id.strip():
            raise ValueError("view_id must be a non-empty string.")
        if not isinstance(view.view_type, str) or not view.view_type.strip():
            raise ValueError("view_type must be a non-empty string.")
        if view.view_type.strip().lower() != document.document_type.strip().lower():
            raise ValueError(
                "view_type must match the owning document's document_type."
            )

        snapshot = self._capture_transition_snapshot()
        try:
            self._views.register(view)
            if self._documents.active_document_id == view.document_id:
                self._views.activate(view.view_id)
            elif snapshot.active_view_id is not None:
                # Registering the first view for an inactive document must
                # not steal the visible workspace from the active document.
                self._views.activate(snapshot.active_view_id)
            else:
                self._views.deactivate()
            return self.state
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def remove_view(self, view_id: str) -> ViewRecord:
        """Remove one logical view without changing another document's focus."""
        view = self._views.get(view_id)
        if view is None:
            raise KeyError(view_id)

        snapshot = self._capture_transition_snapshot()
        try:
            removed = self._views.unregister(view_id)
            if self._documents.active_document_id == removed.document_id:
                # Keep the active document's remaining view selected. If it
                # has no views, leave the workspace view inactive rather than
                # exposing a view owned by another document.
                self._activate_document_view(removed.document_id)
            elif snapshot.active_view_id is not None:
                # Removing a background view must not disturb current focus.
                self._views.activate(snapshot.active_view_id)
            else:
                self._views.deactivate()
            return removed
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise

    def _activate_document_view(self, document_id: str) -> None:
        """Keep the active view scoped to the document selected by the registry."""
        views = self._views.views_for_document(document_id)
        if views:
            self._views.activate(views[0].view_id)
        else:
            self._views.deactivate()

    def _remove_document_views(self, document_id: str) -> None:
        for view in self._views.views_for_document(document_id):
            self._views.unregister(view.view_id)

    def _activate_workspace(self, workspace_id: str | None) -> None:
        if workspace_id is None:
            self._workspace_controller.activate_default()
        else:
            self._workspace_controller.activate(workspace_id)

    def _clear_active_presentation(self) -> None:
        self._views.clear()
        self._documents.clear()
        self._workspace_controller.deactivate()
        self._project = None

    def _capture_transition_snapshot(self) -> _WorkspaceTransitionSnapshot:
        return _WorkspaceTransitionSnapshot(
            project=self._project,
            documents=tuple(self._documents.documents()),
            dirty_document_ids=self._documents.dirty_document_ids,
            active_document_id=self._documents.active_document_id,
            views=tuple(self._views.views()),
            active_view_id=self._views.active_view_id,
            workspace_id=self._workspace_controller.active_workspace_id,
            workspace_state=self._workspace_controller.state,
            realized_layout=self._workspace_controller.realized_layout,
            focused_area_id=self._workspace_controller.realizer.focused_area_id,
            maximized_area_id=getattr(
                self._workspace_controller.realizer.editor_host,
                "maximized_area_id",
                None,
            ),
        )

    def _restore_transition_snapshot(self, snapshot: _WorkspaceTransitionSnapshot) -> None:
        """Attempt every independent restoration step and report all failures."""
        failures: list[tuple[str, BaseException]] = []

        def attempt(label: str, operation) -> None:
            try:
                operation()
            except Exception as exc:
                failures.append((label, exc))

        # Deactivation can fail in the view realization layer. Do not let that
        # prevent restoration of the authoritative logical project/documents/views.
        attempt("workspace deactivation", self._workspace_controller.deactivate)
        attempt("document collection clear", self._documents.clear)
        attempt("view collection clear", self._views.clear)
        self._project = snapshot.project

        for document in snapshot.documents:
            attempt(
                f"document registration {document.document_id!r}",
                lambda document=document: self._documents.register(document),
            )
        # Reconstruct the exact manager-owned dirty projection. Document.modified
        # covers object edits, but not every workspace-owned reason (for example
        # document ordering); registration can also reintroduce object dirty flags.
        for document in tuple(self._documents.documents()):
            attempt(
                f"document dirty-state reset {document.document_id!r}",
                lambda document=document: self._documents.mark_clean(document.document_id),
            )
        for document_id in snapshot.dirty_document_ids:
            attempt(
                f"document dirty-state restoration {document_id!r}",
                lambda document_id=document_id: self._documents.mark_dirty(document_id),
            )

        if snapshot.active_document_id is not None:
            attempt(
                f"active document restoration {snapshot.active_document_id!r}",
                lambda: self._documents.activate(snapshot.active_document_id),
            )

        for view in snapshot.views:
            attempt(
                f"view registration {view.view_id!r}",
                lambda view=view: self._views.register(view),
            )
        if snapshot.active_view_id is not None:
            attempt(
                f"active view restoration {snapshot.active_view_id!r}",
                lambda: self._views.activate(snapshot.active_view_id),
            )

        if snapshot.workspace_id is not None:
            restored_workspace = None

            def activate_previous_workspace() -> None:
                nonlocal restored_workspace
                restored_workspace = self._workspace_controller.activate(snapshot.workspace_id)

            attempt("previous workspace activation", activate_previous_workspace)
            if (
                restored_workspace is not None
                and snapshot.workspace_state is not None
                and restored_workspace != snapshot.workspace_state
            ):
                attempt(
                    "previous workspace layout restoration",
                    lambda: self._workspace_controller.apply_layout(snapshot.workspace_state.layout),
                )
            attempt(
                "previous focused Area restoration",
                lambda: self._workspace_controller.realizer.restore_focus(snapshot.focused_area_id),
            )
            attempt(
                "previous maximized Area restoration",
                lambda: self._workspace_controller.realizer.restore_maximized_area(snapshot.maximized_area_id),
            )
        elif snapshot.realized_layout is not None:
            failures.append((
                "snapshot consistency",
                RuntimeError(
                    "Workspace snapshot is inconsistent: realized layout exists without an active workspace."
                ),
            ))

        if failures:
            summary = "; ".join(f"{label}: {error!r}" for label, error in failures)
            error = RuntimeError(
                "Workspace transition rollback was incomplete; "
                f"{len(failures)} restoration step(s) failed. {summary}"
            )
            add_note = getattr(error, "add_note", None)
            if callable(add_note):
                for label, cause in failures:
                    add_note(f"{label} failed: {cause!r}")
            raise error from failures[0][1]

    def restore_last_state(self, snapshot: _WorkspaceTransitionSnapshot) -> None:
        """Public Application-facing rollback primitive for coordinated transitions."""
        if not isinstance(snapshot, _WorkspaceTransitionSnapshot):
            raise TypeError("snapshot must be a workspace transition snapshot.")
        self._restore_transition_snapshot(snapshot)

    def capture_transition_state(self) -> object:
        """Capture presentation state for the Application lifecycle transaction."""
        return self._capture_transition_snapshot()

    def activate_project_transition(
        self,
        project: Project,
        *,
        document: Document,
        workspace_id: str | None = None,
        activate_workspace: bool = True,
        open_existing: bool = False,
    ) -> object:
        """Install a project presentation and return a rollback callback."""
        snapshot = self._capture_transition_snapshot()
        try:
            if open_existing:
                state = self.open_project(
                    project,
                    document=document,
                    workspace_id=workspace_id,
                    activate_workspace=activate_workspace,
                )
            else:
                state = self.new_project(
                    project,
                    document=document,
                    workspace_id=workspace_id,
                    activate_workspace=activate_workspace,
                )
            if state.document is not None and state.document.document_type == "sld" and self.active_view is None:
                self.add_view(
                    ViewRecord(
                        view_id=f"{state.document.document_id}:sld",
                        document_id=state.document.document_id,
                        view_type="sld",
                    )
                )
            return lambda: self._restore_transition_snapshot(snapshot)
        except BaseException:
            self._restore_transition_snapshot(snapshot)
            raise


__all__ = ["ProjectWorkspaceLifecycle", "ProjectWorkspaceState"]
