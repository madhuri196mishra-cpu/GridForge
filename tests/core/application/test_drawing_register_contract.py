from __future__ import annotations

import pytest

from core.application.drawing_register import (
    DrawingRecord,
    DrawingRegisterSnapshot,
    DrawingRevision,
)


def _revision(revision: str = "A") -> DrawingRevision:
    return DrawingRevision(
        revision=revision,
        title="Main single-line diagram",
        discipline="Electrical",
        status="DRAFT",
        sheet_size="A1",
        scale="NTS",
    )


def _record(number: str = "EL-SLD-001") -> DrawingRecord:
    return DrawingRecord(
        project_id="project-1",
        drawing_id="drawing-1",
        drawing_type="SLD",
        drawing_number=number,
        revisions=(_revision(),),
    )


def test_drawing_register_round_trip_preserves_project_and_revision_history():
    snapshot = DrawingRegisterSnapshot(project_id="project-1", records=(_record(),))
    restored = DrawingRegisterSnapshot.from_dict(
        snapshot.to_dict(),
        project_id="project-1",
    )

    assert restored == snapshot
    assert restored.records[0].current_revision.status == "DRAFT"


def test_drawing_register_rejects_records_from_another_project():
    with pytest.raises(ValueError, match="different project"):
        DrawingRegisterSnapshot(
            project_id="project-1",
            records=(
                DrawingRecord(
                    project_id="project-2",
                    drawing_id="drawing-2",
                    drawing_type="CONTROL",
                    drawing_number="EL-CTRL-001",
                    revisions=(_revision(),),
                ),
            ),
        )


def test_drawing_register_rejects_duplicate_drawing_numbers_case_insensitively():
    first = _record("EL-SLD-001")
    second = DrawingRecord(
        project_id="project-1",
        drawing_id="drawing-2",
        drawing_type="SLD",
        drawing_number="el-sld-001",
        revisions=(_revision(),),
    )

    with pytest.raises(ValueError, match="Drawing numbers must be unique"):
        DrawingRegisterSnapshot(project_id="project-1", records=(first, second))


def test_drawing_revision_history_is_append_only_and_rejects_duplicate_revision():
    snapshot = DrawingRegisterSnapshot(project_id="project-1", records=(_record(),))
    updated = snapshot.append_revision("drawing-1", _revision("B"))

    assert [item.revision for item in updated.records[0].revisions] == ["A", "B"]
    assert [item.revision for item in snapshot.records[0].revisions] == ["A"]

    with pytest.raises(ValueError, match="already exists"):
        updated.append_revision("drawing-1", _revision("a"))


def test_drawing_register_payload_must_match_project_metadata():
    snapshot = DrawingRegisterSnapshot(project_id="project-1")

    with pytest.raises(ValueError, match="does not match"):
        DrawingRegisterSnapshot.from_dict(snapshot.to_dict(), project_id="project-2")
