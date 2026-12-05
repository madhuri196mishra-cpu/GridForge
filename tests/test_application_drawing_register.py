from __future__ import annotations

from threading import RLock
from types import SimpleNamespace

import pytest

from core.application.application import Application
from core.application.drawing_register import DrawingRegisterSnapshot, DrawingRevision


def _application():
    app = Application.__new__(Application)
    app._execution_lock = RLock()
    app._commit_state_lock = RLock()
    app._commit_in_flight = False
    app._save_in_progress = False
    app._project_lifecycle = SimpleNamespace(
        context=SimpleNamespace(project_id="project-1"),
        activation_generation=3,
    )
    app._drawing_register_snapshot = DrawingRegisterSnapshot("project-1")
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

    with pytest.raises(RuntimeError, match="active project is required"):
        app.create_drawing_record(
            drawing_id="sld-1",
            drawing_type="SLD",
            drawing_number="EL-SLD-001",
            initial_revision=_revision(),
        )


def test_application_rejects_drawing_mutation_during_save_or_commit():
    app = _application()
    app._save_in_progress = True

    with pytest.raises(RuntimeError, match="persistence is in progress"):
        app.create_drawing_record(
            drawing_id="sld-1",
            drawing_type="SLD",
            drawing_number="EL-SLD-001",
            initial_revision=_revision(),
        )
