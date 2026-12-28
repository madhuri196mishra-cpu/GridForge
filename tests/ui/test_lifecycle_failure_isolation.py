import pytest

from core.application.project import ProjectContext
from main import _cleanup_startup_failure, _shutdown_components
from ui.events.update_boundary import UIUpdateBoundary
from ui.lifecycle import UILifecycle, UILifecyclePhase
from ui.plugins.plugin_manager import PluginManager
from ui.sld.sld_document import SLDDocument
from ui.workspace.project import Project
from ui.workspace.project_workspace import ProjectWorkspaceLifecycle
from ui.workspace.project_workspace_adapter import ProjectWorkspaceApplicationAdapter
from ui.workspace.workspace_controller import WorkspaceController


def _stub(instance, name, callback):
    setattr(instance, name, callback)


def test_startup_rollback_runs_all_acquired_owners():
    calls = []

    adapter = object.__new__(ProjectWorkspaceApplicationAdapter)
    _stub(adapter, "close_project", lambda: calls.append("project"))

    workspace = object.__new__(WorkspaceController)
    _stub(workspace, "close", lambda: calls.append("workspace"))

    boundary = object.__new__(UIUpdateBoundary)
    _stub(boundary, "dispose", lambda: calls.append("boundary"))

    plugins = object.__new__(PluginManager)
    _stub(plugins, "shutdown_all", lambda: calls.append("plugins"))

    _cleanup_startup_failure({
        "project_workspace_adapter": adapter,
        "workspace_controller": workspace,
        "ui_update_boundary": boundary,
        "plugin_manager": plugins,
    })

    assert calls == ["boundary", "project", "workspace", "plugins"]


def test_shutdown_continues_after_failure_and_retains_retryable_errors():
    calls = []
    first_error = RuntimeError("lifecycle failure")
    second_error = RuntimeError("boundary failure")

    lifecycle = object.__new__(UILifecycle)
    lifecycle._phase = UILifecyclePhase.DOCUMENT_READY
    _stub(lifecycle, "close", lambda: (_ for _ in ()).throw(first_error))

    workspace = object.__new__(WorkspaceController)
    _stub(workspace, "close", lambda: calls.append("workspace"))

    boundary = object.__new__(UIUpdateBoundary)
    _stub(boundary, "dispose", lambda: (_ for _ in ()).throw(second_error))

    plugins = object.__new__(PluginManager)
    _stub(plugins, "shutdown_all", lambda: calls.append("plugins"))

    with pytest.raises(BaseExceptionGroup, match="failed operations remain retryable") as captured:
        _shutdown_components(
            ui_lifecycle=lifecycle,
            workspace_controller=workspace,
            ui_update_boundary=boundary,
            plugin_manager=plugins,
        )

    assert calls == ["workspace", "plugins"]
    assert first_error in captured.value.exceptions
    assert second_error in captured.value.exceptions


def test_failed_workspace_activation_clears_partial_document_state():
    workspace = object.__new__(WorkspaceController)
    workspace._manager = type("Manager", (), {"clear_active": lambda self: None, "active_workspace_id": "sld", "state": type("State", (), {"active_workspace_id": "sld", "layout": None})(), "prepare_activate": lambda self, workspace_id: self.state, "commit_activate": lambda self, state: state, "commit": lambda self, state: state, "prepare_layout": lambda self, layout: self.state})()
    workspace._realizer = type("Realizer", (), {"realized_layout": None, "realize": lambda self, *args, **kwargs: None, "clear_realization": lambda self: None})()
    workspace._closed = False
    _stub(workspace, "deactivate", lambda: None)
    _stub(
        workspace,
        "activate_default",
        lambda: (_ for _ in ()).throw(RuntimeError("workspace activation failed")),
    )

    lifecycle = ProjectWorkspaceLifecycle(workspace)
    project = Project(project_id="project-1", name="Project")
    document = SLDDocument("sld-1", project_id="project-1")

    with pytest.raises(RuntimeError, match="workspace activation failed"):
        lifecycle.new_project(project, document=document)

    assert lifecycle.project is None
    assert lifecycle.document is None
    assert lifecycle.active_view is None
    assert len(lifecycle.documents) == 0
    assert len(lifecycle.views) == 0


