# ============================================================
# File: core/application/command_manager.py
# GridForge V2 — Headless Application Command Manager
# Author: Subhendu Mishra
# ============================================================

"""
Headless Application command execution coordinator.

Responsibilities
----------------
- Validate commands.
- Resolve registered command handlers.
- Create transactions.
- Invoke handlers.
- Commit successful transactions.
- Roll back failed transactions.
- Record committed UndoJournals in CommandHistory.
- Execute undo journals.
- Re-execute commands for redo.

CommandManager does not:
- mutate Core directly;
- resolve endpoints;
- contain engineering logic;
- access UI/Qt/SLD state;
- access Core registries directly.

Execution boundary
------------------

    Command
        |
        v
    CommandManager
        |
        v
    CommandHandler
        |
        v
    Application Service
        |
        v
       Core

Transaction boundary
--------------------

    ACTIVE
      |
      +---- handler failure ----> rollback()
      |                              |
      |                              v
      |                         ROLLED_BACK
      |
      +---- handler success ---> commit()
                                     |
                                     v
                                COMMITTED
                                     |
                                     v
                                UndoJournal

After commit:
    rollback is never attempted.

Redo:
    Redo re-executes the original Command through the normal
    command pipeline. It does not replay the old UndoJournal.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from copy import deepcopy
from datetime import datetime, timezone
import inspect
from types import MappingProxyType
import json
import os
from pathlib import Path
import tempfile
from typing import Any

from .command import Command
from .errors import ApplicationError, ExecutionError
from .history import (
    CommandHistory,
    CommandRecord,
    UndoJournal,
)
from .results import ApplicationResult
from .recovery import recovery_payload_sha256
from .transaction import Transaction


# ============================================================
# TYPE ALIASES
# ============================================================

CommandHandler = Callable[
    [Command, Any, Transaction],
    ApplicationResult[Any],
]
PreCommitHook = Callable[
    [Command, ApplicationResult[Any], Transaction],
    None,
]
RecoverySnapshotProvider = Callable[[], Mapping[str, Any]]


# ============================================================
# COMMAND MANAGER
# ============================================================

def _freeze_history_value(value: Any) -> Any:
    """Recursively detach and freeze commit metadata retained by command history."""
    if isinstance(value, Mapping):
        return MappingProxyType({
            key: _freeze_history_value(item)
            for key, item in value.items()
        })
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_history_value(item) for item in value)
    if isinstance(value, set):
        return frozenset(_freeze_history_value(item) for item in value)
    return deepcopy(value)


class CommandManager:
    """
    Headless Application command execution coordinator.

    CommandManager owns orchestration only.

    Core model state remains owned by the Core layer.
    """

    def __init__(
        self,
        context: Any,
        handlers: Mapping[str, CommandHandler] | None = None,
        history: CommandHistory | None = None,
    ) -> None:
        if context is None:
            raise ValueError("context is required.")

        self._context = context

        self._handlers: dict[
            str,
            CommandHandler,
        ] = dict(handlers or {})

        self._history = (
            history
            if history is not None
            else CommandHistory()
        )
        self._integrity_state = "CLEAN"
        self._integrity_error: BaseException | None = None
        self._pre_commit_hook: PreCommitHook | None = None
        self._recovery_snapshot_provider: RecoverySnapshotProvider | None = None
        self._recovery_directory: Path | None = None
        self._recovery_record: Mapping[str, Any] | None = None
        self._history_scope_provider: Callable[[Command | None], Mapping[str, Any]] | None = None

    # ========================================================
    # PROPERTIES
    # ========================================================

    @property
    def context(self) -> Any:
        """Return the immutable execution context supplied at composition time."""
        return self._context

    @property
    def history(self) -> CommandHistory:
        """Return the command history."""
        return self._history

    @property
    def registered_commands(self) -> tuple[str, ...]:
        """Return registered command types."""
        return tuple(self._handlers.keys())

    @property
    def pre_commit_hook(self) -> PreCommitHook | None:
        """Return the currently configured pre-commit hook for composition guards."""
        return self._pre_commit_hook

    @property
    def history_scope_provider(self) -> Callable[[Command | None], Mapping[str, Any]] | None:
        """Return the Application-owned history scope resolver for safe composition rollback."""
        return self._history_scope_provider

    @property
    def recovery_snapshot_provider(self) -> RecoverySnapshotProvider | None:
        """Return the configured recovery snapshot callback for ownership handoff."""
        return self._recovery_snapshot_provider

    @property
    def recovery_directory(self) -> Path | None:
        """Return the configured recovery artifact directory for ownership handoff."""
        return self._recovery_directory

    @property
    def integrity_state(self) -> str:
        """Return CLEAN or DEGRADED for the command/Core synchronization boundary."""
        return self._integrity_state

    @property
    def integrity_error(self) -> BaseException | None:
        """Return the failure that caused a degraded command boundary, if any."""
        return self._integrity_error

    @property
    def recovery_record(self) -> Mapping[str, Any] | None:
        """Return a detached copy of the last recovery diagnostic record."""
        return None if self._recovery_record is None else deepcopy(self._recovery_record)

    @property
    def recovery_snapshot_provider(self) -> RecoverySnapshotProvider | None:
        """Return the currently configured recovery snapshot provider for owner-safe teardown."""
        return self._recovery_snapshot_provider

    def configure_recovery(
        self,
        *,
        snapshot_provider: RecoverySnapshotProvider | None,
        recovery_directory: str | Path | None,
    ) -> None:
        """Configure best-effort draft snapshot capture for degraded transactions."""
        if snapshot_provider is not None and not callable(snapshot_provider):
            raise TypeError("snapshot_provider must be callable or None.")
        if recovery_directory is not None and not isinstance(recovery_directory, (str, Path)):
            raise TypeError("recovery_directory must be a path or None.")
        self._recovery_snapshot_provider = snapshot_provider
        self._recovery_directory = (
            None if recovery_directory is None else Path(recovery_directory).expanduser()
        )

    def set_history_scope_provider(
        self,
        provider: Callable[..., Mapping[str, Any]] | None,
    ) -> None:
        """Install the Application-owned immutable command history scope resolver."""
        if provider is not None and not callable(provider):
            raise TypeError("history scope provider must be callable or None.")
        self._history_scope_provider = provider

    def _history_scope(
        self, command: Command | None = None, *, require_document_revision: bool = True
    ) -> dict[str, Any]:
        if self._history_scope_provider is None:
            scope = {}
        elif require_document_revision:
            scope = dict(self._history_scope_provider(command))
        else:
            # Redo is a new monotonic document transition. Ask the Application
            # for the current fence without comparing the original command's
            # historical expected revision.
            try:
                provider_parameters = inspect.signature(
                    self._history_scope_provider
                ).parameters
            except (TypeError, ValueError):
                provider_parameters = {}
            if "require_document_revision" in provider_parameters:
                scope = dict(
                    self._history_scope_provider(
                        command, require_document_revision=False
                    )
                )
            else:
                scope = dict(self._history_scope_provider(command))
        kind = str(scope.get("scope_kind", "project"))
        project_id = scope.get("project_id")
        generation = int(scope.get("activation_generation", 0))
        document_id = scope.get("document_id")
        if kind not in {"project", "document"}:
            raise ValueError("History scope_kind must be 'project' or 'document'.")
        if not isinstance(project_id, str) or not project_id.strip():
            project_id = "legacy"
        if kind == "document" and (not isinstance(document_id, str) or not document_id.strip()):
            raise RuntimeError("Document-scoped history requires a persistent document_id.")
        scope_key = (
            f"document:{project_id}:{generation}:{document_id}"
            if kind == "document"
            else f"project:{project_id}:{generation}"
        )
        return {
            "scope_key": scope_key,
            "scope_kind": kind,
            "project_id": project_id,
            "activation_generation": generation,
            # Project-scoped mixed commands retain their SLD owner so replay
            # can be fenced to the document that supplied the draft.
            "document_id": document_id if isinstance(document_id, str) and document_id.strip() else None,
            "expected_document_revision": scope.get("expected_document_revision"),
        }

    def set_pre_commit_hook(self, hook: PreCommitHook | None) -> None:
        """Install the Application-owned coordinated mutation hook."""
        if hook is not None and not callable(hook):
            raise TypeError("pre-commit hook must be callable or None.")
        self._pre_commit_hook = hook

    def _require_healthy(self) -> None:
        if self._integrity_state != "CLEAN":
            raise ExecutionError(
                code="COMMAND_MANAGER_DEGRADED",
                message=(
                    "Application command execution is blocked because the "
                    "Core/history boundary is degraded and requires project recovery."
                ),
                details={"integrity_state": self._integrity_state},
                cause=self._integrity_error,
            )

    def _mark_degraded(self, error: BaseException) -> None:
        first_degradation = self._integrity_state != "DEGRADED"
        self._integrity_state = "DEGRADED"
        self._integrity_error = error
        if first_degradation:
            self._capture_recovery_record(error)

    def _capture_recovery_record(self, error: BaseException) -> None:
        """Capture draft state and atomically persist a recovery artifact if configured."""
        record: dict[str, Any] = {
            "schema": "gridforge.recovery-snapshot.v2",
            "captured_at": datetime.now(timezone.utc).isoformat(),
            "integrity_state": "DEGRADED",
            "failure_type": type(error).__name__,
            "failure_message": str(error),
            "snapshot": None,
            "snapshot_sha256": None,
            "artifact_path": None,
            "artifact_sha256": None,
            "capture_error": None,
        }
        try:
            if self._recovery_snapshot_provider is not None:
                snapshot = self._recovery_snapshot_provider()
                if not isinstance(snapshot, Mapping):
                    raise TypeError("Recovery snapshot provider must return a mapping.")
                record["snapshot"] = dict(snapshot)
                json.dumps(record["snapshot"], ensure_ascii=False, allow_nan=False)
                record["snapshot_sha256"] = recovery_payload_sha256(record["snapshot"])
            else:
                record["capture_error"] = "No recovery snapshot provider is configured."
        except BaseException as capture_exc:
            record["snapshot"] = None
            record["capture_error"] = f"Snapshot capture failed: {type(capture_exc).__name__}: {capture_exc}"

        if self._recovery_directory is not None:
            temporary_path: str | None = None
            try:
                self._recovery_directory.mkdir(parents=True, exist_ok=True)
                artifact = self._recovery_directory / (
                    "recovery-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
                )
                record["artifact_path"] = str(artifact)
                unsigned_record = dict(record)
                unsigned_record.pop("artifact_sha256", None)
                record["artifact_sha256"] = recovery_payload_sha256(unsigned_record)
                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", newline="\n", dir=self._recovery_directory,
                    prefix=".gridforge-recovery-", suffix=".tmp", delete=False,
                ) as stream:
                    temporary_path = stream.name
                    json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
                    stream.write("\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary_path, artifact)
                temporary_path = None
            except BaseException as write_exc:
                record["capture_error"] = (
                    (str(record["capture_error"]) + "; ") if record["capture_error"] else ""
                ) + f"Recovery artifact write failed: {type(write_exc).__name__}: {write_exc}"
            finally:
                if temporary_path is not None:
                    try:
                        os.unlink(temporary_path)
                    except OSError:
                        pass
        self._recovery_record = record

    # ========================================================
    # HANDLER REGISTRATION
    # ========================================================

    def handler_registry_snapshot(self) -> dict[str, CommandHandler]:
        """Return a shallow snapshot for atomic Application composition rollback."""
        return dict(self._handlers)

    def restore_handler_registry(
        self,
        snapshot: Mapping[str, CommandHandler],
    ) -> None:
        """Restore a previously captured handler registry without changing handler objects."""
        if not isinstance(snapshot, Mapping):
            raise TypeError("handler registry snapshot must be a mapping.")
        restored: dict[str, CommandHandler] = {}
        for command_type, handler in snapshot.items():
            self._validate_command_type(command_type)
            if not callable(handler):
                raise TypeError("handler registry snapshot contains a non-callable handler.")
            restored[command_type] = handler
        self._handlers = restored

    def register_handler(
        self,
        command_type: str,
        handler: CommandHandler,
    ) -> None:
        """Register a command handler."""

        self._validate_command_type(command_type)

        if not callable(handler):
            raise TypeError(
                "handler must be callable."
            )

        if command_type in self._handlers:
            raise ValueError(
                "Handler already registered for "
                f"command type: {command_type!r}"
            )

        self._handlers[command_type] = handler

    def unregister_handler(
        self,
        command_type: str,
    ) -> None:
        """Remove a command handler if registered."""

        self._handlers.pop(command_type, None)

    def has_handler(
        self,
        command_type: str,
    ) -> bool:
        """Return whether a handler is registered."""

        return command_type in self._handlers

    def is_registered(
        self,
        command_type: str,
    ) -> bool:
        """Return whether a command type is registered."""

        return self.has_handler(command_type)

    # ========================================================
    # EXECUTION
    # ========================================================

    def execute_in_transaction(
        self,
        command: Command,
        transaction: Transaction,
    ) -> ApplicationResult[Any]:
        """Execute one immutable child command inside an existing transaction.

        Aggregate handlers use this boundary to compose several canonical
        Application commands without creating nested transactions or history
        records. The outer command remains the single transaction/history
        boundary and its pre-commit hook runs only once.
        """
        self._require_healthy()
        self._validate_command(command)
        if not isinstance(transaction, Transaction):
            raise TypeError("transaction must be a Transaction.")
        if not transaction.active:
            raise RuntimeError("Child command execution requires an active transaction.")

        handler = self._resolve_handler(command)
        result = handler(command, self._context, transaction)
        self._validate_handler_result(command, result)
        if not result.success:
            raise ExecutionError(
                code="CHILD_COMMAND_FAILED",
                message=result.message or f"Child command failed: {command.command_type}",
                details={
                    "command_type": command.command_type,
                    "command_id": str(command.command_id),
                    "metadata": dict(result.metadata),
                },
            )
        return result

    def execute(
        self,
        command: Command,
    ) -> ApplicationResult[Any]:
        """
        Execute a new command.

        A successful command:
            handler -> commit -> history

        A failed command:
            handler -> rollback -> error

        A new successful command clears redo history.
        """

        return self._execute_command(
            command,
            clear_redo=True,
        )

    def _execute_command(
        self,
        command: Command,
        *,
        clear_redo: bool,
    ) -> ApplicationResult[Any]:
        """
        Execute one command through the Application transaction
        boundary.

        The method has three strictly separated phases:

            1. PRE-COMMIT
            2. COMMIT
            3. POST-COMMIT

        Rollback is permitted only before the transaction has
        reached a terminal state.
        """

        self._require_healthy()
        self._validate_command(command)

        # Resolve immutable history ownership before invoking the handler.
        # A stale/missing document identity must fail before Core mutation,
        # never after Transaction.commit().
        history_scope = self._history_scope(command)
        handler = self._resolve_handler(command)

        transaction = Transaction()

        # ----------------------------------------------------
        # PRE-COMMIT
        # ----------------------------------------------------
        #
        # Any exception here means the transaction is still
        # owned by this execution path and must be rolled back.
        #
        try:
            result = handler(
                command,
                self._context,
                transaction,
            )

            self._validate_handler_result(
                command,
                result,
            )

            if not result.success:
                raise ExecutionError(
                    code="COMMAND_FAILED",
                    message=(
                        result.message
                        or "Command handler reported failure."
                    ),
                    details={
                        "command_type": command.command_type,
                        "command_id": str(
                            command.command_id
                        ),
                        "metadata": dict(
                            result.metadata
                        ),
                    },
                )

            if self._pre_commit_hook is not None:
                self._pre_commit_hook(command, result, transaction)

        except ApplicationError:
            self._rollback_safely(transaction)
            raise

        except Exception as exc:
            self._rollback_safely(transaction)

            raise ExecutionError(
                code="COMMAND_EXECUTION_FAILED",
                message=(
                    "Command execution failed: "
                    f"{command.command_type}"
                ),
                details={
                    "command_type": command.command_type,
                    "command_id": str(
                        command.command_id
                    ),
                },
                cause=exc,
            ) from exc

        except BaseException:
            # Process-level interruptions during pre-commit still leave this
            # execution path responsible for rolling back its active scope.
            self._rollback_safely(transaction)
            raise

        # ----------------------------------------------------
        # COMMIT
        # ----------------------------------------------------
        #
        # commit() is intentionally outside the handler
        # exception boundary.
        #
        # If commit succeeds, the transaction is closed and
        # MUST NOT be rolled back afterwards.
        #
        try:
            undo_journal = transaction.commit()

        except BaseException as exc:
            # A commit interruption may occur after Transaction has left OPEN.
            # In that case rollback is not legal and Core/history consistency
            # cannot be assumed, so fail closed.
            if transaction.active:
                self._rollback_safely(transaction)
            else:
                self._mark_degraded(exc)

            if isinstance(exc, ApplicationError):
                raise

            if not isinstance(exc, Exception):
                raise

            raise ExecutionError(
                code="COMMAND_COMMIT_FAILED",
                message=(
                    "Command transaction commit failed: "
                    f"{command.command_type}"
                ),
                details={
                    "command_type": command.command_type,
                    "command_id": str(
                        command.command_id
                    ),
                },
                cause=exc,
            ) from exc

        # ----------------------------------------------------
        # POST-COMMIT
        # ----------------------------------------------------
        #
        # The transaction is now COMMITTED.
        #
        # History recording failure must therefore NOT trigger
        # rollback. The Core mutation is already committed.
        #
        try:
            self._record_execution(
                command=command,
                result=result,
                undo_journal=undo_journal,
                clear_redo=clear_redo,
                history_scope=history_scope,
            )

        except BaseException as exc:
            # Core is already committed. Any failure while recording history
            # leaves Core/history synchronization uncertain, regardless of
            # the exception class or whether the history record was partly
            # written.
            self._mark_degraded(exc)

            if isinstance(exc, ApplicationError):
                raise

            if not isinstance(exc, Exception):
                # Preserve process-level interruption semantics after
                # protecting the Core/history integrity boundary.
                raise

            raise ExecutionError(
                code="COMMAND_HISTORY_RECORD_FAILED",
                message=(
                    "Command committed successfully, "
                    "but its history record could not be stored: "
                    f"{command.command_type}"
                ),
                details={
                    "command_type": command.command_type,
                    "command_id": str(
                        command.command_id
                    ),
                },
                cause=exc,
            ) from exc

        return result

    # ========================================================
    # HISTORY RECORDING
    # ========================================================

    def _record_execution(
        self,
        *,
        command: Command,
        result: ApplicationResult[Any],
        undo_journal: UndoJournal,
        clear_redo: bool,
        history_scope: Mapping[str, Any] | None = None,
    ) -> CommandRecord:
        """
        Record a successfully committed command.

        The Transaction is already closed here.
        """

        description = (
            result.message
            or command.command_type
        )

        history_metadata: dict[str, Any] = {}
        if command.command_type == "network.commit_draft":
            created_elements = result.metadata.get("created_elements", ())
            if isinstance(created_elements, (tuple, list)):
                history_metadata["created_elements"] = tuple(
                    _freeze_history_value(item)
                    for item in created_elements
                    if isinstance(item, Mapping)
                )

        return self._history.record(
            command,
            description=description,
            undo_operations=undo_journal,
            clear_redo=clear_redo,
            history_metadata=history_metadata,
            **dict(history_scope or self._history_scope(command)),
        )

    # ========================================================
    # UNDO
    # ========================================================

    def undo(
        self,
        scope_key: str | None = None,
    ) -> ApplicationResult[Any] | None:
        """
        Undo the most recent reversible command.

        Undo operations are executed in reverse registration
        order.
        """

        self._require_healthy()
        record = self._history.peek_undo(scope_key=scope_key)

        if record is None:
            return None

        if not record.reversible:
            raise ExecutionError(
                code="COMMAND_NOT_REVERSIBLE",
                message=(
                    "The most recent command cannot be undone."
                ),
                details={
                    "command_type": record.command_type,
                    "command_id": str(
                        record.command_id
                    ),
                },
            )

        record = self._history.pop_undo(scope_key=scope_key)

        if record is None:
            error = ExecutionError(
                code="HISTORY_STATE_ERROR",
                message=(
                    "Undo history changed unexpectedly "
                    "while preparing undo."
                ),
                details={},
            )
            self._mark_degraded(error)
            raise error

        try:
            self._execute_undo_journal(record)

        except ExecutionError as exc:
            completed = int(
                (exc.details or {}).get(
                    "completed_operations",
                    0,
                )
            )

            if completed == 0:
                try:
                    self._history.restore_undo(record)
                except BaseException as restore_exc:
                    self._mark_degraded(restore_exc)
                    if not isinstance(restore_exc, Exception):
                        raise
                    raise ExecutionError(
                        code="HISTORY_RESTORE_FAILED",
                        message=(
                            "Undo inverse operations failed before any "
                            "operation completed, and restoring the undo "
                            "history record also failed."
                        ),
                        details={
                            "command_type": record.command_type,
                            "command_id": str(record.command_id),
                            "completed_operations": 0,
                            "original_error": exc,
                        },
                        cause=exc,
                    ) from restore_exc
                # An inverse can mutate state and then raise before the
                # journal loop increments its completed-operation count.
                # Treat every inverse failure as an uncertain Core/history
                # boundary and block further commands until recovery.
                self._mark_degraded(exc)
            else:
                self._mark_degraded(exc)

            if exc.cause is not None and not isinstance(exc.cause, Exception):
                # Preserve KeyboardInterrupt/SystemExit only after history is
                # restored where possible and the manager is fail-closed.
                raise exc.cause

            raise ExecutionError(
                code="UNDO_FAILED",
                message=(
                    "Undo failed for command: "
                    f"{record.command_type}"
                ),
                details={
                    "command_type": record.command_type,
                    "command_id": str(record.command_id),
                    "completed_operations": completed,
                },
                cause=exc,
            ) from exc

        try:
            self._history.move_undo_to_redo(record)
        except BaseException as history_exc:
            self._mark_degraded(history_exc)
            if not isinstance(history_exc, Exception):
                raise
            raise ExecutionError(
                code="HISTORY_TRANSITION_FAILED",
                message=(
                    "Core undo completed, but the undo-to-redo "
                    "history transition failed."
                ),
                details={
                    "command_type": record.command_type,
                    "command_id": str(record.command_id),
                    "core_undo_completed": True,
                },
                cause=history_exc,
            ) from history_exc

        return ApplicationResult.success_result(
            value=None,
            message=(
                "Undid command: "
                f"{record.command_type}"
            ),
            metadata={
                **dict(record.history_metadata),
                "operation": "undo",
                "command_type": record.command_type,
                "command_id": str(
                    record.command_id
                ),
            },
        )

    @staticmethod
    def _execute_undo_journal(
        record: CommandRecord,
    ) -> int:
        """Execute inverse operations and report how many completed."""
        completed = 0
        for operation in reversed(record.undo_operations):
            try:
                operation()
            except BaseException as exc:
                raise ExecutionError(
                    code="UNDO_OPERATION_FAILED",
                    message="An inverse operation failed during undo.",
                    details={"completed_operations": completed},
                    cause=exc,
                ) from exc
            completed += 1
        return completed

    # ========================================================
    # REDO
    # ========================================================

    def redo(
        self,
        scope_key: str | None = None,
    ) -> ApplicationResult[Any] | None:
        """
        Redo the most recent command.

        Redo re-executes the original Command through the normal
        command execution path and creates a fresh transaction
        and UndoJournal.
        """

        self._require_healthy()
        record = self._history.pop_redo(scope_key=scope_key)

        if record is None:
            return None

        try:
            try:
                current_scope = self._history_scope(
                    record.command, require_document_revision=False
                )
            except RuntimeError as exc:
                raise ExecutionError(
                    code="HISTORY_SCOPE_STALE",
                    message="Redo record belongs to a document that is not currently active.",
                    details={
                        "record_scope": record.scope_key,
                        "command_type": record.command_type,
                        "command_id": record.command_id,
                    },
                ) from exc
            if (
                current_scope["scope_key"] != record.scope_key
                or (
                    record.document_id is not None
                    and current_scope.get("document_id") != record.document_id
                )
            ):
                raise ExecutionError(
                    code="HISTORY_SCOPE_STALE",
                    message="Redo record belongs to a different or retired project/document activation scope.",
                    details={
                        "record_scope": record.scope_key,
                        "active_scope": current_scope["scope_key"],
                        "command_type": record.command_type,
                        "command_id": record.command_id,
                    },
                )
            replay_command = record.command
            current_expected_revision = current_scope.get("expected_document_revision")
            if record.document_id is not None and (
                isinstance(current_expected_revision, int)
                and not isinstance(current_expected_revision, bool)
                and current_expected_revision >= 0
            ):
                replay_command = replay_command.with_document_scope(
                    document_id=record.document_id,
                    expected_document_revision=current_expected_revision,
                )
            return self._execute_command(
                replay_command,
                clear_redo=False,
            )

        except ApplicationError as exc:
            if self._integrity_state == "CLEAN":
                try:
                    self._history.restore_redo(record)
                except Exception as restore_exc:
                    self._mark_degraded(restore_exc)
                    raise ExecutionError(
                        code="HISTORY_RESTORE_FAILED",
                        message=(
                            "Redo execution failed cleanly, but restoring "
                            "the redo history record failed."
                        ),
                        details={
                            "command_type": record.command_type,
                            "command_id": str(record.command_id),
                            "original_error": exc,
                        },
                        cause=exc,
                    ) from restore_exc
            raise

        except Exception as exc:
            if self._integrity_state == "CLEAN":
                try:
                    self._history.restore_redo(record)
                except Exception as restore_exc:
                    self._mark_degraded(restore_exc)
                    raise ExecutionError(
                        code="HISTORY_RESTORE_FAILED",
                        message=(
                            "Redo execution failed cleanly, but restoring "
                            "the redo history record failed."
                        ),
                        details={
                            "command_type": record.command_type,
                            "command_id": str(record.command_id),
                            "original_error": exc,
                        },
                        cause=exc,
                    ) from restore_exc
            raise ExecutionError(
                code="REDO_FAILED",
                message=(
                    "Redo execution failed for command: "
                    f"{record.command_type}"
                ),
                details={
                    "command_type": record.command_type,
                    "command_id": str(record.command_id),
                },
                cause=exc,
            ) from exc

        except BaseException as exc:
            # Pre-commit interruptions can leave the manager CLEAN after a
            # successful rollback. Restore the popped redo entry before
            # propagating the interruption; post-commit ambiguity is already
            # marked DEGRADED by _execute_command and must remain fail-closed.
            if self._integrity_state == "CLEAN":
                try:
                    self._history.restore_redo(record)
                except BaseException as restore_exc:
                    self._mark_degraded(restore_exc)
                    if not isinstance(restore_exc, Exception):
                        raise
                    raise ExecutionError(
                        code="HISTORY_RESTORE_FAILED",
                        message=(
                            "Redo was interrupted cleanly, but restoring "
                            "the redo history record failed."
                        ),
                        details={
                            "command_type": record.command_type,
                            "command_id": str(record.command_id),
                        },
                        cause=restore_exc,
                    ) from restore_exc
            raise

    # ========================================================
    # HISTORY STATE
    # ========================================================

    def can_undo(self, scope_key: str | None = None) -> bool:
        """Return whether an undo operation is available."""

        return (
            self._integrity_state == "CLEAN"
            and self._history.can_undo(scope_key=scope_key)
        )

    def can_redo(self, scope_key: str | None = None) -> bool:
        """Return whether a redo operation is available."""

        return (
            self._integrity_state == "CLEAN"
            and self._history.can_redo(scope_key=scope_key)
        )

    def undo_count(self, scope_key: str | None = None) -> int:
        """Return the number of undo records."""

        return len(self._history.undo_commands(scope_key=scope_key))

    def redo_count(self, scope_key: str | None = None) -> int:
        """Return the number of redo records."""

        return len(self._history.redo_commands(scope_key=scope_key))

    def purge_history_scope(self, scope_key: str) -> None:
        """Release undo/redo records and captured inverse closures for a retired scope."""
        if not isinstance(scope_key, str) or not scope_key.strip():
            raise ValueError("scope_key must be a non-empty string.")
        self._history.purge_scope(scope_key)

    def purge_document_history(
        self,
        project_id: str,
        activation_generation: int,
        document_id: str,
    ) -> None:
        """Release document-scoped and document-owned project history."""
        self._history.purge_document(project_id, activation_generation, document_id)

    def clear_history(self) -> None:
        """Clear undo and redo history, failing closed if clearing is interrupted."""

        try:
            self._history.clear()
        except BaseException as exc:
            # A partial clear can leave only one history direction available.
            # Block further commands instead of continuing with uncertain
            # history state, while preserving interruption semantics.
            self._mark_degraded(exc)
            raise

    def undo_commands(
        self,
        scope_key: str | None = None,
    ) -> tuple[CommandRecord, ...]:
        """Return an immutable undo-history snapshot."""

        return self._history.undo_commands(scope_key=scope_key)

    def redo_commands(
        self,
        scope_key: str | None = None,
    ) -> tuple[CommandRecord, ...]:
        """Return an immutable redo-history snapshot."""

        return self._history.redo_commands(scope_key=scope_key)

    # ========================================================
    # VALIDATION
    # ========================================================

    @staticmethod
    def _validate_command_type(
        command_type: str,
    ) -> None:
        """Validate a command type identifier."""

        if not isinstance(command_type, str):
            raise TypeError(
                "command_type must be str."
            )

        if not command_type.strip():
            raise ValueError(
                "command_type must not be empty."
            )

    @classmethod
    def _validate_command(
        cls,
        command: Command,
    ) -> None:
        """Validate the command boundary."""

        if not isinstance(command, Command):
            raise TypeError(
                "CommandManager.execute() requires "
                "a Command instance."
            )

        cls._validate_command_type(
            command.command_type
        )

    @staticmethod
    def _validate_handler_result(
        command: Command,
        result: Any,
    ) -> None:
        """Ensure the handler returned ApplicationResult."""

        if not isinstance(
            result,
            ApplicationResult,
        ):
            raise ExecutionError(
                code="INVALID_HANDLER_RESULT",
                message=(
                    "Command handler returned an invalid "
                    "ApplicationResult."
                ),
                details={
                    "command_type": command.command_type,
                    "result_type": type(result).__name__,
                },
            )

    # ========================================================
    # HANDLER RESOLUTION
    # ========================================================

    def _resolve_handler(
        self,
        command: Command,
    ) -> CommandHandler:
        """Resolve the handler for a command type."""

        handler = self._handlers.get(
            command.command_type
        )

        if handler is None:
            registered = tuple(sorted(self._handlers))
            namespace = (
                command.command_type.split(".", 1)[0]
                if "." in command.command_type
                else command.command_type
            )
            namespace_candidates = tuple(
                name for name in registered
                if name.split(".", 1)[0] == namespace
            )
            # Diagnose registration/composition failures without guessing a
            # handler or silently dispatching to a different command.
            raise ExecutionError(
                code="COMMAND_HANDLER_NOT_FOUND",
                message=(
                    "No handler registered for command type: "
                    f"{command.command_type}. "
                    f"Registered handlers: {len(registered)}."
                ),
                details={
                    "command_type": command.command_type,
                    "registered_command_types": registered,
                    "command_namespace": namespace,
                    "same_namespace_candidates": namespace_candidates,
                    "registration_state": (
                        "EMPTY" if not registered else "PARTIAL_OR_MISMATCHED"
                    ),
                    "diagnostic": (
                        "No handlers are registered with this CommandManager."
                        if not registered
                        else (
                            "Handlers exist in the same command namespace; "
                            "check command-type spelling and registration wiring."
                            if namespace_candidates
                            else (
                                "No handler exists in this command namespace; "
                                "check Application composition and handler registration."
                            )
                        )
                    ),
                },
            )

        return handler

    # ========================================================
    # SAFE ROLLBACK
    # ========================================================

    def _rollback_safely(
        self,
        transaction: Transaction,
    ) -> None:
        """
        Roll back an active transaction.

        Transaction.rollback() transitions the transaction out
        of ACTIVE before executing inverse operations.

        Therefore:

            ACTIVE -> rollback() -> ROLLED_BACK

        and rollback must never be attempted a second time.

        Any rollback failure is surfaced as an ExecutionError.
        """

        if not transaction.active:
            return

        try:
            transaction.rollback()

        except BaseException as exc:
            self._mark_degraded(exc)
            if not isinstance(exc, Exception):
                # Preserve process-level interruption semantics, but never
                # leave the manager CLEAN after rollback has failed.
                raise
            raise ExecutionError(
                code="TRANSACTION_ROLLBACK_FAILED",
                message="Transaction rollback failed.",
                details={},
                cause=exc,
            ) from exc


__all__ = [
    "CommandManager",
    "CommandHandler",
]
