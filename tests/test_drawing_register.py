from __future__ import annotations

import pytest

from core.application.drawing_register import (
    DrawingRegisterSnapshot,
    DrawingRevision,
)


def _revision(revision="A", *, title="Main Single Line Diagram", status="DRAFT"):
    return DrawingRevision(
        revision=revision,
        title=title,
        discipline="Electrical",
        status=status,
        sheet_size="A3",
        scale="NTS",
    )


def _register():
    return DrawingRegisterSnapshot("project-1")


def test_register_keeps_sld_and_control_as_separate_drawing_records():
    register = _register()
    register = register.create_drawing(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision(),
    )
    register = register.create_drawing(
        drawing_id="control-1",
        drawing_type="CONTROL",
        drawing_number="EL-CTRL-001",
        initial_revision=_revision(title="Motor Control Ladder"),
    )
    assert [item.drawing_type for item in register.records] == ["SLD", "CONTROL"]
    assert [item.drawing_number for item in register.records] == ["EL-SLD-001", "EL-CTRL-001"]


def test_drawing_number_uniqueness_is_case_insensitive_and_whitespace_normalized():
    register = _register().create_drawing(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision(),
    )
    with pytest.raises(ValueError, match="Drawing numbers must be unique"):
        register.create_drawing(
            drawing_id="control-1",
            drawing_type="CONTROL",
            drawing_number=" el-sld-001 ",
            initial_revision=_revision(),
        )


def test_revision_history_is_append_only_and_rejects_duplicate_revision():
    register = _register().create_drawing(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision("A", status="ISSUED"),
    )
    updated = register.append_revision("sld-1", _revision("B", title="Updated SLD"))
    assert [item.revision for item in updated.records[0].revisions] == ["A", "B"]
    assert updated.records[0].revisions[0].status == "ISSUED"
    assert updated.records[0].current_revision.title == "Updated SLD"
    with pytest.raises(ValueError, match="already exists"):
        updated.append_revision("sld-1", _revision("a"))


def test_register_serialization_round_trip_and_project_scope_validation():
    register = _register().create_drawing(
        drawing_id="sld-1",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision(),
    )
    payload = register.to_dict()
    assert DrawingRegisterSnapshot.from_dict(payload, project_id="project-1") == register
    with pytest.raises(ValueError, match="does not match project metadata"):
        DrawingRegisterSnapshot.from_dict(payload, project_id="project-2")


def test_register_rejects_duplicate_drawing_ids_and_invalid_drawing_types():
    first = _register().create_drawing(
        drawing_id="same-id",
        drawing_type="SLD",
        drawing_number="EL-SLD-001",
        initial_revision=_revision(),
    )
    with pytest.raises(ValueError, match="Drawing IDs must be unique"):
        first.create_drawing(
            drawing_id="same-id",
            drawing_type="CONTROL",
            drawing_number="EL-CTRL-001",
            initial_revision=_revision(),
        )
    with pytest.raises(ValueError, match="Unsupported drawing type"):
        _register().create_drawing(
            drawing_id="bad",
            drawing_type="PROTECTION",
            drawing_number="EL-PROT-001",
            initial_revision=_revision(),
        )
