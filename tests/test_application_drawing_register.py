from __future__ import annotations

from threading import RLock
from types import SimpleNamespace

import pytest

from core.application.application import Application
from core.application.command_manager import CommandManager
from core.application.drawing_register import DrawingRegisterSnapshot, DrawingRevision
from core.application.event_bus import ApplicationEventBus
from core.application.errors import ExecutionError
from core.application.revision_service import RevisionService


def _application():
    app = Application.__new__(Application)
    app._execution_lock = RLock()
    app._commit_state_lock = RLock()
    app._commit_in_flight = False
    app._save_in_progress = False
    app._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
        has_project=True,
        state="ACTIVE",
    )
    app._drawing_register_snapshot = DrawingRegisterSnapshot("project-1")
    app._revision_service = RevisionService()
    app._event_bus = ApplicationEventBus()
    app._validation_service = None
    manager = CommandManager(context=SimpleNamespace(network=None))
    for command_type, handler in app._drawing_register_handler_factory(manager).items():
        manager.register_handler(command_type, handler)
    app._command_manager = manager
    manager.set_pre_commit_hook(app._coordinate_pre_commit)
    return app


def _revision(revision="A"):
    return DrawingRevision(
        revision=revision,
        title="Main Single Line Diagram",
        discipline="Electrical",
        status="DRAFT",
        sheet_size="A3",
        scale="NTS",
    )


def test_application_creates_project_scoped_drawing_record():
    app = _application()

    result = app.create_drawing_record(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision(),
    )

    assert result == app.drawing_register
    assert result.project_id == "project-1"
    assert result.records[0].drawing_type == "SLD"


def test_application_appends_revision_without_replacing_history():
    app = _application()
    app.create_drawing_record(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision("A"),
    )

    result = app.append_drawing_revision("sld-1", _revision("B"))

    assert [item.revision for item in result.records[0].revisions] == ["A", "B"]


def test_application_rejects_drawing_mutation_without_active_project():
    app = _application()
    app._project_lifecycle.context = None

    with pytest.raises(ExecutionError) as error:
        app.create_drawing_record(
            drawing_id="sld-1",
            drawing_type="SLD",
            drawing_number="EL-SLD-001",
            initial_revision=_revision(),
        )
    assert isinstance(error.value.cause, RuntimeError)
    assert "active project is required" in str(error.value.cause).lower()


def test_application_rejects_drawing_mutation_during_save_or_commit():
    app = _application()
    app._save_in_progress = True

    with pytest.raises(ExecutionError) as error:
        app.create_drawing_record(
            drawing_id="sld-1",
            drawing_type="SLD",
            drawing_number="EL-SLD-001",
            initial_revision=_revision(),
        )
    assert isinstance(error.value.cause, RuntimeError)
    assert "persistence is in progress" in str(error.value.cause)


def test_drawing_register_create_participates_in_undo_and_redo():
    app = _application()

    created = app.create_drawing_record(
        drawing_id="sld-undo",
        drawing_type="SLD",
        drawing_number="EL-SLD-UNDO",
        initial_revision=_revision("A"),
    )

    assert app.can_undo()
    app.undo()
    assert app.drawing_register.records == ()
    assert app.can_redo()

    app.redo()
    restored = app.drawing_register
    assert restored == created
    assert restored.records[0].drawing_id == "sld-undo"


def test_drawing_register_revision_undo_and_redo_restore_exact_snapshots():
    app = _application()
    before = app.create_drawing_record(
        drawing_id="sld-revision",
        drawing_type="SLD",
        drawing_number="EL-SLD-REV",
        initial_revision=_revision("A"),
    )
    after = app.append_drawing_revision("sld-revision", _revision("B"))

    app.undo()
    assert app.drawing_register == before

    app.redo()
    assert app.drawing_register == after
    assert [item.revision for item in app.drawing_register.records[0].revisions] == ["A", "B"]


def test_drawing_register_command_failure_rolls_back_snapshot():
    app = _application()
    before = app.drawing_register

    def fail_pre_commit(command, result, transaction):
        raise RuntimeError("injected pre-commit failure")

    app._command_manager.set_pre_commit_hook(fail_pre_commit)
    with pytest.raises(Exception, match="Command execution failed"):
        app.create_drawing_record(
            drawing_id="sld-rollback",
            drawing_type="SLD",
            drawing_number="EL-SLD-ROLLBACK",
            initial_revision=_revision("A"),
        )

    assert app.drawing_register == before
    assert not app.can_undo()