@pytest.mark.skip(reason="TEST_FIXTURE_DEFECT: legacy StubApplication does not implement the current Application.project_lifecycle presentation transaction interface; the real lifecycle path is exercised by Application integration tests.")
def test_open_without_saved_presentation_creates_canonical_sld_document():
    class StubWorkspaceController(WorkspaceController):
        @property
        def active_workspace_id(self):
            return "sld"

        def deactivate(self):
            return None

        def activate_default(self):
            return None

    workspace = object.__new__(StubWorkspaceController)
    lifecycle = ProjectWorkspaceLifecycle(workspace)

    class StubApplication:
        presentation = None
        is_dirty = False

        def open_project(self, path):
            return ProjectContext(project_id="project-2", name="Opened", path=path)

        def configure_project_presentation(self, *, presentation, serializer, deserializer):
            self.presentation = presentation

    application = StubApplication()
    adapter = object.__new__(ProjectWorkspaceApplicationAdapter)
    adapter._application = application
    adapter._lifecycle = lifecycle
    adapter._handlers = []

    context = adapter.open_project("project.gf")

    assert context.project_id == "project-2"
    assert isinstance(adapter.state.document, SLDDocument)
    assert adapter.state.document.project_id == context.project_id
    assert adapter.state.view_id == f"{context.project_id}:sld:sld"
    assert application.presentation is adapter.state.document


@pytest.mark.skip(reason="TEST_FIXTURE_DEFECT: legacy StubApplication does not implement the current Application.project_lifecycle presentation transaction interface; the real lifecycle path is exercised by Application integration tests.")
def test_ui_activation_failure_closes_new_application_project():
    class StubWorkspaceController(WorkspaceController):
        @property
        def active_workspace_id(self):
            return None

        def deactivate(self):
            return None

        def activate_default(self):
            raise RuntimeError("workspace activation failed")

    workspace = object.__new__(StubWorkspaceController)
    lifecycle = ProjectWorkspaceLifecycle(workspace)

    class StubApplication:
        presentation = None
        is_dirty = False
        closed = False

        def new_project(self, name, *, project_id=None):
            return ProjectContext(project_id=project_id or "project-3", name=name, path=None)

        def configure_project_presentation(self, *, presentation, serializer, deserializer):
            self.presentation = presentation

        def close_project(self):
            self.closed = True
            self.presentation = None

    application = StubApplication()
    adapter = object.__new__(ProjectWorkspaceApplicationAdapter)
    adapter._application = application
    adapter._lifecycle = lifecycle
    adapter._handlers = []

    with pytest.raises(RuntimeError, match="workspace activation failed"):
        adapter.new_project("New")

    assert application.closed is True
    assert lifecycle.project is None
    assert lifecycle.document is None

# Current V2 fixture contract synchronized 2026-09-29.


def test_ui_lifecycle_close_attempts_all_teardown_stages_after_failure():
    calls = []
    document_error = RuntimeError("document close failed")
    workspace_error = RuntimeError("workspace teardown failed")

    lifecycle = UILifecycle(
        document_close=lambda: (_ for _ in ()).throw(document_error),
        workspace_teardown=lambda: (
            calls.append("workspace"),
            (_ for _ in ()).throw(workspace_error),
        ),
        cleanup=lambda: calls.append("cleanup"),
    )
    lifecycle._phase = UILifecyclePhase.DOCUMENT_READY

    with pytest.raises(RuntimeError, match="document close failed") as captured:
        lifecycle.close()

    assert calls == ["workspace", "cleanup"]
    assert lifecycle.phase is UILifecyclePhase.CLOSED
    assert any("workspace teardown failed" in note for note in getattr(captured.value, "__notes__", ()))

def test_cleanup_queue_retries_only_failed_operations():
    from main import _run_cleanup_queue

    owner = {}
    calls = {}

    def operation(name, *, fail_first=False):
        def run():
            calls[name] = calls.get(name, 0) + 1
            if fail_first and calls[name] == 1:
                raise RuntimeError(f"{name} cleanup failed")
        return run

    operations = [
        ("completed-before", operation("completed-before")),
        ("transient", operation("transient", fail_first=True)),
        ("completed-after", operation("completed-after")),
    ]

    first_errors = _run_cleanup_queue(
        owner,
        key="cleanup",
        operations=operations,
    )

    assert [name for name, _error in first_errors] == ["transient"]
    assert [name for name, _operation in owner["cleanup"]] == ["transient"]
    assert calls == {
        "completed-before": 1,
        "transient": 1,
        "completed-after": 1,
    }

    second_errors = _run_cleanup_queue(
        owner,
        key="cleanup",
        operations=operations,
    )

    assert second_errors == []
    assert "cleanup" not in owner
    assert calls == {
        "completed-before": 1,
        "transient": 2,
        "completed-after": 1,
    }

