from __future__ import annotations

import json

from core.application.drawing_register import DrawingRegisterSnapshot, DrawingRevision
from core.application.project import ProjectContext
from core.network import Network
from core.persistence.project_package import project_path
from core.persistence.project_persistence import ProjectPersistenceError, ProjectPersistenceService


def _register(project_id="project-1"):
    revision = DrawingRevision(
        revision="A",
        title="Main Single Line Diagram",
        discipline="Electrical",
        status="DRAFT",
        sheet_size="A3",
        scale="NTS",
    )
    return DrawingRegisterSnapshot(project_id).create_drawing(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=revision,
    )


def test_project_persistence_round_trips_drawing_register(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext(project_id="project-1", name="Test Project", path=None)
    package = tmp_path / "test.gridforge"
    register = _register()

    service.save(context, Network(), path=package, drawing_register=register)
    loaded = service.load(package)

    assert loaded.drawing_register == register


def test_legacy_project_without_drawing_register_loads_empty_register(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext(project_id="project-1", name="Test Project", path=None)
    package = tmp_path / "legacy.gridforge"
    service.save(context, Network(), path=package, drawing_register=_register())

    payload_path = project_path(package)
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    payload.pop("drawings")
    payload_path.write_text(json.dumps(payload), encoding="utf-8")

    loaded = service.load(package)
    assert loaded.drawing_register == DrawingRegisterSnapshot(project_id="project-1")


def test_persistence_rejects_drawing_register_for_another_project(tmp_path):
    service = ProjectPersistenceService()
    context = ProjectContext(project_id="project-1", name="Test Project", path=None)

    import pytest
    with pytest.raises(ProjectPersistenceError, match="Drawing Register project_id"):
        service.save(
            context,
            Network(),
            path=tmp_path / "wrong-owner.gridforge",
            drawing_register=_register(project_id="project-2"),
        )
