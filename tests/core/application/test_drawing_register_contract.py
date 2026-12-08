from __future__ import annotations

import pytest

from core.application.drawing_register import (
    DrawingRecord,
    DrawingRegisterSnapshot,
    DrawingRevision,
    CREATE_DRAWING_RECORD,
    APPEND_DRAWING_REVISION,
    create_drawing_record_command,
    append_drawing_revision_command,
    RESTORE_DRAWING_RECORD,
    restore_drawing_record_command,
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


def test_drawing_register_create_command_is_immutable_and_project_scoped():
    command = create_drawing_record_command(_record())

    assert command.command_type == CREATE_DRAWING_RECORD
    assert command.payload["record"]["project_id"] == "project-1"
    with pytest.raises(TypeError):
        command.payload["record"]["drawing_id"] = "tampered"


def test_drawing_register_revision_command_preserves_frozen_revision_payload():
    command = append_drawing_revision_command("drawing-1", _revision("B"))

    assert command.command_type == APPEND_DRAWING_REVISION
    restored = DrawingRevision.from_dict(command.payload["revision"])
    assert restored == _revision("B")


def test_drawing_record_command_payload_round_trips_frozen_revision_sequence():
    command = create_drawing_record_command(_record())
    restored = DrawingRecord.from_dict(command.payload["record"])

    assert restored == _record()

def test_drawing_register_compensation_restores_only_exact_current_record():
    original = _record()
    current = original.append_revision(_revision("B"))
    snapshot = DrawingRegisterSnapshot(project_id="project-1", records=(current,))

    restored = snapshot.restore_record(
        expected_current=current,
        replacement=original,
    )

    assert restored.records == (original,)
    assert snapshot.records == (current,)


def test_drawing_register_compensation_rejects_stale_current_record():
    original = _record()
    current = original.append_revision(_revision("B"))
    stale = original.append_revision(_revision("C"))
    snapshot = DrawingRegisterSnapshot(project_id="project-1", records=(current,))

    with pytest.raises(RuntimeError, match="refusing stale compensation"):
        snapshot.restore_record(
            expected_current=stale,
            replacement=original,
        )


def test_drawing_register_compensation_can_remove_exactly_created_record():
    created = _record()
    snapshot = DrawingRegisterSnapshot(project_id="project-1", records=(created,))

    restored = snapshot.restore_record(
        expected_current=created,
        replacement=None,
    )

    assert restored.records == ()


def test_drawing_register_compensation_command_is_immutable_and_identity_bound():
    original = _record()
    current = original.append_revision(_revision("B"))
    command = restore_drawing_record_command(current, original)

    assert command.command_type == RESTORE_DRAWING_RECORD
    assert command.payload["expected_current"]["drawing_id"] == "drawing-1"
    assert command.payload["replacement"]["revisions"][-1]["revision"] == "A"
    with pytest.raises(TypeError):
        command.payload["expected_current"]["drawing_id"] = "tampered"

