# ============================================================
# File: core/application/history.py
# GridForge V2 — Headless Application Command History
# Author: Subhendu Mishra
# ============================================================

"""
GridForge V2 committed Application command history.

CommandHistory is a state-only history container.

Responsibilities
----------------
CommandHistory:

    * stores committed CommandRecord objects;
    * maintains undo history;
    * maintains redo history;
    * provides history inspection;
    * accepts immutable UndoJournal objects.

CommandHistory does NOT:

    * execute Commands;
    * execute undo operations;
    * mutate Core;
    * resolve handlers;
    * manage Transactions;
    * know about UI or SLD.

CommandManager owns execution.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Callable, Mapping

from .command import Command


# ============================================================
# TYPE DEFINITIONS
# ============================================================

UndoOperation = Callable[[], None]
UndoJournal = tuple[UndoOperation, ...]


# ============================================================
# COMMAND RECORD
# ============================================================

@dataclass(frozen=True, slots=True)
class CommandRecord:
    """
    Immutable record of one successfully committed command.
    """

    command: Command
    executed_at: datetime
    description: str | None = None
    undo_operations: UndoJournal = ()
    scope_key: str = "project:legacy"
    scope_kind: str = "project"
    project_id: str | None = None
    activation_generation: int = 0
    document_id: str | None = None
    history_metadata: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    @property
    def command_type(self) -> str:
        """
        Return the command type identifier.
        """

        return self.command.command_type

    @property
    def command_id(self) -> str:
        """
        Return the command identifier as a string.
        """

        return str(self.command.command_id)

    @property
    def reversible(self) -> bool:
        """
        Return True when the command has undo operations.
        """

        return bool(self.undo_operations)

    @property
    def undo_operation_count(self) -> int:
        """
        Return the number of inverse operations.
        """

        return len(self.undo_operations)


# ============================================================
# COMMAND HISTORY
# ============================================================

class CommandHistory:
    """
    State-only Application undo/redo history.

    The history layer never executes an undo operation.
    CommandManager owns execution.

    Undo retention is deliberately bounded to the newest 100 records.
    Evicted records release their command and inverse-closure references;
    this bounds history retention without copying Core domain objects.
    """

    MAX_UNDO_RECORDS = 100

    def __init__(self) -> None:
        self._undo_stack: list[CommandRecord] = []
        self._redo_stack: list[CommandRecord] = []

    def _append_undo_record(self, record: CommandRecord) -> None:
        """Append a record and evict the oldest entries beyond the retention limit."""
        self._undo_stack.append(record)
        overflow = len(self._undo_stack) - self.MAX_UNDO_RECORDS
        if overflow > 0:
            del self._undo_stack[:overflow]

    # ========================================================
    # RECORDING
    # ========================================================

    def record(
        self,
        command: Command,
        *,
        description: str | None = None,
        undo_operations: UndoJournal = (),
        clear_redo: bool = True,
        scope_key: str = "project:legacy",
        scope_kind: str = "project",
        project_id: str | None = None,
        activation_generation: int = 0,
        document_id: str | None = None,
        history_metadata: Mapping[str, Any] | None = None,
    ) -> CommandRecord:
        """
        Record a successfully committed command.

        Parameters
        ----------
        command:
            Immutable Application Command.

        description:
            Optional human-readable description.

        undo_operations:
            Immutable UndoJournal returned by Transaction.commit().

        clear_redo:
            True for a new command.

            False when recording a successful redo execution.
        """

        if not isinstance(command, Command):
            raise TypeError(
                "CommandHistory.record requires a Command."
            )

        if description is not None and not isinstance(
            description,
            str,
        ):
            raise TypeError(
                "description must be a string or None."
            )

        normalized_operations = (
            self._normalize_undo_operations(
                undo_operations
            )
        )

        record = CommandRecord(
            command=command,
            executed_at=datetime.now(timezone.utc),
            description=description,
            undo_operations=normalized_operations,
            scope_key=str(scope_key),
            scope_kind=str(scope_kind),
            project_id=project_id,
            activation_generation=int(activation_generation),
            document_id=document_id,
            history_metadata=MappingProxyType(dict(history_metadata or {})),
        )

        self._append_undo_record(record)

        if clear_redo:
            if record.scope_kind == "project":
                self.clear_redo_for_project(record.project_id, record.activation_generation)
            else:
                self.clear_redo(scope_key=record.scope_key)
                self.clear_redo_for_document(
                    record.project_id,
                    record.activation_generation,
                    record.document_id,
                )

        return record

    # ========================================================
    # UNDO
    # ========================================================

    def has_history(self) -> bool:
        """
        Return True when undo history exists.
        """

        return bool(self._undo_stack)

    def can_undo(self, scope_key: str | None = None) -> bool:
        """
        Return True when the latest command is reversible.
        """

        record = self.peek_undo(scope_key=scope_key)

        return (
            record is not None
            and record.reversible
        )

    def undo_count(self) -> int:
        """
        Return total number of undo records.
        """

        return len(self._undo_stack)

    def reversible_undo_count(self) -> int:
        """
        Return number of reversible undo records.
        """

        return sum(
            1
            for record in self._undo_stack
            if record.reversible
        )

    def peek_undo(self, scope_key: str | None = None) -> CommandRecord | None:
        """
        Return the latest undo record without removing it.
        """

        if scope_key is None:
            return self._undo_stack[-1] if self._undo_stack else None
        return next((record for record in reversed(self._undo_stack) if record.scope_key == scope_key), None)

    def pop_undo(self, scope_key: str | None = None) -> CommandRecord | None:
        """
        Remove and return the latest undo record.
        """

        record = self.peek_undo(scope_key=scope_key)
        if record is None:
            return None
        self._undo_stack.remove(record)
        return record

    def push_undo(
        self,
        record: CommandRecord,
    ) -> None:
        """
        Restore a record to the undo stack.
        """

        self._validate_record(record)
        self._require_record_absent(record)
        self._append_undo_record(record)

    # ========================================================
    # STATE TRANSITIONS
    # ========================================================

    def restore_undo(self, record: CommandRecord) -> None:
        """Restore one record to undo history after a clean undo failure."""
        self._validate_record(record)
        self._require_record_absent(record)
        self._append_undo_record(record)

    def restore_redo(self, record: CommandRecord) -> None:
        """Restore one record to redo history after a clean redo failure."""
        self._validate_record(record)
        self._require_record_absent(record)
        self._redo_stack.append(record)

    def move_undo_to_redo(self, record: CommandRecord) -> None:
        """Append an already-removed undo record to redo history.

        Contract
        --------
        CommandManager owns the removal step:

            pop_undo() -> execute inverse journal -> move_undo_to_redo()

        Therefore this state-only transition requires the supplied record
        to be absent from both stacks before it is appended to redo. The
        record itself is never mutated or recreated.

        A transition failure is surfaced to CommandManager, which owns the
        Core/history integrity decision after the Core undo has completed.
        """
        self._validate_record(record)

        if any(existing is record for existing in self._undo_stack):
            raise RuntimeError(
                "Undo-to-redo transition received a record that is still "
                "present in undo history."
            )

        if any(existing is record for existing in self._redo_stack):
            raise RuntimeError(
                "Undo-to-redo transition received a record that is already "
                "present in redo history."
            )

        try:
            self._redo_stack.append(record)
        except Exception as exc:
            raise RuntimeError(
                "Undo-to-redo history transition failed."
            ) from exc

    # ========================================================
    # REDO
    # ========================================================

    def can_redo(self, scope_key: str | None = None) -> bool:
        """
        Return True when a redo record exists.
        """

        return self.peek_redo(scope_key=scope_key) is not None

    def redo_count(self) -> int:
        """
        Return total number of redo records.
        """

        return len(self._redo_stack)

    def peek_redo(self, scope_key: str | None = None) -> CommandRecord | None:
        """
        Return the latest redo record without removing it.
        """

        if scope_key is None:
            return self._redo_stack[-1] if self._redo_stack else None
        return next((record for record in reversed(self._redo_stack) if record.scope_key == scope_key), None)

    def pop_redo(self, scope_key: str | None = None) -> CommandRecord | None:
        """
        Remove and return the latest redo record.
        """

        record = self.peek_redo(scope_key=scope_key)
        if record is None:
            return None
        self._redo_stack.remove(record)
        return record

    def push_redo(
        self,
        record: CommandRecord,
    ) -> None:
        """
        Add a record to the redo stack.
        """

        self._validate_record(record)
        self._require_record_absent(record)
        self._redo_stack.append(record)

    # ========================================================
    # INSPECTION
    # ========================================================

    def undo_commands(self, scope_key: str | None = None) -> tuple[CommandRecord, ...]:
        """
        Return an immutable snapshot of undo history.
        """

        return tuple(self._undo_stack if scope_key is None else (r for r in self._undo_stack if r.scope_key == scope_key))

    def redo_commands(self, scope_key: str | None = None) -> tuple[CommandRecord, ...]:
        """
        Return an immutable snapshot of redo history.
        """

        return tuple(self._redo_stack if scope_key is None else (r for r in self._redo_stack if r.scope_key == scope_key))

    def undo_name(self) -> str | None:
        """
        Return the display name of the latest undo command.
        """

        record = self.peek_undo()

        if record is None:
            return None

        return (
            record.description
            or record.command_type
        )

    def redo_name(self) -> str | None:
        """
        Return the display name of the latest redo command.
        """

        record = self.peek_redo()

        if record is None:
            return None

        return (
            record.description
            or record.command_type
        )

    # ========================================================
    # CLEARING
    # ========================================================

    def clear(self) -> None:
        """
        Clear both undo and redo history.
        """

        self._undo_stack.clear()
        self._redo_stack.clear()

    def clear_redo(self, scope_key: str | None = None) -> None:
        """Clear redo globally or only inside one history scope."""
        if scope_key is None:
            self._redo_stack.clear()
        else:
            self._redo_stack[:] = [record for record in self._redo_stack if record.scope_key != scope_key]

    def clear_redo_for_project(self, project_id: str | None, activation_generation: int) -> None:
        """Invalidate redo across every scope after a project-level Core mutation."""
        self._redo_stack[:] = [
            record for record in self._redo_stack
            if not (
                record.project_id == project_id
                and record.activation_generation == activation_generation
            )
        ]

    def clear_redo_for_document(
        self,
        project_id: str | None,
        activation_generation: int,
        document_id: str | None,
    ) -> None:
        """Invalidate redo records owned by a document, including mixed project records."""
        if not isinstance(document_id, str) or not document_id.strip():
            return
        self._redo_stack[:] = [
            record for record in self._redo_stack
            if not (
                record.project_id == project_id
                and record.activation_generation == activation_generation
                and record.document_id == document_id
            )
        ]

    def purge_scope(self, scope_key: str) -> None:
        """Release all undo/redo references owned by a closed document or retired scope."""
        self._undo_stack[:] = [record for record in self._undo_stack if record.scope_key != scope_key]
        self._redo_stack[:] = [record for record in self._redo_stack if record.scope_key != scope_key]

    def purge_document(
        self,
        project_id: str,
        activation_generation: int,
        document_id: str,
    ) -> None:
        """Release all history owned by a closed document, including mixed project records."""
        if not isinstance(document_id, str) or not document_id.strip():
            raise ValueError("document_id must be a non-empty string.")
        self._undo_stack[:] = [
            record for record in self._undo_stack
            if not (
                record.project_id == project_id
                and record.activation_generation == activation_generation
                and record.document_id == document_id
            )
        ]
        self._redo_stack[:] = [
            record for record in self._redo_stack
            if not (
                record.project_id == project_id
                and record.activation_generation == activation_generation
                and record.document_id == document_id
            )
        ]

    def reset(self) -> None:
        """
        Reset all history.
        """

        self.clear()

    # ========================================================
    # VALIDATION
    # ========================================================

    def _require_record_absent(self, record: CommandRecord) -> None:
        """Reject identity-duplicate records across undo and redo stacks."""
        if any(existing is record for existing in self._undo_stack):
            raise ValueError("CommandRecord is already present in undo history.")
        if any(existing is record for existing in self._redo_stack):
            raise ValueError("CommandRecord is already present in redo history.")

    @staticmethod
    def _validate_record(
        record: CommandRecord,
    ) -> None:
        """
        Validate a CommandRecord.
        """

        if not isinstance(
            record,
            CommandRecord,
        ):
            raise TypeError(
                "Expected CommandRecord."
            )

    @staticmethod
    def _normalize_undo_operations(
        undo_operations: UndoJournal,
    ) -> UndoJournal:
        """
        Normalize and validate an UndoJournal.
        """

        if undo_operations is None:
            return ()

        try:
            operations = tuple(
                undo_operations
            )
        except TypeError as exc:
            raise TypeError(
                "undo_operations must be iterable."
            ) from exc

        if not all(
            callable(operation)
            for operation in operations
        ):
            raise TypeError(
                "Every undo operation must be callable."
            )

        return operations


# ============================================================
# PUBLIC API
# ============================================================

__all__ = [
    "UndoOperation",
    "UndoJournal",
    "CommandRecord",
    "CommandHistory",
]
