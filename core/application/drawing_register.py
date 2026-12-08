# ============================================================
# File: core/application/drawing_register.py
# GridForge V2 — Application-owned Drawing Register Contract
# ============================================================

"""Immutable, project-scoped drawing identity and revision history.

This module defines the Application persistence contract. It deliberately has
no UI, CAD-backend, filesystem, or Core-network dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping
from uuid import uuid4

from .command import Command


DRAWING_REGISTER_SCHEMA = 1
_DRAWING_TYPES = frozenset({"SLD", "CONTROL"})
_DRAWING_STATUSES = frozenset({"DRAFT", "FOR_REVIEW", "ISSUED"})


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string.")
    return value.strip()


def _normalized_drawing_number(value: str) -> str:
    return " ".join(_required_text(value, "drawing_number").split()).casefold()


@dataclass(frozen=True)
class DrawingRevision:
    """One immutable issue of a drawing; old issues are never overwritten."""

    revision: str
    title: str
    discipline: str
    status: str
    sheet_size: str
    scale: str

    def __post_init__(self) -> None:
        for field in ("revision", "title", "discipline", "sheet_size", "scale"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        status = _required_text(self.status, "status").upper()
        if status not in _DRAWING_STATUSES:
            raise ValueError(f"Unsupported drawing issue status: {self.status!r}.")
        object.__setattr__(self, "status", status)

    def to_dict(self) -> dict[str, str]:
        return {
            "revision": self.revision,
            "title": self.title,
            "discipline": self.discipline,
            "status": self.status,
            "sheet_size": self.sheet_size,
            "scale": self.scale,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DrawingRevision":
        if not isinstance(data, Mapping):
            raise TypeError("Drawing revision must be an object.")
        return cls(**{field: data.get(field) for field in (
            "revision", "title", "discipline", "status", "sheet_size", "scale"
        )})


@dataclass(frozen=True)
class DrawingRecord:
    """Stable drawing identity with append-only revision history."""

    project_id: str
    drawing_id: str
    drawing_type: str
    drawing_number: str
    revisions: tuple[DrawingRevision, ...]

    def __post_init__(self) -> None:
        for field in ("project_id", "drawing_id", "drawing_number"):
            object.__setattr__(self, field, _required_text(getattr(self, field), field))
        drawing_type = _required_text(self.drawing_type, "drawing_type").upper()
        if drawing_type not in _DRAWING_TYPES:
            raise ValueError(f"Unsupported drawing type: {self.drawing_type!r}.")
        object.__setattr__(self, "drawing_type", drawing_type)
        revisions = tuple(self.revisions)
        if not revisions or any(not isinstance(item, DrawingRevision) for item in revisions):
            raise ValueError("A drawing record requires one or more valid revisions.")
        revision_ids = [item.revision.casefold() for item in revisions]
        if len(revision_ids) != len(set(revision_ids)):
            raise ValueError("Drawing revision identifiers must be unique.")
        object.__setattr__(self, "revisions", revisions)

    @property
    def current_revision(self) -> DrawingRevision:
        return self.revisions[-1]

    def append_revision(self, revision: DrawingRevision) -> "DrawingRecord":
        if not isinstance(revision, DrawingRevision):
            raise TypeError("revision must be a DrawingRevision.")
        if revision.revision.casefold() in {item.revision.casefold() for item in self.revisions}:
            raise ValueError(f"Drawing revision {revision.revision!r} already exists.")
        return DrawingRecord(
            project_id=self.project_id,
            drawing_id=self.drawing_id,
            drawing_type=self.drawing_type,
            drawing_number=self.drawing_number,
            revisions=(*self.revisions, revision),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_id": self.project_id,
            "drawing_id": self.drawing_id,
            "drawing_type": self.drawing_type,
            "drawing_number": self.drawing_number,
            "revisions": [item.to_dict() for item in self.revisions],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "DrawingRecord":
        if not isinstance(data, Mapping):
            raise TypeError("Drawing record must be an object.")
        revisions = data.get("revisions")
        if not isinstance(revisions, (list, tuple)):
            raise ValueError("Drawing revisions must be an array.")
        return cls(
            project_id=data.get("project_id"),
            drawing_id=data.get("drawing_id"),
            drawing_type=data.get("drawing_type"),
            drawing_number=data.get("drawing_number"),
            revisions=tuple(DrawingRevision.from_dict(item) for item in revisions),
        )


CREATE_DRAWING_RECORD = "drawing_register.create_record"
APPEND_DRAWING_REVISION = "drawing_register.append_revision"
RESTORE_DRAWING_RECORD = "drawing_register.restore_record"


def create_drawing_record_command(record: DrawingRecord) -> Command:
    """Build an immutable Application command to register a new drawing."""
    if not isinstance(record, DrawingRecord):
        raise TypeError("record must be a DrawingRecord.")
    return Command(
        CREATE_DRAWING_RECORD,
        {"record": record.to_dict()},
        command_id=uuid4(),
    )


def append_drawing_revision_command(
    drawing_id: str, revision: DrawingRevision
) -> Command:
    """Build an immutable Application command to append a drawing issue."""
    identity = _required_text(drawing_id, "drawing_id")
    if not isinstance(revision, DrawingRevision):
        raise TypeError("revision must be a DrawingRevision.")
    return Command(
        APPEND_DRAWING_REVISION,
        {"drawing_id": identity, "revision": revision.to_dict()},
        command_id=uuid4(),
    )


def restore_drawing_record_command(
    expected_current: DrawingRecord, replacement: DrawingRecord | None
) -> Command:
    """Build an exact compare-and-restore compensation command."""
    if not isinstance(expected_current, DrawingRecord):
        raise TypeError("expected_current must be a DrawingRecord.")
    if replacement is not None and not isinstance(replacement, DrawingRecord):
        raise TypeError("replacement must be a DrawingRecord or None.")
    if replacement is not None and (
        replacement.project_id != expected_current.project_id
        or replacement.drawing_id != expected_current.drawing_id
    ):
        raise ValueError("replacement must preserve the expected record's project and drawing identity.")
    return Command(
        RESTORE_DRAWING_RECORD,
        {
            "expected_current": expected_current.to_dict(),
            "replacement": None if replacement is None else replacement.to_dict(),
        },
        command_id=uuid4(),
    )
@dataclass(frozen=True)
class DrawingRegisterSnapshot:
    """Detached, serializable drawing register state for one project."""

    project_id: str
    records: tuple[DrawingRecord, ...] = ()
    schema: int = DRAWING_REGISTER_SCHEMA

    def __post_init__(self) -> None:
        object.__setattr__(self, "project_id", _required_text(self.project_id, "project_id"))
        if isinstance(self.schema, bool) or not isinstance(self.schema, int) or self.schema != DRAWING_REGISTER_SCHEMA:
            raise ValueError(f"Unsupported Drawing Register schema: {self.schema!r}.")
        records = tuple(self.records)
        if any(not isinstance(item, DrawingRecord) for item in records):
            raise TypeError("Drawing register records must be DrawingRecord values.")
        if any(item.project_id != self.project_id for item in records):
            raise ValueError("Drawing register contains a record for a different project.")
        ids = [item.drawing_id for item in records]
        numbers = [_normalized_drawing_number(item.drawing_number) for item in records]
        if len(ids) != len(set(ids)):
            raise ValueError("Drawing IDs must be unique within a project.")
        if len(numbers) != len(set(numbers)):
            raise ValueError("Drawing numbers must be unique within a project (case-insensitive).")
        object.__setattr__(self, "records", records)

    def create_drawing(
        self, *, drawing_id: str, drawing_type: str, drawing_number: str,
        initial_revision: DrawingRevision,
    ) -> "DrawingRegisterSnapshot":
        record = DrawingRecord(
            project_id=self.project_id,
            drawing_id=drawing_id,
            drawing_type=drawing_type,
            drawing_number=drawing_number,
            revisions=(initial_revision,),
        )
        return DrawingRegisterSnapshot(self.project_id, (*self.records, record))

    def append_revision(self, drawing_id: str, revision: DrawingRevision) -> "DrawingRegisterSnapshot":
        identity = _required_text(drawing_id, "drawing_id")
        matches = [index for index, item in enumerate(self.records) if item.drawing_id == identity]
        if len(matches) != 1:
            raise KeyError(f"Drawing {identity!r} does not exist in this project.")
        index = matches[0]
        updated = list(self.records)
        updated[index] = updated[index].append_revision(revision)
        return DrawingRegisterSnapshot(self.project_id, tuple(updated))

    def restore_record(
        self, *, expected_current: DrawingRecord, replacement: DrawingRecord | None
    ) -> "DrawingRegisterSnapshot":
        """Restore one record only when its current value matches exactly."""
        if not isinstance(expected_current, DrawingRecord):
            raise TypeError("expected_current must be a DrawingRecord.")
        if expected_current.project_id != self.project_id:
            raise ValueError("expected drawing record belongs to a different project.")
        if replacement is not None and not isinstance(replacement, DrawingRecord):
            raise TypeError("replacement must be a DrawingRecord or None.")
        if replacement is not None and (
            replacement.project_id != self.project_id
            or replacement.drawing_id != expected_current.drawing_id
        ):
            raise ValueError("replacement must preserve project and drawing identity.")
        matches = [
            index for index, item in enumerate(self.records)
            if item.drawing_id == expected_current.drawing_id
        ]
        if len(matches) != 1 or self.records[matches[0]] != expected_current:
            raise RuntimeError(
                f"Drawing {expected_current.drawing_id!r} changed after publication; "
                "refusing stale compensation."
            )
        index = matches[0]
        updated = list(self.records)
        if replacement is None:
            del updated[index]
        else:
            updated[index] = replacement
        return DrawingRegisterSnapshot(self.project_id, tuple(updated))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema": self.schema,
            "project_id": self.project_id,
            "records": [item.to_dict() for item in self.records],
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any], *, project_id: str) -> "DrawingRegisterSnapshot":
        if not isinstance(data, Mapping):
            raise TypeError("Drawing register payload must be an object.")
        expected_project_id = _required_text(project_id, "project_id")
        if data.get("project_id") != expected_project_id:
            raise ValueError("Drawing register project_id does not match project metadata.")
        records = data.get("records")
        if not isinstance(records, list):
            raise ValueError("Drawing register records must be an array.")
        return cls(
            project_id=expected_project_id,
            schema=data.get("schema"),
            records=tuple(DrawingRecord.from_dict(item) for item in records),
        )


__all__ = [
    "DRAWING_REGISTER_SCHEMA", "DrawingRevision", "DrawingRecord",
    "DrawingRegisterSnapshot", "CREATE_DRAWING_RECORD", "APPEND_DRAWING_REVISION",
    "RESTORE_DRAWING_RECORD", "create_drawing_record_command",
    "append_drawing_revision_command", "restore_drawing_record_command",
]
